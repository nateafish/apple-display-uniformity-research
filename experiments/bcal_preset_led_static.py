"""J604, 26D5036l. Follow the normal reference preset through DCP and LED.

Only disassembles local images. No display client, emulation or writes.
Offsets for the embedded Thumb program use the link addresses, including
the padding recorded between segments. A DCP file offset has no header.
"""
import hashlib
import json
import struct
import subprocess

from capstone import CS_ARCH_ARM, CS_MODE_MCLASS, CS_MODE_THUMB, Cs

from bcal_boot_order_static import (
    BLM, DISPLAY, MAIN, SECONDARY, calls, cfg, mandatory, reachable, slot,
)
from bcal_direction import dcp_file
from lec_axis_consumer_static import DCP_PARTS
from pza_timing_override import code, verify, word
from pza_write_window_static import DIGEST

LED = 0x87D2B8
FB = "/System/Library/PrivateFrameworks/IOMobileFramebuffer.framework/Versions/A/IOMobileFramebuffer"


def framework():
    # Use symbol-relative offsets. The dyld shared cache may have a different slide.
    lines = subprocess.check_output(["/usr/bin/dyld_info", "-disassemble", FB], text=True)
    labels, ins = {}, {}
    symbol = None
    for line in lines.splitlines():
        if line.startswith("_") and line.endswith(":"):
            symbol = line[:-1]
        elif line.startswith("0x"):
            at, body = line.split(None, 1)
            addr = int(at, 16)
            if symbol:
                labels[symbol], symbol = addr, None
            ins[addr] = " ".join(body.split())
    return labels, ins


def host_preset():
    labels, ins = framework()
    p = labels["_IOMobileFramebufferSetPreset"]
    b = labels["_IOMobileFramebufferSetBlock"]
    assert ins[b+4] == "ldr x6, [x0, #0xf58]"
    assert ins[p+0x14] == "mov x20, x0" and ins[p+0x2C] == "ldr x6, [x20, #0xf58]"
    assert ins[b+12] == ins[p+0x64] == "braaz x6"
    assert [ins[p+k] for k in (0x10, 0x38, 0x3C, 0x40)] == [
        "mov x19, x1", "mov w1, #0x3e", "mov x2, x19", "mov w3, #0x38"]
    found = [a for a, op in ins.items() if op == "str x16, [x0, #0xf58]"]
    assert len(found) == 1 and ins[found[0]-4] == "paciza x16"
    assert ins[found[0]-8].endswith(" ; _kern_SetBlock")
    return {"selector": 62, "bytes": 56}


