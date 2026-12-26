"""Trace three nested J604 software lifetimes on the staged DCP only.

No register accesses, driver requests, simulation or service state changes.
Addresses refer to the unwrapped 26D5036l image after its 4096-byte header.
"""
from hashlib import sha256
import json
import struct

from bcal_boot_order_static import (
    BLM, DCP_PARTS, DIGEST, DISPLAY, MAIN, SECONDARY, SERVICE,
    calls, cfg, mandatory, reachable, slot,
)
from bcal_direction import dcp_file
from bcal_registration_static import code_refs
from pza_timing_override import code, verify, word


def startup(d):
    # Separate the display, the pipeline, and the per-display record.
    assert (DISPLAY, SERVICE) == (0x8A21E0, 0x8A2000 + 0x1D0 + 0xC30)
    assert (MAIN, SECONDARY) == (0x87F1A0 + 0x10, 0x87F1A0 + 0x13A0)
    for table, off, fn, tag in (
        (DISPLAY, 0x890, 0x28E668, 0xD9CD),
        (SERVICE, 0xF0, 0x281760, 0x62D5),
        (MAIN, 0x28, 0x333640, 0xC3AF),
        (MAIN, 0x30, 0x332D4C, 0xC1AA),
        (MAIN, 0x38, 0x31ED78, 0x24BF),
        (BLM, 0x10, 0x2D8468, 0x5B9F),
        (BLM, 8, 0x2D8D64, 0x46AB),
    ):
        slot(d, table, off, fn, tag)
    targets = (0x28E668, 0x281760, 0x333640, 0x31ED78, 0x332D4C, 0x2D8468)
    branches, refs = calls(d, DCP_PARTS, targets,
                           (0xD9CD, 0x62D5, 0xC3AF, 0x24BF, 0xC1AA))
    assert not any(branches.values()) and not any(code_refs(d, list(targets)).values())
    assert refs == {0xD9CD: [0x337038], 0x62D5: [0x1B00F0], 0xC3AF: [0x28ED70],
                    0x24BF: [0x283914], 0xC1AA: [0x28393C, 0x2902F0]}
    verify(d, {
        0x336F08: "mov x22, x0", 0x336F38: "adrp x8, #0x8a2000", 0x336F3C: "add x8, x8, #0x1e0",
        0x336F48: "mov w11, #0x5a68", 0x336F54: "str x17, [x22]", 0x336F80: "adrp x16, #0x8a2000",
        0x336F84: "add x16, x16, #0x1d0", 0x336F88: "add x16, x16, #0xc30",
        0x336F9C: "str x16, [x22, #0x5a68]", 0x337004: "str x22, [x19, #0x90]",
        0x337010: "ldr x0, [x19, #0x90]", 0x33702C: "ldr x8, [x16, #0x890]",
        0x337038: "movk x17, #0xd9cd, lsl #48", 0x33703C: "blraa x8, x17",
        0x337040: "tbz w0, #0, #0x3372b4", 0x33704C: "strb w8, [x19, #0x51]",
        0x33705C: "stp xzr, xzr, [x0]", 0x337060: "str xzr, [x0, #0x10]",
        0x337064: "str x0, [x19, #0xa8]", 0x337068: "mov w0, #0x1620", 0x33706C: "bl #0x2ae54",
        0x337074: "str x0, [x22]", 0x337090: "ldr x24, [x19, #0xa8]",
        0x337094: "ldr w8, [x24, #0x10]", 0x337098: "cmp w8, #2", 0x33709C: "b.hi #0x3371d4",
        0x3370A0: "ldr x26, [x19, #0x90]", 0x3370A4: "movi v0.2s, #1", 0x3370A8: "mov w9, #0x5a68",
        0x3370AC: "mov w25, #0xb10", 0x3370B0: "add x22, x26, x9", 0x3370B8: "umull x8, w8, w25",
        0x3370C0: "csel x23, xzr, x22, eq", 0x3370C4: "add x10, x9, x8", 0x3370CC: "str d0, [x10]",
        0x3370D0: "str wzr, [x10, #8]", 0x3370D4: "strb w8, [x10, #0xc]", 0x337104: "ldr x9, [x24]",
        0x337108: "umull x8, w8, w25", 0x33710C: "add x10, x9, x8",
        0x337114: "str x23, [x10, #0x18]", 0x337144: "add x10, x9, x8",
        0x33714C: "str x0, [x10, #0x10]", 0x337194: "ldr w8, [x24, #0x10]",
        0x3371A0: "umull x8, w8, w25", 0x3371A4: "mov w2, #0x2a0", 0x3371AC: "add x0, x10, #0x860",
        0x3371B0: "bl #0x583c", 0x3371B4: "ldr w8, [x24, #0x10]", 0x3371BC: "umull x10, w8, w25",
        0x3371C4: "add x11, x9, x10", 0x3371C8: "str xzr, [x11, #0xb08]",
        0x3371CC: "strb wzr, [x11, #0xb00]", 0x3371D0: "str w8, [x24, #0x10]",
        0x3371E4: "ldr x10, [x19, #0xa8]", 0x3371E8: "str x0, [x19, #0xa0]",
        0x3371F0: "str x10, [x0]", 0x33721C: "cmp w13, #1", 0x337220: "b.eq #0x337394",
        0x337394: "str x12, [x0, #8]",
    })
    assert 0x860 + 0x2A0 == 0xB00 and 0xB10 * 2 == 0x1620
    service = cfg(d, 0x336D48, 0x337430)
    mandatory(service, 0x336D48, 0x3371CC, 0x336F54, 0x336F9C, 0x33703C,
              0x337040, 0x337060, 0x337098, 0x3370B0, 0x337114, 0x3371B0)
    # The successful display-init tails all follow creation of a fresh MAIN.
    verify(d, {
        0x28EBBC: "mov w20, #0x61bc", 0x28EBC0: "movk w20, #1, lsl #16",
        0x28EBC4: "add x0, x20, #0xe5c", 0x28EBC8: "bl #0x2ae54", 0x28EBCC: "cbz x0, #0x28f0a8",
        0x28EC38: "adrp x16, #0x87f000", 0x28EC3C: "add x16, x16, #0x1a0",
        0x28EC40: "add x16, x16, #0x10", 0x28EC50: "str x16, [x0]", 0x28EC54: "adrp x16, #0x87f000",
        0x28EC58: "add x16, x16, #0x1a0", 0x28EC5C: "add x16, x16, #0x3a0",
        0x28EC60: "add x16, x16, #1, lsl #12", 0x28EC98: "str x16, [x0, #0x10]",
        0x28ECE4: "str x0, [x19, #0x6330]", 0x28ED50: "ldr x0, [x19, #0x6330]",
        0x28ED54: "cbz x0, #0x28edf8", 0x28ED6C: "ldr x8, [x16, #0x28]!",
        0x28ED70: "movk x16, #0xc3af, lsl #48", 0x28ED74: "blraa x8, x16",
        0x28ED78: "tbz w0, #0, #0x28edd0", 0x28EE24: "mov w20, wzr", 0x28EE2C: "mov w0, w20",
        0x28EE8C: "mov w20, #1", 0x28F078: "mov w20, #1", 0x28F0A0: "mov w20, #1",
        0x33365C: "add x8, x0, #0x16, lsl #12", 0x333660: "add x22, x8, #0xc0",
        0x333670: "mov x19, x0", 0x333680: "mov w8, #0x3ce8", 0x333684: "add x0, x19, x8",
        0x333688: "mov w1, #0x148", 0x33368C: "bl #0x57c0", 0x333690: "add x8, x19, #0x16, lsl #12",
        0x333694: "add x0, x8, #0xf70", 0x333698: "mov w1, #0x30", 0x33369C: "bl #0x57c0",
        0x3336E0: "add x8, x19, #0x16, lsl #12", 0x3336E4: "add x0, x8, #0xfb0",
        0x3336E8: "mov w1, #0xc", 0x3336EC: "bl #0x57c0", 0x3337D0: "strb wzr, [x22, #0xeec]",
        0x333840: "strb wzr, [x22, #0xeed]", 0x333CBC: "mov w0, #1", 0x333CC0: "b #0x333d1c",
        0x333D18: "mov w0, wzr",
    })
    display = cfg(d, 0x28E668, 0x28F0AC)
    for ok in (0x28EE8C, 0x28F078, 0x28F0A0):
        mandatory(display, 0x28E668, ok, 0x28EBC8, 0x28EC50, 0x28EC98,
                  0x28ECE4, 0x28ED50, 0x28ED74, 0x28ED78)
    main = cfg(d, 0x333640, 0x333D34)
    mandatory(main, 0x333640, 0x333CBC, 0x333660, 0x33368C, 0x3337D0)
    assert 0x3CE8 + 22 * 8 == 0x3D98 and 41 * 8 == 0x148
    assert 0x160C0 + 0xEEC == 0x16FAC
    assert 0x16F70 + 0x30 <= 0x16FAC < 0x16FB0


