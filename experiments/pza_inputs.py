"""J604: find a supported PZA selector in the registered BLM block inputs.

Static, read-only. Does not load a calibration service or call a display API.
Requires the same staged kernel and DCP builds as pza_tunables.
"""

import json
import plistlib
import re
import struct
import subprocess

from lac_read import check, validate
from pza_tunables import im, md, segs, where

OWNER = "/usr/bin/IOMFB_FDR_Loader"
PERM = "com.apple.private.iomfb.set-block"
PROFILE = PERM + "-client-profile"


def at(p, fmt):
    return struct.unpack_from("<" + fmt, im, where(p, struct.calcsize("<" + fmt)))


def string(p):
    i = where(p)
    return bytes(im[i : i + 100]).split(b"\0")[0].decode("ascii")


def ap():
    base = min(v for v, size, f, n in segs)

    def ptr(p):
        return base + at(p, "I")[0]

    def inst(p):
        return next(md.disasm_lite(im[where(p) : where(p) + 4], p))[2:]

    check(inst(0xAE98A50) == ("bl", "#0xae965ec"), "normal dispatch")
    check(inst(0xAE95DFC) == ("cmp", "x23, #5"), "release profile count")
    check(
        string(0x7B12F72) == PROFILE and string(0x7B132A6) == PERM,
        "profile and permission",
    )
    check(
        inst(0xAE96670) == ("cmp", "w11, w1")
        and inst(0xAE966BC) == ("bl", "#0xaeb26b8"),
        "block and permission checks",
    )
    details = []
    for i in range(5):
        p = 0x862E680 + 16 * i
        count = at(p + 8, "I")[0]
        check(0 < count < 100, "unexpected release list size")
        ids = at(ptr(p), f"{count}I")
        if 47 in ids:
            details.append(string(ptr(0x862E648 + 8 * i)))
    check(details == ["iomfb_fdr_loader"], "review BLM input owner")
    desc = {}
    for i in (47, 59, 60, 64, 71):
        p = 0x8632A20 + 16 * i
        check(at(p + 8, "I") == (1,), "descriptor count")
        desc[str(i)] = list(at(ptr(p), "IHH"))
    check(desc["47"] == [1, 272, 268], "BCAL data descriptor")
    ent = plistlib.loads(
        subprocess.check_output(
            ["/usr/bin/codesign", "-d", "--entitlements", "-", "--xml", OWNER],
            stderr=subprocess.DEVNULL,
        )
    )
    check(ent.get(PERM) is True and ent.get(PROFILE) == details[0], "loader profile")
    return {
        "release_profiles_examined": 5,
        "block47_release_profiles": details,
        "signed_loader_matches": True,
        "descriptors_version_pointer_size": desc,
    }


def registrations(d, start, end):
    # Record only the normal registration patterns in this one pinned build.
    regs = {}
    slots = {}
    rows = {}

    def value(x):
        return int(x[1:], 0) if x.startswith("#") else regs.get(x)

    for p, n, op, args in md.disasm_lite(d[start:end], start):
        fields = args.split(", ")
        target = fields[0]
        if op in ("mov", "adrp"):
            regs[target] = value(fields[1])
        if op == "add" and target == "x16":
            regs[target] = value(fields[1]) + value(fields[2])
        if op == "str" and args in ("w8, [x0, #0x1c]", "w8, [x0, #0x38]"):
            slots["id" if "0x1c" in args else "bytes"] = value("w8")
        if op in ("str", "stp") and "[x21, #" in args:
            off = int(args.split("#")[1][:-1], 0)
            for i, reg in enumerate(fields[: 2 if op == "stp" else 1]):
                if reg == "x16" and off + 8 * i >= 0x40:
                    slots[off + 8 * i] = regs[reg]
        if op == "bl" and args == "#0x2119ac":
            slots["id"] = regs["w1"]
            slots[0x50] = regs["x2"]
            if regs.get("x3"):
                slots[0x48] = regs["x3"]
        if op == "bl" and args == "#0x1dc618":
            block = slots["id"]
            check(block not in rows, "duplicate block")
            rows[block] = {
                "set_handler": hex(slots[0x48]) if 0x48 in slots else None,
                "fixed_bytes": slots.get("bytes"),
            }
            slots = {}
            regs = {}
    return dict(sorted(rows.items()))


def registered(d):
    rows = registrations(d, 0x2CFA90, 0x2D0498)
    check(
        sorted(rows) == [47, 48, 49, 54, 55, 57, 58, 59, 60, 61, 63, 64, 70, 71, 96],
        "BLM block set",
    )
    check(rows[47] == {"set_handler": "0x2d7c4c", "fixed_bytes": 288}, "BCAL block")
    return rows


def loader(rows):
    lines = subprocess.check_output(
        ["xcrun", "llvm-objdump", "--macho", "--arch=arm64e", "-d", OWNER], text=True
    ).splitlines()
    links = {}
    for i, line in enumerate(lines):
        if "blraaz" not in line:
            continue
        snippet = "\n".join(lines[i - 12 : i])
        ids = re.findall(r"\bmov\s+w0, #(0x[\da-f]+)", snippet)
        sizes = re.findall(r"\bmov\s+w2, #(0x[\da-f]+)", snippet)
        if not ids or not sizes:
            continue
        k = int(ids[-1], 16)
        if k not in rows:
            continue
        check(rows[k]["fixed_bytes"] == int(sizes[-1], 16), "descriptor bytes")
        links[k] = line.split()[0].lstrip("0").rstrip(":")
    check(set(links) == {47, 48, 54, 55, 70, 96}, "loader labels")
    return links


def route(d):
    def ins(a):
        return next(md.disasm_lite(d[a : a + 4], a))[2:]

    for site, expected in [
        (0x2119E8, ("mov", "x20, x3")),
        (0x211A34, ("stp", "xzr, x20, [x21, #0x40]")),
        (0x211A48, ("stp", "x22, xzr, [x21, #0x50]")),
        (0x1B7604, ("mov", "w0, #0x2f")),
        (0x1B7608, ("mov", "w2, #0x120")),
        (0x2D7C68, ("strb", "wzr, [x0, #0x1d0]")),
        (0x2D7C6C, ("tbnz", "w9, #0, #0x2d7f28")),
        (0x2D8100, ("add", "x0, x8, #0xf9c")),
        (0x2D8114, ("orr", "w10, w10, #2")),
        (0x2C96B8, ("add", "x23, x27, #0xf9c")),
        (0x2CCD8C, ("add", "x14, x20, #0xf9c")),
        (0x2CB328, ("strb", "w19, [x20, #0xc0]")),
        (0x2CB28C, ("bl", "#0x2cb678")),
        (0x2C8D00, ("and", "w9, w20, #0xff9fffff")),
    ]:
        check(ins(site) == expected, f"changed path {site:#x}")
    direct = []
    for p, n, op, a in md.disasm_lite(d[0x2C5700:0x2D8D64], 0x2C5700):
        if op == "add" and a.startswith("x") and a.endswith(", #0xf9c"):
            direct.append(hex(p))
    check(
        direct == ["0x2c96b8", "0x2ccd8c", "0x2d8100", "0x2d8584"],
        "shared sample origins",
    )
    return {
        "sample_base_adds": direct,
        "receiver_clears_validity_before_active_check": True,
        "power_up_reaches_coefficient_setup": True,
        "last_row_option_mask": hex(3 << 21),
    }


def main():
    d = validate()[4096:]
    rows = registered(d)
    print(
        json.dumps(
            {
                "host": ap(),
                "registered": rows,
                "loader_calls": loader(rows),
                "path": route(d),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
