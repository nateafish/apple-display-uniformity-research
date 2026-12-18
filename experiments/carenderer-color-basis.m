// Synthetic pixels into an app-owned RGBA16Float surface only.
// Modes: 0 identity, 1 naive diagonal, 2 conjugated combined,
// 3 separate conjugated, 4 separate with opacity masks, 5 matched combined.
// Build: xcrun clang -fmodules -fobjc-arc -framework Foundation -framework QuartzCore -framework Metal -framework CoreGraphics -framework CoreImage experiments/carenderer-color-basis.m -o /tmp/carenderer-color-basis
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
// Conversion matrices from https://www.w3.org/TR/css-color-4/#color-conversion-code
static CIFilter *p3GainMatrix(double r,double g,double b) {
  const double P[3][3]={{608311./1250200,189793./714400,198249./1000160},
      {35783./156275,247089./357200,198249./2500400},{0,32229./714400,5220557./5000800}};
  const double invP[3][3]={{446124./178915,-333277./357830,-72051./178915},
      {-14852./17905,63121./35810,423./17905},{11844./330415,-50337./660830,316169./330415}};
  const double S[3][3]={{506752./1228815,87881./245763,12673./70218},
      {87098./409605,175762./245763,12673./175545},{7918./409605,87881./737289,1001167./1053270}};
  const double invS[3][3]={{12831./3959,-329./214,-1974./3959},
      {-851781./878810,1648619./878810,36519./878810},{705./12673,-2585./12673,705./667}};
  double forward[3][3]={0}, back[3][3]={0}, m[3][3]={0};
  const double d[3]={r,g,b};
  for(int i=0;i<3;i++)for(int j=0;j<3;j++)for(int k=0;k<3;k++){
    forward[i][j]+=invS[i][k]*P[k][j]; back[i][j]+=invP[i][k]*S[k][j];
  }
  for(int i=0;i<3;i++)for(int j=0;j<3;j++)for(int k=0;k<3;k++){
    m[i][j]+=forward[i][k]*d[k]*back[k][j];
  }
  return [CIFilter filterWithName:@"CIColorMatrix" withInputParameters:@{
    @"inputRVector":[CIVector vectorWithX:m[0][0] Y:m[0][1] Z:m[0][2] W:0],
    @"inputGVector":[CIVector vectorWithX:m[1][0] Y:m[1][1] Z:m[1][2] W:0],
    @"inputBVector":[CIVector vectorWithX:m[2][0] Y:m[2][1] Z:m[2][2] W:0]}];
}

int main(void) { @autoreleasepool {
  const NSUInteger W=64,H=32;
  CGRect bounds=CGRectMake(0,0,W,H);
  CGColorSpaceRef sourceP3=CGColorSpaceCreateWithName(kCGColorSpaceExtendedLinearDisplayP3);
  for (int basis=0;basis<2;basis++) {
  CGColorSpaceRef cs=CGColorSpaceCreateWithName(basis?kCGColorSpaceExtendedLinearSRGB:kCGColorSpaceExtendedLinearDisplayP3);
  id<MTLDevice> device=MTLCreateSystemDefaultDevice();
  if (!device || !cs) return 2;
  id<MTLCommandQueue> queue=[device newCommandQueue];

  for (int mode=0;mode<6;mode++) {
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
      const CGFloat colors[4][4]={{0,.72,0,1},{.8,.3,.1,1},{1.4,1.4,1.4,1},{.18,.18,.18,1}};
      CGColorRef c=CGColorCreate(sourceP3,colors[y*2+x]);
      CALayer *pane=[CALayer layer];
      pane.frame=CGRectMake(x*32,y*16,32,16);pane.contentsFormat=kCAContentsFormatRGBA16Float;
      pane.backgroundColor=c;CGColorRelease(c);

      [root addSublayer:pane];
    }
    if (mode>0) {
      const bool split=(mode==3||mode==4);
      for(int k=0;k<(split?2:1);k++){
        CALayer *over=[CALayer layer];
        over.frame=bounds;over.masksToBounds=YES;
        over.backgroundFilters=@[
            mode==1 ? matrix(.90,1,.80) :
            mode==2 ? p3GainMatrix(.90,1,.80) :
            mode==5 ? p3GainMatrix(.96,1,.84) :
            k==0 ? p3GainMatrix(.90,1,1) : p3GainMatrix(1,1,.80)
        ];
        if(mode==4){
          CALayer *alpha=[CALayer layer]; alpha.frame=over.bounds;
          const CGFloat color[4]={0,0,0,k==0?.40:.80};
          CGColorRef c=CGColorCreate(sourceP3,color);
          alpha.backgroundColor=c;CGColorRelease(c);
          over.mask=alpha;
        }
        [root addSublayer:over];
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
    for (int x=0;x<2;x++) for (int y=0;y<2;y++) {
      size_t k=4*((y*16+8)*W+x*32+16);
      printf("basis=%s mode=%d x=%d raw_y=%d RGB %.5f %.5f %.5f alpha=%.5f\n",basis?"sRGB":"P3",mode,x,y,(double)pixels[k],(double)pixels[k+1],(double)pixels[k+2],(double)pixels[k+3]);
    }
  }
  CGColorSpaceRelease(cs);
  }
  CGColorSpaceRelease(sourceP3);
  return 0;
} }