def repeats(d):
    # Request 2 uses a field in the per-display record. A matching, started
    # record skips start_iboot. Its power state can still change afterwards.
    verify(d, {
        0x338F30: "ldr x22, [x26, #0xa0]", 0x338F40: "add x8, sp, #0x18",
        0x338F64: "adrp x16, #0x339000", 0x338F68: "add x16, x16, #0xa0",
        0x338F78: "stp x16, x8, [sp, #0x28]", 0x338F80: "stp x20, x22, [sp, #0x38]",
        0x338F9C: "add x1, sp, #0x18", 0x3390C8: "mov x19, x0", 0x3392AC: "ldr x24, [x19, #0x28]",
        0x33963C: "mov x0, x24", 0x339648: "bl #0x339e1c", 0x339664: "mov x0, x24",
        0x339674: "bl #0x339a8c", 0x339BF0: "ldp x0, x1, [x20]", 0x339BFC: "bl #0x1af090",
        0x339E3C: "mov x21, x1", 0x339E40: "mov x20, x0", 0x339E74: "ldp x12, x8, [x20]",
        0x339E84: "ldr w9, [x8, #8]", 0x339E90: "ldr w10, [x12, #0x10]", 0x339EA4: "ldr x12, [x12]",
        0x339EAC: "mov w13, #0xb10", 0x339EB0: "mul x14, x11, x13", 0x339EB4: "add x21, x12, x14",
        0x339EC4: "ldr w14, [x21, #8]", 0x339ED0: "cmp w14, w9", 0x339ED4: "b.eq #0x339f14",
        0x339F68: "mov x1, x21", 0x339F80: "bl #0x1b00ac", 0x1AF0DC: "mov w12, #0xb10",
        0x1AF0E4: "add x20, x11, x13", 0x1AF0F4: "ldr w13, [x20, #8]", 0x1AF100: "cmp w13, w8",
        0x1AF104: "b.eq #0x1af148", 0x1AF198: "mov x1, x20", 0x1AF1B0: "bl #0x1af224",
        0x1B00C0: "ldrb w8, [x1, #0xb00]", 0x1B00C4: "ldr x19, [x1, #0x18]", 0x1B00CC: "cmp w8, #1",
        0x1B00D0: "b.eq #0x1b0100", 0x1B00DC: "mov x21, x1", 0x1B00EC: "ldr x8, [x16, #0xf0]!",
        0x1B00F0: "movk x16, #0x62d5, lsl #48", 0x1B00F4: "blraa x8, x16",
        0x1B00F8: "strb w0, [x21, #0xb00]", 0x1B00FC: "cbz w0, #0x1b01cc", 0x1B012C: "blraa x8, x16",
        0x1B0130: "cmp w22, w0", 0x1B0134: "b.eq #0x1b01c4", 0x1B01C0: "braa x3, x16",
        0x1B01C4: "mov w0, wzr", 0x281A3C: "bl #0x283144", 0x2838F8: "ldr x0, [x19, #0x6330]",
        0x283910: "ldr x8, [x16, #0x38]!", 0x283914: "movk x16, #0x24bf, lsl #48",
        0x283918: "blraa x8, x16", 0x28391C: "tbz w0, #0, #0x283b4c",
        0x283920: "ldr x0, [x19, #0x6330]", 0x283938: "ldr x8, [x16, #0x30]!",
        0x28393C: "movk x16, #0xc1aa, lsl #48", 0x283940: "blraa x8, x16",
        0x2902D4: "ldr x0, [x19, #0x6330]", 0x2902EC: "ldr x8, [x16, #0x30]!",
        0x2902F0: "movk x16, #0xc1aa, lsl #48", 0x2902F4: "blraa x8, x16",
    })
    mandatory(cfg(d, 0x339E1C, 0x33A000), 0x339E1C, 0x339F80, 0x339E74, 0x339EB4, 0x339ED4, 0x339F68)
    g = cfg(d, 0x1B00AC, 0x1B01E4)
    mandatory(g, 0x1B00AC, 0x1B012C, 0x1B00C0, 0x1B00D0)
    mandatory(g, 0x1B00D4, 0x1B012C, 0x1B00F4, 0x1B00F8)
    assert not reachable(g, 0x1B0100, 0x1B00F4)
    assert reachable(g, 0x1B0100, 0x1B01C4)
    assert reachable(g, 0x1B0100, 0x1B01C0)
    # The other byte stores with displacement 0xb00 use a static address.
    verify(d, {
        0x1A2638: "adrp x8, #0xb2f000", 0x1A2640: "strb w9, [x8, #0xb00]",
        0x1A2660: "adrp x9, #0xb2f000", 0x1A2664: "strb wzr, [x9, #0xb00]",
    })
    # Resource 7 compares a pipeline byte. Property reload returns the parser
    # result without storing this flag in its normal return sequence.
    verify(d, {
        0x2FF8A0: "add x8, x0, #0x16, lsl #12", 0x2FF8A4: "add x22, x8, #0xfac",
        0x2FF8A8: "ldrb w8, [x22]", 0x2FF8AC: "cmp w8, #1", 0x2FF8B0: "b.ne #0x2ff8e8",
        0x2FF8E4: "b #0x30938", 0x2FF8E8: "ldr x8, [x0, #0x158]", 0x2FF8F0: "cbz x8, #0x2ff9d4",
        0x2FF98C: "bl #0x1c4484", 0x2FF998: "mov w20, w0", 0x2FF9D0: "strb w20, [x22]",
        0x2FCB4C: "bl #0x1c4484", 0x2FCB50: "mov w19, w0", 0x2FCB54: "ldr x0, [sp, #0x10]",
        0x2FCB58: "cbz x0, #0x2fcb60", 0x2FCB5C: "bl #0x2b144", 0x2FCB64: "mov w0, w19",
        0x2FCB74: "retab",
    })
    g = cfg(d, 0x2FF888, 0x2FFAD8)
    mandatory(g, 0x2FF888, 0x2FF9D0, 0x2FF8A8, 0x2FF8B0, 0x2FF8F0, 0x2FF98C)
    assert not reachable(g, 0x2FF8B4, 0x2FF98C)
    assert not any(m.startswith("st") for m, _ in code(d, 0x2FCB50, 0x2FCB78).values())


