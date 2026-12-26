"""J604 / 26D5036l. DCP preparation, resource delivery and display teardown.

Static input is solely the staged iBoot. Never invoke firmware, system settings,
diagnostics, display services or hardware. Offsets start at decoded byte 0.
"""
import hashlib
import json
import struct

from bcal_boot_order_static import IBOOT_DIGEST, calls, cfg, mandatory, profiles, reachable
from bcal_direction import dcp_file
from pza_timing_override import code, verify, word

IB_TEXT = [(0, 0x1D0000)]


def dcp_rows(ib):
    """Two tables register the same DCP preparation routes for rdc2 and rdcp."""
    base, = struct.unpack_from("<Q", ib, 0x380)
    rows = []
    for start, n in ((0x1D2158, 7), (0x1D2350, 9)):
        found = []
        for row in range(start, start + 0x48 * n, 0x48):
            name = struct.unpack_from("<Q", ib, row)[0] - base
            if ib[name:name+4] == b"DCP\0":
                found.append(row)
                assert word(ib, row + 0x20) == 0x103794
                assert word(ib, row + 0x30) == 0x103184
                assert ib[row + 0x40] == 0
        assert found == [start + 0x90]
        rows.extend(found)
    assert [word(ib, 0x235D18 + k * 0x890 + 0x298) for k in range(3)] == [0x72646332] * 3
    assert (0x72646332 + 0x3E).to_bytes(4, "big") == b"rdcp"
    verify(ib, {
        0x2EF8: "adrp x0, #0x1d2000", 0x2EFC: "add x0, x0, #0x158", 0x2F1C: "mov w4, #7",
        0x2F20: "bl #0x3128", 0x30DC: "mov x3, x19", 0x30E4: "bl #0x31d8",
        0x3424: "adrp x0, #0x1d2000", 0x3428: "add x0, x0, #0x350", 0x3448: "mov w4, #9",
        0x344C: "bl #0x3128", 0x359C: "mov x3, x19", 0x35A4: "bl #0x31d8", 0x3160: "mov w8, #0x48",
        0x3168: "umull x28, w4, w8", 0x3174: "adds x4, x25, x27", 0x3188: "ldr x8, [x4, #0x20]",
        0x31AC: "blraaz x8", 0x31B0: "add x27, x27, #0x48", 0x1037D4: "mov w8, #0x6332",
        0x1037D8: "movk w8, #0x7264, lsl #16", 0x1037E0: "add w4, w8, #0x3e", 0x1037F0: "bl #0x35dc",
        0x103808: "mov w4, #0x6332", 0x10380C: "movk w4, #0x7264, lsl #16", 0x10381C: "bl #0x35dc",
        0x3664: "stp x5, x6, [x9]", 0x3688: "str w4, [x8]", 0x3214: "mov x21, x3",
        0x3250: "ldr w12, [x12]", 0x3260: "cmp w12, w21", 0x3264: "b.ne #0x3230",
        0x3280: "ldr x19, [x9]", 0x32F4: "ldr x6, [x19, #0x30]", 0x32FC: "mov x0, x21",
        0x3340: "braaz x6",
    })
    # The later DCP path can try the common display routine, including when
    # auto-start previously left a display unready. It tests its own status,
    # then returns that status, not the outcome of the display call.
    verify(ib, {
        0x1031A8: "bl #0x103f78", 0x103F84: "mov x25, x0", 0x103F94: "b #0x101d40",
        0x101D4C: "bl #0xc6718", 0x1031C4: "mov w28, #0", 0x1031E4: "cmp w27, w8",
        0x1031E8: "b.hs #0x1032c8", 0x1031F0: "mov w9, #0x890", 0x103210: "ldr w9, [x8, #0x298]",
        0x103214: "cmp w25, w9", 0x103224: "cbz x19, #0x1032f4", 0x10322C: "mov w9, #0x418",
        0x103250: "ldrb w8, [x22, #0x415]", 0x103258: "b.eq #0x103304",
        0x103264: "cbz x0, #0x1032bc", 0x10326C: "bl #0x103ed4", 0x103274: "cset w23, ne",
        0x103278: "cbz w0, #0x10329c", 0x10329C: "mov w8, #1", 0x1032A0: "strb w8, [x22, #0x415]",
        0x1032A4: "sub w22, w28, w23", 0x1032AC: "bl #0x102c68", 0x1032B4: "cset w8, ne",
        0x1032B8: "sub w28, w22, w8", 0x1032C8: "cbnz w28, #0x1032d0", 0x1032CC: "bl #0x38b64",
        0x1032D0: "mov x0, x28",
    })
    late = cfg(ib, 0x103184, 0x10331C)
    # Exclude the adjacent bounds-error call, whose fallthrough would
    # wrongly imply that an invalid pointer reaches the normal return.
    verify(ib, {0x1032C4: "bl #0x1b1e34", 0x1B1E64: "bl #0x1b1c00"})
    late[0x1032C4] = set()
    mandatory(late, 0x103184, 0x1032CC, 0x1031E0, 0x1032C8)
    # A per-display iteration can also skip preparation. Do not promote
    # aggregate success to proof of DCP readiness.
    assert reachable(late, 0x103264, 0x1032CC, omit=0x1032AC)
    return [hex(r) for r in rows]


