// Reuse the handoff's exact material, patch drawing and matrix factory.
#define main handoff_main
#include "own-window-rgb-probe.m"
#undef main
#import <ScreenCaptureKit/ScreenCaptureKit.h>
#import <unistd.h>
#import <sys/select.h>
#import <libproc.h>
#import <sys/resource.h>

static void spin(double seconds) {
    NSDate *until=[NSDate dateWithTimeIntervalSinceNow:seconds];
    do {
        @autoreleasepool {
            NSEvent *e=[NSApp nextEventMatchingMask:NSEventMaskAny
                untilDate:[NSDate dateWithTimeIntervalSinceNow:.01]
                inMode:NSDefaultRunLoopMode dequeue:YES];
            if(e) [NSApp sendEvent:e];
            [NSApp updateWindows];
        }
    } while (until.timeIntervalSinceNow>0);
}

// No snapshots or scheduled repaints during these intervals. Counters
// cover the test overlay process, not the source, compositor or GPU.
static BOOL idle(int step,int mode) {
    struct rusage_info_v4 before={0},after={0};
    if(proc_pid_rusage(getpid(),RUSAGE_INFO_V4,(rusage_info_t *)&before))return NO;
    double start=CACurrentMediaTime();
    NSDate *end=[NSDate dateWithTimeIntervalSinceNow:4];
    while(end.timeIntervalSinceNow>0) @autoreleasepool {
        NSEvent *e=[NSApp nextEventMatchingMask:NSEventMaskAny untilDate:end
            inMode:NSDefaultRunLoopMode dequeue:YES];
        if(e)[NSApp sendEvent:e];
    }
    double elapsed=CACurrentMediaTime()-start;
    if(proc_pid_rusage(getpid(),RUSAGE_INFO_V4,(rusage_info_t *)&after))return NO;
    double cpu=(after.ri_user_time-before.ri_user_time+after.ri_system_time-before.ri_system_time)*1e-9;
    printf("%d,%d,%.4f,%.5f,%.3f,%.3f\n",step,mode,elapsed,100*cpu/elapsed,
           before.ri_phys_footprint/1048576.,after.ri_phys_footprint/1048576.);
    fflush(stdout);
    return YES;
}

static SCContentFilter *pairFilter(CGWindowID src,pid_t pid,NSWindow *top,CGDirectDisplayID screen) {
    __block SCContentFilter *filter=nil;
    __block BOOL done=NO;
    [SCShareableContent getShareableContentExcludingDesktopWindows:YES onScreenWindowsOnly:YES
        completionHandler:^(SCShareableContent *s,NSError *err) {
        dispatch_async(dispatch_get_main_queue(),^{
            if(err) fprintf(stderr,"content error %ld\n",(long)err.code);
            NSMutableArray *pair=[NSMutableArray array];
            for(SCWindow *w in s.windows)
                if((w.owningApplication.processID==pid && w.windowID==src) ||
                   (w.owningApplication.processID==getpid() && w.windowID==top.windowNumber))
                    [pair addObject:w];
            for(SCDisplay *d in s.displays)
                if(d.displayID==screen && pair.count==2) {
                    filter=[[SCContentFilter alloc] initWithDisplay:d includingWindows:pair];
                    filter.includeMenuBar=NO;
                }
            done=YES;
        });
    }];
    for(int i=0;i<100 && !done;i++) spin(.03);
    return filter;
}

static BOOL unobstructed(CGWindowID src,pid_t pid,NSArray<NSWindow *> *hosts,CGRect global) {
    NSArray *windows=CFBridgingRelease(CGWindowListCopyWindowInfo(kCGWindowListOptionOnScreenOnly,kCGNullWindowID));
    NSMutableSet *seen=[NSMutableSet set];
    for(NSDictionary *w in windows) {
        CGRect b;
        if(!CGRectMakeWithDictionaryRepresentation((__bridge CFDictionaryRef)w[(id)kCGWindowBounds],&b))return NO;
        if(!CGRectIntersectsRect(global,b))continue;
        NSInteger n=[w[(id)kCGWindowNumber] integerValue];
        BOOL ours=NO;
        for(NSWindow *host in hosts)if(n==host.windowNumber && CGRectEqualToRect(b,global)){
            [seen addObject:@(n)];ours=YES;break;
        }
        if(ours)continue;
        if(n==src)return seen.count==hosts.count && CGRectEqualToRect(b,global) && [w[(id)kCGWindowOwnerPID] intValue]==pid;
        if([w[(id)kCGWindowAlpha] doubleValue]==0)continue;
        if([w[(id)kCGWindowOwnerName] isEqualToString:@"NotchBalance"] &&
           [w[(id)kCGWindowSharingState] intValue]==kCGWindowSharingNone) continue;
        fprintf(stderr,"intersection level %d sharing %d alpha %.2f\n",[w[(id)kCGWindowLayer] intValue],[w[(id)kCGWindowSharingState] intValue],[w[(id)kCGWindowAlpha] doubleValue]);
        return NO;
    }
    return NO;
}

