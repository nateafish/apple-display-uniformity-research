"""Read-only comparison of DCP control fields and an external display's BLS.

The inputs are pinned firmware files, framework sections and registry properties.
No controller connection, setters, register IO, firmware execution or emulation.
DCP code locations are file offsets. Host addresses are unslid framework VAs.
"""

import argparse
import collections
import ctypes as ct
import hashlib
import json
import plistlib
import re
import struct
import subprocess
import zlib
from pathlib import Path

from lac_read import check, validate
from pza_access import decode
from pza_switch_paths import A64, TH, control_bit, op, sites, u32

# Control offset, first byte examined for DCP address terms, validity load, final store.
CASES = {
    "MBP-24B2083-t604xdcp.im4p": (0x6B4010, 0x240000, 0x242EE8, 0x2431F0),
    "MacBoo-26C62-t604xdcp.im4p": (0x6B4010, 0x27A000, 0x27CEE0, 0x27D1AC),
    "MacBoo-26C62-t6030dcp.im4p": (0x338010, 0x273000, 0x2763C8, 0x2766B0),
    "MacBoo-26C62-t603xdcp.im4p": (0x338010, 0x274000, 0x277BC8, 0x277EB0),
    "MacBoo-26C62-t8122dcp.im4p": (0x338010, 0x294000, 0x2976F8, 0x2979E0),
    "MacBoo-26C62-t8152dcp.im4p": (0x870020, 0x2C7000, 0x2CB26C, 0x2CB538),
    "local": (0x6B4010, 0x2C5800, 0x2C8294, 0x2C8560),
    "MacBoo-26C62-t8132dcp.im4p": (0x6B4010, 0x2C5000, 0x2C8EFC, 0x2C91C8),
    "iPad16-21F84-t8132dcp.im4p": (0x6B4010, 0x27A000, 0x27F974, 0x27FC84),
    "iPad14-20B82-ipad14dcp.im4p": (0x310010, 0xF0000, 0xF0E04, 0xF1090),
    "iPad14-24C69-ipad14dcp.im4p": (0x310010, 0x293000, 0x295330, 0x2955FC),
    "iPad13-19A346-ipad13dcp.im4p": (0x290010, 0x128000, 0x12FDAC, 0x1300D0),
    "iPad13-24C69-ipad13dcp.im4p": (0x290010, 0x27B380, 0x2801E0, 0x280504),
}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def apple_member(s):
    url = s["url"]
    check(
        url.startswith("https://updates.cdn-apple.com/") and s["compression"] == 8,
        "archive source",
    )
    parts = []
    chunk = 4194304
    for p in range(0, s["length"], chunk):
        a = s["range_start"] + p
        n = min(s["length"] - p, chunk)
        part = subprocess.check_output(
            [
                "curl",
                "-q",
                "--proto",
                "=https",
                "--fail",
                "--silent",
                "--show-error",
                "--retry",
                "2",
                "--max-time",
                "90",
                "--max-filesize",
                str(n),
                "--range",
                f"{a}-{a + n - 1}",
                url,
            ]
        )
        check(len(part) == n, "range length")
        parts.append(part)
    z = zlib.decompressobj(-15)
    raw = z.decompress(b"".join(parts), s["size"] + 1)
    check(
        z.eof
        and len(raw) == s["size"]
        and hex(zlib.crc32(raw)) == s["crc32"]
        and sha(raw) == s["raw_sha256"],
        "archive member",
    )
    return raw


def normalized(d):
    if d[25:29] == b"bvx2":
        source = d[25 : d.rindex(b"bvx$") + 4]
        out = ct.create_string_buffer(32 * 1024**2)
        decompress = ct.CDLL("/usr/lib/libcompression.dylib").compression_decode_buffer
        decompress.restype = ct.c_size_t
        decompress.argtypes = [
            ct.c_void_p,
            ct.c_size_t,
            ct.c_void_p,
            ct.c_size_t,
            ct.c_void_p,
            ct.c_int,
        ]
        n = decompress(out, len(out), source, len(source), None, 0x801)
        check(0 < n < len(out), "LZFSE size")
        return out.raw[:n]
    if d[25:29] == bytes.fromhex("cffaedfe"):
        return d[25:]
    return d