def ready(ib):
    """Follow the auto-start and ordinary display-ready predicates."""
    assert ib[0x27A05C:0x27A06A] == b"dcp-auto-boot\0"
    assert ib[0x27667F:0x276684] == b"true\0"
    direct, _ = calls(ib, IB_TEXT, (0x3383C, 0x38B64, 0x196D30, 0x10331C, 0x103000, 0x102C68,
                                    0x19A148, 0x197BC4, 0xFFEF0, 0x31D8))
    assert direct == {
        0x3383C: [0x38CCC], 0x38B64: [0x3F1C, 0x1032CC], 0x196D30: [0x38DEC],
        0x10331C: [0x38CF4], 0x103000: [0x38D5C], 0x102C68: [0x103128, 0x1032AC],
        0x19A148: [0x395C0], 0x197BC4: [0x197898, 0x198C3C], 0xFFEF0: [0x1978D0, 0x198C60],
        0x31D8: [0x30E4, 0x35A4],
    }
    verify(ib, {
        0x3BD8: "bl #0x169024", 0x3F1C: "bl #0x38b64", 0x3F5C: "bl #0x169024",
        0x33848: "adrp x0, #0x27a000", 0x3384C: "add x0, x0, #0x5c", 0x3385C: "mov w4, #1",
        0x33860: "bl #0x119bf0", 0x33864: "tbz w0, #0, #0x33870", 0x33868: "bl #0x33790",
        0x3386C: "tbz w0, #0, #0x33878", 0x33870: "mov w0, #0", 0x33878: "bl #0x120264",
        0x3387C: "cmp w0, #3", 0x33880: "cset w0, ne", 0x3379C: "bl #0x120264",
        0x337A0: "cmp w0, #7", 0x337A4: "cset w0, eq", 0x119C08: "mov x20, x4",
        0x119C28: "cbz x0, #0x119c74", 0x119C44: "adrp x4, #0x276000",
        0x119C48: "add x4, x4, #0x67f", 0x119C58: "bl #0x12dbe0", 0x119C5C: "cbz w0, #0x119c70",
        0x119C60: "ldr x8, [x21, #0x60]", 0x119C68: "cset w20, ne", 0x119C70: "mov w20, #1",
        0x119C7C: "and w0, w20, #1", 0x38BD0: "ldrb w9, [x9, #0x15e]",
        0x38BD4: "tbz w9, #0, #0x38be8", 0x38BDC: "b #0x38da0", 0x38C40: "ldrb w8, [x8, #0xc]",
        0x38C44: "cmp w8, #1", 0x38C4C: "adrp x8, #0x28c000", 0x38C50: "str w21, [x8, #0xa48]",
        0x38CC0: "bl #0x101e80", 0x38CC8: "cbnz w0, #0x38d80", 0x38CCC: "bl #0x3383c",
        0x38CD0: "cbz w0, #0x38d80", 0x38CD8: "bl #0x101734", 0x38CDC: "tbnz w0, #0, #0x38cfc",
        0x38CE4: "ldr w8, [x8, #0xa48]", 0x38CE8: "cmp x21, x8", 0x38CEC: "b.ne #0x38cfc",
        0x38CF4: "bl #0x10331c", 0x38CF8: "b #0x38d80", 0x38D5C: "bl #0x103000",
        0x38D80: "add x21, x21, #1", 0x38D90: "b #0x38c1c", 0x38D9C: "strb w8, [x9, #0x15e]",
    })
    # dcpf / hibm bit i is a separate test, not a number of zones or samples.
    verify(ib, {
        0x101744: "mov x19, x0", 0x101748: "bl #0x103df4", 0x103DF4: "mov w0, #0x7066",
        0x103DF8: "movk w0, #0x6463, lsl #16", 0x10174C: "mov w1, #0x626d",
        0x101750: "movk w1, #0x6869, lsl #16", 0x10175C: "bl #0x12a900", 0x101760: "lsr w8, w0, w19",
        0x101764: "and w0, w8, #1", 0x103348: "mov w8, #0x418", 0x10334C: "umull x9, w23, w8",
        0x103354: "add x8, x8, #0xbf8", 0x103374: "ldrb w8, [x19, #0x415]",
        0x103380: "ldrb w8, [x19, #0x414]", 0x1033DC: "mov w9, #1",
        0x1033E4: "strb w9, [x19, #0x415]", 0x1034A8: "bl #0x19dd9c", 0x1034AC: "cbnz w0, #0x103490",
        0x1034B0: "mov w8, #1", 0x1034B4: "strb w8, [x19, #0x414]",
        0x103084: "ldrb w8, [x25, #0x415]", 0x1030E4: "add x6, x8, #0x298", 0x1030E8: "bl #0x14f4e8",
        0x1030F4: "cbz w0, #0x10311c", 0x10311C: "mov w8, #1", 0x103120: "strb w8, [x25, #0x415]",
        0x103128: "bl #0x102c68", 0x102CD8: "bl #0x103d7c", 0x103D7C: "mov w8, #0x418",
        0x103D80: "umull x9, w19, w8", 0x103D88: "add x8, x8, #0xbf8",
        0x102CF8: "ldrb w8, [x25, #0x415]", 0x102D00: "b.ne #0x102fc8",
        0x102D04: "ldrb w8, [x25, #0x414]", 0x102D0C: "b.eq #0x102fc8", 0x102F74: "bl #0x19dd38",
        0x102F78: "cbnz w0, #0x102fe0", 0x102F7C: "mov w8, #1", 0x102F80: "strb w8, [x25, #0x414]",
    })
    verify(ib, {
        0x38DA0: "adrp x8, #0x2fc000", 0x38DA4: "ldrb w8, [x8, #0x15a]",
        0x38DA8: "tbnz w8, #0, #0x38e10", 0x38DAC: "mov w21, #0", 0x38DB0: "ldr w8, [x19]",
        0x38DB4: "cmp w21, w8", 0x38DB8: "b.hs #0x38dd0", 0x38DBC: "mov x0, x21",
        0x38DC0: "bl #0x102b80", 0x38DC4: "add w21, w21, #1", 0x38DC8: "tbnz w0, #0, #0x38db0",
        0x38DCC: "b #0x38e10", 0x102B94: "mov w8, #0x418", 0x102B98: "mul w8, w0, w8",
        0x102B9C: "bl #0x103e28", 0x103E28: "adrp x9, #0x362000", 0x103E2C: "add x9, x9, #0xbf8",
        0x103E30: "adds x8, x8, x9", 0x102BB8: "ldrb w0, [x8, #0x414]",
        0x38DD0: "adrp x8, #0x2fc000", 0x38DD4: "add x8, x8, #0x15f", 0x38DD8: "ldrb w9, [x8]",
        0x38DDC: "tbz w9, #0, #0x38de8", 0x38DE8: "cbnz w20, #0x38e08", 0x38DEC: "bl #0x196d30",
        0x38DF8: "add x8, x8, #0x15a", 0x38DFC: "add x9, x8, #5", 0x38E00: "cmp w0, #0",
        0x38E04: "csel x8, x8, x9, eq", 0x38E0C: "strb w9, [x8]", 0x103890: "ldrb w9, [x8, #0x415]",
        0x103898: "b.ne #0x1038bc", 0x10389C: "ldrb w9, [x8, #0x414]", 0x1038A4: "b.ne #0x1038bc",
        0x1038A8: "ldr x0, [x8, #0x3f0]", 0x1038C8: "mov x0, #0", 0x1038F8: "bl #0x10383c",
        0x1038FC: "cbz x0, #0x103908", 0x1982C0: "bl #0x1038ec",
    })
    e = cfg(ib, 0x38B64, 0x38E70)
    mandatory(e, 0x38B64, 0x38DEC, 0x38BC8, 0x38BD0, 0x38DA4, 0x38DB8, 0x38DD8, 0x38DE8)
    assert not reachable(e, 0x38D80, 0x38CF4, omit=0x38CCC)
    assert not reachable(e, 0x38D80, 0x38D5C, omit=0x38CCC)
    assert not reachable(e, 0x38E10, 0x38DEC)
    assert reachable(e, 0x38BDC, 0x38DEC, omit=0x38CCC)
    assert reachable(e, 0x38D80, 0x38DEC, omit=0x38CCC)
    return [hex(v) for v in direct[0x38B64]]


