"""Check J604 launchd sources and the BCAL selection on BOTH installed loader slices.

otool disassembles the file. Do not start the loader, query registry properties,
open any factory assets or execute the disassembled instructions.
"""
import collections
import hashlib
import json
import plistlib
import struct
import subprocess
from pathlib import Path

LOADER = Path("/usr/bin/IOMFB_FDR_Loader")
PLIST = Path("/System/Library/LaunchDaemons/com.apple.iomfb_fdr_loader.plist")
SHA = "e27078932f890824cf22b8a3e5a9ccd9ad0e75ff386e11257b81d468021e9ee4"
USER_KEY = b"IOMFBLaunchFDRUserCal"
FULL_KEY = b"ADCLLoadAll"


def launch():
    obj = plistlib.loads(PLIST.read_bytes())
    assert obj["RunAtLoad"] and obj["ProgramArguments"] == [str(LOADER), "--launchd_boot"]
    events = obj["LaunchEvents"]["com.apple.iokit.matching"]
    assert {name: e["IOPropertyMatch"] for name, e in events.items()} == {
        "com.apple.fdr.load": {"IOMFBLaunchFDR": True},
        "com.apple.fdrusercal.load": {USER_KEY.decode(): True},
    }


def slices():
    data = LOADER.read_bytes()
    assert hashlib.sha256(data).hexdigest() == SHA
    magic, n = struct.unpack_from(">II", data)
    assert magic == 0xCAFEBABE and n == 2
    for i, arch in enumerate(("arm64e", "arm64e.x1")):
        cpu, sub, off, size, _ = struct.unpack_from(">IIIII", data, 8+i*20)
        assert cpu == 0x100000C and sub == (0x80000002, 0x8000000C)[i]
        yield arch, data[off:off+size]


def word(d, p):
    return struct.unpack_from("<I", d, p)[0]


def literal(d, p):
    # These local chained C string pointers use low image-relative offsets.
    start = word(d, p)
    assert 0 < start < 0x44000
    return d[start:d.index(b"\0", start)]


def table(d):
    for slot, key in [(0x450E0, USER_KEY), (0x45120, FULL_KEY), (0x451E0, b"ADCL")]:
        assert literal(d, slot+16) == key
    assert b"IOMFBLaunchFDR\0" not in d
    sources = {}
    for i in range(52):
        p = 0x44070 + 80*i
        target = literal(d, p)
        n = word(d, p+8)
        assert 0 < n <= 4 and target not in sources
        sources[target] = tuple(struct.unpack_from("<II", d, p+16+16*j) for j in range(n))
        if target == b"J604":
            assert p == 0x449D0
            assert all(struct.unpack_from("<Q", d, p+24+16*j)[0] == 0 for j in range(n))
    profile = sources[b"J604"]
    assert profile == ((2, 1), (3, 1), (4, 0x20))
    assert all(src != 1 for rows in sources.values() for src, _ in rows)
    groups = collections.Counter(sources.values())
    assert len(groups) == 4 and groups[profile] == 23
    return sources


