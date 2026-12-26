"""J604: find stores and copies that can cover the BLM validity byte.

This is static, intraprocedural reaching-definition analysis of a pinned
AArch64 image. No firmware or hardware execution. Index bounds, stack reloads
and calls returning pointers are recorded separately from fixed addresses.
"""
import hashlib
import json
import struct
from collections import Counter, defaultdict
from functools import lru_cache
from typing import NamedTuple

from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs
from capstone.arm64 import ARM64_OP_IMM, ARM64_OP_MEM, ARM64_OP_REG

from bcal_boot_order_static import BLM, DCP_PARTS, calls, cfg, mandatory, reachable, slot
from bcal_direction import dcp_file
from pza_timing_override import verify, word
from pza_write_window_static import DIGEST


REGIONS = ((0x2C5684, 0x2C8DA0), (0x2C99E0, 0x2D8F54))
VALID = 0x1D0
BULK = {0x57C0: "x1", 0x59FC: "x2"}


SPILLS = {
    (0x2D7FF0, "x15"): (0x2D7F48, "x0"),
    (0x2D80F8, "x8"): (0x2D7F48, "x0"),
    (0x2D8108, "x9"): (0x2D7F48, "x0"),
    (0x2C9CCC, "x9"): (0x2C9B10, "x9"),
    (0x2C9CE4, "x24"): (0x2C9B14, "x24"),
    (0x2C9CE4, "x25"): (0x2C9B14, "x25"),
}


class Base(NamedTuple):
    kind: str
    pc: int
    reg: str
    off: int = 0
    indexed: bool = False

    def plus(self, n):
        return self._replace(off=self.off+n)


def norm(reg):
    if reg is None:
        return ""
    if reg == "fp":
        return "x29"
    if reg == "lr":
        return "x30"
    return "x"+reg[1:] if reg.startswith("w") else reg


def width(i):
    m = i.mnemonic
    if m in ("strb", "sturb"):
        return 1
    if m in ("strh", "sturh"):
        return 2
    assert m in ("str", "stur", "stp", "stlr"), (hex(i.address), m)
    unit = {"q": 16, "x": 8, "d": 8, "w": 4, "s": 4}[i.op_str[0]]
    return unit * (2 if m == "stp" else 1)


def memory(i):
    return next(o for o in i.operands if o.type == ARM64_OP_MEM)