def module_lifetime(d):
    # Distinguish the 41-module init from the standalone 0x90-byte module.
    slot(d, 0x87EB50, 0x10, 0x23AB18, 0x5B9F)
    slot(d, 0x87EB50, 8, 0x2F9F1C, 0x46AB)
    slot(d, MAIN, 0x20, 0x334170, 0xD022)
    slot(d, BLM, 0x48, 0x2CEFBC, 0x1151)
    slot(d, BLM, 0x40, 0x2CF178, 0x4E2C)
    _, refs = calls(d, DCP_PARTS, (), (0x5B9F, 0x46AB))
    assert refs == {0x5B9F: [0x3238D4, 0x326C1C], 0x46AB: [0x326C44, 0x334550, 0x334584]}
    verify(d, {
        0x32100C: "mov w0, #0xc8c8", 0x321010: "movk w0, #2, lsl #16", 0x321014: "bl #0x2ae54",
        0x321028: "add x11, x0, #0x30", 0x32102C: "adrp x16, #0x87b000",
        0x321030: "add x16, x16, #0x3f8", 0x321034: "add x16, x16, #0x10",
        0x321044: "add x12, x0, #0x48", 0x321048: "stp x16, xzr, [x0]",
        0x321070: "add x13, x0, #0x98", 0x321074: "str x16, [x0, #0x30]",
        0x321098: "stp x16, xzr, [x0, #0x48]", 0x3210BC: "str x16, [x0, #0x98]",
        0x3210EC: "str x0, [x19, #0x3d98]", 0x3238B4: "ldr x0, [x26, x20, lsl #3]",
        0x3238B8: "cbz x0, #0x323908", 0x3238D0: "ldr x8, [x16, #0x10]!",
        0x3238D4: "movk x16, #0x5b9f, lsl #48", 0x3238D8: "blraa x8, x16",
        0x2D8494: "strb wzr, [x0, #0xc0]", 0x2D856C: "add x0, x19, #0xc4",
        0x2D8570: "mov w1, #0x110", 0x2D8574: "bl #0x57c0", 0x326B50: "mov w0, #0x90",
        0x326B58: "bl #0x2ae54", 0x326B70: "adrp x16, #0x87e000", 0x326B74: "add x16, x16, #0xb40",
        0x326B78: "add x16, x16, #0x10", 0x326B8C: "stp x16, xzr, [x0]", 0x326BE4: "mov x20, x0",
        0x326BF8: "ldr x16, [x20]", 0x326C10: "ldr x9, [x16, #0x10]!", 0x326C14: "mov x0, x20",
        0x326C1C: "movk x16, #0x5b9f, lsl #48", 0x326C20: "blraa x9, x16",
        0x326C28: "tbnz w0, #0, #0x326c50", 0x326C44: "movk x16, #0x46ab, lsl #48",
        0x326C48: "blraa x8, x16", 0x333174: "mov w8, #0x3ce8", 0x33317C: "add x26, x19, x8",
        0x333184: "ldr x0, [x26, x25, lsl #3]", 0x3331A0: "ldr x8, [x16, #0x48]!",
        0x3331A4: "movk x16, #0x1151, lsl #48", 0x3331A8: "blraa x8, x16",
        0x333240: "ldr x0, [x26, x27, lsl #3]", 0x333250: "and w2, w25, #1",
        0x333260: "ldr x8, [x16, #0x40]!", 0x333264: "movk x16, #0x4e2c, lsl #48",
        0x333268: "blraa x8, x16", 0x333274: "cmp x27, #0x29", 0x333278: "b.ne #0x333240",
        0x2CF020: "strb wzr, [x19, #0xc0]", 0x2CF3B8: "bl #0x2c8214", 0x33417C: "bl #0x33418c",
        0x334188: "b #0x2b144", 0x334524: "mov w8, #0x3ce8", 0x33452C: "add x23, x19, x8",
        0x334530: "mov w24, #0x29", 0x334534: "ldr x0, [x23, x22, lsl #3]",
        0x334538: "cbz x0, #0x33455c", 0x33454C: "ldr x8, [x16, #8]!",
        0x334550: "movk x16, #0x46ab, lsl #48", 0x334554: "blraa x8, x16",
        0x334558: "str xzr, [x23, x22, lsl #3]", 0x334564: "b.ne #0x334534",
        0x334568: "ldr x0, [x19, #0x3ed8]", 0x334584: "movk x16, #0x46ab, lsl #48",
        0x334588: "blraa x8, x16", 0x2D8D70: "bl #0x2d8d80", 0x2D8D7C: "b #0x2b144",
    })
    mandatory(cfg(d, 0x33418C, 0x334BB0), 0x33418C, 0x334558,
              0x334524, 0x33452C, 0x334534, 0x334554)
    assert 0xC4 <= 0x1D0 < 0xC4 + 0x110
    assert 0x3ED8 > 0x3CE8 + 41 * 8


