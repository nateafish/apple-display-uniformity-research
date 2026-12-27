"""J604, 26B123: compare vendor and normal ADCL parse lifetimes, statically.

Pin the two public assets, inspect selected instructions and control flow, then
apply an independent Python model to the public vendor keys. No code from the
image is run. No panel data, IPC, hardware, local firmware discovery or writes.
The second pass is CONDITIONAL on the same parser and surviving list nodes.
"""
import argparse
from collections import Counter
from hashlib import sha256, sha384
from pathlib import Path
import struct

from bcal_boot_order_static import calls, cfg, mandatory
from factory_bcal import check
from j604_linux_lus_check import REFERENCE, VENDOR, apple, groups, static_checks
from pza_timing_override import code, verify, word


def switch(d, table, base, n):
    return [base + struct.unpack_from("<i", d, table + 4 * i)[0] for i in range(n)]


def sources(d):
    """Resource 7 and 13, plus independent ADCL and index notifications."""
    # For a matching display instance, the target service uses its secondary
    # pipeline interface. The table includes wrappers adjusting this by 16.
    for table, offset, target in [
        (0x89D840, 0x50, 0x286970), (0x89D840, 0x58, 0x286948),
        (0x87AFB0, 0x600, 0x2FB3C0), (0x87AFB0, 0x608, 0x2FAC7C),
        (0x87AFB0, 0x998, 0x2F8544), (0x87AFB0, 0xA18, 0x2F828C),
        (0x879C30, 0x1098, 0x2FAC84),
    ]:
        check(word(d, table + offset) == target, "unexpected pipeline method")
    cases = switch(d, 0x1AEFDC, 0x1AE24C, 17)
    check((cases[7 - 3], cases[13 - 3]) == (0x1AE378, 0x1AE3C0), "resource table")
    verify(d, {
        0x1AE1DC: "add x8, x26, x26, lsl #2", 0x1AE1E0: "add x8, x20, x8, lsl #2",
        0x1AE214: "tbnz w10, #0, #0x1aee0c", 0x1AE220: "sub w16, w9, #3",
        0x1AE240: "adrp x17, #0x1ae000", 0x1AE244: "add x17, x17, #0xfdc",
        0x1AE24C: "adr x17, #0x1ae24c", 0x1AE254: "br x16",
        0x1AE38C: "b #0x1ae954", 0x1AE9A8: "cbz x0, #0x1aed10",
        0x1AE9F4: "ldr x9, [x16, #0x50]!", 0x1AE9FC: "blraa x9, x16",
        0x1AE3D4: "b #0x1aeb28", 0x1AEB6C: "cbz x0, #0x1aedb4",
        0x1AEBAC: "ldr x8, [x16, #0x58]!", 0x1AEBB4: "blraa x8, x16",
        0x1AEE0C: "add x26, x26, #1", 0x1AEE14: "b.ne #0x1ae1dc",
        0x286948: "ldr x0, [x0, #0x8c8]", 0x28694C: "ldr x16, [x0, #0x10]!",
        0x28695C: "mov x17, #0x608", 0x28696C: "braa x2, x16",
        0x286970: "ldr x0, [x0, #0x8c8]", 0x286974: "ldr x16, [x0, #0x10]!",
        0x286984: "mov x17, #0x600", 0x286994: "braa x4, x16",
        0x2FAC7C: "sub x0, x0, #0x10", 0x2FAC80: "b #0x2fac84",
        0x2FB3C0: "sub x0, x0, #0x10", 0x2FB3C4: "b #0x2fb3c8",
        # Resource 7 may skip parsing after a successful aggregate result.
        0x2FB3E0: "add x8, x0, #0x16, lsl #12", 0x2FB3E4: "add x22, x8, #0xde4",
        0x2FB3E8: "ldrb w8, [x22]", 0x2FB3F0: "b.ne #0x2fb428",
        0x2FB424: "b #0x30858", 0x2FB4B0: "ldr x8, [x19, #0x158]",
        0x2FB4C8: "mov x0, x8", 0x2FB4CC: "bl #0x1c33dc",
        0x2FB4D8: "mov w20, w0", 0x2FB510: "strb w20, [x22]",
    })
    res = cfg(d, 0x1AE198, 0x1AEFDC)
    res[0x1AE254] = set(cases)
    for case, target in [(0x1AE378, 0x1AE9FC), (0x1AE3C0, 0x1AEBB4)]:
        mandatory(res, 0x1AE198, target, 0x1AE214, 0x1AE254, case)
        mandatory(res, target, 0x1AEFBC, 0x1AEE0C)
    # These are separate property comparisons, not steps in a single reload.
    check(d.startswith(b"display-data-adcl\0IOMFB: reloading ADCl FDR data", 0x841A27)
          and d.startswith(b"color-accuracy-index\0", 0x756581), "notification keys")
    verify(d, {
        0x333F14: "adrp x22, #0x841000", 0x333F18: "add x22, x22, #0xa27",
        0x333F24: "bl #0x196000", 0x333F28: "cbz w0, #0x333f84",
        0x333F5C: "bl #0x29971c", 0x299790: "bl #0x2997f4",
        0x299808: "ldr x0, [x0, #0x5ee8]", 0x29980C: "ldr x16, [x0, #0x10]!",
        0x29981C: "mov x17, #0x998", 0x29982C: "blraa x8, x16",
        0x299830: "mov w20, w0", 0x299858: "blraa x8, x17", 0x299860: "mov w0, w20",
        0x2F8544: "sub x0, x0, #0x10", 0x2F8548: "b #0x2f854c",
        0x2F859C: "adrp x22, #0x841000", 0x2F85A0: "add x22, x22, #0xa27",
        0x2F85CC: "cbz x20, #0x2f8640", 0x2F85D4: "cbz x21, #0x2f8640",
        0x2F86A0: "ldr x8, [x19, #0x158]", 0x2F86A8: "mov x1, x20",
        0x2F86B0: "mov w2, w21", 0x2F86B8: "mov x0, x8", 0x2F86BC: "bl #0x1c33dc",
        0x334024: "adrp x22, #0x756000", 0x334028: "add x22, x22, #0x581",
        0x334034: "bl #0x196000", 0x334038: "cbz w0, #0x334074",
        0x33404C: "bl #0x299b0c", 0x299B80: "bl #0x299be4",
        0x299BF8: "ldr x0, [x0, #0x5ee8]", 0x299BFC: "ldr x16, [x0, #0x10]!",
        0x299C0C: "mov x17, #0xa18", 0x299C1C: "blraa x8, x16",
        0x2F8298: "sub x0, x0, #0x10", 0x2F829C: "bl #0x2f82ac",
        0x2F8320: "mov x0, x19", 0x2F8324: "mov x1, xzr",
        0x2F8334: "mov x17, #0x1098", 0x2F8344: "blraa x8, x16",
    })


