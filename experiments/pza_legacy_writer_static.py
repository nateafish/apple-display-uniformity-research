"""Verify the normal RXTK producers and the legacy row-curve slots on J604."""

import hashlib
import struct
import subprocess
from pathlib import Path

from bcal_direction import dcp_file
from pza_switch_paths import A64, TEXT
from pza_timing_override import spans, verify
from pza_write_window_static import DIGEST

LOADER = Path("/usr/bin/IOMFB_FDR_Loader")
LOADER_DIGEST = "e27078932f890824cf22b8a3e5a9ccd9ad0e75ff386e11257b81d468021e9ee4"


def host_producer():
    assert hashlib.sha256(LOADER.read_bytes()).hexdigest() == LOADER_DIGEST
    listing = subprocess.check_output(
        ["otool", "-arch", "arm64e", "-tvV", str(LOADER)], text=True
    )
    rows = {}
    for line in listing.splitlines():
        fields = line.split(None, 1)
        if len(fields) == 2 and fields[0].startswith("00000001"):
            rows[int(fields[0], 16)] = " ".join(fields[1].partition(";")[0].split())
    for address, expected in {
        0x100010C70: "cmp w21, #0x20, lsl #12",
        0x100010CC0: "mov w8, #0x2",
        0x100010CC4: "str w8, [sp, #0x1c]",
        0x100010CFC: "lsr w21, w21, #16",
        0x100010D04: "ldr w22, [x9], #0x4",
        0x100011440: "add x1, sp, #0x1c",
        0x100011444: "mov w0, #0x60",
        0x100011448: "mov w2, #0x374",
    }.items():
        assert rows[address] == expected, (hex(address), rows[address])
    assert [
        pc for pc, ins in rows.items() if ins == "mov w0, #0x60"
    ] == [0x100011444]
    version_stores = [
        pc for pc, ins in rows.items()
        if 0x100010C38 <= pc < 0x100011454
        and ins.startswith("str ") and ins.endswith("[sp, #0x1c]")
    ]
    assert version_stores == [0x100010CC4]


def firmware_producer(dcp):
    verify(
        dcp,
        {
            0x1BB4B4: "mov w8, #2",
            0x1BB4BC: "str w8, [sp, #0x1c]",
            0x1BBA54: "add x1, sp, #0x1c",
            0x1BBA58: "mov w0, #0x60",
            0x1BBA5C: "mov w2, #0x374",
            0x2D0328: "mov w8, #0x60",
            0x2D034C: "mov w8, #0x374",
            0x2D0398: "adrp x16, #0x2d1000",
            0x2D039C: "add x16, x16, #0xc4c",
            0x2D1C5C: "ldr w8, [x1]",
            0x2D1C60: "sub w8, w8, #1",
            0x2D1C64: "cmp w8, #1",
            0x2D1C84: "mov w2, #0x374",
            0x2D1C88: "bl #0x59fc",
            0x2C8738: "ldr w8, [x26, #0x6dc]",
            0x2C873C: "cmp w8, #2",
            0x2C8740: "b.eq #0x2c8a9c",
            0x2C8744: "cmp w8, #1",
            0x2C8800: "bfi w2, w9, #8, #3",
            0x2C8808: "bfi w2, w8, #0xc, #3",
            0x2C8A88: "str w2, [x8, w9, uxtw]",
        },
    )
    A64.skipdata = True
    length = [
        pc for pc, _, mnemonic, args in A64.disasm_lite(dcp[:TEXT], 0)
        if mnemonic == "mov" and args.endswith(", #0x374")
    ]
    assert length == [0x1BBA5C, 0x2D034C, 0x2D1C84, 0x309400]


def legacy_slots(dcp):
    # Listed in address order, not in the firmware's store order.
    sites = (
        (0x2C87B4, 0x590, 0x18, 0x714),
        (0x2C87CC, 0x5A8, 0x30, 0x714),
        (0x2C87E8, 0x5C0, 0x48, 0x714),
        (0x2C8768, 0x5D4, 0x5C, 0x710),
        (0x2C8780, 0x5EC, 0x74, 0x710),
        (0x2C879C, 0x604, 0x8C, 0x710),
    )
    for i, (call, src, dest, count) in enumerate(sites):
        expected = {
            call: "bl #0x1a3a7c",
            call - 4: f"add x2, x8, #{src:#x}",
        }
        if i % 3 == 2:
            expected.update(
                {
                    call - 8: "add x8, x20, #0x2c, lsl #12",
                    call - 12: "sub w3, w8, #1",
                    call - 16: f"add w1, w21, #{dest:#x}",
                    call - 24: f"ldr w8, [x26, #{count:#x}]",
                }
            )
        else:
            expected[call - 8] = f"add w1, w21, #{dest:#x}"
            load = 0x2C874C if call == 0x2C8768 else call - 20
            expected[load] = f"ldr w3, [x26, #{count:#x}]"
        verify(dcp, expected)
    for i, (call, src, dest, _) in enumerate(sites[:-1]):
        _, next_src, next_dest, _ = sites[i + 1]
        assert next_src - src == next_dest - dest == (20 if i == 2 else 24), hex(call)
    assert 0x6B56A0 + sites[-1][2] + 5 * 4 == 0x6B5740


