"""J604 / 26B123. Static checks on two consumers of the same BCAL samples.

Only the public DCP and board package are read. No firmware execution, request
construction, panel data, device access, or assumptions about live call order.
"""
import argparse
from hashlib import sha256, sha384
from pathlib import Path

from bcal_boot_order_static import calls, cfg, mandatory
from j604_linux_lus_check import REFERENCE, TOOLS, VENDOR, apple, check
from pza_axis_slots_static import reachable
from pza_timing_override import code, verify


def audit(raw, vendor):
    check(__debug__, "assertions required")
    check(sha256(raw).hexdigest() == REFERENCE and sha384(vendor).hexdigest() == VENDOR,
          "expected public J604 26B123 inputs")
    check(TOOLS["blocks"](vendor) == (13960, {
        ("BLAH", 316): 1, ("BLSP", 52): 260, ("BLTS", 112): 1}), "unexpected board records")
    d = raw[4096:]
    # Block 47: fixed descriptor plus a separate attachment pointer and length.
    verify(d, {
        0x2CB610: "mov w8, #0x2f", 0x2CB630: "str w8, [x0, #0x1c]",
        0x2CB634: "mov w8, #0x120", 0x2CB648: "str w8, [x0, #0x38]",
        0x2CB680: "adrp x16, #0x2d3000", 0x2CB684: "add x16, x16, #0x7bc",
        0x2CB68C: "stp xzr, x16, [x21, #0x40]", 0x2CB694: "str x19, [x21, #0x60]",
        0x2D339C: "ldr w9, [x0, #0x38]", 0x2D33A0: "cmp x2, x9",
        0x2D33A4: "b.ne #0x2d33e0", 0x2D3478: "bl #0x2d34c8",
        0x2D34D0: "ldp x4, x5, [x1, #0x28]", 0x2D34D4: "ldr x6, [x9, #0x48]",
        0x2D34D8: "ldr x0, [x9, #0x60]", 0x2D34DC: "mov x1, x8", 0x2D34E0: "braaz x6",
        0x2D37D8: "strb wzr, [x0, #0x1d0]", 0x2D37DC: "tbnz w9, #0, #0x2d3a98",
        0x2D37EC: "cbz x5, #0x2d382c", 0x2D37F0: "ldr w8, [x1, #0x10c]",
        0x2D37F4: "cmp w8, w5", 0x2D37F8: "b.ls #0x2d3854",
        0x2D3860: "ldr w10, [x1, #0x118]", 0x2D3864: "mul w8, w8, w9",
        0x2D3868: "cmp w10, w8", 0x2D386C: "b.ne #0x2d3a18",
        0x2D39D4: "strb w8, [x0, #0x19e]", 0x2D39DC: "strb w9, [x0, #0x1ac]",
        0x2D39E4: "strb w10, [x0, #0x1b8]", 0x2D3B64: "madd w8, w10, w9, w8",
        0x2D3B9C: "ldr w11, [x1, #0x118]", 0x2D3BA4: "mul w8, w8, w11",
        0x2D3BA8: "str w11, [x15, #0x1cc]", 0x2D3BAC: "lsl w8, w8, #1",
        0x2D3BB0: "str w8, [x15, #0x1c8]", 0x2D3C0C: "cmp w8, w5",
        0x2D3C44: "cbz w8, #0x2d3c78", 0x2D3C6C: "mov x1, x4",
        0x2D3C70: "add x0, x8, #0xf9c", 0x2D3C74: "bl #0x59fc",
        0x2D3C7C: "mov w8, wzr", 0x2D3C84: "orr w10, w10, #2",
        0x2D3C88: "str w10, [x9, #0x20]", 0x2D3C8C: "mov w10, #1",
        0x2D3C90: "strb w10, [x9, #0x1d0]", 0x2D3A9C: "mov w0, w8",
    })
    receiver = cfg(d, 0x2D37BC, 0x2D3C98)
    mandatory(receiver, 0x2D37BC, 0x2D3C90, 0x2D37D8, 0x2D37F0, 0x2D3860, 0x2D3BB0,
              0x2D3C0C, 0x2D3C44, 0x2D3C84, 0x2D3C88)
    mandatory(receiver, 0x2D3C48, 0x2D3C90, 0x2D3C74)  # nonempty body
    assert [(op, arg) for op, arg in code(d, 0x2D37BC, 0x2D3C98).values()
            if op.startswith("bl")] == [("bl", "#0x30858"), ("bl", "#0x59fc")]

    # Full and pending updates call the packer. The statistics writer is separate.
    branches, _ = calls(d, [(0, 0x38820C)], (0x2C4910, 0x2C71E8))
    assert branches == {0x2C4910: [0x2C3D64, 0x2CAFE4], 0x2C71E8: [0x2C6DFC]}
    check(b"UPBlock_PCC2DBlm_v5::set_mcpu_power" in d[0x839C47:0x839CA0], "power callback")
    verify(d, {
        0x2D37CC: "ldrb w9, [x0, #0xc0]", 0x2C62CC: "mov w2, wzr",
        0x2C62D0: "bl #0x2c6cc0", 0x2C63F0: "mov w2, #1", 0x2C63F4: "bl #0x2c6cc0",
        0x2C6CF0: "mov w19, w2", 0x2C6CFC: "cbz w2, #0x2c6d8c",
        0x2C6D54: "cbz w0, #0x2c6de8", 0x2C6DF0: "cbz w0, #0x2c6e4c",
        0x2C6E98: "strb w19, [x20, #0xc0]",
        0x2C3D64: "bl #0x2c4910", 0x2CAF34: "tbnz w8, #1, #0x2cafdc",
        0x2CAFE4: "bl #0x2c4910", 0x2CAFEC: "and w8, w8, #0xfffffffd",
        0x2CAFF0: "str w8, [x19, #0x20]", 0x2C4938: "ldrb w8, [x0, #0x1d0]",
        0x2C4954: "mov x27, x0", 0x2C5228: "add x23, x27, #0xf9c",
        0x2C5284: "ldrh w9, [x23, x8, lsl #1]", 0x2C5288: "bfxil w21, w9, #0, #0xe",
        0x2C53D0: "ldrh w10, [x23, x9, lsl #1]", 0x2C53D8: "bfxil w22, w10, #0, #0xd",
        # BLTS in the board package supplies parameters via block 70.
        0x1B5824: "mov w8, #0x5453", 0x1B5828: "movk w8, #0x424c, lsl #16",
        0x1B5844: "b #0x1ba1c8", 0x1BA358: "mov w0, #0x46", 0x1BA35C: "mov w2, #0x7c",
        0x2CBDE0: "mov w8, #0x46", 0x2CBE04: "mov w8, #0x7c",
        0x2CBE50: "adrp x16, #0x2cd000", 0x2CBE54: "add x16, x16, #0xe88",
        0x2CDEC0: "mov x17, #0x630", 0x2CDED4: "cbz w0, #0x2cdf64",
        0x2CDEE4: "add x22, x21, #0x2c, lsl #12", 0x2CDEE8: "add x0, x22, #0x4d0",
        0x2CDF58: "mov w8, #1", 0x2CDF5C: "strb w8, [x22, #0x4d0]",
        # Both parameter sources converge. 0x2be70 + 0x660 is 0x2c4d0.
        0x2C6DFC: "bl #0x2c71e8", 0x2C721C: "mov x20, x0",
        0x2C73F0: "add x8, x20, #0x2b, lsl #12", 0x2C73F4: "add x24, x8, #0xe70",
        0x2C81FC: "str x24, [sp, #0x20]", 0x2C8664: "mov x17, #0x630",
        0x2C867C: "ldr x24, [sp, #0x20]", 0x2C8680: "cbz w0, #0x2c8c84",
        0x2C86AC: "ldrb w8, [x24, #0x660]", 0x2C86BC: "b.ne #0x2c8738",
        0x2C86D0: "stp w10, w9, [sp, #0x38]", 0x2C8734: "b #0x2c87f0",
        0x2C87EC: "blraa x8, x16", 0x2C87F0: "ldrb w8, [x20, #0x1d0]",
        0x2C87F4: "tbz w8, #0, #0x2c887c", 0x2C88A0: "ldr w10, [x20, #0x1cc]",
        0x2C88A8: "ldrb w16, [x20, #0x19e]", 0x2C88B0: "ldrb w17, [x20, #0x1ac]",
        0x2C88B8: "ldrb w0, [x20, #0x1b8]", 0x2C88D4: "mul w1, w0, w17",
        0x2C88EC: "add w1, w16, w1, uxtb", 0x2C88FC: "add x14, x20, #0xf9c",
        0x2C8924: "madd w6, w1, w11, w0", 0x2C894C: "ldrh w26, [x14, x25, lsl #1]",
        0x2C8974: "ldrh w25, [x14, x25]", 0x2C8A2C: "fadd s2, s2, s5",
        0x2C8AF8: "fdiv s2, s2, s4", 0x2C8B24: "fmul s1, s0, s3",
        0x2C8B28: "fmul s0, s0, s2", 0x2C8B3C: "str w2, [sp, #0x3c]",
        0x2C8B40: "str s0, [sp, #0x38]", 0x2C8BF0: "ldr w2, [sp, #0x34]",
        0x2C8C3C: "mov w3, #0xb", 0x2C8C58: "mov w3, #0xb", 0x2C8C78: "mov w3, #0xa",
    })
    power = cfg(d, 0x2C6CC0, 0x2C6EB4)
    mandatory(power, 0x2C6CC0, 0x2C6DFC, 0x2C6CF0, 0x2C6CFC, 0x2C6D54, 0x2C6DF0)
    assert not reachable(power, 0x2C6D8C, 0x2C6DFC)  # power-off branch
    mandatory(power, 0x2C6DFC, 0x2C6EB0, 0x2C6E98)
    stats = cfg(d, 0x2C71E8, 0x2C9FD4)
    mandatory(stats, 0x2C71E8, 0x2C8B34, 0x2C73F4, 0x2C81FC, 0x2C867C, 0x2C8680,
              0x2C86AC, 0x2C87F0, 0x2C88A0, 0x2C8AF8)
    mandatory(stats, 0x2C86C0, 0x2C87F0, 0x2C86D0, 0x2C8734)
    mandatory(stats, 0x2C8738, 0x2C87F0, 0x2C8764, 0x2C8790, 0x2C87C0, 0x2C87EC)
    mandatory(stats, 0x2C88A8, 0x2C8B34, 0x2C88FC, 0x2C8AF8, 0x2C8B24)
    print("26B123 static checks passed: BCAL samples shared by packer and conditional statistics")
    print("BLTS/default parameters converge before the BCAL check; no live delivery or timing test")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true", help="read the public Apple archive")
    source.add_argument("--files", nargs=2, type=Path, metavar=("DCP", "DVEN"))
    args = parser.parse_args()
    audit(*(apple() if args.apple else (p.read_bytes() for p in args.files)))
