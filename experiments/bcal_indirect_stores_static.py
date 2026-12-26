"""Trace indirect and indexed stores near the J604 BCAL validity byte.

Pinned static analysis. The output groups program counters by destination
and distinguishes indexed register streams from in-object tables.
"""
import hashlib
import json
from collections import Counter, defaultdict

from bcal_boot_order_static import DCP_PARTS, calls
from bcal_direction import dcp_file
from bcal_validity_writers_static import (
    Base, Sources, classify, find_writers, intersect, norm,
)
from pza_timing_override import verify
from pza_write_window_static import DIGEST


def older(src, bases):
    """Resolve one pointer load, retaining all alternate reaching definitions."""
    assert bases and all(b.kind == "load" for b in bases)
    return set().union(*(src.destination(src.ins[b.pc]) for b in bases))


def counters(src, indirect):
    by_pointer = defaultdict(list)
    for p, ins in src.ins.items():
        if ins.mnemonic.startswith("cas"):
            base, = src.destination(ins)
            assert base.kind == "load" and base.off == 8 and not base.indexed
            assert ins.mnemonic in ("casa", "casl")
            by_pointer[base.pc].append((p, ins.mnemonic))
    sites = set()
    for p, (n, bases) in indirect.items():
        if len(bases) != 1:
            continue
        base, = bases
        if base.off != 16 or base.indexed:
            continue
        assert base.kind == "load" and n == 4
        ins = src.ins[p]
        assert ins.mnemonic == "str"
        reg = norm(ins.reg_name(ins.operands[0].reg))
        q, = src.definitions(p, reg)
        update = src.ins[q]
        assert update.mnemonic in ("add", "subs") and update.op_str == "w8, w8, #1"
        r, = src.definitions(q, reg)
        assert src.ins[r].mnemonic == "ldr" and src.destination(src.ins[r]) == bases
        by_pointer[base.pc].append((p, update.mnemonic))
        sites.add(p)
    assert len(by_pointer) == 57 and len(sites) == 114
    assert all([op for _, op in sorted(group)] == ["casa", "add", "subs", "casl"]
               for group in by_pointer.values())
    # Each atomic site is counted separately from ordinary stores.
    return sites


def streams(d, src, indirect):
    sites, roots, getters = set(), Counter(), set()
    for p, (n, bases) in indirect.items():
        if n != 4 or not all(b.kind == "load" and b.indexed and b.off == 0 for b in bases):
            continue
        ins = src.ins[p]
        assert ins.mnemonic == "str" and ins.op_str.endswith(", uxtw]")
        sources = older(src, bases)
        assert all(b.off == 0 and not b.indexed for b in sources)
        roots[tuple(sorted({b.reg if b.kind == "in" else b.kind for b in sources}))] += 1
        getters.update(b.pc for b in sources if b.kind == "call")
        sites.add(p)
    assert roots == {("x1",): 139, ("x0",): 2, ("call",): 17, ("call", "x1"): 2}
    assert getters == {0x2C69F8, 0x2C7330, 0x2C7A44, 0x2C80A8, 0x2CCB38,
                       0x2CE8A8, 0x2CE9F4, 0x2D0A14, 0x2D0BE4, 0x2D2CE4}
    for q in getters:
        assert src.ins[q].mnemonic == "blraa"
        assert src.ins[q-4].mnemonic == "movk"
        assert src.ins[q-4].op_str == "x16, #0x2556, lsl #48"
    # The two x0 cases use the stream as first argument, not BLM as first argument.
    assert {p for p in sites if any(b.kind == "in" and b.reg == "x0"
                                   for b in older(src, indirect[p][1]))} == {0x2C6DAC, 0x2C6DF8}
    verify(d, {
        0x2C6D88: "ldr w8, [x0, #0xc]", 0x2C6D8C: "mov w20, #0x5548",
        0x2C6D90: "movk w20, #0x6b, lsl #16", 0x2C6D94: "add w9, w8, w20", 0x2C6D98: "ldr x8, [x0]",
        0x2C6DA4: "add w1, w9, #0x118", 0x2C6DA8: "and w9, w1, #0xfffffffc",
        0x2C6DAC: "str w2, [x8, w9, uxtw]", 0x2C6DD4: "ldr x8, [x19]",
        0x2C6DD8: "ldp w9, w10, [x19, #8]", 0x2C6DF0: "add w1, w10, w20",
        0x2C6DF4: "and w9, w1, #0xfffffffc", 0x2C6DF8: "str w2, [x8, w9, uxtw]",
    })
    return sites


