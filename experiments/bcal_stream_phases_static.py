"""J604 / 26D5036l. Order the run-mode requests and the BCAL stream accesses.

Static control-flow and operands only. No MMIO, firmware execution, mode
requests, calibration data extraction or simulation.
"""
import hashlib
import json
import struct

from bcal_boot_order_static import (
    BLM, DCP_PARTS, DISPLAY, MAIN, SECONDARY, calls, cfg, mandatory, reachable, slot,
)
from bcal_direction import dcp_file
from bcal_parser_identity_static import external_edges
from bcal_registration_static import code_refs
from pza_timing_override import code, verify, word
from pza_write_window_static import DIGEST


def fields(d):
    # Unscaled, register-indexed, vector and paired stores are outside this
    # census. Offsets alone never identify the base object.
    targets = {
        (8, 0x6380): [0x283430, 0x28E6E4, 0x295F28],
        (4, 0x3EB0): [0x30C71C, 0x3242C0, 0x333768],
        (4, 0x3EB4): [0x3037AC, 0x303800, 0x310188, 0x310260, 0x333A60],
        (4, 0x3EB8): [0x30B828, 0x30F4F0, 0x3337B0],
        (8, 0x3EB0): [], (8, 0x3EB8): [],
    }
    found = {k: [] for k in targets}
    for lo, hi in DCP_PARTS:
        for n, (v,) in enumerate(struct.iter_unpack("<I", d[lo:hi])):
            if v & 0xBFC00000 != 0xB9000000:
                continue
            width = 1 << (v >> 30)
            key = width, ((v >> 10) & 4095) * width
            if key in found:
                found[key].append(lo + 4*n)
    assert found == targets, found
    for args in (
        (DISPLAY, 0x8C8, 0x28E634, 0xB749), (MAIN, 0x38, 0x31ED78, 0x24BF),
        (MAIN, 0x30, 0x332D4C, 0xC1AA), (BLM, 0x120, 0x2C81D0, 0x714C),
        (BLM, 0x40, 0x2CF178, 0x4E2C), (MAIN, 0x4D0, 0x316294, 0x280F),
        (MAIN, 0x7C8, 0x30B674, 0x1397), (MAIN, 0x810, 0x261AEC, 0xBE3B),
        (MAIN, 0x10C8, 0x303710, 0x3B7B), (MAIN, 0xA28, 0x2767C4, 0xBEEE),
    ):
        slot(d, *args)
    verify(d, {
        0x2833CC: "bl #0x2ae54", 0x2833D4: "mov x20, x0", 0x2833E0: "stp xzr, xzr, [x20, #8]",
        0x283428: "str x0, [x20]", 0x283430: "str x20, [x19, #0x6380]",
        0x28E634: "ldr x0, [x0, #0x6380]", 0x28E638: "ret", 0x28E6E4: "str xzr, [x19, #0x6380]",
        0x295F28: "str xzr, [x19, #0x6380]", 0x2767C4: "ldr x0, [x0, #0x90]",
        0x2767D8: "mov x17, #0x8c8", 0x2767E4: "movk x16, #0xb749, lsl #48",
        0x2767E8: "braa x1, x16", 0x2FFA54: "ldr x20, [x19, #0x3d98]",
        0x2FFA5C: "ldr x0, [x19, #0x90]", 0x2FFA70: "mov x17, #0x8c8",
        0x2FFA7C: "movk x16, #0xb749, lsl #48", 0x2FFA80: "blraa x8, x16", 0x2FFA8C: "mov x1, x0",
        0x2FFA98: "ldr x3, [x16, #0x120]", 0x2FFABC: "movk x16, #0x714c, lsl #48",
        0x2FFAC0: "braa x3, x16", 0x2C81E0: "mov x19, x1", 0x2C81E8: "bl #0x2c8214",
    })
    return {hex(k): len(v) for (width, k), v in found.items() if v}