def external_bytes(d):
    # Enumerate the unsigned-offset STRB form at the validity offset from
    # the BLM base or any of its three embedded interfaces. Keep different
    # objects with the same displacement for controls.
    views = {0, 0x30, 0x48, 0x98}
    hits = {0x1D0 - base: [] for base in views}
    hits[0xB00] = []
    main_refs = []
    for start, end in DCP_PARTS:
        for n, (op,) in enumerate(struct.iter_unpack("<I", d[start:end])):
            pc = start + n*4
            off = (op >> 10) & 4095
            if op & 0xFFC00000 == 0x39000000 and off in hits:
                hits[off].append(pc)
            if op & 0xFF800000 == 0xF9000000 and off * 8 == 0x3D98:
                main_refs.append(pc)
    assert hits == {0x1D0: [0x2A4058, 0x2D7C68, 0x2D8120], 0x1A0: [0x29580],
                    0x188: [0x3876B0], 0x138: [0x2811CC],
                    0xB00: [0x1A2640, 0x1A2664, 0x1B00F8, 0x3371CC]}
    assert main_refs == [
        0x2FFA54, 0x2FFAD8, 0x300A64, 0x304D84, 0x304D94, 0x31AF14, 0x3210EC,
        0x322664, 0x324B9C, 0x324C48, 0x324F5C, 0x324F6C, 0x325040,
        0x3324FC, 0x33261C, 0x33263C]
    assert [p for p in main_refs if not (word(d, p) & (1 << 22))] == [0x3210EC]
    slot(d, 0x8787F8, 0x218, 0x2A4058, 0x873B)
    slot(d, 0x8787F8, 0x10, 0x2A36C0, 0x16A2)
    assert d[0x83B347:].startswith(b"VideoInterfaceIOAV.cpp\0")
    assert calls(d, DCP_PARTS, [0x2A4058], [0x873B]) == (
        {0x2A4058: []}, {0x873B: [0x298324]})
    assert code_refs(d, [0x2A4058]) == {0x2A4058: []}
    verify(d, {
        0x29504: "adrp x27, #0x9fc000", 0x29524: "add x27, x27, #0x1c8",
        0x29570: "ldrb w9, [x27, #0x1a0]", 0x29580: "strb w8, [x27, #0x1a0]",
        0x387678: "adrp x22, #0xb37000", 0x38767C: "add x22, x22, #0x9f0",
        0x3876B0: "strb wzr, [x22, #0x188]", 0x281084: "add x21, x0, #6, lsl #12",
        0x281098: "ldr x0, [x20, #0x6330]", 0x2811C8: "mov w0, #1",
        0x2811CC: "strb w0, [x21, #0x138]", 0x298280: "mov w8, #0x6b9a", 0x298288: "add x25, x0, x8",
        0x29829C: "mov x19, x0", 0x2982C8: "ldr x0, [x19, #0x6330]",
        0x2982F8: "ldr x0, [x19, #0x6120]", 0x2982FC: "ldur w8, [x25, #0xe]",
        0x298308: "cset w1, ne", 0x298318: "mov x17, #0x218", 0x298324: "movk x16, #0x873b, lsl #48",
        0x298328: "blraa x9, x16", 0x2A3890: "adrp x16, #0x878000", 0x2A3894: "add x16, x16, #0x7e8",
        0x2A3898: "add x16, x16, #0x10", 0x2A38A8: "str x16, [x0]", 0x2A38E8: "adrp x1, #0x83b000",
        0x2A38F8: "add x1, x1, #0x347", 0x2A4058: "strb w1, [x0, #0x1d0]", 0x2A405C: "ret",
        0x2D7C68: "strb wzr, [x0, #0x1d0]", 0x2D8120: "strb w10, [x9, #0x1d0]",
    })
    # Construction and explicit pointer uses. A load from the secondary
    # interface +0x3d98 actually addresses MAIN+0x3da8, the BRC sibling.
    slot(d, SECONDARY, 0x3D8, 0x300A64, 0x3109)
    slot(d, SECONDARY, 0x5F0, 0x2FFAD8, 0x23C6)
    slot(d, BLM, 0xF8, 0x2C5848, 0xEE93)
    verify(d, {
        0x28E688: "bl #0x1ed400", 0x1ED428: "mov x19, x0", 0x1ED480: "mov w8, #0x3d98",
        0x1ED484: "add x0, x19, x8", 0x1ED488: "mov w1, #0x4f0", 0x1ED48C: "bl #0x57c0",
        0x2FFA54: "ldr x20, [x19, #0x3d98]", 0x2FFAC0: "braa x3, x16",
        0x2FFAD8: "ldr x0, [x0, #0x3d98]", 0x300A64: "ldr x0, [x0, #0x3d98]",
        0x31AF14: "ldr x0, [x19, #0x3d98]", 0x31AF34: "ldr x8, [x16, #0x20]!",
        0x31AF40: "blraa x8, x16", 0x322664: "ldr x8, [x19, #0x3d98]", 0x322674: "add x0, x8, #0x30",
        0x322678: "csel x9, xzr, x0, eq", 0x322680: "str x11, [x12, #8]!",
        0x32269C: "str x10, [x8, #0x40]", 0x3226B8: "blraa x8, x16",
        0x324B9C: "ldr x8, [x19, #0x3d98]", 0x324BA8: "str x9, [x8, #0x88]",
        0x324C48: "ldr x0, [x19, #0x3d98]", 0x324C64: "ldr x8, [x16, #0xf8]!",
        0x324C6C: "blraa x8, x16", 0x2C5848: "str w1, [x0, #0x90]",
        0x324F5C: "ldr x0, [x19, #0x3d98]", 0x324F64: "bl #0x2c68c0",
        0x324F6C: "ldr x8, [x19, #0x3d98]", 0x324F78: "str x22, [x8, #0x68]",
        0x325040: "ldr x8, [x19, #0x3d98]", 0x325048: "str x0, [x8, #0x58]",
        0x3324F8: "ldr x8, [x8, #0x160]", 0x3324FC: "ldr x0, [x8, #0x3d98]",
        0x332518: "mov x17, #0x110", 0x332528: "blraa x8, x16", 0x33261C: "ldr x0, [x8, #0x3d98]",
        0x33262C: "bl #0x2c68c0", 0x33263C: "ldr x0, [x8, #0x3d98]", 0x332650: "mov x17, #0x100",
        0x33266C: "braa x2, x16",
    })
    return {hex(k): [hex(p) for p in v] for k, v in sorted(hits.items())}


