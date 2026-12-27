"""26B123 T8132 BLM shared parameters. Offline instruction checks only."""
import argparse
import struct
from hashlib import sha256
from pathlib import Path

from j604_linux_lus_check import REFERENCE, apple, check
from pza_timing_override import code, verify


def outgoing(ins, pc):
    op, args = ins[pc]
    if op in ("brk", "retab") or pc in (0x2C9FE8, 0x2C9FEC, 0x2CA004):
        return ()
    if op == "b":
        return (int(args[1:], 0),)
    if op.startswith("b.") or op in ("cbz", "cbnz", "tbz", "tbnz"):
        return (pc + 4, int(args.split("#")[-1], 0))
    return (pc + 4,)  # Assume normal return from calls.


def reachable(ins, start, choices, skip=None, stops=()):
    reached, todo = set(), [start]
    while todo:
        pc = todo.pop()
        if pc in reached or pc == skip:
            continue
        reached.add(pc)
        if pc in stops:
            continue
        dest = outgoing(ins, pc)
        if pc in choices:
            check(len(dest) == 2, "not a conditional")
            dest = (dest[choices[pc]],)
        todo.extend(dest)
    return reached


def check_trigger(d):
    # Stop at the dispatch calls or early return. Test both possible pre-checks.
    timing = code(d, 0x2C6214, 0x2C63F8)
    stops = {0x2C62D0, 0x2C63F4, 0x2C64B4}
    for allow, enable, active, expected in (
            (False, True, False, 0x2C64B4), (True, True, True, 0x2C64B4),
            (True, False, True, 0x2C62D0), (True, True, False, 0x2C63F4)):
        conditions = {0x2C625C: not allow, 0x2C6274: enable,
                      0x2C6334: not enable, 0x2C633C: active}
        seen = reachable(timing, 0x2C6214, conditions, stops=stops)
        check(seen & stops == {expected}, "unexpected dispatch decision")

    dispatch = code(d, 0x2C6CC0, 0x2C6EB4)
    # Test the toggle, successful preparation and second eligibility check separately.
    for usable, on, loaded, allow in ((0, 1, 1, 1), (1, 0, 1, 1), (1, 1, 0, 1),
                                      (1, 1, 1, 0), (1, 1, 1, 1)):
        conditions = {0x2C6CE4: usable, 0x2C6CFC: not on,
                      0x2C6D54: loaded, 0x2C6DF0: not allow}
        seen = reachable(dispatch, 0x2C6CC0, conditions)
        check(0x2C6EB0 in seen, "missing expected return")
        for pc, required in ((0x2C6DFC, usable and on and loaded and allow),
                             (0x2C6E90, usable and on and loaded),
                             (0x2C6E98, usable and (not on or loaded))):
            if required:
                check(0x2C6EB0 not in reachable(dispatch, 0x2C6CC0, conditions, pc),
                      "missing expected dispatch step")
            else:
                check(pc not in seen, "unexpected dispatch step")


