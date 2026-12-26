"""Check which other J604 configuration would change if all of ADCL were lost.

Static decoding only, for the staged 26D5036l pair. No calibration cache,
running device tree, live hardware, simulation or output of firmware tables.
"""
from hashlib import sha256
import json
from pathlib import Path
import struct

import numpy as np

from bcal_boot_order_static import (
    DIGEST, IBOOT_DIGEST, MAIN, SECONDARY, SERVICE, cfg, mandatory, slot,
)
from bcal_direction import dcp_file
from bcal_iboot_vendor_static import resources
from bcal_registration_static import code_refs
from pza_timing_override import verify, word


BRC = 0x87C2D0
PSF = 0x40067C
PAIR = 0x97FBA0
SHARED = 0x9ACBA0
EVIDENCE = Path(__file__).resolve().parents[1] / "evidence" / "local"


def first_resource(ib, d):
    # Primary template group before resource 7. Type 1 queries the size
    # first. Its built-in default size is not proof of an actual allocation.
    assert resources(ib)[0] == [6, 12, 10, 13]
    item = 0x2EE028 + 0x250
    assert struct.unpack_from("<IIQ", ib, item) == (6, 1, 0x34C000)
    assert [word(ib, item + i).to_bytes(4, "big") for i in (16, 20, 24)] == [
        b"dPSF", b"psfo", b"psfs"]
    assert ib[0x2EE028 + 0x530] == 1
    verify(ib, {
        0x19B064: "ldr w8, [x0, #4]", 0x19B07C: "cmp w8, #1", 0x19B084: "ldr w0, [x19, #0x10]",
        0x19B088: "bl #0xbe9ac", 0x19B08C: "cbz w0, #0x19b074", 0x19B074: "ldr x0, [x19, #8]",
        0x199A58: "bl #0x19b044", 0x199A64: "bl #0x1992fc", 0x199A7C: "and x8, x20, x8",
        0x199A80: "str x8, [x28, #0x30]", 0x199AC4: "ldr w8, [x19, #4]", 0x199AC8: "cmp w8, #1",
        0x199AD0: "ldr w20, [x19, #0x10]", 0x199AD8: "bl #0xbe9ac", 0x199ADC: "cbz w0, #0x199b28",
        0x199B24: "bl #0xbea14", 0x198154: "ldr w3, [x8]", 0x198158: "ldp x4, x5, [x8, #0x28]",
        0x19815C: "ldrb w6, [sp, #0x650]", 0x198168: "bl #0x19b0f8", 0x19B120: "str w3, [x0, #4]",
        0x19B124: "stp x4, x5, [x0, #8]",
    })
    targets = [0x1AF2D8 + x for x, in struct.iter_unpack("<i", d[0x1B0068:0x1B00AC])]
    assert targets[6 - 3] == 0x1AF344 and targets[7 - 3] == 0x1AF404
    slot(d, SERVICE, 0x38, 0x28A20C, 0x750)
    slot(d, SECONDARY, 0x5F0, 0x2FFAD8, 0x23C6)
    # +0x3d98 is relative to the *secondary* interface in this thunk.
    assert 0x10 + 0x3D98 == 0x3DA8
    slot(d, MAIN, 0x1098, 0x304CBC, 0x9C06)
    slot(d, BRC, 0xF0, 0x2D9414, 0xFE)
    verify(d, {
        0x1AF2AC: "sub w16, w9, #3", 0x1AF2CC: "adrp x17, #0x1b0000",
        0x1AF2D0: "add x17, x17, #0x68", 0x1AF2D4: "ldrsw x16, [x17, x16, lsl #2]",
        0x1AF2D8: "adr x17, #0x1af2d8", 0x1AF344: "ldr w9, [x8]", 0x1AF348: "cmp w9, #1",
        0x1AF34C: "b.ne #0x1af5d0", 0x1AF350: "ldr w27, [x8, #0x10]", 0x1AF354: "ldr x22, [x8, #8]",
        0x1AF358: "b #0x1af5d8", 0x1AF5E4: "bl #0x257db4", 0x1AF624: "cbz x0, #0x1afca8",
        0x1AF644: "ldr x8, [x19, #0x18]", 0x1AF64C: "mov x2, x0", 0x1AF658: "mov x1, x22",
        0x1AF668: "ldr x9, [x16, #0x38]!", 0x1AF66C: "mov w3, w27",
        0x1AF670: "movk x16, #0x750, lsl #48", 0x1AF674: "blraa x9, x16",
        0x28A20C: "ldr x0, [x0, #0x8c8]", 0x28A210: "ldr x16, [x0, #0x10]!",
        0x28A220: "mov x17, #0x5f0", 0x28A22C: "movk x16, #0x23c6, lsl #48",
        0x28A230: "braa x4, x16", 0x2FFAD8: "ldr x0, [x0, #0x3d98]",
        0x2FFAF0: "ldr x4, [x16, #0xf0]!", 0x2FFAF4: "movk x16, #0xfe, lsl #48",
        0x2FFAF8: "braa x4, x16", 0x304CBC: "ldr x0, [x0, #0x3da8]",
        0x304CD4: "ldr x4, [x16, #0xf0]!", 0x304CD8: "movk x16, #0xfe, lsl #48",
        0x32259C: "adrp x16, #0x87c000", 0x3225A0: "add x16, x16, #0x2c0",
        0x3225A4: "add x16, x16, #0x10", 0x3225C0: "stp x16, xzr, [x0]", 0x3225D4: "mov w8, #0x3da8",
        0x3225D8: "b #0x321008", 0x321008: "str x23, [x19, x8]",
        0x2D9438: "add x22, x0, #0x15, lsl #12", 0x2D9448: "str x1, [x22, #0xe90]",
        0x2D944C: "str x2, [x22, #0xe88]", 0x2D9450: "str w3, [x22, #0xe98]",
        0x2D9478: "ldr w23, [x22, #0xe98]", 0x2D947C: "ldr x21, [x22, #0xe88]",
        0x2D94EC: "cmp w23, w8", 0x2D94F0: "b.hs #0x2d952c", 0x2D952C: "cmp w8, #0x334, lsl #12",
        0x2D9530: "b.ls #0x2d9564", 0x2D9568: "adrp x9, #0x400000", 0x2D956C: "mov w10, #0x4000",
        0x2D9570: "add x9, x9, #0x67c", 0x2D9574: "movk w10, #0x33, lsl #16",
        0x2D9578: "ldr q0, [x9, x8]", 0x2D957C: "str q0, [x21, x8]", 0x2D9580: "add x8, x8, #0x10",
        0x2D9584: "subs x10, x10, #0x10", 0x2D9588: "b.ne #0x2d9578",
    })
    g = cfg(d, 0x2D9414, 0x2D95D0)
    mandatory(g, 0x2D9414, 0x2D957C, 0x2D944C, 0x2D94F0, 0x2D9530, 0x2D9578)