static BOOL sample(SCContentFilter *f, CGRect rect,int step,int mode,BOOL (^clear)(void)) {
    SCStreamConfiguration *cfg=[SCStreamConfiguration new];
    cfg.width=1120;cfg.height=672;cfg.showsCursor=NO;
    cfg.sourceRect=rect;cfg.ignoreShadowsDisplay=YES;cfg.includeChildWindows=NO;
    cfg.colorSpaceName=kCGColorSpaceSRGB;
    __block NSData *data=nil;
    __block BOOL done=NO;
    void (^readout)(CGImageRef,NSError *)=^(CGImageRef im,NSError *err) {
        NSMutableData *tmp=nil;
        if(err) fprintf(stderr,"sample error %ld\n",(long)err.code);
        if(im && CGImageGetWidth(im)==1120 && CGImageGetHeight(im)==672) {
            tmp=[NSMutableData dataWithLength:2*1120*672*4];
            for(int i=0;i<2;i++){
            CGColorSpaceRef cs=CGColorSpaceCreateWithName(i?kCGColorSpaceDisplayP3:kCGColorSpaceSRGB);
            CGContextRef ctx=CGBitmapContextCreate((uint8_t *)tmp.mutableBytes+i*1120*672*4,1120,672,8,1120*4,cs,
                (CGBitmapInfo)kCGImageAlphaPremultipliedLast|kCGBitmapByteOrder32Big);
            CGContextDrawImage(ctx,CGRectMake(0,0,1120,672),im);
            CGContextRelease(ctx);CGColorSpaceRelease(cs);
            }
        }
        dispatch_async(dispatch_get_main_queue(),^{ data=tmp; done=YES; });
    };
    if(!clear())return NO;
    if(f)[SCScreenshotManager captureImageWithFilter:f configuration:cfg completionHandler:readout];
    else [SCScreenshotManager captureImageInRect:rect completionHandler:readout];
    for(int i=0;i<100 && !done;i++) spin(.03);
    if(!data || !clear()) return NO;
    const uint8_t *buf=data.bytes;
    for(int half=0;half<2;half++) for(int j=0;j<8;j++) for(int col=0;col<(j<6?3:1);col++) {
        int x=j<6?half*560+80+200*col:468+half*96+8*(j-6);
        int y=j<6?616-j*112:12;
        double sum[8]={};
        for(int dy=-2;dy<2;dy++)for(int dx=-2;dx<2;dx++)
            for(int c=0;c<8;c++)sum[c]+=buf[4*((y+dy)*1120+x+dx)+c%4+(c/4)*1120*672*4]/16.;
        printf("%d,%s,%d,%d,%d,%d,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f\n",step,f?"pair":"rect",mode,half,j,col,sum[0],sum[1],sum[2],sum[3],sum[4],sum[5],sum[6]);
    }
    fflush(stdout);
    return YES;
}

// A three-step spatial opacity control in each half. Coordinates in points.
static CALayer *steps(CGRect bounds) {
    CALayer *out=[CALayer layer];out.frame=bounds;
    for(int i=1;i<3;i++) {
        CALayer *patch=[CALayer layer];
        patch.frame=CGRectMake(90*i,0,i==1?90:100,336);
        patch.backgroundColor=NSColor.blackColor.CGColor;patch.opacity=.5*i;
        [out addSublayer:patch];
    }
    return out;
}

