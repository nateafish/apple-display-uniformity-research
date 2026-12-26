"""J604 iBoot 26D5036l. Identify the ADCL provider, fallback and exported fields.

Only the staged iBoot image is opened. No live device tree, panel identifiers,
payloads, registers, firmware execution or synthetic calibration inputs.
"""
import hashlib
import json
import struct

from bcal_boot_order_static import IBOOT_DIGEST, calls, cfg, mandatory, reachable
from bcal_direction import dcp_file
from pza_timing_override import code, verify, word


def provider(ib):
    base, = struct.unpack_from("<Q", ib, 0x380)
    early, late = 0x1D0990, 0x1D7548
    for header, key, n, first in [(early, 0x2007C00, 8, 0x284128), (late, 0x2007D00, 0, 0x24E2F0)]:
        assert word(ib, header) == key
        assert ib.count(struct.pack("<I", key)) == 1
        # Fixed bounds of the initial descriptor arrays, not observed entries.
        assert struct.unpack_from("<QQQQQ", ib, header + 8) == (
            n, 0x48, base + first, base + first, base + first + 0x48 * n)
    tags = {}
    for offset in range(0x284128, 0x284368, 0x48):
        tag = word(ib, offset).to_bytes(4, "big").decode("ascii")
        assert tag not in tags
        tags[tag] = (*struct.unpack_from("<III", ib, offset + 12), ib[offset + 0x40])
    assert list(tags) == ["ADDA", "fCfg", "dCfg", "0Cfg", "seal", "appv", "eCfg", "ADCL"]
    assert tags["ADCL"] == (3, 6, 3, 1) and tags["dCfg"] == (3, 3, 3, 0)
    assert [k for k, row in tags.items() if row[-1]] == ["ADCL"]
    # Descriptor +0x10 selects the provider, +0x14 selects a storage resource.
    assert word(ib, 0x271090 + 2 * 4) == word(ib, 0x240880) == 0x02008400
    assert word(ib, 0x240658) == 0x02008000
    assert struct.unpack_from("<3Q", ib, 0x240660) == (base + 0x240618,) * 2 + (base + 0x240658,)
    assert word(ib, 0x240618 + 0x10) == 0x16BD68
    assert [word(ib, 0x240690 + i) for i in (0, 0x18, 0x28)] == [6, 0x16E148, 0x16E204]
    verify(ib, {
        0x3BD0: "mov w0, #0x7c00", 0x3BD4: "movk w0, #0x200, lsl #16", 0x3BD8: "bl #0x169024",
        0x3F58: "add w0, w8, #0x100", 0x3F5C: "bl #0x169024", 0x169058: "bl #0x169080",
        0x1690A8: "bl #0x16a780", 0x169108: "bl #0x16a7a4", 0x16A7BC: "bl #0x16b444",
        0x16A7D0: "mov w8, #0x48", 0x16A7E0: "add x8, x19, x19, lsl #3", 0x16A7E4: "lsl x8, x8, #3",
        0x16A7E8: "adds x0, x0, x8", 0x16911C: "bl #0x16a804", 0x16A820: "ldr w8, [x0, #0x14]",
        0x16A834: "add x9, x9, #0x90", 0x16A838: "ldr w0, [x9, w8, uxtw #2]",
        0x16912C: "bl #0x16a870", 0x16A87C: "bl #0x16a89c", 0x16A8A8: "mov w8, #0x7e00",
        0x16A8AC: "movk w8, #0x200, lsl #16", 0x16A8B0: "ldr w9, [x0, #0x10]",
        0x16A8BC: "add w12, w8, #0x200", 0x16A8C0: "cmp w9, #7", 0x16A8C4: "csel w8, w8, w12, eq",
        0x16A8C8: "cmp w9, #2", 0x16A8CC: "csel w8, w11, w8, eq", 0x16A8D0: "cmp w9, #1",
        0x16A8D4: "csel w0, w10, w8, eq", 0x16A880: "bl #0x16a734", 0x16A768: "bl #0x130d14",
        0x169130: "mov x21, x0", 0x1691C0: "ldr x8, [x21, #0x10]", 0x1691F0: "bl #0x16b368",
        0x169200: "blraaz x8", 0x169218: "ldr x0, [sp, #0xa8]", 0x169224: "bl #0x16a01c",
        0x16A034: "add x0, x0, #0xf0", 0x16A064: "b #0x16a07c",
    })
    # Successful format 6 creation. Payload and comparison string have
    # separate pointers and lengths. Format 3 goes to a different helper.
    verify(ib, {
        0x16BDA0: "mov x23, x0", 0x16CAE4: "ldr w9, [x23, #0x10]", 0x16CAF8: "cmp w9, #8",
        0x16CAFC: "b.eq #0x16cb44", 0x16CB00: "cmp w9, #6", 0x16CB04: "b.ne #0x16cb68",
        0x16CB14: "bl #0x16dbac", 0x16DBAC: "mov x0, x23", 0x16CB18: "bl #0x16dce4",
        0x16CB1C: "bl #0x16dd0c", 0x16CB7C: "bl #0x16e9f4", 0x16E2FC: "adrp x0, #0x240000",
        0x16E300: "add x0, x0, #0x690", 0x16DD5C: "mov x22, x0", 0x16DDA0: "bl #0x12e624",
        0x16DDA4: "stp x27, x21, [sp, #0x18]", 0x16DDB0: "bl #0x16e2fc", 0x16DDB4: "mov x4, x22",
        0x16DDC0: "bl #0x169f28", 0x169F4C: "mov x19, x4", 0x169F54: "mov x25, x0",
        0x169F80: "stp x25, x24, [x0, #0x40]", 0x169FA0: "ldr w13, [x19]",
        0x169FA4: "str w13, [x0, #0x60]", 0x169FB4: "ldr w13, [x19, #0xc]", 0x169FB8: "cmp w13, #4",
        0x169FBC: "mov w14, #3", 0x169FC0: "csinc w14, w14, wzr, eq", 0x169FC4: "mov w15, #4",
        0x169FC8: "cmp w13, #1", 0x169FCC: "csel w13, w15, w14, eq",
        0x169FD0: "str w13, [x0, #0x64]", 0x169FEC: "stp x12, x11, [x0, #0x90]",
        0x169FF4: "str x8, [x0, #0xb0]", 0x169FF8: "ldrb w8, [x19, #0x40]",
        0x169FFC: "strb w8, [x0, #0xbc]", 0x16CB8C: "cbz x0, #0x16cbe8",
        0x16CB90: "ldr w8, [x23, #0x10]", 0x16CB94: "cmp w8, #8", 0x16CB98: "b.eq #0x16cbdc",
        0x16CBAC: "stp x8, x9, [x0, #0x68]", 0x16CBB4: "stp x8, x9, [x0, #0x78]",
        0x16CBD0: "str x9, [x8, #0x88]", 0x16CC88: "ldr x8, [x24, #0x68]",
        0x16CC8C: "cbnz x8, #0x16ccc4", 0x16CC9C: "ldrb w8, [x19, #7]", 0x16CCA0: "cmp w8, #1",
        0x16CCB8: "ldr w8, [x23, #0xc]", 0x16CCBC: "cmp w8, #4", 0x16CCC0: "b.ne #0x16cdf4",
        0x16CCD8: "cmp w8, #2", 0x16CCDC: "b.ne #0x16cd38", 0x16CD34: "bl #0x16973c",
        0x16CDF4: "mov w8, #4", 0x16CDF8: "str w8, [x24, #0x64]",
    })
    return list(tags)


