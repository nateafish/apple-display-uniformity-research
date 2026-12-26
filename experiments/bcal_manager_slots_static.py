"""J604/26D5036l. Static checks from block-manager registration to BLM handoff.

No client, live device, synthetic packets or emulation. Inspect only the
pinned decoded image's instructions and constant tables.
"""
import hashlib
import json
import struct

from bcal_boot_order_static import DIGEST, DCP_PARTS, calls, cfg, dcp_file, mandatory, reachable, slot, verify
from bcal_registration_static import code_refs, registrations

BCAL = 0x87B6E0
BUFFERS = 0x872268
# Order by operation number, not by vtable offset.
OFFSETS = (0x90, 0x98, 0xA8, 0xA0, 0xB0, 0xC0, 0xB8, 0xC8)
TAGS = (0xA0CE, 0x483E, 0xD1B2, 0xE637, 0x9A75, 0xA0AE, 0x4BC7, 0xB307)
LOOKUP = (0x1DC8E0, 0x1DC960, 0x1DC928, 0x1DC990, 0x1DC908, 0x1DC978, 0x1DC948, 0x1DC9A8)
NO_BUFFER = (0x1A3620, 0x1A3610, 0x1A3618, 0x1A3608)


def capabilities(d):
    def u32(p):
        return struct.unpack_from("<I", d, p)[0]

    found = {}
    for base in range((DCP_PARTS[-1][1] + 7) & ~7, len(d) - 0xD0 + 1, 8):
        if all((u32(base+j+4) & 65535) == tag for j, tag in zip(OFFSETS, TAGS)):
            found[base] = tuple(u32(base+j) for j in OFFSETS)
    assert len(found) == 93
    assert found[BCAL] == (0x2D7618, 0x2D7608, 0x2D75E8, 0x2D75F8) + NO_BUFFER
    assert [k for k, v in found.items() if v[4:] != NO_BUFFER] == [BUFFERS]
    assert found[BUFFERS] == (0x1A3968, 0x1A3960, 0x1A3950, 0x1A3958,
                              0x216CA0, 0x216C80, 0x216C90, 0x216C70)
    for pc in NO_BUFFER + found[BUFFERS][:4]:
        verify(d, {pc: "mov w0, wzr", pc+4: "ret"})
    for methods, fields in ((found[BCAL][:4], (0x40, 0x48, 0x58, 0x50)),
                            (found[BUFFERS][4:], (0x40, 0x48, 0x50, 0x58))):
        for pc, offset in zip(methods, fields, strict=True):
            verify(d, {pc: f"ldr x8, [x0, #{offset:#x}]", pc+4: "cmp x8, #0",
                       pc+8: "cset w0, ne", pc+12: "ret"})
    for pc, offset, tag in zip(LOOKUP, OFFSETS, TAGS, strict=True):
        verify(d, {pc: f"ldr x8, [x16, #{offset:#x}]!", pc+4: "mov x0, x20",
                   pc+8: f"movk x16, #{tag:#x}, lsl #48", pc+12: "blraa x8, x16"})
    verify(d, {
        0x1DC89C: "mov w21, w2", 0x1DC8A0: "mov w22, w1", 0x1DC8A8: "ldr x20, [x19, #0x11f8]",
        0x1DC8B0: "ldr w8, [x20, #0x1c]", 0x1DC8B4: "cmp w8, w22", 0x1DC8B8: "b.ne #0x1dc9bc",
        0x1DC8CC: "cmp w21, #3", 0x1DC8D0: "b.gt #0x1dc8f8", 0x1DC8D4: "cmp w21, #1",
        0x1DC8D8: "b.gt #0x1dc920", 0x1DC8DC: "cbnz w21, #0x1dc960", 0x1DC8F8: "cmp w21, #5",
        0x1DC8FC: "b.gt #0x1dc940", 0x1DC900: "cmp w21, #4", 0x1DC904: "b.ne #0x1dc978",
        0x1DC920: "cmp w21, #2", 0x1DC924: "b.ne #0x1dc990", 0x1DC940: "cmp w21, #6",
        0x1DC944: "b.ne #0x1dc9a8", 0x1DC970: "tbnz w0, #0, #0x1dc9c8",
        0x1DC9BC: "ldr x20, [x20, #0x20]", 0x1DC9C0: "cbnz x20, #0x1dc8b0", 0x1DC9F4: "mov x0, x20",
    })
    return len(found)