def geometry(d):
    # BRC +0x48 is the same geometry helper as BLM uses, with another
    # destination. Only the flagged target-5 branch is claimed here.
    slot(d, SECONDARY, 0x3C0, 0x300AB0, 0x69D3)
    slot(d, 0x87D4F0, 0x140, 0x2EA190, 0xA03E)
    slot(d, SECONDARY, 0x440, 0x300998, 0x844C)
    assert 0x10 + 0x3D70 == 0x3D80
    verify(d, {
        0x300AB0: "ldr x0, [x0, #0x3d70]", 0x320DFC: "adrp x16, #0x87d000",
        0x320E00: "add x16, x16, #0x4e0", 0x320E04: "add x16, x16, #0x10",
        0x320E14: "str x16, [x23]", 0x320EC0: "str x23, [x19, #0x3d80]", 0x2D98C4: "bl #0x2d8f80",
        0x2D98C8: "ldrb w8, [x19, #0x38]", 0x2D98D0: "b.ne #0x2d9b4c", 0x2D9918: "mov x17, #0x3c0",
        0x2D9924: "movk x16, #0x69d3, lsl #48", 0x2D9928: "blraa x9, x16",
        0x2D9930: "add x1, x19, #0x48", 0x2D9940: "mov x17, #0x140",
        0x2D994C: "movk x16, #0xa03e, lsl #48", 0x2D9950: "blraa x8, x16", 0x2EA1B0: "ldrb w8, [x8]",
        0x2EA1B8: "cmp w8, #1", 0x2EA1BC: "b.ne #0x2ea25c", 0x2EA1DC: "mov x17, #0x440",
        0x2EA1EC: "blraa x8, x16", 0x2EA1F0: "sub w8, w0, #1", 0x2EA204: "mov w9, #0x71f",
        0x2EA210: "adrp x9, #0x87d000", 0x2EA214: "movi v0.2s, #0x1b",
        0x2EA21C: "add x9, x9, #0x978", 0x2EA220: "add x10, x10, #0x920",
        0x2EA228: "csel x9, x10, x9, eq", 0x2EA22C: "ldr x8, [x9, w8, uxtw #3]",
        0x2EA238: "ubfx w9, w9, #8, #7", 0x2EA23C: "str w9, [x19]", 0x2EA244: "str d0, [x19, #8]",
        0x2EA248: "and w8, w8, #0x7f", 0x2EA24C: "str w8, [x19, #4]", 0x2D9A6C: "adrp x8, #0x399000",
        0x2D9A70: "ldr d0, [x8, #0xa60]", 0x2D9A74: "add x8, x19, #0x15, lsl #12",
        0x2D9A78: "add x8, x8, #0xe68", 0x2D9A7C: "str d0, [x8]",
    })
    for start in (0x87D920, 0x87D978):
        assert word(d, word(d, start + (5 - 1) * 8)) & 0x7F7F == 0x2438
    a, b = struct.unpack_from("<II", d, 0x399A60)
    assert (a, b) == (2, 4)
    # Compare the register length with the input stride and old aggregates.
    verify(d, {
        0x2D94B4: "ldr w8, [x22, #0xe68]", 0x2D94B8: "ldr w9, [x22, #0xe6c]",
        0x2D94BC: "ldr w10, [x19, #0x54]", 0x2D94C0: "mul w8, w8, w9", 0x2D94C4: "mul w8, w8, w10",
        0x2D94C8: "ldp w9, w10, [x19, #0x48]", 0x2D94CC: "add w8, w8, w8, lsl #1",
        0x2D94D0: "mul w9, w10, w9", 0x2D94D4: "lsl w8, w8, #1", 0x2D94D8: "and w8, w8, #0xffffffe0",
        0x2D94DC: "add w8, w8, #0x20", 0x2D94E4: "madd w8, w9, w8, w10",
        0x2D94E8: "and w8, w8, #0xffffff80", 0x2DB3A8: "mov w21, #4",
        0x2DB3AC: "movk w21, #0x5d, lsl #16", 0x2DB3F0: "ldr w8, [x22, #0xe68]",
        0x2DB3F4: "ldr w9, [x22, #0xe6c]", 0x2DB3F8: "ldr w10, [x20, #0x54]",
        0x2DB400: "mul w8, w8, w9", 0x2DB40C: "mul w8, w8, w10",
        0x2DB410: "ldp w9, w10, [x20, #0x48]", 0x2DB418: "add w8, w8, w8, lsl #1",
        0x2DB41C: "mul w9, w10, w9", 0x2DB420: "lsl w8, w8, #1", 0x2DB424: "and w8, w8, #0xffffffe0",
        0x2DB428: "add w8, w8, #0x20", 0x2DB430: "madd w24, w9, w8, w10",
        0x2DB43C: "and w23, w24, #0xffffff80", 0x2DB45C: "add w1, w21, #0x10c",
        0x2DB468: "str w23, [sp, #0xc]", 0x2DB46C: "bl #0x1a3a7c",
    })
    payload = 6 * a * b * 27
    stride = (payload & ~31) + 32
    valid_bytes = (36 * 56 * stride + 127) & ~127
    assert (payload, stride, valid_bytes) == (1296, 1312, 0x285C00)
    assert 0x334000 == 2560 * stride
    return stride


