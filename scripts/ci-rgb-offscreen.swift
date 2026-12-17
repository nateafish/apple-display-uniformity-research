import Foundation
import CoreImage
import CoreGraphics

let linear = CGColorSpace(name: CGColorSpace.extendedLinearSRGB)!
let encoded = CGColorSpace(name: CGColorSpace.extendedSRGB)!
let bounds = CGRect(x: 0, y: 0, width: 6, height: 1)
let samples: [[Float]] = [[0,0,0,1], [0.25,0.25,0.25,1], [0.75,0.75,0.75,1], [1.25,1.25,1.25,1], [1,0,0,1], [0,0,1,1]]
let pixels = samples.flatMap { $0 }
let data = pixels.withUnsafeBytes { Data($0) }
let input = CIImage(bitmapData: data, bytesPerRow: pixels.count * MemoryLayout<Float>.stride,
                    size: bounds.size, format: .RGBAf, colorSpace: linear)
for (name, ws) in [("linear",linear),("encoded",encoded)] {
    let ctx = CIContext(options: [.workingColorSpace: ws, .outputColorSpace: linear, .workingFormat: CIFormat.RGBAf])
    let filter = input.applyingFilter("CIColorMatrix", parameters: [
        "inputRVector": CIVector(x: 0.9,y: 0,z: 0,w: 0),
        "inputGVector": CIVector(x: 0,y: 1,z: 0,w: 0),
        "inputBVector": CIVector(x: 0,y: 0,z: 0.8,w: 0)
    ])
    var out = [Float](repeating: 0, count: pixels.count)
    out.withUnsafeMutableBytes { b in
        ctx.render(filter, toBitmap: b.baseAddress!, rowBytes: b.count, bounds: bounds, format: .RGBAf, colorSpace: linear)
    }
    for i in samples.indices {
        print(name, samples[i], out[4*i..<4*i+4].map { String(format: "%.6f", $0) }.joined(separator: ","))
    }
}
