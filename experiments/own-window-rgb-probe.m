// Controlled on-screen probe. Two ordinary windows owned by this process.
// No screen capture, global event interception, display settings, or IOKit.
#import <AppKit/AppKit.h>
#import <QuartzCore/QuartzCore.h>
#import <objc/message.h>

// Local SPI shape documented in WebKit's QuartzCoreSPI.h, QuartzCore is optional.
typedef struct CAColorMatrix {
    float m11,m12,m13,m14,m15,m21,m22,m23,m24,m25;
    float m31,m32,m33,m34,m35,m41,m42,m43,m44,m45;
} CAColorMatrix;

static CALayer *backdrop(CALayer *layer) {
    if (!layer) return nil;
    Class cls = NSClassFromString(@"CABackdropLayer");
    if (cls && [layer isKindOfClass:cls]) return layer;
    for (CALayer *child in layer.sublayers) {
        CALayer *hit = backdrop(child);
        if (hit) return hit;
    }
    return nil;
}
static id matrix(float r,float g,float b) {
    Class cls=NSClassFromString(@"CAFilter");
    SEL make=NSSelectorFromString(@"filterWithType:");
    SEL box=NSSelectorFromString(@"valueWithCAColorMatrix:");
    if (![cls respondsToSelector:make] || ![NSValue respondsToSelector:box]) return nil;
    CAColorMatrix m={r,0,0,0,0, 0,g,0,0,0, 0,0,b,0,0, 0,0,0,1,0};
    id filter=((id(*)(id,SEL,id))objc_msgSend)(cls,make,@"colorMatrix");
    id boxed=((id(*)(id,SEL,CAColorMatrix))objc_msgSend)([NSValue class],box,m);
    [filter setValue:boxed forKey:@"inputColorMatrix"];
    return filter;
}
@interface PatchView:NSView
@end
@implementation PatchView
- (BOOL)isOpaque {return YES;}
- (void)drawRect:(NSRect)dirty {
    NSArray<NSColor *> *colors=@[NSColor.blackColor,
        [NSColor colorWithSRGBRed:.25 green:.25 blue:.25 alpha:1],
        [NSColor colorWithSRGBRed:.55 green:.55 blue:.55 alpha:1],
        [NSColor colorWithSRGBRed:.80 green:.80 blue:.80 alpha:1],
        [NSColor colorWithSRGBRed:.65 green:.15 blue:.35 alpha:1],
        [NSColor colorWithSRGBRed:.15 green:.35 blue:.65 alpha:1]];
    NSRect r=self.bounds;
    for (NSUInteger i=0;i<colors.count;i++) {
        [colors[i] setFill];
        NSRectFill(NSMakeRect(0,round(i*r.size.height/6),r.size.width,
                             round((i+1)*r.size.height/6)-round(i*r.size.height/6)));
    }
    // Sharp asymmetric witness. Measure uniform regions away from this strip.
    for (int i=0;i<24;i++) {
        [(i%2 ? NSColor.whiteColor : NSColor.blackColor) setFill];
        NSRectFill(NSMakeRect(NSMidX(r)-48+i*4,NSHeight(r)-10,4,8));
    }
    [NSColor.whiteColor setFill];
    NSRectFill(NSMakeRect(16,NSHeight(r)-24,6,5));
}
@end
static NSVisualEffectView *effect(NSRect r) {
    NSVisualEffectView *v=[[NSVisualEffectView alloc] initWithFrame:r];
    v.blendingMode=NSVisualEffectBlendingModeBehindWindow;
    v.material=NSVisualEffectMaterialUnderWindowBackground;
    v.state=NSVisualEffectStateActive;
    v.wantsLayer=YES;
    v.layer.masksToBounds=YES;
    return v;
}
// Verify only detached objects. Does not create an NSApplication or commit to a window.
static int checkDetachedMatrices(Class layerClass) {
    @try {
        CALayer *l=[[layerClass alloc] init], *r=[[layerClass alloc] init];
        id lf=matrix(.9,1,.8), rf=matrix(.8,1,.9);
        if (!lf || !rf) {fputs("matrix factory/boxing unavailable\n",stderr);return 1;}
        l.filters=@[lf]; r.filters=@[rf];
        NSValue *lv=[l.filters.firstObject valueForKey:@"inputColorMatrix"];
        NSValue *rv=[r.filters.firstObject valueForKey:@"inputColorMatrix"];
        if (!lv || !rv) {fputs("no matrix readback\n",stderr);return 1;}
        NSUInteger ls=0,rs=0;
        NSGetSizeAndAlignment(lv.objCType,&ls,NULL);
        NSGetSizeAndAlignment(rv.objCType,&rs,NULL);
        if(ls!=sizeof(CAColorMatrix)||rs!=sizeof(CAColorMatrix)) {
            fprintf(stderr,"matrix layout mismatch: %lu / %lu bytes\n",(unsigned long)ls,(unsigned long)rs);
            return 1;
        }
        CAColorMatrix lm={0},rm={0};
        [lv getValue:&lm size:sizeof(lm)];[rv getValue:&rm size:sizeof(rm)];
        printf("Detached %s: %.3f %.3f %.3f / %.3f %.3f %.3f\n",class_getName(layerClass),lm.m11,lm.m22,lm.m33,rm.m11,rm.m22,rm.m33);
        const CAColorMatrix el={.9,0,0,0,0, 0,1,0,0,0, 0,0,.8,0,0, 0,0,0,1,0};
        const CAColorMatrix er={.8,0,0,0,0, 0,1,0,0,0, 0,0,.9,0,0, 0,0,0,1,0};
        return memcmp(&lm,&el,sizeof(lm)) || memcmp(&rm,&er,sizeof(rm));
    } @catch(NSException *error) {
        fprintf(stderr,"detached matrix refused: %s\n",error.name.UTF8String);return 1;
    }
}
int main(int argc,const char **argv) {
    @autoreleasepool {
        if (argc==2 && strcmp(argv[1],"--describe")==0) {
            printf("CAColorMatrix local layout: %zu bytes; no windows were opened.\n",sizeof(CAColorMatrix));
            Class filter=NSClassFromString(@"CAFilter");
            printf("CABackdropLayer: %s; expected class methods: factory=%s matrix boxing=%s.\n",
                NSClassFromString(@"CABackdropLayer")?"present":"absent",
                [filter respondsToSelector:NSSelectorFromString(@"filterWithType:")]?"present":"absent",
                [NSValue respondsToSelector:NSSelectorFromString(@"valueWithCAColorMatrix:")]?"present":"absent");
            return sizeof(CAColorMatrix)==80 ? 0:1;
        }
        if (argc==2 && strcmp(argv[1],"--check-detached")==0) {
            Class cls=NSClassFromString(@"CABackdropLayer");
            if (!cls) return 1;
            return checkDetachedMatrices([CALayer class]) || checkDetachedMatrices(cls);
        }
        if (argc!=2 || strcmp(argv[1],"--show-own-windows")!=0) {
            fputs("Use --describe or --check-detached, or explicitly opt in with --show-own-windows.\n",stderr);return 2;
        }
        NSApplication *app=NSApplication.sharedApplication;
        [app setActivationPolicy:NSApplicationActivationPolicyRegular];
        NSRect r=NSMakeRect(120,160,560,336), c=NSMakeRect(0,0,560,336);
        NSWindowStyleMask mask=NSWindowStyleMaskTitled|NSWindowStyleMaskClosable;
        NSWindow *source=[[NSWindow alloc] initWithContentRect:r styleMask:mask
                                                     backing:NSBackingStoreBuffered defer:NO];
        NSWindow *probe=[[NSWindow alloc] initWithContentRect:r styleMask:mask
                                                    backing:NSBackingStoreBuffered defer:NO];
        source.movable=NO;probe.movable=NO;
        source.title=@"RGB probe source";
        source.contentView=[[PatchView alloc] initWithFrame:c];
        probe.title=@"RGB probe: 0 bypass · 1 material · 2 identity · 3 RGB · 4 left only · Q quit";
        probe.opaque=NO;probe.backgroundColor=NSColor.clearColor;probe.hasShadow=NO;
        NSView *root=[[NSView alloc] initWithFrame:c];probe.contentView=root;
        NSVisualEffectView *left=effect(NSMakeRect(0,0,280,336));
        NSVisualEffectView *right=effect(NSMakeRect(280,0,280,336));
        [root addSubview:left];[root addSubview:right];left.hidden=right.hidden=YES;
        [source orderFront:nil];[probe makeKeyAndOrderFront:nil];[app activate];
        NSMapTable<CALayer *,NSArray *> *original=[NSMapTable weakToStrongObjectsMapTable];
        __block NSUInteger generation=0;
        id monitor=[NSEvent addLocalMonitorForEventsMatchingMask:NSEventMaskKeyDown handler:^NSEvent *(NSEvent *e){
            NSString *k=e.charactersIgnoringModifiers.lowercaseString;
            if ([k isEqualToString:@"q"] || e.keyCode==53) {[app terminate:nil];return nil;}
            if (![@[@"0",@"1",@"2",@"3",@"4"] containsObject:k]) return e;
            NSUInteger g=++generation; int mode=k.intValue;
            if (mode==0){left.hidden=right.hidden=YES;return nil;}
            left.hidden=NO; right.hidden=(mode==4);
            dispatch_after(dispatch_time(DISPATCH_TIME_NOW,300*NSEC_PER_MSEC),dispatch_get_main_queue(),^{
                if(g!=generation) return;
                CALayer *l=backdrop(left.layer), *rr=mode==4?nil:backdrop(right.layer);
                if(!l || (mode!=4 && !rr)){fprintf(stderr,"No system backdrop on a required half; stop.\n");return;}
                NSArray<CALayer *> *targets=rr?@[l,rr]:@[l];
                if(mode==1) {
                    for (CALayer *layer in targets) {
                        NSArray *saved=[original objectForKey:layer];
                        if (saved) layer.filters=saved.count?saved:nil;
                    }
                    return;
                }
                @try {
                    id lfilter=mode==2?matrix(1,1,1):matrix(.9,1,.8);
                    id rfilter=mode==2?matrix(1,1,1):matrix(.8,1,.9);
                    if(!lfilter||!rfilter){fprintf(stderr,"Matrix filter unavailable; stop.\n");return;}
                    for (CALayer *layer in targets) {
                        if (![original objectForKey:layer]) [original setObject:layer.filters ?: @[] forKey:layer];
                    }
                    for (CALayer *layer in targets) layer.masksToBounds=YES;
                    l.filters=@[lfilter];
                    if (rr) rr.filters=@[rfilter];
                    printf("Submitted mode %d to own backdrop layers; result is not measured.\n",mode);
                } @catch(NSException *error) {
                    fprintf(stderr,"QuartzCore refused matrix: %s\n",error.name.UTF8String);
                }
            });
            return nil;
        }];
        [NSNotificationCenter.defaultCenter addObserverForName:NSWindowWillCloseNotification object:probe queue:nil usingBlock:^(__unused NSNotification *n){[app terminate:nil];}];
        [NSTimer scheduledTimerWithTimeInterval:180 repeats:NO block:^(__unused NSTimer *t){[app terminate:nil];}];
        [app run];
        if (monitor) [NSEvent removeMonitor:monitor];
    }
    return 0;
}