def lifetimes(d):
    # Scope: direct B/BL in the specified region, indirect callbacks opaque.
    expected = {
        0x1B56D0: [0x1C35D8, 0x2FB004, 0x2FB0E4],
        0x1B5E68: [0x1C3FE0, 0x2FB1C0], 0x1B601C: [0x1C63B8, 0x2FB1D4],
        0x1B6124: [0x1C63C4, 0x2FB1E0], 0x1C33DC: [0x2F86BC, 0x2FB4CC],
        0x1C5B98: [0x1C521C],
    }
    check(calls(d, [(0x170000, 0x350000)], expected)[0] == expected, "direct calls")
    verify(d, {
        0x31F2A4: "bl #0x1b4c48", 0x31F2A8: "str x0, [x19, #0x158]",
        0x31F2DC: "bl #0x1b4c48", 0x31F2E0: "str x0, [x19, #0x1c0]",
        0x1B4C68: "add x0, x19, #0x28", 0x1B4C6C: "mov w1, #0x1c58",
        0x1B4C70: "bl #0x57c0",
        # Vendor cache at +0x16d80. A null new argument may reuse it.
        0x2FACB4: "mov x20, x1", 0x2FACBC: "adrp x1, #0x756000",
        0x2FACC0: "add x1, x1, #0x581", 0x2FACF8: "blraa x8, x16",
        0x2FACFC: "mov w21, w0", 0x2FAD00: "cbz x20, #0x2fad54",
        0x2FAD30: "str x20, [x22]", 0x2FAD54: "add x8, x19, #0x16, lsl #12",
        0x2FAD58: "add x22, x8, #0xd80", 0x2FAD5C: "ldr x8, [x22]",
        0x2FAD60: "cbz x8, #0x2faf40", 0x2FAD64: "ldr x8, [x19, #0x158]",
        0x2FAD70: "and w8, w8, w21", 0x2FAD78: "b.ne #0x2faf40",
        0x2FADF0: "ldr x20, [x19, #0x158]", 0x2FAFC4: "b.ne #0x2faff4",
        0x2FAFF4: "mov x0, x20", 0x2FB004: "bl #0x1b56d0",
        0x2FB074: "b #0x2fafe8", 0x2FAFEC: "b.ls #0x2fb07c",
        0x2FB080: "b #0x2fb1bc", 0x2FB1BC: "mov x0, x20",
        0x2FB1C0: "bl #0x1b5e68", 0x2FB1C4: "cbz w0, #0x2fb1e4",
        0x2FB1CC: "tbz w8, #2, #0x2fb1e4", 0x2FB1D4: "bl #0x1b601c",
        0x2FB1D8: "cbz w0, #0x2fb1e4", 0x2FB1E0: "bl #0x1b6124",
    })
    vendor = cfg(d, 0x2FAC84, 0x2FB3C0)
    mandatory(vendor, 0x2FAC84, 0x2FB004, 0x2FAD5C, 0x2FAD78, 0x2FADF0)
    mandatory(vendor, 0x2FB004, 0x2FB1E0, 0x2FB1C0, 0x2FB1CC, 0x2FB1D4)
    # No direct free, zero-fill or normal parser call in this routine.
    direct = {arg for op, arg in code(d, 0x2FAC84, 0x2FB3C0).values() if op == "bl"}
    check(direct == {f"#{addr:#x}" for addr in (
        0x1AAFE4, 0x1B4C94, 0x30858, 0x1B56D0, 0x1B5E68, 0x1B601C, 0x1B6124, 0x57A8
    )}, "vendor calls")
    verify(d, {
        # Per-record setup resets a cursor, not the list heads. Block 47 is
        # dispatched before the normal aggregate checks, even in a tiny ADCL.
        0x1C3438: "mov x19, x0", 0x1C345C: "strh wzr, [x19, #0x1c0e]",
        0x1C35C8: "mov x0, x19", 0x1C35D8: "bl #0x1b56d0",
        0x1B56F8: "stp x1, x8, [x0, #0x18]", 0x1B58F4: "mov w8, #0x414c",
        0x1B58F8: "movk w8, #0x4243, lsl #16", 0x1B5914: "b #0x1b6278",
        0x1B6578: "mov w0, #0x2f", 0x1B6584: "blraaz x8",
        0x1C3584: "b.lo #0x1c36ac", 0x1C36B8: "cbz x8, #0x1c38d0",
        0x1C38D4: "cbz x8, #0x1c3918", 0x1C391C: "b #0x1c3fdc",
        0x1C3FDC: "mov x0, x19", 0x1C3FF0: "str w0, [sp, #0x44]",
        0x1C520C: "ldr w8, [sp, #0x44]", 0x1C5218: "and w26, w26, w8",
        0x1C521C: "bl #0x1c5b98", 0x1C5220: "ldr x28, [x19, #0x1638]",
        0x1C5BE4: "tbz w8, #0, #0x1c63ac", 0x1C63AC: "ldrh w8, [x19, #0x28]",
        0x1C63C8: "ldrh w8, [x19, #0x28]",
        0x1C5304: "add x22, x19, x8", 0x1C5308: "ldr x0, [x22, x21, lsl #3]",
        0x1C5310: "ldr x24, [x0]", 0x1C5320: "cbnz x24, #0x1c5310",
        0x1C5328: "cmp x21, #3", 0x1C532C: "b.ne #0x1c5308",
        0x1C5804: "add x0, x19, #0x28", 0x1C5808: "mov w1, #0x1c58",
        0x1C580C: "bl #0x57c0", 0x1C582C: "bl #0x30858",
    })
    check(d.startswith(b"Parser i: all done", 0x8218C0), "completion label")
    normal = cfg(d, 0x1C33DC, 0x1C5A80)
    normal[0x1C43D8] = set(switch(d, 0x1C5B3C, 0x1C43D0, 12))
    normal[0x1C5448] = set(switch(d, 0x1C5B6C, 0x1C5440, 11))
    mandatory(normal, 0x1C35D8, 0x1C582C, 0x1C3FE0, 0x1C521C, 0x1C52FC, 0x1C580C)
    # A row failure changes w26 local to the sender but the caller goes on.
    verify(d, {
        0x1B61D4: "tbnz w0, #0, #0x1b6204", 0x1B61FC: "bl #0x30858",
        0x1B6200: "mov w26, wzr", 0x1B6204: "ldr x27, [x27]",
        0x1B6214: "b.ne #0x1b6188", 0x1C524C: "and w21, w26, w21",
        0x1C5250: "and w22, w22, w27", 0x1C5280: "and w21, w21, w22",
        0x1C5284: "and w20, w20, w25", 0x1C52B4: "and w20, w21, w20",
        0x1C52E0: "and w20, w20, w24", 0x1C350C: "mov w0, w20",
    })


