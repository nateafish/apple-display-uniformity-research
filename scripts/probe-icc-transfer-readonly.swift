// Read-only: built-in online displays; no display IDs, profile payloads, or hardware writes.
import CoreGraphics
import Foundation

var ids = [CGDirectDisplayID](repeating: 0, count: 16)
var total: UInt32 = 0
let listed = CGGetOnlineDisplayList(UInt32(ids.count), &ids, &total)
guard listed == .success else { fatalError("display enumeration: \(listed.rawValue)") }

for d in ids.prefix(Int(total)) where CGDisplayIsBuiltin(d) != 0 {
    let n = CGDisplayGammaTableCapacity(d)
    if (1...65536).contains(n) {
        var r = [CGGammaValue](repeating: 0, count: Int(n))
        var g = r, b = r, used: UInt32 = 0
        let z = CGGetDisplayTransferByTable(d, n, &r, &g, &b, &used)
        if z == .success, used > 0, used <= n {
            let maxSpread = (0..<Int(used)).map { k in
                max(r[k],g[k],b[k])-min(r[k],g[k],b[k])
            }.max() ?? 0
            let deviation = used >= 2 ? (0..<Int(used)).map {
                abs(r[$0] - Float($0) / Float(used - 1))
            }.max() ?? 0 : 0
            print("public_rgb_1d capacity=\(n) reported_samples=\(used) max_channel_spread=\(maxSpread) max_ramp_deviation=\(deviation)")
        } else { print("public_rgb_1d capacity=\(n) status=\(z.rawValue) reported_samples=\(used)") }
    } else { print("public_rgb_1d unexpected_capacity=\(n)") }

    guard let raw = CGDisplayCopyColorSpace(d).copyICCData() as Data?,
          raw.count >= 132 else { print("display_colorspace_icc unavailable"); continue }
    let bytes = Array(raw.prefix(min(raw.count, 132 + 12*4096)))
    func read32(_ i: Int) -> Int {
        bytes[i..<i+4].reduce(0) { ($0 << 8) | Int($1) }
    }
    let count = read32(128)
    guard count <= 4096, 132+12*count <= bytes.count else { print("display_colorspace_icc malformed"); continue }
    let allowed: Set<String> = ["rTRC", "gTRC", "bTRC", "rXYZ", "gXYZ", "bXYZ", "wtpt", "bkpt", "chad", "A2B0", "B2A0", "mAB ", "vcgt", "lumi", "cicp"]
    var tags = Set<String>()
    for k in 0..<count {
        let i = 132 + k*12
        let offset = read32(i+4), length = read32(i+8)
        guard offset+length <= raw.count else { continue }
        let signature = String(decoding: bytes[i..<i+4], as: UTF8.self)
        if allowed.contains(signature) { tags.insert(signature) }
        if signature == "vcgt", length >= 12 {
            let header = Array(raw[offset..<offset+min(18,length)])
            guard String(decoding:header[0..<4],as:UTF8.self) == "vcgt" else { continue }
            let kind = header[8..<12].reduce(0) { ($0 << 8) | Int($1) }
            if kind == 0 && header.count == 18 {
                func u16(_ j:Int) -> Int { Int(header[j])*256 + Int(header[j+1]) }
                let c=u16(12), n=u16(14), w=u16(16)
                print("icc_vcgt format=table channels=\(c) entries_per_channel=\(n) entry_bytes=\(w) size_consistent=\(18+c*n*w == length)")
            } else if kind == 1 { print("icc_vcgt format=formula") }
        }
    }
    print("display_colorspace_icc byte_count=\(raw.count) tag_count=\(count) recognized_tags=\(tags.sorted().joined(separator:","))")
}
