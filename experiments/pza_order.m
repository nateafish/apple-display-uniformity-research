// Change only this short-lived test window's position in the compositor.
// No capture, app activation, input monitoring, display controls or hardware access.
#import <AppKit/AppKit.h>
#import <QuartzCore/QuartzCore.h>
#import <unistd.h>
#import <poll.h>
#import <signal.h>

enum { ScreenWidth = 1512, ScreenHeight = 982, ScreenScale = 2, PatchWidth = 216 };
static const CGFloat Background = .12, BrightPatch = .86;

typedef struct { int width, height, top, dx, patchTop, patchHeight; } Geometry;

static Geometry geometry(BOOL lower) {
    return lower ? (Geometry){1404, 300, 652, 432, 764, 163}
                 : (Geometry){972, 406, 40, 54, 55, 218};
}

static void describeRegion(Geometry g) {
    printf("{\"window\":[%d,%d,%d,%d],\"left\":[%d,%d,%d,%d],\"right\":[%d,%d,%d,%d]}",
           (ScreenWidth - g.width) / 2, g.top, g.width, g.height,
           ScreenWidth / 2 - g.dx - PatchWidth, g.patchTop, PatchWidth, g.patchHeight,
           ScreenWidth / 2 + g.dx, g.patchTop, PatchWidth, g.patchHeight);
}

static void describe(void) {
    printf("{\"screen_points\":[%d,%d],\"scale\":%d,\"color_space\":\"sRGB\","
           "\"background\":%.2f,\"bright_patch\":%.2f,\"near_notch\":",
           ScreenWidth, ScreenHeight, ScreenScale, Background, BrightPatch);
    describeRegion(geometry(NO));
    printf(",\"lower_outer\":");
    describeRegion(geometry(YES));
    puts("}");
}

static void spin(double duration) {
    NSDate *end = [NSDate dateWithTimeIntervalSinceNow:duration];
    do {
        @autoreleasepool {
            NSEvent *e = [NSApp nextEventMatchingMask:NSEventMaskAny
                untilDate:[NSDate dateWithTimeIntervalSinceNow:.016]
                inMode:NSDefaultRunLoopMode dequeue:YES];
            if (e) [NSApp sendEvent:e];
            [NSApp updateWindows];
        }
    } while (end.timeIntervalSinceNow > 0);
}

// CG lists in front-to-back order. Only report relative order, opacity,
// expected geometry and the number of other windows overlapping the two patches.
static BOOL inspect(NSWindow *win, int target, CGRect screen, CGRect box, CGRect roi) {
    NSArray *items = CFBridgingRelease(CGWindowListCopyWindowInfo(
        kCGWindowListOptionOnScreenOnly | kCGWindowListExcludeDesktopElements, kCGNullWindowID));
    int overlay = -1, own = -1, count = 0, foreign = 0, index = 0;
    double alpha = -1;
    BOOL correct = NO;
    for (NSDictionary *d in items) {
        CGRect r;
        int pid = [d[(id)kCGWindowOwnerPID] intValue];
        int layer = [d[(id)kCGWindowLayer] intValue];
        int n = [d[(id)kCGWindowNumber] intValue];
        double a = [d[(id)kCGWindowAlpha] doubleValue];
        if (!CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)d[(id)kCGWindowBounds], &r)) return NO;
        if (pid == target && layer == CGWindowLevelForKey(kCGMaximumWindowLevelKey)
            && CGRectEqualToRect(r, screen) && a > 0) {
            overlay = index; count++; alpha = a;
        } else if (pid == getpid() && n == win.windowNumber) {
            own = index; correct = CGRectEqualToRect(r, box) && layer == win.level && a == 1;
        } else if (own < 0 && a > 0 && CGRectIntersectsRect(roi, r)) {
            foreign++;
        }
        index++;
    }
    if (own < 0 || count != 1 || !correct || win.isKeyWindow || NSApp.isActive
        || !(win.occlusionState & NSWindowOcclusionStateVisible)) {
        fprintf(stderr,"window check failed, test=%d overlay_count=%d geometry=%d active=%d\n",
                own>=0,count,correct,NSApp.isActive);
        return NO;
    }
    printf("%c %.3f %d\n", own < overlay ? 'F' : 'B',alpha,foreign);
    fflush(stdout);
    return YES;
}

