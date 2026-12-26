#!/usr/bin/env python3
"""26D5036l DCP. Match block registration to its constructor, without execution."""
from collections import Counter, defaultdict
from functools import lru_cache
import hashlib
import json
import re
import struct

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

from bcal_boot_order_static import (
    BLM, DIGEST, DCP_PARTS, MAIN, SECONDARY, calls, cfg, code, dcp_file,
    mandatory, reachable, slot, verify, word,
)

ADD = 0x1DC618
BCAL = 0x2D7C4C
ALLOC = 0x2AE54
# Helper address -> store of the block ID in the descriptor.
HELPERS = {
    0x2119AC: 0x2119F8, 0x2123D8: 0x212420, 0x21247C: 0x2124D4,
    0x326D14: 0x326D50, 0x326F24: 0x326F70,
}
MD = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
MD.detail = True


def gpr(name):
    return int(name[1:]) if re.fullmatch("[wx][0-9]+", name) else None


class Function:
    """Backward reaching definitions. Treat calls as clobbering x0..x18."""

    def __init__(self, d, first, limit):
        self.first = first
        self.graph = cfg(d, first, limit)
        self.rows = code(d, first, limit)
        self.pred = defaultdict(set)
        self.writes = {}
        for pc, succ in self.graph.items():
            for q in succ:
                self.pred[q].add(pc)
        for ins in MD.disasm(d[first:limit], first):
            assert ins.mnemonic != "br", hex(ins.address)
            regs = {gpr(ins.reg_name(n)) for n in ins.regs_access()[1]}
            if ins.mnemonic.startswith("bl"):
                regs.update(range(19))
            self.writes[ins.address] = regs

    def origin(self, pc, reg):
        found, seen, stack = set(), set(), list(self.pred[pc])
        while stack:
            q = stack.pop()
            if q in seen:
                continue
            seen.add(q)
            if reg in self.writes[q]:
                found.add(q)
            else:
                assert self.pred[q], (hex(pc), reg, hex(q))
                stack.extend(self.pred[q])
        assert len(found) == 1, (hex(pc), reg, found)
        return found.pop()

    def block(self, pc):
        # At add(manager, descriptor), trace x1 to a saved allocation result.
        move = self.origin(pc, 1)
        op, args = self.rows[move]
        assert op == "mov" and args.startswith("x1, x2")
        reg = gpr(args.split(", ")[1])
        alias = self.origin(move, reg)
        assert self.rows[alias] == ("mov", f"x{reg}, x0")
        alloc = self.origin(alias, 0)
        assert self.rows[alloc] == ("bl", f"#{ALLOC:#x}")
        # Walk to the first call following allocation. Either +0x1c has
        # already been written, or a checked helper takes w1 as the block ID.
        sites = []
        for q in range(alloc + 4, pc, 4):
            op, args = self.rows[q]
            if op == "str" and args.endswith(", [x0, #0x1c]"):
                sites.append((q, gpr(args.split(", ")[0])))
            if op.startswith("bl"):
                if op == "bl" and int(args[1:], 0) in HELPERS:
                    sites.append((q, 1))
                break
        assert len(sites) == 1, (hex(pc), sites)
        site, src = sites[0]
        assert self.origin(site, 0) == alloc
        num = self.origin(site, src)
        op, args = self.rows[num]
        assert op == "mov" and args.startswith(f"w{src}, #"), (hex(num), op, args)
        mandatory(self.graph, self.first, pc, num, alloc, site, alias, move)
        return int(args.split("#")[1], 0), site, src == 1


def registrations(d):
    direct, _ = calls(d, DCP_PARTS, [ADD, *HELPERS])
    for helper, store in HELPERS.items():
        fn = Function(d, helper, store + 4)
        assert fn.rows[store] == ("str", "w1, [x0, #0x1c]")
        assert not any({0, 1} & regs for q, regs in fn.writes.items() if q < store)

    @lru_cache(None)
    def owner(first):
        end = next(q for q in range(first + 4, first + 0x9000, 4)
                   if word(d, q) == 0xD503237F)
        return Function(d, first, end)

    records = {}
    for pc in direct[ADD]:
        first = next(q for q in range(pc, pc - 0x9000, -4)
                     if word(d, q) == 0xD503237F)  # PACIBSP
        records[pc] = owner(first).block(pc)
    assert len(records) == len({v[1] for v in records.values()}) == 114
    assert {s for _, s, helper in records.values() if helper} == {
        p for h in HELPERS for p in direct[h]
    }
    frequencies = Counter(v[0] for v in records.values())
    repeated = {k: n for k, n in frequencies.items() if n > 1}
    assert len(frequencies) == 109 and repeated == {13: 3, 14: 2, 123: 3}
    assert records[0x2CFB28] == (47, 0x2CFAC0, False)
    assert records[0x326284] == (46, 0x326238, True)
    assert frequencies[47] == 1 and owner.cache_info().currsize == 28
    return {
        "callers": owner.cache_info().currsize, "add_sites": len(records),
        "helper_sites": sum(x[2] for x in records.values()),
        "block_types": len(frequencies), "repeated_construction": repeated,
        "block_47_add": [hex(pc) for pc, rec in records.items() if rec[0] == 47],
    }


