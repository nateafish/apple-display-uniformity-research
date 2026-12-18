// Synthetic pixels only; no windows, screen capture, display I/O, or settings changes.
// Run: xcrun swift experiments/rgb-layer-offscreen.swift
import Foundation
import Darwin
import CoreImage
import CoreGraphics

let cs = CGColorSpace(name: CGColorSpace.extendedLinearSRGB)!
let gray: [Float] = [0, 0.18, 0.65, 1.40]
let gains: [[Float]] = [[0.90, 1, 0.80], [0.80, 1, 0.90], [1,1,1]]
let width = gray.count
let height = gains.count
let bounds = CGRect(x: 0, y: 0, width: width, height: height)
var base = [Float](), field = [Float](), sourceOver = [Float](), expectMultiply = [Float](), expectOver = [Float]()
for gain in gains {
  for level in gray {
    base += [level, level, level, 1]
    field += gain + [1]
    expectMultiply += gain.map { $0 * level } + [1]
    sourceOver += [0.0, 0.0, 0.02, 0.20]
    expectOver += [0.8 * level, 0.8 * level, 0.8 * level + 0.02, 1]
  }
}
func img(_ buff: [Float]) -> CIImage {
  let data = buff.withUnsafeBytes { Data($0) }
  return CIImage(bitmapData: data, bytesPerRow: width * 4 * MemoryLayout<Float>.size,
                 size: bounds.size, format: .RGBAf, colorSpace: cs)
}
func render(_ image: CIImage, _ ctx: CIContext) -> [Float] {
  var output = Array(repeating: Float.nan, count: width * height * 4)
  output.withUnsafeMutableBytes {
    ctx.render(image, toBitmap: $0.baseAddress!, rowBytes: width * 4 * MemoryLayout<Float>.size,
               bounds: bounds, format: .RGBAf, colorSpace: cs)
  }
  return output
}
func err(_ a: [Float], _ b: [Float]) -> Float {
  if a.contains(where: { !$0.isFinite }) { return .infinity }
  return zip(a,b).map { abs($0 - $1) }.max() ?? .infinity
}
func matrixComposite(_ bg: CIImage) -> CIImage {
  gains.enumerated().reduce(CIImage.empty()) { result, g in
    let (row,k) = g
    let r = CGRect(x:0, y:height-1-row, width:width, height:1)
    let out = bg.cropped(to:r).applyingFilter("CIColorMatrix", parameters:[
      "inputRVector": CIVector(x:CGFloat(k[0]),y:0,z:0,w:0),
      "inputGVector": CIVector(x:0,y:CGFloat(k[1]),z:0,w:0),
      "inputBVector": CIVector(x:0,y:0,z:CGFloat(k[2]),w:0)
    ])
    return out.composited(over:result)
  }
}
var status = true
for (name,useSoftware) in [("default",false),("software",true)] {
  let ctx = CIContext(options: [.workingColorSpace: cs, .outputColorSpace: cs,
             .workingFormat: CIFormat.RGBAf, .useSoftwareRenderer: useSoftware])
  let b = img(base)
  let multiplies = render(img(field).applyingFilter("CIMultiplyBlendMode", parameters: [kCIInputBackgroundImageKey: b]),ctx)
  let over = render(img(sourceOver).composited(over:b), ctx)
  let matrix = render(matrixComposite(b),ctx)
  let matrixErr = err(matrix,expectMultiply)
  let matrixHighlight = Array(matrix[(3*4)..<(3*4+3)])
  print("\(name) matrix_err=\(matrixErr) matrix_1p4=\(matrixHighlight)")
  let baselineErr = err(render(b,ctx),base)
  let multiplyErr = err(multiplies,expectMultiply)
  let overErr = err(over,expectOver)
  let sdr = (0..<multiplies.count).filter { ($0 / 4) % width < 3 }
  let sdrErr = err(sdr.map { multiplies[$0] },sdr.map { expectMultiply[$0] })
  print("\(name) multiply_sdr_err=\(sdrErr)")
  let outBlack = Array(multiplies[0..<3])
  let overBlack = Array(over[0..<3])
  let overWhite = Array(multiplies[(3*4)..<(3*4+3)])
  if max(max(baselineErr,sdrErr), max(matrixErr,overErr)) > 0.001 { status = false }
  print("\(name) baseline_err=\(baselineErr) multiply_err=\(multiplyErr) over_err=\(overErr) multiply_black=\(outBlack) tint_black=\(overBlack) multiply_1p4=\(overWhite)")
}
exit(status ? 0 : 1)
