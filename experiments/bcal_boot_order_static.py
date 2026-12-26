"""Pinned J604 iBoot and DCP. Static ordering of ADCL, timing and BLM.

Only reads staged files and computes control flow. No hardware, calibration
data, logging, display settings, firmware execution or simulation.
"""
import hashlib
import json
import struct

from bcal_direction import dcp_file
from lec_axis_consumer_static import DCP_PARTS, slot
from pza_axis_slots_static import reachable
from pza_timing_override import MAIN, SECONDARY, code, verify, word
from pza_write_window_static import DIGEST

IBOOT_DIGEST = "f65c3531c4ebd077727b7fd64da6044c41eff2e55f4b4b69d46d58492dffbeac"
SERVICE = 0x8A2E00
DISPLAY = 0x8A21E0
BLM = 0x87B408


def cfg(blob, start, limit):
    """Intraprocedural only. BL may return, B to outside a function exits."""
    rows = code(blob, start, limit)
    edges = {}
    for pc, (op, args) in rows.items():
        if op in {"brk", "retab", "ret", "braa", "braaz", "br"}:
            out = set()
        elif op == "b" or op.startswith("b.") or op in {"cbz", "cbnz", "tbz", "tbnz"}:
            out = {int(args.split("#")[-1], 0)}
            if op != "b":
                out.add(pc + 4)
        else:
            assert not op.startswith(("br", "ret", "eret", "udf")), (hex(pc), op)
            out = {pc + 4}
        edges[pc] = {q for q in out if q in rows}
    return edges


def mandatory(edges, start, end, *sites):
    assert reachable(edges, start, end), (hex(start), hex(end))
    for pc in sites:
        assert not reachable(edges, start, end, omit=pc), (hex(pc), hex(end))


def calls(blob, parts, destinations, tags=()):
    """References via B/BL and MOVK Xd, #discriminator, LSL #48."""
    branches = {dst: [] for dst in destinations}
    uses = {tag: [] for tag in tags}
    for lo, hi in parts:
        for i, (v,) in enumerate(struct.iter_unpack("<I", blob[lo:hi])):
            pc = lo + 4 * i
            if v & 0x7C000000 == 0x14000000:
                dst = pc + 4 * (((v & 0x3FFFFFF) ^ 0x2000000) - 0x2000000)
                if dst in branches:
                    branches[dst].append(pc)
            if v & 0xFFE00000 == 0xF2E00000 and (tag := v >> 5 & 0xFFFF) in uses:
                uses[tag].append(pc)
    return branches, uses


def profiles(ib):
    # The descriptor and template constructors compact their lists in parallel.
    # The special initial condition tests 0xb, outside the 0xe..0x17 switch.
    verify(ib, {
        0x43B74: "mov w0, #1", 0x43B78: "sub w16, w8, #0xe",
        0x43B7C: "cmp w16, #9", 0x43B80: "b.hi #0x43c24", 0x43C24: "ret",
        0xC6748: "adrp x19, #0x2ef000", 0xC674C: "add x19, x19, #0x2a",
        0xC6780: "cbz x22, #0xc67a8", 0xC6794: "ldrb w8, [x20, #0x6a1]",
        0xC6798: "add w0, w8, #0x11", 0xC67A8: "mov w0, #0xb",
        0xC67AC: "bl #0x43b70", 0xC67B0: "tbz w0, #0, #0xc684c",
        0xC67EC: "bl #0x12e190", 0xC681C: "mov w2, #0xd", 0xC6820: "bl #0x12e190",
        0xC6824: "ldr w8, [x23, #0x58]", 0xC6840: "str w8, [x9, #8]",
        0xC6848: "str w8, [x23, #0x58]", 0xC6850: "add x19, x19, #0xd",
        0xC68E0: "adrp x20, #0x2ee000", 0xC68E4: "add x20, x20, #0x28",
        0xC6918: "cbz x22, #0xc6940", 0xC692C: "ldrb w8, [x23, #0x6a1]",
        0xC6930: "add w0, w8, #0x11", 0xC6940: "mov w0, #0xb",
        0xC6944: "bl #0x43b70", 0xC6948: "tbz w0, #0, #0xc698c",
        0xC6950: "ldr w9, [x8], #8", 0xC6954: "umull x9, w9, w24",
        0xC6978: "mov w2, #0x550", 0xC697C: "bl #0x12e190",
        0xC6990: "add x20, x20, #0x550", 0x197A80: "bl #0xc68a8",
        0x196D68: "bl #0x197a74", 0x196D78: "bl #0xc6718",
        0x196DDC: "mov w9, #0", 0x196DF8: "mov w11, #0xd",
        0x196E28: "ldr w13, [x12]", 0x196E2C: "cmp w13, #1",
        0x196E34: "ldrb w13, [x12, #0xc]", 0x196E38: "cbnz w13, #0x196e44",
        0x196E4C: "str x12, [x13, #0x48]", 0x196E60: "str w9, [x13]",
        0x197814: "add x8, x23, #8", 0x197824: "ldr w9, [x0, #8]",
        0x197828: "bl #0x19bb5c", 0x19BB5C: "mov w10, #0x550",
        0x19BB60: "umull x9, w9, w10", 0x197834: "adds x9, x8, x9",
        0x197848: "ldr w8, [x9, #0x4c8]", 0x19784C: "cmp w8, #1",
        0x197850: "b.ne #0x197904",
    })
    assert word(ib, 0x2EF058) == 0 and (11 - 14) & 0xFFFFFFFF > 9
    ids = list(struct.iter_unpack("<IIIB", ib[0x2EF02A:0x2EF051]))
    assert ids == [(1, 1, 0, 1), (1, 2, 1, 0), (1, 2, 2, 0)]
    assert [x[2] for x in ids if x[0] == 1 and x[3]] == [0]
    modes = []
    for idx in range(3):
        p = 0x2EE028 + 0x550 * idx
        modes.append((word(ib, p + 0x4C8), ib[p + 0x540], ib[p + 0x54B], ib[p + 0x54C]))
    assert modes == [(0, 1, 1, 1), (0, 0, 0, 0), (0, 0, 0, 0)]
    # Test immediate references within the two display-related ranges only.
    uses = []
    for lo, hi in ((0xC6000, 0xC6A00), (0x195000, 0x19CD00)):
        for pc in range(lo, hi, 4):
            v = word(ib, pc)
            offset = (v >> 10) & 0xFFF
            if ((v & 0x3B000000 == 0x39000000 and offset << (v >> 30) == 0x4C8)
                    or (v & 0xFFC00000 == 0x91000000 and offset == 0x4C8)):
                uses.append(pc)
    assert uses == [0x197778, 0x1977D0, 0x197848]
    assert all(code(ib, pc, pc + 4)[pc][0] == "ldr" for pc in uses)
    return modes


