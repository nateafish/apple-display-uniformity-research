"""Check J604 launchd sources and the BCAL selection on BOTH installed loader slices.

Read the loader, launch plist, staged tree and generic J604 system assets.
Do not start the loader, query registry properties, read per-panel factory
records or EAN, or execute the disassembled instructions.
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

    # Follow the preset subkey into the FDR data/dictionary split. J604
    # copies a null pointer for all three sources, checked in table().
    def addr(pc, delta=0xD4):
        return f"0x{0x100000000 + pc - (delta if x else 0):x}"

    notice = "fetching signed bundle from FDR"
    assert [p for p, op in r.items() if notice in op] == [
        pc - (0xD4 if x else 0) for pc in (0x39D4, 0x3A68)]
    match(0xE0, {0x7714: "ldr x12, [x12, #0x8]", 0x7A1C: "add x8, sp, #0xb0",
                 0x7A20: "ldp q0, q1, [x8]", 0x7A24: "stur q0, [x25, #0x4]",
                 0x7A28: "stur q1, [x25, #0x14]", 0x7A30: "stur q0, [x25, #0x24]"})
    match(0xC8, {
        0x1C58: "ldr x12, [x9, #0x8]", 0x1C68: "stp x12, x13, [sp, #0x48]",
        0x1CA8: f"b.ne {addr(0x1D9C, 0xC8)}", 0x1D98: "str x8, [x9, #0x80]",
        0x1E20: "0x100048000", 0x1E24: "str x8, [x9, #0x80]",
        0x1E34: "add x9, x9, #0x54", 0x1E38: "ldp x11, x8, [sp, #0x48]",
        0x1E3C: "stur x11, [x9, #0x4]", 0x1E68: f"bl {addr(0x38C4)}",
    })
    match(0xD4, {
        0x391C: f"b.eq {addr(0x3A4C)}", 0x3924: f"b.eq {addr(0x39C0)}",
        0x3938: "tst w8, #0x6", 0x393C: f"b.eq {addr(0x394C)}",
        0x3974: "_fopen", 0x3980: "str x0, [x8, #0x8]", 0x39A4: f"cbnz x25, {addr(0x4620)}",
        0x39D4: notice, 0x39E0: f"b.ne {addr(0x4230)}",
        0x3A58: "ldur x27, [x8, #0x4]", 0x3A68: notice,
        0x3ACC: "cmp w20, #0x7", 0x3AD0: f"b.le {addr(0x3B90)}",
        0x3D58: f"cbz x27, {addr(0x3F1C)}", 0x3F2C: "_AMFDRSealingMapCopyLocalData",
        0x3F54: f"cbz x0, {addr(0x42F0)}", 0x42FC: "_CFDataGetBytePtr", 0x4308: "_CFDataGetLength",
        0x4314: f"bl {addr(0x8ADC, 0x150)}", 0x4318: "mov x25, x0",
        0x4618: "str x25, [x8, #0x88]", 0x461C: f"cbz x25, {addr(0x6224)}",
        0x3D0C: f"cbz w0, {addr(0x40E4)}", 0x40EC: f"bl {addr(0x8ADC, 0x150)}",
        0x40F0: "mov x25, x0", 0x411C: "ADCL version", 0x4200: f"cbz x25, {addr(0x4214)}",
        # The user record has an integrity check before the common ADCL
        # reader. Neither of the lab's single-block files is a user record.
        0x40F4: f"cbz x0, {addr(0x41F4)}", 0x40F8: "ldr q0, [x19]",
        0x40FC: "str q0, [sp, #0x80]", 0x4100: "ldr q0, [x19, #0x10]",
        0x4104: "str q0, [sp, #0x90]", 0x4108: "ldr w8, [x19, #0x20]",
        0x410C: "str w8, [sp, #0xa0]", 0x4124: "ldr w8, [sp, #0x88]",
        0x4128: "lsl x8, x8, #2", 0x412C: "sub x21, x8, #0x24",
        0x4160: "add x1, x19, #0x24", 0x4164: "mov x2, x21", 0x4168: "_memcpy",
        0x4184: "_CC_MD5_Init", 0x4190: "mov x2, x21", 0x4194: "_CC_MD5_Update",
        0x41A0: "_CC_MD5_Final", 0x41B8: "add x9, x9, #0x14", 0x41C8: "cmp w11, w12",
        0x41CC: f"b.ne {addr(0x64D8)}", 0x41D4: "cmp x8, #0x4",
        0x41D8: f"b.ne {addr(0x41C0)}", 0x41E0: "MD5 checksum passed",
        0x64E0: "ean_open", 0x64EC: "MD5 mismatch", 0x64F4: f"b {addr(0x68BC)}",
        0x68BC: "brk",
        0x4204: f"cbnz w20, {addr(0x4214)}", 0x420C: "str x25, [x8, #0x88]",
        0x4210: f"b {addr(0x4620)}",
    })
    # Only key 4 branches away here. Key 0x20 and key 1 both take
    # the container path. Verify BCAL's two comparison trees.
    match(0xD4, {
        0x4624: "ldr w8, [x8, #0x54]", 0x4628: "cmp w8, #0x4", 0x462C: f"b.ne {addr(0x4654)}",
        0x4654: "mov w22, #0x434c", 0x4658: "movk w22, #0x4144, lsl #16",
        0x465C: "mov w23, #0x4441", 0x4660: "movk w23, #0x4c43, lsl #16",
        0x466C: f"bl {addr(0x8840, 0x144)}", 0x4678: f"bl {addr(0x8840, 0x144)}",
        0x4684: f"bl {addr(0x8840, 0x144)}", 0x468C: "cmp w20, w22", 0x4690: f"b.eq {addr(0x46DC)}",
        0x4694: "cmp w20, w23", 0x4698: f"b.eq {addr(0x46DC)}",
        0x46DC: "cmp w21, #0x50, lsl #12", 0x46E4: "mov w20, #0x6",
        0x46FC: "mov x8, #-0x9", 0x4704: "mov x8, #-0x3",
        0x4768: f"bl {addr(0x8840, 0x144)}", 0x476C: "mov x20, x0", 0x4770: "str w0, [sp, #0x68]",
        0x47D4: "#0x5652", 0x47D8: "#0x454c", 0x47E4: f"b.le {addr(0x4844)}",
        0x4844: "#0x4147", 0x4848: "#0x424c", 0x4850: f"b.le {addr(0x48EC)}",
        0x48EC: "#0x5446", 0x48F0: "#0x4146", 0x48F8: f"b.le {addr(0x4BA0)}",
        0x48FC: "#0x7343", 0x4900: "#0x416c", 0x4908: f"b.le {addr(0x4E40)}",
        0x490C: "#0x8cbc", 0x4910: "#0xbe93", 0x4914: "add w8, w20, w8",
        0x4918: "cmp w8, #0xe", 0x491C: f"b.hi {addr(0x4934)}",
        0x4934: "mov w8, #0x414c", 0x4938: "movk w8, #0x4243, lsl #16",
        0x493C: "cmp w20, w8", 0x4940: f"b.eq {addr(0x51E0)}",
        0x51E0: "add x0, sp, #0x68", 0x51E4: f"bl {addr(0x8890, 0x144)}",
    })
    tag = int.from_bytes(b"BCAL", "big")
    assert 0x41465446 < 0x416C7343 < tag <= 0x424C4147 < 0x454C5652
    assert (tag + 0xBE938CBC) & 0xFFFFFFFF > 14
    match(0x150, {0x8B38: "_funopen"})
    match(0x144, {0x88C4: "ldr x0, [x22, #0x68]", 0x88D8: "ldr w1, [x19]",
                  0x893C: "ldr x0, [x22, #0x68]", 0x8950: "add x3, sp, #0x8",
                  0x895C: f"bl {addr(0xB57C, 0x16C)}"})
    match(0x190, {0xB810: "mov w8, #0x414c", 0xB814: "movk w8, #0x4243, lsl #16",
                  0xB818: "cmp w9, w8", 0xB81C: f"b.eq {addr(0xBD40, 0x280)}"})
    match(0x280, {0xBD40: "mov x1, x19"})
    # Re-entering the next source recomputes the full flag. The next
    # glob match within one source resumes later, after parser cleanup.
    match(0xD4, {
        0x33D0: f"bl {addr(0x72A8)}", 0x344C: "lsl w8, w8, #1",
        0x3454: f"b.lt {addr(0x1E2C, 0xC8)}", 0x3460: "cmp w8, #0x3",
        0x3464: f"b.ne {addr(0x3498)}", 0x3494: f"cbnz x8, {addr(0x1E20, 0xC8)}",
        0x349C: "add x11, x11, #0x1", 0x34AC: f"b.lo {addr(0x1C44, 0xC8)}",
        0x7410: "_fclose", 0x7428: "add x0, x0, #0x80", 0x7434: "_bzero",
        0x743C: "ldr x0, [x8, #0x68]",
    })
    match(0xE0, {0x7460: f"b {addr(0xCA18, 0x358)}"})
    match(0x358, {0xD028: "add x0, x19, #0x28", 0xD02C: "mov w1, #0x1c58"})
    match(0x364, {0xD050: "_bzero"})
    assert 0x28 <= 0x1C7B < 0x28 + 0x1C58

def system_inputs():
    """Read top-level tags only. Do not assume a particular live color index."""
    folder = Path("/System/Library/Display/J604")
    tags = {"dbm": {"DBMA": 1}, "lcdca": {"CA": 3}, "od": {"PDCc": 48, "PDCp": 1}}
    names = {f"{index}-{label}.bin": counts for index in (142, 143, 144)
             for label, counts in tags.items()}
    assert {p.name for p in folder.iterdir() if p.name[0].isdigit()} == set(names)
    for name, expected in names.items():
        data = (folder / name).read_bytes()
        assert struct.unpack_from("<4sII", data) == (b"LCDA", 3 << 16, len(data) // 4)
        assert len(data) % 4 == 0
        pos, counts = 12, collections.Counter()
        while pos < len(data):
            tag, _, n = struct.unpack_from("<4sII", data, pos)
            assert n >= 3 and pos + 4 * n <= len(data)
            counts[tag[::-1].decode("ascii").strip()] += 1
            pos += 4 * n
        assert counts == expected
    return len(names)


def storage_declaration():
    """A presence flag in a staged file cannot establish service or record presence."""
    from bcal_direction import dcp_file
    tree = dcp_file("*/boot/*/usr/standalone/firmware/devicetree.img4",
                    expected_size=395072, macho=False)
    assert hashlib.sha256(tree).hexdigest() == "5df3b0591d82642e4425ff9754d2082c241ea930ceaf30ac2a4c2100e7358ada"
    hits = []

    def walk(pos, parent):
        n, children = struct.unpack_from("<II", tree, pos)
        pos += 8
        props = {}
        for _ in range(n):
            label, length = struct.unpack_from("<32sI", tree, pos)
            length &= 0xFFFFFF
            pos += 36
            assert pos + length <= len(tree)
            props[label.split(b"\0")[0]] = tree[pos:pos+length]
            pos += (length + 3) & ~3
        name = parent + b"/" + props[b"name"].split(b"\0")[0]
        if b"ean-storage-present" in props:
            hits.append((name, len(props[b"ean-storage-present"])))
        for _ in range(children):
            pos = walk(pos, name)
        return pos

    assert walk(0, b"") == len(tree)
    assert hits == [(b"/device-tree/defaults", 0)]
    return True


def audit():
    launch()
    tables = []
    for arch, d in slices():
        check(d, arch)
        tables.append(table(d))
    assert tables[0] == tables[1]
    return {"static_slices": len(tables), "targets": len(tables[0]),
            "J604": tables[0][b"J604"], "targets_with_source_1": 0,
            "launchd_subkey": None, "source_2": "ADCL CopyLocalData",
            "same_fetch_notice": [2, 4], "container_reader_if_present": [2, 3, 4],
            "generic_files_without_bcal": system_inputs(), "ean_declared": storage_declaration(),
            "ean_contents": None, "observed_launch": None, "observed_block_47": None}


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
