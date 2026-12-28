"""Follow embedded M4 Thumb peripheral constants down direct branch paths.

Only constant origins and their uses. Unknown index terms are kept separate,
not assigned to a register. No peripherals, device reads or firmware changes.
"""
import argparse
from collections import Counter
from itertools import product
from functools import lru_cache
from pathlib import Path

import capstone as cs
import unicorn as uc
from capstone.arm import ARM_OP_IMM, ARM_OP_MEM, ARM_OP_REG, ARM_REG_PC

from j604_lec_ah_windows import EARLY, LATE, image
from j604_lec_embedded_maps import BLM, constants, decode, programs
from j604_lec_stream_flow import BIAS, CTRL, GAIN, OFFSET

BASE = 0x40000000
TARGET = BASE+CTRL
NAMES = {"r0", "r1", "r2", "r3"}
CALL_KILL = NAMES | {"ip", "lr"}
JUMPS = {"cbz", "cbnz"} | {"b"+v for v in
                           "eq ne hs lo mi pl vs vc hi ls ge lt gt le".split()}
READ_NAME, WRITE_NAME = "ldr", "str"


def seeds(vector, code):
    # Cover the beginnings of both 64 KiB regions as well as the end of
    # the region containing the packet pointer. Overlap is intentional.
    return sorted({row for shift in (0, BIAS) for origin in (CTRL & ~65535, CTRL)
                   for row in constants(origin+shift, vector, code)})


def walk(vector, code):
    md = cs.Cs(cs.CS_ARCH_ARM, cs.CS_MODE_THUMB | cs.CS_MODE_MCLASS)
    md.detail = True

    @lru_cache(maxsize=None)
    def at(p):
        return next(md.disasm(code[p:p+4], p, 1), None)

    count, visits, uses, calls, escaped = Counter(), set(), set(), set(), set()
    queue = []
    for p, kind, value in seeds(vector, code):
        ins = at(p)
        reg = ins.operands[0].reg
        assert ins.mnemonic.removesuffix(".w") == ("movt" if kind == "split" else "ldr")
        count[kind] += 1
        queue.append((p+ins.size, reg, value, False, "", False))

    while queue:
        state = queue.pop()
        if state in visits:
            continue
        visits.add(state)
        p, reg, value, variable, cond, back = state
        ins = at(p)
        if not ins:
            count["end"] += 1
            continue
        op = ins.mnemonic.removesuffix(".w")
        args = ins.operands
        pos = p+ins.size
        name = ins.reg_name(reg)
        dest = args[0].reg if args and args[0].type == ARM_OP_REG else 0
        writes = ins.regs_access()[1]
        if op.startswith("it"):
            # Keep then/else correlated within the block. In an ITTE, e.g.,
            # skipping the first two instructions forces the third to run.
            for path in (op[1:], op[1:].translate(str.maketrans("te", "et"))):
                queue.append((pos, reg, value, variable, path, back))
            continue
        following = cond[1:]
        fall = (pos, reg, value, variable, following, back)
        if cond.startswith("e"):
            queue.append(fall)
            continue
        if op == "b" or op in JUMPS:
            target = args[-1].imm
            assert vector <= target < len(code)
            if target > p or not back:
                queue.append((target, reg, value, variable, "", back or target <= p))
            else:
                count["repeat"] += 1
            if op != "b":
                queue.append(fall)
            continue
        if op in ("bl", "blx"):
            if name in NAMES:
                calls.add((p, name, value, variable))
            if name not in CALL_KILL:
                queue.append(fall)
            continue
        if op in ("tbb", "tbh"):
            # The only switch reached with a live term here is bounded by
            # AND r0, r0, #3. Follow the four entries including the rare AH modes.
            assert op == "tbb" and ins.op_str == "[pc, r0]"
            mask = at(p-4)
            assert mask.mnemonic in ("and", "and.w") and mask.op_str == "r0, r0, #3"
            assert value in (0x406b4700, 0x406b45dc, 0x406b45e0)
            count["switch"] += 1
            for index in range(4):
                target = pos+2*code[pos+index]
                assert pos+4 <= target < len(code)
                queue.append((target, reg, value, variable, "", back))
            continue
        if op == "bx" or ARM_REG_PC in writes:
            count[op] += 1
            continue
        if op.startswith(("ld", "st")):
            for operand in args:
                if operand.type != ARM_OP_MEM:
                    continue
                mem = operand.mem
                if mem.base == reg:
                    addr = value+mem.disp
                    uses.add((p, op, addr, variable or bool(mem.index)))
                    if ins.writeback:
                        last = args[-1]
                        if last.type == ARM_OP_IMM:
                            addr = value+last.imm
                        queue.append((pos, reg, addr, variable or bool(mem.index), following, back))
                elif mem.index == reg and not operand.shift.type:
                    uses.add((p, op, value+mem.disp, True))
                if op.startswith("st") and any(
                        a.type == ARM_OP_REG and a.reg == reg for a in args):
                    escaped.add((p, op, value, variable))
        copied = (op in ("mov", "movs") and len(args) == 2 and args[1].type == ARM_OP_REG
                  and args[1].reg == reg and not args[1].shift.type)
        if copied:
            queue.append((pos, dest, value, variable, following, back))
        if op in ("adds", "add", "addw", "subs", "sub", "subw") and len(args) in (2, 3):
            lhs = args[-2]
            rhs = args[-1]
            v = value
            known = lhs.type == ARM_OP_REG and lhs.reg == reg
            unknown = False
            if known and rhs.type == ARM_OP_IMM:
                v += rhs.imm * (-1 if op.startswith("sub") else 1)
            elif known or (op.startswith("add") and rhs.type == ARM_OP_REG
                           and rhs.reg == reg and not rhs.shift.type):
                unknown = True
            else:
                v = None
            if v is not None:
                queue.append((pos, dest, v, variable or unknown, following, back))
        if reg not in writes:
            queue.append(fall)
    count["positions"] = len({s[0] for s in visits})
    count["states"] = len(visits)
    return count, uses, calls, escaped