def side_allocations(d, src, stores, indirect):
    # Separate objects of 32 and 1752 bytes, plus a pair of views of one
    # zone-sized allocation. Check the zero assignments on teardown too.
    for field, size, alloc, save, clears in [
        (0xA8, 0x6D8, 0x2D872C, 0x2D87DC, [0x2D8874, 0x2D8E98]),
        (0xB8, 0x20, 0x2D84B0, 0x2D851C, [0x2D8E6C]),
    ]:
        refs = [p for p, n, bs in stores + list(src.bulk())
                if any(b.kind == "in" and b.reg == "x0" and intersect(field, field+8, b, n)
                       for b in bs)]
        assert refs == [save] + clears
        assert src.const(alloc, "x0") == size
        assert src.values(save, "x22") == {Base("call", alloc, "x0")}
        assert all(src.ins[p].op_str.startswith("xzr,") for p in clears)
    for p in (0x2D8814, 0x2D8818):
        assert src.values(p, "x0") == {Base("call", 0x2D880C, "x0")}
    assert src.values(0x2D855C, "x21") == {Base("in", 0x2D8468, "x0", 0x2485C)}
    assert src.values(0x2D8804, "x10") == {Base("in", 0x2D8468, "x0", 0x98)}
    verify(d, {
        0x2D84AC: "mov w0, #0x20", 0x2D84B0: "bl #0x2ae54", 0x2D851C: "str x22, [x19, #0xb8]",
        0x2D855C: "str x21, [sp, #8]", 0x2D8568: "blraa x9, x17", 0x2D871C: "mov w0, #0x6d8",
        0x2D872C: "bl #0x2ae54", 0x2D8738: "mov x22, x0", 0x2D8784: "ldr x9, [sp, #8]",
        0x2D87CC: "ldr w8, [x9]", 0x2D87DC: "str x22, [x19, #0xa8]", 0x2D87E0: "cbz w8, #0x2d8838",
        0x2D87E4: "ldr w9, [x9, #4]", 0x2D87E8: "cbz w9, #0x2d8838", 0x2D87EC: "mul w21, w9, w8",
        0x2D87F0: "stp w8, w9, [x22, #0x2c]", 0x2D87F4: "ubfiz x8, x21, #3, #0x20",
        0x2D87FC: "add x10, x19, #0x98", 0x2D8800: "csinc x0, x8, xzr, hi",
        0x2D8804: "str x10, [x22, #0x6d0]", 0x2D8808: "str w21, [x22, #0x28]",
        0x2D880C: "bl #0x2ae54", 0x2D8814: "stp x0, x21, [x22]",
        0x2D8818: "stp x0, x21, [x22, #0x10]", 0x2D8874: "str xzr, [x19, #0xa8]",
        0x2D8E6C: "str xzr, [x19, #0xb8]", 0x2D8E98: "str xzr, [x19, #0xa8]",
    })
    groups = defaultdict(set)
    for p, (n, bases) in indirect.items():
        if any(b.kind != "load" or b.indexed for b in bases):
            continue
        origin = older(src, bases)
        for field, size in ((0xA8, 0x6D8), (0xB8, 0x20)):
            if not all(b.kind == "in" and b.reg == "x0" and b.off == field and not b.indexed
                       for b in origin):
                continue
            assert all(0 <= b.off and b.off + n <= size for b in bases)
            if field == 0xA8:
                assert all(b.off >= 0x20 and b.off + n <= 0x6D0 for b in bases)
            groups[field].add(p)
    assert len(groups[0xA8]) == 24 and len(groups[0xB8]) == 3
    zone_sites = {0x2C7BFC, 0x2CE95C, 0x2CE988, 0x2D43D0}
    for p in zone_sites:
        n, bases = indirect[p]
        assert n == 8
        roots = older(src, {b for b in bases if b.kind == "load"})
        assert all(b.off == 0x10 and not b.indexed for b in roots)
        assert all(b.kind == "in" and b.reg == "x0" and b.off == 0xA8 and not b.indexed
                   for b in older(src, roots))
    verify(d, {
        0x2C7BC8: "ldr x0, [x0, #0xa8]", 0x2C7BD8: "ldr x9, [x0, #0x18]",
        0x2C7BF4: "ldr x8, [x0, #0x10]", 0x2C7BFC: "str xzr, [x8], #8", 0x2C7C08: "b.hi #0x2c7bfc",
        0x2CE8AC: "ldr x21, [x19, #0xa8]", 0x2CE930: "ldr x15, [x21, #0x18]",
        0x2CE938: "cmp x15, w14, uxtw", 0x2CE93C: "b.ls #0x2cedc8",
        0x2CE940: "ldr x17, [x21, #0x10]", 0x2CE94C: "ldr x1, [x17, x0, lsl #3]",
        0x2CE950: "add x3, x1, w2, uxth", 0x2CE95C: "str x3, [x17, x0, lsl #3]",
        0x2CE96C: "cmp x15, w1, uxtw", 0x2CE970: "b.ls #0x2cedc8",
        0x2CE978: "ldr x2, [x17, w1, uxtw #3]", 0x2CE984: "add x0, x2, x3",
        0x2CE988: "str x0, [x17, w1, uxtw #3]", 0x2D4250: "ldr x20, [x0, #0xa8]",
        0x2D43AC: "ldr x10, [x20, #0x18]", 0x2D43B4: "cmp x10, x11", 0x2D43B8: "b.ls #0x2d44a0",
        0x2D43BC: "ldr x10, [x20, #0x10]", 0x2D43C4: "ldr x12, [x9, x11, lsl #3]",
        0x2D43C8: "ldr x13, [x10, x11, lsl #3]", 0x2D43CC: "add x12, x13, x12",
        0x2D43D0: "str x12, [x10, x11, lsl #3]",
    })
    return {"object_at_a8": groups[0xA8], "object_at_b8": groups[0xB8],
            "zone_accumulator": zone_sites}


