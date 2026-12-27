"""Pair the two M4 host string lookups with four M4 DCP property tables.

Static decoding only. No driver execution, system query or boot argument
access. The host symbol scan returns aggregate counts, not a symbol dump.
"""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
from struct import unpack_from

import j604_lec_host_names as host
from j604_lec_m4_pair import MANIFEST, SITES, apple_member, images, source
from j604_lec_m3_control import STAGED, dcp_file

IO = "IOMobileGraphicsFamily"
PREFIX = "iomfb_RuntimeProperty_"
GAMUT = "iomfb_GamutConversionLocation_"
SITES_DCP = dict(zip(SITES, (0x281BA4, 0x245640, 0x27FBE4, 0x243ADC), strict=True))
CANDIDATE = re.compile(r"adispregs|pza|(?<![a-z])lec(?![a-z])|current_?(offset|gain)|"
                       r"_zone_current|pcc_?blm|PBT_BCAL|(?:^|_)blm_", re.I)


def inventory(image, key):
    # Use all fileset entries, including any with identical short names.
    # The nlist string can exceed the shorter display-only reader's limit.
    entries = list(host.components(image, re.compile(".*")))
    hits, counts = Counter(), Counter()
    for module, pos in entries:
        for kind, off, _ in host.commands(image, pos):
            if kind == 2:
                start, count, base, size = unpack_from("<4I", image, off+8)
                block = bytes(image[base:base+size])
                for p in range(start, start+16*count, 16):
                    index, = unpack_from("<I", image, p)
                    end = block.index(0, index)
                    name = block[index:end].decode()
                    counts["symbols"] += 1
                    if CANDIDATE.search(name):
                        hits[module] += 1
                        if module == "AppleSPMIPMU":
                            assert "CurrentOffsetTicks" in name
                        if module == "IOAccessoryManager":
                            assert "IOAccessoryPowerSourceItemCurrentOffset" in name
            if kind != 25:
                continue
            for i in range(unpack_from("<I", image, off+64)[0]):
                q = off+72+80*i
                label = bytes(image[q:q+16]).rstrip(b"\0")
                if label not in (b"__cstring", b"__os_log"):
                    continue
                _, n, at = unpack_from("<QQI", image, q+32)
                counts[label.decode()] += 1
                data = bytes(image[at:at+n])
                # Distinguish literal USB text from display vocabulary.
                for m in re.finditer(rb"pza|(?<![a-z])lec(?![a-z])", data, re.I):
                    assert m.group().lower() == b"lec"
                    assert module in ("AppleUSBCardReader", "AppleUSBXHCI")
                    counts["non_display"] += 1
    extra = int(key == "mac16g")
    assert len(entries) == 362+extra
    assert counts == {"symbols": 506009+2536*extra, "__cstring": 358+extra,
                      "__os_log": 167+extra, "non_display": 3}
    assert hits == Counter({"AppleSPMIPMU": 2, "IOAccessoryManager": 27, IO: 3,
                            "AppleMobileDispH16G-DCP": extra*752})
    print(key, len(entries), "fileset entries,", dict(counts))


def array(read, base, n, origin=0):
    pointers = unpack_from(f"<{n}Q", read(base, 8*n))
    return tuple(string(read, origin+(v & 0xFFFFFFFF)) for v in pointers)


def string(read, addr):
    buf = read(addr, 144)
    return buf[:buf.index(0)].decode("ascii")


def op(read, pc):
    (_, size, name, text), = host.A64.disasm_lite(read(pc, 4), pc)
    assert size == 4
    return name, text


def pair(read, pc, reg, gap=4):
    ins, page = op(read, pc)
    add, low = op(read, pc+gap)
    assert ins == "adrp" and page.startswith(f"{reg}, #")
    assert add == "add" and low.startswith(f"{reg}, {reg}, #")
    return int(page.split("#")[1], 0)+int(low.split("#")[1], 0)


def jump_keys(read, table, pivot, first, direct, finish, reg, skip):
    jumps = unpack_from("<324i", read(table, 324*4))
    names = []
    for i, delta in enumerate(jumps):
        pos = pivot+delta
        if 319 <= i <= 321:
            text = direct[i-319]
            assert text.startswith(GAMUT)
        else:
            if i == 0:
                assert pos == finish
                loc = first
            else:
                if skip:
                    assert op(read, pos) == ("bti", "j")
                loc = pair(read, pos+skip, reg)
                assert op(read, pos+skip+8) == ("b", f"#{finish:#x}")
            text = string(read, loc)
            assert text.startswith(PREFIX)
        names.append(text)
    assert len(set(names)) == 324
    return tuple(names)


