// App-owned synthetic backing layers only. No windows, display capture, or display writes.
// Mode 0: reference; 1: identity; 2: content filters; 3: two unclipped background filters;
// 4: one unclipped background filter; 5: one clipped background filter; 6: two clipped.
// 7: one soft alpha mask, red only; 8: three overlapping soft alpha masks, RGB independently.
// Build: xcrun clang -fmodules -fobjc-arc -framework Foundation -framework QuartzCore -framework Metal -framework CoreGraphics -framework CoreImage experiments/carenderer-rgb-zones.m -o /tmp/carenderer-rgb-zones
@import QuartzCore;
@import Metal;
@import CoreGraphics;
@import CoreImage;
@import Foundation;
#include <math.h>
#include <stdio.h>
static CIFilter *matrix(double g0, double g1, double g2) {
  return [CIFilter filterWithName:@"CIColorMatrix" withInputParameters:@{
    @"inputRVector":[CIVector vectorWithX:g0 Y:0 Z:0 W:0],
    @"inputGVector":[CIVector vectorWithX:0 Y:g1 Z:0 W:0],
    @"inputBVector":[CIVector vectorWithX:0 Y:0 Z:g2 W:0]}];
}
int main(void) { @autoreleasepool {
  const NSUInteger W=64,H=32;
  CGRect bounds=CGRectMake(0,0,W,H);
  CGColorSpaceRef cs=CGColorSpaceCreateWithName(kCGColorSpaceExtendedLinearSRGB);
  id<MTLDevice> device=MTLCreateSystemDefaultDevice();
  if (!device || !cs) return 2;
  id<MTLCommandQueue> queue=[device newCommandQueue];
  for (int mode=0;mode<9;mode++) {
    MTLTextureDescriptor *desc=[MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA16Float width:W height:H mipmapped:NO];
    desc.storageMode=MTLStorageModeShared;
    desc.usage=MTLTextureUsageRenderTarget|MTLTextureUsageShaderRead|MTLTextureUsageShaderWrite;
    id<MTLTexture> tex=[device newTextureWithDescriptor:desc];
    if (!tex) return 3;
    CARenderer *renderer=[CARenderer rendererWithMTLTexture:tex options:@{kCARendererColorSpace:(__bridge id)cs,kCARendererMetalCommandQueue:queue}];
    [CATransaction begin];[CATransaction setDisableActions:YES];
    CALayer *root=[CALayer layer];
    root.frame=bounds;root.contentsFormat=kCAContentsFormatRGBA16Float;
    for (int x=0;x<2;x++) for (int y=0;y<2;y++) {
      double gray = y ? 1.4 : .18;
      const CGFloat rgba[]={gray,gray,gray,1};
      CGColorRef c=CGColorCreate(cs,rgba);
      CALayer *pane=[CALayer layer];
      pane.frame=CGRectMake(x*32,y*16,32,16);pane.contentsFormat=kCAContentsFormatRGBA16Float;
      pane.backgroundColor=c;CGColorRelease(c);
      if (mode==1 || mode==2) pane.filters=@[matrix(mode==1?1:x?.8:.9,1.0,mode==1?1:x?.9:.8)];
      [root addSublayer:pane];
    }
    if (mode>=3 && mode<=6) {
      for (int x=0;x<((mode==3 || mode==6)?2:1);x++) {
        CALayer *overlay=[CALayer layer];
        overlay.frame=CGRectMake(x*32,0,32,32);overlay.contentsFormat=kCAContentsFormatRGBA16Float;
        if(mode>=5) overlay.masksToBounds=YES;
        overlay.backgroundFilters=@[matrix(x?.8:.9,1,x?.9:.8)];
        [root addSublayer:overlay];
      }
    }
    if (mode>=7) {
      for(int k=0;k<(mode==7?1:3);k++){
        CALayer *overlay=[CALayer layer];
        overlay.frame=bounds;overlay.masksToBounds=YES;
        overlay.backgroundFilters=@[matrix(k==0?.75:1,k==1?.80:1,k==2?.90:1)];
        CAGradientLayer *mask=[CAGradientLayer layer];
        mask.frame=overlay.bounds;
        mask.startPoint=CGPointMake(k==1?1:0,0.5);
        mask.endPoint=CGPointMake(k==1?0:1,0.5);
        if(k==2){mask.startPoint=CGPointMake(.5,0);mask.endPoint=CGPointMake(.5,1);}
        const CGFloat translucent[]={0,0,0,0}, opaque[]={0,0,0,1};
        CGColorRef transparent=CGColorCreate(cs,translucent), solid=CGColorCreate(cs,opaque);
        mask.colors=@[(__bridge id)transparent,(__bridge id)solid];
        CGColorRelease(transparent);CGColorRelease(solid);
        overlay.mask=mask;
        [root addSublayer:overlay];
      }
    }
    renderer.layer=root;renderer.bounds=bounds;
    [CATransaction commit];[CATransaction flush];
    for(int frame=0;frame<3;frame++){
    [[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:0.03]];
    [renderer beginFrameAtTime:CACurrentMediaTime() timeStamp:NULL];
    [renderer addUpdateRect:bounds];[renderer render];[renderer endFrame];
    id<MTLCommandBuffer> sync=[queue commandBuffer];[sync commit];[sync waitUntilCompleted];
    }
    _Float16 pixels[64*32*4]={0};
    [tex getBytes:pixels bytesPerRow:W*4*sizeof(_Float16) fromRegion:MTLRegionMake2D(0,0,W,H) mipmapLevel:0];
    if(mode>=7){
      for(int y=8;y<=24;y+=16)for(int x=4;x<=60;x+=8){
        size_t k=4*(y*W+x);
        printf("mask_mode=%d x=%d y=%d RGB %.4f %.4f %.4f alpha=%.4f\n",mode,x,y,
          (double)pixels[k],(double)pixels[k+1],(double)pixels[k+2],(double)pixels[k+3]);
      }
    }
    for (int x=0;x<2;x++) for (int y=0;y<2;y++) {
      size_t k=4*((y*16+8)*W+x*32+16);
      printf("mode=%d x=%d raw_y=%d RGB %.4f %.4f %.4f alpha=%.4f\n",mode,x,y,(double)pixels[k],(double)pixels[k+1],(double)pixels[k+2],(double)pixels[k+3]);
    }
  }
  CGColorSpaceRelease(cs);
} return 0; }