def buffers(d):
    assert 191 * 24 == 0x11E8
    targets = (0x21247C, 0x1DCE74, 0x1DC880)
    refs = calls(d, DCP_PARTS, targets)[0]
    assert refs[0x21247C] == [0x21105C, 0x2113C4, 0x211508]
    assert refs[0x1DCE74] == [0x2757D8, 0x2758C4]
    assert refs[0x1DC880] == [
        0x1DC670, 0x1DC6A8, 0x1DC6D8, 0x1DC708, 0x1DC738, 0x1DC768, 0x1DC798, 0x1DC7C8,
        0x1DCA58, 0x1DCF74, 0x275698, 0x275810, 0x275878, 0x27590C,
    ]
    addresses = code_refs(d, (*targets, BUFFERS - 16, BUFFERS))
    assert addresses[BUFFERS-16] == [(0x2124F4, 0x2124F8)]
    assert not any(addresses[p] for p in (*targets, BUFFERS))
    verify(d, {
        0x2665A0: "mov w0, #0x1208", 0x2665B0: "str x0, [x19, #0x1e18]",
        0x2665BC: "str x8, [x0, #0x11f0]", 0x2665C4: "mov w8, #0x11f8", 0x2665C8: "add x8, x20, x8",
        0x2665CC: "str x0, [x20, #0x11e8]", 0x2665D0: "str xzr, [x20, #0x11f8]",
        0x2665D4: "str x8, [x20, #0x1200]", 0x275688: "mov w2, #4", 0x275698: "bl #0x1dc880",
        0x27569C: "cmp w19, #0xbe", 0x2756B0: "cbz x0, #0x2757e4", 0x2756B4: "mov w8, #0x18",
        0x2756B8: "umull x8, w19, w8", 0x2756C8: "add x19, x24, x8", 0x275754: "stp x22, x23, [x19]",
        0x275758: "str w0, [x19, #0x10]", 0x2757B8: "ldr x8, [x16, #0x70]!",
        0x2757D8: "bl #0x1dce74", 0x27586C: "mov w2, #6", 0x275878: "bl #0x1dc880",
        0x27588C: "cbz x0, #0x2758d0", 0x2758A0: "ldr x8, [x16, #0x80]!", 0x2758B4: "mov w8, #0x18",
        0x2758B8: "umull x8, w21, w8", 0x2758C0: "add x0, x20, x8", 0x2758C4: "bl #0x1dce74",
        0x1DCF00: "str xzr, [x19, #8]", 0x1DCF4C: "str xzr, [x19]", 0x2124B8: "mov x19, x6",
        0x2124BC: "mov x20, x5", 0x2124C0: "mov x21, x4", 0x2124C4: "mov x22, x3",
        0x2124C8: "mov x23, x0", 0x2124D4: "str w1, [x0, #0x1c]", 0x2124E0: "mov x24, x2",
        0x2124F4: "adrp x16, #0x872000", 0x2124F8: "add x16, x16, #0x258",
        0x2124FC: "add x16, x16, #0x10", 0x212510: "stp x24, x22, [x23, #0x40]",
        0x212514: "stp x21, x20, [x23, #0x50]", 0x212528: "str x16, [x23]",
        0x21101C: "adrp x16, #0x216000", 0x211020: "add x16, x16, #0xe3c", 0x211028: "mov x2, x16",
        0x21102C: "adrp x16, #0x216000", 0x211030: "add x16, x16, #0xe14", 0x211038: "mov x4, x16",
        0x211048: "mov x5, x16", 0x21104C: "mov x3, xzr", 0x211054: "mov w1, #0x9e",
        0x211068: "bl #0x1dc618", 0x211378: "adrp x16, #0x214000", 0x21137C: "add x16, x16, #0x978",
        0x211384: "mov x2, x16", 0x211394: "mov x3, x16", 0x2113A4: "mov x4, x16",
        0x2113B4: "mov x5, x16", 0x2113BC: "mov w1, #0xa0", 0x2113D0: "bl #0x1dc618",
        0x2114BC: "adrp x16, #0x213000", 0x2114C0: "add x16, x16, #0xd24", 0x2114C8: "mov x2, x16",
        0x2114D8: "mov x3, x16", 0x2114E8: "mov x4, x16", 0x2114F8: "mov x5, x16",
        0x211500: "mov w1, #0xa1", 0x211514: "bl #0x1dc618",
    })
    mandatory(cfg(d, 0x275660, 0x2757FC), 0x275660, 0x275754, 0x275698, 0x2756B0, 0x2756C8)
    mandatory(cfg(d, 0x27584C, 0x2758E8), 0x27584C, 0x2758C4, 0x275878, 0x27588C, 0x2758C0)