// An 8-bit map in top-left image coordinates. At the 6 horizontal
// sample sites it is a ramp for R, reversed for G, and a saddle for B.
static CALayer *bitmap(int c,int mode,const float *map) {
    const int w=560,h=336;
    NSMutableData *data=[NSMutableData dataWithLength:w*h*4];
    uint8_t *buf=data.mutableBytes;
    for(int y=0;y<h;y++)for(int x=0;x<w;x++){
        double u=(x+.5)/w,v=(y+.5)/h;
        double t[3]={u,1-u,u*v+(1-u)*(1-v)};
        double a=t[c];
        if(map) {
            const float *d=map+3*(y*w+x);
            double depth=mode==31?.25:.5;
            double remaining=depth;
            for(int j=c+1;j<3;j++)remaining-=d[j];
            a=mode==30?d[1]:d[c]/remaining;
        }else if(mode>=20) {
            // 50% per-channel filter depth. The requested losses are
            // .20*u, .15*(1-u), .25*t[2]. Their weights sum to <= .9.
            double w[3]={.40*t[0],.30*t[1],.50*t[2]};
            double remaining=1;
            if(mode==21)for(int j=c+1;j<3;j++)remaining-=w[j];
            if(mode==22)for(int j=0;j<c;j++)remaining-=w[j];
            a=w[c]/remaining;
            if(!(a>=0 && a<=1))abort();
        }
        buf[4*(y*w+x)+3]=(uint8_t)lround(255*a);
    }
    CGColorSpaceRef cs=CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    CGDataProviderRef provider=CGDataProviderCreateWithCFData((__bridge CFDataRef)data);
    CGImageRef img=CGImageCreate(w,h,8,32,w*4,cs,(CGBitmapInfo)kCGImageAlphaPremultipliedLast|
        kCGBitmapByteOrder32Big,provider,NULL,false,kCGRenderingIntentDefault);
    CALayer *l=[CALayer layer];l.frame=CGRectMake(0,0,w,h);l.contents=(__bridge id)img;
    CGImageRelease(img);CGDataProviderRelease(provider);CGColorSpaceRelease(cs);
    return l;
}

static BOOL configure(CALayer *b,id mat,CALayer *mask,BOOL clean,BOOL full) {
    if(!mat || !b || ![b respondsToSelector:NSSelectorFromString(@"setScale:")])return NO;
    if(clean)for(CALayer *sib in b.superlayer.sublayers)if(sib!=b)sib.hidden=YES;
    if(full)[b setValue:@1.0 forKey:@"scale"];
    b.masksToBounds=YES;b.filters=@[mat];b.mask=mask;
    return YES;
}