def code_refs(d, targets):
    # PC-relative ADR and nearby unshifted ADRP + ADD pairs. Keep candidates
    # even if the base register could be overwritten in between.
    hits = {p: [] for p in targets}
    pages = {p & ~4095 for p in targets}
    for start, end in DCP_PARTS:
        for i, (w,) in enumerate(struct.iter_unpack("<I", d[start:end])):
            if w & 0x1F000000 != 0x10000000:
                continue
            pc = start + i * 4
            disp = ((((w >> 5 & 0x7FFFF) << 2) | (w >> 29 & 3)) ^ 0x100000) - 0x100000
            if w >> 31 == 0:
                if pc + disp in hits:
                    hits[pc + disp].append((pc, pc))
                continue
            page = (pc & ~4095) + disp * 4096
            if page in pages:
                for q in range(pc + 4, min(pc + 132, end), 4):
                    v = word(d, q)
                    target = page + (v >> 10 & 0xFFF)
                    if v & 0xFFC003E0 == 0x91000000 | ((w & 31) << 5) and target in hits:
                        hits[target].append((pc, q))
    return hits


def address_checks(d):
    refs = code_refs(d, [ADD, BCAL, *HELPERS])
    assert refs[BCAL] == [(0x2CFB10, 0x2CFB14)]
    assert not any(refs[pc] for pc in [ADD, *HELPERS])
    # Look for low 32-bit targets of aligned 4/8-byte table entries.
    for target in refs:
        pat = struct.pack("<I", target)
        assert not any(m.start() % 4 == 0 for m in re.compile(re.escape(pat)).finditer(
            d, DCP_PARTS[-1][1])), hex(target)


def manager(d):
    slot(d, MAIN, 0x38, 0x31ED78, 0x24BF)
    slot(d, BLM, 0x10, 0x2D8468, 0x5B9F)
    slot(d, BLM, 0x38, 0x2CF954, 0xE074)
    slot(d, SECONDARY, 0x528, 0x25D36C, 0xA422)
    slot(d, MAIN, 0x650, 0x262464, 0xBE43)
    assert struct.unpack_from("<q", d, SECONDARY - 16)[0] == -16
    assert 0x10 + 0x1E08 == 0x1E18
    assert 0x3CE8 + 22 * 8 == 0x3D98
    verify(d, {
        0x3201B8: "mov w8, #0x3ce8", 0x3201BC: "add x8, x19, x8",
        0x3201F0: "stp x20, x8, [sp, #0x40]",
        0x32102C: "adrp x16, #0x87b000", 0x321030: "add x16, x16, #0x3f8",
        0x321034: "add x16, x16, #0x10", 0x321048: "stp x16, xzr, [x0]",
        0x3210EC: "str x0, [x19, #0x3d98]",
        0x323088: "mov x23, x19", 0x323090: "ldr x16, [x23, #0x10]!",
        0x3233E8: "ldr x26, [sp, #0x48]", 0x3238B4: "ldr x0, [x26, x20, lsl #3]",
        0x3238B8: "cbz x0, #0x323908", 0x3238C0: "mov x1, x23",
        0x3238D0: "ldr x8, [x16, #0x10]!", 0x3238D4: "movk x16, #0x5b9f, lsl #48",
        0x3238D8: "blraa x8, x16", 0x32390C: "cmp x20, #0x29",
        0x2D8498: "bl #0x2c680c", 0x2C6824: "str x1, [x0, #8]",
        0x3242B0: "mov x0, x19", 0x3242B4: "bl #0x26657c",
        0x3242B8: "cbz w0, #0x324d70", 0x26659C: "mov x19, x0",
        0x2665A0: "mov w0, #0x1208", 0x2665A4: "bl #0x2ae54",
        0x2665A8: "cbz x0, #0x267e10", 0x2665B0: "str x0, [x19, #0x1e18]",
        0x2665D0: "str xzr, [x20, #0x11f8]", 0x2665D4: "str x8, [x20, #0x1200]",
        0x324D9C: "ldr x21, [sp, #0x48]", 0x325330: "mov x20, xzr",
        0x325334: "ldr x0, [x21, x20, lsl #3]", 0x325338: "cbz x0, #0x325360",
        0x32534C: "ldr x8, [x16, #0x38]!", 0x325354: "movk x16, #0xe074, lsl #48",
        0x325358: "blraa x8, x16", 0x32535C: "tbz w0, #0, #0x3255d4",
        0x325360: "add x20, x20, #1", 0x325364: "cmp x20, #0x29",
        0x325368: "b.ne #0x325334", 0x326840: "mov w0, #1",
        0x2CFA5C: "ldr x0, [x19, #8]", 0x2CFA74: "mov x17, #0x528",
        0x2CFA80: "movk x16, #0xa422, lsl #48", 0x2CFA84: "blraa x8, x16",
        0x25D36C: "ldr x0, [x0, #0x1e08]", 0x2CFA88: "cbz x0, #0x2d0498",
        0x262470: "ldr x0, [x0, #0x1e18]", 0x262474: "cbz x0, #0x262528",
        0x2624E0: "mov w1, w2", 0x2624FC: "mov w2, #1", 0x262514: "bl #0x1dca04",
        0x334B14: "ldr x20, [x19, #0x1e18]", 0x334B1C: "ldr x21, [x20, #0x11f8]",
        0x334B20: "cbz x21, #0x334b70", 0x334B2C: "ldp x8, x9, [x21, #0x20]",
        0x334B44: "str x8, [x9]", 0x334B6C: "b #0x334b1c",
        0x334B84: "str xzr, [x19, #0x1e18]",
    })
    boot = cfg(d, 0x31ED78, 0x3268A0)
    mandatory(boot, 0x31ED78, 0x326840, 0x3201F0, 0x323090, 0x3233E8, 0x3238B4,
              0x3239C0, 0x3242B4, 0x324D9C, 0x325330, 0x325338, 0x325368)
    assert reachable(boot, 0x3210EC, 0x326840)
    assert not reachable(boot, 0x3255D4, 0x326840)
    mandatory(cfg(d, 0x26657C, 0x267E14), 0x26657C, 0x267E0C, 0x2665B0)
    blm = cfg(d, 0x2CF954, 0x2D09AC)
    mandatory(blm, 0x2CF954, 0x2D09A8, 0x2CFA84, 0x2CFA88)
    mandatory(blm, 0x2CFA8C, 0x2D09A8, 0x2CFB28)
    reg = calls(d, DCP_PARTS, [ADD])[0][ADD]
    assert len([p for p in reg if 0x2CFA8C <= p < 0x2D0498]) == 15
    assert not any(reachable(blm, 0x2D0498, p) for p in reg if 0x2CFA8C <= p < 0x2D0498)