def conversion(d):
    # Common check also verifies the public BLSP layout, group selector, send
    # order, and receiver setup. No call to the optional emulated index check.
    static_checks(d)
    verify(d, {
        0x1B8380: "mov w8, #0x58", 0x1B8388: "mov w9, #0x1660",
        0x1B8398: "mov w8, #1", 0x1B839C: "str w8, [x23]",
        0x1B84E4: "mov w0, w22", 0x1B84E8: "add x1, x23, #8",
        0x1B84EC: "add x2, x23, #0x46", 0x1B84F0: "bl #0x1c3034",
        0x1B8504: "bl #0x1c3104", 0x1B8518: "bl #0x1c31dc",
        0x1B8524: "mov x1, x20", 0x1B5344: "str x9, [x1]",
        # For +8, the row holds the b << 8 key. Search the original axis.
        # No match goes straight to the store with the original length in w1.
        0x1B5E78: "mov w10, #0x1660", 0x1B5E80: "mov w12, wzr",
        0x1B5E90: "ldr x13, [x9, x8, lsl #3]", 0x1B5E94: "cbz x13, #0x1b5fa0",
        0x1B5EA4: "cmp w14, #1", 0x1B5EA8: "b.ne #0x1b5f9c",
        0x1B5EC0: "add x15, x12, #8", 0x1B5ECC: "ldrh w1, [x12, #0x46]",
        0x1B5ED4: "ldr w2, [x13, #8]", 0x1B5ED8: "mov x3, xzr",
        0x1B5EDC: "ldr w4, [x15, x3, lsl #2]", 0x1B5EE0: "cmp w4, w2",
        0x1B5EE4: "b.eq #0x1b5ef8", 0x1B5EE8: "add x3, x3, #1",
        0x1B5EEC: "cmp x1, x3", 0x1B5EF0: "b.ne #0x1b5edc",
        0x1B5EF4: "b #0x1b5efc", 0x1B5EF8: "mov w1, w3",
        0x1B5F00: "ldrh w1, [x12, #0x48]", 0x1B5F08: "ldr w2, [x13, #0xc]",
        0x1B5F28: "b #0x1b5f30", 0x1B5F2C: "mov w1, w3",
        0x1B5F34: "ldrh w1, [x12, #0x4a]", 0x1B5F3C: "ldr w2, [x13, #0x10]",
        0x1B5F5C: "b #0x1b5f64", 0x1B5F60: "mov w1, w3",
        0x1B5F68: "ldr x13, [x13]", 0x1B5F6C: "add w14, w14, #1",
        0x1B5F70: "cbnz x13, #0x1b5ecc", 0x1B5F88: "madd w13, w13, w15, w17",
        0x1B5F90: "mul w12, w13, w12", 0x1B5F94: "cmp w14, w12",
        0x1B5F98: "b.lo #0x1b5ff0", 0x1B5F9C: "mov w12, #1",
        0x1B5FB4: "mov w9, #4", 0x1B5FBC: "and w8, w8, #0xfffffffb",
        0x1B5FC4: "strh w8, [x0, #0x28]", 0x1B5FC8: "mov w0, #1",
        # +8 and +12 are reversed when forwarded. Block 55 stores the
        # dimensions separately, before 54 looks up each row in a,b,c order.
        0x1B6090: "orr x8, x8, #4", 0x1B60A0: "add x1, x23, x8",
        0x2D245C: "ldrh w8, [x20, #0x42]", 0x2D2470: "strh w8, [x21, #0x3e]",
        0x2D2474: "ldrh w9, [x20, #0x44]", 0x2D2478: "strh w9, [x21, #0x40]",
        0x1B61A4: "str w8, [x1, #0x18]!", 0x1B61AC: "ldur d0, [x1, #-0x10]",
        0x1B61CC: "str d0, [sp, #0x18]", 0x2D2DC0: "ldp x21, x22, [x2]",
        0x2D2DCC: "mov w1, w21", 0x2D2DD0: "mov w2, w22",
        0x2C6070: "ldrh w8, [x10, #0x40]", 0x2C6074: "cmp w1, w8",
        0x2C6078: "b.hs #0x2c60a4", 0x2C607C: "ldrh w8, [x10, #0x3e]",
        0x2C6080: "cmp w2, w8", 0x2C6084: "b.hs #0x2c60a4",
        0x2C6098: "cmp w1, w10", 0x2C60A0: "cbz w3, #0x2c60bc",
        0x2C60A4: "mov w8, wzr", 0x2C60A8: "mov w9, wzr", 0x2C60AC: "mov x10, xzr",
    })