def slots(d, src, indirect):
    sites = {0x2D698C, 0x2D6990, 0x2D6994, 0x2D732C, 0x2D7358}
    branch, _ = calls(d, DCP_PARTS, [0x2D6A7C])
    assert branch[0x2D6A7C] == [0x2D6964]
    assert src.values(0x2D6AC0, "x0") == {Base("call", 0x2D6AB0, "x0")}
    for p in sites:
        bases = indirect[p][1]
        assert all(b.kind in {"cycle", "load"} for b in bases)
        origin = older(src, {b for b in bases if b.kind == "load"})
        assert all(b.kind == "in" and b.reg == "x0" and b.off == 0x430 and b.indexed
                   for b in origin)
    verify(d, {
        0x2D68D0: "ldr x21, [x2]", 0x2D68D4: "cmp w21, #2", 0x2D68D8: "b.hi #0x2d69f4",
        0x2D68E8: "and x10, x21, #3", 0x2D6948: "add x12, x19, #0x420",
        0x2D6954: "add x20, x12, x10, lsl #5", 0x2D6958: "mul w1, w9, w8", 0x2D695C: "mov x0, x20",
        0x2D6964: "bl #0x2d6a7c", 0x2D6968: "ldr x10, [x20, #0x18]",
        0x2D6970: "ldr x8, [x20, #0x10]", 0x2D6978: "add x9, x10, x10, lsl #4",
        0x2D6980: "add x9, x8, x9, lsl #2", 0x2D698C: "str wzr, [x8, #0x40]",
        0x2D6990: "stp q0, q0, [x8]", 0x2D6994: "stp q0, q0, [x8, #0x20]",
        0x2D6998: "add x8, x8, #0x44", 0x2D69A4: "b.gt #0x2d6984",
        0x2D6AA0: "add x8, x20, x20, lsl #4", 0x2D6AA4: "lsl x8, x8, #2", 0x2D6AB0: "bl #0x2ae54",
        0x2D6ABC: "stp x0, x20, [x19]", 0x2D6AC0: "stp x0, x20, [x19, #0x10]",
    })
    verify(d, {
        0x2D7248: "cmp w24, #2", 0x2D724C: "b.hi #0x2d72ac", 0x2D72CC: "and x9, x24, #3",
        0x2D72D0: "add x8, x19, #0x420", 0x2D72D4: "add x27, x8, x9, lsl #5",
        0x2D72DC: "ldr x10, [x27, #0x18]", 0x2D72E0: "cmp x8, x10", 0x2D72E4: "b.hs #0x2d739c",
        0x2D7300: "ldr x9, [x27, #0x10]", 0x2D7308: "add x8, x8, x8, lsl #4",
        0x2D730C: "add x24, x9, x8, lsl #2", 0x2D732C: "str w26, [x24, #0x3c]",
        0x2D7358: "strb w9, [x24, #0x40]",
    })
    return sites