def read_inputs(root):
    sources = json.loads(
        Path(__file__).with_name("pza_external_sources.json").read_text()
    )
    items = {}
    for name, s in sources.items():
        d = (root / name).read_bytes() if root else apple_member(s)
        if sha(d) != s["sha256"]:
            check(sha(d) == s["raw_sha256"], "raw " + name)
            d = normalized(d)
        check(sha(d) == s["sha256"], "decoded " + name)
        if d[:1] == b"0" and d[33:37] == b"DNUB":
            d = d[25:]
        items[name] = d
    return items


def blms(d):
    # Some DCP images carry two distinct BLM programs. Include both.
    for sig in re.finditer(rb"BLMPipeline\.c\x00", d):
        stop = sig.start()
        for v in re.finditer(struct.pack("<I", 0x10012000), d[stop - 0xA000 : stop]):
            a = v.start() + stop - 0xA000
            x = 0x3D4 if u32(d, a + 4) >= 0x100000 else 0x280
            z = d.rfind(b"debug.c\0", a, stop)
            if z < 0 and u32(d, a + 4) == 0x100401:
                # The T8152 BLM payload starts code after its 0x3d4 vector area.
                z = d.find(b"BLM atrani needed", a, stop)
            if z > a + x:
                yield a, x, d[a:z]


def micro(a, x, b, ctrl):
    ins = list(TH.disasm_lite(b[x:], x))
    loc = {pc: j for j, (pc, *_) in enumerate(ins)}
    stores = {
        hex(p): control_bit(ins, loc[p])
        for p, o, t, _ in decode(b, "thumb", 0, x, len(b), region=(ctrl, ctrl + 4))
        if t == ctrl and o.startswith("st")
    }
    check(stores, "no BLM stores")
    return {
        "start": hex(a),
        "sha256": sha(b),
        "bit_at_store": stores,
        "movt_4440": [
            hex(p) for p, n, o, r in ins if o == "movt" and r.endswith("#0x4440")
        ],
    }


def errors(d, start, end, count):
    """Pair each PZA dimension error with the axis-order error in that receiver."""
    terms = {
        d.index(b"%s: PZA LUT " + s): name
        for name, s in [
            ("dimensions", b"configuration error"),
            ("order", b"points should be increasing"),
        ]
    }
    pages = {r >> 12 for r in terms}
    exits = {}
    for p in range(start, end, 4):
        w = u32(d, p)
        if w & 0x9F00001F != 0x90000003:
            continue  # ADRP x3
        imm = (w >> 5 & 0x7FFFF) << 2 | (w >> 29 & 3)
        page = (p >> 12) + (imm - (1 << 21) if imm >= 1 << 20 else imm)
        if page not in pages:
            continue
        for q in range(p + 4, p + 36, 4):
            v = u32(d, q)
            dst = (page << 12) + (v >> 10 & 4095)
            if v & 0xFFC003FF != 0x91000063 or dst not in terms:
                continue  # ADD x3, x3, imm12
            loc = q + 12
            text = op(d, loc)
            if text.startswith("b #"):
                loc = int(text.split("#")[1], 0)
            check(
                op(d, loc) == "str x8, [sp]"
                and op(d, loc + 4).startswith("bl #")
                and op(d, loc + 8) in ["mov w0, #-0x7fffffff", "mov w8, #-0x7fffffff"],
                "review error exit",
            )
            pair = exits.setdefault(hex(loc), {})
            check(terms[dst] not in pair, "duplicate reference")
            pair[terms[dst]] = hex(q)
            break
    check(
        len(exits) == count and all(len(pair) == 2 for pair in exits.values()),
        "unpaired PZA errors",
    )
    return exits