def first_use(d, pc):
    # Examine the non-null path following a direct getter. Follow MOV aliases
    # and constant offsets as far as the first call using the returned pointer.
    # Reject unrecognised uses, stack spills of the pointer or a missing bound.
    # Transient x16/x17 method-table setup is not object data.
    import re
    aliases = {"x0": 0}
    accesses = []
    for pos, (m, a) in code(d, pc+4, pc+0x9C).items():
        ops = a.split(", ")
        if m in ("blraa", "braa"):
            if "x0" in aliases:
                return ("call", pos, aliases["x0"], accesses)
            assert not any(f"x{i}" in aliases for i in range(1, 8))
            aliases = {k: v for k, v in aliases.items() if int(k[1:]) > 18}
            continue
        if m in ("cbz", "b.eq", "b.lt"):
            continue
        assert m not in ("b", "bl", "blr", "br", "ret", "retab"), (hex(pos), m)
        mem = re.search(r"\[(x\d+)(?:, #(0x[\da-f]+|\d+))?\]", a)
        if mem and mem[1] in aliases:
            assert "!" not in a and m.startswith(("ld", "st"))
            accesses.append((pos, m, aliases[mem[1]] + int(mem[2] or "0", 0)))
        if m.startswith("st"):
            assert ops[0] not in aliases, hex(pos)
            continue
        if m == "mov" and ops[1] in aliases and ops[0] != "x17":
            aliases[ops[0]] = aliases[ops[1]]
        elif m == "add" and ops[1] in aliases:
            aliases[ops[0]] = aliases[ops[1]] + int(ops[2].lstrip("#"), 0)
        elif m in ("mov", "movk", "ldr", "ldp", "add", "sub", "subs", "cneg", "and"):
            aliases.pop(ops[0], None)
            if m == "ldp":
                aliases.pop(ops[1], None)
        elif m not in ("autda", "autibsp", "cmp"):
            raise AssertionError((hex(pos), m, a))
        if not aliases:
            return ("test", pos, None, accesses)
    raise AssertionError(hex(pc))