def panel_fields(d):
    # Parser subtype 1 = PSFM, 2 = PSFA. Both are for block 53.
    verify(d, {
        0x1B8B64: "mov w9, #2", 0x1B8B68: "strb w9, [sp, #8]", 0x1B8D48: "mov w0, #0x35",
        0x1B8D50: "blraaz x8", 0x1B9010: "mov w8, #1", 0x1B901C: "strb w8, [sp, #8]",
        0x1B9288: "mov w0, #0x35", 0x1B9290: "blraaz x8", 0x2D999C: "mov w8, #0x35",
        0x2D99B8: "str w8, [x0, #0x1c]", 0x2D9A08: "adrp x16, #0x2da000",
        0x2D9A0C: "add x16, x16, #0xc5c", 0x2D9A14: "stp xzr, x16, [x21, #0x40]",
        0x2D9A1C: "str x19, [x21, #0x60]", 0x2D9A20: "bl #0x1dc618",
        0x2DAC80: "ldrb w8, [x0, #0x3a]", 0x2DAC84: "cmp w8, #1", 0x2DAC88: "b.ne #0x2dacb8",
        0x2DACC0: "ldrb w8, [x1, #8]", 0x2DACD8: "cmp w8, #2", 0x2DACDC: "b.eq #0x2dae04",
        0x2DACE0: "cmp w8, #1", 0x2DACE8: "ldrb w8, [x21, #0x30]",
        0x2DACF8: "ldrb w19, [x21, #0x31]", 0x2DAD28: "ldrb w11, [x21, #0x32]",
        0x2DAD38: "ldrb w12, [x21, #0x1c]", 0x2DAD44: "ldrb w12, [x21, #0x1d]",
        0x2DAE3C: "mul w19, w9, w10", 0x2DAE48: "add w28, w19, w19, lsl #1",
        0x2DAE4C: "ubfiz x9, x28, #5, #0x20", 0x2DAE50: "sub x27, x9, w28, uxtw #1",
        0x2DAF2C: "ldrb w8, [x22, x27]", 0x2DAF34: "add w19, w19, w19, lsl #3",
        0x2DAF44: "strb w8, [x24, #0x39]", 0x2DAF68: "adrp x8, #0x97f000",
        0x2DAF6C: "add x8, x8, #0xba0", 0x2DAF70: "cmp w0, #5", 0x2DAF74: "csel x8, x8, xzr, eq",
        0x2DAF84: "mov w11, #0x5a00", 0x2DAFD8: "lsl x16, x12, #3",
        0x2DAFE4: "bfxil w17, w15, #9, #0x17", 0x2DAFE8: "str w17, [x8, x16]",
        0x2DAFFC: "orr x15, x15, #4", 0x2DB008: "bfxil w17, w16, #9, #0x17",
        0x2DB00C: "str w17, [x8, x15]", 0x2DB02C: "str w19, [x24, #0x5c]", 0x2DB034: "cmp w8, #2",
        0x2DB040: "add x8, x27, #6", 0x2DB058: "str w8, [x26, #0xe60]",
        0x2DB068: "strb w8, [x26, #0xe64]",
    })
    # Shared pair, per-zone copy, and padding in the CPU-visible area.
    verify(d, {
        0x2DB13C: "adrp x8, #0x9ac000", 0x2DB140: "add x8, x8, #0xba0", 0x2DB144: "cmp w0, #5",
        0x2DB148: "mov w9, #0x19a1", 0x2DB14C: "csel x8, x8, xzr, eq",
        0x2DB188: "ldrh w14, [x22, x11, lsl #1]", 0x2DB194: "strh w14, [x8, x15]",
        0x2DB1AC: "ldrh w11, [x20, x10, lsl #1]", 0x2DB1B8: "strh w11, [x12, #2]",
        0x2DB1D4: "madd w8, w8, w9, w8", 0x2DB1E0: "mul w8, w8, w9", 0x2DB1E4: "lsl w9, w8, #2",
        0x2DB1E8: "and w9, w9, #0x7ffffe0", 0x2DB1EC: "add w12, w9, #0x20",
        0x2DB1F0: "mul w9, w11, w10", 0x2DB1FC: "cmp x16, w11, uxtw #1", 0x2DB200: "b.lo #0x2db334",
        0x2DB21C: "ldr x15, [x26, #0xe88]", 0x2DB26C: "ldrh w7, [x25, x6, lsl #1]",
        0x2DB278: "strh w7, [x15, x5, lsl #1]", 0x2DB2AC: "strh wzr, [x15, x3, lsl #1]",
        0x2DB2C8: "cmp w12, w9", 0x2DB2CC: "b.ne #0x2db240",
    })
    slot(d, BRC, 0xF8, 0x2D9180, 0x3A63)
    slot(d, 0x87C3E0, 0, 0x2AC2B8, 0x9804)
    assert code_refs(d, [PSF, PAIR, SHARED]) == {
        PSF: [(0x2D9568, 0x2D9570)],
        PAIR: [(0x2D92C0, 0x2D92CC), (0x2DAF68, 0x2DAF6C)],
        SHARED: [(0x2D930C, 0x2D9314), (0x2DB13C, 0x2DB140)],
    }
    verify(d, {
        0x2FF98C: "bl #0x1c4484", 0x2FF9FC: "tbnz w0, #0, #0x2ffac4",
        0x2FFA00: "ldr x20, [x19, #0x3da8]", 0x2FFA48: "ldr x8, [x16, #0xf8]!",
        0x2FFA4C: "movk x16, #0x3a63, lsl #48", 0x2FFA50: "blraa x8, x16",
        0x2FFA54: "ldr x20, [x19, #0x3d98]", 0x2FFAC0: "braa x3, x16", 0x2D9264: "ldrb w8, [x23]",
        0x2D926C: "b.ne #0x2d9370", 0x2D92AC: "cmp w22, #5", 0x2D92B0: "b.ne #0x2d9370",
        0x2D92BC: "mov w22, #0xfad4", 0x2D92C0: "adrp x25, #0x97f000",
        0x2D92C8: "movk w22, #0x5e, lsl #16", 0x2D92CC: "add x25, x25, #0xba0",
        0x2D92D0: "mov w20, #0xb400", 0x2D92D8: "ldr w2, [x25, x24, lsl #2]",
        0x2D92F0: "blraa x8, x16", 0x2D92FC: "subs x20, x20, #1", 0x2D9300: "b.ne #0x2d92d4",
        0x2D9308: "mov w25, #0x35f4", 0x2D930C: "adrp x26, #0x9ac000",
        0x2D9310: "movk w25, #0x5d, lsl #16", 0x2D9314: "add x26, x26, #0xba0",
        0x2D9318: "mov w8, #0x51", 0x2D9338: "ldr w2, [x26, x8, lsl #2]", 0x2D934C: "blraa x8, x16",
        0x2D9364: "add w25, w25, #0x200", 0x2D9368: "cmp x24, #0x51", 0x2D936C: "b.ne #0x2d9318",
        0x2D9378: "ldrb w9, [x8, #0xe64]", 0x2D9380: "b.ne #0x2d9390",
        0x2D9388: "and w2, w8, #0x7fffff", 0x2D9390: "mov w2, #0x400000",
        0x2D939C: "add w8, w8, #0x5d1, lsl #12", 0x2D93A0: "add w1, w8, #0x20c",
        0x2D93A8: "str w2, [x9, w8, uxtw]", 0x2AC2CC: "stur w2, [x29, #-4]", 0x2AC2D4: "mov w3, #1",
        0x2AC2D8: "bl #0x1a3a7c", 0x2DB498: "ldrb w10, [x20, #0x39]",
        0x2DB4A4: "orr w8, w8, w10, lsl #3",
    })
    # The eligible update consumes this length and the current BRC buffer.
    verify(d, {
        0x2D94E0: "mov w10, #0x7f", 0x2D9870: "tbz w8, #2, #0x2d96b0",
        0x2D988C: "ldr x8, [x16, #0xf8]!", 0x2D9890: "movk x16, #0x3a63, lsl #48",
        0x2D9894: "blraa x8, x16", 0x2DB37C: "ldrb w8, [x0, #0x38]", 0x2DB384: "b.ne #0x2db518",
        0x2DB388: "ldrb w8, [x0, #0x3a]", 0x2DB394: "tbz w8, #0, #0x2db4d8",
        0x2DB398: "ldrb w8, [x20, #0x20]", 0x2DB39C: "tbz w8, #1, #0x2db518",
        0x2DB3A4: "ldr w8, [x22, #0xe94]", 0x2DB3B0: "ldr w23, [x22, #0xe90]",
        0x2DB3BC: "add w1, w21, #0x104", 0x2DB3CC: "bl #0x1a3a7c", 0x2DB3DC: "orr w1, w21, w8",
        0x2DB3EC: "bl #0x1a3a7c", 0x2DB42C: "mov w10, #0x7f", 0x2DB450: "cmp w8, w24, lsr #7",
        0x2DB454: "b.lo #0x2db534", 0x2DB490: "mov w1, #4", 0x2DB4B8: "movk w1, #0x5d, lsl #16",
        0x2DB4C4: "bl #0x1a3a7c", 0x2DAF38: "cmp w8, #0", 0x2DAF40: "cset w8, ne",
        0x2DAFCC: "mov x12, xzr", 0x2DB01C: "strh w15, [x13, x12, lsl #1]",
        0x2DB020: "add x12, x12, #1", 0x2DB024: "subs x14, x14, #1", 0x2DB028: "b.ne #0x2dafd8",
        0x2DB054: "ldr w8, [x9]", 0x2DB05C: "ldrb w8, [x9, #4]", 0x2DB064: "cset w8, ne",
        0x2D92F8: "add w22, w22, #4", 0x2D9394: "ldr w8, [x19, #0xc]", 0x2D9398: "ldr x9, [x19]",
        0x2D93A4: "and w8, w1, #0xfffffffc",
    })
    p = EVIDENCE / "2026-12-22-bcal" / "bcal-default-psf.json"
    old = json.loads(p.read_text())["optical_records"]
    assert old["psfa_planes_shape"] == [108, 168, 3]
    assert old["psfa_hole_points_per_plane"] == 54 and old["psfm_zero_zones_at_notch"] == 6
    assert old["psfm_halfwords_per_zone"] == 648 and old["psfm_bytes_per_zone"] == 1296
    assert old["psfm_shared_table_elements_each"] == 81**2
    assert not old["psfa_tail_flag0"] and old["psfa_tail_scalar_enabled"]
    assert not old["psfa_tail_scalar_matches_default"]


