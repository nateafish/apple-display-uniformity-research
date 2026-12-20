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
int main(int argc, const char **argv) {
    @autoreleasepool {
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyProhibited];
        [NSApp finishLaunching];
        NSScreen *screen=nil;
        for(NSScreen *s in NSScreen.screens)
            if(CGDisplayIsBuiltin([s.deviceDescription[@"NSScreenNumber"] unsignedIntValue])) screen=s;
        if(!screen || screen.frame.size.width!=1512 || screen.frame.size.height!=982) return 2;
        // Eight rows by eight columns. Optional controls extend the dark margins.
        BOOL controls = argc==2 && strcmp(argv[1],"--controls")==0;
        if(argc!=1 && !controls) return 4;
        NSRect box=NSMakeRect(NSMidX(screen.frame)-486,NSMaxY(screen.frame)-436,972,406);
        if(controls) box=NSMakeRect(NSMidX(screen.frame)-648,NSMaxY(screen.frame)-436,1296,406);
        NSWindow *win=[[NSWindow alloc] initWithContentRect:box styleMask:NSWindowStyleMaskBorderless
            backing:NSBackingStoreBuffered defer:NO];
        win.ignoresMouseEvents=YES;
        win.hasShadow=NO;
        win.opaque=YES;
        win.colorSpace=NSColorSpace.sRGBColorSpace;
        win.contentView.wantsLayer=YES;
        win.backgroundColor=[NSColor colorWithSRGBRed:.12 green:.12 blue:.12 alpha:1];
        CALayer *halves[2];
        for(int j=0;j<2;j++){
            halves[j]=[CALayer layer];
            halves[j].frame=CGRectMake(216+324*j,163,216,218);
            [win.contentView.layer addSublayer:halves[j]];
        }
        // 0 = reference, 1 = left, 2 = right, 3 = both.
        int sequence[] = {0,1,2,3,2,1,0,2,1,3,1,2,0};
        // 0 reference; 1/2 inner pair; 4/5 outer pair; 6 bottom reference; 7/8 bottom inner.
        int extended[]={0,1,2,4,5,0,5,4,2,1,0,6,8,7,6,7,8,6};
        int *steps=controls ? extended : sequence;
        unsigned n=controls ? sizeof(extended)/sizeof(int) : sizeof(sequence)/sizeof(int);
        for(unsigned i=0;i<n;i++){
            int label=steps[i];
            BOOL lower=label>=6;
            BOOL outer=label==4 || label==5;
            int state=lower ? label-6 : (outer ? label-3 : label);
            if(controls && lower && i && steps[i-1]<6)
                [win setFrameOrigin:NSMakePoint(box.origin.x,NSMaxY(screen.frame)-952)];
            [CATransaction begin];
            [CATransaction setDisableActions:YES];
            for(int j=0;j<2;j++){
                if(controls){
                    int dx=outer ? 324 : 54;
                    halves[j].frame=CGRectMake(648+(j ? dx : -dx-216), lower ? 55 : 163,216,218);
                }
                CGFloat a=(state & (1 << j)) ? .86 : .12;
                halves[j].backgroundColor=[NSColor colorWithSRGBRed:a green:a blue:a alpha:1].CGColor;
            }
            [CATransaction commit];
            if(!i) [win orderFrontRegardless];
            [win displayIfNeeded];
            [CATransaction flush];
            spin(.12);
            if(!(win.occlusionState & NSWindowOcclusionStateVisible)) return 3;
            printf("%d\n",label); fflush(stdout);
            spin(controls ? 3.28 : 3.05);
        }
        [win orderOut:nil];
    }
    return 0;
}
