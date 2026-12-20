// Only preset queries from the built-in panel. No setter, display UUID, preset name or raw record.
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#include <dlfcn.h>
#include <sys/sysctl.h>

static BOOL matches(const char *key, const char *expected) {
    char value[80] = {0};
    size_t size = sizeof(value);
    return !sysctlbyname(key, value, &size, NULL, 0) && !strcmp(value, expected);
}

static NSDictionary *limited(NSDictionary *row, NSArray<NSString *> *fields) {
    NSMutableDictionary *selection = [NSMutableDictionary dictionary];
    for (NSString *key in fields) {
        id value = row[key];
        selection[key] = [value isKindOfClass:NSNumber.class] ? value : NSNull.null;
    }
    return selection;
}

int main(void) {
    @autoreleasepool {
        if (!matches("hw.model", "Mac16,1") || !matches("kern.osversion", "26D5036g")) return 1;
        CGDirectDisplayID panels[16], display = 0;
        uint32_t n = 0;
        if (CGGetOnlineDisplayList(16, panels, &n) != kCGErrorSuccess) return 2;
        for (uint32_t i = 0; i < n; i++) {
            if (!CGDisplayIsBuiltin(panels[i])) continue;
            if (display) return 3;
            display = panels[i];
        }
        if (!display) return 4;
        void *lib = dlopen("/System/Library/PrivateFrameworks/SkyLight.framework/SkyLight",
                           RTLD_LAZY | RTLD_LOCAL);
        if (!lib) return 5;
        NSDictionary *(*capabilities)(CGDirectDisplayID) = dlsym(lib, "SLSDisplayGetCustomPresetInfo");
        CFDictionaryRef (*active)(CGDirectDisplayID) = dlsym(lib, "SLSDisplayCopyActivePreset");
        uint32_t (*count)(CGDirectDisplayID) = dlsym(lib, "SLSDisplayGetPresetCount");
        CFDictionaryRef (*preset)(CGDirectDisplayID, uint32_t) = dlsym(lib, "SLSDisplayCopyPreset");
        if (!capabilities || !active || !count || !preset) return 6;
        NSDictionary *info = capabilities(display);
        NSDictionary *cfg = CFBridgingRelease(active(display));
        if (![info isKindOfClass:NSDictionary.class] || ![cfg isKindOfClass:NSDictionary.class]) return 7;
        uint32_t slots = count(display);
        if (!slots || slots > 128) return 8;
        NSArray *keys = @[@"PresetValid", @"PresetOrigin", @"PresetEnableGlobalBacklight",
                          @"PresetPerceptualOptimization", @"PresetMaxSDRLuminance",
                          @"PresetMaxHDRLuminance", @"PresetSupportsUserCalibration",
                          @"PresetCalibrationSpace"];
        NSMutableArray *valid = [NSMutableArray array];
        uint32_t empty = 0, unreadable = 0;
        for (uint32_t i = 0; i < slots; i++) {
            NSDictionary *item = CFBridgingRelease(preset(display, i));
            if (![item isKindOfClass:NSDictionary.class] ||
                ![item[@"PresetValid"] isKindOfClass:NSNumber.class]) {
                unreadable++;
                continue;
            }
            if (![item[@"PresetValid"] boolValue]) {
                empty++;
                continue;
            }
            [valid addObject:@{@"slot":@(i), @"matches_active":@([item isEqual:cfg]),
                               @"properties":limited(item, keys)}];
        }
        NSDictionary *after = CFBridgingRelease(active(display));
        NSDictionary *out = @{
            @"device": @"Mac16,1 / 26D5036g", @"built_in":@YES,
            @"custom":limited(info, @[@"CustomPresetGlobalBacklight", @"CustomPresetSupportsPQ",
                                     @"CustomPresetSupportsHostToneMap", @"CustomPresetFullScreenLuminance",
                                     @"CustomPresetHDRLuminanceMax", @"CustomPresetSDRLuminanceMax"]),
            @"active":limited(cfg, keys), @"unchanged_during_query":@([after isEqual:cfg]),
            @"slots":@(slots), @"invalid":@(empty), @"unreadable":@(unreadable), @"valid":valid,
        };
        NSData *data = [NSJSONSerialization dataWithJSONObject:out
                                                      options:NSJSONWritingSortedKeys | NSJSONWritingPrettyPrinted
                                                        error:NULL];
        if (!data) return 9;
        fwrite(data.bytes, 1, data.length, stdout);
        putchar('\n');
    }
    return 0;
}
