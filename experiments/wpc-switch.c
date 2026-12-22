// Compare the framebuffer's uniformity2D property without emitting panel identifiers.
#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOKitLib.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

enum { UNKNOWN = -1, OFF = 0, ON = 1 };

static CFStringRef coverglass_id(void) {
    io_registry_entry_t product =
        IORegistryEntryFromPath(kIOMainPortDefault, "IODeviceTree:/product");
    if (!product) return NULL;
    CFTypeRef raw = IORegistryEntryCreateCFProperty(
        product, CFSTR("coverglass-serial-number"), NULL, 0);
    IOObjectRelease(product);
    if (!raw) return NULL;
    CFStringRef id = NULL;
    if (CFGetTypeID(raw) == CFDataGetTypeID()) {
        const UInt8 *bytes = CFDataGetBytePtr(raw);
        CFIndex length = CFDataGetLength(raw);
        while (length && bytes[length - 1] == '\0') length--;
        if (length) id = CFStringCreateWithBytes(NULL, bytes, length, kCFStringEncodingASCII, false);
    }
    CFRelease(raw);
    return id;
}

static int read_bool(io_service_t service, CFStringRef key) {
    CFTypeRef value = IORegistryEntryCreateCFProperty(service, key, NULL, 0);
    if (!value) return UNKNOWN;
    int state = UNKNOWN;
    if (CFGetTypeID(value) == CFBooleanGetTypeID()) state = CFBooleanGetValue(value);
    CFRelease(value);
    return state;
}

static io_service_t match_internal(CFStringRef id) {
    io_iterator_t iterator;
    if (IOServiceGetMatchingServices(kIOMainPortDefault,
            IOServiceMatching("IOMobileFramebufferAP"), &iterator) != KERN_SUCCESS) return 0;
    io_service_t match = 0;
    io_service_t service;
    while ((service = IOIteratorNext(iterator))) {
        CFTypeRef panel = IORegistryEntryCreateCFProperty(service, CFSTR("Panel_ID"), NULL, 0);
        bool matches = panel && CFGetTypeID(panel) == CFStringGetTypeID()
            && CFStringFind(panel, id, 0).location != kCFNotFound
            && read_bool(service, CFSTR("IOMFBSupports2DBL")) == ON;
        if (panel) CFRelease(panel);
        if (!matches) {
            IOObjectRelease(service);
            continue;
        }
        if (match) {
            IOObjectRelease(service);
            IOObjectRelease(match);
            match = 0;
            break;
        }
        match = service;
    }
    if (match && !IOIteratorIsValid(iterator)) {
        IOObjectRelease(match);
        match = 0;
    }
    IOObjectRelease(iterator);
    return match;
}

static void print_state(const char *stage, int wpc, int sloper, int lac) {
    printf("%s uniformity2D=%d enableBLMSloper=%d enableLAC=%d\n", stage, wpc, sloper, lac);
}

int main(int argc, char **argv) {
    const bool round_trip = argc == 2 && strcmp(argv[1], "--round-trip") == 0;
    if (argc != 1 && !round_trip) {
        fprintf(stderr, "Usage: %s [--round-trip]\n", argv[0]);
        return 2;
    }
    CFStringRef id = coverglass_id();
    io_service_t panel = id ? match_internal(id) : 0;
    if (id) CFRelease(id);
    if (!panel) {
        fputs("No unique factory-matched internal framebuffer.\n", stderr);
        return 1;
    }

    CFStringRef key = CFSTR("uniformity2D");
    CFStringRef sloper_key = CFSTR("enableBLMSloper");
    CFStringRef lac_key = CFSTR("enableLAC");
    int original = read_bool(panel, key);
    print_state("before", original, read_bool(panel, sloper_key), read_bool(panel, lac_key));
    if (!round_trip || original != ON) {
        IOObjectRelease(panel);
        return original == UNKNOWN || round_trip;
    }

    // Delay ordinary termination signals until the original value is restored.
    sigset_t blocked, previous;
    sigemptyset(&blocked);
    sigaddset(&blocked, SIGHUP);
    sigaddset(&blocked, SIGINT);
    sigaddset(&blocked, SIGTERM);
    if (sigprocmask(SIG_BLOCK, &blocked, &previous) != 0) {
        perror("sigprocmask");
        IOObjectRelease(panel);
        return 1;
    }

    kern_return_t disable = IORegistryEntrySetCFProperty(panel, key, kCFBooleanFalse);
    if (disable == KERN_SUCCESS) usleep(200000);
    int off = read_bool(panel, key);
    int sloper = read_bool(panel, sloper_key);
    int lac = read_bool(panel, lac_key);
    kern_return_t restore = KERN_SUCCESS;
    int after = off;
    if (disable == KERN_SUCCESS || off != original) {
        for (int attempt = 0; attempt < 3; attempt++) {
            restore = IORegistryEntrySetCFProperty(panel, key, kCFBooleanTrue);
            usleep(50000);
            after = read_bool(panel, key);
            if (restore == KERN_SUCCESS && after == original) break;
        }
    }
    printf("disable_status=0x%08x restore_status=0x%08x\n",
           (unsigned int)disable, (unsigned int)restore);
    print_state("during", off, sloper, lac);
    print_state("after", after, read_bool(panel, sloper_key), read_bool(panel, lac_key));
    fflush(stdout);
    IOObjectRelease(panel);
    sigprocmask(SIG_SETMASK, &previous, NULL);
    return disable != KERN_SUCCESS || off != OFF || restore != KERN_SUCCESS || after != original;
}