def getters(d):
    slot(d, MAIN, 0x1018, 0x304D70, 0x7A16)
    slot(d, SECONDARY, 0x3C8, 0x300A74, 0xCFBB)
    assert 0x10 + 0x3D88 == 0x3D98
    verify(d, {
        0x300A88: "ldr x0, [x0, #0x3d88]", 0x300A90: "bl #0x2c68c0",
        0x300A98: "ldr x0, [x19, #0x3d88]", 0x304D84: "ldr x0, [x0, #0x3d98]",
        0x304D8C: "bl #0x2c68c0", 0x304D94: "ldr x0, [x19, #0x3d98]",
        0x31D56C: "ldr w8, [x0, #0x50]", 0x31D578: "ldr w9, [x0, #0x54]", 0x31D57C: "mov x23, x0",
        0x31D590: "ldr x16, [x23, #0x48]", 0x31D594: "add x0, x23, #0x48", 0x31D5B0: "blraa x8, x16",
        0x31D5B4: "str w21, [x23, #0x50]",
    })
    _, sites = calls(d, DCP_PARTS, (), [0x7A16, 0xCFBB])
    assert [len(sites[k]) for k in (0x7A16, 0xCFBB)] == [25, 4]
    methods = {}
    for off in range(0, 0x1A0, 8):
        tag = word(d, BLM + off + 4) & 0xFFFF
        assert tag not in methods
        methods[tag] = off
    tests, used = [], {}
    for tag, slot_offset in ((0x7A16, 0x1018), (0xCFBB, 0x3C8)):
        for p in sites[tag]:
            block = code(d, p-24, p+8)
            assert block[p+4][0] == "blraa"
            assert any(f"#{slot_offset:#x}" in a for _, a in block.values())
            kind, q, delta, accesses = first_use(d, p+4)
            if kind == "test":
                assert not accesses and code(d, p+8, p+12)[p+8][0] == "cbz"
                tests.append(p+4)
                continue
            t = (word(d, q-4) >> 5) & 0xFFFF
            if delta == 0x48:
                assert p+4 == 0x31D568 and t == 0xC91F
                assert [a[1:] for a in accesses] == [("ldr", 0x50), ("ldr", 0x54), ("ldr", 0x48)]
                used[p+4] = (q, "view+0x48")
            else:
                assert delta == 0 and [a[1:] for a in accesses] == [("ldr", 0)]
                off = methods[t]
                assert any(f"#{off:#x}" in a for _, a in code(d, q-48, q).values())
                used[p+4] = (q, hex(off))
    assert len(tests) == 12 and len(used) == 17
    assert [k for k, (_, off) in used.items() if off == "0x120"] == [0x2FF81C]
    assert {off for _, off in used.values()}.isdisjoint({"0x8", "0x10", "0x38", "0x40", "0x48"})
    return {"presence_only": len(tests),
            "first_call": {hex(p): [hex(q), off] for p, (q, off) in sorted(used.items())}}