int main(int argc, const char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--describe")) {
        describe();
        return 0;
    }
    @autoreleasepool {
        if (argc != 3) return 2;
        int target = atoi(argv[1]);
        BOOL lower = !strcmp(argv[2],"lower");
        if (target <= 0 || (!lower && strcmp(argv[2],"near"))) return 2;
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyProhibited];
        [NSApp finishLaunching];
        NSScreen *screen = nil;
        for (NSScreen *s in NSScreen.screens) {
            if (CGDisplayIsBuiltin([s.deviceDescription[@"NSScreenNumber"] unsignedIntValue])) screen = s;
        }
        if (!screen || screen.frame.size.width != ScreenWidth || screen.frame.size.height != ScreenHeight
            || screen.backingScaleFactor != ScreenScale) return 3;
        CGDirectDisplayID did = [screen.deviceDescription[@"NSScreenNumber"] unsignedIntValue];
        CGRect whole = CGDisplayBounds(did);
        if (whole.size.width != ScreenWidth || whole.size.height != ScreenHeight || !CGDisplayIsActive(did)) return 3;
        Geometry g = geometry(lower);
        int width = g.width, height = g.height, top = g.top, dx = g.dx;
        int patchTop = g.patchTop, patchH = g.patchHeight;
        NSRect rect = NSMakeRect(NSMidX(screen.frame)-width/2,NSMaxY(screen.frame)-top-height,width,height);
        CGRect box = CGRectMake(CGRectGetMidX(whole)-width/2,CGRectGetMinY(whole)+top,width,height);
        CGRect roi = CGRectMake(CGRectGetMidX(whole)-dx-PatchWidth,CGRectGetMinY(whole)+patchTop,
                               2*(dx+PatchWidth),patchH);
        NSWindow *win = [[NSWindow alloc] initWithContentRect:rect styleMask:NSWindowStyleMaskBorderless
            backing:NSBackingStoreBuffered defer:NO];
        win.ignoresMouseEvents = YES;
        win.hasShadow = NO;
        win.opaque = YES;
        win.colorSpace = NSColorSpace.sRGBColorSpace;
        win.contentView.wantsLayer = YES;
        win.backgroundColor = [NSColor colorWithSRGBRed:Background green:Background blue:Background alpha:1];
        CALayer *patches[2];
        if (win.contentView.isFlipped || win.contentView.layer.geometryFlipped) return 4;
        for (int j = 0; j < 2; j++) {
            patches[j] = [CALayer layer];
            patches[j].frame = CGRectMake(width/2 + (j ? dx : -dx-PatchWidth),
                                           top+height-patchTop-patchH,PatchWidth,patchH);
            [win.contentView.layer addSublayer:patches[j]];
        }
        // No controller, closed pipe, or elapsed wall-time limit => immediate exit.
        alarm(55);
        BOOL started = NO;
        char previous = 0;
        struct pollfd f = {.fd=STDIN_FILENO,.events=POLLIN};
        while (1) {
            NSDate *end = [NSDate dateWithTimeIntervalSinceNow:5];
            while (!poll(&f,1,0) && end.timeIntervalSinceNow > 0) spin(.012);
            if (end.timeIntervalSinceNow <= 0) return 5;
            char c;
            if (read(STDIN_FILENO,&c,1) != 1 || c == 'Q') break;
            if (c != '?') {
                if (!strchr("blrBLR",c)) return 6;
                char order = isupper(c) ? 'F' : 'B';
                if (order != previous) {
                    win.level = order == 'F' ? CGWindowLevelForKey(kCGMaximumWindowLevelKey) : CGWindowLevelForKey(kCGMaximumWindowLevelKey)-1;
                }
                [CATransaction begin];
                [CATransaction setDisableActions:YES];
                for (int j=0; j<2; j++) {
                    CGFloat a = tolower(c) == (j ? 'r' : 'l') ? BrightPatch : Background;
                    patches[j].backgroundColor = [NSColor colorWithSRGBRed:a green:a blue:a alpha:1].CGColor;
                }
                [CATransaction commit];
                if (order != previous) [win orderFrontRegardless];
                [win displayIfNeeded];
                [CATransaction flush];
                spin(.18);
                previous = order;
                started = YES;
            }
            if (!NSEqualRects(win.frame,rect) || !NSEqualSizes(win.contentView.bounds.size, rect.size)
                || !NSEqualSizes(win.contentView.layer.bounds.size, rect.size)) return 8;
            if (!started || !inspect(win,target,whole,box,roi)) return 7;
        }
        [win orderOut:nil];
    }
    return 0;
}