def selector(d):
    # A normal preset query returns the inverse of the byte governing the LED,
    # not the status of the per-panel calibration.
    slot(d, MAIN, 0x1348, 0x302B10, 0xF9A9)
    slot(d, SECONDARY, 0x590, 0x3004C0, 0x239)
    slot(d, SECONDARY, 0x598, 0x3004B0, 0x28C3)
    slot(d, MAIN, 0x6D8, 0x261D9C, 0x4760)
    slot(d, MAIN, 0xF00, 0x301A3C, 0xF2F7)
    slot(d, SECONDARY, 0x128, 0x301A34, 0x400F)
    slot(d, 0x8A2E00, 0x188, 0x27D9C4, 0x5F2F)
    assert d.startswith(b"EAN mode info: restoring reference preset", 0x826002)
    assert d.startswith(b"set_preset_mode_ext_disp", 0x839810)
    assert d.startswith(b"UserCal: Exit calibration", 0x846099)
    verify(d, {
        0x325A08: "mov w1, #0x3e", 0x325A0C: "mov w2, #0x38", 0x325A14: "bl #0x326d14",
        0x325A34: "adrp x16, #0x330000", 0x325A38: "add x16, x16, #0xd0",
        0x325A40: "str x16, [x0, #0x40]", 0x325A44: "adrp x16, #0x32f000",
        0x325A48: "add x16, x16, #0xd80", 0x325A50: "stp x16, xzr, [x0, #0x48]",
        0x325A54: "stp xzr, x19, [x0, #0x58]", 0x325A60: "bl #0x1dc618",
        0x32FDA4: "ldr x8, [x0, #0x90]", 0x32FDB0: "mov w8, #0x3f69", 0x32FDB4: "mov x20, x1",
        0x32FDB8: "add x22, x19, x8", 0x32FDBC: "bl #0x33b4b4", 0x32FDC0: "cbz w0, #0x32fe70",
        0x32FDC8: "mov w8, #0x60f3", 0x32FDD0: "ldrb w8, [x8]", 0x32FDD8: "b.ne #0x32fe70",
        0x32FDDC: "ldr w8, [x20]", 0x32FDE0: "cmp w8, #2", 0x32FDE4: "b.ne #0x3300ac",
        0x32FDE8: "ldr w8, [x20, #0x30]", 0x32FDF8: "ldr d0, [x20, #0x10]",
        0x32FE0C: "ldrb w8, [x20, #8]", 0x32FE18: "eor w8, w8, #1", 0x32FE1C: "strb w8, [x22]",
        0x32FE6C: "b #0x3300ac", 0x32FE70: "ldrb w8, [x22]", 0x32FE74: "ldrb w9, [x20, #8]",
        0x32FE78: "cmp w9, w8", 0x32FE7C: "cset w8, eq", 0x32FE80: "strb w8, [x22, #2]",
        0x32FE84: "ldrb w8, [x20, #8]", 0x32FE88: "eor w8, w8, #1", 0x32FE8C: "strb w8, [x22]",
        0x32FE94: "ldr x0, [x19, #0x3d40]", 0x32FEE4: "movk x16, #0x4760, lsl #48",
        0x32FEEC: "cbz w0, #0x32ff1c", 0x32FF10: "ldr x0, [x19, #0x1c8]", 0x32FF14: "mov w1, #3",
        0x32FF18: "bl #0x275af8", 0x32FF20: "ldrb w22, [x22, #2]",
        0x32FF4C: "movk x16, #0x400f, lsl #48", 0x32FF54: "cbz w0, #0x33006c",
        0x32FF58: "cbz w22, #0x33006c", 0x32FF9C: "mov x0, x20", 0x32FFA0: "mov w1, wzr",
        0x32FFA8: "blraa x8, x16", 0x33006C: "ldrb w8, [x21]", 0x330070: "ldr w1, [x21, #0x5d4]",
        0x330074: "ldr w2, [x21, #0x5d0]", 0x330078: "eor w8, w8, #1", 0x33007C: "orr w3, w8, w22",
        0x330084: "bl #0x297f48", 0x3300DC: "mov w8, #0x3f69", 0x3300E4: "ldrb w8, [x8]",
        0x3300E8: "eor w8, w8, #1", 0x3300EC: "strb w8, [x1, #8]", 0x261D9C: "ldr x8, [x0, #0x1c8]",
        0x261DA4: "ldr w8, [x8, #0x18]", 0x261DA8: "cmp w8, #2", 0x261DAC: "b.lt #0x261e00",
        0x261DF0: "mov w0, #1", 0x261E00: "mov w0, wzr", 0x1B11A4: "ldr x8, [x28, #0xb08]",
        0x1B11AC: "add x9, x8, #0x204", 0x1B11B0: "ldr x22, [x9]",
        0x1B11BC: "tbz w22, #1, #0x1b122c", 0x1B11C0: "ldrb w19, [x8, #0x23c]",
        0x1B121C: "eor w1, w19, #1", 0x1B1224: "movk x17, #0x5f2f, lsl #48",
        0x27D9C4: "ldr x0, [x0, #0x8c8]", 0x27D9C8: "ldr x16, [x0, #0x10]!",
        0x27D9D8: "mov x17, #0x598", 0x27D9E4: "movk x16, #0x28c3, lsl #48",
        0x3004B0: "mov w8, #0x3f59", 0x3004B8: "strb w1, [x8]", 0x3004C0: "mov w8, #0x3f59",
        0x3004C4: "add x8, x0, x8", 0x3004C8: "ldrb w0, [x8]",
    })
    verify(d, {
        0x302B10: "mov w8, #0x3f69", 0x302B14: "add x8, x0, x8", 0x302B18: "ldrb w0, [x8]",
        0x28C660: "ldr x0, [x0, #0x6330]", 0x28C664: "ldr x16, [x0, #0x10]!",
        0x28C674: "mov x17, #0x598", 0x28C680: "movk x16, #0x28c3, lsl #48",
        0x305E2C: "mov x17, #0x1348", 0x305E38: "movk x16, #0xf9a9, lsl #48",
        0x33B4E4: "mov x17, #0x118", 0x33B4F4: "blraa x8, x16", 0x33B4F8: "cbz w0, #0x33b52c",
        0x33B520: "blraa x8, x16", 0x33B524: "cmp w0, #0x20", 0x180428: "ldrb w0, [x0, #0x99]",
    })
    flow = cfg(d, 0x32FD80, 0x3300D0)
    mandatory(flow, 0x32FD80, 0x330084, 0x32FE70, 0x32FE8C, 0x32FEE8, 0x32FF20, 0x32FF50)
    assert not reachable(flow, 0x32FE1C, 0x32FE70)
    assert reachable(flow, 0x32FE70, 0x330084, omit=0x32FF18)
    assert not reachable(flow, 0x32FF54, 0x32FFA8, omit=0x32FF58)
    assert 0x3F59 + 0x10 == 0x3F69
    _, sites = calls(d, DCP_PARTS, (), (0x239, 0x28C3, 0x113A, 0xF9A9))
    assert sites[0x28C3] == [0x27D9E4, 0x28C680]
    assert sites[0x113A] == [0x2E65AC, 0x2E6A10, 0x31BDA8, 0x31ECC0]
    assert sites[0xF9A9] == [0x305E38]
    for pc in sites[0x239]:
        assert any("#0x590" in args for _, args in code(d, pc-32, pc).values())
    assert len(sites[0x239]) == 17
    assert {0x255520, 0x2E63D0}.issubset(sites[0x239])
    assert not any(0x2C68C0 <= pc < 0x2D8900 for pc in sites[0x239]+sites[0xF9A9])
    return {"secondary_reads": len(sites[0x239]), "secondary_setters": len(sites[0x28C3])}