def handoff(ib):
    callers, _ = calls(ib, [(0, 0x1D0000)], (0x197BC4, 0xFFEF0, 0x1006D0, 0x1008FC, 0x100220))
    assert callers == {
        0x197BC4: [0x197898, 0x198C3C], 0xFFEF0: [0x1978D0, 0x198C60],
        0x1006D0: [0x197988], 0x1008FC: [0x198D3C], 0x100220: [0x1001A8, 0x100780],
    }
    verify(ib, {
        0x197898: "bl #0x197bc4", 0x1978D0: "bl #0xffef0",
        0x19790C: "mov w4, #1", 0x197914: "bl #0x1000e0",
        0x197918: "tbz w0, #0, #0x197a44", 0x100100: "mov x23, x4",
        0x100144: "and w26, w23, #1", 0x10015C: "mov x8, #2",
        0x100160: "movk x8, #0x11, lsl #32", 0x100168: "strb w26, [sp, #0x90]",
        0x100188: "bl #0x1013a8", 0x10018C: "cbnz w0, #0x100210",
        0x100198: "strb w26, [x24, #0x22]", 0x1001A8: "bl #0x100220",
        0x197978: "adrp x16, #0x198000", 0x19797C: "add x16, x16, #0x53c",
        0x197984: "mov x4, x16", 0x197988: "bl #0x1006d0",
        0x100700: "mov x26, x4", 0x100730: "stp x26, x25, [x0, #0x28]",
        0x100740: "ldrb w8, [x0, #0x22]", 0x100744: "cmp w8, #1",
        0x100748: "b.ne #0x100784", 0x100780: "b #0x100220",
        0x1002A4: "ldr x8, [x0, #0x28]", 0x1002A8: "str x8, [sp, #0x90]",
        0x1002EC: "mov x8, #3", 0x100350: "bl #0x1271d4",
        0x10035C: "cmp w8, #3", 0x100364: "ldrb w8, [sp, #0xcc]",
        0x100374: "strb w9, [x10, #0x23]", 0x1003A4: "b.ne #0x1002e0",
        0x100660: "ldr x9, [sp, #0x90]", 0x10066C: "ldrb w4, [x8, #0x23]",
        0x10068C: "blraaz x9", 0x19856C: "mov x19, x4",
        0x198680: "cbz w19, #0x198714", 0x1013DC: "b #0x1271d4",
    })
    ddi = cfg(ib, 0x196D30, 0x197A74)
    mandatory(ddi, 0x196D30, 0x197988, 0x196E34, 0x196E4C, 0x197848, 0x197850, 0x197914)
    assert not reachable(ddi, 0x197898, 0x197988)
    assert not reachable(ddi, 0x197904, 0x197898)
    assert not reachable(ddi, 0x197850, 0x197988, skip=(0x197850, 0x197904))
    hpd = cfg(ib, 0x100220, 0x1006D0)
    mandatory(hpd, 0x100220, 0x10068C, 0x1002A4, 0x1002EC, 0x100350, 0x100374, 0x100660)
    return {hex(k): [hex(v) for v in vs] for k, vs in callers.items()}


