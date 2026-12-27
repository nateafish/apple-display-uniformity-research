"""26B123 register-stream address checks, public J604 DCP only.
Run from the repo root with a decoded public image.
No firmware execution, network, device access, or panel calibration data.
"""
import argparse
from hashlib import sha256
from pathlib import Path
from struct import unpack_from

from bcal_boot_order_static import cfg, mandatory, reachable
from j604_blm_builds import REFERENCE
from pza_timing_override import verify


def audit(raw):
    if not __debug__ or sha256(raw).hexdigest() != REFERENCE:
        raise ValueError("Expected unmodified public J604 26B123 DCP; assertions required")
    d = raw[4096:]

    def word(p):
        return unpack_from("<I", d, p)[0]

    main, secondary, blm = 0x879C30, 0x87AFB0, 0x875EA8
    for base, slot, target in [
        (main, 0x30, 0x32E60C), (main, 0x40, 0x31A2E8), (main, 0x150, 0x261834),
        (secondary, 0x3B8, 0x2FC5EC), (0x877F90, 0x140, 0x2E5D00),
        (blm, 0x10, 0x2D3FD8), (blm, 0x30, 0x2D3D48), (blm, 0x40, 0x2CACE8),
        (blm, 0x48, 0x2CAB2C), (blm, 0x120, 0x2C3D40), (0x89CC20, 0x8C8, 0x28AE10),
    ]:
        assert word(base + slot) == target, hex(base + slot)

    verify(d, {
        # Cold boot, wake and power-off use the display's +0x5f38 register stream.
        0x27FC2C: "mov w0, #0x30", 0x27FC38: "mov x20, x0",
        0x27FC44: "stp xzr, xzr, [x20, #8]", 0x27FC8C: "str x0, [x20]",
        0x27FC94: "str x20, [x19, #0x5f38]",
        0x280160: "ldr x1, [x19, #0x5f38]", 0x280188: "ldr x1, [x19, #0x5f38]",
        0x28CAA8: "ldr x1, [x19, #0x5f38]", 0x28CABC: "ldr x8, [x16, #0x30]!",
        0x28CE0C: "ldr x1, [x19, #0x5f38]", 0x28CE20: "ldr x8, [x16, #0x40]!",
        0x31CA90: "adrp x16, #0x875000", 0x31CA94: "add x16, x16, #0xe98",
        0x31CA98: "add x16, x16, #0x10", 0x31CAAC: "stp x16, xzr, [x0]",
        0x31CB50: "str x0, [x19, #0x3bd0]", 0x31FB84: "str wzr, [x19, #0x3ce8]",
        # The mode wrapper passes the stream, mode argument and the same pipeline.
        0x307268: "mov w19, w2", 0x307270: "mov x22, x1", 0x307274: "mov x20, x0",
        0x307338: "ldr w24, [x20, #0x3ce8]", 0x30733C: "cmp w24, w19",
        0x307340: "b.ne #0x30734c", 0x307358: "cmp w19, #4",
        0x307360: "cmp w24, #4", 0x3073A0: "mov x1, x22", 0x3073A4: "mov w2, w19",
        0x3073A8: "bl #0x307674", 0x3076AC: "mov x20, x1", 0x3076B8: "mov w21, w2",
        0x3076CC: "ldr w26, [x22, #0x3ce8]", 0x3076D0: "cmp w26, w21",
        0x3076D4: "b.ne #0x3077d8", 0x3077DC: "movi v8.2s, #1, lsl #24",
        0x3077EC: "cmp w21, #3", 0x3077F8: "csinc w9, w21, wzr, eq",
        0x3077FC: "csel w8, w8, w21, eq", 0x307804: "stp w8, w9, [sp, #0x38]",
        0x307808: "mov w8, w26", 0x307834: "ldr w26, [sp, #0x38]",
        0x30784C: "ldr w26, [sp, #0x3c]", 0x307854: "mov w26, #1",
        0x3078B4: "ldr w8, [x22, #0x3ce8]", 0x3078B8: "orr w8, w26, w8, lsl #4",
        0x3078CC: "cmp w8, #1", 0x3078D0: "b.eq #0x307f28",
        0x3078D4: "cmp w8, #0x10", 0x3078D8: "b.eq #0x308244",
        0x3078E8: "cmp w8, #0x21", 0x3078EC: "b.eq #0x307f30",
        0x30791C: "cmp w8, #0x12", 0x307920: "b.eq #0x307f3c",
        0x307924: "cmp w8, #0x14", 0x307928: "b.ne #0x30826c",
        0x3079B0: "str wzr, [x20, #8]", 0x307A84: "cmp w8, #0x41",
        0x307A88: "b.ne #0x30826c", 0x307D60: "mov w8, #0x1000000",
        0x307D68: "str w8, [x20, #8]", 0x3081CC: "cbnz w27, #0x3082b4",
        0x3082B8: "mov w8, #0x1000000", 0x3082BC: "str w8, [x20, #8]",
        0x308468: "b #0x3077b0",
        0x307F28: "str d8, [x20, #8]", 0x307F2C: "b #0x308244",
        0x307F30: "mov w8, #0x1000000", 0x307F34: "str w8, [x20, #8]",
        0x307F38: "b #0x308244", 0x307F3C: "str wzr, [x20, #8]",
        0x307F40: "b #0x308244", 0x308244: "str w26, [x22, #0x3ce8]",
        0x308248: "cmp w26, w21", 0x30824C: "b.ne #0x307808",
        # Off: 1, loop over modules +0x30, 0. The BLM callback sets pending bit 1.
        0x31A314: "mov x20, x1", 0x31A36C: "mov x1, x20", 0x31A370: "mov w2, #1",
        0x31A374: "bl #0x30723c", 0x31A460: "mov w8, #0x3b20",
        0x31A468: "add x22, x19, x8", 0x31A46C: "mov w23, #0x29",
        0x31A470: "ldr x0, [x22, x21, lsl #3]", 0x31A474: "cbz x0, #0x31a498",
        0x31A47C: "mov x1, x20", 0x31A48C: "ldr x8, [x16, #0x30]!",
        0x31A494: "blraa x8, x16", 0x31A4A0: "b.ne #0x31a470",
        0x31A4D0: "mov x1, x20", 0x31A4D4: "mov w2, wzr", 0x31A4D8: "bl #0x30723c",
        0x2D3D60: "bl #0x2c2430", 0x2D3D64: "cbz w0, #0x2d3e48",
        0x2D3D70: "mov w10, #0x1c1", 0x2D3D7C: "str w8, [x19, #0x20]",
        0x2D3DD0: "ldr w8, [x19, #0x20]", 0x2D3DD4: "mov w9, #0xba",
        0x2D3DDC: "orr w8, w8, w9", 0x2D3DE0: "str w8, [x19, #0x20]",
        # On: 1, +0x48 loop, +0x40 loop, 2. The second loop passes a skip flag.
        0x32E634: "mov x20, x1", 0x32E7B4: "mov x1, x20", 0x32E7B8: "mov w2, #1",
        0x32E7BC: "bl #0x30723c", 0x32E7C0: "cbz w0, #0x32e818",
        0x32EA34: "mov w8, #0x3b20", 0x32EA3C: "add x26, x19, x8",
        0x32EA44: "ldr x0, [x26, x25, lsl #3]", 0x32EA60: "ldr x8, [x16, #0x48]!",
        0x32EA68: "blraa x8, x16", 0x32EA74: "cmp x25, #0x29",
        0x32EAE0: "mov x17, #0x150", 0x32EAF0: "blraa x8, x16",
        0x32EAF4: "ldrb w8, [x19, #0x268]", 0x32EAFC: "and w25, w8, w0",
        0x32EB00: "ldr x0, [x26, x27, lsl #3]", 0x32EB04: "cbz x0, #0x32eb30",
        0x32EB0C: "mov x1, x20", 0x32EB10: "and w2, w25, #1",
        0x32EB20: "ldr x8, [x16, #0x40]!", 0x32EB28: "blraa x8, x16",
        0x32EB34: "cmp x27, #0x29", 0x32EB38: "b.ne #0x32eb00",
        0x32ECC8: "mov x1, x20", 0x32ECCC: "mov w2, #2", 0x32ECD0: "bl #0x30723c",
        0x32ECD4: "cbz w0, #0x32ed8c", 0x32EEEC: "strb wzr, [x19, #0x268]",
        0x2CAB90: "strb wzr, [x19, #0xc0]", 0x2CAD04: "mov w21, w2",
        0x2CAD0C: "mov x20, x1", 0x2CAD10: "bl #0x2c2430",
        0x2CAD14: "cbz w0, #0x2caf5c", 0x2CAD18: "tbnz w21, #0, #0x2caf5c",
        0x2CAF28: "bl #0x2c3d84", 0x2CAF30: "tbnz w8, #8, #0x2caf78",
        0x2CAF34: "tbnz w8, #1, #0x2cafdc", 0x2CAFD8: "tbz w8, #1, #0x2caf38",
        0x2CAFE0: "mov x1, x20", 0x2CAFE4: "bl #0x2c4910",
        0x2CAFEC: "and w8, w8, #0xfffffffd", 0x2CAFF0: "str w8, [x19, #0x20]",
        # Full update via the ordinary ADCL path, subject to its own conditions.
        0x2FB4CC: "bl #0x1c33dc", 0x2FB53C: "tbnz w0, #0, #0x2fb604",
        0x2FB594: "ldr x20, [x19, #0x3bd0]", 0x2FB598: "cbz x20, #0x2fb604",
        0x2FB5B0: "mov x17, #0x8c8", 0x2FB5C0: "blraa x8, x16",
        0x2FB5CC: "mov x1, x0", 0x2FB5D8: "ldr x3, [x16, #0x120]",
        0x2FB600: "braa x3, x16", 0x28AE10: "ldr x0, [x0, #0x5f38]",
        0x2C3D50: "mov x19, x1", 0x2C3D58: "bl #0x2c3d84",
        0x2C3D60: "mov x1, x19", 0x2C3D64: "bl #0x2c4910",
        # Two stores and one load of the control word in that order.
        0x2C3DD4: "mov w28, #0x4010", 0x2C3DD8: "movk w28, #0x6b, lsl #16",
        0x2C3DE4: "mov x19, x1", 0x2C3E04: "ldrb w8, [x0, #0x1d0]",
        0x2C3E28: "mov w11, #0x34", 0x2C3E2C: "mul w11, w8, w11",
        0x2C3E3C: "add w10, w11, w8, lsl #3", 0x2C40C0: "ldr w8, [x19, #0xc]",
        0x2C40C8: "add w1, w8, w28", 0x2C40D0: "str w21, [x9, w8, uxtw]",
        0x2C47F4: "ldr w8, [x19, #8]", 0x2C47FC: "add w8, w8, w28",
        0x2C4804: "ldr w20, [x9, w8, uxtw]", 0x2C4870: "and w9, w20, #0xff9fffff",
        0x2C4874: "ldr w10, [x19, #0xc]", 0x2C4878: "orr w9, w9, w8, lsl #21",
        0x2C487C: "orr w2, w9, w8, lsl #22", 0x2C4884: "add w1, w10, w28",
        0x2C488C: "str w2, [x8, w9, uxtw]",
    })
    verify(d, {
        # Cold initialization and target-5 dimensions; both selectors agree.
        0x31C860: "adrp x16, #0x877000", 0x31C864: "add x16, x16, #0xf80",
        0x31C868: "add x16, x16, #0x10", 0x31C878: "str x16, [x23]",
        0x31C924: "str x23, [x19, #0x3bb8]", 0x2FC5EC: "ldr x0, [x0, #0x3ba8]",
        0x2D4068: "add x8, x19, #0x24, lsl #12", 0x2D406C: "add x21, x8, #0x85c",
        0x2D4098: "ldr x8, [x16, #0x3b8]", 0x2D40AC: "blraa x8, x17",
        0x2D40B8: "mov x1, x21", 0x2D40C4: "ldr x9, [x16, #0x140]",
        0x2D40D8: "blraa x9, x17", 0x2D40DC: "add x0, x19, #0xc4",
        0x2D40E0: "mov w1, #0x110", 0x2D40E4: "bl #0x57c0",
        0x2D40EC: "movi v0.2d, #0000000000000000", 0x2D40F4: "add x9, x19, #0xf9c",
        0x2D4104: "str q0, [x9, x11]", 0x2D410C: "b.ne #0x2d40fc",
        0x2E5D1C: "mov w9, #0xaf0", 0x2E5D24: "str w9, [x1, #0x10]",
        0x2E5D60: "sub w8, w0, #1", 0x2E5D74: "mov w9, #0x71f",
        0x2E5D80: "adrp x9, #0x878000", 0x2E5D88: "adrp x10, #0x878000",
        0x2E5D8C: "add x9, x9, #0x418", 0x2E5D90: "add x10, x10, #0x3c0",
        0x2E5D98: "csel x9, x10, x9, eq", 0x2E5D9C: "ldr x8, [x9, w8, uxtw #3]",
        0x2E5DA8: "ubfx w9, w9, #8, #7", 0x2E5DAC: "str w9, [x19]",
        0x2E5DB8: "and w8, w8, #0x7f", 0x2E5DBC: "str w8, [x19, #4]",
        # The packer checks validity again. The padding has separate write sites.
        0x2C4938: "ldrb w8, [x0, #0x1d0]", 0x2C493C: "cmp w8, #1",
        0x2C4940: "b.ne #0x2c5528", 0x2C4954: "mov x27, x0", 0x2C4958: "mov x20, x1",
        0x2C51E0: "ldr w8, [x27, #0x1cc]", 0x2C51E4: "cbz w8, #0x2c5528",
        0x2C51E8: "add x9, x27, #0x24, lsl #12", 0x2C51EC: "add x9, x9, #0x86c",
        0x2C51F0: "ldr w9, [x9]", 0x2C51F4: "mov w10, #0x6d60",
        0x2C51FC: "udiv w11, w10, w9", 0x2C5200: "mov w10, #0x20d0",
        0x2C5204: "udiv w9, w10, w9", 0x2C5208: "stp w9, w11, [sp, #0x10]",
        0x2C5228: "add x23, x27, #0xf9c", 0x2C5238: "ldr w9, [sp, #0x14]",
        0x2C5244: "mul w28, w9, w19", 0x2C5288: "bfxil w21, w9, #0, #0xe",
        0x2C52AC: "bfi w21, w8, #0x10, #0xe", 0x2C52B8: "add w8, w28, w26, lsr #1",
        0x2C52BC: "mov w10, #0xb40", 0x2C52C0: "ldr w9, [x20, #0xc]",
        0x2C52C4: "movk w10, #0x6c, lsl #16", 0x2C52C8: "add w8, w10, w8, lsl #2",
        0x2C52D0: "add w1, w9, w8", 0x2C52D8: "str w21, [x10, w8, uxtw]",
        0x2C5338: "and w21, w21, #0xc000c000", 0x2C5340: "ldr w8, [x20, #0xc]",
        0x2C5358: "str w21, [x10, w8, uxtw]", 0x2C5394: "ldp w9, w10, [sp, #0xc]",
        0x2C539C: "mul w28, w10, w19", 0x2C53D8: "bfxil w22, w10, #0, #0xd",
        0x2C53F4: "bfi w22, w9, #0x10, #0xd", 0x2C5400: "add w9, w28, w27, lsr #1",
        0x2C5404: "mov w11, #0x8800", 0x2C5408: "ldr w10, [x20, #0xc]",
        0x2C540C: "movk w11, #0x6b, lsl #16", 0x2C5410: "add w9, w11, w9, lsl #2",
        0x2C5418: "add w1, w10, w9", 0x2C5420: "str w22, [x11, w9, uxtw]",
        0x2C54A8: "and w22, w22, #0xe000e000", 0x2C54B0: "ldr w8, [x20, #0xc]",
        0x2C54C8: "str w22, [x10, w8, uxtw]", 0x2C5510: "ldr w9, [x27, #0x1cc]",
        0x2C5520: "cmp x10, x9", 0x2C5524: "b.lo #0x2c5238",
    })
    assert 0x3B20 + 22 * 8 == 0x3BD0 and 0x3BA8 + 16 == 0x3BB8
    assert 0x1C1 & 2 == 0 and 0xBA & 2 == 2
    assert 0xFF9FFFFF & 0x10003C == 0x10003C
    for base in (0x878418, 0x8783C0):
        geometry = word(word(base + (5 - 1) * 8))
        assert (geometry >> 8 & 127, geometry & 127) == (36, 56)
    assert 0x2485C + 16 == 0x2486C
    assert (0x6D60 // 0xAF0, 0x20D0 // 0xAF0) == (10, 3)
    # Assumptions: ordinary calls return, the module exists, and the same stream is used.
    mode = cfg(d, 0x307674, 0x30848C)
    mandatory(mode, 0x30792C, 0x308244, 0x3079B0)  # 1->4, on successful transition
    mandatory(mode, 0x307A8C, 0x308244, 0x307D68)  # 4->1
    assert not reachable(mode, 0x3082BC, 0x308244)  # failure path restores read offset
    on = cfg(d, 0x32E60C, 0x32EF00)
    mandatory(on, 0x32E60C, 0x32EEE8, 0x32E7BC, 0x32EA44, 0x32EB00, 0x32ECD0)
    off = cfg(d, 0x31A2E8, 0x31A7D8)
    mandatory(off, 0x31A2E8, 0x31A4D8, 0x31A374, 0x31A470)
    ctrl = cfg(d, 0x2C3D84, 0x2C4910)
    mandatory(ctrl, 0x2C3D84, 0x2C48EC, 0x2C40D0, 0x2C4804, 0x2C488C)
    assert not reachable(ctrl, 0x2C4804, 0x2C40D0)
    assert not reachable(ctrl, 0x2C488C, 0x2C4804)
    for skip in (False, True):
        for pending in (False, True):
            g = cfg(d, 0x2CACE8, 0x2CB020)
            g[0x2CAD14] = {0x2CAD18}  # BLM available
            g[0x2CAD18] = {0x2CAF5C if skip else 0x2CAD1C}
            g[0x2CAF34] = {0x2CAFDC if pending else 0x2CAF38}
            g[0x2CAFD8] = {0x2CAFDC if pending else 0x2CAF38}
            assert reachable(g, 0x2CACE8, 0x2CAF28) == (not skip)
            assert reachable(g, 0x2CACE8, 0x2CAFE4) == (not skip and pending)
            if not skip and pending:
                mandatory(g, 0x2CACE8, 0x2CAF74, 0x2CAF28, 0x2CAFE4, 0x2CAFF0)

    # Relative offsets only. Do not assume different addresses cannot alias.
    r = w = 0  # initial state only, before any mode transition
    for before, after in [(0, 1), (1, 2), (2, 1), (1, 0), (0, 1)]:
        change = before << 4 | after
        if change == 1:
            r = w = 0x1000000
        elif change == 0x12:
            r = 0
        elif change == 0x21:
            r = 0x1000000
        else:
            assert change == 0x10
        print(f"{before}->{after} offsets read {r:#x} write {w:#x}")
    for offset in (0, 0x1000000):  # zero write offset is an arithmetic control
        for label, base, step in (("S1-S2", 0x6C0B40, 40), ("S3-S6", 0x6B8800, 12)):
            print(f"{label} at write bias {offset:#x}: [{base+offset:#x}, "
                  f"{base+offset+step*36*56:#x}), stride {step}")
    print("Static checks only. No assertion of live mode, latch time or optical effect.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("image", type=Path, help="decoded 26B123 DCP including 4 KiB header")
    audit(p.parse_args().image.read_bytes())
