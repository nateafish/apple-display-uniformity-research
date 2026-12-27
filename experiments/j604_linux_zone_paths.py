"""J604 26B123. Static checks for the two BCAL packing loops and zero fill.

Checks direct branches, immediate references and aligned code offsets. Calls are assumed to
return normally, with stable descriptor fields. No execution or device access.
"""
import argparse
from hashlib import sha256
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

from j604_linux_lus_check import REFERENCE, apple, check
from j604_linux_stats_paths import reachable
from pza_timing_override import code, verify

TEXT, ENTRY, END, RETURN = 0x38820C, 0x2C4910, 0x2C5550, 0x2C5548


def direct(d):
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    md.skipdata = True
    outside, padding, stores, reads = [], [], [], []
    for pc, size, op, operands in md.disasm_lite(d[:TEXT], 0):
        check(size == 4, "unaligned decode")
        if op in ("b", "bl", "cbz", "cbnz", "tbz", "tbnz") or op.startswith("b."):
            target = int(operands.rsplit("#", 1)[1], 0)
            if ENTRY <= target < END and not ENTRY <= pc < END:
                outside.append((pc, target))
            if target == 0x2C548C:
                padding.append(pc)
        if op in ("adr", "adrp"):
            target = int(operands.rsplit("#", 1)[1], 0)
            check(not ENTRY <= target < END and not (op == "adrp" and target == 0x2C4000),
                  "address or page reference")
        if operands.endswith(", #0x19e]"):
            if op == "strb":
                stores.append(pc)
            if op == "ldrb" and 0x2C1400 <= pc < 0x2D4AC0:
                reads.append(pc)
    check(pc + size == TEXT, "short decode")
    check(struct.unpack_from("<I", d, 0x875EB8)[0] == 0x2D3FD8, "setup slot")
    check(not any(ENTRY <= struct.unpack_from("<I", d, pos)[0] < END
                  for pos in range((TEXT+7) & ~7, len(d)-7, 8)), "aligned code slot")
    check(outside == [(0x2C3D64, ENTRY), (0x2CAFE4, ENTRY)] and padding == [0x2C53A4],
          "unexpected direct entry")
    check(stores == [0x2D39D4] and reads == [0x2C4E30, 0x2C5220, 0x2C5398, 0x2C5450, 0x2C88A8],
          "unexpected byte access")


def paths(d):
    # Restrict only the outer validity, zone count and the two per-zone tests.
    # Allow both observer paths. The missing-axis case is a structural control.
    ins = code(d, ENTRY, END)
    writes = {0x2C52D8, 0x2C5358, 0x2C5420, 0x2C54C8}
    expected = (
        ({0x2C4940: 1}, set()),
        ({0x2C4940: 0, 0x2C51E4: 1}, set()),
        ({0x2C4940: 0, 0x2C51E4: 0, 0x2C5250: 0, 0x2C53A4: 0}, writes),
        ({0x2C4940: 0, 0x2C51E4: 0, 0x2C5250: 0, 0x2C53A4: 1}, writes - {0x2C5420}),
    )
    for fixed, wanted in expected:
        seen = reachable(ins, ENTRY, fixed)
        check(RETURN in seen and seen & writes == wanted, "zone branch")
        # Data stores must occur on normal return. Fill depends on remaining room.
        for pc in wanted & {0x2C52D8, 0x2C5420}:
            check(RETURN not in reachable(ins, ENTRY, fixed, pc), "optional data store")
    check([pc for pc, (op, a) in ins.items() if 0x2C5224 <= pc < 0x2C5528
           and a.startswith("w22,") and op != "str"] ==
          [0x2C5224, 0x2C53D8, 0x2C53F4, 0x2C53FC, 0x2C54A8], "offset word source")