def long_resources(ib):
    verify(ib, {
        0x1985F0: "bl #0x197a74", 0x198620: "ldr w9, [x24, #8]",
        0x198624: "bl #0x19bb5c", 0x198650: "add x0, sp, #0x230",
        0x198658: "mov w2, #0x550", 0x19865C: "bl #0x12e190",
        0x198A3C: "ldrb w8, [sp, #0x77b]", 0x198A54: "b.ne #0x198b58",
        0x198A6C: "bl #0x19bad4", 0x198A74: "bl #0x19be84",
        0x198A7C: "ldrb w8, [sp, #0x77c]", 0x198A88: "bl #0xc6090",
        0xC6160: "mov w0, #0x434c", 0xC6164: "movk w0, #0x4144, lsl #16",
        0xC616C: "bl #0x16952c", 0xC6180: "mov w0, #0x6667",
        0xC6184: "movk w0, #0x6443, lsl #16", 0xC618C: "bl #0x16952c",
        0x1985C4: "str wzr, [sp, #0x208]", 0x1985C8: "str xzr, [sp, #0x200]",
        0x198C18: "add x3, sp, #0xf0", 0x198C24: "add x6, sp, #0x200",
        0x198C3C: "bl #0x197bc4", 0x198C40: "ldr w8, [sp, #0x200]",
        0x198C44: "cbz w8, #0x198c68", 0x198C48: "ldr x4, [sp, #0xf0]",
        0x198C4C: "cbz x4, #0x198c68", 0x198C60: "bl #0xffef0",
        0x198C64: "tbz w0, #0, #0x1992d0", 0x198D3C: "bl #0x1008fc",
        0xFFFC4: "mov w8, #0x1f", 0x100028: "bl #0x1013a8",
        0x100988: "mov x8, #6", 0x100A28: "bl #0x1271d4",
        0x197C0C: "bl #0x197a74", 0x197C3C: "ldr w8, [x19, #8]",
        0x197C40: "mov w9, #0x550", 0x197C44: "umull x8, w8, w9",
        0x197C78: "add x0, sp, #0x120", 0x197C84: "bl #0x12e190",
        0x197C88: "adrp x8, #0x36c000", 0x197C8C: "ldrb w8, [x8, #0x661]",
        0x197C90: "tbnz w8, #0, #0x198438", 0x197D4C: "b.eq #0x198438",
        0x19824C: "ldrb w8, [sp, #0x660]", 0x19825C: "b.ne #0x198358",
        0x198280: "mov w0, #0x434c", 0x198284: "movk w0, #0x4144, lsl #16",
        0x198290: "bl #0x169af8", 0x198294: "tbz w0, #0, #0x198358",
        0x19831C: "bl #0x169974", 0x198328: "b.ne #0x19850c",
        0x19834C: "mov w3, #7", 0x198350: "bl #0x19b0f8",
        0x19B120: "str w3, [x0, #4]", 0x19B124: "stp x4, x5, [x0, #8]",
        0x1983F4: "adrp x19, #0x36c000", 0x198464: "adrp x19, #0x36c000",
        0x19842C: "str w8, [x22]", 0x198430: "mov w8, #1",
        0x198434: "strb w8, [x19, #0x661]", 0x19845C: "retab",
    })
    assert 0x77B - 0x230 == 0x54B and 0x660 - 0x120 == 0x540
    dhh = cfg(ib, 0x19853C, 0x1992FC)
    mandatory(dhh, 0x19853C, 0x198D3C, 0x198680, 0x198A3C, 0x198C3C, 0x198C44, 0x198C68)
    mandatory(dhh, 0x19853C, 0x198C60, 0x198C3C, 0x198C44, 0x198C4C)
    assert reachable(dhh, 0x198C68, 0x198D3C) and not reachable(dhh, 0x198D3C, 0x198C60)
    assert reachable(dhh, 0x19853C, 0x198D3C, omit=0x198C60)
    resources = cfg(ib, 0x197BC4, 0x19853C)
    mandatory(resources, 0x197BC4, 0x198350, 0x197C90, 0x19824C, 0x198290, 0x19831C)
    mandatory(resources, 0x197BC4, 0x198434, 0x197C90, 0x197D4C, 0x19824C)
    # A list can be marked prepared even if querying ADCL length returned false.
    assert reachable(resources, 0x198358, 0x198434, omit=0x198350)
    assert reachable(resources, 0x198350, 0x198434)
    assert not reachable(resources, 0x198438, 0x198350)