int main(int argc,const char **argv) { @autoreleasepool {
    BOOL bench=argc==3&&!strcmp(argv[1],"--bench");
    BOOL photo=argc==3&&!strcmp(argv[1],"--photo");
    BOOL grid=photo || bench || (argc==3&&!strcmp(argv[1],"--map"));
    BOOL sourceOnly=argc==2&&(!strcmp(argv[1],"--source")||!strcmp(argv[1],"--notch-source"));
    NSData *map=nil;
    if(grid){
        map=[NSData dataWithContentsOfFile:[NSString stringWithUTF8String:argv[2]]];
        if(map.length!=560*336*3*sizeof(float))return 10;
        const float *p=map.bytes;
        for(int i=0;i<560*336*3;i+=3)
            if(!(p[i]>=0 && p[i+1]>=0 && p[i+2]>=0 && p[i]+p[i+1]+p[i+2]<.249))return 10;
    }
    BOOL weighted=argc==2&&!strcmp(argv[1],"--weighted");
    BOOL panels=argc==2&&!strcmp(argv[1],"--panels");
    BOOL rgb=grid || weighted || panels || (argc==2&&!strcmp(argv[1],"--rgb"));
    BOOL split=rgb || (argc==2&&!strcmp(argv[1],"--split"));
    if(!sourceOnly && !bench && !photo && ((!split && (argc!=2 || strcmp(argv[1],"--own-pair"))) || !CGPreflightScreenCaptureAccess())) {
        fprintf(stderr,"Requires --own-pair, --split, --rgb, --weighted --panels or --map FILE and existing snapshot access. Use --bench FILE or --photo FILE without capture.\n"); return 2;
    }
    [NSApplication.sharedApplication setActivationPolicy:NSApplicationActivationPolicyAccessory];
    [NSApp finishLaunching];
    NSScreen *screen=nil;
    CGDirectDisplayID sid=0;
    for(NSScreen *s in NSScreen.screens) {
        CGDirectDisplayID n=[s.deviceDescription[@"NSScreenNumber"] unsignedIntValue];
        if(CGDisplayIsBuiltin(n) && CGDisplayIsActive(n) && !CGDisplayIsAsleep(n)) {screen=s;sid=n;break;}
    }
    if(!screen || screen.backingScaleFactor!=2 || NSWidth(screen.frame)<680 || NSHeight(screen.frame)<520)return 3;
    NSRect r=NSMakeRect(NSMinX(screen.frame)+120,NSMinY(screen.frame)+160,560,336);
    BOOL notch=grid || (sourceOnly && !strcmp(argv[1],"--notch-source"));
    if(notch) {
        if(NSWidth(screen.frame)!=1512 || NSHeight(screen.frame)!=982 || screen.safeAreaInsets.top>40)return 3;
        r.origin=NSMakePoint(NSMidX(screen.frame)-280,NSMaxY(screen.frame)-376);
    }
    NSWindow *(^window)(void)=^{
        NSPanel *w=[[NSPanel alloc] initWithContentRect:r styleMask:NSWindowStyleMaskBorderless|NSWindowStyleMaskNonactivatingPanel backing:NSBackingStoreBuffered defer:NO];
        w.animationBehavior=NSWindowAnimationBehaviorNone;w.hasShadow=NO;w.ignoresMouseEvents=YES;
        w.level=NSStatusWindowLevel;w.hidesOnDeactivate=NO;w.movable=NO;w.releasedWhenClosed=NO;
        return (NSWindow *)w;
    };
    NSWindow *src=nil;
    NSTask *child=nil;
    CGWindowID sourceID=0;
    pid_t pid=getpid();
    if(split) {
        child=[NSTask new];child.executableURL=NSBundle.mainBundle.executableURL;
        child.arguments=grid?@[@"--notch-source"]:@[@"--source"];
        NSPipe *pipe=[NSPipe pipe];child.standardOutput=pipe;
        if(![child launchAndReturnError:nil])return 4;
        NSData *d=[pipe.fileHandleForReading readDataOfLength:sizeof(sourceID)];
        if(d.length!=sizeof(sourceID))return 4;
        [d getBytes:&sourceID length:sizeof(sourceID)];
        pid=child.processIdentifier;
    }else{
        src=window();
        src.contentView=[[PatchView alloc] initWithFrame:NSMakeRect(0,0,560,336)];
        [src orderFrontRegardless];spin(.3);
        if(!NSEqualRects(src.frame,r)||!src.opaque)return 4;
        sourceID=(CGWindowID)src.windowNumber;
        if(sourceOnly){
            fwrite(&sourceID,sizeof(sourceID),1,stdout);fflush(stdout);
            pid_t parent=getppid();
            for(int i=0;i<1500 && parent>1 && getppid()==parent;i++)spin(.1);
            [src orderOut:nil];return 0;
        }
    }
    NSWindow *top=window();
    top.contentView=[[NSView alloc] initWithFrame:NSMakeRect(0,0,560,336)];
    top.opaque=NO;top.backgroundColor=NSColor.clearColor;
    NSVisualEffectView *left=effect(NSMakeRect(0,0,280,336)),*right=effect(NSMakeRect(280,0,280,336));
    NSMutableArray<NSVisualEffectView *> *planes=[NSMutableArray array];
    NSMutableArray<NSWindow *> *hosts=[NSMutableArray arrayWithObject:top];
    if(rgb){
        for(int c=0;c<3;c++){
            if(panels && c){
                NSWindow *extra=window();extra.opaque=NO;extra.backgroundColor=NSColor.clearColor;
                [hosts addObject:extra];
            }
            NSVisualEffectView *v=effect(top.contentView.bounds);
            [hosts.lastObject.contentView addSubview:v];[planes addObject:v];
        }
    }else{
        [top.contentView addSubview:left];[top.contentView addSubview:right];
    }
    NSInteger below=sourceID;
    for(NSWindow *host in hosts){
        [host orderWindow:NSWindowAbove relativeTo:below];below=host.windowNumber;
    }
    spin(.6);
    if(!NSEqualRects(top.frame,r))return 4;
    SCContentFilter *filter=rgb?nil:pairFilter(sourceID,pid,top,sid);
    if(!rgb && !filter){fprintf(stderr,"No exact pair\n");return 5;}
    NSRect rect=NSMakeRect(NSMinX(r)-NSMinX(screen.frame),NSMaxY(screen.frame)-NSMaxY(r),560,336);
    CGRect global=CGRectOffset(rect,CGDisplayBounds(sid).origin.x,CGDisplayBounds(sid).origin.y);
    BOOL (^clear)(void)=^{return unobstructed(sourceID,pid,hosts,global);};
    if(!photo)puts(bench?"step,mode,seconds,cpu_pct_one_core,mib_start,mib_end":"step,path,mode,half,patch,col,r,g,b,a,p3r,p3g,p3b");
    int step=0;
    NSArray *sequence=photo?@[@0,@30,@31,@31,@30,@31,@30,@30,@31,@0]:bench?@[@30,@31,@31,@30]:grid?@[@0,@10,@30,@31,@32,@0]:weighted?@[@0,@10,@23,@20,@21,@22,@10,@0]:rgb?@[@0,@10,@11,@12,@13,@14,@15,@16,@17,@18,@19,@10,@0]:
                          @[@0,@1,@2,@3,@4,@5,@6,@7,@6,@4,@0];
    for(NSNumber *m in sequence) @autoreleasepool {
        int mode=m.intValue;
        left.hidden=mode==0;right.hidden=mode==0||mode==5;
        spin(.32);
        if(rgb){
            // 10 identity; 11..13 isolated full; 14 full stack;
            // 15..17 isolated masked; 18 masked stack; 19 reversed stack.
            int solo=mode>=11&&mode<=13?mode-11:mode>=15&&mode<=17?mode-15:-1;
            if(mode==23)solo=0;
            if(grid)for(CALayer *layer in [top.contentView.layer.sublayers copy])
                if([layer.name isEqualToString:@"black-control"])[layer removeFromSuperlayer];
            if(mode==30){
                // Plain black overlay control. The same bitmap acts as alpha.
                CALayer *layer=bitmap(0,30,map.bytes);
                layer.name=@"black-control";top.contentView.wantsLayer=YES;
                [top.contentView.layer addSublayer:layer];
            }
            if(mode==19 && panels) {
                below=sourceID;
                for(NSWindow *host in hosts.reverseObjectEnumerator) {
                    [host orderWindow:NSWindowAbove relativeTo:below];below=host.windowNumber;
                }
            }else if(mode==19 || mode==22)for(NSVisualEffectView *v in planes.reverseObjectEnumerator){
                [v removeFromSuperview];[top.contentView addSubview:v];
            }
            for(int c=0;c<3;c++)planes[c].hidden=mode==0||mode==30||(solo>=0&&solo!=c);
            spin(.32);
            for(int c=0;c<3;c++)if(!planes[c].hidden){
                id mat=mode==10?matrix(1,1,1):matrix(c==0?.80:1,c==1?.85:1,c==2?.75:1);
                if(mode>=20)mat=mode==23?matrix(.8,.85,.75):matrix(c==0?.5:1,c==1?.5:1,c==2?.5:1);
                if(mode==31)mat=matrix(c==0?.75:1,c==1?.75:1,c==2?.75:1);
                CALayer *mask=(mode>=15 && mode!=23)?bitmap(c,mode,map.bytes):nil;
                if(!configure(backdrop(planes[c].layer),mat,mask,YES,YES))return 7;
            }
        }else for(int k=0;k<2;k++){
            NSVisualEffectView *v=k?right:left;
            if(v.hidden)continue;
            CALayer *b=backdrop(v.layer);
            if(!b || ![b respondsToSelector:NSSelectorFromString(@"setScale:")])return 6;
            if(mode==1)fprintf(stderr,"original filters=%lu siblings=%lu scale=%g\n",
                b.filters.count,b.superlayer.sublayers.count-1,[[b valueForKey:@"scale"] doubleValue]);
            if(mode>=2){
                id mat=mode<=4?matrix(1,1,1):k?matrix(.8,1,.9):matrix(.9,1,.8);
                if(!configure(b,mat,mode==7?steps(b.bounds):nil,mode>=3,mode>=4))return 7;
            }
        }
        [CATransaction flush];spin(1.05);
        if(photo){
            // No capture. Stay on each patch until Return or a 12 s timeout.
            if(!clear())return 9;
            fprintf(stderr,"Frame %d/10: %s. Return: next. Ctrl+C: stop. Auto 12s.\n",
                step+1,mode==0?"reference":mode==30?"black":"RGB");
            double until=CACurrentMediaTime()+12;
            while(CACurrentMediaTime()<until){
                fd_set ready;FD_ZERO(&ready);FD_SET(STDIN_FILENO,&ready);
                struct timeval tv={0,0};
                if(select(1,&ready,NULL,NULL,&tv)>0){
                    char ch;
                    if(read(STDIN_FILENO,&ch,1)!=1)return 12;
                    if(ch=='\n')break;
                }
                spin(.08);
            }
        }else if(bench){ if(!idle(step,mode))return 11; }
        else if((!rgb && !sample(filter,rect,step,mode,clear)) || !sample(nil,global,step,mode,clear))return 8;
        step++;
    }
    for(NSWindow *host in hosts)[host orderOut:nil];
    [src orderOut:nil];
    if(child.running){[child terminate];[child waitUntilExit];}
    return 0;
} }