def records(d):
    assert registrations(d)["block_47_add"] == ["0x2cfb28"]
    assert b"Redundant handler" in d[0x8298B4:0x829900]
    verify(d, {
        0x2CFAA0: "mov w8, #0x2f", 0x2CFAC0: "str w8, [x0, #0x1c]", 0x2CFAC4: "mov w8, #0x120",
        0x2CFAD0: "strb wzr, [x0, #0x18]", 0x2CFAD4: "str xzr, [x0, #0x30]",
        0x2CFAD8: "str w8, [x0, #0x38]", 0x2CFAEC: "adrp x16, #0x87b000",
        0x2CFAF0: "add x16, x16, #0x6d0", 0x2CFAF4: "add x16, x16, #0x10",
        0x2CFB0C: "str x16, [x21]", 0x2CFB10: "adrp x16, #0x2d7000",
        0x2CFB14: "add x16, x16, #0xc4c", 0x2CFB1C: "stp xzr, x16, [x21, #0x40]",
        0x2CFB20: "stp xzr, xzr, [x21, #0x50]", 0x2CFB24: "str x19, [x21, #0x60]",
        0x2CFB28: "bl #0x1dc618", 0x1DC654: "ldr x8, [x16, #0x98]!", 0x1DC65C: "blraa x8, x16",
        0x1DC660: "cbz w0, #0x1dc678", 0x1DC664: "ldr w1, [x20, #0x1c]", 0x1DC66C: "mov w2, #1",
        0x1DC670: "bl #0x1dc880", 0x1DC674: "cbnz x0, #0x1dc7d0", 0x1DC7D0: "ldr x16, [x0]",
        0x1DC818: "bl #0x30938", 0x1DC834: "b #0x27d474", 0x1DC838: "ldr x10, [x19, #0x11f8]",
        0x1DC83C: "mov x9, x20", 0x1DC840: "mov w8, #0x11f8", 0x1DC844: "str x10, [x9, #0x20]!",
        0x1DC848: "add x8, x19, x8", 0x1DC850: "str x9, [x10, #0x28]",
        0x1DC858: "str x9, [x19, #0x1200]", 0x1DC860: "str x20, [x8]",
        0x1DC864: "str x8, [x20, #0x28]", 0x1DC87C: "b #0x1dc81c",
    })
    e = cfg(d, 0x1DC618, 0x1DC880)
    mandatory(e, 0x1DC618, 0x1DC860, 0x1DC65C, 0x1DC7B4, 0x1DC838)
    assert not reachable(e, 0x1DC7D0, 0x1DC860)