def dispatch(d):
    verify(d, {
        0x3392C4: "ldrsw x16, [x17, x16, lsl #2]", 0x3392C8: "adr x17, #0x3392c8",
        0x3392F0: "ldrsw x16, [x17, x16, lsl #2]", 0x3392F4: "adr x17, #0x3392f4",
        0x339648: "bl #0x339e1c", 0x3397B4: "bl #0x339ffc",
        0x339674: "bl #0x339a8c", 0x339414: "bl #0x33a458",
        0x33A154: "bl #0x1b01e4", 0x33A194: "ands w8, w8, #0xfffffffd",
        0x33A198: "cset w9, eq", 0x33A19C: "strb w9, [x20, #8]",
        0x339BFC: "bl #0x1af090", 0x1AF1B0: "bl #0x1af224",
        0x1AFA34: "cbz x0, #0x1afd9c", 0x1AFA80: "ldr x9, [x16, #0x50]!",
        0x1AFA84: "movk x16, #0x1274, lsl #48", 0x1AFA88: "blraa x9, x16",
        0x1AFAD0: "b #0x1afe90", 0x1AFDE4: "b #0x1afe90",
        0x28A194: "ldr x0, [x0, #0x8c8]", 0x28A198: "ldr x16, [x0, #0x10]!",
        0x28A1A8: "mov x17, #0x608", 0x28A1B4: "movk x16, #0x7ed1, lsl #48",
        0x28A1B8: "braa x4, x16", 0x2FF880: "sub x0, x0, #0x10",
        0x2FF884: "b #0x2ff888", 0x2FF8B0: "b.ne #0x2ff8e8",
        0x2FF8E8: "ldr x8, [x0, #0x158]", 0x2FF8F0: "cbz x8, #0x2ff9d4",
        0x2FF98C: "bl #0x1c4484", 0x2FF9D0: "strb w20, [x22]",
        0x2FF9FC: "tbnz w0, #0, #0x2ffac4", 0x2FFAC0: "braa x3, x16",
        0x2C81E8: "bl #0x2c8214",
    })
    commands = {}
    for op in (2, 3, 31, 6):
        pc = 0x3392C8 + struct.unpack_from("<i", d, 0x33981C + 4 * op)[0]
        if pc == 0x3392D4:
            pc = 0x3392F4 + struct.unpack_from("<i", d, 0x3398A0 + 4 * op)[0]
        commands[op] = pc
    assert commands == {2: 0x339628, 3: 0x3397A8, 31: 0x339650, 6: 0x3393F4}
    assert d.startswith(b"dcp_display_hpd\0", 0x825ACA)
    slot(d, SERVICE, 0x50, 0x28A194, 0x1274)
    slot(d, SECONDARY, 0x608, 0x2FF880, 0x7ED1)
    slot(d, BLM, 0x120, 0x2C81D0, 0x714C)
    edges = cfg(d, 0x2FF888, 0x2FFAD8)
    mandatory(edges, 0x2FF8F4, 0x2FFAC0, 0x2FF98C, 0x2FF9D0, 0x2FF9F8)
    assert reachable(edges, 0x2FF9D4, 0x2FFAC0, omit=0x2FF98C)
    return {k: hex(v) for k, v in commands.items()}