def compare_rows(records, widths):
    # Byte mismatches have no dependence on guessed signedness or units.
    def difference(a, k):
        return np.count_nonzero(a[k:] != a[:-k]) / a[k:].size
    candidates = {k: difference(records, k) for k in range(1, 385)}
    rank = sorted(candidates, key=candidates.get)
    distant = [k for k in rank if k >= 16]
    parts = np.array_split(records, 4)
    assert min(distant, key=candidates.get) == widths[1]
    partial = [min(distant, key=lambda k: difference(x, k)) for x in parts]
    assert partial == [widths[1]] * 4
    return {"all_lags_best": rank[0], "lags_16_to_384_best": distant[0],
            "quarters_16_to_384_best": partial,
            "mismatch_percent": {k: round(candidates[k]*100, 4) for k in widths}}


def main():
    ib = dcp_file("*/boot/*/usr/standalone/firmware/iBoot.img4", expected_size=3108104, macho=False)
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert sha256(ib).hexdigest() == IBOOT_DIGEST and sha256(raw).hexdigest() == DIGEST
    d = raw[4096:]
    first_resource(ib, d)
    stride = geometry(d)
    panel_fields(d)
    rows = np.frombuffer(d[PSF:PSF+0x334000], dtype="u1").reshape(-1, stride)
    assert len(rows) == 2560 and not np.any(rows[:, 1296:]) and np.all(rows[:, :1296].any(axis=1))
    assert PAIR + 0xB400 * 4 == SHARED
    pairs = np.frombuffer(d[PAIR:SHARED], dtype="<u4").reshape(-1, 2)
    assert len(pairs) == 23040 and np.all(pairs & 0x7FFFFF)
    print(json.dumps({"static_only": True, "resource_6_observed": False,
                      "embedded_zone_slots": len(rows), "candidate_active_slots": 36 * 56,
                      "zone_bytes": compare_rows(rows[:, :1296], (56, 64)),
                      "pair_bytes": compare_rows(pairs.view("u1"), (168, 192))}, indent=2))


if __name__ == "__main__":
    main()
