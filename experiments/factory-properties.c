// Only named, published registry properties. No client connection or method call.
// Never emit data bytes, numeric properties, names supplied by a device, or IDs.
#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOKitLib.h>
#include <stdio.h>
#include <string.h>

static void property(io_registry_entry_t e, const char *key, int flag) {
    CFStringRef k = CFStringCreateWithCString(NULL, key, kCFStringEncodingASCII);
    CFTypeRef v = IORegistryEntryCreateCFProperty(e, k, NULL, 0);
    CFRelease(k);
    printf(" %s=", key);
    if (!v) { printf("-"); return; }
    if (flag && CFGetTypeID(v) == CFBooleanGetTypeID())
        printf("%s", CFBooleanGetValue(v) ? "true" : "false");
    else if (CFGetTypeID(v) == CFDataGetTypeID())
        printf("data(%ld)", (long)CFDataGetLength(v));
    else printf("present");
    CFRelease(v);
}

int main(void) {
    const char *planes[] = {kIOServicePlane, kIODeviceTreePlane};
    const char *names[] = {"product", "chosen", "disp0", "dcp",
                           "dcpexpert-service", "IOMobileFramebufferShim", NULL};
    for (int p=0; p<2; p++) {
        io_iterator_t it;
        if (IORegistryCreateIterator(kIOMainPortDefault, planes[p],
                                     kIORegistryIterateRecursively, &it) != KERN_SUCCESS) return 1;
        io_registry_entry_t e;
        while ((e = IOIteratorNext(it))) {
            io_name_t name;
            if (IORegistryEntryGetNameInPlane(e, planes[p], name) == KERN_SUCCESS) {
                for (int j=0; names[j]; j++) {
                    if (strcmp(name, names[j])) continue;
                    printf("%s %s", planes[p], names[j]);
                    if (!strcmp(name, "IOMobileFramebufferShim")) {
                        property(e, "IOMFBSupports2DBL", 1);
                        property(e, "ADCLLoadAll", 1);
                        property(e, "IOMFBLaunchFDRUserCal", 1);
                    }
                    property(e, "display-data-adcl", 0);
                    property(e, "twod-uc-compensation", 0);
                    puts("");
                    break;
                }
            }
            IOObjectRelease(e);
        }
        int valid = IOIteratorIsValid(it);
        IOObjectRelease(it);
        if (!valid) return 2;
    }
    return 0;
}
