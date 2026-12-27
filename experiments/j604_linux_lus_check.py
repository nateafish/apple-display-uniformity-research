"""J604 26B123 public BLSP -> LUS. No per-panel data, display IPC or device writes.

Check the parser and receiver statically. Exercise only the pure index calculation
in private emulated RAM with reconstructed dimensions. No firmware boot or IPC.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256, sha384
from pathlib import Path
import runpy
import struct
import zipfile

import unicorn as uc
from unicorn import arm64_const as arm

from factory_bcal import check
from j604_blm_builds import MEMBER, REFERENCE
from pza_timing_override import verify

VENDOR = ("8088d58e2cbfec1f870520cb6311bbe0727d76d717f012b3"
          "76bd3a97faae6f1257e0c3e11c8c1586c74c37ac3637bad7")
TOOLS = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/compare-public-j604-dven.py"))


def apple():
    from pza_generations import fetch

    path = MEMBER["url"].split("updates.cdn-apple.com/")[1]
    with zipfile.ZipFile(TOOLS["PublicZip"](path, 25595669503)) as archive:
        ids = TOOLS["identities_for"](archive, "26B123")
        matches = [i for i in ids if i["Info"]["DeviceClass"].lower() == "j604ap"
                   and TOOLS["COMPONENT"] in i["Manifest"]]
        check(len(matches) == 2, "unexpected manifest entries")
        vendor, _ = TOOLS["read_member"](archive, ids, "J604")
    return fetch(MEMBER), vendor


def static_checks(d):
    # Offsets relative to the public image after the 4 KiB header.
    verify(d, {
        # BLSP v2 dispatch, three key components, group selector, list head.
        0x1B5814: "mov w8, #0x5350", 0x1B5818: "movk w8, #0x424c, lsl #16",
        0x1B5820: "b.eq #0x1b5c28", 0x1B5C38: "b #0x1b826c",
        0x1B82DC: "ldrh w24, [x10]", 0x1B82F0: "ldrh w26, [x10, #2]",
        0x1B8310: "ldrb w27, [x11]", 0x1B8340: "ldur w28, [x10, #5]",
        0x1B8350: "mov w8, #0x56f9", 0x1B8354: "movk w8, #0x111, lsl #16",
        0x1B8358: "mov w9, #0xae15", 0x1B8360: "movk w9, #0x147, lsl #16",
        0x1B8370: "csel w21, w9, w8, eq", 0x1B8408: "lsl w22, w26, #8",
        0x1B8410: "stp w22, w24, [x20, #8]", 0x1B8414: "stp w27, w28, [x20, #0x10]",
        0x1B8528: "mov w2, w21", 0x1B852C: "bl #0x1b52e8",
        0x1B52F4: "mov w8, #0x1768", 0x1B5348: "str x1, [x8, w2, uxtw #3]",
        # Convert raw keys to indices. Config precedes rows. Check cleanup too.
        0x1C3FE0: "bl #0x1b5e68", 0x1B5E74: "mov w9, #0x1768",
        0x1B5EFC: "str w1, [x13, #8]", 0x1B5F30: "str w1, [x13, #0xc]",
        0x1B5F64: "str w1, [x13, #0x10]", 0x1C63B0: "tbz w8, #2, #0x1c63c8",
        0x1C63B8: "bl #0x1b601c", 0x1C63BC: "cbz w0, #0x1c63c8",
        0x1C63C4: "bl #0x1b6124", 0x1B6038: "mov w10, #0x1768",
        0x1B6080: "mov w0, #0x37", 0x1B60A8: "blraaz x9",
        0x1B6150: "mov w9, #0x1768", 0x1B61B8: "rev64 v0.2s, v0.2s",
        0x1B61C0: "mov w0, #0x36", 0x1B61D0: "blraaz x8",
        0x1B6208: "cbnz x27, #0x1b6198", 0x1C52FC: "mov w8, #0x1768",
        0x1C5314: "bl #0x2b064", 0x1C531C: "str x24, [x22, x21, lsl #3]",
        # 55: reset and prepare group storage. 54: distinct causes share one log.
        0x2CB790: "mov w8, #0x37", 0x2CB814: "adrp x16, #0x2d2000",
        0x2CB818: "add x16, x16, #0x3d0", 0x2D2454: "bl #0x2d2578",
        0x2D25AC: "bl #0x2b064", 0x2D24D4: "bl #0x2d25ec",
        0x2D24FC: "str wzr, [x8, #0x40]", 0x2D2504: "stp q0, q0, [x8, #0x20]",
        0x2CB6C8: "mov w8, #0x36", 0x2CB74C: "adrp x16, #0x2d2000",
        0x2CB750: "add x16, x16, #0xd3c", 0x2D2DDC: "bl #0x2c6050",
        0x2D2DE0: "lsr x8, x0, #0x20", 0x2D2DE4: "cbnz x8, #0x2d2e3c",
        0x2D2DF0: "adrp x3, #0x839000", 0x2D2E00: "add x3, x3, #0xe4c",
        0x2D2E68: "ldrb w9, [x25, #0x46]", 0x2D2E6C: "tbnz w9, #0, #0x2d2de8",
        0x2D2E74: "cbz x9, #0x2d2de8", 0x2D2E80: "ldrb w8, [x24, #0x40]",
        0x2D2E88: "b.eq #0x2d2de8", 0x2D2EC8: "strb w9, [x24, #0x40]",
        0x2D2F10: "strb w13, [x25, #0x46]",
    })
    for offset, text in [(0x82174D, b"Parser e: duplicate tables"),
                         (0x823EB9, b"Parser i: set LUS table config succeeded"),
                         (0x823EE3, b"Parser e: failed to set LUS LUT"),
                         (0x839E4C, b"%s: nonexistent or duplicate LUS entry")]:
        check(d.startswith(text, offset), "unexpected log label")


def groups(vendor):
    check(TOOLS["blocks"](vendor) == (13960, {
        ("BLAH", 316): 1, ("BLSP", 52): 260, ("BLTS", 112): 1}), "unexpected vendor file")
    grouped = defaultdict(list)
    pos = 23 + 12
    while pos < len(vendor):
        tag, version, words = struct.unpack_from("<4sII", vendor, pos)
        if tag == b"PSLB":
            check(version == 2 << 16, "unexpected BLSP version")
            a, b, c, selector = struct.unpack_from("<HHBI", vendor, pos + 12)
            group = {0x11156F9: 1, 0x147AE15: 2}.get(selector, 0)
            grouped[group].append((a, b << 8, c))
        pos += 4 * words
    check(set(grouped) == {0, 2}, "unexpected groups")
    return grouped


def index_check(d, grouped):
    # One read-only, call-free helper. Give it dimensions, not panel samples.
    vm = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    obj, start, end = 0x10000, 0x2C6050, 0x2C60EC
    vm.mem_map(start & ~4095, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    vm.mem_write(start, d[start:end])
    vm.mem_map(obj, 4096, uc.UC_PROT_READ)
    for group, rows in sorted(grouped.items()):
        axes = [sorted(set(values)) for values in zip(*rows)]
        extra = {a for a, _, c in rows if c}
        check([len(x) for x in axes] == [9, 10, 2] and extra == set(axes[0][:4]),
              "unexpected grid")
        check(len({x % 32 for x in extra}) == 4, "unexpected count mask")
        check(Counter(r[2] for r in rows) == {0: 90, 1: 40}, "unexpected row count")
        vm.mem_write(obj + 0x420 + 32 * group, struct.pack("<Q", obj))
        vm.mem_write(obj + 0x348 + 72 * group + 0x3E, struct.pack("<4H", 10, 9, 2, 4))
        slots = []
        for row in rows:
            indices = [axis.index(value) for axis, value in zip(axes, row)]
            for reg, value in zip((arm.UC_ARM64_REG_X0, arm.UC_ARM64_REG_X1,
                                   arm.UC_ARM64_REG_X2, arm.UC_ARM64_REG_X3,
                                   arm.UC_ARM64_REG_X4), [obj, *indices, group]):
                vm.reg_write(reg, value)
            vm.reg_write(arm.UC_ARM64_REG_LR, end)
            vm.emu_start(start, end, count=64)
            check(vm.reg_read(arm.UC_ARM64_REG_PC) == end, "index call did not finish")
            result = vm.reg_read(arm.UC_ARM64_REG_X0)
            check(result >> 32 == 1, "lookup failed")
            slots.append(result & 0xFFFFFFFF)
        check(sorted(slots) == list(range(130)), "missing or duplicate slot")
        print(f"Group {group}: 130 rows (90 + 40), 130 distinct slots, all in range")


def audit(raw, vendor):
    check(sha256(raw).hexdigest() == REFERENCE and sha384(vendor).hexdigest() == VENDOR,
          "expected public J604 26B123 assets")
    d = raw[4096:]
    static_checks(d)
    grouped = groups(vendor)
    index_check(d, grouped)
    # A control with one repeated key and the same marginal counts.
    grouped[0][0] = grouped[0][1]
    try:
        index_check(d, grouped)
    except ValueError as exc:
        if str(exc) != "missing or duplicate slot":
            raise
        print("PASS: duplicate-key control rejected")
    else:
        raise ValueError("missed the duplicate-key control")
    print("PASS: public inputs and index arithmetic only. Runtime LUS state unknown.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true", help="read public Apple ranges into memory")
    source.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN_IM4P"),
                        help="use existing public data offline, DCP with 4 KiB header")
    args = parser.parse_args()
    if args.apple:
        audit(*apple())
    else:
        audit(*(path.read_bytes() for path in args.files))