def power_order(d):
    cold = cfg(d, 0x283144, 0x2842F8)
    mandatory(cold, 0x283144, 0x283948, 0x283430, 0x283918, 0x283940)
    boot = cfg(d, 0x31ED78, 0x32684C)
    mandatory(boot, 0x31ED78, 0x325358, 0x31EF0C, 0x3242C0, 0x324D34, 0x324D94)
    power = cfg(d, 0x332D4C, 0x333640)
    mandatory(power, 0x332D4C, 0x333628, 0x332EFC, 0x332F58, 0x333410, 0x3334CC, 0x3334D4)
    # The loop can skip a module. Both successful routes request 2.
    assert reachable(power, 0x332D4C, 0x333628, omit=0x333268)
    mandatory(power, 0x332D4C, 0x333268, 0x332EFC)
    mandatory(power, 0x333268, 0x333628, 0x333410)
    assert not reachable(power, 0x333410, 0x333268)
    assert {p for p, dest in power.items() if 0x332F38 in dest} == {0x332F34, 0x3334D4, 0x333630}
    assert [p for p, (op, _) in code(d, 0x332D4C, 0x333640).items()
            if op.startswith("ret")] == [0x332F54]
    off = cfg(d, 0x31E888, 0x31ED78)
    mandatory(off, 0x31E888, 0x31EA78, 0x31E914)
    assert d.startswith(b"%s: transition to RM_PIO failed", 0x841D29)
    assert d.startswith(b"%s: transition to RM_Off failed", 0x841D63)
    assert d.startswith(b"will_power_off\0", 0x841D54)
    verify(d, {
        0x2838F8: "ldr x0, [x19, #0x6330]", 0x2838FC: "ldr x1, [x19, #0x6380]",
        0x283910: "ldr x8, [x16, #0x38]!", 0x283914: "movk x16, #0x24bf, lsl #48",
        0x283918: "blraa x8, x16", 0x28391C: "tbz w0, #0, #0x283b4c",
        0x283920: "ldr x0, [x19, #0x6330]", 0x283924: "ldr x1, [x19, #0x6380]",
        0x283938: "ldr x8, [x16, #0x30]!", 0x28393C: "movk x16, #0xc1aa, lsl #48",
        0x283940: "blraa x8, x16", 0x283944: "tbz w0, #0, #0x283b74",
        0x2902D4: "ldr x0, [x19, #0x6330]", 0x2902D8: "ldr x1, [x19, #0x6380]",
        0x2902EC: "ldr x8, [x16, #0x30]!", 0x2902F0: "movk x16, #0xc1aa, lsl #48",
        0x2902F4: "blraa x8, x16", 0x31EDAC: "mov x21, x1", 0x31EF0C: "str x21, [sp, #0x28]",
        0x3242C0: "str wzr, [x19, #0x3eb0]", 0x324D24: "ldr x1, [sp, #0x28]", 0x324D2C: "mov w2, #1",
        0x324D34: "bl #0x30b714", 0x324D38: "cbz w0, #0x324d94", 0x324D48: "adrp x3, #0x841000",
        0x324D58: "add x3, x3, #0xd29", 0x324D68: "bl #0x30938", 0x324D6C: "mov w0, wzr",
    })
    verify(d, {
        0x332D74: "mov x20, x1", 0x332EF4: "mov x1, x20", 0x332EF8: "mov w2, #1",
        0x332EFC: "bl #0x30b714", 0x332F00: "cbz w0, #0x332f58", 0x332F10: "adrp x3, #0x841000",
        0x332F20: "add x3, x3, #0xd29", 0x332F34: "mov w0, wzr",
        0x332F38: "ldp x29, x30, [sp, #0x80]", 0x332F54: "retab", 0x333244: "cbz x0, #0x333270",
        0x33324C: "mov x1, x20", 0x333260: "ldr x8, [x16, #0x40]!",
        0x333264: "movk x16, #0x4e2c, lsl #48", 0x333268: "blraa x8, x16",
        0x33326C: "tbz w0, #0, #0x333478", 0x2CF19C: "mov x20, x1", 0x2CF1A4: "cbz w0, #0x2cf3ec",
        0x2CF1A8: "tbnz w21, #0, #0x2cf3ec", 0x2CF3B4: "mov x1, x20", 0x2CF3B8: "bl #0x2c8214",
        0x333408: "mov x1, x20", 0x33340C: "mov w2, #2", 0x333410: "bl #0x30b714",
        0x333414: "cbz w0, #0x3334cc", 0x333448: "b #0x332f30", 0x3334D4: "cbz w0, #0x332f38",
        0x333628: "mov w0, #1", 0x33362C: "strb wzr, [x19, #0x268]", 0x333630: "b #0x332f38",
    })
    verify(d, {
        0x31E8B4: "mov x20, x1", 0x31E90C: "mov x1, x20", 0x31E910: "mov w2, #1",
        0x31E914: "bl #0x30b714", 0x31E918: "cbz w0, #0x31e948", 0x31E92C: "adrp x3, #0x841000",
        0x31E938: "add x3, x3, #0xd29", 0x31E944: "bl #0x30938", 0x31EA70: "mov x1, x20",
        0x31EA74: "mov w2, wzr", 0x31EA78: "bl #0x30b714", 0x31EA7C: "cbz w0, #0x31eaac",
        0x31EA90: "adrp x3, #0x841000", 0x31EA9C: "add x3, x3, #0xd63", 0x31EAA8: "bl #0x30938",
    })