def comparison(ib):
    assert all(ib[0x2EE028 + i] == 1 for i in (0x540, 0x54B, 0x54C))
    assert struct.unpack_from("<H", ib, 0x2EF0D8 + 0x10) == (18,)
    direct, _ = calls(ib, [(0, 0x1D0000)], (0x16952C, 0x1695B0, 0x16973C))
    assert direct == {0x16952C: [0xC616C, 0xC618C], 0x1695B0: [0x169584],
                      0x16973C: [0x1696A0, 0x16CD34]}
    # No use of the first return value between ADCL and dCfg. The helper
    # after dCfg checks the stack guard and leaves w0 alone.
    verify(ib, {
        0x198A3C: "ldrb w8, [sp, #0x77b]", 0x198A54: "b.ne #0x198b58", 0x198A6C: "bl #0x19bad4",
        0x198A74: "bl #0x19be84", 0x198A7C: "ldrb w8, [sp, #0x77c]", 0x198A84: "b.ne #0x198aa4",
        0x198A88: "bl #0xc6090", 0x198A8C: "cbz w0, #0x198aa4", 0xC60C0: "bl #0x188220",
        0xC60C4: "cbz w0, #0xc6140", 0xC60CC: "add x1, x1, #0xa0", 0xC60D0: "adds x19, x1, #0x38",
        0xC60FC: "ldrh w8, [x19, #0x10]", 0xC6124: "bl #0x10ff98", 0xC6128: "ldrb w8, [sp, #0x21]",
        0xC612C: "cmp w8, #0x2b", 0xC6130: "b.ne #0xc6148", 0xC6134: "mov w5, #0x11",
        0xC6138: "strh w5, [x19, #0x10]", 0xC6148: "ldrh w5, [x19, #0x10]",
        0xC6154: "add x1, sp, #0x10", 0xC6160: "mov w0, #0x434c",
        0xC6164: "movk w0, #0x4144, lsl #16", 0xC616C: "bl #0x16952c",
        0xC6170: "ldrh w5, [x19, #0x10]", 0xC6174: "add x1, sp, #0x10", 0xC6178: "add x2, sp, #0x10",
        0xC617C: "add x3, x21, #0x12", 0xC6180: "mov w0, #0x6667",
        0xC6184: "movk w0, #0x6443, lsl #16", 0xC6188: "mov x4, x20", 0xC618C: "bl #0x16952c",
        0xC6194: "bl #0xc7ab4", 0xC6198: "b.ne #0xc61b0", 0xC61AC: "retab", 0xC7AC0: "cmp x9, x8",
        0xC7AC4: "ret",
    })
    g = cfg(ib, 0xC6090, 0xC61BC)
    mandatory(g, 0xC616C, 0xC61AC, 0xC618C, 0xC6194)
    assert not any("w0" in args or "x0" in args for _, args in code(ib, 0xC6190, 0xC61B0).values())
    verify(ib, {
        0x169580: "mov w6, #0", 0x169584: "bl #0x1695b0", 0x1695D4: "mov x24, x6",
        0x1695E8: "mov x26, x0", 0x169628: "ldr w8, [x0, #0x60]", 0x16962C: "cmp w8, w26",
        0x169630: "b.eq #0x16965c", 0x169640: "bl #0x16b56c", 0x169654: "mov w0, #6",
        0x16965C: "ldr w8, [x25, #0x64]", 0x169664: "b.eq #0x169730",
        0x169668: "tbz w24, #0, #0x169684", 0x169684: "cmp w8, #1", 0x169688: "b.ne #0x1696dc",
        0x1696A0: "bl #0x16973c", 0x1696A4: "cmp w0, #8", 0x1696A8: "b.ne #0x16970c",
        0x1696AC: "ldrb w8, [x25, #0xbc]", 0x1696B0: "cmp w8, #1", 0x1696B4: "b.ne #0x16967c",
        0x1696B8: "mov w8, #4", 0x1696BC: "str w8, [x25, #0x64]", 0x1696C0: "mov w8, #1",
        0x1696C4: "strb w8, [x25, #0xbd]", 0x1696D8: "b #0x1696e4", 0x1696DC: "cmp w8, #4",
        0x1696E4: "mov w0, #0", 0x169708: "mov w0, #9", 0x169764: "ldr x8, [x0, #0x88]",
        0x169768: "cmp x12, x8", 0x16976C: "b.ne #0x1697a4", 0x169770: "ldp x8, x9, [x19, #0x68]",
        0x169774: "ldp x10, x11, [x19, #0x78]", 0x16979C: "bl #0x12df30", 0x12DF64: "ldrb w12, [x8]",
        0x12DF68: "ldrb w11, [x10], #1", 0x12DF74: "b.ne #0x12df8c", 0x12DF78: "cbz w12, #0x12df88",
        0x1697A4: "mov w8, #2", 0x1697A8: "str w8, [x19, #0x64]", 0x1697BC: "mov w0, #8",
        0x1697D0: "mov w8, #4", 0x1697D4: "str w8, [x19, #0x64]",
    })
    # Inspect the mismatch continuation itself. The two stores target the
    # state and fallback-used byte. No change to +0x90 or +0xb0 here.
    seq = code(ib, 0x1696AC, 0x1696DC)
    assert [pc for pc, (op, _) in seq.items() if op.startswith("st")] == [0x1696BC, 0x1696C4]
    assert [pc for pc, (op, _) in seq.items() if op.startswith("bl")] == [0x1696D4]