def check(d, arch):
    listing = subprocess.check_output(["otool", "-arch", arch, "-tvV", str(LOADER)], text=True)
    r = {int(s[:16], 16)-0x100000000: " ".join(s[16:].split())
         for s in listing.splitlines() if s.startswith("00000001")}

    # Locations below use arm64e offsets. Layout differences in x1 are per region.
    x = arch.endswith(".x1")

    add = "addpt" if x else "add"

    def match(delta, pairs):
        for pc, expected in pairs.items():
            actual = r[pc-delta if x else pc]
            assert expected in actual, (arch, hex(pc), expected, actual)

    match(0xE0, {
        0x75BC: '"com.apple.iokit.matching"', 0x75CC: "add x2, x2, #0x20",
        0x75D0: "_xpc_set_event_stream_handler", 0x762C: "_bzero",
        0x7638: "and w8, w8, #0xf0", 0x763C: "orr w8, w8, #0x3",
        0x7640: "strb w8, [x20, #0x74]", 0x766C: '"hw.targettype"', 0x7680: "_sysctlbyname",
        0x768C: "0x100044000", 0x7690: "add x23, x23, #0x70",
        0x769C: "add x8, x21, x21, lsl #2", 0x76A0: f"{add} x24, x23, x8, lsl #4",
        0x76B0: "_strncmp", 0x76BC: "cmp x21, #0x34", 0x76E8: "ldr w19, [x24, #0x8]",
        0x76F4: "add x9, x24, #0x10", 0x7700: f"{add} x12, x9, x8, lsl #4",
        0x7710: "str d0, [x13]", 0x7718: "str x12, [x13, #0x8]",
        0x7728: "0x100048000", 0x772C: "add x25, x25, #0xc",
        0x78D0: '"--launchd_boot"', 0x78DC: "0x100007924" if x else "0x100007a04",
        0x7A14: "orr w8, w8, #0x4", 0x7A18: "strb w8, [x25, #0x68]",
        0x7A24: "stur q0, [x25, #0x4]", 0x7A34: "stur q1, [x25, #0x34]",
        0x7A38: "str w19, [x25]", 0x7C58: "_IOMobileFramebufferGetMainDisplay",
        0x7C80: "bl 0x100001954" if x else "bl 0x100001a1c",
        0x7E3C: "_xpc_dictionary_get_string", 0x7E48: "handling event %s", 0x7E58: "retab"
    })
    event = word(d, 0x44030)
    assert event == (0x7D3C if x else 0x7E1C)
    assert [r[a].split()[0] for a in range(event, event+64, 4)] == [
        "pacibsppc" if x else "pacibsp", "sub", "stp", "add", "mov", "adrp", "ldr",
        "ldr", "bl", "str", "adrp", "add", "bl", "ldp", "add", "retabsppc" if x else "retab"]
    match(0, {0xA58: "_IORegistryEntryCreateCFProperty", 0xA64: "_CFBooleanGetValue",
              0xA7C: "mov w20, #0x0", 0xAB8: "_IORegistryEntryCreateCFProperty",
              0xAC4: "_CFBooleanGetValue", 0xB90: "_exit"})
    match(0xC8, {
        0x1A84: "_IOMobileFramebufferGetServiceObject", 0x1ABC: "0x100008000",
        0x1AC0: "add x16, x16, #0x3cc" if x else "add x16, x16, #0x510",
        0x1AE4: "bl 0x10000a250" if x else "bl 0x10000a3bc",
        0x1B68: "tbz w8, #0x2", 0x1B70: "0x100045000", 0x1B74: "#0xe0",
        0x1B78: "bl 0x100000a38", 0x1B80: "cbz w0", 0x1B8C: "orr w8, w8, #0x8",
        0x1B90: "strb w8, [x10, #0x74]", 0x1BE8: "_IOMobileFramebufferRequestPowerChange",
        0x1C48: "add x12, x12, #0x10", 0x1C4C: f"{add} x9, x12, x11, lsl #4",
        0x1C50: "ldp w10, w13, [x9]", 0x1C54: "str w10, [x12, #0x40]",
        0x1CA4: "cmp w8, #0x3", 0x1D0C: "/System/Library/Display/%s/%d-*", 0x1D4C: "_glob",
        0x1DAC: "0x100045000", 0x1DB0: "#0x120", 0x1DB4: "bl 0x100000a90",
        0x1DBC: "ldr w8, [x8, #0x50]", 0x1DC0: "cmp w8, #0x1",
        0x1DC4: "csinc w9, w0, wzr, ne", 0x1DC8: "tbz w9, #0x0", 0x1DCC: "mov w9, #0x1",
        0x1DD8: "ldrb w9, [x9, #0x74]", 0x1DDC: "ubfx w9, w9, #3, #1",
        0x1DE8: "mov w10, #0x1c7b", 0x1DF0: "strb w9, [x10]",
        0x1E44: "ands w8, w10, w8", 0x1E48: "str w8, [x9]"
    })
    match(0xD4, {
        0x34E4: "_IOMobileFramebufferRequestPowerChange", 0x34F0: "and w9, w8, #0xfffffff7",
        0x34F4: "strb w9, [x10, #0x74]", 0x3918: "cmp w8, #0x2", 0x3920: "cmp w8, #0x4",
        0x39DC: "cmp w19, #0x20", 0x39E8: "AppleNVMeEAN", 0x3A50: "add x8, x8, #0x54",
        0x3A54: "ldr w20, [x8]", 0x3B90: "cmp w20, #0x1",
        0x3B94: "b.eq 0x100003c54" if x else "b.eq 0x100003d28",
        0x3D28: "0x100045000", 0x3D2C: "add x0, x0, #0x1e0",
        0x3D34: "_AMFDRSealingMapCopyInstanceForClass", 0x3D6C: "_AMFDRSealingMapCopyLocalDict"
    })
    match(0x144, {0x853C: "mov x19, x0", 0x8548: "mov x1, x19",
                  0x855C: "_IOMobileFramebufferSetBlock"})
    match(0x16C, {0xA3BC: "ldr q0, [x1]", 0xA3C8: "str q0, [x0]"})
    match(0x28C, {0xBD64: "b 0x10000ccf0" if x else "b 0x10000d054"})
    match(0x364, {
        0xD06C: "mov w8, #0x1c7b", 0xD070: "add x8, x0, x8", 0xD074: "ldrb w8, [x8]",
        0xD078: "cmp w8, #0x1", 0xD07C: "b.ne 0x10000d16c" if x else "b.ne 0x10000d4d0",
        0xD464: "ldr x8, [x19]", 0xD470: "mov w0, #0x2f", 0xD474: "mov w2, #0x120",
        0xD480: "blraaz x8", 0xD4D0: "mov w19, #0x1",
        0xD4D4: "b 0x10000d194" if x else "b 0x10000d4f8", 0xD4F8: "mov x0, x19",
    })


def audit():
    launch()
    tables = []
    for arch, d in slices():
        check(d, arch)
        tables.append(table(d))
    assert tables[0] == tables[1]
    return {"static_slices": len(tables), "targets": len(tables[0]),
            "J604": tables[0][b"J604"], "targets_with_source_1": 0,
            "observed_launch": None, "observed_block_47": None}


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