def dcp(name, d):
    ctrl, start, valid, store = CASES[name]
    programs = list(blms(d))
    check(len(programs) == (2 if name.startswith("iPad13") else 1), "BLM count")
    end = programs[0][0]
    pc = [
        p
        for p, o, t, _ in decode(d, "arm", 0, start, end, region=(ctrl, ctrl + 4))
        if t == ctrl and o == "str"
    ]
    check(store in pc, "missing control store")
    check(
        op(d, valid) in ["ldrb w8, [x0, #0x1d0]", "ldrb w8, [x0, #0x1c8]"],
        "validity source",
    )
    # Keep the actual shift operands, including the different order on iPad13.
    rows = list(A64.disasm_lite(d[valid : valid + 0x54], valid))
    shifts = {
        p: int(r.rsplit("#", 1)[-1], 0)
        for p, _, o, r in rows
        if (o == "orr" and ", w8, lsl #" in r) or (o == "lsl" and ", w8, #" in r)
    }
    if sorted(shifts.values()) == [2, 3, 4, 5]:
        inputs = list(shifts)
        kind = "four shifts"
    else:
        patterns = ["mov w11, #0x34", "mul w11, w8, w11", "add w10, w11, w8, lsl #3"]
        inputs = [p for p, n, o, r in rows if o + " " + r in patterns]
        check([op(d, p) for p in inputs] == patterns, "multiplier")
        kind = "52*v + (v<<3)"
    check(
        all(
            not r.startswith(("w8,", "x8,"))
            for p, n, o, r in rows
            if valid < p < inputs[-1] and o not in ("str", "cmp", "tst")
        ),
        "w8 overwritten",
    )
    # Check the only late insert on these paths. In newer builds the insert
    # follows an AND. Do not treat this AND as a per-table disable.
    tail = [store - 0x14]
    check(
        op(d, tail[0]) in ("bfi w21, w8, #6, #1", "bfi w26, w8, #6, #1"), "late insert"
    )
    if kind != "four shifts":
        mask_pcs = [store - 0x24, store - 0x20, store - 0x1C]
        check(
            [op(d, p) for p in mask_pcs]
            == ["mov w9, #0x17bc", "movk w9, #0x11, lsl #16", "and w21, w21, w9"],
            "review late AND",
        )
        tail = mask_pcs + tail
    result = {
        "offset": hex(ctrl),
        "scan": [hex(start), hex(end)],
        "form": kind,
        "source": sites(d, [valid, *inputs, store]),
        "late": sites(d, tail),
        "stores": sites(d, pc),
        "error_refs_by_common_exit": errors(d, start, end, len(programs)),
        "blm": [micro(a, x, b, ctrl) for a, x, b in programs],
    }
    if name == "local":
        errors_at = [0x2D7F70, 0x2D7FA4, 0x2D7FD8]
        check(all(op(d, p) == "b.hs #0x2d8074" for p in errors_at), "per-axis errors")
        result["receiver"] = sites(
            d,
            [
                0x2D7C68,
                0x2D7E7C,
                0x2D7F3C,
                0x2D7F44,
                *errors_at,
                0x2D7EA4,
                0x2D8098,
                0x2D7F20,
                0x2D7F24,
                0x2D7F34,
                0x2D8114,
                0x2D8118,
                0x2D8120,
            ],
        )
        result["related"] = sites(
            d,
            [
                0x2C8318,
                0x2C8320,
                0x2C832C,
                0x2C853C,
                0x2C8540,
                0x2C8544,
                0x2C854C,
                0x2C92C0,
                0x2C98B0,
            ],
        )
    if "19A346" in name:
        result["early_and_late"] = sites(
            d,
            [
                0x1292FC,
                0x129300,
                0x129308,
                0x129368,
                0x129370,
                0x129378,
                0x1293AC,
                0x12B19C,
                0x12B1A0,
                0x12B1AC,
            ],
        )
    return result


def literal_banks(b):
    # Thumb literal LDR encodings at halfword boundaries. Includes potential data.
    counts = collections.Counter()
    for p in range(0, len(b) - 3, 2):
        h, l = struct.unpack_from("<HH", b, p)
        if h & 0xF800 == 0x4800:
            delta = (h & 255) * 4
        elif h in (0xF85F, 0xF8DF):
            delta = (l & 4095) * (-1 if h == 0xF85F else 1)
        else:
            continue
        a = ((p + 4) & ~3) + delta
        if 0 <= a <= len(b) - 4:
            counts[u32(b, a) >> 16] += 1
    return {hex(h): counts[h] for h in (0x4010, 0x406B, 0x4440)}