def start_iboot(d):
    """Display controller state and BLM active are independent fields."""
    # Follow the command gate's owner. The gated call's x0 is the saved
    # parent, not the gate itself or a second display. Check the subobject's
    # offset-to-top and the owner store/load on both power paths.
    assert struct.unpack_from("<q", d, SERVICE - 16)[0] == -0x5A68
    slot(d, DISPLAY, 0x10, 0x1ED400, 0x16A2)
    verify(d, {
        0x28E688: "bl #0x1ed400", 0x1ED428: "mov x19, x0",
        0x1ED644: "mov x0, x19", 0x1ED650: "bl #0x27d7c0",
        0x1ED658: "str x0, [x19, #0x2768]", 0x27D7D0: "mov x19, x0",
        0x27D814: "mov x1, x19", 0x27D818: "mov x20, x0",
        0x27D81C: "bl #0x1d35c4", 0x27D824: "mov x0, x20",
        0x1D35E0: "mov x20, x0", 0x1D35F4: "mov x21, x1",
        0x1D3614: "str x21, [x20, #0x18]", 0x28179C: "mov x19, x0",
        0x2819D4: "ldr x8, [x19, #0x2768]", 0x2819E0: "ldp x9, x21, [x8, #0x10]",
        0x281A20: "mov x0, x21", 0x1EDD60: "ldr x8, [x25, #0x2768]",
        0x1EDD6C: "ldp x9, x22, [x8, #0x10]", 0x1EDDB8: "mov x0, x22",
    })
    for off, target, tag in ((0xF0, 0x281760, 0x62D5), (0x160, 0x281314, 0x15E7),
                             (0x98, 0x289FFC, 0xFF46), (0x88, 0x28A04C, 0x6CCB)):
        slot(d, SERVICE, off, target, tag)
    verify(d, {
        0x339F80: "bl #0x1b00ac", 0x1B00C0: "ldrb w8, [x1, #0xb00]",
        0x1B00C4: "ldr x19, [x1, #0x18]", 0x1B00D0: "b.eq #0x1b0100",
        0x1B00EC: "ldr x8, [x16, #0xf0]!", 0x1B00F4: "blraa x8, x16",
        0x1B00F8: "strb w0, [x21, #0xb00]", 0x1B00FC: "cbz w0, #0x1b01cc",
        0x281760: "mov x8, #-0x5a68", 0x281768: "b #0x28176c",
        0x281A3C: "bl #0x283144", 0x281A74: "cbz w21, #0x281ab8",
        0x281A98: "mov w0, wzr", 0x282BD8: "mov w0, #1",
        0x1B0114: "mov x17, #0x160", 0x1B0124: "cset w22, ne",
        0x1B012C: "blraa x8, x16", 0x1B0130: "cmp w22, w0",
        0x1B0134: "b.eq #0x1b01c4", 0x1B01C4: "mov w0, wzr",
        0x281314: "mov x8, #-0x1334", 0x281318: "add x8, x0, x8",
        0x28131C: "ldr w8, [x8]", 0x281324: "cset w0, ne",
        0x283170: "mov w9, #0x6b80", 0x28317C: "add x24, x0, x9",
        0x28318C: "mov w8, #0x472c", 0x283190: "add x23, x0, x8",
        0x283220: "movi v0.4s, #1", 0x283228: "mov w21, #1",
        0x283230: "strb w21, [x24, #0x1a]", 0x283234: "str q0, [x23]",
        0x283918: "blraa x8, x16", 0x283940: "blraa x8, x16",
        0x283D80: "stp xzr, xzr, [x23]", 0x283DDC: "mov w0, #0xa",
        0x283DE0: "movk w0, #0x8000, lsl #16", 0x283E18: "retab",
        0x283F14: "mov w8, #0x6090", 0x283F1C: "mov w1, #0x70",
        0x283F20: "bl #0x57c0", 0x283F3C: "bl #0x2a3740",
        0x283F44: "str x0, [x19, #0x6120]", 0x284194: "cbz w0, #0x283de4",
        0x2841C4: "mov w0, wzr", 0x2841C8: "b #0x283de4",
    })
    assert 0x5A68 - 0x1334 == 0x472C + 2 * 4 == 0x4734
    assert 0x6B80 + 0x1A == 0x6B9A
    assert d.startswith(b"bool UnifiedPipeline::start_hardware_iboot_gated()", 0x838663)
    assert b"DRIVER DIDN'T LOAD" in d[0x838596:0x8385CF]
    assert d.startswith(b"hard_power_state %d fTimingsUpdatePowerState %d "
                        b"fControllerPowerState %d fSoftPowerState %d ", 0x83889E)
    init = cfg(d, 0x283144, 0x2842F8)
    # Only the following two edges lead to the shared epilogue with status zero.
    assert {p for p, out in init.items() if 0x283DE4 in out} == {0x283DE0, 0x284194, 0x2841C8}
    for site in (0x284194, 0x2841C8):
        mandatory(init, 0x283144, site, 0x283230, 0x283234, 0x283918, 0x283940, 0x283F20)
        assert not reachable(init, 0x283D80, site)
    outer = cfg(d, 0x28176C, 0x282C34)
    # The runtime-property switch is inside this function. Include even
    # those entries that the caller may have preselected by a separate test.
    verify(d, {
        0x281BA8: "cmp w8, #0x143", 0x281BC4: "add x17, x17, #0xc34",
        0x281BCC: "adr x17, #0x281bcc", 0x281BD4: "br x16",
        0x281C5C: "bl #0x19fc0", 0x281C94: "blraa x8, x16",
    })
    outer[0x281BD4] = {0x281BCC + rel for (rel,) in struct.iter_unpack(
        "<i", d[0x282C34:0x282C34 + 0x144 * 4])}
    assert outer[0x281BD4] <= outer.keys() and len(outer[0x281BD4]) == 324
    mandatory(outer, 0x28176C, 0x282BD8, 0x281A3C)
    mandatory(outer, 0x28176C, 0x281C94, 0x281A3C, 0x281C5C)
    # Conditions in the callee cannot turn the same-state edge into a power call.
    op2 = cfg(d, 0x1B00AC, 0x1B01E4)
    mandatory(op2, 0x1B00AC, 0x1B012C, 0x1B00D0)
    assert not reachable(op2, 0x1B01C4, 0x1B01C0)
    assert not reachable(op2, 0x1B0134, 0x1B01C0, skip=(0x1B0134, 0x1B0138))