def local_input(d):
    slot(d, BCAL, 0x60, 0x2D77F4, 0x1DE)
    verify(d, {
        0x1B75F8: "mov x3, xzr", 0x1B75FC: "mov w4, wzr", 0x1B7604: "mov w0, #0x2f",
        0x1B7608: "mov w2, #0x120", 0x1B7610: "blraaz x8", 0x3328DC: "mov w11, #1",
        0x332908: "strb w11, [sp, #-0x10]!", 0x332910: "blraa x10, x16",
        0x262470: "ldr x0, [x0, #0x1e18]", 0x2624A0: "ldrb w11, [x29, #0x10]",
        0x2624FC: "mov w2, #1", 0x262508: "strb w11, [sp, #5]", 0x26250C: "strb wzr, [sp, #4]",
        0x262514: "bl #0x1dca04", 0x1DCA58: "bl #0x1dc880", 0x1DCA5C: "cbz x0, #0x1dcb38",
        0x1DCA60: "ldrb w28, [x29, #0x14]", 0x1DCA6C: "cbz w28, #0x1dcb40",
        0x1DCB40: "ldr w8, [x19, #0x1c]", 0x1DCB70: "ldrb w12, [x11, #0x384]",
        0x1DCB78: "ldrb w9, [x29, #0x15]", 0x1DCB88: "orr w12, w12, w13",
        0x1DCBD0: "cbnz w9, #0x1dcd20", 0x1DCBD4: "tbz w12, #0, #0x1dcd2c", 0x1DCD20: "mov x25, x1",
        0x1DCD24: "mov x26, x0", 0x1DCD28: "b #0x1dcc14", 0x1DCC38: "mov x8, x23",
        0x1DCC44: "mov x1, x19", 0x1DCC50: "blraa x9, x8", 0x1DCE1C: "ldr x10, [x16, #0x60]!",
        0x1DCE2C: "movk x16, #0x1de, lsl #48", 0x1DCE30: "braa x10, x16",
        0x2D780C: "ldr x8, [x0, #0x48]", 0x2D7810: "cbz x8, #0x2d7878",
        0x2D7814: "ldr w9, [x0, #0x30]", 0x2D781C: "b.hi #0x2d7870", 0x2D7820: "ldr w9, [x0, #0x34]",
        0x2D7828: "b.lo #0x2d7870", 0x2D782C: "ldr w9, [x0, #0x38]", 0x2D7834: "b.ne #0x2d7870",
        0x2D7838: "ldrb w9, [x0, #0x18]", 0x2D783C: "cmp w9, #1", 0x2D7840: "b.ne #0x2d7898",
        0x2D7844: "ldr x0, [x0, #0x60]", 0x2D786C: "braaz x8", 0x2D789C: "stp x0, x1, [sp, #8]",
        0x2D7900: "add x1, sp, #8", 0x2D7908: "bl #0x2d7958", 0x2D7958: "ldp x9, x8, [x1]",
        0x2D7964: "ldr x6, [x9, #0x48]", 0x2D7968: "ldr x0, [x9, #0x60]", 0x2D7970: "braaz x6",
    })
    # Only the edge implied by the constant second flag on DCP-local sets.
    # Leave metadata, length and every global-state test unconstrained.
    g = cfg(d, 0x1DCA04, 0x1DCDB4)
    assert g[0x1DCBD0] == {0x1DCD20, 0x1DCBD4}
    g[0x1DCBD0] = {0x1DCD20}
    assert not reachable(g, 0x1DCB40, 0x1DCBD4)
    mandatory(g, 0x1DCB40, 0x1DCD1C, 0x1DCC50)
    setter = cfg(d, 0x2D77F4, 0x2D7958)
    mandatory(setter, 0x2D7898, 0x2D7894, 0x2D7908)
    assert setter[0x2D7840] == {0x2D7844, 0x2D7898}
    assert all(setter[pc] == {pc + 4} for pc in range(0x2D7844, 0x2D786C, 4))
    assert not setter[0x2D786C]