def timings(d):
    slot(d, MAIN, 0x4D0, 0x316294, 0x280F)
    slot(d, SECONDARY, 0x3B8, 0x300AB8, 0x3DB9)
    slot(d, 0x8A0148, 0xF0, 0x24E330, 0x490D)
    slot(d, BLM, 0x108, 0x2CA6A4, 0x79AA)
    slot(d, MAIN, 0x40, 0x31E888, 0x3679)
    slot(d, MAIN, 0xBC8, 0x3073CC, 0xA6F1)
    slot(d, BLM, 0x30, 0x2D81D8, 0xB3C6)
    assert d[0x8355BB:].startswith(b"UPBlock_VFTG_v1.cpp\0")
    assert 0x3D50 + 16 == 0x3D60
    _, sites = calls(d, DCP_PARTS, (), [0x79AA, 0x3679])
    assert sites == {0x79AA: [0x262D1C, 0x262DDC, 0x31BE18, 0x31ED30],
                     0x3679: [0x290654, 0x295EF4]}
    verify(d, {
        0x3162D8: "mov w21, w2", 0x3162E4: "add x22, x8, #0x1c8", 0x316304: "mov w2, wzr",
        0x316308: "bl #0x2629d0", 0x31630C: "b #0x3164b4", 0x3164A8: "mov w2, w21",
        0x3164AC: "bl #0x2629d0", 0x3164B0: "tbnz w21, #0, #0x3164b8", 0x3164B4: "strb wzr, [x22]",
        0x3164D8: "str w8, [x19, #0x2db0]", 0x3164EC: "retab", 0x2629F4: "mov w21, w2",
        0x262A20: "cbz w21, #0x262ca0", 0x262A40: "cbz x22, #0x262de4", 0x262D00: "mov w2, wzr",
        0x262D10: "mov x17, #0x108", 0x262D20: "blraa x8, x16", 0x262D24: "ldr x16, [x20, #0x10]!",
        0x262D30: "mov x17, #0x3b8", 0x262D40: "blraa x8, x16", 0x262D4C: "mov w2, w21",
        0x262D5C: "ldr x8, [x16, #0xf0]!", 0x262D60: "movk x16, #0x490d, lsl #48",
        0x262D64: "blraa x8, x16", 0x262D70: "mov w22, w0", 0x262D8C: "blraa x8, x17",
        0x262D90: "cbz x0, #0x262de4", 0x262D94: "cbz w21, #0x262de4", 0x262DC0: "mov w2, #1",
        0x262DD0: "mov x17, #0x108", 0x262DE0: "blraa x8, x16", 0x262DE8: "mov w0, w22",
        0x262DFC: "retab", 0x300AB8: "ldr x0, [x0, #0x3d50]", 0x321A20: "adrp x16, #0x8a0000",
        0x321A24: "add x16, x16, #0x138", 0x321A28: "add x16, x16, #0x10",
        0x321A38: "stp x16, xzr, [x0]", 0x321A40: "str x0, [x19, #0x3d60]",
        0x24E350: "ldrb w24, [x0, #0x74]", 0x24E354: "mov w19, w2", 0x24E358: "cmp w24, w2",
        0x24E35C: "b.eq #0x24eb14", 0x24E364: "strb w19, [x0, #0x74]",
        0x24E8C0: "adrp x1, #0x835000", 0x24E8CC: "add x1, x1, #0x5bb", 0x24EB18: "cmp w24, w19",
        0x24EB2C: "cset w0, ne", 0x24EB34: "retab", 0x31BDFC: "mov w2, wzr",
        0x31BE1C: "blraa x8, x16", 0x31ED14: "mov w2, wzr", 0x31ED34: "blraa x8, x16",
    })
    gate = cfg(d, 0x2629D0, 0x262E00)
    mandatory(gate, 0x2629D0, 0x262DE0, 0x262A20, 0x262D64, 0x262D70, 0x262D94)
    assert not reachable(gate, 0x262A44, 0x262D20)
    assert not reachable(gate, 0x262CA0, 0x262DE0, skip=(0x262D94, 0x262D98))
    assert not reachable(cfg(d, 0x316294, 0x3164F0), 0x316308, 0x3164AC)
    mandatory(cfg(d, 0x24E330, 0x24EB38), 0x24E330, 0x24EB34,
              0x24E350, 0x24E354, 0x24EB18, 0x24EB2C)
    # w24 and w19 still contain the old VFTG state and the request at cmp.
    for (op, args) in code(d, 0x24E358, 0x24EB18).values():
        assert args.split(",")[0] not in {"w19", "w24", "x19", "x24"} or op in {
            "cmp", "strb", "cbz"}
    verify(d, {
        0x2CA6D4: "mov w22, w2", 0x2CA6E8: "bl #0x2c68c0", 0x2CA6EC: "cbz w0, #0x2ca944",
        0x2CA704: "tbnz w22, #0, #0x2ca7c8", 0x2CA75C: "mov w2, wzr", 0x2CA760: "bl #0x2cb150",
        0x2CA7C4: "tbz w22, #0, #0x2ca708", 0x2CA7C8: "ldrb w8, [x19, #0xc0]",
        0x2CA7CC: "tbnz w8, #0, #0x2ca944", 0x2CA838: "add w8, w8, #0x6b4, lsl #12",
        0x2CA83C: "add w1, w8, #0x30", 0x2CA848: "str w10, [x8, w9, uxtw]", 0x2CA880: "mov w2, #1",
        0x2CA884: "bl #0x2cb150", 0x2CA978: "mov w0, #1", 0x2CA980: "retab",
        0x2CB174: "tbz w8, #0, #0x2cb180", 0x2CB178: "mov w22, wzr", 0x2CB17C: "b #0x2cb32c",
        0x2CB180: "mov w19, w2", 0x2CB18C: "cbz w2, #0x2cb21c", 0x2CB230: "strb w9, [x8]",
        0x2CB254: "blraa x8, x16", 0x2CB274: "b #0x2cb324", 0x2CB28C: "bl #0x2cb678",
        0x2CB320: "blraa x8, x16", 0x2CB328: "strb w19, [x20, #0xc0]", 0x31EA00: "mov w8, #0x3ce8",
        0x31EA0C: "mov w23, #0x29", 0x31EA2C: "ldr x8, [x16, #0x30]!",
        0x31EA30: "movk x16, #0xb3c6, lsl #48", 0x31EA34: "blraa x8, x16",
        0x31EA40: "b.ne #0x31ea10", 0x31EBDC: "mov x17, #0xbc8", 0x31EBEC: "blraa x8, x16",
        0x31EBF0: "cbz w0, #0x31ed38", 0x3073CC: "mov w8, #0x3f6c", 0x3073D4: "ldrb w0, [x8]",
        0x2D81F0: "bl #0x2c68c0", 0x2D81F4: "cbz w0, #0x2d82d8", 0x2D8200: "mov w10, #0x1c1",
        0x2D8204: "orr w8, w8, w10", 0x2D820C: "str w8, [x19, #0x20]", 0x2D8264: "mov w9, #0xba",
        0x2D826C: "orr w8, w8, w9", 0x2D8270: "str w8, [x19, #0x20]",
        0x2CF3C4: "tbnz w8, #1, #0x2cf46c", 0x2CF468: "tbz w8, #1, #0x2cf3c8",
        0x2CF474: "bl #0x2c8da0", 0x2CF47C: "and w8, w8, #0xfffffffd",
        0x2CF480: "str w8, [x19, #0x20]",
    })
    bl = cfg(d, 0x2CA6A4, 0x2CB150)
    mandatory(bl, 0x2CA6A4, 0x2CA980, 0x2CA978)
    mandatory(bl, 0x2CA6A4, 0x2CA884, 0x2CA6E8, 0x2CA7C8, 0x2CA848)
    assert not reachable(bl, 0x2CA944, 0x2CA884)
    assert not reachable(bl, 0x2CA760, 0x2CA884)
    assert 0x1C1 & 2 == 0 and 0xBA & 2 and 0x1C1 | 0xBA == 0x1FB
    mandatory(cfg(d, 0x31E888, 0x31ED78), 0x31E888, 0x31ED34,
              0x31EA00, 0x31EA40, 0x31EBEC, 0x31EBF0, 0x31ED14)
    mandatory(cfg(d, 0x2D81D8, 0x2D82E4), 0x2D81D8, 0x2D82D4,
              0x2D81F0, 0x2D820C, 0x2D8270)


def main():
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert sha256(raw).hexdigest() == DIGEST
    d = raw[4096:]
    startup(d)
    repeats(d)
    module_lifetime(d)
    timings(d)
    print(json.dumps({"static_only": True, "module_index": 22,
                      "immediate_byte_stores": external_bytes(d),
                      "getters": getters(d)}, indent=2))


if __name__ == "__main__":
    main()