def cold_blm(d):
    """The ordinary BLM instance occupies zero-based module slot 22."""
    slot(d, MAIN, 0x38, 0x31ED78, 0x24BF)
    slot(d, MAIN, 0x30, 0x332D4C, 0xC1AA)
    slot(d, BLM, 0x10, 0x2D8468, 0x5B9F)
    slot(d, BLM, 0x48, 0x2CEFBC, 0x1151)
    slot(d, BLM, 0x40, 0x2CF178, 0x4E2C)
    verify(d, {
        0x283910: "ldr x8, [x16, #0x38]!", 0x283914: "movk x16, #0x24bf, lsl #48",
        0x283938: "ldr x8, [x16, #0x30]!", 0x28393C: "movk x16, #0xc1aa, lsl #48",
        0x3201B8: "mov w8, #0x3ce8", 0x3201BC: "add x8, x19, x8",
        0x3201F0: "stp x20, x8, [sp, #0x40]", 0x32087C: "tbnz w8, #0, #0x321318",
        0x32102C: "adrp x16, #0x87b000", 0x321030: "add x16, x16, #0x3f8",
        0x321034: "add x16, x16, #0x10", 0x321048: "stp x16, xzr, [x0]",
        0x3210EC: "str x0, [x19, #0x3d98]", 0x3233E8: "ldr x26, [sp, #0x48]",
        0x3238B4: "ldr x0, [x26, x20, lsl #3]", 0x3238B8: "cbz x0, #0x323908",
        0x3238D0: "ldr x8, [x16, #0x10]!", 0x3238D8: "blraa x8, x16",
        0x32390C: "cmp x20, #0x29", 0x3239C0: "str x0, [x19, #0x158]",
        0x2D8494: "strb wzr, [x0, #0xc0]", 0x2D856C: "add x0, x19, #0xc4",
        0x2D8570: "mov w1, #0x110", 0x2D8574: "bl #0x57c0",
        0x333174: "mov w8, #0x3ce8", 0x33317C: "add x26, x19, x8",
        0x333184: "ldr x0, [x26, x25, lsl #3]", 0x3331A0: "ldr x8, [x16, #0x48]!",
        0x3331A8: "blraa x8, x16", 0x3331B4: "cmp x25, #0x29",
        0x2CF020: "strb wzr, [x19, #0xc0]", 0x333234: "ldrb w8, [x19, #0x268]",
        0x33323C: "and w25, w8, w0", 0x333240: "ldr x0, [x26, x27, lsl #3]",
        0x333250: "and w2, w25, #1", 0x333260: "ldr x8, [x16, #0x40]!",
        0x333268: "blraa x8, x16", 0x333274: "cmp x27, #0x29",
        0x2CF1A0: "bl #0x2c68c0", 0x2CF1A8: "tbnz w21, #0, #0x2cf3ec",
        0x2CF3B8: "bl #0x2c8214", 0x2C8294: "ldrb w8, [x0, #0x1d0]",
        0x2C8304: "ldrb w8, [x20, #0x1d0]", 0x2C8310: "cbnz w8, #0x2c8358",
        0x2C8318: "mov w10, #0x3624", 0x2C832C: "str w10, [x8, w9, uxtw]",
        0x2D7C5C: "ldrb w9, [x0, #0xc0]", 0x2D7C68: "strb wzr, [x0, #0x1d0]",
        0x2D7C6C: "tbnz w9, #0, #0x2d7f28", 0x2D8120: "strb w10, [x9, #0x1d0]",
    })
    assert 0x3D98 == 0x3CE8 + 8 * 22 and 22 < 0x29
    assert 0xC4 <= 0x1D0 < 0xC4 + 0x110
    # A null module slot skips the method. Reachability does not assume an
    # object exists on every product. Verify where the allocated path joins.
    setup = cfg(d, 0x31ED78, 0x32684C)
    mandatory(setup, 0x3210EC, 0x3239C0, 0x3238B4)
    assert reachable(setup, 0x3210EC, 0x3238D8)
    assert not reachable(setup, 0x3239C0, 0x3238D8)
    power = cfg(d, 0x332D4C, 0x333640)
    mandatory(power, 0x332D4C, 0x333268, 0x333184, 0x333230, 0x333240)
    assert reachable(power, 0x3331A8, 0x333268)