def power_and_led(d):
    slot(d, LED, 0x48, 0x2E6814, 0x1151)
    slot(d, LED, 0xF8, 0x2E3940, 0x113A)
    slot(d, BLM, 0x48, 0x2CEFBC, 0x1151)
    slot(d, BLM, 0x40, 0x2CF178, 0x4E2C)
    slot(d, 0x87A088, 0x20, 0x2B2FF4, 0xFBA5)
    slot(d, 0x87A088, 0x28, 0x2B1ED4, 0x3884)
    assert (0x3D98-0x3CE8)//8 == 22 and (0x3DA0-0x3CE8)//8 == 23
    assert d.startswith(b"LED\0", 0x83D783)
    assert b"power_on_led" in d[0x83F9CA:0x83FA40]
    assert word(d, 0x3999C8) == 0x504000
    assert word(d, 0x39A520) == 0x584000
    verify(d, {
        0x31FD38: "adrp x16, #0x87a000", 0x31FD3C: "add x16, x16, #0x78",
        0x31FD40: "add x16, x16, #0x10", 0x31FD50: "str x16, [x0]",
        0x31FD58: "str x0, [x19, #0x3f38]", 0x32255C: "adrp x16, #0x87d000",
        0x322560: "add x16, x16, #0x2a8", 0x322564: "add x16, x16, #0x10",
        0x32257C: "str x0, [x19, #0x3da0]", 0x324EC0: "ldr x8, [x19, #0x3da0]",
        0x324EC8: "ldr x0, [x19, #0x3f38]", 0x324EE8: "ldr x8, [x16, #0x20]!",
        0x324EF0: "blraa x8, x16", 0x324EF4: "tbz w0, #0, #0x3252a0",
        0x324EF8: "ldr x8, [x19, #0x3da0]", 0x324EFC: "ldr x9, [x19, #0x3f38]",
        0x324F00: "str x9, [x8, #0x38]", 0x324F08: "ldr w9, [x9, #0x28]",
        0x324F0C: "str w9, [x8, #0x40]", 0x2B3004: "adrp x8, #0x39a000",
        0x2B3008: "ldr q0, [x8, #0x520]", 0x2B300C: "adrp x9, #0x399000",
        0x2B3014: "str q0, [sp, #0x10]", 0x2B3018: "ldr d0, [x9, #0x9c8]",
        0x2B3020: "add x8, x8, #0x783", 0x2B3030: "str d0, [sp, #0x20]", 0x2B303C: "mov x1, sp",
        0x2B304C: "bl #0x2b2024", 0x2B2040: "ldp q1, q0, [x1]", 0x2B2044: "ldp q2, q3, [x1, #0x20]",
        0x2B205C: "stur q2, [x0, #0x28]", 0x2B2060: "stur q0, [x0, #0x18]",
        0x333174: "mov w8, #0x3ce8", 0x333178: "mov x25, xzr", 0x33317C: "add x26, x19, x8",
        0x333184: "ldr x0, [x26, x25, lsl #3]", 0x3331A0: "ldr x8, [x16, #0x48]!",
        0x3331A4: "movk x16, #0x1151, lsl #48", 0x3331A8: "blraa x8, x16",
        0x3331AC: "tbz w0, #0, #0x33344c", 0x3331B0: "add x25, x25, #1", 0x3331B4: "cmp x25, #0x29",
        0x3331B8: "b.ne #0x333184", 0x333238: "mov x27, xzr", 0x333240: "ldr x0, [x26, x27, lsl #3]",
        0x333260: "ldr x8, [x16, #0x40]!", 0x333264: "movk x16, #0x4e2c, lsl #48",
        0x333268: "blraa x8, x16", 0x333274: "cmp x27, #0x29", 0x333278: "b.ne #0x333240",
        0x2CEFF4: "movk x16, #0x8a68, lsl #48", 0x2CEFFC: "tbnz w0, #0, #0x2cf0d4",
        0x2CF020: "strb wzr, [x19, #0xc0]", 0x2CF1A0: "bl #0x2c68c0", 0x2CF1A4: "cbz w0, #0x2cf3ec",
        0x2CF1A8: "tbnz w21, #0, #0x2cf3ec", 0x2CF3B8: "bl #0x2c8214",
        0x2CF3C4: "tbnz w8, #1, #0x2cf46c", 0x2CF474: "bl #0x2c8da0",
        0x2C8294: "ldrb w8, [x0, #0x1d0]", 0x2E6848: "ldr x8, [x16, #0xd8]!",
        0x2E684C: "movk x16, #0x8a68, lsl #48", 0x2E6854: "tbnz w0, #0, #0x2e6a18",
        0x2E6858: "ldrb w8, [x19, #0x44]", 0x2E6860: "b.ne #0x2e6a18",
        0x2E6A08: "ldr x8, [x16, #0xf8]!", 0x2E6A0C: "mov w2, #1",
        0x2E6A10: "movk x16, #0x113a, lsl #48", 0x2E6A14: "blraa x8, x16", 0x2E6A24: "mov w0, #1",
        0x2E6598: "mov w2, wzr", 0x31BD94: "mov w2, wzr", 0x31ECAC: "mov w2, wzr",
    })
    edges = cfg(d, 0x332D4C, 0x3334BC)
    mandatory(edges, 0x332D4C, 0x333268, 0x332D78, 0x333174, 0x3331B8, 0x333238)
    startup = cfg(d, 0x2E6814, 0x2E6A30)
    assert reachable(startup, 0x2E6854, 0x2E6A24, omit=0x2E6A14)
    assert reachable(startup, 0x2E6854, 0x2E6A14)
    # The base table need not be rewritten on each power-on.
    verify(d, {
        0x2E3964: "ldrb w8, [x0, #0x44]", 0x2E396C: "b.ne #0x2e655c", 0x2E3970: "mov w19, w2",
        0x2E3980: "cbz w2, #0x2e3a80", 0x2E39D8: "mov w2, #1", 0x2E39F0: "blraa x8, x16",
        0x2E3A18: "blraa x8, x16", 0x2E3A1C: "cbz w0, #0x2e3ad4", 0x2E3A7C: "b #0x2e655c",
        0x2E3AD0: "b #0x2e6558", 0x2E3B04: "ldr x22, [x20, #0x58]", 0x2E3B2C: "ldrb w8, [x22]",
        0x2E3B34: "b.ne #0x2e61e4", 0x2E3B3C: "ldr w26, [x20, #0x40]", 0x2E3B78: "cmp w24, #5",
        0x2E3B7C: "b.ne #0x2e61e4", 0x2E5718: "adrp x9, #0x9b5000", 0x2E571C: "ldr w2, [x9, #0x470]",
        0x2E5724: "mov w8, #0xb578", 0x2E5738: "blraa x9, x16", 0x2E5990: "ldr w2, [x9, #0x524]",
        0x2E5998: "mov w8, #0xb66c", 0x2E59BC: "ldr w2, [x9, #0x528]", 0x2E59C4: "mov w8, #0xb670",
        0x2E59DC: "mov w8, #0xb674", 0x2E59F0: "mov w25, #9", 0x2E5A24: "mov w8, #0xb698",
        0x2E5A38: "mov w25, #9", 0x2E5A70: "adrp x8, #0x9b5000", 0x2E5A74: "ldr w2, [x8, #0x574]",
        0x2E5A80: "mov w9, #0xb6bc", 0x2E5A90: "blraa x8, x16", 0x2E62B0: "ldrb w8, [x20, #0x48]",
        0x2E62C0: "orr w8, w10, w8, lsl #12", 0x2E62D0: "mov w9, #0xb574",
        0x2E62E8: "str w2, [x10, w8, uxtw]", 0x2E63B0: "ldr x0, [x20, #8]",
        0x2E63C4: "mov x17, #0x590", 0x2E63D0: "movk x16, #0x239, lsl #48",
        0x2E63D4: "blraa x8, x16", 0x2E63D8: "ldr w8, [x20, #0x40]", 0x2E63DC: "ldr w9, [x21, #0xc]",
        0x2E63E0: "mov w22, w0", 0x2E63E8: "add w8, w8, w9", 0x2E63EC: "mov w9, #0xb668",
        0x2E63F0: "add w1, w8, w9", 0x2E63F8: "str w0, [x10, w8, uxtw]",
        0x2E6478: "orr w2, w10, #0x8000", 0x2E64AC: "ldr w8, [x20, #0x40]",
        0x2E64B0: "mov w9, #0xb6bc", 0x2E64B4: "ldp w10, w12, [x21, #8]", 0x2E64C4: "cmp w22, #0",
        0x2E64CC: "ldr w10, [x9, w10, uxtw]", 0x2E64D0: "mov w11, #0x100",
        0x2E64D4: "csel w11, wzr, w11, ne", 0x2E64D8: "and w10, w10, #0xfffffeff",
        0x2E64DC: "orr w2, w10, w11", 0x2E64E8: "str w2, [x9, w8, uxtw]",
        0x2E652C: "ldr x0, [x20, #0x38]", 0x2E653C: "mov w2, #2", 0x2E654C: "ldr x8, [x16, #0x28]!",
        0x2E6554: "blraa x8, x16", 0x2B1F08: "mov w23, #0x10", 0x2B1F14: "mov w22, #2",
        0x2B1F18: "movk w22, #0xa, lsl #16", 0x2B1F7C: "ldr w8, [x20, #0x18]",
        0x2B1F88: "add w1, w8, #0x28", 0x2B1F8C: "blraaz x24", 0x2B1F9C: "add w1, w8, #0x40",
        0x2B1FA0: "blraaz x24", 0x2E7D44: "ldr w12, [x19, #0x22b0]", 0x2E7D50: "adrp x10, #0x9b5000",
        0x2E7D54: "str w12, [x10, #0x470]", 0x2E7FC0: "ldr w9, [x19, #0x2414]",
        0x2E7FC4: "adrp x10, #0x9b5000", 0x2E7FCC: "str w9, [x10, #0x574]",
    })
    p = cfg(d, 0x2E3940, 0x2E6580)
    mandatory(p, 0x2E3940, 0x2E6554, 0x2E39F0, 0x2E3A1C, 0x2E61E4, 0x2E62E8,
              0x2E63D4, 0x2E63F8, 0x2E64E8)
    assert reachable(p, 0x2E3B34, 0x2E63D4, omit=0x2E5738)
    assert not reachable(p, 0x2E3A80, 0x2E63D4)
    assert (word(d, 0x9B5470), word(d, 0x9B5574)) == (0x73CC7, 0x100)
    return {"preset": hex(0x504000+0xB668), "inverted_bit_8": hex(0x504000+0xB6BC),
            "gate_file_bit_13": (word(d, 0x9B5470) >> 13) & 1}