def audit(raw):
    check(sha256(raw).hexdigest() == REFERENCE, "expected J604 26B123")
    check(raw[104:110] == b"__text" and struct.unpack_from("<QQI", raw, 136) ==
          (0, TEXT, 4096), "text section")
    d = raw[4096:]
    direct(d)
    verify(d, {
        # A,B,C consumed by both parser and receiver. Stride in halfwords = A+B*C.
        0x1B6440: "strb w2, [sp, #0xe2]", 0x1B6464: "strb w12, [sp, #0xf0]",
        0x1B6488: "strb w11, [sp, #0xfc]", 0x1B6500: "ldrb w8, [sp, #0xf0]",
        0x1B6504: "ldrb w9, [sp, #0xfc]", 0x1B6508: "ldrb w10, [sp, #0xe2]",
        0x1B6510: "madd w8, w9, w8, w10", 0x1B651C: "udiv w9, w9, w8",
        0x1B6524: "str w9, [sp, #0x118]", 0x2D3860: "ldr w10, [x1, #0x118]",
        0x2D39D0: "ldrb w8, [x1, #0xe2]", 0x2D39D4: "strb w8, [x0, #0x19e]",
        0x2D39D8: "ldrb w9, [x1, #0xf0]", 0x2D39DC: "strb w9, [x0, #0x1ac]",
        0x2D39E0: "ldrb w10, [x1, #0xfc]", 0x2D39E4: "strb w10, [x0, #0x1b8]",
        0x2D3B64: "madd w8, w10, w9, w8", 0x2D3BA4: "mul w8, w8, w11",
        0x2D40DC: "add x0, x19, #0xc4", 0x2D40E0: "mov w1, #0x110",
        0x2D40E4: "bl #0x57c0",  # Initialization clears both count and validity.
        0x2D3BAC: "lsl w8, w8, #1", 0x2D3BB0: "str w8, [x15, #0x1c8]",
        # The same BCAL valid flag controls four bits and the entire packer.
        0x2C3E04: "ldrb w8, [x0, #0x1d0]", 0x2C3E28: "mov w11, #0x34",
        0x2C3E30: "and w10, w10, #0x100000", 0x2C3E38: "csel w9, w10, wzr, ne",
        0x2C3E48: "orr w10, w10, w11", 0x2C3E4C: "orr w21, w10, w9",
        0x2C3E2C: "mul w11, w8, w11", 0x2C3E3C: "add w10, w11, w8, lsl #3",
        0x2C40AC: "mov w9, #0x17bc", 0x2C40B0: "movk w9, #0x11, lsl #16",
        0x2C40B4: "and w21, w21, w9", 0x2C40BC: "bfi w21, w8, #6, #1",
        0x2C3E88: "mov w10, #0x3624", 0x2C3EC8: "mov w23, #0x7000",
        0x2C3ECC: "mov w22, #0x20d0", 0x2C3ED0: "movk w23, #0x70, lsl #16",
        0x2C3EE4: "str wzr, [x9, w8, uxtw]", 0x2C4870: "and w9, w20, #0xff9fffff",
        0x2C4938: "ldrb w8, [x0, #0x1d0]", 0x2C4940: "b.ne #0x2c5528",
        # Counts and current-axis slots precede the two packed regions.
        0x2C4A7C: "mov w22, #0x42c4", 0x2C4A80: "movk w22, #0x6b, lsl #16",
        0x2C4E30: "ldrb w24, [x27, #0x19e]", 0x2C4E40: "orr w8, w24, w19, lsl #8",
        0x2C4E50: "orr w2, w8, w23, lsl #16", 0x2C4E5C: "add w1, w8, #0x204",
        0x2C4E98: "str x27, [sp, #0x20]", 0x2C4EA0: "add w27, w22, #0x208",
        0x2C4EA4: "cmp x25, x26", 0x2C4EA8: "b.hs #0x2c4eb8",
        0x2C4EB8: "mov w2, #0x3fff", 0x2C4EFC: "cmp x25, #6",
        0x2C51E0: "ldr w8, [x27, #0x1cc]", 0x2C51E4: "cbz w8, #0x2c5528",
        0x2C51F4: "mov w10, #0x6d60", 0x2C51FC: "udiv w11, w10, w9",
        0x2C5200: "mov w10, #0x20d0", 0x2C5204: "udiv w9, w10, w9",
        0x2C520C: "ldrb w9, [x27, #0x1ac]", 0x2C5210: "ldrb w10, [x27, #0x1b8]",
        0x2C521C: "mul w25, w10, w9", 0x2C5220: "ldrb w9, [x27, #0x19e]",
        0x2C5224: "mov w22, wzr", 0x2C5228: "add x23, x27, #0xf9c",
        0x2C522C: "add w28, w25, w9", 0x2C5250: "cbz w25, #0x2c5318",
        0x2C5288: "bfxil w21, w9, #0, #0xe", 0x2C52AC: "bfi w21, w8, #0x10, #0xe",
        0x2C52D8: "str w21, [x10, w8, uxtw]", 0x2C5358: "str w21, [x10, w8, uxtw]",
        # Offset data first. A=0 jumps directly to padding; fixed A=4 never does.
        0x2C5390: "ldr x27, [sp, #0x20]", 0x2C5398: "ldrb w8, [x27, #0x19e]",
        0x2C53A4: "cbz w8, #0x2c548c", 0x2C53A8: "add w24, w24, w25",
        0x2C53D0: "ldrh w10, [x23, x9, lsl #1]", 0x2C53D8: "bfxil w22, w10, #0, #0xd",
        0x2C53F4: "bfi w22, w9, #0x10, #0xd", 0x2C53FC: "and w22, w22, #0xe000ffff",
        0x2C5404: "mov w11, #0x8800", 0x2C540C: "movk w11, #0x6b, lsl #16",
        0x2C5420: "str w22, [x11, w9, uxtw]", 0x2C5448: "blraa x8, x16",
        0x2C544C: "ldr x8, [sp, #0x20]", 0x2C545C: "and x9, x8, #0xff",
        0x2C5450: "ldrb w9, [x8, #0x19e]", 0x2C5460: "add x27, x27, #2",
        0x2C5464: "cmp x27, x9", 0x2C5484: "lsr w8, w27, #1",
        0x2C5494: "add w26, w8, w28", 0x2C54A8: "and w22, w22, #0xe000e000",
        0x2C54C8: "str w22, [x10, w8, uxtw]", 0x2C5524: "b.lo #0x2c5238",
        0x2C88A8: "ldrb w16, [x20, #0x19e]", 0x2C88FC: "add x14, x20, #0xf9c",
        0x2C8920: "cbz w16, #0x2c89dc", 0x2C894C: "ldrh w26, [x14, x25, lsl #1]",
    })
    paths(d)
    print("26B123 static checks: two direct packer entries, no external direct branch into its body")
    print("N=2016 and capacity=2800 assumed. Rows below are arithmetic controls only.")
    for count in (4, 0):
        stride = count + 1*2
        active = (count + 1)//2
        print(f"A={count}: {stride} halfwords/zone, {active} offset words + "
              f"{8400//2800-active} padding, {2016*stride*2} sample bytes")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--apple", action="store_true")
    src.add_argument("--file", type=Path, help="public decoded DCP, with header")
    args = p.parse_args()
    audit(apple()[0] if args.apple else args.file.read_bytes())