def indexed_fields(d, stores):
    # Delimit the dynamic terms instead of assuming that a fixed addend
    # is a lower bound. All indices below are zero-based or zero-extended.
    entries = {}
    for p, n, bases in stores:
        for b in bases:
            if b.kind == "in" and b.reg == "x0" and b.indexed:
                assert p not in entries
                entries[p] = b
    assert Counter(b.pc for b in entries.values()) == {
        0x2C99E0: 3, 0x2CB344: 7, 0x2CE498: 11, 0x2CF4B0: 1, 0x2CF954: 2,
        0x2D6860: 9, 0x2D6A08: 1, 0x2D71CC: 2, 0x2D8468: 7,
    }
    assert min(b.off for b in entries.values()) == 0x348
    # Three bank records with strides 0x48 and 0x20.
    verify(d, {
        0x2D68E8: "and x10, x21, #3", 0x2D68F0: "lsl x11, x10, #3", 0x2D68F4: "add x9, x19, #0x348",
        0x2D68F8: "bfi x11, x21, #6, #2", 0x2D68FC: "add x21, x9, x11",
        0x2D6900: "strh w8, [x21, #0x3e]", 0x2D6A1C: "cmp w1, #2", 0x2D6A20: "b.hi #0x2d6a6c",
        0x2D6A24: "mov w21, w1", 0x2D6A28: "add x8, x0, #0x420",
        0x2D6A2C: "add x20, x8, x21, lsl #5", 0x2D6A40: "add x8, x21, x21, lsl #3",
        0x2D6A48: "add x9, x19, #0x348", 0x2D6A50: "add x0, x9, x8, lsl #3",
        0x2D6A54: "stp q0, q0, [x20]", 0x2D6A5C: "mov w1, #0x48", 0x2D6A68: "b #0x57c0",
        0x2D72CC: "and x9, x24, #3", 0x2D72E8: "lsl x10, x9, #3",
        0x2D72EC: "orr x9, x10, x9, lsl #6", 0x2D72F0: "add x10, x19, #0x348",
        0x2D72F4: "add x25, x10, x9", 0x2D73A0: "strb w13, [x25, #0x46]",
        0x2D73AC: "strb w9, [x25, #0x46]",
    })
    assert 0x348 + 3*0x48 == 0x420 and 0x420 + 3*0x20 == 0x480
    # Index saved around a nested loop. 13 pointers and rows of 13 words.
    verify(d, {
        0x2C9AE4: "add x24, x20, #0x4ec", 0x2C9AF8: "mov x26, xzr", 0x2C9AFC: "add x9, x20, #0x480",
        0x2C9B40: "str x26, [sp, #0x30]", 0x2C9CC8: "ldr x26, [sp, #0x30]",
        0x2C9CCC: "ldr x9, [sp, #0x20]", 0x2C9CD0: "str x0, [x9, x26, lsl #3]",
        0x2C9CD4: "cmp w8, #2", 0x2C9CD8: "b.hi #0x2ca040", 0x2C9CDC: "mov w28, #0x48",
        0x2C9CE0: "umull x8, w8, w28", 0x2C9CE4: "ldp x24, x25, [sp, #0x10]",
        0x2C9CE8: "mov w17, #0x34", 0x2C9CEC: "add x8, x8, #0x3e", 0x2C9CF0: "ldrh w8, [x25, x8]",
        0x2C9CF4: "cbz x8, #0x2c9d5c", 0x2C9CF8: "mov x9, xzr", 0x2C9D04: "mul x12, x9, x17",
        0x2C9D0C: "add x14, x24, x12", 0x2C9D10: "add x12, x14, x26, lsl #2",
        0x2C9D14: "add x9, x9, #1", 0x2C9D18: "str w13, [x12]", 0x2C9D3C: "str w16, [x12]",
        0x2C9D54: "cmp x9, x8", 0x2C9D58: "b.ne #0x2c9d04", 0x2C9D5C: "add x26, x26, #1",
        0x2C9D60: "cmp x26, #0xd", 0x2C9D64: "b.ne #0x2c9b18",
    })
    # The ring at 0x27f80 uses a 32-bit zero-extending load. Even before
    # considering the reset at 500, this cannot be a negative index.
    verify(d, {
        0x2CB4E4: "add x26, x19, #0x2b, lsl #12", 0x2CB5D8: "ldr w8, [x26, #0xe00]",
        0x2CB5DC: "add x9, x19, #0x27, lsl #12", 0x2CB5E0: "add x9, x9, #0xf80",
        0x2CB5E8: "add x9, x9, x8, lsl #5", 0x2CB5F0: "str w11, [x9]",
        0x2CB620: "str w11, [x9, #0x14]", 0x2CB624: "add w9, w8, #1", 0x2CB628: "cmp w9, #0x1f4",
        0x2CB630: "csinc w8, wzr, w8, eq", 0x2CB634: "str w8, [x26, #0xe00]",
        0x2D84BC: "add x8, x19, #0x2b, lsl #12", 0x2D84C0: "add x23, x8, #0xe00",
        0x2D8714: "str xzr, [x23]",
    })
    # Two bounded arrays, then 18 x 18, 70 halfwords and 128 vectors.
    verify(d, {
        0x2CE798: "ldr w10, [x21]", 0x2CE7A8: "cmp w10, #0x8c", 0x2CE7AC: "b.hs #0x2cedc8",
        0x2CE7B4: "add x11, x19, #0x24, lsl #12", 0x2CE7B8: "add x11, x11, #0x870",
        0x2CE7BC: "add x10, x11, x10, lsl #5", 0x2CE7F0: "str x9, [x10]", 0x2CEA7C: "ldr w16, [x21]",
        0x2CEA80: "add x12, x19, #0x25, lsl #12", 0x2CEA90: "add x12, x12, #0x9f8",
        0x2CEA94: "mov w17, #0x14", 0x2CEAA4: "cmp w16, #0x1e0", 0x2CEAA8: "b.hs #0x2cedc8",
        0x2CEAAC: "umull x16, w16, w17", 0x2CEAB0: "add x2, x12, x16", 0x2CEABC: "str w16, [x2]",
        0x2CF74C: "mov x22, xzr", 0x2CF750: "add x9, x20, #0x2b, lsl #12",
        0x2CF768: "add x21, x9, #0xe90", 0x2CF770: "add x8, x22, x22, lsl #3",
        0x2CF774: "mov x23, xzr", 0x2CF778: "lsl x24, x8, #1", 0x2CF7F0: "add x9, x23, x24",
        0x2CF7F4: "add x23, x23, #1", 0x2CF7F8: "str w8, [x21, x9, lsl #2]",
        0x2CF7FC: "cmp x23, #0x12", 0x2CF800: "b.ne #0x2cf77c", 0x2CF804: "add x22, x22, #1",
        0x2CF808: "cmp x22, #0x12", 0x2CF80C: "b.ne #0x2cf770",
    })
    verify(d, {
        0x2D0730: "mov x8, xzr", 0x2D0738: "mov w11, #0x46", 0x2D0794: "add x10, x19, #0x704",
        0x2D07B4: "strh w12, [x10, x8, lsl #1]", 0x2D07B8: "add x8, x8, #1",
        0x2D07BC: "subs x11, x11, #1", 0x2D07C0: "b.ne #0x2d0798", 0x2D07D0: "mov x8, xzr",
        0x2D07E0: "add x10, x19, #0x79a", 0x2D07E4: "mov w11, #0x400", 0x2D07F0: "lsl x12, x8, #1",
        0x2D07F8: "add x8, x8, #8", 0x2D0844: "str q3, [x10, x12]", 0x2D0848: "subs x11, x11, #8",
        0x2D084C: "b.ne #0x2d07e8",
    })
    # Initialization follows the same direction, including the sample array.
    verify(d, {
        0x2D8578: "mov x8, xzr", 0x2D8580: "mov w10, #0x1c60", 0x2D8584: "add x9, x19, #0xf9c",
        0x2D8588: "movk w10, #1, lsl #16", 0x2D858C: "lsl x11, x8, #1", 0x2D8590: "add x8, x8, #8",
        0x2D8594: "str q0, [x9, x11]", 0x2D8598: "subs x10, x10, #8", 0x2D859C: "b.ne #0x2d858c",
        0x2D8610: "mov x22, xzr", 0x2D8614: "add x27, x19, #0x420", 0x2D8618: "mov w28, #3",
        0x2D861C: "add x21, x27, x22, lsl #5", 0x2D862C: "str xzr, [x21]",
        0x2D8630: "add x22, x22, #1", 0x2D8634: "stp xzr, xzr, [x21, #8]",
        0x2D8638: "str xzr, [x21, #0x18]", 0x2D863C: "subs x28, x28, #1", 0x2D8640: "b.ne #0x2d861c",
        0x2D8644: "mov x8, xzr", 0x2D864C: "add x9, x19, #0x24, lsl #12",
        0x2D8650: "add x9, x9, #0x870", 0x2D8654: "mov w10, #0x8d", 0x2D8668: "add x11, x9, x8",
        0x2D866C: "add x8, x8, #0x20", 0x2D8670: "sub x10, x10, #1", 0x2D8674: "stp q0, q0, [x11]",
        0x2D8678: "cmp x10, #1", 0x2D867C: "b.hi #0x2d8668", 0x2D8680: "mov x8, xzr",
        0x2D8684: "add x9, x19, #0x25, lsl #12", 0x2D8688: "add x9, x9, #0x9f8",
        0x2D868C: "mov w10, #0x1e1", 0x2D8690: "add x11, x9, x8", 0x2D8694: "add x8, x8, #0x14",
        0x2D8698: "sub x10, x10, #1", 0x2D869C: "stp xzr, xzr, [x11]",
        0x2D86A0: "str wzr, [x11, #0x10]", 0x2D86A4: "cmp x10, #1", 0x2D86A8: "b.hi #0x2d8690",
    })
    assert 0x79A + 1024*2 == 0xF9A < 0xF9C
    assert 0xF9C + 0x11C60*2 == 0x2485C
    return len(entries)


def audit(d):
    src = Sources(d)
    totals = find_writers(d, src)
    stores = list(src.stores())
    indirect = {p: (n, bs) for p, n, bs in stores if classify(bs) == "load"}
    groups = {"paired_counts": counters(src, indirect),
              "stream_words": streams(d, src, indirect),
              **side_allocations(d, src, stores, indirect),
              "slot_buffers": slots(d, src, indirect)}
    assert set().union(*groups.values()) == set(indirect)
    assert sum(map(len, groups.values())) == len(indirect) == 310
    counts = {key: len(value) for key, value in groups.items()}
    return {"ordinary_stores": totals["store_sites"], "additional_atomic_sites": 114,
            "indirect_sites": counts, "indexed_x0": indexed_fields(d, stores)}


def main():
    if not __debug__:
        raise RuntimeError("Run without -O so the assertions are active.")
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    print(json.dumps({"check": "PASS", "static_only": True, "dcp_sha256": DIGEST,
                      **audit(raw[4096:])}, indent=2))


if __name__ == "__main__":
    main()