def model(rows):
    # Use the caller's (a,b,c) order, not the internal node's (b,a,c).
    axes = [sorted(set(axis)) for axis in zip(*rows)]
    na, nb, nc = map(len, axes)
    extra = {a for a, _, c in rows if c}
    check((na, nb, nc) == (9, 10, 2) and extra == set(axes[0][:4]), "dimensions")
    check(len({a % 32 for a in extra}) == len(extra), "count mask")
    check(len(rows) == (na + len(extra) * (nc - 1)) * nb == 130, "row count")
    check(set(range(nb)).isdisjoint(axes[1]), "b domain overlaps its indices")

    def convert(values):
        return [tuple(ax.index(v) if v in ax else len(ax) for ax, v in zip(axes, row))
                for row in values]

    def first_rejection(row):
        a, b, c = row
        if a >= na:
            return "a"
        if b >= nb:
            return "b"
        if c >= nc or (a >= len(extra) and c):
            return "c"
        return "valid"

    first = convert(rows)
    second = convert(first)
    check(len(set(first)) == 130 and all(first_rejection(r) == "valid" for r in first),
          "fresh conversion")
    check(all(b == nb for _, b, _ in second), "out-of-range b")
    check(Counter(map(first_rejection, second)) == {"a": 40, "b": 90}, "second conversion")
    check(convert(rows) == first and convert([]) == [], "fresh or empty list")
    return len(first), len(second)


def audit(raw, vendor):
    check(sha256(raw).hexdigest() == REFERENCE and sha384(vendor).hexdigest() == VENDOR,
          "expected public 26B123 DCP and J604-dven")
    d = raw[4096:]
    sources(d)
    lifetimes(d)
    conversion(d)
    for group, rows in sorted(groups(vendor).items()):
        fresh, reused = model(rows)
        print(f"Group {group}: {fresh} fresh valid. If retained, {reused} rejected (40 a + 90 b).")
    print("Static paths + Python model only. No observed order, parser identity or hardware state.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O: control-flow assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true", help="read public Apple ranges into memory")
    source.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN_IM4P"))
    args = parser.parse_args()
    audit(*apple() if args.apple else (p.read_bytes() for p in args.files))