def single_word_setup(dcp):
    assert struct.unpack_from("<II", dcp, 0x87C3E0) == (0x2AC2B8, 0x80319804)
    assert struct.unpack_from("<II", dcp, 0x87D3F0) == (0x2AC278, 0x80319804)
    assert struct.unpack_from("<II", dcp, 0x87C3C8) == (0x2D9180, 0x80313A63)
    assert [
        pc for pc in range((TEXT + 7) & ~7, len(dcp) - 7, 8)
        if struct.unpack_from("<I", dcp, pc)[0] == 0x2AC2B8
    ] == [0x87C3E0]
    rows = list(A64.disasm_lite(dcp[:TEXT], 0))
    constructors = [
        pc for i, (pc, _, mnemonic, args) in enumerate(rows[:-2])
        if (mnemonic, args) == ("adrp", "x16, #0x87c000")
        and rows[i + 1][2:] == ("add", "x16, x16, #0x3d0")
        and rows[i + 2][2:] == ("add", "x16, x16, #0x10")
    ]
    assert constructors == [0x24C9CC, 0x2D928C, 0x2D9730]
    verify(
        dcp,
        {
            0x24C9B4: "str x0, [x19, #0x30]",
            0x24C9EC: "str x0, [x19, #0x38]",
            0x246634: "ldr x0, [x19, #0x30]",
            0x249CB4: "ldr x0, [x19, #0x30]",
            0x249D94: "ldr x19, [x19, #0x30]",
            0x24A7EC: "ldr x19, [x19, #0x30]",
            0x24B250: "ldr x19, [x19, #0x30]",
            0x24BC28: "ldr x19, [x19, #0x30]",
            0x2CF208: "add x16, x16, #0x3e0",
            0x2CF20C: "add x16, x16, #0x10",
            0x2D91AC: "mov x19, x1",
            0x2D91C0: "mov w8, #0x35f4",
            0x2D91C4: "movk w8, #0x5d, lsl #16",
            0x2D91C8: "add w21, w8, #0x10, lsl #12",
            0x2D91CC: "mov w23, #2",
            0x2D91D0: "mov w22, #0xaefe",
            0x2D91E4: "str wzr, [x9, w8, uxtw]",
            0x2D9214: "cmp w23, w8",
            0x2D921C: "sub w8, w23, #2",
            0x2D9220: "add w23, w23, #2",
            0x2D9224: "add w21, w21, #4",
            0x2D9228: "cmp w8, w22",
            0x2D922C: "b.lo #0x2d91d4",
            0x2D923C: "ldr x23, [x20, #0x40]",
            0x2D92A8: "str x0, [x23, #8]",
            0x2D92BC: "mov w22, #0xfad4",
            0x2D92C8: "movk w22, #0x5e, lsl #16",
            0x2D92D0: "mov w20, #0xb400",
            0x2D92F0: "blraa x8, x16",
            0x2D92F8: "add w22, w22, #4",
            0x2D92FC: "subs x20, x20, #1",
            0x2D9308: "mov w25, #0x35f4",
            0x2D9310: "movk w25, #0x5d, lsl #16",
            0x2D9328: "mov w20, #0x51",
            0x2D934C: "blraa x8, x16",
            0x2D9354: "add w22, w22, #4",
            0x2D9358: "subs x20, x20, #1",
            0x2D9364: "add w25, w25, #0x200",
            0x2D9368: "cmp x24, #0x51",
            0x2D96E4: "ldr x22, [x19, #0x40]",
            0x2D974C: "str x0, [x22, #8]",
            0x2D9764: "bl #0x359938",
            0x2D9774: "bl #0x33dcf4",
            0x2D97BC: "mov w10, #4",
            0x2D97C0: "mov w9, #0x128",
            0x2D97C8: "movk w10, #0x5d, lsl #16",
            0x2D97CC: "orr w1, w10, w9",
            0x2D97EC: "blraa x8, x16",
            0x2D9870: "tbz w8, #2, #0x2d96b0",
            0x2D987C: "mov x1, x20",
            0x2D988C: "ldr x8, [x16, #0xf8]!",
            0x2D9894: "blraa x8, x16",
        },
    )
    bounds = [
        (0x5EFAD4, 0x5EFAD4 + 0xB400 * 4),
        (0x5D35F4, 0x5D35F4 + 0x50 * 0x200 + 0x51 * 4),
        (0x5D012C, 0x5D0130),
        (0x5E35F4, 0x5E35F4 + 4 * (0xAEFE // 2 + 1)),
    ]
    for start, end in ((0x359938, 0x359F70), (0x33DCF4, 0x33E2BC)):
        bounds.extend((dest, dest + n * 4) for _, dest, n in spans(dcp, start, end))
    for shift in (-0x1000000, 0, 0x1000000):
        start = (0x6B8800 + shift) & 0xFFFFFFFF
        end = (0x6C0B40 + shift) & 0xFFFFFFFF
        assert all(hi <= start or lo >= end for lo, hi in bounds)
    assert max(hi for _, hi in bounds) == 0x61CAD4
    print("PCC2DLed queued single-word writers end at or below 0x61cad4")


def main():
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    dcp = raw[4096:]
    host_producer()
    firmware_producer(dcp)
    legacy_slots(dcp)
    print("Pinned host and DCP RXTK producers emit v2")
    print("Legacy RXTK slot geometry: 6, 6, 5 words per group; end 0x6b5740")
    single_word_setup(dcp)


if __name__ == "__main__":
    main()