class Sources:
    """Look backwards from uses. Keep alternatives at conditional branches."""
    def __init__(self, d, *, regions=None):
        regions = REGIONS if regions is None else tuple(regions)
        md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
        md.detail = True
        self.ins, edges = {}, {}
        for start, end in regions:
            self.ins.update((i.address, i) for i in md.disasm(d[start:end], start))
            edges.update(cfg(d, start, end))
        assert len(self.ins) == sum((q-p)//4 for p, q in regions)
        self.pred = defaultdict(set)
        self.kills = {}
        for p, ends in edges.items():
            for q in ends:
                # Separately referenced entries can follow error paths.
                if q in (0x2D6AD0, 0x2D8904):
                    continue
                if self.ins[p].mnemonic == "bl" and self.ins[q].mnemonic == "pacibsp":
                    continue
                self.pred[q].add(p)
            i = self.ins[p]
            writes = {norm(i.reg_name(r)) for r in i.regs_access()[1]}
            if i.mnemonic in ("cmp", "cmn", "tst"):
                writes.clear()  # alias compares write flags only
            if i.mnemonic in ("bl", "blraa", "blraaz"):
                writes.update(f"x{r}" for r in range(19))
            self.kills[p] = writes

    @lru_cache(None)
    def definitions(self, pc, reg):
        todo = [pc]
        seen, result = set(), set()
        while todo:
            p = todo.pop()
            if p in seen:
                continue
            seen.add(p)
            if not self.pred[p]:
                result.add(~p)
                continue
            for before in self.pred[p]:
                if reg in self.kills[before]:
                    result.add(before)
                else:
                    todo.append(before)
        return tuple(sorted(result))

    def values(self, pc, reg, seen=frozenset()):
        reg = norm(reg)
        if reg in ("sp", "xzr", ""):
            return {Base("stack" if reg == "sp" else "imm", 0, "")}
        out = set()
        for p in self.definitions(pc, reg):
            if p < 0:
                out.add(Base("in", ~p, reg))
            elif (p, reg) in seen or len(seen) >= 24:
                out.add(Base("cycle", p, reg))
            else:
                out |= self.source(p, reg, seen | {(p, reg)})
        return out

    def const(self, pc, reg, seen=frozenset()):
        choices = self.values(pc, reg, seen)
        if len(choices) == 1:
            v = next(iter(choices))
            if v.kind == "imm" and not v.indexed:
                return v.off
        return None

    def source(self, p, reg, seen):
        i = self.ins[p]
        m = i.mnemonic
        ops = i.operands

        def read(k):
            return self.values(p, i.reg_name(ops[k].reg), seen)

        def imm(k):
            return ops[k].imm << ops[k].shift.value

        if m in ("bl", "blraa", "blraaz"):
            return {Base("call", p, reg)}
        if i.writeback:
            a = memory(i).mem
            if norm(i.reg_name(a.base)) == reg:
                delta = ops[-1].imm if i.post_index else a.disp
                return {v.plus(delta) for v in self.values(p, reg, seen)}
        # Explicit spills on the paths whose store destinations reload a
        # stack pointer. See verify_spills for frame offsets and dominance.
        if (p, reg) in SPILLS:
            save, src = SPILLS[p, reg]
            return self.values(save, src, seen)
        if m.startswith("ld"):
            return {Base("load", p, reg)}
        if m in ("adrp", "adr"):
            return {Base("image", p, reg)}
        if m == "mov":
            if ops[1].type == ARM64_OP_IMM:
                return {Base("imm", 0, "", imm(1))}
            if ops[1].type == ARM64_OP_REG:
                return read(1)
        if m == "movk":
            old = self.const(p, reg, seen)
            if old is not None:
                v = (old & ~(0xFFFF << ops[1].shift.value)) | imm(1)
                return {Base("imm", 0, "", v)}
        if m in ("add", "sub", "adds", "subs"):
            sign = 1 if m.startswith("add") else -1
            if ops[2].type == ARM64_OP_IMM:
                return {v.plus(sign*imm(2)) for v in read(1)}
            # Keep the base for variable register offsets. Do not assume any
            # range for a nonconstant index, or a particular iteration count.
            if ops[2].type == ARM64_OP_REG:
                n = self.const(p, i.reg_name(ops[2].reg), seen)
                if n is not None and not ops[2].ext:
                    return {v.plus(sign*(n << ops[2].shift.value)) for v in read(1)}
                bases = read(1)
                if sign == 1 and not ops[2].ext and not ops[2].shift.value:
                    bases |= read(2)
                return {v._replace(indexed=True) for v in bases}
        if m == "csel":
            return read(1) | read(2)
        return {Base("other", p, reg)}

    def destination(self, i):
        a = memory(i)
        bases = self.values(i.address, i.reg_name(a.mem.base))
        if not a.mem.index:
            return {v.plus(a.mem.disp) for v in bases}
        n = self.const(i.address, i.reg_name(a.mem.index))
        if n is not None and not a.ext:
            return {v.plus(a.mem.disp+(n << a.shift.value)) for v in bases}
        return {v.plus(a.mem.disp)._replace(indexed=True) for v in bases}

    def stores(self):
        for p, i in self.ins.items():
            if i.mnemonic.startswith("st"):
                yield p, width(i), self.destination(i)

    def bulk(self):
        for p, i in self.ins.items():
            if i.mnemonic in ("bl", "b") and i.operands[0].imm in BULK:
                size_reg = BULK[i.operands[0].imm]
                yield p, self.const(p, size_reg), self.values(p, "x0")


def verify_spills(d, stores):
    verify(d, {
        0x2D7C58: "add x29, sp, #0x20", 0x2D7F48: "stur x0, [x29, #-8]",
        0x2D7FF0: "ldur x15, [x29, #-8]", 0x2D80F8: "ldur x8, [x29, #-8]",
        0x2D8108: "ldur x9, [x29, #-8]", 0x2C9AFC: "add x9, x20, #0x480",
        0x2C9B00: "add x8, x20, #0x420", 0x2C9B10: "stp x9, x8, [sp, #0x20]",
        0x2C9B14: "stp x24, x25, [sp, #0x10]", 0x2C9CCC: "ldr x9, [sp, #0x20]",
        0x2C9CE4: "ldp x24, x25, [sp, #0x10]", 0x2CFC8C: "adrp x16, #0x2d6000",
        0x2CFC90: "add x16, x16, #0xad0", 0x2D6ACC: "bl #0x33064", 0x2D8900: "bl #0x33064",
    })
    slot(d, 0x87B620, 0x48, 0x2D8904, 0x22FA)
    for (load, src), (save, _) in SPILLS.items():
        if load > 0x2D0000:
            entry, stop, offset = 0x2D7C4C, 0x2D812C, 0x18  # x29 = sp + 0x20
        else:
            entry, stop = 0x2C99E0, 0x2CA57C
            offset = {"x9": 0x20, "x24": 0x10, "x25": 0x18}[src]
        mandatory(cfg(d, entry, stop), entry, load, save)
        hits = [p for p, n, bases in stores if save <= p < load and any(
            v.kind == "stack" and not v.indexed and v.off < offset+8 and v.off+n > offset
            for v in bases)]
        assert hits == [save]


def classify(bases):
    # A scaled integer term may add more than one possible source. Report
    # the common root, without treating a variable term as a constant zero.
    roots = {v.reg if v.kind == "in" else v.kind for v in bases
             if v.kind in {"in", "stack", "load", "call"}}
    assert len(roots) == 1, bases
    return roots.pop()


def intersect(lo, hi, v, n):
    return not v.indexed and n is not None and v.off < hi and v.off+n > lo


def find_writers(d, src):
    stores, bulk = list(src.stores()), list(src.bulk())
    verify_spills(d, stores)
    assert len(src.ins) == 19236
    by_width = Counter(n for _, n, _ in stores)
    assert by_width == {1: 119, 2: 49, 4: 565, 8: 307, 16: 728, 32: 66}
    families = Counter(classify(b) for _, _, b in stores)
    assert families == {"stack": 894, "load": 310, "call": 194, "x0": 309,
                        "x1": 71, "x2": 11, "x3": 2, "x4": 43}
    for _, _, bases in stores + bulk:
        for v in bases:
            if v.kind == "call":
                assert v.reg == "x0" and src.ins[v.pc].op_str == "#0x2ae54"
            if v.kind == "load":
                # Fields on loaded pointers are separate unless an alias is
                # proven. No assertion of disjointness for arbitrary aliases.
                assert memory(src.ins[v.pc]).mem.disp in (0, 0x10, 0xA8, 0xB8)
    hits = [(p, v) for p, n, bases in stores for v in bases
            if intersect(VALID, VALID+1, v, n)]
    assert hits == [(p, Base("in", 0x2D7C4C, "x0", VALID)) for p in (0x2D7C68, 0x2D8120)]
    header = [(p, v, n) for p, n, bases in stores for v in bases
              if v.kind == "in" and v.reg == "x0" and intersect(0xC4, 0x1D4, v, n)]
    assert len(header) == 31 and all(v.pc == 0x2D7C4C for _, v, _ in header)
    assert max(v.off+n for _, v, n in header if v.off < VALID) == VALID
    variable = [(p, v) for p, _, bases in stores for v in bases
                if v.kind == "in" and v.reg == "x0" and v.indexed]
    assert len(variable) == 43 and min(v.off for _, v in variable) == 0x348
    assert {v.pc for _, v in variable} == {
        0x2C99E0, 0x2CB344, 0x2CE498, 0x2CF4B0, 0x2CF954,
        0x2D6860, 0x2D6A08, 0x2D71CC, 0x2D8468,
    }
    assert Counter(classify(b) for _, _, b in bulk) == {
        "x0": 22, "x1": 1, "x4": 1, "stack": 12, "call": 3,
    }
    assert Counter(src.ins[p].operands[0].imm for p, _, _ in bulk) == {
        0x57C0: 33, 0x59FC: 6,
    }
    assert [p for p, n, b in bulk if classify(b) == "x0" and any(
        intersect(VALID, VALID+1, v, n) for v in b)] == [0x2D8574]
    assert [(p, v.off, n) for p, n, b in bulk for v in b if v.kind == "in"
            and v.reg == "x0" and (v.indexed or n is None)] == [
        (0x2D6A68, 0x348, 0x48), (0x2D8104, 0xF9C, None),
    ]
    assert [(p, classify(b)) for p, _, b in bulk if classify(b) in {"x1", "x4"}] == [
        (0x2D15C0, "x1"), (0x2D41A4, "x4"),
    ]
    return {"instructions": len(src.ins), "store_sites": len(stores),
            "store_roots": dict(families), "widths": dict(by_width),
            "fixed_header_stores": len(header), "variable_x0_stores": len(variable),
            "bulk_calls_or_tail_branches": len(bulk), "bulk_to_x0": 22,
            "fixed_byte_writers": [hex(p) for p, _ in hits], "whole_header_clear": "0x2d8574"}


def reset_and_neighbors(d):
    # Two references using the same signature. Only the 41-slot loop
    # reaches the BLM object. The other creates a different 0x90-byte object.
    branch, tags = calls(d, DCP_PARTS, [0x2D8468], [0x5B9F])
    assert not branch[0x2D8468] and tags[0x5B9F] == [0x3238D4, 0x326C1C]
    slot(d, BLM, 0x10, 0x2D8468, 0x5B9F)
    slot(d, 0x87EB50, 0x10, 0x23AB18, 0x5B9F)
    verify(d, {
        0x32100C: "mov w0, #0xc8c8", 0x321010: "movk w0, #2, lsl #16", 0x321014: "bl #0x2ae54",
        0x32102C: "adrp x16, #0x87b000", 0x321030: "add x16, x16, #0x3f8",
        0x321034: "add x16, x16, #0x10", 0x321048: "stp x16, xzr, [x0]",
        0x3210EC: "str x0, [x19, #0x3d98]", 0x3238AC: "mov x20, xzr",
        0x3238B4: "ldr x0, [x26, x20, lsl #3]", 0x3238B8: "cbz x0, #0x323908",
        0x3238D0: "ldr x8, [x16, #0x10]!", 0x3238D4: "movk x16, #0x5b9f, lsl #48",
        0x3238D8: "blraa x8, x16", 0x323908: "add x20, x20, #1", 0x32390C: "cmp x20, #0x29",
        0x326B50: "mov w0, #0x90", 0x326B58: "bl #0x2ae54", 0x326B70: "adrp x16, #0x87e000",
        0x326B74: "add x16, x16, #0xb40", 0x326B78: "add x16, x16, #0x10",
        0x326B8C: "stp x16, xzr, [x0]", 0x326BE4: "mov x20, x0", 0x326BF8: "ldr x16, [x20]",
        0x326C10: "ldr x9, [x16, #0x10]!", 0x326C14: "mov x0, x20",
        0x326C1C: "movk x16, #0x5b9f, lsl #48", 0x326C20: "blraa x9, x16",
    })
    # Establish both boundaries. The last word before V is a count.
    # BLAH starts four bytes after V. An outgoing copy from block 57
    # overlaps the number 0x1d0 only in its separate output buffer.
    verify(d, {
        0x57CC: "mov x2, x1", 0x57D0: "eor x1, x1, x1", 0x59FC: "pacibsp", 0x5A08: "sub x3, x0, x1",
        0x5A0C: "cmp x3, x2", 0x5A14: "mov x3, x0", 0x2D7FF0: "ldur x15, [x29, #-8]",
        0x2D802C: "ldr w11, [x1, #0x118]", 0x2D8038: "str w11, [x15, #0x1cc]",
        0x2D803C: "lsl w8, w8, #1", 0x2D8040: "str w8, [x15, #0x1c8]", 0x2D8490: "mov x19, x0",
        0x2D8494: "strb wzr, [x0, #0xc0]", 0x2D856C: "add x0, x19, #0xc4",
        0x2D8570: "mov w1, #0x110", 0x2D8574: "bl #0x57c0", 0x2D85A0: "add x0, x19, #0x1d4",
        0x2D85A4: "mov w1, #0x174", 0x2D85A8: "bl #0x57c0", 0x2CFDA0: "mov w8, #0x30",
        0x2CFDC0: "str w8, [x0, #0x1c]", 0x2CFDC4: "mov w8, #0x174", 0x2CFDD8: "str w8, [x0, #0x38]",
        0x2CFE10: "adrp x16, #0x2d5000", 0x2CFE14: "add x16, x16, #0x678",
        0x2CFE1C: "stp xzr, x16, [x21, #0x40]", 0x2CFE24: "str x19, [x21, #0x60]",
        0x2CFE28: "bl #0x1dc618", 0x2D5678: "ldr w8, [x1]", 0x2D567C: "cmp w8, #1",
        0x2D5680: "b.ne #0x2d58ac", 0x2D5698: "mov x19, x0", 0x2D569C: "add x0, x0, #0x1d4",
        0x2D56A0: "mov w1, #0x174", 0x2D56A4: "bl #0x57c0", 0x2D56B4: "strb w8, [x19, #0x1d4]",
        0x2D03E0: "mov w8, #0x39", 0x2D0400: "str w8, [x0, #0x1c]", 0x2D0448: "adrp x16, #0x2d1000",
        0x2D044C: "add x16, x16, #0x52c", 0x2D045C: "str x16, [x21, #0x40]",
        0x2D0464: "add x16, x16, #0x470", 0x2D046C: "stp x16, xzr, [x21, #0x48]",
        0x2D0474: "bl #0x1dc618", 0x2D1558: "mov x8, x0", 0x2D155C: "mov w2, #0x800",
        0x2D15AC: "add x0, x1, #0xa6", 0x2D15BC: "add x1, x8, #0x79a", 0x2D15C0: "bl #0x59fc",
        0x2D1510: "bl #0x59fc", 0x2D3FFC: "mov x19, x4", 0x2D419C: "add x0, x19, x27",
        0x2D41A4: "bl #0x59fc",
    })
    # Nearest indexed range starts at 0x348 + i*0x48 with i in [0,2].
    verify(d, {
        0x2D68D4: "cmp w21, #2", 0x2D68D8: "b.hi #0x2d69f4", 0x2D68E8: "and x10, x21, #3",
        0x2D68F0: "lsl x11, x10, #3", 0x2D68F4: "add x9, x19, #0x348",
        0x2D68F8: "bfi x11, x21, #6, #2", 0x2D68FC: "add x21, x9, x11",
        0x2D6930: "stp q1, q0, [x21]", 0x2D6A1C: "cmp w1, #2", 0x2D6A20: "b.hi #0x2d6a6c",
        0x2D6A24: "mov w21, w1", 0x2D6A40: "add x8, x21, x21, lsl #3",
        0x2D6A48: "add x9, x19, #0x348", 0x2D6A50: "add x0, x9, x8, lsl #3",
        0x2D6A5C: "mov w1, #0x48", 0x2D6A68: "b #0x57c0", 0x2D72CC: "and x9, x24, #3",
        0x2D72E8: "lsl x10, x9, #3", 0x2D72EC: "orr x9, x10, x9, lsl #6",
        0x2D72F0: "add x10, x19, #0x348", 0x2D72F4: "add x25, x10, x9", 0x2D80E0: "mov w9, #0x1c60",
        0x2D80E8: "movk w9, #1, lsl #16", 0x2D80F0: "csel x8, x8, x9, lo",
        0x2D80F4: "lsl x2, x8, #1", 0x2D8100: "add x0, x8, #0xf9c", 0x2D8104: "bl #0x59fc",
    })


def receiver(d, src):
    # All normal returns merge here. No no-op completion with V clear.
    rx = cfg(d, 0x2D7C4C, 0x2D812C)
    assert {p for p, edges in rx.items() if not edges} == {0x2D7F34, 0x2D8128}
    assert src.definitions(0x2D7F28, "x8") == (0x2D7C64, 0x2D7F24, 0x2D810C)
    results = src.values(0x2D7F34, "x0")
    assert all(v.kind == "imm" and not v.indexed for v in results)
    assert {v.off & 0xFFFFFFFF for v in results} == {0, 0x80000001, 0x8000000B}
    mandatory(rx, 0x2D7C4C, 0x2D7F34, 0x2D7C68, 0x2D7F28, 0x2D7F2C)
    mandatory(rx, 0x2D810C, 0x2D7F34, 0x2D8118, 0x2D8120)
    assert reachable(rx, 0x2D80D4, 0x2D8120, omit=0x2D8104)
    assert not reachable(rx, 0x2D7CBC, 0x2D8120)
    verify(d, {
        0x2D7C5C: "ldrb w9, [x0, #0xc0]", 0x2D7C60: "mov w8, #0xb",
        0x2D7C64: "movk w8, #0x8000, lsl #16", 0x2D7C68: "strb wzr, [x0, #0x1d0]",
        0x2D7C6C: "tbnz w9, #0, #0x2d7f28", 0x2D7C70: "ldr w9, [x1]", 0x2D7C74: "cmp w9, #1",
        0x2D7C78: "b.ne #0x2d7f28", 0x2D7C7C: "cbz x5, #0x2d7cbc", 0x2D7C80: "ldr w8, [x1, #0x10c]",
        0x2D7C84: "cmp w8, w5", 0x2D7C88: "b.ls #0x2d7ce4", 0x2D7CE0: "b #0x2d7f1c",
        0x2D7CE4: "add x8, x0, #0x24, lsl #12", 0x2D7CE8: "ldr w9, [x8, #0x85c]",
        0x2D7CEC: "ldr w8, [x8, #0x860]", 0x2D7CF0: "ldr w10, [x1, #0x118]",
        0x2D7CF4: "mul w8, w8, w9", 0x2D7CF8: "cmp w10, w8", 0x2D7CFC: "b.ne #0x2d7ea8",
        0x2D7F24: "mov w8, #-0x7fffffff", 0x2D7F2C: "mov w0, w8", 0x2D7F34: "retab",
        0x2D80D4: "cbz w8, #0x2d8108", 0x2D8108: "ldur x9, [x29, #-8]", 0x2D810C: "mov w8, wzr",
        0x2D8110: "ldr w10, [x9, #0x20]", 0x2D8114: "orr w10, w10, #2",
        0x2D8118: "str w10, [x9, #0x20]", 0x2D811C: "mov w10, #1",
        0x2D8120: "strb w10, [x9, #0x1d0]", 0x2D8124: "b #0x2d7f28", 0x2D8128: "brk #1",
    })


def empty_attachment(d):
    # In a v1 record the allocation size and the transported byte count
    # differ when there are no samples. The allocator may receive 1 while
    # the count in the descriptor remains zero.
    verify(d, {
        0x1B732C: "ldr w9, [x1, #4]", 0x1B7330: "cmp w9, #0x10, lsl #12", 0x1B7334: "b.ne #0x1b7530",
        0x1B7384: "mov w10, #1", 0x1B738C: "str w10, [sp]", 0x1B74CC: "strb w2, [sp, #0xe2]",
        0x1B74F0: "strb w12, [sp, #0xf0]", 0x1B7514: "strb w11, [sp, #0xfc]",
        0x1B758C: "ldrb w8, [sp, #0xf0]", 0x1B7590: "ldrb w9, [sp, #0xfc]",
        0x1B7594: "ldrb w10, [sp, #0xe2]", 0x1B7598: "ldr w11, [x19, #0x20]",
        0x1B759C: "madd w8, w9, w8, w10", 0x1B75A0: "lsr w9, w11, #1", 0x1B75A4: "mov w10, #0x4000",
        0x1B75A8: "udiv w9, w9, w8", 0x1B75AC: "mul w21, w9, w8", 0x1B75B0: "str w9, [sp, #0x118]",
        0x1B75B4: "tst w21, #0x1fff", 0x1B75B8: "lsr w8, w21, #0xd",
        0x1B75BC: "csel w10, wzr, w10, eq", 0x1B75C0: "add w8, w10, w8, lsl #14",
        0x1B75C4: "cmp w8, #1", 0x1B75C8: "csinc w0, w8, wzr, hi", 0x1B75CC: "str w8, [sp, #0x10c]",
        0x1B75D0: "bl #0x2ae54", 0x1B75D8: "mov x20, x0", 0x1B75DC: "mov x2, x21",
        0x1B75E8: "bl #0x1c2478", 0x1B75EC: "cbz w0, #0x1b7658", 0x1B75F0: "ldr x8, [x19]",
        0x1B75F4: "ldr x5, [x19, #0x10]", 0x1B75F8: "mov x3, xzr", 0x1B75FC: "mov w4, wzr",
        0x1B7600: "mov x1, sp", 0x1B7604: "mov w0, #0x2f", 0x1B7608: "mov w2, #0x120",
        0x1B760C: "str x20, [sp, #0x110]", 0x1B7610: "blraaz x8",
    })
    # The internal transport flags come from the parser adapter, not
    # from the data. Both the global and per-panel routes share this code.
    slot(d, 0x87F1B0, 0x650, 0x262464, 0xBE43)
    slot(d, 0x87B6E0, 0x60, 0x2D77F4, 0x01DE)
    verify(d, {
        0x332884: "mov x8, x5", 0x332888: "mov w5, w4", 0x332894: "mov x6, x1",
        0x3328A8: "mov w9, w0", 0x3328B4: "cbz w5, #0x3328d4", 0x3328D8: "mov w7, w2",
        0x3328DC: "mov w11, #1", 0x3328EC: "mov x17, #0x650", 0x3328F8: "mov x0, x8",
        0x3328FC: "mov x1, xzr", 0x332900: "mov w2, w9", 0x332904: "mov w3, wzr",
        0x332908: "strb w11, [sp, #-0x10]!", 0x33290C: "movk x16, #0xbe43, lsl #48",
        0x332910: "blraa x10, x16", 0x262470: "ldr x0, [x0, #0x1e18]",
        0x262484: "add x29, sp, #0x50", 0x262490: "mov x8, x7", 0x262494: "mov x9, x6",
        0x262498: "mov x10, x1", 0x2624A0: "ldrb w11, [x29, #0x10]", 0x2624CC: "adrp x16, #0x1dc000",
        0x2624D0: "add x16, x16, #0xdf4", 0x2624DC: "stp x8, x4, [sp, #0x38]",
        0x2624E0: "mov w1, w2", 0x2624E4: "mov x3, x10", 0x2624E8: "mov x4, x9",
        0x2624EC: "mov x5, x8", 0x2624F4: "stp x0, x6, [sp, #0x28]", 0x2624F8: "add x6, sp, #8",
        0x2624FC: "mov w2, #1", 0x262500: "stp x16, x13, [sp, #0x18]",
        0x262504: "str x12, [sp, #0x48]", 0x262508: "strb w11, [sp, #5]",
        0x26250C: "strb wzr, [sp, #4]", 0x262510: "str wzr, [sp]", 0x262514: "bl #0x1dca04",
    })
    # Per-block metadata. Block 47 has only one entry: v1, data, count.
    item = 0x86EDA8 + 47*16
    assert (word(d, item), struct.unpack_from("<Q", d, item+8)[0]) == (0x3AF858, 1)
    assert struct.unpack_from("<IHH", d, word(d, item)) == (1, 0x110, 0x10C)
    verify(d, {
        0x1DCA24: "add x29, sp, #0x60", 0x1DCA3C: "mov x21, x6", 0x1DCA40: "mov x22, x5",
        0x1DCA44: "mov x27, x4", 0x1DCA58: "bl #0x1dc880", 0x1DCA60: "ldrb w28, [x29, #0x14]",
        0x1DCA64: "mov x19, x0", 0x1DCA68: "str x21, [sp, #8]", 0x1DCA6C: "cbz w28, #0x1dcb40",
        0x1DCB40: "ldr w8, [x19, #0x1c]", 0x1DCB54: "adrp x9, #0x86e000",
        0x1DCB58: "add x9, x9, #0xda8", 0x1DCB5C: "add x8, x9, x8, lsl #4",
        0x1DCB60: "ldr x10, [x8, #8]", 0x1DCB64: "cbz x10, #0x1dcc0c", 0x1DCB6C: "ldr x8, [x8]",
        0x1DCB70: "ldrb w12, [x11, #0x384]", 0x1DCB78: "ldrb w9, [x29, #0x15]",
        0x1DCB7C: "ldr w11, [x27]", 0x1DCB8C: "ldr w13, [x8]", 0x1DCB90: "cmp w13, w11",
        0x1DCB94: "b.ne #0x1dcbd8", 0x1DCB98: "ldrh w14, [x8, #4]", 0x1DCB9C: "ldrh w13, [x8, #6]",
        0x1DCBB0: "cmp x22, x15", 0x1DCBB4: "b.lo #0x1dcc0c", 0x1DCBB8: "ldr x0, [x27, x14]",
        0x1DCBBC: "mov x25, xzr", 0x1DCBC0: "cbz x0, #0x1dcd84", 0x1DCBC4: "ldr w1, [x27, x13]",
        0x1DCBC8: "mov x26, x25", 0x1DCBCC: "cbz w1, #0x1dcc14", 0x1DCBD0: "cbnz w9, #0x1dcd20",
        0x1DCBD4: "tbz w12, #0, #0x1dcd2c", 0x1DCD20: "mov x25, x1", 0x1DCD24: "mov x26, x0",
        0x1DCD28: "b #0x1dcc14", 0x1DCC14: "mov w27, wzr", 0x1DCC20: "b #0x1dcc30",
        0x1DCC30: "mov w21, #1", 0x1DCC34: "ldr x23, [sp, #8]", 0x1DCC44: "mov x1, x19",
        0x1DCC48: "mov x2, x26", 0x1DCC4C: "mov x3, x25", 0x1DCC50: "blraa x9, x8",
    })
    # x3 -> x7 -> x5. The two setter paths forward the same length.
    verify(d, {
        0x1DCDF4: "mov x8, x1", 0x1DCDF8: "ldp x10, x1, [x0, #0x20]", 0x1DCE00: "mov x7, x3",
        0x1DCE1C: "ldr x10, [x16, #0x60]!", 0x1DCE20: "mov x6, x2",
        0x1DCE2C: "movk x16, #0x1de, lsl #48", 0x1DCE30: "braa x10, x16",
        0x2D7838: "ldrb w9, [x0, #0x18]", 0x2D7840: "b.ne #0x2d7898",
        0x2D7844: "ldr x0, [x0, #0x60]", 0x2D7854: "mov x4, x6", 0x2D7858: "mov x5, x7",
        0x2D786C: "braaz x8", 0x2D789C: "stp x0, x1, [sp, #8]", 0x2D78AC: "stp x4, x6, [sp, #0x28]",
        0x2D78B0: "str x7, [sp, #0x38]", 0x2D7900: "add x1, sp, #8", 0x2D7908: "bl #0x2d7958",
        0x2D7958: "ldp x9, x8, [x1]", 0x2D7960: "ldp x4, x5, [x1, #0x28]",
        0x2D7964: "ldr x6, [x9, #0x48]", 0x2D7968: "ldr x0, [x9, #0x60]", 0x2D796C: "mov x1, x8",
        0x2D7970: "braaz x6",
    })
    graph = cfg(d, 0x1DCA04, 0x1DCDB4)
    mandatory(graph, 0x1DCBC4, 0x1DCC50, 0x1DCBCC, 0x1DCC48, 0x1DCC4C)
    mandatory(graph, 0x1DCC14, 0x1DCC50, 0x1DCC34, 0x1DCC44)
    assert not reachable(graph, 0x1DCC14, 0x1DCBD0)
    assert not reachable(graph, 0x1DCD20, 0x1DCBD4)


def main():
    if not __debug__:
        raise RuntimeError("Run without -O so the assertions are active.")
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    d = raw[4096:]
    src = Sources(d)
    report = find_writers(d, src)
    reset_and_neighbors(d)
    receiver(d, src)
    empty_attachment(d)
    print(json.dumps({"check": "PASS", "static_only": True, "dcp_sha256": DIGEST,
                      "regions": [[hex(a), hex(b)] for a, b in REGIONS],
                      **report, "sole_success_sets_valid": True,
                      "descriptor_count_offset": "0x10c",
                      "descriptor_pointer_offset": "0x110"}, indent=2))


if __name__ == "__main__":
    main()