def power_requests(d):
    """If a state change is needed, compare the two requests to +0x818."""
    slot(d, DISPLAY, 0x818, 0x28F218, 0x2A95)
    slot(d, MAIN, 0x878, 0x261A0C, 0x3012)
    slot(d, SECONDARY, 0x4B0, 0x25D680, 0x28AF)
    verify(d, {
        0x1B0168: "cmp w0, #4", 0x1B017C: "ldr x8, [x16, #0x88]!",
        0x28A060: "mov w1, #0xe3", 0x1B0190: "mov x2, xzr",
        0x1B01A4: "ldr x3, [x16, #0x98]!", 0x1B01A8: "cset w1, ne",
        0x1B01BC: "movk x16, #0xff46, lsl #48", 0x1B01C0: "braa x3, x16",
        0x289FFC: "mov x8, #-0x5a68", 0x28A018: "cset w2, ne",
        0x28A01C: "b #0x1edd0c", 0x1EDDD4: "bl #0x1ece4c",
        0x1ECE9C: "str w8, [sp, #0xc]", 0x1ECEA0: "str w8, [sp, #0x14]",
        0x1ECEA4: "mov w8, #0x101", 0x1ECEA8: "strh w8, [sp, #0x1c]",
        0x1ECEE4: "cbz w22, #0x1ecef4", 0x1ECEEC: "str wzr, [sp, #0xc]",
        0x1ECEF8: "str wzr, [sp, #0x14]", 0x1ECF00: "str w21, [x9]",
        0x1ECF0C: "mov x17, #0x818", 0x1ECF1C: "add x1, sp, #0xc",
        0x1ECF20: "movk x16, #0x2a95, lsl #48", 0x1ECF24: "blraa x8, x16",
        0x27F63C: "str w8, [sp, #0xc]", 0x27F640: "str w8, [sp, #0x14]",
        0x27F644: "mov w8, #0x100", 0x27F648: "strh w8, [sp, #0x1c]",
        0x27F654: "ldr x9, [x16, #0x818]", 0x27F664: "add x1, sp, #0xc",
        0x27F66C: "movk x17, #0x2a95, lsl #48", 0x27F670: "blraa x9, x17",
        0x28F240: "mov w8, #0x6b99", 0x28F244: "add x23, x0, x8",
        0x28F290: "str x23, [sp, #0x48]", 0x28F294: "mov w9, #0x430c",
        0x28F29C: "add x28, x19, x9", 0x28F310: "ldrb w8, [x21, #0x10]",
        0x28F31C: "str w8, [sp, #0x54]", 0x28F3CC: "str x28, [sp, #0x58]",
        0x28F86C: "ldr x27, [sp, #0x58]", 0x28F870: "ldr w8, [sp, #0x54]",
        0x28F87C: "eor w20, w8, #1", 0x28F8A4: "cbnz w8, #0x28f8c0",
        0x28F8BC: "str w8, [x27, #0x420]", 0x28F8CC: "cbz w8, #0x28f8d8",
        0x28F908: "tbnz w20, #0, #0x28f938", 0x28F910: "b #0x2912dc",
        0x28F918: "str w24, [x27, #0x424]", 0x28F9A8: "ldr x28, [sp, #0x48]",
        0x28F9AC: "cbz w0, #0x28f9f0", 0x261A0C: "mov w0, wzr",
        0x28FAE4: "ldr w9, [x27, #0x428]", 0x28FAE8: "ldrb w10, [x28, #1]",
        0x28FB10: "stp x9, x8, [sp, #0x10]", 0x28FB14: "stp x23, x10, [sp]",
        0x28FB18: "str x22, [sp, #0x20]", 0x290004: "ldr x27, [sp, #0x58]",
        0x29000C: "b.eq #0x29040c", 0x290084: "mov w20, #1",
        0x2900C4: "str w20, [x27, #0x428]", 0x2902F4: "blraa x8, x16",
        0x290314: "blraa x8, x16", 0x290318: "cbz w0, #0x29037c",
        0x290330: "mov x17, #0x4b0", 0x290344: "tbnz w0, #0, #0x29037c",
        0x25D680: "mov w0, wzr", 0x25D684: "ret",
        0x29034C: "mov w1, #1", 0x290350: "bl #0x27f8e8",
        0x290660: "str wzr, [x27, #0x428]",
    })
    assert 0x430C + 0x428 == 0x4734 and 0x1C - 0xC == 0x10
    assert d.startswith(b"AOTEnable\0", word(d, 0x870510 + 8 * 0xE3))
    assert d.startswith(b"ADCLLoadAll\0", word(d, 0x870510 + 8 * 0x12D))