def targets(d):
    callers, tags = calls(d, DCP_PARTS, (0x30B714, 0x30BB4C), (0x1397, 0x3B7B))
    assert callers == {
        0x30B714: [0x30B6DC, 0x310210, 0x310264, 0x31E914, 0x31EA78, 0x324D34, 0x332EFC, 0x333410],
        0x30BB4C: [0x30B880, 0x30B8E0, 0x30F558],
    }
    assert tags == {0x1397: [0x27FD38, 0x27FEA8, 0x290FA0, 0x303938, 0x335E2C],
                    0x3B7B: [0x33696C, 0x3369C8]}
    for p in tags[0x1397]:
        verify(d, {p - 12: "mov x17, #0x7c8", p - 8: "add x16, x16, x17",
                   p - 4: "ldr x8, [x16]", p + 4: "blraa x8, x16"})
    assert d.startswith(b"iomfb_force_normal_mode\0", 0x84095F)
    assert d.startswith(b"%s: set_target_run_mode failed", 0x838B12)
    prop = cfg(d, 0x30FFEC, 0x31029C)
    mandatory(prop, 0x30FFEC, 0x310210, 0x310188, 0x310190, 0x3101BC)
    assert reachable(prop, 0x310100, 0x310164)
    assert not reachable(prop, 0x310100, 0x310210)
    timings = cfg(d, 0x27F8E8, 0x27FF24)
    for site in (0x27FD3C, 0x27FEAC):
        mandatory(timings, 0x27F8E8, site, 0x27FAF8, 0x27FBB0, 0x27FBD4)
        assert not reachable(timings, site, 0x27FAF8)
    verify(d, {
        0x333768: "str wzr, [x19, #0x3eb0]", 0x3337AC: "mov w8, #-1",
        0x3337B0: "str w8, [x19, #0x3eb8]", 0x333A5C: "mov w9, #2",
        0x333A60: "str w9, [x19, #0x3eb4]", 0x261AEC: "mov w0, #1", 0x261AF0: "ret",
        0x303784: "ldr x8, [x16, #0x810]", 0x303794: "movk x17, #0xbe3b, lsl #48",
        0x303798: "blraa x8, x17", 0x30379C: "cmp w0, #0", 0x3037A0: "mov w8, #2",
        0x3037A4: "mov w9, #4", 0x3037A8: "csel w8, w9, w8, ne", 0x3037AC: "str w8, [x19, #0x3eb4]",
        0x3037B0: "bl #0x33b420", 0x3037B4: "cbz w0, #0x3037e8", 0x3037B8: "adrp x0, #0x840000",
        0x3037BC: "add x0, x0, #0x95f", 0x3037C8: "mov w21, #4", 0x3037CC: "bl #0x19fc0",
        0x3037D0: "cbz w0, #0x3037e8", 0x3037D4: "ldr w8, [sp, #0x18]", 0x3037D8: "cmp w8, #0",
        0x3037DC: "mov w8, #2", 0x3037E0: "csel w8, w8, w21, eq", 0x3037E4: "b #0x303800",
        0x3037E8: "ldr x8, [x19, #0x90]", 0x3037EC: "mov w9, #0x6b80", 0x3037F0: "add x8, x8, x9",
        0x3037F4: "ldr w8, [x8]", 0x3037F8: "cbz w8, #0x303804", 0x3037FC: "mov w8, #2",
        0x303800: "str w8, [x19, #0x3eb4]", 0x3038F8: "tbnz w0, #0, #0x303958",
        0x303908: "mov x17, #0xa28", 0x303914: "movk x16, #0xbeee, lsl #48",
        0x303918: "blraa x8, x16", 0x303920: "mov x1, x0", 0x303938: "movk x16, #0x1397, lsl #48",
        0x303940: "ldr w8, [x19, #0x3eb0]", 0x303948: "mov w1, #0x7c", 0x30394C: "cmp w8, #4",
        0x303950: "cset w2, eq", 0x303954: "bl #0x1a3664",
    })
    verify(d, {
        0x310048: "mov w1, #0x7c", 0x310058: "cmp w0, #0", 0x31005C: "mov w8, #2",
        0x310060: "mov w9, #4", 0x310064: "csel w25, w9, w8, ne",
        0x310068: "ldr w21, [x19, #0x3eb4]", 0x3100F4: "ldr w8, [x19, #0x3eb4]",
        0x3100F8: "cmp w8, w25", 0x3100FC: "b.ne #0x310108", 0x310100: "mov w23, wzr",
        0x310104: "b #0x310148", 0x31014C: "mov w0, w23", 0x310164: "retab",
        0x310184: "ldr w8, [x19, #0x3eb0]", 0x310188: "str w25, [x19, #0x3eb4]",
        0x31018C: "cmp w8, #2", 0x310190: "b.lo #0x310100", 0x3101BC: "cbz w0, #0x310100",
        0x310204: "ldr w2, [x19, #0x3eb4]", 0x310210: "bl #0x30b714", 0x310248: "cbz w22, #0x310148",
        0x31024C: "cmp w21, #2", 0x310250: "b.lo #0x310268", 0x31025C: "mov w2, w21",
        0x310260: "str w21, [x19, #0x3eb4]", 0x310264: "bl #0x30b714",
        0x30B684: "ldr w2, [x0, #0x3eb4]", 0x30B690: "cmp w2, #4", 0x30B694: "b.ne #0x30b6c8",
        0x30B6C0: "cbz w0, #0x30b6e0", 0x30B6C4: "ldr w2, [x19, #0x3eb4]", 0x30B6DC: "b #0x30b714",
        0x30B828: "str w19, [x20, #0x3eb8]", 0x30F4DC: "ldr w21, [x0, #0x3eb8]",
        0x30F4EC: "mov w8, #-1", 0x30F4F0: "str w8, [x19, #0x3eb8]", 0x30F554: "mov w2, w21",
        0x30F558: "bl #0x30bb4c",
    })
    verify(d, {
        0x290318: "cbz w0, #0x29037c", 0x290344: "tbnz w0, #0, #0x29037c", 0x29034C: "mov w1, #1",
        0x290350: "bl #0x27f8e8", 0x290F7C: "ldr x0, [x19, #0x6330]",
        0x290F80: "ldr x1, [x19, #0x6380]", 0x290FA8: "cbz w0, #0x291680", 0x27F908: "mov w20, w1",
        0x27FACC: "ldr x0, [x19, #0x6330]", 0x27FAD0: "ldr x1, [x19, #0x6380]",
        0x27FAD4: "mov w2, w20", 0x27FAE8: "mov x17, #0x4d0", 0x27FAF4: "movk x16, #0x280f, lsl #48",
        0x27FAF8: "blraa x8, x16", 0x27FD14: "ldr x0, [x19, #0x6330]",
        0x27FD18: "ldr x1, [x19, #0x6380]", 0x27FE84: "ldr x0, [x19, #0x6330]",
        0x27FE88: "ldr x1, [x19, #0x6380]",
    })
    return [hex(p + 4) for p in tags[0x1397]]


def tagged_slots(d, tag):
    marker = struct.pack("<I", 0x80110000 | tag)
    pos = d.find(marker)
    slots = {}
    while pos >= 0:
        if pos >= 4:
            slots[pos - 4] = word(d, pos - 4)
        pos = d.find(marker, pos + 1)
    return slots


