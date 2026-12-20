"""Trace the J604 BCAL setters and lifecycle statically. No calls to the loader or drivers."""

import json
import plistlib
import struct
from pathlib import Path

from pza_controls import live
from pza_inputs import ap, at, check, im, md, segs, string, validate, where


def trace():
    d = validate()[4096:]

    def op(p, host=False):
        code = im[where(p) : where(p) + 4] if host else d[p : p + 4]
        return next(md.disasm_lite(code, p))[2:]

    def expect(entries, host=False):
        for p, s in entries.items():
            check(" ".join(op(p, host)).strip() == s, f"recheck {p:x}")

    def ptr(p):
        return struct.unpack_from("<I", d, p)[0]

    def aptr(p):
        return (min(v for v, *_ in segs) + at(p, "I")[0]) & 0xFFFFFFFF

    # Method tables from the chained fixups in the matching staged restore image.
    tables = {
        "UnifiedPipeline2": 0x827A598,
        "AppleCLCD2": 0x827B6F8,
        "IOMobileFramebufferShim": 0x827C898,
    }
    for v in tables.values():
        check(
            [aptr(v + o) for o in (0xBF0, 0xD30, 0xD40, 0xDE8)]
            == [0x9B27044, 0xAE7BFE0, 0xAE7C3B0, 0x9B289F0],
            "host dispatch",
        )
    check(
        aptr(0x827F308) == 0xAE66404 and aptr(0x827F478) == 0xAE8689C, "AP and DCPLink"
    )
    expect(
        {
            0x9B34E54: "cmp w2, #0x3e",
            0x9B34E58: "b.ne #0x9b34e88",
            0x9B34EAC: "bl #0x9b401dc",
            0xAE66440: "mov x25, x2",
            0xAE664AC: "cmp w25, #2",
            0xAE664B0: "b.ne #0xae664e4",
            0xAE66500: "bl #0xae65ec8",
            0xAE66530: "mov w8, #2",
            0xAE66554: "add x16, x16, #0x68",
            0xAE6659C: "mov x17, #0xd30",
            0xAE665DC: "blraa x11, x16",
            0xAE665F4: "bl #0xae66248",
            0xAE6687C: "mov x17, #0xd40",
            0xAE7C16C: "add x8, x16, #0xbf0",
            0xAE7C198: "blraa x9, x17",
            0xAE7C19C: "ldr w0, [sp, #0x1c]",
            0xAE7C3E4: "mov x17, #0xbf0",
            0x9B2705C: "b #0x9b404bc",
            0x9B377D8: "bl #0x9b404bc",
            0x9B37520: "bl #0x9b404bc",
        },
        True,
    )
    # Parse both generations of wrappers and the on-device relative jump tables.
    tags = {}
    for p, tag, tbl, origin, destination in [
        (0xAE7C17C, "A491", 0x1F1F48, 0x1F16C0, 0x1F5B58),
        (0xAE7C3F8, "A493", 0x1F1F48, 0x1F16C0, 0x1F5854),
        (0x9B377C0, "A119", 0x1A0F78, 0x19FF40, 0x2782A8),
        (0x9B37A38, "A121", 0x1A0FA0, 0x1A00BC, 0x277FCC),
        (0x9B3750C, "A117", 0x1A0F78, 0x19FF40, 0x278614),
    ]:
        low, high = struct.unpack(">HH", tag.encode())
        expect({p: f"mov w1, #{high:#x}", p + 4: f"movk w1, #{low:#x}, lsl #16"}, True)
        thunk = origin + struct.unpack_from("<i", d, tbl + 4 * int(tag[-1]))[0]
        expect(
            {
                thunk: f"adrp x16, #{destination & ~4095:#x}",
                thunk + 4: f"add x16, x16, #{destination & 4095:#x}",
            }
        )
        tags[tag] = [hex(p), hex(destination)]

    expect(
        {
            0x1A018C: "bl #0x1f1648",
            0x1F5CB8: "ldr x16, [x0, #-0x10]!",
            0x1F5CE8: "mov x17, #0x3d0",
            0x1F5D10: "blraa x11, x16",
            0x1F5D14: "bl #0x1de370",
            0x1F5914: "mov x17, #0x3e0",
            0x28A57C: "adrp x16, #0x8a2000",
            0x28A580: "add x16, x16, #0x1d0",
            0x28A584: "add x16, x16, #0x10",
            0x28A594: "stur x16, [x0, #-0x10]",
            0x29735C: "strb wzr, [sp, #0xd]",
            0x29736C: "bl #0x2754b0",
            0x278444: "bl #0x2754b0",
            0x2971E8: "b #0x1dcf5c",
            0x278084: "bl #0x1dcf5c",
            0x1DCF6C: "mov w2, #2",
            0x27551C: "adrp x16, #0x1dc000",
            0x275520: "add x16, x16, #0xdf4",
            0x275550: "mov w2, #1",
            0x275568: "bl #0x1dca04",
            0x1DCA58: "bl #0x1dc880",
            0x1DCC50: "blraa x9, x8",
            0x1DCE1C: "ldr x10, [x16, #0x60]!",
            0x2CFAA0: "mov w8, #0x2f",
            0x2CFAD0: "strb wzr, [x0, #0x18]",
            0x2CFB10: "adrp x16, #0x2d7000",
            0x2CFB14: "add x16, x16, #0xc4c",
            0x2CFB1C: "stp xzr, x16, [x21, #0x40]",
            0x2CFB20: "stp xzr, xzr, [x21, #0x50]",
            0x2D7908: "bl #0x2d7958",
            0x2D7964: "ldr x6, [x9, #0x48]",
            0x2D7970: "braaz x6",
            0x2D8114: "orr w10, w10, #2",
            0x2D8120: "strb w10, [x9, #0x1d0]",
        }
    )
    check(
        ptr(0x8A21E0 + 0x3D0) == 0x2972CC
        and ptr(0x8A21E0 + 0x3E0) == 0x2971D8
        and ptr(0x87B6E0 + 0x60) == 0x2D77F4,
        "DCP methods",
    )
    predicates = {}
    for code, (site, off) in enumerate(
        [
            (0x1DC8E0, 0x90),
            (0x1DC960, 0x98),
            (0x1DC928, 0xA8),
            (0x1DC990, 0xA0),
            (0x1DC908, 0xB0),
            (0x1DC978, 0xC0),
            (0x1DC948, 0xB8),
            (0x1DC9A8, 0xC8),
        ]
    ):
        expect({site: f"ldr x8, [x16, #{off:#x}]!"})
        method = ptr(0x87B6E0 + off)
        if code < 4:
            slot = [0x40, 0x48, 0x58, 0x50][code]
            expect(
                {
                    method: f"ldr x8, [x0, #{slot:#x}]",
                    method + 4: "cmp x8, #0",
                    method + 8: "cset w0, ne",
                    method + 12: "ret",
                }
            )
            predicates[code] = slot == 0x48
        else:
            expect({method: "mov w0, wzr", method + 4: "ret"})
            predicates[code] = False
    expect(
        {
            0x278704: "mov x17, #0x4d0",
            0x278718: "blraa x8, x16",
            0x3164AC: "bl #0x2629d0",
            0x262DA4: "mov x17, #0x3c8",
            0x300A88: "ldr x0, [x0, #0x3d88]",
            0x262DC0: "mov w2, #1",
            0x262DD0: "mov x17, #0x108",
            0x262DE0: "blraa x8, x16",
            0x2CA884: "bl #0x2cb150",
            0x2CB28C: "bl #0x2cb678",
            0x2CB328: "strb w19, [x20, #0xc0]",
            0x2902EC: "ldr x8, [x16, #0x30]!",
            0x2902F4: "blraa x8, x16",
            0x290318: "cbz w0, #0x29037c",
            0x290344: "tbnz w0, #0, #0x29037c",
            0x29034C: "mov w1, #1",
            0x290350: "bl #0x27f8e8",
            0x27FAE8: "mov x17, #0x4d0",
            0x27FAF8: "blraa x8, x16",
            0x333260: "ldr x8, [x16, #0x40]!",
            0x333268: "blraa x8, x16",
            0x2CF3C4: "tbnz w8, #1, #0x2cf46c",
            0x2CF474: "bl #0x2c8da0",
            0x2CF47C: "and w8, w8, #0xfffffffd",
        }
    )
    for v, slot, p in [
        (0x87F1B0, 0x30, 0x332D4C),
        (0x87B408, 0x40, 0x2CF178),
        (0x87F1B0, 0x4D0, 0x316294),
        (0x880540, 0x3C8, 0x300A74),
        (0x87B408, 0x108, 0x2CA6A4),
    ]:
        check(ptr(v + slot) == p, "lifecycle method")
    launch = plistlib.loads(
        Path(
            "/System/Library/LaunchDaemons/com.apple.iomfb_fdr_loader.plist"
        ).read_bytes()
    )
    keys = [string(0x76A2DDE), string(0x76A2E1D)]
    matches = launch["LaunchEvents"]["com.apple.iokit.matching"]
    check(
        launch["RunAtLoad"]
        and launch["ProgramArguments"]
        == ["/usr/bin/IOMFB_FDR_Loader", "--launchd_boot"]
        and all(
            matches[n]["IOPropertyMatch"] == {k: True}
            for n, k in zip(["com.apple.fdr.load", "com.apple.fdrusercal.load"], keys)
        ),
        "loader triggers",
    )
    return dict(
        host="Mac16,1 / J604 / macOS 27.4 (26D5036g)",
        host_vtables=list(tables),
        shim_special_case=62,
        cached_block=2,
        wrappers_host_DCP=tags,
        set_manager="0x2754b0",
        abort_manager="0x1dcf5c",
        block_47_registration_operations=predicates,
        release_profiles=ap()["block47_release_profiles"],
        loader_arguments=launch["ProgramArguments"][1:],
        matched_panel_snapshot=live(keys + ["ADCLLoadAll"]),
    )


if __name__ == "__main__":
    print(json.dumps(trace(), indent=2))