def mode_request(d):
    slot(d, SERVICE, 0x1A0, 0x27D878, 0x42B2)
    slot(d, SERVICE, 0x170, 0x27DAA4, 0x4C4F)
    slot(d, SERVICE, 0x168, 0x27F490, 0xA1E4)
    slot(d, MAIN, 0x4D0, 0x316294, 0x280F)
    slot(d, SECONDARY, 0x3C8, 0x300A74, 0xCFBB)
    slot(d, BLM, 0x108, 0x2CA6A4, 0x79AA)
    for table, active, set_mode in ((0x8787F8, 0x2A9084, 0x2A7258),
                                    (0x878BA8, 0x2A9E34, 0x2A9DC8),
                                    (0x878E30, 0x2AA398, 0x2AA0D4)):
        slot(d, table, 0x58, active, 0x52FE)
        slot(d, table, 0x170, set_mode, 0x745E)
    verify(d, {
        0x33A5C4: "bl #0x1b0c64", 0x1B0CCC: "blraa x8, x16",
        0x27D878: "ldr x0, [x0, #0x6b8]", 0x1B0F80: "ldr x8, [x16, #0x58]!",
        0x1B0FE4: "b.eq #0x1b1150", 0x1B1118: "movk x17, #0x745e, lsl #48",
        0x1B111C: "blraa x9, x17", 0x1B114C: "cbz w19, #0x1b11a4",
        0x1B1170: "movk x16, #0x4c4f, lsl #48", 0x1B1174: "blraa x8, x16",
        0x1B118C: "mov w1, wzr", 0x1B1198: "movk x17, #0xa1e4, lsl #48",
        0x1B119C: "blraa x9, x17", 0x27F49C: "mov x8, #-0x5a68",
        0x27F4A4: "bl #0x27f4b4", 0x27F4D4: "mov w8, #0x5b0c",
        0x27F4E0: "tbnz w1, #0, #0x27f4f0", 0x27F4E4: "add x8, x22, #0x5d8",
        0x27F4EC: "cbnz w8, #0x27f734", 0x27F4F0: "ldr x0, [x19, #0x6120]",
        0x27F504: "ldr x8, [x16, #0x58]!", 0x27F510: "cbz w0, #0x27f674",
        0x27F518: "mov w9, #0x472c", 0x27F530: "mov w8, #0x6b9a",
        0x27F540: "ldr w8, [x20, #8]", 0x27F544: "cbz w8, #0x27f5ec",
        0x27F5C0: "mov w1, #1", 0x27F5C4: "bl #0x27f8e8",
        0x2A9104: "bl #0x2a9168", 0x2A916C: "ldr x0, [x0, #0x188]",
        0x2A9170: "cbz x0, #0x2a91d8", 0x2A9184: "ldr x9, [x8, #0x198]",
        0x2A918C: "cbz x9, #0x2a91c4", 0x2A9190: "ldr x8, [x8, #0x190]",
        0x2A9194: "cbz x8, #0x2a91c4", 0x2A91AC: "mov x17, #0x358",
        0x2A91BC: "blraa x8, x16", 0x2A91C4: "mov w0, wzr",
        0x2A91C8: "strb w0, [x19]", 0x2A75FC: "stp x23, x21, [x19, #0x190]",
        0x2A4A04: "str x26, [x19, #0x198]", 0x2A4A0C: "str x25, [x19, #0x190]",
        0x27F908: "mov w20, w1", 0x27FAD4: "mov w2, w20",
        0x27FAE8: "mov x17, #0x4d0", 0x27FAF8: "blraa x8, x16",
        0x3162D8: "mov w21, w2", 0x3164A8: "mov w2, w21", 0x3164AC: "bl #0x2629d0",
        0x2629F4: "mov w21, w2", 0x262D94: "cbz w21, #0x262de4",
        0x262DA4: "mov x17, #0x3c8", 0x262DB4: "blraa x8, x16",
        0x300A88: "ldr x0, [x0, #0x3d88]", 0x300A90: "bl #0x2c68c0",
        0x262DC0: "mov w2, #1", 0x262DD0: "mov x17, #0x108",
        0x262DE0: "blraa x8, x16", 0x2CA7C8: "ldrb w8, [x19, #0xc0]",
        0x2CA880: "mov w2, #1", 0x2CA884: "bl #0x2cb150",
        0x2CB180: "mov w19, w2", 0x2CB28C: "bl #0x2cb678",
        0x2CB320: "blraa x8, x16", 0x2CB328: "strb w19, [x20, #0xc0]",
    })
    assert 0x6090 <= 0x5B0C + 0x5D8 == 0x60E4 < 0x6090 + 0x70
    assert 0x5A68 + 0x6B8 == 0x6120 and 0x10 + 0x3D88 == 0x3D98
    request = cfg(d, 0x1B0C64, 0x1B1590)
    mandatory(request, 0x1B0C64, 0x1B119C, 0x1B0CCC, 0x1B1174)
    assert reachable(request, 0x1B0FE4, 0x1B119C, omit=0x1B111C)
    timings = cfg(d, 0x27F4B4, 0x27F754)
    mandatory(timings, 0x27F4B4, 0x27F5C4, 0x27F50C, 0x27F540, 0x27F544)
    assert not reachable(timings, 0x27F4E4, 0x27F5C4, omit=0x27F4EC)
    assert reachable(timings, 0x27F5EC, 0x27F670)
    assert not reachable(timings, 0x27F5EC, 0x27F5C4)
    direct, tags = calls(d, DCP_PARTS, (0x27F8E8, 0x2CB150), (0x79AA, 0x280F, 0x24BF, 0xC1AA))
    assert direct == {0x27F8E8: [0x27F5C4, 0x290350, 0x290B90, 0x2916B0],
                      0x2CB150: [0x2CA760, 0x2CA884]}
    assert tags == {0x79AA: [0x262D1C, 0x262DDC, 0x31BE18, 0x31ED30],
                    0x280F: [0x278714, 0x27FAF4], 0x24BF: [0x283914],
                    0xC1AA: [0x28393C, 0x2902F0]}
    for pc in (0x262D00, 0x31BDFC, 0x31ED14):
        verify(d, {pc: "mov w2, wzr"})
    return [hex(p) for p in direct[0x27F8E8]]


def main():
    if not __debug__:
        raise RuntimeError("Use ordinary Python with assertions enabled.")
    ib = dcp_file("*/boot/*/usr/standalone/firmware/iBoot.img4",
                  expected_size=3108104, macho=False)
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(ib).hexdigest() == IBOOT_DIGEST
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    d = raw[4096:]
    modes = profiles(ib)
    ib_calls = handoff(ib)
    long_resources(ib)
    cmds = dispatch(d)
    start_iboot(d)
    cold_blm(d)
    power_requests(d)
    timing_calls = mode_request(d)
    print(json.dumps({
        "static_only": True, "iboot_sha256": IBOOT_DIGEST, "dcp_sha256": DIGEST,
        "template_4c8_540_54b_54c": modes, "direct_iboot_sites": ib_calls,
        "dcp_dispatch": cmds, "blm_index": 22,
        "controller_initial_word": 1, "blm_initial_active": 0, "blm_initial_valid": 0,
        "timing_calls_including_off": timing_calls,
        "check": "PASS",
    }, indent=2))


if __name__ == "__main__":
    main()