def wake_routes(d):
    # Rule out a direct branch into the middle of the timing or wake path.
    bounds = ((0x28F218, 0x291AF4), (0x27F8E8, 0x27FF24))
    assert external_edges(d, bounds) == {
        pc: 0x27F8E8 for pc in (0x27F5C4, 0x290350, 0x290B90, 0x2916B0)
    }
    addresses = {p for a, b in bounds for p in range(a, b, 4)}
    assert not any(code_refs(d, addresses).values())
    for a, b in bounds:
        for op, arg in code(d, a, b).values():
            assert not op.startswith("br")
            assert op != "bl" or not a <= int(arg.split("#")[-1], 0) < b
    entries = {pc: word(d, pc) for pc in range(DCP_PARTS[-1][1], len(d)-7, 4)
               if word(d, pc) in addresses and word(d, pc + 4) >> 16 == 0x8011}
    assert entries == {0x8A29F8: 0x28F218}
    slot(d, DISPLAY, 0x818, 0x28F218, 0x2A95)
    slot(d, DISPLAY, 0xA30, 0x27F4B4, 0xB415)
    slot(d, SECONDARY, 0x4B0, 0x25D680, 0x28AF)
    slot(d, SECONDARY, 0x748, 0x2FE054, 0x614E)
    slot(d, SECONDARY, 0x778, 0x2FDC20, 0x8F6A)
    # All three encoded slots with this discriminator point to the same leaf.
    slots = tagged_slots(d, 0x28AF)
    assert slots == {pc: 0x25D680 for pc in (0x877E08, 0x8809F0, 0x89D3D0)}
    verify(d, {
        0x25D680: "mov w0, wzr", 0x25D684: "ret", 0x29031C: "ldr x0, [x19, #0x6330]",
        0x290320: "ldr x16, [x0, #0x10]!", 0x290330: "mov x17, #0x4b0",
        0x29033C: "movk x16, #0x28af, lsl #48", 0x290340: "blraa x8, x16",
        0x290344: "tbnz w0, #0, #0x29037c", 0x2904EC: "ldr x0, [x19, #0x6330]",
        0x2904F0: "ldr x16, [x0, #0x10]!", 0x290500: "mov x17, #0x4b0",
        0x29050C: "movk x16, #0x28af, lsl #48", 0x290510: "blraa x8, x16",
        0x290514: "cbz w0, #0x290d6c", 0x290D6C: "ldr x16, [x19]", 0x290D70: "mov x0, x19",
        0x290D74: "mov w1, wzr", 0x290D84: "mov x17, #0xa30", 0x290D90: "movk x16, #0xb415, lsl #48",
        0x290D94: "blraa x8, x16", 0x290D98: "b #0x290fdc", 0x290FA4: "blraa x8, x16",
        0x290FA8: "cbz w0, #0x291680", 0x2916AC: "mov w1, #1", 0x2916B0: "bl #0x27f8e8",
        0x290B8C: "mov w1, wzr", 0x290B90: "bl #0x27f8e8",
    })
    verify(d, {
        0x27F4E0: "tbnz w1, #0, #0x27f4f0", 0x27F4E8: "ldar w8, [x8]",
        0x27F4EC: "cbnz w8, #0x27f734", 0x27F510: "cbz w0, #0x27f674", 0x27F544: "cbz w8, #0x27f5ec",
        0x27F5C0: "mov w1, #1", 0x27F5C4: "bl #0x27f8e8", 0x27F654: "ldr x9, [x16, #0x818]",
        0x27F66C: "movk x17, #0x2a95, lsl #48", 0x27F670: "blraa x9, x17",
        0x27FBAC: "tbz w20, #0, #0x27fda0", 0x27FBC4: "mov x17, #0x748",
        0x27FBD0: "movk x16, #0x614e, lsl #48", 0x27FBD4: "blraa x8, x16",
        0x27FBD8: "tbnz w0, #0, #0x27fc08", 0x27FBF0: "mov x17, #0x778",
        0x27FBFC: "movk x16, #0x8f6a, lsl #48", 0x27FC00: "blraa x8, x16",
        0x27FC04: "cbz w0, #0x27fe68", 0x27FD10: "cbz w8, #0x27fde4", 0x27FE78: "b.ne #0x27fe84",
        0x27FE80: "bl #0x28105c", 0x2FE054: "add x8, x0, #0x16, lsl #12",
        0x2FE058: "add x8, x8, #0xfa0", 0x2FE05C: "ldrb w0, [x8]",
        0x2FDC20: "add x8, x0, #0x16, lsl #12", 0x2FDC24: "add x8, x8, #0xff1",
        0x2FDC28: "ldrb w0, [x8]",
    })
    # Before resolving the two identical virtual calls, the graph allows
    # both edges. Check the nonzero edge is actually necessary, then drop it.
    wake = cfg(d, *bounds[0])
    mandatory(wake, 0x28F218, 0x290350, 0x2902F4, 0x290340)
    for site in (0x290FA4, 0x2916B0):
        mandatory(wake, 0x28F218, site, 0x290510, 0x290514, 0x290518)
    assert {p for p, edges in wake.items() if 0x290514 in edges} == {0x290510}
    assert wake[0x290514] == {0x290D6C, 0x290518}
    assert wake[0x290344] == {0x290348, 0x29037C}
    wake[0x290514] = {0x290D6C}
    wake[0x290344] = {0x290348}
    for site in (0x290FA4, 0x2916B0):
        assert not reachable(wake, 0x28F218, site)
    for site in (0x290350, 0x290D94):
        assert reachable(wake, 0x2902F4, site)
    assert not reachable(wake, 0x2902F4, 0x290B90)
    assert reachable(wake, 0x28F218, 0x290B90)
    assert reachable(wake, 0x2902F4, 0x291670, omit=0x290350)
    power = cfg(d, 0x332D4C, 0x333640)
    mandatory(power, 0x332D4C, 0x333210, 0x3331E8, 0x3331EC)
    verify(d, {
        0x3331BC: "ldr x8, [x19, #0xf8]", 0x3331C0: "cbz x8, #0x333214",
        0x3331C8: "ldr x16, [x0, #0x10]!", 0x3331D8: "mov x17, #0x4b0",
        0x3331E4: "movk x16, #0x28af, lsl #48", 0x3331E8: "blraa x8, x16",
        0x3331EC: "cbz w0, #0x333214", 0x333210: "blraa x8, x16", 0x333214: "ldr x16, [x19]",
        0x333220: "mov x17, #0x158", 0x333230: "blraa x8, x16",
    })
    power[0x3331EC] = {0x333214}
    assert not reachable(power, 0x332D4C, 0x333210)
    assert reachable(power, 0x332D4C, 0x333268)
    return {"constant_zero_slots": [hex(p) for p in slots],
            "unreachable_via_checked_entries": ["0x290fa4", "0x2916b0", "0x333210"]}