def measured(ctrl, vector, code):
    count, uses, calls, escaped = walk(vector, code)
    linear = set()
    for bias in (0, BIAS):
        bottom = (ctrl & ~4095)+bias
        for p, op, addr, _ in decode(code, "thumb", 0, vector, len(code),
                                     region=(bottom, bottom+0x42000)):
            linear.add((p, op, BASE+addr))
    return count, uses, calls, escaped, linear

def packet_paths(raw, b, uses, linear, calls):
    from j604_lec_packet_lanes import (
        CODE, DATA, GAP, LTS, N, PACKETS, READ, WRITE, Lane, get, reg,
    )
    # This union includes a compound term: DATA + 0xc000 + dynamic index.
    direct = sorted((p, op) for p, op, v, indexed in uses if v == PACKETS and indexed)
    assert [op for _, op in direct] == [READ_NAME, WRITE_NAME, READ_NAME, READ_NAME,
                                       WRITE_NAME, WRITE_NAME]
    a, b1, c, d, e, f = (p for p, _ in direct)
    combined, = [p for p, op, v, indexed in uses if v == DATA and indexed and op == READ_NAME]
    assert [(p, op) for p, op, v in sorted(linear) if v == PACKETS] == [
        (a, READ_NAME), (b1, WRITE_NAME), (combined, READ_NAME)]
    o = Lane(raw, b)
    m = o.cpu
    # Synthetic interrupt-controller RAM for two calls with a live CTRL address.
    m.mem_map(0x50000000, 4096, 3)
    m.mem_map(0xe000e000, 4096, 3)
    saved = PACKETS+0x1c000
    m.mem_map(saved, 4096, 3)
    events = []

    def log(m, k, address, width, value, _):
        assert width == 4
        events.append((m.reg_read(reg.UC_ARM_REG_PC)-CODE-GAP, k, address))

    for lo, hi in ((0x406e8000, 0x4070c000), (saved, saved+4096)):
        m.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, log, begin=lo, end=hi-1)

    counts = Counter()
    for bits, single in product(range(16), (0, 1)):
        o.prepare(bits, single, 20)
        events.clear()
        for i, size in enumerate([N] if single else [1120, 896]):
            o.submit(bits, single, 20, 1-i, 1, 1, bytes([i+1, 37])*size)
            at = PACKETS+4096*(1-i)*(1-single)
            assert events == [(a, READ, at), (b1, WRITE, at)]
            counts["headers"] += 1
            events.clear()
        if bits in (0, 15):
            o.rows(tuple(range(N)))
            assert events[1::2] == [(combined, READ, LTS+4*(i//2)) for i in range(N)]
            counts["LTS"] += N
        if single:
            for p, arg, v, _ in calls:
                if v != TARGET:
                    continue
                ctrl = 0x111040 | bits << 2
                o.put(TARGET, ctrl)
                o.events.clear()
                o.go(p-(18 if arg == "r1" else 16), p+4, r0=1234)
                assert o.events == [(READ, TARGET, 4, None), (WRITE, TARGET, 4, ctrl & ~4096)]
                counts["control calls"] += 1
        # Supply an index and two scale tags at the boundary of the save/
        # restore fragments. The two-group layout passes index 6 here.
        for idx in (2, 6, 10):
            at = saved+4*idx
            events.clear()
            o.put(o.mapper+0x20, 0xabcd1234)
            m.reg_write(reg.UC_ARM_REG_R12, o.mapper)
            m.reg_write(reg.UC_ARM_REG_LR, idx)
            m.emu_start(CODE+GAP+e-20+1, CODE+GAP+f+2, count=24)
            assert m.reg_read(reg.UC_ARM_REG_PC) == CODE+GAP+f+2
            assert get(m, at, "II") == (0x1234, 0xabcd)
            o.put(o.mapper+0x20, 0)
            o.go(c-16, d+4, r0=idx, r5=o.mapper)
            assert get(m, o.mapper+0x20, "I") == (0xabcd1234,)
            assert events == [(e, WRITE, at), (f, WRITE, at+4), (c, READ, at), (d, READ, at+4)]
            counts["save/restore"] += 1
    return counts


def audit(modern, cached=None):
    assert set(modern) == set(EARLY) | set(LATE)
    stats, tests = Counter(), Counter()
    ctrl = Counter()
    if cached is None:
        cached = {}
    for name, raw in modern.items():
        for _, _, stack, n, gap, b in programs(name, CTRL, raw):
            if b not in cached:
                cached[b] = measured(CTRL, n, b)
            count, uses, calls, escaped, linear = cached[b]
            stats.update(count)
            assert not escaped
            derived = {(p, o, v) for p, o, v, idx in uses if v == TARGET and not idx}
            assert derived == {(p, o, v) for p, o, v in linear if v == TARGET}
            ctrl.update(op for _, op, _ in derived)
            for p, op, v, idx in uses | calls:
                low = (v-BASE) & ~BIAS
                assert not (OFFSET[0] <= low < OFFSET[1] or GAIN[0] <= low < GAIN[1])
                if low == CTRL:
                    assert v == TARGET and not idx
            if stack == BLM:
                assert sorted(r for p, r, v, _ in calls if v == TARGET) == ["r0", "r1"]
                assert len([1 for _, op, v, _ in uses if op == READ_NAME and v == 0x406b5544]) == 1
                tests.update(packet_paths(raw, b, uses, linear, calls))
    assert ctrl == {"ldr": 146, "str": 105}
    assert len(cached) == 32 and stats["literal"] == 21 and stats["split"] == 1150
    assert tests == {"headers": 480, "LTS": 80640, "save/restore": 960, "control calls": 320}
    print("32 unique programs in 56 release positions.", dict(stats))
    print("Control sites", dict(ctrl), "Packet checks", dict(tests))
    return cached


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--files", type=Path)
    mode.add_argument("--apple", action="store_true")
    args = parser.parse_args()
    audit({name: image(name, args.files) for name in (*EARLY, *LATE)})