def delivery(ib):
    # Query length and then copy. Both check state after the provider.
    verify(ib, {
        0x19824C: "ldrb w8, [sp, #0x660]", 0x19825C: "b.ne #0x198358", 0x198280: "mov w0, #0x434c",
        0x198284: "movk w0, #0x4144, lsl #16", 0x198288: "bl #0x19ba10", 0x19828C: "mov x4, #0",
        0x198290: "bl #0x169af8", 0x198294: "tbz w0, #0, #0x198358", 0x169B48: "stp x28, xzr, [sp]",
        0x169B5C: "bl #0x169b94", 0x169BDC: "ldp x26, x22, [x29, #0x10]", 0x169C04: "b.eq #0x169d28",
        0x169C34: "bl #0x16b4b4", 0x16B4B4: "ldp x8, x9, [x0, #0x40]",
        0x169C40: "ldr x8, [x8, #0x28]", 0x169C90: "blraaz x8", 0x16E22C: "strb wzr, [x8]",
        0x16E23C: "ldr w8, [x0, #0x60]", 0x16E240: "cmp w8, w4", 0x16E244: "b.ne #0x16e290",
        0x16E288: "ldr x10, [x0, #0xb0]", 0x16E28C: "str w10, [x9]", 0x16E294: "cset w0, eq",
        0x169C98: "cbz x22, #0x169cac", 0x169CA4: "ldrb w8, [x21, #0xbd]",
        0x169CB0: "orr w8, w24, w8", 0x169CB4: "tbnz w8, #0, #0x169cd0", 0x169CC8: "bl #0x16b56c",
        0x169CDC: "bl #0x16a9ac", 0x169CE0: "cbz w0, #0x169d2c", 0x169D1C: "mov w24, #0",
        0x169D20: "str wzr, [x25]", 0x169D2C: "and w0, w24, #1", 0x16A9B8: "ldr w8, [x0, #0x64]",
        0x16A9BC: "sub w9, w8, #3", 0x16A9C0: "cmp w8, #1", 0x16A9C4: "mov w8, #8",
        0x16A9C8: "cinc w8, w8, eq", 0x16A9CC: "cmp w9, #2", 0x16A9D0: "csel w0, wzr, w8, lo",
    })
    verify(ib, {
        0x198300: "ldr w5, [sp, #0xdc]", 0x198304: "mov w0, #0x434c",
        0x198308: "movk w0, #0x4144, lsl #16", 0x19831C: "bl #0x169974", 0x1699F8: "bl #0x16b4b4",
        0x169A04: "ldr x8, [x8, #0x18]", 0x169A3C: "blraaz x8", 0x169A44: "tbz w0, #0x1f, #0x169a70",
        0x169A4C: "tbnz w8, #0, #0x169a70", 0x169A74: "bl #0x16a9ac", 0x169A78: "cbz w0, #0x169a98",
        0x169A90: "bl #0x12e870", 0x169A94: "neg w27, w19", 0x169AA0: "mov x0, x27",
        0x16E184: "strb wzr, [x9]", 0x16E194: "ldr w9, [x0, #0x60]", 0x16E198: "cmp w9, w4",
        0x16E19C: "b.ne #0x16e1dc", 0x16E1A4: "ldp x10, x9, [x0, #0xa8]", 0x16E1A8: "cmp x8, x9",
        0x16E1AC: "csel x19, x8, x9, lo", 0x16E1B0: "ldp x4, x8, [x0, #0x90]",
        0x16E1B8: "str x19, [sp]", 0x16E1D4: "bl #0x12e624", 0x16E1DC: "mov w19, #-1",
        0x16E1E0: "mov x0, x19", 0x198320: "ldr w8, [sp, #0xdc]", 0x198324: "cmp w0, w8",
        0x198328: "b.ne #0x19850c", 0x19834C: "mov w3, #7", 0x198350: "bl #0x19b0f8",
        0x198354: "add w24, w24, #1", 0x198514: "bl #0x2e710", 0x198434: "strb w8, [x19, #0x661]",
    })
    g = cfg(ib, 0x197BC4, 0x19853C)
    mandatory(g, 0x198290, 0x198350, 0x198294, 0x19831C, 0x198328)
    assert reachable(g, 0x198358, 0x198434)
    assert not reachable(g, 0x198358, 0x198350)
    assert not reachable(g, 0x19850C, 0x198434)


