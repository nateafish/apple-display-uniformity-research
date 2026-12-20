// Ordinary opaque test window, no focus, cursor, brightness or other app changes.
#import <AppKit/AppKit.h>
#import <QuartzCore/QuartzCore.h>
#import <unistd.h>
static void spin(double duration) {
    NSDate *end = [NSDate dateWithTimeIntervalSinceNow:duration];
    do {
        @autoreleasepool {
            NSEvent *event=[NSApp nextEventMatchingMask:NSEventMaskAny
                untilDate:[NSDate dateWithTimeIntervalSinceNow:.02]
                inMode:NSDefaultRunLoopMode dequeue:YES];
            if(event) [NSApp sendEvent:event];
            [NSApp updateWindows];
        }
    } while (end.timeIntervalSinceNow>0);
}
int main(void) {
    @autoreleasepool {
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyProhibited];
        [NSApp finishLaunching];
        NSScreen *screen=nil;
        for(NSScreen *s in NSScreen.screens)
            if(CGDisplayIsBuiltin([s.deviceDescription[@"NSScreenNumber"] unsignedIntValue])) screen=s;
        if(!screen || screen.frame.size.width!=1512 || screen.frame.size.height!=982) return 2;
        // Rows approx 2..13, columns 16..39. Leave a margin for optical spreading.
        NSRect box=NSMakeRect(NSMidX(screen.frame)-324,NSMaxY(screen.frame)-382,648,328);
        NSWindow *win=[[NSWindow alloc] initWithContentRect:box styleMask:NSWindowStyleMaskBorderless
            backing:NSBackingStoreBuffered defer:NO];
        win.ignoresMouseEvents=YES;
        win.hasShadow=NO;
        win.opaque=YES;
        win.colorSpace=NSColorSpace.sRGBColorSpace;
        win.contentView.wantsLayer=YES;
        CALayer *halves[2];
        for(int j=0;j<2;j++){
            halves[j]=[CALayer layer];
            halves[j].frame=CGRectMake(324*j,0,324,328);
            [win.contentView.layer addSublayer:halves[j]];
        }
        double values[][2]={{.82,.22},{.22,.82},{.82,.82},{.52,.52},{.82,.82}};
        for(int i=0;i<5;i++){
            [CATransaction begin];
            [CATransaction setDisableActions:YES];
            for(int j=0;j<2;j++){
                CGFloat a=values[i][j];
                halves[j].backgroundColor=[NSColor colorWithSRGBRed:a green:a blue:a alpha:1].CGColor;
            }
            [CATransaction commit];
            if(!i) [win orderFrontRegardless];
            [win displayIfNeeded];
            [CATransaction flush];
            spin(1.5);
            if(!(win.occlusionState & NSWindowOcclusionStateVisible)) return 3;
            puts("start"); fflush(stdout);
            spin(2.3);
            puts("end"); fflush(stdout);
        }
        [win orderOut:nil];
    }
    return 0;
}