def control(d):
    # Limits are register-stream-relative, not physical bus addresses.
    regular = cfg(d, 0x2C8214, 0x2C8DA0)
    mandatory(regular, 0x2C8214, 0x2C8D7C, 0x2C8560, 0x2C8C94, 0x2C8D1C)
    assert not reachable(regular, 0x2C8C94, 0x2C8560)
    assert not reachable(regular, 0x2C8D1C, 0x2C8C94)
    verify(d, {
        0x30B73C: "ldr w26, [x0, #0x3eb0]", 0x30B740: "mov w19, w2", 0x30B748: "mov x22, x1",
        0x30B810: "ldr w24, [x20, #0x3eb0]", 0x30B814: "cmp w24, w19", 0x30B818: "b.ne #0x30b824",
        0x30B81C: "mov w22, wzr", 0x30B820: "b #0x30b944", 0x30B830: "cmp w19, #4",
        0x30B834: "b.eq #0x30b88c", 0x30B838: "cmp w24, #4", 0x30B83C: "b.eq #0x30b88c",
        0x30B878: "mov x1, x22", 0x30B87C: "mov w2, w19", 0x30B880: "bl #0x30bb4c",
        0x30B884: "mov w22, w0", 0x30B894: "cmp w19, #4", 0x30B898: "b.ne #0x30b9bc",
        0x30B8DC: "mov w2, #2", 0x30B8E0: "bl #0x30bb4c", 0x30B994: "mov w0, w22",
        0x30BA4C: "ldr w8, [x20, #0x3eb0]", 0x30BA50: "cmp w8, w19", 0x30BA54: "b.eq #0x30bab4",
        0x30BB34: "mov w22, #-0x7ffffff1", 0x30BB84: "mov x20, x1", 0x30BB90: "mov w21, w2",
        0x30BBA4: "ldr w26, [x22, #0x3eb0]", 0x30BBA8: "cmp w26, w21", 0x30BBAC: "b.ne #0x30bcb0",
        0x30BCB4: "movi v8.2s, #1, lsl #24", 0x30BCC4: "cmp w21, #3", 0x30BCCC: "mov w8, #2",
        0x30BCD0: "csinc w9, w21, wzr, eq", 0x30BCD4: "csel w8, w8, w21, eq",
        0x30BCDC: "stp w8, w9, [sp, #0x38]", 0x30BCE0: "mov w8, w26", 0x30BCE8: "mov w26, w21",
        0x30BCF4: "cmp w8, #1", 0x30BCF8: "b.gt #0x30bd14", 0x30BD04: "cmp w8, #1",
        0x30BD08: "b.ne #0x30bd2c", 0x30BD0C: "ldr w26, [sp, #0x38]", 0x30BD2C: "mov w26, #1",
        0x30BD8C: "ldr w8, [x22, #0x3eb0]", 0x30BD90: "orr w8, w26, w8, lsl #4",
        0x30BDA4: "cmp w8, #1", 0x30BDA8: "b.eq #0x30c400", 0x30BDAC: "cmp w8, #0x10",
        0x30BDB0: "b.eq #0x30c71c", 0x30BDC0: "cmp w8, #0x21", 0x30BDC4: "b.eq #0x30c408",
        0x30BDF4: "cmp w8, #0x12", 0x30BDF8: "b.eq #0x30c414", 0x30C400: "str d8, [x20, #8]",
        0x30C404: "b #0x30c71c", 0x30C408: "mov w8, #0x1000000", 0x30C40C: "str w8, [x20, #8]",
        0x30C410: "b #0x30c71c", 0x30C414: "str wzr, [x20, #8]", 0x30C418: "b #0x30c71c",
        0x30C71C: "str w26, [x22, #0x3eb0]", 0x30C720: "cmp w26, w21", 0x30C724: "b.ne #0x30bce0",
    })
    verify(d, {
        0x2C8264: "mov w28, #0x4010", 0x2C8268: "movk w28, #0x6b, lsl #16", 0x2C8274: "mov x19, x1",
        0x2C8294: "ldrb w8, [x0, #0x1d0]", 0x2C82B8: "mov w11, #0x34", 0x2C82BC: "mul w11, w8, w11",
        0x2C82CC: "add w10, w11, w8, lsl #3", 0x2C8304: "ldrb w8, [x20, #0x1d0]",
        0x2C8308: "tbz w8, #0, #0x2c8314", 0x2C8310: "cbnz w8, #0x2c8358",
        0x2C8314: "ldr w8, [x19, #0xc]", 0x2C8318: "mov w10, #0x3624", 0x2C831C: "add w8, w28, w8",
        0x2C8320: "add w1, w8, #0x2b4", 0x2C832C: "str w10, [x8, w9, uxtw]",
        0x2C8550: "ldr w8, [x19, #0xc]", 0x2C8554: "ldr x9, [x19]", 0x2C8558: "add w1, w8, w28",
        0x2C855C: "and w8, w1, #0xfffffffc", 0x2C8560: "str w21, [x9, w8, uxtw]",
        0x2C8C84: "ldr w8, [x19, #8]", 0x2C8C88: "ldr x9, [x19]", 0x2C8C8C: "add w8, w8, w28",
        0x2C8C90: "and w8, w8, #0xfffffffc", 0x2C8C94: "ldr w20, [x9, w8, uxtw]",
        0x2C8D00: "and w9, w20, #0xff9fffff", 0x2C8D04: "ldr w10, [x19, #0xc]",
        0x2C8D08: "orr w9, w9, w8, lsl #21", 0x2C8D0C: "orr w2, w9, w8, lsl #22",
        0x2C8D10: "ldr x8, [x19]", 0x2C8D14: "add w1, w10, w28", 0x2C8D18: "and w9, w1, #0xfffffffc",
        0x2C8D1C: "str w2, [x8, w9, uxtw]",
    })
    assert 0xFF9FFFFF & 0x3C == 0x3C
    ctrl, offset = 0x6B4010, 0x1000000
    return {"after_0_to_1": [hex(ctrl + offset)] * 3,
            "after_0_to_1_to_2": [hex(ctrl + offset), hex(ctrl), hex(ctrl + offset)]}