def links(d):
    # STR Xprev,[Xnext,#0x28] near STR Xnext,[Xprev]. Candidates include insertions.
    # Keep reuses of these registers to avoid thinning matches by local heuristics.
    hits = []
    for lo, hi in DCP_PARTS:
        for i, (v,) in enumerate(struct.iter_unpack("<I", d[lo:hi])):
            if v & 0xFFFFFC00 != 0xF9001400:
                continue
            pc = lo + 4*i
            nxt, prev = (v >> 5) & 31, v & 31
            if 31 in (nxt, prev) or nxt == prev:
                continue
            region = d[max(lo, pc-128):min(hi, pc+132)]
            if any(u == 0xF9000000 | prev << 5 | nxt for u, in struct.iter_unpack("<I", region)):
                hits.append(pc)
    append = {0x1DD738, 0x25A860, 0x25A968, 0x25AA6C, 0x25AB7C, 0x25AD08, 0x25AED0,
              0x25AFF0, 0x25B104, 0x25B21C}
    for pc in append:
        verify(d, {pc-4: "str xzr, [x9, #0x20]!"})
    assert len(hits) == 16
    assert set(hits) - append == {0x1DC864, 0x25812C, 0x258228, 0x25A380, 0x29763C, 0x334B34}
    verify(d, {
        0x2580EC: "ldr x22, [x0, #0x20]", 0x258100: "ldr x0, [x22, #0x38]",
        0x25811C: "ldr x20, [x22, #0x10]", 0x258124: "ldp x8, x9, [x20, #0x20]",
        0x25812C: "str x9, [x8, #0x28]", 0x258134: "str x9, [x22, #0x18]", 0x258138: "str x8, [x9]",
        0x25813C: "ldr w8, [x20]", 0x2581D4: "ldr x22, [x19, #0x28]",
        0x2581DC: "ldr x0, [x22, #0x38]", 0x2581F0: "ldr x19, [x22, #0x10]",
        0x258220: "ldp x8, x9, [x19, #0x20]", 0x258228: "str x9, [x8, #0x28]",
        0x258230: "str x9, [x22, #0x18]", 0x258234: "str x8, [x9]", 0x258238: "ldp x21, x25, [x19]",
        0x25A328: "ldr x0, [x0, #0x38]", 0x25A334: "ldr x20, [x19, #0x10]",
        0x25A348: "ldrb w10, [x8], #1", 0x25A34C: "ldrb w11, [x9], #1",
        0x25A360: "ldr x8, [x20, #0x20]", 0x25A378: "ldr x9, [x20, #0x28]",
        0x25A380: "str x9, [x8, #0x28]", 0x25A388: "str x9, [x19, #0x18]", 0x25A38C: "str x8, [x9]",
        0x297618: "ldr x8, [x0, #0x6560]", 0x29761C: "ldr x20, [x8, #0x28]",
        0x297620: "ldr x0, [x20, #0x38]", 0x297634: "ldp x8, x9, [x19, #0x20]",
        0x29763C: "str x9, [x8, #0x28]", 0x297644: "str x9, [x20, #0x18]", 0x29764C: "str x8, [x9]",
        0x297650: "ldrh w1, [x19]", 0x297658: "ldr w2, [x19, #4]", 0x297680: "ldr x19, [x20, #0x10]",
        0x334B14: "ldr x20, [x19, #0x1e18]", 0x334B1C: "ldr x21, [x20, #0x11f8]",
        0x334B20: "cbz x21, #0x334b70", 0x334B24: "ldr x0, [x20, #0x11e8]",
        0x334B2C: "ldp x8, x9, [x21, #0x20]", 0x334B34: "str x9, [x8, #0x28]",
        0x334B3C: "str x9, [x20, #0x1200]", 0x334B44: "str x8, [x9]", 0x334B60: "blraa x8, x16",
        0x334B6C: "b #0x334b1c", 0x334B80: "bl #0x2b144", 0x334B84: "str xzr, [x19, #0x1e18]",
    })
    g = cfg(d, 0x334B14, 0x334B88)
    mandatory(g, 0x334B14, 0x334B84, 0x334B1C, 0x334B20, 0x334B70)
    assert g[0x334B6C] == {0x334B1C}
    return len(hits)


def main():
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    d = raw[4096:]
    count = capabilities(d)
    buffers(d)
    records(d)
    local_input(d)
    print(json.dumps({
        "scope": "J604 26D5036l, static operation and list structures only",
        "eight_slot_match": count, "buffer_class_construction_ids": [158, 160, 161],
        "block_47_supported_operations_at_registration": [1],
        "list_store_pair_candidates": links(d),
        "block_manager_removal_in_this_scan": "0x334b34, drains the list",
        "hardware_state": "not queried",
    }, indent=2))


if __name__ == "__main__":
    main()
