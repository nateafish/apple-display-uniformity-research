// Synthetic offscreen test only; never submits to a screen or WindowServer window.
// Modes 1–5 set background color; modes 6–9 provide ordinary inherited contents.
// Build: xcrun clang -fmodules -fobjc-arc -framework Foundation -framework QuartzCore -framework Metal -framework CoreGraphics -framework CoreImage experiments/carenderer-gainmap-layer.m -o /tmp/carenderer-gainmap-layer
@import QuartzCore;
@import Metal;
@import CoreGraphics;
@import CoreImage;
@import Foundation;
#include <math.h>
#include <stdio.h>
int main(void) { @autoreleasepool {
  const NSUInteger W=64,H=32;
  CGRect bounds=CGRectMake(0,0,W,H);
  CGColorSpaceRef cs=CGColorSpaceCreateWithName(kCGColorSpaceExtendedLinearSRGB);
  id<MTLDevice> device=MTLCreateSystemDefaultDevice();
  if (!device || !cs) return 2;
  id<MTLCommandQueue> queue=[device newCommandQueue];
  Class mapClass=NSClassFromString(@"CAGainMapLayer");
  if (!mapClass) return 4;
  for (int mode=0;mode<10;mode++) {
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

      [root addSublayer:pane];
    }
    if (mode>0) {
      int localMode=(mode-1)%5;
      CALayer *overlay=localMode==0?[CALayer layer]:[[mapClass alloc] init];
      overlay.frame=CGRectMake(0,0,32,32);
      overlay.cornerRadius=5;
      overlay.masksToBounds=YES;
      overlay.contentsFormat=kCAContentsFormatRGBA16Float;
      const CGFloat c[]={0.2,0,0,0.25};
      CGColorRef col=CGColorCreate(cs,c);
      overlay.backgroundColor=col;
      CGColorRelease(col);
      if(localMode>0) [overlay setValue:@[@"none",@"gainFill",@"gainBorder",@"gainBorderRenderFill"][localMode-1] forKey:@"renderMode"];
      if (mode>=6) {
        // Compare inherited contents, not just a layer background.
        const uint8_t premultRGBA[4]={13,0,0,64};
        CGDataProviderRef provider=CGDataProviderCreateWithCFData((__bridge CFDataRef)[NSData dataWithBytes:premultRGBA length:4]);
        CGImageRef img=CGImageCreate(1,1,8,32,4,cs,(CGBitmapInfo)kCGImageAlphaPremultipliedLast|kCGBitmapByteOrder32Big,provider,NULL,false,kCGRenderingIntentDefault);
        if (!img) return 5;
        overlay.contents=(__bridge id)img;
        overlay.backgroundColor=NULL;
        CGImageRelease(img);
        CGDataProviderRelease(provider);
      }
      [root addSublayer:overlay];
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
    for (int x=0;x<2;x++) for (int y=0;y<2;y++) {
      size_t k=4*((y*16+8)*W+x*32+16);
      printf("mode=%d x=%d raw_y=%d RGB %.4f %.4f %.4f alpha=%.4f\n",mode,x,y,(double)pixels[k],(double)pixels[k+1],(double)pixels[k+2],(double)pixels[k+3]);
    }
  }
  CGColorSpaceRelease(cs);
  return 0;
} }