def tcon(items, key):
    manifest = plistlib.loads(items[key + "-BuildManifest.plist"])
    paths = {
        i["Manifest"]["Baobab,TCON"]["Info"]["Path"]
        for i in manifest["BuildIdentities"]
        if i["Info"]["DeviceClass"].lower() == "j604ap"
        and "Baobab,TCON" in i["Manifest"]
    }
    check(paths == {"Firmware/DP855/X3090/X3090.bin"}, "J604 TCON manifest")
    data = items[key + "-X3090.bin"]
    obj = plistlib.loads(data)["1"]
    fw = obj["firmware"]["Payload"]
    starts = [
        entry["NVM_IMAGE"]["Payload"].find(fw) for entry in obj["device_id"].values()
    ]
    check(starts == [0xC000] * 3, "DP855 firmware copies")
    length = int.from_bytes(fw[:4], "big")
    fragment = fw[0x1000 : 0x1000 + length]
    check(
        (length, u32(fragment, 0), u32(fragment, 4)) == (0x6DA4, 0x42440, 0x6195),
        "DP855 image layout",
    )
    return {
        "path": next(iter(paths)),
        "build": manifest["ProductBuildVersion"],
        "asset_sha256": sha(data),
        "firmware_bytes": len(fw),
        "firmware_in_nvm": [hex(p) for p in starts],
        "literal_high16": literal_banks(fragment),
        "movt_4440": [
            hex(p)
            for p, n, o, r in TH.disasm_lite(fragment, 0)
            if o == "movt" and r.endswith("#0x4440")
        ],
        "blfw_named": b"blfw" in fw,
    }


def local_driver():
    """Match live service to the bundled driver. Read registry keys only."""
    from factory_bcal import registry
    from pza_controls import live
    from pza_tunables import cmds, im

    (service,) = registry("-r", "-d", "1", "-c", "AppleParadeDP855TCON")
    bundle = service["CFBundleIdentifier"]
    check(
        service["IOClass"] == "AppleParadeDP855TCON"
        and bundle == "com.apple.driver.AppleDPDisplayTCON",
        "check TCON model",
    )
    # 'im' is the digest-checked staged restore kernel, not a live kernel.
    out = {}
    for cmd, p, n in cmds(0):
        if cmd != 0x80000035:
            continue
        _, base, idx = struct.unpack_from("<QQI", im, p + 8)
        mod = bytes(im[p + idx : p + n]).split(b"\0")[0].decode()
        if mod not in {bundle, "com.apple.driver.AppleMobileDispH16G-DCP"}:
            continue
        (q,) = [q for k, q, _ in cmds(base) if k == 2]
        start, count, strings = struct.unpack_from("<III", im, q + 8)
        names = []
        for i in range(start, start + count * 16, 16):
            pos = strings + u32(im, i)
            names.append(bytes(im[pos : pos + 512]).split(b"\0")[0])
        terms = [
            b"pza",
            b"bcal",
            b"pwmoffset",
            b"pwmgain",
            b"blm.*(?:ctrl|calib|bypass)",
        ]
        hits = {
            term.decode(): sum(bool(re.search(term, s, re.IGNORECASE)) for s in names)
            for term in terms
        }
        out[mod] = {"symbols": count, "term_hits": hits}
        if mod == bundle:
            # Positive control on the same class, no addresses or invocation.
            out[mod]["transport_names"] = [
                s
                for s in ["readRegisters", "bridgeI2CRead", "bridgeSPIReadAt"]
                if any(b"AppleParadeDP855TCON" in x and s.encode() in x for x in names)
            ]
    check(
        len(out) == 2 and len(out[bundle]["transport_names"]) == 3,
        "staged driver symbols",
    )
    return {
        "service": service["IOClass"],
        "bundle": bundle,
        "staged": out,
        "framebuffer": live(
            [
                "IOMFBSupports2DBL",
                "PCC2DEnable",
                "BypassPCC2DLed",
                "enableBLMSloper",
                "enableLAC",
                "BLMStandbyEnable",
                "PZA",
                "PWMGAIN",
                "PWMOFFSET",
            ]
        ),
    }