def publication(ib, tags):
    # Static device-tree property construction only. No live /chosen reads.
    for at, label in [(0x2766B7, "chosen"), (0x27FEA7, "syscfg-erly-kbgs"),
                      (0x27FEB8, "syscfg-late-kbgs"), (0x27FED6, "data-class"),
                      (0x27FF0A, "load-status"), (0x27D6A9, "%s-%s"),
                      (0x27FF47, "syscfg-keybag-fallback-allowed"),
                      (0x27FF66, "syscfg-keybag-fallback-used")]:
        assert ib.startswith(label.encode() + b"\0", at)
    verify(ib, {
        0x219D4: "add x8, sp, #0x150", 0x219D8: "bl #0x245d8", 0x245D8: "add x9, x8, #0x20",
        0x245E0: "stp x8, x8, [sp]", 0x219DC: "adrp x4, #0x276000", 0x219E0: "add x4, x4, #0x6b7",
        0x219F0: "bl #0x117488", 0x219F4: "tbz w0, #0, #0x2273c", 0x21A70: "bl #0x24428",
        0x24428: "ldp x0, x1, [sp, #0x150]", 0x2442C: "ldp x2, x3, [sp, #0x160]",
        0x21A74: "bl #0x16a144", 0x16A170: "mov w26, #0x7c00", 0x16A174: "movk w26, #0x200, lsl #16",
        0x16A3FC: "str w26, [sp]", 0x16A400: "adrp x4, #0x27f000", 0x16A404: "add x4, x4, #0xea7",
        0x16A424: "bl #0x16aa40", 0x16A428: "add w8, w26, #0x100", 0x16A44C: "bl #0x16aa40",
        0x16AA8C: "bl #0x16a780", 0x16AA90: "cbz x0, #0x16afec", 0x16AA9C: "lsl x21, x0, #2",
        0x16AAF8: "str x21, [sp, #0x98]", 0x16AB2C: "ldur x20, [x29, #-0x90]",
        0x16AB80: "mov x22, #0", 0x16AB9C: "cmp x22, x20", 0x16ABAC: "bl #0x16a7a4",
        0x16ABBC: "mvn x8, x22", 0x16ABC0: "add x9, x20, x8", 0x16ABC8: "add x8, x8, x9, lsl #2",
        0x16ABE0: "lsl x25, x9, #2", 0x16ABE4: "ldr w9, [x0]", 0x16ABE8: "str w9, [x8]",
        0x16AC74: "ldr w22, [x19]", 0x16AC80: "b.eq #0x16acd4", 0x16ACA8: "ldr w8, [x0, #0x60]",
        0x16ACAC: "cmp w8, w22", 0x16ACB0: "b.eq #0x16acdc", 0x16ACD4: "mov w8, #0",
        0x16ACDC: "ldr w8, [x0, #0x64]", 0x16ACE4: "add x9, x11, x25", 0x16ACFC: "str w8, [x9]",
        0x16AE84: "add x22, x22, #1", 0x16AE88: "b #0x16ab9c", 0x16AEB4: "add x8, x8, #0xed6",
        0x16AEFC: "bl #0x16b0dc", 0x16AFC0: "ldp x9, x8, [sp, #0xd8]",
        0x16AFC8: "ldr x8, [sp, #0xe8]", 0x16AFD4: "add x8, x8, #0xf0a", 0x16AFDC: "bl #0x16b2b8",
        0x16B2EC: "b #0x16b0dc", 0x16B1A4: "add x2, x2, #0x6a9", 0x16B1AC: "mov w1, #0x20",
        0x16B1B0: "bl #0x12b704", 0x16B1FC: "bl #0x117e78",
    })
    # These two are indexed by the runtime list, not reversed descriptors.
    verify(ib, {
        0x233F4: "bl #0x24428", 0x233F8: "bl #0x16a510", 0x16A568: "bl #0x16a9e8",
        0x16A570: "b.lt #0x16a6fc", 0x16A598: "mov x25, x0", 0x16A5C0: "mov x27, x0",
        0x16A5D0: "mov w24, #0", 0x16A5D4: "bl #0x16b288", 0x16A5FC: "ldrb w8, [x0, #0xbc]",
        0x16A604: "b.ne #0x16a620", 0x16A608: "add x8, x25, w24, uxtw #2",
        0x16A618: "ldr w9, [x0, #0x60]", 0x16A61C: "str w9, [x8]", 0x16A620: "ldrb w8, [x0, #0xbd]",
        0x16A628: "b.ne #0x16a644", 0x16A62C: "add x8, x27, w24, uxtw #2",
        0x16A63C: "ldr w9, [x0, #0x60]", 0x16A640: "str w9, [x8]", 0x16A650: "add w24, w24, #1",
        0x16A654: "bl #0x16b3c0", 0x16A66C: "stp x25, x26, [sp]", 0x16A674: "add x4, x4, #0xf47",
        0x16A69C: "bl #0x117e78", 0x16A6AC: "stp x27, x19, [sp]", 0x16A6B4: "add x4, x4, #0xf66",
        0x16A6CC: "bl #0x117e78",
    })
    # Separate the count passed by the fallback exporters from the byte
    # length passed by the normal class/status pair and the provider list.
    verify(ib, {
        0x16AA00: "mov x8, #0", 0x16AA08: "ldr x9, [x10, #0x20]", 0x16AA10: "b.eq #0x16aa30",
        0x16AA24: "add x8, x8, #1", 0x16AA30: "mov x0, x8", 0x16A1B8: "lsl x19, x0, #2",
        0x16A1E8: "str x19, [sp, #0x30]", 0x16A348: "ldp x19, x25, [sp, #0x30]",
        0x16A34C: "str w19, [sp, #0x20]", 0x16A38C: "bl #0x117e78", 0x16A390: "str w19, [sp, #0x20]",
        0x16A3C0: "bl #0x117e78", 0x16A57C: "ubfiz x19, x0, #2, #0x1f", 0x16A58C: "mov x2, x19",
        0x16A5B4: "mov x2, x19", 0x16A65C: "str w24, [sp, #0x20]", 0x16A6A0: "str w24, [sp, #0x20]",
        0x16B114: "str x8, [sp, #0x68]", 0x16B1C4: "ldp x10, x9, [sp, #0x60]",
        0x16B1C8: "str w9, [sp, #0x20]", 0x117E88: "bl #0x119150", 0x11916C: "ldr w14, [x29, #0x30]",
        0x117E90: "str w14, [sp, #0x30]", 0x117EAC: "bl #0x117ab0",
        0x117AFC: "ldr w19, [x29, #0x40]", 0x117B5C: "str x19, [sp, #0x60]",
        0x117C84: "ldr x21, [sp, #0x60]", 0x117CD4: "add w9, w21, #3",
        0x117CE4: "ands w23, w9, #0xfffffffc", 0x117D08: "str x21, [sp]", 0x117D10: "bl #0x12e904",
        0x117D70: "ldr x8, [sp, #0x60]", 0x117D74: "str x8, [sp]", 0x117D84: "bl #0x12e624",
        0x117DBC: "ldp x27, x21, [sp, #0x58]", 0x117E08: "str w21, [x19, #0x44]",
        0x117F1C: "mov w10, #4", 0x117F20: "str w10, [sp, #0x20]", 0x117F34: "bl #0x117e78",
    })
    # Providers take the front position on insertion. Do not infer the
    # contents of the exported list from static ordering of descriptors.
    verify(ib, {
        0x1690B4: "mov x1, #0", 0x169234: "ldr x1, [sp, #0xa0]", 0x169244: "add x1, x1, #1",
        0x169248: "b #0x1690f4", 0x16A098: "mov x8, x0", 0x16A09C: "ldr x10, [x8, #0x20]!",
        0x16A0F0: "ldp x9, x10, [x8]", 0x16A0FC: "stp x9, x10, [x4, #0x20]",
        0x16A124: "stp x4, x5, [x0, #0x20]", 0x16B288: "adrp x10, #0x2f5000",
        0x16B28C: "add x10, x10, #0x110", 0x16B524: "adrp x10, #0x2f5000",
        0x16B528: "add x10, x10, #0xf0",
    })
    return tags[::-1]


def main():
    ib = dcp_file("*/boot/*/usr/standalone/firmware/iBoot.img4", expected_size=3108104, macho=False)
    assert hashlib.sha256(ib).hexdigest() == IBOOT_DIGEST
    tags = provider(ib)
    comparison(ib)
    delivery(ib)
    classes = publication(ib, tags)
    assert classes.index("ADCL") == 0 and classes.index("dCfg") == 5
    print(json.dumps({"static_only": True, "early_descriptor_count": len(tags),
                      "late_descriptor_count": 0, "fallback_allowed_in_early": ["ADCL"],
                      "initial_export_slots": {"ADCL": 0, "dCfg": 5},
                      "load_status_observed": False, "resource_7_observed": False}))


if __name__ == "__main__":
    main()