def host_modes(d):
    """Bind the mode-related AP calls to DCP handlers, without issuing them."""
    from bcal_hibernate_static import (
        BASE, DIGEST as KERNEL_SHA, boot_image, inspect, pointer, stub, verify as kverify,
    )
    kernel = boot_image()
    symbols, regions = inspect(kernel)
    for site, dest, label in ((0x9B404BC, 0xAE8689C, "DCPLink3rpc"),
                              (0x9B3FC6C, 0xAEA0244, "iomfb_status_from_link")):
        stub(kernel, site, dest)
        assert label in symbols[dest]
    assert "UPPipeAP_H16GSC9late_initEv" in symbols[0x9B1524C]
    assert "UPPipeAP_H16GSC" in symbols[0x8279060]
    pointer(kernel, 0x8279470, 0x9B11C3C, 0xF983)
    kverify(kernel, {
        0x9B1545C: "mov w1, #1", 0x9B15480: "b #0x9b1150c",
        0x9B11538: "sturb w1, [x29, #-4]", 0x9B11558: "sub x2, x29, #4",
        0x9B11568: "mov w3, #4", 0x9B1156C: "mov w5, #4",
        0x9B11574: "bl #0x9b404bc", 0x9B1157C: "and w0, w8, #1",
        0x9B11C18: "mov x4, #0", 0x9B11C1C: "mov w5, #0", 0x9B11C38: "b #0x9b404bc",
        0x9B11C94: "ldur w0, [x29, #-4]", 0x9B11C98: "bl #0x9b3fc6c",
    })
    direct, tag_sites = {0x9B1150C: [], 0x9B11C3C: []}, []
    for lo, hi in regions:
        for n, (v,) in enumerate(struct.iter_unpack("<I", kernel[lo-BASE:hi-BASE])):
            p = lo + 4*n
            if v & 0x7C000000 == 0x14000000:
                dest = p + 4*(((v & 0x3FFFFFF) ^ 0x2000000) - 0x2000000)
                if dest in direct:
                    direct[dest].append(p)
            if v & 0xFFE00000 == 0xF2E00000 and (v >> 5) & 65535 == 0xF983:
                tag_sites.append(p)
    assert direct == {0x9B1150C: [0x9B15480], 0x9B11C3C: []} and not tag_sites

    # Each entry checks a named AP wrapper, its tag construction, a signed
    # relative jump-table entry, and the destination formed by the DCP thunk.
    rows = {
        "A000": (0x9B1150C, 0x9B11560, "late_init_signal", 0x1A013C, 0x3368EC),
        "A014": (0x9B11AA4, 0x9B11AE0, "is_run_mode_change_pending", 0x1A0544, 0x336024),
        "A015": (0x9B11B10, 0x9B11B4C, "ready_for_run_mode_change", 0x1A0694, 0x335F84),
        "A017": (0x9B11BDC, 0x9B11C08, "emergency_shutdown_normal_mode", 0x1A0654, 0x335E54),
        "A018": (0x9B11C3C, 0x9B11C78, "set_target_run_mode", 0x1A06B4, 0x335DB4),
    }
    for tag, (entry, p, name, thunk, dest) in rows.items():
        assert "UPPipeAP_H16GSC" in symbols[entry] and name in symbols[entry]
        top, bottom = struct.unpack(">HH", tag.encode("ascii"))
        kverify(kernel, {p: f"mov w1, #{bottom:#x}", p+4: f"movk w1, #{top:#x}, lsl #16"})
        # Also count forward adjacent tag loads into the DCPLink opcode argument.
        pattern = struct.pack("<II", 0x52800001 | (bottom << 5), 0x72A00001 | (top << 5))
        assert [addr for lo, hi in regions for addr in range(lo, hi - 4, 4)
                if kernel.startswith(pattern, addr - BASE)] == [p]
        if tag != "A000":
            kverify(kernel, {p+8: "mov x2, #0", p+12: "mov w3, #0"})
        if tag in ("A014", "A015", "A018"):
            kverify(kernel, {p+16: "mov w5, #4", p+24: "bl #0x9b404bc"})
        origin, table = ((0x1A0130, 0x1A0FC8) if tag == "A000" else (0x19FFBC, 0x1A0FF0))
        delta, = struct.unpack_from("<i", d, table + 4*int(tag[-1]))
        assert origin + delta == thunk
        verify(d, {
            thunk: f"adrp x16, #{dest & ~4095:#x}",
            thunk+4: f"add x16, x16, #{dest & 4095:#x}",
            thunk+12: "b #0x1a08b0",
        })
    verify(d, {
        0x19FE48: "ldr w23, [x8]", 0x19FE4C: "mov w8, #0xcfd0",
        0x19FE50: "movk w8, #0xbecd, lsl #16", 0x19FE54: "add w9, w23, w8",
        0x19FE5C: "add w9, w9, #0x20, lsl #12", 0x19FE60: "lsr w9, w9, #0x10",
        0x19FE64: "cbnz w9, #0x19fee0", 0x19FE6C: "mov w8, #0x322f",
        0x19FE70: "movk w8, #0x4130, lsl #16", 0x19FE74: "cmp w23, w8", 0x19FE78: "b.le #0x19ff80",
        0x19FF80: "mov w8, #0xcfd0", 0x19FF84: "movk w8, #0xbecf, lsl #16",
        0x19FF88: "add w16, w23, w8", 0x19FF8C: "cmp w16, #9", 0x19FF90: "b.ls #0x1a011c",
        0x19FF94: "mov w8, #0xced0", 0x19FF98: "movk w8, #0xbecf, lsl #16",
        0x19FF9C: "add w16, w23, w8", 0x19FFA0: "cmp w16, #9", 0x19FFA4: "b.hi #0x1a08b4",
        0x19FFB0: "adrp x17, #0x1a0000", 0x19FFB4: "add x17, x17, #0xff0",
        0x19FFB8: "ldrsw x16, [x17, x16, lsl #2]", 0x19FFBC: "adr x17, #0x19ffbc",
        0x19FFC0: "add x16, x17, x16", 0x19FFC4: "br x16", 0x1A0124: "adrp x17, #0x1a0000",
        0x1A0128: "add x17, x17, #0xfc8", 0x1A012C: "ldrsw x16, [x17, x16, lsl #2]",
        0x1A0130: "adr x17, #0x1a0130", 0x1A0134: "add x16, x17, x16", 0x1A0138: "br x16",
        0x1A08B0: "mov x24, x16", 0x1A090C: "mov w3, w21", 0x1A0910: "mov w5, w22",
        0x1A0914: "blraaz x24",
    })
    for off, dest, tag in ((0x7B0, 0x30F5C4, 0xDC72), (0x7B8, 0x30F4AC, 0x3C99),
                           (0x850, 0x261ACC, 0xBA55), (0x870, 0x261A14, 0x8DDC),
                           (0xAD8, 0x26048C, 0x269E)):
        slot(d, MAIN, off, dest, tag)
    slot(d, SECONDARY, 0xE0, 0x301B88, 0x7C6B)
    slot(d, DISPLAY, 0x530, 0x2960F0, 0xFC49)
    verify(d, {
        0x3368EC: "cmp w3, #4", 0x3368F0: "b.hs #0x3368fc", 0x336928: "ldr w8, [x2]",
        0x336938: "adrp x9, #0xb33000", 0x33693C: "ldr x0, [x9, #0x670]", 0x336944: "and w1, w8, #1",
        0x336960: "mov x17, #0x10c8", 0x33696C: "movk x16, #0x3b7b, lsl #48",
        0x336970: "blraa x9, x16", 0x3369A8: "ldrb w1, [x2]", 0x3369BC: "mov x17, #0x10c8",
        0x3369C8: "movk x16, #0x3b7b, lsl #48", 0x3369CC: "blraa x8, x16",
        0x303730: "mov w8, #0x3f6a", 0x303734: "add x8, x0, x8", 0x30373C: "strb w1, [x8]",
        0x3038E4: "mov x17, #0x870", 0x3038F0: "movk x16, #0x8ddc, lsl #48",
        0x3038F4: "blraa x8, x16", 0x3038F8: "tbnz w0, #0, #0x303958", 0x30393C: "blraa x8, x16",
        0x261A28: "ldr x16, [x0, #0x10]!", 0x261A38: "ldr x8, [x16, #0xe0]!",
        0x261A3C: "movk x16, #0x7c6b, lsl #48", 0x261A44: "tbz w0, #0, #0x261a58",
        0x261A4C: "mov w0, #1", 0x261A6C: "mov x17, #0xad8", 0x261A84: "movk x16, #0x269e, lsl #48",
        0x301B88: "mov w8, #0x3f53", 0x301B8C: "add x8, x0, x8", 0x301B90: "ldrb w0, [x8]",
        0x26048C: "ldr x8, [x0, #0x90]", 0x260490: "mov w9, #0x4775", 0x260494: "add x8, x8, x9",
        0x260498: "ldrb w0, [x8]",
    })
    verify(d, {
        0x336024: "cmp w5, #4", 0x336060: "mov x17, #0x7b0", 0x33606C: "movk x16, #0xdc72, lsl #48",
        0x336070: "blraa x8, x16", 0x336080: "strb w8, [x19]", 0x30F5C4: "mov w8, #0x3f61",
        0x30F5C8: "add x8, x0, x8", 0x30F5CC: "ldrb w0, [x8]", 0x335F84: "cmp w5, #4",
        0x335FF0: "mov x17, #0x7b8", 0x335FFC: "movk x16, #0x3c99, lsl #48",
        0x336000: "blraa x8, x16", 0x336004: "bl #0x1de370", 0x30F4AC: "mov w8, #0x3f61",
        0x30F4B4: "ldrb w8, [x8]", 0x30F4B8: "cmp w8, #1", 0x30F4BC: "b.ne #0x30f598",
        0x30F4DC: "ldr w21, [x0, #0x3eb8]", 0x30F4E4: "cmn w21, #1", 0x30F4E8: "b.eq #0x30f5a4",
        0x30F4EC: "mov w8, #-1", 0x30F4F0: "str w8, [x19, #0x3eb8]", 0x30F554: "mov w2, w21",
        0x30F558: "bl #0x30bb4c", 0x30F55C: "cbz w0, #0x30f584", 0x30F580: "bl #0x30938",
        0x30F58C: "bl #0x2cb9c", 0x30F590: "mov w0, wzr", 0x335E80: "mov x17, #0xa28",
        0x335E8C: "movk x16, #0xbeee, lsl #48", 0x335E90: "blraa x8, x16",
        0x335EAC: "mov x17, #0x850", 0x335EB8: "movk x16, #0xba55, lsl #48",
        0x335EBC: "blraa x8, x16", 0x261ACC: "ret",
    })
    verify(d, {
        0x335DB4: "cmp w5, #4", 0x335DB8: "b.hs #0x335dc4", 0x335DD4: "adrp x8, #0xb33000",
        0x335DD8: "ldr x20, [x8, #0x670]", 0x335DDC: "mov x19, x4", 0x335DF4: "mov x17, #0xa28",
        0x335E00: "movk x16, #0xbeee, lsl #48", 0x335E04: "blraa x8, x16", 0x335E0C: "mov x1, x0",
        0x335E20: "mov x17, #0x7c8", 0x335E2C: "movk x16, #0x1397, lsl #48",
        0x335E30: "blraa x8, x16", 0x335E34: "bl #0x1de370", 0x335E40: "mov w0, wzr",
        0x335E44: "str w8, [x19]", 0x30B684: "ldr w2, [x0, #0x3eb4]", 0x30B690: "cmp w2, #4",
        0x30B694: "b.ne #0x30b6c8", 0x30B698: "ldr x0, [x19, #0x90]", 0x30B6AC: "mov x17, #0x530",
        0x30B6B8: "movk x16, #0xfc49, lsl #48", 0x30B6BC: "blraa x8, x16",
        0x30B6C0: "cbz w0, #0x30b6e0", 0x30B6C4: "ldr w2, [x19, #0x3eb4]", 0x30B6DC: "b #0x30b714",
        0x30B6E4: "adrp x3, #0x842000", 0x30B6F0: "add x3, x3, #0x996", 0x30B704: "mov w0, #0xa",
        0x30B708: "movk w0, #0x8000, lsl #16", 0x2960F0: "mov w8, #0x6101",
        0x2960F4: "add x8, x0, x8", 0x2960F8: "ldrb w0, [x8]", 0x2960FC: "ret",
        0x27F904: "mov w8, #0x60ed", 0x27F908: "mov w20, w1", 0x27F910: "add x24, x0, x8",
        0x27F914: "strb w1, [x24, #0x14]", 0x27F918: "cbz w1, #0x27facc",
        0x3101A8: "mov x17, #0x530", 0x3101B4: "movk x16, #0xfc49, lsl #48",
        0x3101B8: "blraa x8, x16", 0x3101BC: "cbz w0, #0x310100",
    })
    assert tagged_slots(d, 0xBA55) == {p: 0x261ACC for p in (0x8772F0, 0x87FA00, 0x89C8C8)}
    assert tagged_slots(d, 0x1397) == {0x877268: 0x261B74, 0x87F978: 0x30B674, 0x89C840: 0x261B74}
    assert tagged_slots(d, 0x3B7B) == {0x880278: 0x303710}
    verify(d, {0x261B74: "mov w0, #0xb", 0x261B78: "movk w0, #0x8000, lsl #16",
               0x261B7C: "ret"})
    assert d.startswith(b"IOMFB Cannot switch to normal mode without timings enabled", 0x842996)
    ready = cfg(d, 0x30F4AC, 0x30F5C4)
    mandatory(ready, 0x30F4AC, 0x30F558, 0x30F4B4, 0x30F4DC, 0x30F4F0)
    mandatory(ready, 0x30F580, 0x30F5C0, 0x30F590)
    mandatory(ready, 0x30F584, 0x30F5C0, 0x30F590)
    assert 0x60ED + 0x14 == 0x6101 and 0x10 + 0x3F53 == 0x3F63
    timings = cfg(d, 0x27F8E8, 0x27FF24)
    mandatory(timings, 0x27F8E8, 0x27FAF8, 0x27F914)
    assert not reachable(timings, 0x27FAF8, 0x27F914)
    return {"kernel_sha256": KERNEL_SHA, "methods": {t: r[2] for t, r in rows.items()},
            "A018_input_bytes": 0, "A018_runtime_call": "unmeasured"}


def main():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled.")
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    d = raw[4096:]
    counts = fields(d)
    power_order(d)
    print(json.dumps({"check": "PASS", "static_only": True, "dcp_sha256": DIGEST,
                      "literal_store_counts": counts, "target_call_sites_before_pruning": targets(d),
                      "wake": wake_routes(d), "host": host_modes(d),
                      "relative_write_read_write_if_unchanged": control(d),
                      "hardware_adoption": "unmeasured"}, indent=2))


if __name__ == "__main__":
    main()