def host():
    path = "/System/Library/PrivateFrameworks/ProDisplayLibrary.framework/Versions/A/ProDisplayLibrary"

    def dyld(*args):
        return subprocess.check_output(["/usr/bin/dyld_info", *args, path], text=True)

    code = dyld("-disassemble")
    section = dyld("-section_bytes", "__TEXT", "__const")
    symbol = "BanyanO21packBacklightPWMGains"
    begin = code.index(symbol)
    line = code[begin:].splitlines()[1]
    check(line.startswith("0x1DE614670"), "review ProDisplayLibrary")
    asm = {
        int(p, 16): " ".join(r.split())
        for p, r in re.findall(
            r"^0x([0-9A-F]+) +(.+)$", code[begin : begin + 52000], re.MULTILINE
        )
    }
    pcs = [
        0x1DE614690,
        0x1DE61469C,
        0x1DE6146A8,
        0x1DE614824,
        0x1DE614848,
        0x1DE614850,
        0x1DE614854,
        0x1DE614858,
        0x1DE614ACC,
        0x1DE614AD0,
        0x1DE614AF0,
        0x1DE614B10,
        0x1DE6146DC,
        0x1DE6146E0,
        0x1DE615054,
    ]
    check(
        all(asm[p].endswith(hex(n)) for p, n in zip(pcs[:3], [12, 16, 192])),
        "Banyan counts",
    )
    check(
        "0x1de65f000" in asm[pcs[5]].lower()
        and "#0x538" in asm[pcs[6]]
        and "#0xc" in asm[pcs[7]],
        "LUT header store",
    )
    check(
        "0x1de615000" in asm[pcs[-3]].lower()
        and "#0x40" in asm[pcs[-2]]
        and asm[pcs[-1]].lower() == "bl 0x1de6147e8",
        "Banyan closure",
    )
    ref = next(s for s in section.splitlines() if s.startswith("0x1DE65F538:"))
    lut = int.from_bytes(bytes.fromhex(ref.split(":")[1])[2:4], "little")
    check(lut == 0x220, "LUT id")
    return {"pwm_gain_id": hex(lut), "pack": {hex(p): asm[p] for p in pcs}}