def batch(ib):
    """The same global byte precedes both callers' first output stores."""
    modes = profiles(ib)
    verify(ib, {
        0x197854: "str wzr, [sp, #0x9c]", 0x197858: "stp xzr, xzr, [sp, #0xb0]",
        0x197868: "stp xzr, xzr, [sp, #0xa0]", 0x197880: "add x3, sp, #0xa0",
        0x19788C: "add x6, sp, #0x9c", 0x197898: "bl #0x197bc4", 0x19789C: "ldr w8, [sp, #0x9c]",
        0x1978A0: "cbz w8, #0x1979cc", 0x1978A4: "ldr x19, [sp, #0xa0]",
        0x1978A8: "cbz x19, #0x1979cc", 0x1978D0: "bl #0xffef0", 0x1985C8: "str xzr, [sp, #0x200]",
        0x1985E8: "stp xzr, xzr, [sp, #0x100]", 0x1985EC: "stp xzr, xzr, [sp, #0xf0]",
        0x198C18: "add x3, sp, #0xf0", 0x198C24: "add x6, sp, #0x200", 0x198C3C: "bl #0x197bc4",
        0x198C40: "ldr w8, [sp, #0x200]", 0x198C44: "cbz w8, #0x198c68",
        0x198C48: "ldr x4, [sp, #0xf0]", 0x198C4C: "cbz x4, #0x198c68", 0x198C60: "bl #0xffef0",
        0x198C88: "b.ne #0x198d1c", 0x198D3C: "bl #0x1008fc",
    })
    verify(ib, {
        0x197BEC: "mov x22, x6", 0x197BF8: "mov x24, x3", 0x197C78: "add x0, sp, #0x120",
        0x197C84: "bl #0x12e190", 0x197C88: "adrp x8, #0x36c000", 0x197C8C: "ldrb w8, [x8, #0x661]",
        0x197C90: "tbnz w8, #0, #0x198438", 0x197CAC: "stp x24, x22, [sp, #0x60]",
        0x197CCC: "bl #0x1997b8", 0x197CF4: "ldrb w8, [sp, #0x660]", 0x197CF8: "str w8, [sp, #0xa0]",
        0x197D00: "ldrb w19, [sp, #0x661]", 0x197D28: "ldr w9, [sp, #0xa0]",
        0x197D30: "add w9, w9, w19", 0x197D48: "tst w8, #0xff", 0x197D4C: "b.eq #0x198438",
        0x1981A0: "ldp x25, x22, [sp, #0x60]", 0x1981E8: "ldp x25, x22, [sp, #0x60]",
        0x19824C: "ldrb w8, [sp, #0x660]", 0x198258: "cmp w8, #1", 0x19825C: "b.ne #0x198358",
        0x198290: "bl #0x169af8", 0x198294: "tbz w0, #0, #0x198358", 0x19831C: "bl #0x169974",
        0x19834C: "mov w3, #7", 0x198350: "bl #0x19b0f8", 0x198358: "ldrb w8, [sp, #0x661]",
        0x198360: "b.ne #0x1983f4", 0x1983F4: "adrp x19, #0x36c000", 0x19840C: "stp x27, x8, [x25]",
        0x198418: "stp x9, x10, [x25, #0x10]", 0x198428: "and w8, w24, #0xff",
        0x19842C: "str w8, [x22]", 0x198430: "mov w8, #1", 0x198434: "strb w8, [x19, #0x661]",
        0x198438: "bl #0x19b9dc", 0x19845C: "retab", 0x198464: "adrp x19, #0x36c000",
        0x19B9DC: "ldur x8, [x29, #-0x60]", 0x19B9EC: "cmp x9, x8", 0x19B9F0: "ret",
    })
    # Find same-offset unsigned byte references. This includes stack
    # offsets, so constrain the claim to this window and spelling.
    sites = []
    for pc in range(0x196D30, 0x19C000, 4):
        v = word(ib, pc)
        if (v & 0xFF800000) == 0x39000000 and v >> 10 & 4095 == 0x661:
            sites.append(pc)
    assert sites == [0x197C8C, 0x197D00, 0x198358, 0x198434]
    assert 0x120 + 0x540 == 0x660 and 0x120 + 0x541 == 0x661
    assert [ib[0x2EE028 + 0x550 * i + 0x541] for i in range(3)] == [1, 0, 0]
    first = cfg(ib, 0x196D30, 0x197A74)
    mandatory(first, 0x196D30, 0x1978D0, 0x197854, 0x197868, 0x197898, 0x1978A0, 0x1978A8)
    later = cfg(ib, 0x19853C, 0x1992FC)
    mandatory(later, 0x19853C, 0x198D3C, 0x1985C8, 0x1985EC, 0x198C3C, 0x198C44)
    assert reachable(later, 0x198C68, 0x198D3C, omit=0x198C60)
    e = cfg(ib, 0x197BC4, 0x19853C)
    mandatory(e, 0x197BC4, 0x198434, 0x197C90, 0x197D4C, 0x19824C, 0x19840C, 0x198418, 0x19842C)
    assert not reachable(e, 0x197BC4, 0x198434, omit=0x1981A0, skip=(0x19817C, 0x1981E8))
    assert not reachable(e, 0x198438, 0x19842C)
    assert not reachable(e, 0x198438, 0x19840C)
    # The shutdown code clears display state and descriptor pointers.
    # This does not show a clear of the resource byte or DCP BCAL flag.
    verify(ib, {
        0x395C0: "bl #0x19a148", 0x395C4: "adrp x8, #0x2fc000", 0x395C8: "strb wzr, [x8, #0x15a]",
        0x19A1A8: "adrp x8, #0x36c000", 0x19A1AC: "ldr x0, [x8, #0x6b0]",
        0x19A1B0: "cbz x0, #0x19a1f8", 0x19A1B4: "adrp x19, #0x36c000",
        0x19A1B8: "add x19, x19, #0x663", 0x19A1C8: "bl #0x19be78", 0x19BE78: "mov w4, #0",
        0x19A1CC: "bl #0x1000e0", 0x19A1D0: "strb wzr, [x19]", 0x19A1E4: "bl #0xffcfc",
        0x19A1E8: "stur xzr, [x19, #0x65]", 0x19A1F4: "stur xzr, [x19, #0x4d]",
        0x19A1F8: "bl #0x19bf24", 0x19BF24: "adrp x19, #0x36c000", 0x19BF28: "add x19, x19, #0x6d0",
        0x19A1FC: "bl #0x19bd5c", 0x19BD5C: "stp xzr, xzr, [x19, #0x10]",
        0x19BD60: "stp xzr, xzr, [x19]", 0x100190: "tbz w23, #0, #0x1001b4",
        0x100194: "ldr x8, [x24, #0x28]", 0x10019C: "cbz x8, #0x1001d4", 0x1001A8: "bl #0x100220",
        0x1001B4: "strb wzr, [x24, #0x23]", 0x1001B8: "stp xzr, xzr, [x24, #0x28]",
        0x1001BC: "stp xzr, xzr, [x24, #0x38]", 0x1001C0: "stp xzr, xzr, [x24, #0x48]",
        0x1001C4: "str wzr, [x24, #0x58]", 0x1001CC: "strb w26, [x24, #0x22]",
    })
    return {"primary_adcl_request": modes[0][1], "count_store_before_batch_flag": True,
            "repeat_assembly_writes_outputs": False, "can_set_mode_without_send": True}


def main():
    ib = dcp_file("*/boot/*/usr/standalone/firmware/iBoot.img4", expected_size=3108104, macho=False)
    assert hashlib.sha256(ib).hexdigest() == IBOOT_DIGEST
    print(json.dumps({"dcp_rows": dcp_rows(ib), "display_attempts": ready(ib), "batch": batch(ib)}))


if __name__ == "__main__":
    main()