def handler(d):
    slot(d, 0x87B6E0, 0x98, 0x2D7608, 0x483E)
    slot(d, 0x87B6E0, 0x60, 0x2D77F4, 0x01DE)
    verify(d, {
        0x2CFAA0: "mov w8, #0x2f", 0x2CFAC0: "str w8, [x0, #0x1c]",
        0x2CFAC4: "mov w8, #0x120", 0x2CFAD8: "str w8, [x0, #0x38]",
        0x2CFAEC: "adrp x16, #0x87b000", 0x2CFAF0: "add x16, x16, #0x6d0",
        0x2CFAF4: "add x16, x16, #0x10", 0x2CFB0C: "str x16, [x21]",
        0x2CFB10: "adrp x16, #0x2d7000", 0x2CFB14: "add x16, x16, #0xc4c",
        0x2CFB1C: "stp xzr, x16, [x21, #0x40]", 0x2CFB24: "str x19, [x21, #0x60]",
        0x2CFB28: "bl #0x1dc618", 0x1DC654: "ldr x8, [x16, #0x98]!",
        0x1DC658: "movk x16, #0x483e, lsl #48", 0x1DC664: "ldr w1, [x20, #0x1c]",
        0x1DC66C: "mov w2, #1", 0x1DC670: "bl #0x1dc880",
        0x1DC674: "cbnz x0, #0x1dc7d0", 0x1DC860: "str x20, [x8]",
        0x1DC8A8: "ldr x20, [x19, #0x11f8]", 0x1DC8B0: "ldr w8, [x20, #0x1c]",
        0x1DC8B4: "cmp w8, w22", 0x1DC8B8: "b.ne #0x1dc9bc",
        0x1DC960: "ldr x8, [x16, #0x98]!", 0x1DC968: "movk x16, #0x483e, lsl #48",
        0x2D7608: "ldr x8, [x0, #0x48]", 0x2D7610: "cset w0, ne",
        0x1DCA58: "bl #0x1dc880", 0x1DCE1C: "ldr x10, [x16, #0x60]!",
        0x1DCE2C: "movk x16, #0x1de, lsl #48", 0x2D7964: "ldr x6, [x9, #0x48]",
        0x2D7968: "ldr x0, [x9, #0x60]", 0x2D7970: "braaz x6",
        0x326228: "mov w1, #0x2e", 0x32622C: "mov w2, #0x808",
        0x326238: "bl #0x326d14", 0x326268: "adrp x16, #0x329000",
        0x32626C: "add x16, x16, #0x8f0", 0x326274: "stp x16, xzr, [x0, #0x48]",
    })
    graph = cfg(d, ADD, 0x1DC880)
    assert reachable(graph, ADD, 0x1DC860)
    assert not reachable(graph, 0x1DC7D0, 0x1DC860)
    assert b"Redundant handler" in d[0x8298B4:0x8298F7]


def main():
    if not __debug__:
        raise SystemExit("Run without -O to retain assertions.")
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    d = raw[4096:]
    manager(d)
    handler(d)
    address_checks(d)
    print(json.dumps({"static_26D5036l": registrations(d)}, indent=2))


if __name__ == "__main__":
    main()