def external(items):
    check(
        plistlib.loads(items["xdr2-X3543.bin.plist"]),
        "plain Studio Display asset metadata",
    )
    d = items["xdr1-banyan.uarp"]
    toc, n = struct.unpack_from(">II", d, 36)
    entries = [struct.unpack_from(">I4s8I", d, i) for i in range(toc, toc + n, 40)]
    check(len(entries) == 19 and all(row[0] == 40 for row in entries), "UARP table")
    ((p, size),) = [row[-2:] for row in entries if row[1] == b"blfw"]
    b = d[p + 8 : p + size]
    check((len(b), u32(b, 0), u32(b, 4)) == (0x30000, 0x2C000, 0xB399), "BLS vectors")

    def ins(q):
        _, _, o, r = next(TH.disasm_lite(b[q : q + 4], q))
        return o + " " + r

    def notes(*pcs):
        return {hex(q): ins(q) for q in pcs}

    def target(q, op):
        x = ins(q)
        check(x.startswith(op + " #"), "branch at " + hex(q))
        return int(x.split("#")[1], 0)

    check(
        ins(0x2DCA) == "tbb [pc, r2]" and ins(0x2DC0) == "subs r2, r1, #2", "selector"
    )
    # The only use here of controller addresses is matching static store destinations.
    writes = {
        q: a + 0x40000000
        for q, o, a, r in decode(
            b, "thumb", 0, 0x200, 0xD500, region=(0x4400360, 0x44004E0)
        )
        if o == "str"
    }

    def case(s):
        slot = 0x2DCE + 2 * b[0x2DCE + s - 2]
        check(ins(slot) == "cmp r0, #0", "selector branch")
        off = target(target(slot + 2, "beq"), "bl")
        on = target(slot + 4, "bl")
        z = 12 if s == 9 else 10
        check(writes[off + z] == writes[on + z], "selector target")

        def value(f):
            text = ins(f + 8)
            check(
                text.startswith("movs ")
                and ins(f + z).startswith("str " + text.split()[1]),
                "store source",
            )
            return int(text.split("#")[-1], 0)

        return {
            "slot": hex(slot),
            "branches": [hex(off), hex(on)],
            "destination": hex(writes[off + z]),
            "values": [value(off), value(on)],
            "shadow": notes(off + 22, on + 22) if s != 9 else {},
        }

    cases = {s: case(s) for s in range(9, 13)}
    for addr, err, s, label in [
        (0x6DDC, 0xD7BD, 10, b"[PWMGAIN]"),
        (0x700E, 0x7020, 12, b"[PWMOFFSET]"),
    ]:
        check(
            hex(writes[addr]) == cases[s]["destination"]
            and label in b[err : err + 24]
            and b"CAL LUT HEADER FAIL" in b[err : err + 48],
            "LUT error destination",
        )
    check(b"CUR ALRDY ENABLED" in b[0x6CEC:0x6D14], "CUR diagnostic")
    x = items["xdr1-t8150dcp.im4p"]
    check(x == items["xdr2-t8150dcp.im4p"], "external DCP pair")
    return {
        "dcp_pair_sha256": sha(x),
        "common_strings": {
            s: x.count(s.encode())
            for s in ["set BCAL data", "BLMPipeline.c", "PZA LUT", "PCC2DBlm"]
        },
        "blfw_at": hex(p + 8),
        "blfw_sha256": sha(b),
        "handler": notes(0x326C, 0x327A, 0x328A, 0x2D9E, 0x2DB6, 0x2DC0, 0x2DCA),
        "selectors": cases,
        "init_order": notes(0x4A82, 0x4A8C, 0x4A96, 0x4AA0),
        "current_check": notes(
            0x639E,
            0x63A2,
            0x63AC,
            0x63B0,
            0x63B4,
            0x6CB2,
            0x6CB6,
            0x6CBA,
            0x6CBC,
            0x6CBE,
            0x6CDE,
        ),
        "gain": notes(
            0x6D54,
            0x6D58,
            0x6D62,
            0x6D6C,
            0x6D7E,
            0x6D88,
            0x6D9A,
            0x6DA8,
            0x6DB0,
            0x6DB4,
            0x6DC2,
            0x6DCE,
            0x6DDC,
        ),
        "offset": notes(
            0x6F46,
            0x6F4C,
            0x6F58,
            0x6F64,
            0x6F86,
            0x6FCA,
            0x6FDC,
            0x6FE4,
            0x6FE8,
            0x6FFA,
            0x700E,
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--images",
        type=Path,
        help="directory with raw ZIP members or decoded files keyed by source manifest",
    )
    group.add_argument(
        "--apple",
        action="store_true",
        help="read only the pinned ranges from Apple's public ZIPs",
    )
    parser.add_argument(
        "--portable",
        action="store_true",
        help="omit local image, driver, registry and framework checks",
    )
    args = parser.parse_args()
    items = read_inputs(args.images)
    if not args.portable:
        items["local"] = validate()[4096:]
    data = {name: dcp(name, items[name]) for name in CASES if name in items}
    progs = [p for r in data.values() for p in r["blm"]]
    unique = {p["sha256"]: p for p in progs}
    bits = collections.Counter(
        bit for p in unique.values() for bit in p["bit_at_store"].values()
    )
    result = {
        "analysis": "static only",
        "dcp": data,
        "blm_programs": len(progs),
        "distinct_programs": len(unique),
        "distinct_store_histogram": dict(sorted(bits.items())),
        "m3_stores_affecting_2_to_5": sum(bits[i] for i in range(2, 6)),
        "j604_tcon": [tcon(items, key) for key in ("MBP-24B2083", "MacBoo-26C62")],
        "studio_display": external(items),
        "local_banyan": None if args.portable else host(),
        "local_driver": None if args.portable else local_driver(),
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