def thumb_program(d):
    parts = [struct.unpack_from("<III12xI", d, 0x87A148+i*32) for i in range(3)]
    assert parts == [(0x3E8C6C, 0x400000, 0x3D4, 0x2C), (0x3E9040, 0x400000, 0x7F12, 2),
                     (0x3F0F52, 0x400000, 0x130, 0xBB28)]
    led = bytearray()
    for i, (p, _, size, gap) in enumerate(parts):
        led.extend(d[p:p+size])
        if i < 2:
            led.extend(bytes(gap))
    assert word(led, 4) == 0x100401 and len(led) == 0x8444
    assert led[0x83AC] == 22
    m = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS)

    def read(pc):
        p = pc-0x100000
        _, size, op, args = next(m.disasm_lite(bytes(led[p:p+4]), pc))
        return (op+" "+args).strip(), pc+size

    # The direct paths enter the worker from a test of the separate LED bypass.
    checks = {
        0x10199C: "bl #0x10785e", 0x10785E: "movw ip, #0", 0x107862: "movt ip, #0x1000",
        0x107866: "movw r1, #0xb6bc", 0x10786A: "ldr.w r1, [ip, r1]", 0x10786E: "cmp r1, #0",
        0x107870: "beq.w #0x107b4c", 0x10787A: "movw fp, #0x8000", 0x107882: "movt fp, #0x4044",
        0x107B16: "movw r1, #0x3cc4", 0x107B1E: "str r0, [r1]", 0x107B20: "ldr.w r0, [fp, #8]",
        0x107B24: "movw r1, #0x3cc8", 0x107B2C: "str r0, [r1]", 0x107B2E: "movw r0, #0xba48",
        0x107B36: "movw r1, #0x3ccc", 0x107B42: "str r0, [r1]", 0x107B4C: "bx lr",
        0x107B88: "movw r1, #0x3ccc", 0x107B90: "ldr r3, [r1]", 0x107B92: "movw r1, #0x3cc4",
        0x107B9A: "ldr r1, [r1]", 0x107B9C: "cmp r3, #0", 0x107B9E: "it ne",
        0x107BA0: "mov r1, r3", 0x101A64: "it gt", 0x10188E: "it gt", 0x10774C: "it gt",
        0x101BD2: "mov r1, r5", 0x103D60: "movt r0, #1", 0x103DB8: "movt r0, #1",
        0x103DBC: "add.w r0, r0, #0x20000", 0x103DC0: "ands r0, r1", 0x103D9C: "movw r0, #0xffff",
        0x103DA0: "movt r0, #1", 0x103DA4: "add.w r0, r0, #0x20000", 0x107B5E: "it eq",
        0x107C32: "lsls r2, r2, #0x1b", 0x107F6A: "lsls r2, r2, #0x13",
        0x101094: "movw r1, #0xb574", 0x101168: "ldr r0, [r0, r1]", 0x10116A: "movw r1, #0xcd74",
        0x10116E: "ubfx r0, r0, #0xc, #1", 0x101172: "movt r1, #0x1000",
        0x101176: "strb r0, [r1]", 0x102044: "movw r0, #0xcd74", 0x10204C: "ldrb r0, [r0]",
        0x10204E: "cbz r0, #0x102060", 0x102064: "bl #0x1018c2",
        0x1018C2: "push {r4, r5, r6, r7, lr}", 0x101A4C: "bl #0x1065e2", 0x101A50: "mov r4, r0",
        0x101A54: "bl #0x1066a0", 0x101A58: "mov sl, r0", 0x101A5A: "movs r0, #3",
        0x101A5C: "mov r1, sl", 0x101A5E: "bl #0x103d10", 0x101A62: "cmp r4, sl",
        0x101A66: "mov sl, r4", 0x101A68: "movs r0, #4", 0x101A6A: "mov r1, sl",
        0x101A70: "bl #0x103d10", 0x1066E4: "add r0, sp, #4", 0x1066E8: "str r6, [sp, #4]",
        0x1066EA: "bl #0x107c8e", 0x1066FC: "ldr r1, [sp, #4]", 0x106780: "beq #0x1066e4",
        0x1067E0: "b #0x1066e4", 0x107C98: "movw r8, #0", 0x107C9C: "movt r8, #0x1000",
        0x107CA0: "movw r2, #0xb6bc", 0x107CA4: "ldr.w r2, [r8, r2]",
        0x107CA8: "lsls r2, r2, #0x17", 0x107CAA: "bpl.w #0x107f48",
        0x107CAE: "str r0, [sp, #0x18]", 0x107CB8: "movw r2, #0xb868",
        0x107CC2: "movw r2, #0xb888", 0x107D50: "movw r0, #0xb8c8", 0x107DC6: "movw r8, #0",
        0x107DCC: "movt r8, #0x1000", 0x107F36: "ldr r4, [sp, #0x18]",
        0x107F38: "mov.w r2, #0x116", 0x107F3C: "ldr r1, [r4]", 0x107F3E: "bl #0x107b84",
        0x107F42: "str r0, [r4]", 0x107F44: "str.w r0, [r8]", 0x107F48: "add sp, #0x24",
        0x107BAC: "uxtb.w lr, r2", 0x107BCE: "cbz r1, #0x107c20", 0x107BDA: "cmp r3, r1",
        0x107BE6: "smull r0, r4, r1, r0", 0x107BF0: "smull ip, r3, r1, ip",
        0x107C18: "add.w ip, r2, r0", 0x107C20: "mov r0, ip",
        0x101B52: "ldr r0, [r4, #8]", 0x101B54: "ldr r2, [r1, #4]", 0x101B60: "uxtb r0, r0",
        0x101B62: "mov r1, r6", 0x101B64: "bl #0x107656", 0x101B68: "mov r4, r0",
        0x101B6C: "mov r1, r4", 0x101B6E: "bl #0x106a98", 0x101BC4: "mov r1, r4",
        0x101BCC: "bl #0x10165a", 0x101BD0: "movs r0, #0xb", 0x101BD4: "bl #0x103d10",
        0x10765C: "movw ip, #0", 0x107660: "movt ip, #0x1000", 0x107664: "movw lr, #0xb578",
        0x107668: "ldr.w r4, [ip, lr]", 0x10766C: "lsls r4, r4, #0x12", 0x10766E: "bmi #0x10767e",
        0x107670: "movw r4, #0xb668", 0x107674: "ldr.w r4, [ip, r4]",
        0x107678: "lsls r4, r4, #0x1f", 0x10767A: "beq.w #0x1077a2",
        0x10767E: "ldr.w r4, [ip, lr]", 0x107686: "lsls r4, r4, #0x12", 0x10768C: "bmi #0x1076aa",
        0x10768E: "movw r2, #0xb668", 0x107692: "ldr.w r2, [ip, r2]",
        0x107696: "cbnz r0, #0x107708", 0x107698: "ands r0, r2, #1", 0x10769C: "beq #0x107708",
        0x1076A4: "lsl.w r0, r2, r0", 0x1076A8: "b #0x1076e4", 0x1076E4: "movw r2, #0xb66c",
        0x1076F2: "movw r0, #0xb670", 0x107706: "b #0x107718", 0x107718: "movw r1, #0x3cac",
        0x107722: "movw r8, #0x3ca8", 0x10772C: "bne #0x107798", 0x107738: "movw r3, #0xb674",
        0x10773C: "movw r6, #0xb698", 0x107744: "ldr.w r6, [r8]", 0x10774A: "cmp r2, r6",
        0x10774E: "mov r1, r3", 0x107766: "smull r2, r4, r4, r2",
        0x10776A: "smull r1, r6, r1, r6", 0x107794: "adds r2, r0, r1", 0x10779C: "mov r1, r2",
        0x10779E: "str.w r2, [r8]", 0x1077A2: "mov r0, r1",
        0x101664: "mov r8, r1", 0x101676: "mov.w r2, #0x184", 0x101686: "movw r0, #0xba4c",
        0x101784: "lsls.w r0, sl, #0x1e", 0x101788: "bpl.w #0x10189c",
        0x1017A4: "lsls r1, r1, #0x1d", 0x1017A6: "bmi #0x1017b4",
        0x1017BE: "smull r3, r6, r8, fp", 0x101888: "ldr.w r2, [sb, r1, lsl #2]",
        0x101890: "mov r2, r0", 0x101898: "cmp r1, #0x61", 0x10189C: "movw r1, #0x8120",
        0x1018A2: "movt r1, #0x4046", 0x1018AC: "bfc r2, #0x14, #0xc",
        0x1018B0: "str.w r2, [r1, r0, lsl #2]", 0x1018B6: "cmp r0, #0x61",
        0x1018B8: "bne #0x1018a8", 0x103D26: "tbb [pc, r2]", 0x103D5C: "movw r0, #0xffff",
        0x103D64: "add.w r0, r0, #0x20000", 0x103D68: "ands r0, r1", 0x103D6A: "movw r1, #0x9514",
        0x103D6E: "movt r1, #0x4047", 0x103D72: "str.w r0, [r1, #0x204]", 0x103DA8: "ands r0, r1",
        0x103DAA: "movw r1, #0x8104", 0x103DAE: "movt r1, #0x4046", 0x103DB2: "b #0x103e04",
        0x103DC2: "movw r1, #0x9514", 0x103DC6: "movt r1, #0x4047",
        0x103DCA: "str.w r0, [r1, #0x3f4]", 0x103DCE: "str.w r0, [r1, #0x3fc]",
        0x103E04: "str r0, [r1]",
    }
    for pc, expected in checks.items():
        assert read(pc)[0] == expected, (hex(pc), read(pc), expected)
    # Check actual TBB dispatches for the three scalar writes.
    branch_base = 0x103D2A
    for index, target in [(3, 0x103DB4), (4, 0x103D5C), (11, 0x103D9C)]:
        assert branch_base + 2*led[branch_base-0x100000+index] == target
    # The instruction texts above pin each destination and both channels
    # of the duplicated scalar output. Reconstruct addresses from operands.
    def imm(pc):
        return int(read(pc)[0].split("#")[-1].rstrip("]"), 0)

    def pair(pc):
        return imm(pc) | (imm(pc + 4) << 16)

    scalar = [pair(0x103DC2) + imm(0x103DCA), pair(0x103DC2) + imm(0x103DCE),
              pair(0x103D6A) + imm(0x103D72)]
    assert scalar == [0x40479908, 0x40479910, 0x40479718]
    assert pair(0x103DAA) == 0x40468104
    curve = imm(0x10189C) | imm(0x1018A2) << 16
    assert curve == 0x40468120 and imm(0x1018B6) == 97
    return {"thumb_entry": hex(word(led, 4)), "checks": len(checks),
            "bit8_scalar_writes": [hex(a) for a in scalar], "curve_start": hex(curve),
            "led_curve_points": imm(0x1018B6)}


def main():
    if not __debug__:
        raise RuntimeError("Use Python with assertions enabled.")
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    d = raw[4096:]
    print(json.dumps({"preset": host_preset(), "selectors": selector(d),
                      "power": power_and_led(d), "led": thumb_program(d),
                      "scope": "static only, no hardware adoption or active preset inferred"},
                     sort_keys=True))


if __name__ == "__main__":
    main()