def audit(raw):
    check(sha256(raw).hexdigest() == REFERENCE, "expected public 26B123 DCP")
    check(raw[104:110] == b"__text" and
          struct.unpack_from("<QQI", raw, 136) == (0, 0x38820C, 4096), "text section")
    d = raw[4096:]
    # Scan only directly encoded B and BL destinations. Indirect calls are not counted.
    targets, offsets = [], []
    for index, (w,) in enumerate(struct.iter_unpack("<I", d[:0x38820C])):
        pc = 4 * index
        if w & 0x7C000000 == 0x14000000:
            dest = pc + 4 * (((w & 0x3FFFFFF) ^ 0x2000000) - 0x2000000)
            if dest in (0x2C4910, 0x2C6CC0, 0x2C71E8):
                targets.append((pc, dest))
        if (w & 0xFFFF_FFE0) in (0x528C6680, 0x528C6700, 0x528C6780):
            offsets.append(pc)  # MOVZ Wn, #0x6334, #0x6338, or #0x633c
    check(targets == [(0x2C3D64, 0x2C4910), (0x2C62D0, 0x2C6CC0), (0x2C63F4, 0x2C6CC0),
                      (0x2C6DFC, 0x2C71E8), (0x2CAFE4, 0x2C4910)], "direct callers")
    check(offsets == [0x2C8B4C, 0x2C8B9C, 0x2C8BE8, 0x2C8E64, 0x2C8ED8, 0x2C8F24],
          "immediate offsets")
    for slot, target in [(0x875EA8 + 0x108, 0x2C6214), (0x87AFB0 + 0x160, 0x2FD4F4),
                         (0x87AFB0 + 0x630, 0x2FAB80), (0x879C30 + 0x1190, 0x2FF008)]:
        check(struct.unpack_from("<I", d, slot)[0] == target, "method slot")
    check(d.startswith(b"twod-backlight\0", 0x75620B), "capability key")
    verify(d, {
        0x2D3C70: "add x0, x8, #0xf9c", 0x2D3C84: "orr w10, w10, #2",
        0x2D3C90: "strb w10, [x9, #0x1d0]",
        0x2C6244: "mov w22, w2", 0x2C625C: "cbz w0, #0x2c64b4",
        0x2C6274: "tbnz w22, #0, #0x2c6338", 0x2C6334: "tbz w22, #0, #0x2c6278",
        0x2C64E8: "mov w0, #1", 0x2C64F0: "retab",
        0x2C6CF0: "mov w19, w2", 0x2C6D50: "blraa x8, x16",
        0x2C6258: "bl #0x2c2430", 0x2C62CC: "mov w2, wzr",
        0x2C6338: "ldrb w8, [x19, #0xc0]", 0x2C633C: "tbnz w8, #0, #0x2c64b4",
        0x2C63F0: "mov w2, #1", 0x2C6CE4: "tbz w8, #0, #0x2c6cf0",
        0x2C6CFC: "cbz w2, #0x2c6d8c", 0x2C6D54: "cbz w0, #0x2c6de8",
        0x2C6DEC: "bl #0x2c2430", 0x2C6DF0: "cbz w0, #0x2c6e4c",
        0x2C6DFC: "bl #0x2c71e8", 0x2C6E78: "mov w2, #2",
        0x2C6E90: "blraa x8, x16", 0x2C6E98: "strb w19, [x20, #0xc0]",
        # Main and secondary views differ by 16 bytes. Both query the same fields.
        0x28B414: "adrp x16, #0x879000", 0x28B418: "add x16, x16, #0xc20",
        0x28B41C: "add x16, x16, #0x10", 0x28B42C: "str x16, [x0]",
        0x28B438: "add x16, x16, #0x390", 0x28B43C: "add x16, x16, #1, lsl #12",
        0x28B474: "str x16, [x0, #0x10]", 0x2C245C: "mov x17, #0x160",
        0x2FD4F4: "ldrb w8, [x0, #0x3e0]", 0x2FD4FC: "ldr x8, [x0, #0x80]",
        0x2FD500: "mov w9, #0x6738", 0x2FD50C: "cmp w8, #2", 0x2FD51C: "mov w8, #0x3a94",
        0x2FAB80: "ldr x16, [x0, #-0x10]!", 0x2FAB90: "mov x17, #0x1190",
        0x2FF008: "ldrb w8, [x0, #0x3f0]", 0x2FF010: "ldr x8, [x0, #0x90]",
        0x2FF014: "mov w9, #0x6738", 0x2FF020: "cmp w8, #2", 0x2FF030: "mov w8, #0x3aa4",
        0x31AB00: "mov w9, #0x3aa0", 0x31AB04: "add x25, x19, x9",
        0x31ABFC: "adrp x1, #0x756000", 0x31AC04: "add x1, x1, #0x20b",
        0x31AC1C: "cbz x0, #0x31b480", 0x31AC40: "sturb w8, [x25, #4]",
        # Block 70 sets the source, not the final per-boot computed values.
        0x2CBDE0: "mov w8, #0x46", 0x2CBE50: "adrp x16, #0x2cd000",
        0x2CBE54: "add x16, x16, #0xe88", 0x2CBE5C: "stp xzr, x16, [x21, #0x40]",
        0x2CDEEC: "mov w1, #0x7c", 0x2CDF5C: "strb w8, [x22, #0x4d0]",
        0x2D4174: "add x0, x8, #0x3b0", 0x2D4178: "mov w1, #0x1a0",
        0x2C73F4: "add x24, x8, #0xe70", 0x2C81FC: "str x24, [sp, #0x20]",
        0x2C8664: "mov x17, #0x630", 0x2C8680: "cbz w0, #0x2c8c84",
        0x2C86AC: "ldrb w8, [x24, #0x660]", 0x2C86BC: "b.ne #0x2c8738",
        0x2C8734: "b #0x2c87f0", 0x2C87EC: "blraa x8, x16",
        0x2C87F0: "ldrb w8, [x20, #0x1d0]", 0x2C87F4: "tbz w8, #0, #0x2c887c",
        0x2C88A0: "ldr w10, [x20, #0x1cc]", 0x2C88FC: "add x14, x20, #0xf9c",
        0x2C8924: "madd w6, w1, w11, w0", 0x2C894C: "ldrh w26, [x14, x25, lsl #1]",
        0x2C8A2C: "fadd s2, s2, s5", 0x2C8AF4: "b.eq #0x2c8b44",
        0x2C88A4: "cbz w10, #0x2c8acc", 0x2C8920: "cbz w16, #0x2c89dc",
        0x2C8AF0: "fcmp s3, #0.0", 0x2C8AF8: "fdiv s2, s2, s4",
        0x2C8B4C: "mov w11, #0x6334", 0x2C8B64: "str w2, [x9, w10, uxtw]",
        0x2C8B9C: "mov w12, #0x6338", 0x2C8BB0: "str w2, [x9, w10, uxtw]",
        0x2C8BE8: "mov w12, #0x633c", 0x2C8BFC: "str w2, [x9, w10, uxtw]",
        0x2C8AFC: "and w8, w2, #0x1ffffff", 0x2C8B3C: "str w2, [sp, #0x3c]",
        0x2C8B40: "str s0, [sp, #0x38]", 0x2C8BF0: "ldr w2, [sp, #0x34]",
        0x2C8E2C: "mov x17, #0x630", 0x2C8E40: "tbnz w0, #0, #0x2c8f6c",
    })
    check_trigger(d)
    print("PASS: four timing decisions and five on/off dispatch paths")
    # Stable 2D capability, valid nonempty BCAL with offset axis, nonzero reference.
    ins = code(d, 0x2C71E8, 0x2CA008)
    check([pc for pc, (op, _) in ins.items() if op.startswith(("br", "ret")) and op != "brk"]
          == [0x2C9F60], "unexpected indirect branch or return")
    fixed = {0x2C8680: 0, 0x2C87F4: 0, 0x2C88A4: 0, 0x2C8920: 0,
             0x2C8AF4: 0, 0x2C8E40: 1}
    for source, selected in enumerate((0x2C86C0, 0x2C8738)):
        chosen = {**fixed, 0x2C86BC: source}
        seen = reachable(ins, 0x2C71E8, chosen)
        check(0x2C9F60 in seen and 0x2C8EA0 not in seen, "unexpected return or alternate writer")
        for pc in (selected, 0x2C87F0, 0x2C894C, 0x2C8A2C, 0x2C8AF8, 0x2C8B3C, 0x2C8B40,
                   0x2C8B64, 0x2C8BB0, 0x2C8BFC):
            check(0x2C9F60 not in reachable(ins, 0x2C71E8, chosen, pc), f"bypass {pc:#x}")
        # Invalid BCAL skips sampling. Zero reference keeps the sample, skips the rescale.
        # Both still write A, B and C from the selected source.
        for condition in (0x2C87F4, 0x2C8AF4):
            fallback = {**chosen, condition: 1}
            seen = reachable(ins, 0x2C71E8, fallback)
            check(0x2C9F60 in seen and 0x2C8B3C not in seen and 0x2C8B40 not in seen,
                  "incorrect fallback")
            check((0x2C894C in seen) == (condition == 0x2C8AF4), "incorrect sample path")
            for pc in (selected, 0x2C8B64, 0x2C8BB0, 0x2C8BFC):
                check(0x2C9F60 not in reachable(ins, 0x2C71E8, fallback, pc), "missing store")
    print("PASS: both 2D sources reach the same sample and coefficient operations")
    print("PASS: invalid BCAL or zero reference still writes the selected input values")
    print("Static paths only. Runtime source, values and optical effect are unknown.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--file", type=Path)
    args = parser.parse_args()
    audit(apple()[0] if args.apple else args.file.read_bytes())