def kernel(image, key):
    assert sha256(image).hexdigest() == host.SPECS[key][-1]
    inventory(image, key)
    pieces = [unpack_from("<4Q", image, p+24) for k, p, _ in host.commands(image) if k == 25]
    origin = min(a for a, _, _, n in pieces if n)

    def read(addr, length):
        off, = (addr-a+f for a, _, f, n in pieces if a <= addr and addr+length <= a+n)
        return bytes(image[off:off+length])

    pos, = (off for name, off in host.components(image) if name == IO)
    syms = list(host.symbols(image, pos))
    names = [v for name, v in syms if "getRuntimePropertyString" in name]
    lookup, = (v for name, v in syms if "get_RTP_boot_arg_name" in name and ".cold" not in name)
    assert len(names) == 2
    tables = []
    for f in names:
        assert op(read, f+4) == ("cmp", "w0, #0x150")
        assert op(read, f+20) == ("ldr", "x0, [x8, w0, uxtw #3]")
        tables.append(array(read, pair(read, f+12, "x8"), 337, origin))
    assert tables[0] == tables[1]
    assert op(read, lookup+24) == ("sub", "w8, w0, #0x144")
    assert op(read, lookup+28) == ("cmp", "w8, #0xb")
    assert op(read, lookup+0xec) == ("sub", "w8, w19, #0x13f")
    assert op(read, lookup+0xf0) == ("cmp", "w8, #2")
    direct = array(read, pair(read, lookup+0x100, "x8"), 3, origin)
    z = lookup+0x11c
    assert op(read, z) == ("cmp", "w19, #0x143")
    assert op(read, z+0x24) == ("ldrsw", "x16, [x17, x16, lsl #2]")
    assert op(read, z+0x28) == ("adr", f"x17, #{z+0x28:#x}")
    keys = jump_keys(read, pair(read, z+0x1c, "x17"), z+0x28, pair(read, z+8, "x0"),
                     direct, lookup+0x10c, "x0", 4)
    return tables[0], keys


def firmware(raw, name):
    assert sha256(raw).hexdigest() == source(name)["sha256"]
    d = raw[4096:]

    def read(addr, length):
        return d[addr:addr+length]

    z = SITES_DCP[name]
    assert op(read, z-0x9c) == ("sub", "w8, w20, #0x144")
    assert op(read, z-0x94) == ("cmp", "w8, #0xb")
    assert op(read, z-0x48) == ("sub", "w8, w20, #0x13f")
    assert op(read, z-0x40) == ("cmp", "w9, #2")
    assert op(read, z-0x34) == ("ldr", "x23, [x26, x8, lsl #3]")
    assert op(read, z+4) == ("cmp", "w8, #0x143")
    assert op(read, z+16) == ("mov", "x23, x27")
    assert op(read, z+0x24) == ("ldrsw", "x16, [x17, x16, lsl #2]")
    assert op(read, z+0x28) == ("adr", f"x17, #{z+0x28:#x}")
    assert op(read, z+0x11c) == ("cmp", "w20, #0x150")
    start = pair(read, z-0xc8, "x26", 24)
    strings = array(read, start-340*8, 337)
    assert strings[185] == "DisableTempComp" and strings[-1] == "RuntimeProperty::COUNT"
    direct = array(read, start, 3)
    keys = jump_keys(read, pair(read, z+0x1c, "x17"), z+0x28, pair(read, z-0xc4, "x27", 24),
                     direct, z+0xa4, "x23", 0)
    return strings, keys


def audit(kernels, decoded):
    results = [kernel(image, key) for key, image in kernels.items()]
    results.extend(firmware(raw, name) for name, raw in decoded.items())
    assert len(kernels) in (1, 2) and len(decoded) in (1, 4)
    assert len(set(results)) == 1
    labels, keys = results[0]
    assert labels[324] == "RuntimeProperty::FIRST_IDLE_DETECTOR"
    assert labels[335] == "RuntimeProperty::LAST_IDLE_DETECTOR"
    ordinary = {i: key[len(PREFIX):] for i, key in enumerate(keys) if key.startswith(PREFIX)}
    assert len(ordinary) == 321
    assert sum(labels[i] == v for i, v in ordinary.items()) == 159
    assert sum(labels[i].lower() == v.lower() for i, v in ordinary.items()) == 195
    assert not any(re.search(r"pza|(?<![a-z])lec(?![a-z])|bcal|current_?(offset|gain)|"
                             r"zone_?(offset|current)|s3_?s6", name, re.I)
                   for name in labels+keys)
    for i, a, b in [(173, "bypassPCC2DLed", "BypassPCC2DLed"),
                    (175, "PCC2DLedLog", "PCC2DLedAccelLog"),
                    (197, "PCCNormBrightOut", "IOMFBTestBacklightDimValue"),
                    (202, "enableBLMSloper", "enableBLMSloper"),
                    (203, "enableLAC", "enableLAC"),
                    (245, "enableBLMAHOutputLog", "BLMAHOutputLogEnable"),
                    (246, "enableBLMAHStatsLog", "BLMAHStatsLogEnable"),
                    (247, "enableBLMStandby", "BLMStandbyEnable"),
                    (249, "enableHBLD", "HBLDEnable")]:
        assert (ordinary[i], labels[i]) == (a, b)
    print(len(results), "matching lookups with 337 static labels and 324 resolved keys each.",
          "Includes the count marker and three gamut keys. No properties queried.")


def main():
    if not __debug__:
        raise ValueError("use assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    opts = parser.add_mutually_exclusive_group(required=True)
    opts.add_argument("--staged", action="store_true", help="existing mac16g and J604 files")
    opts.add_argument("--files", type=Path, help="combined host_names and m4_pair directory")
    opts.add_argument("--apple", action="store_true", help="public 26D5036g files in RAM")
    args = parser.parse_args()
    if args.staged:
        dcp = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
        assert sha256(dcp).hexdigest() == STAGED
        audit({"mac16g": host.staged_kernel()}, {"t8132dcp.im4p": dcp})
        return

    def read(spec):
        return apple_member(spec) if args.apple else (args.files / spec["member"]).read_bytes()

    decoded = images(read(MANIFEST), {name: read(source(name)) for name in SITES})
    kernels = {k: host.fetch(k) if args.apple else
               host.expand((args.files / ("kernelcache.release."+k)).read_bytes(), k)
               for k in host.SPECS}
    audit(kernels, decoded)


if __name__ == "__main__":
    main()
