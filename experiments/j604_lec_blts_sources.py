"""Separate block 70, BCAL and the two statistics decisions in two J604 DCPs.

Synthetic display objects, saved public files or pinned public Apple members.
Measure original software branches and stores in RAM. No panel I/O. Optional
local comparison results never print individual values or differences.
"""

import argparse
from hashlib import sha256, sha384
from itertools import product
from pathlib import Path

from bcal_isolation import DATA, META, OBJ, OUTPUT, STACK, STREAM, X, arm, get, put, run, uc
from j604_lec_columns import read_blob, subset
from j604_lec_dimension_calls import records, row
from j604_lec_statistics_path import balanced
from j604_linux_lus_check import TOOLS
from j604_linux_output_only import capacity
from j604_lus_replay import Parser, Receiver, Sandbox
import j604_lec_lac_replay as replay
import j604_lec_staged as staged

CACHE = OBJ+0x2c4d0
STATE = OBJ+0x2be70
STATS = staged.STATS
D = 0x4490
PC = arm.UC_ARM64_REG_PC
EXPECTED = (0, 1, 2, 4, 10, 13, 14, 15, 17, 18, 19, 22, 24, 25, 26, 30, 31, 32, 34)


def differences(a, b):
    return tuple(i for i, (x, y) in enumerate(zip(a, b, strict=True)) if x != y)


def eligible(code, shift):
    # The block receiver and both checks around statistics preparation
    # use the same interface and the same primary-object implementation.
    base, interface, entry, gate, kind = (
        (0x87f1b0, 0x880540, 0x3034d8, 0x3c6c, 0x6b80) if shift else
        (0x879c30, 0x87afb0, 0x2ff008, 0x3aa4, 0x6738))
    slot, dispatch = (0x638, 0x11a0) if shift else (0x630, 0x1190)
    for site in (0x2cded0, 0x2c8674, 0x2c8e3c):
        assert row(code, site+shift-16)[3] == f"x17, #{slot:#x}"
        assert "#0x6ed5" in row(code, site+shift-4)[3]
    wrapper = records(code, 0x6ed5)[interface+slot]
    assert row(code, wrapper)[3] == "x16, [x0, #-0x10]!"
    assert row(code, wrapper+16)[3] == f"x17, #{dispatch:#x}"
    assert "#0x6fd4" in row(code, wrapper+28)[3]
    assert records(code, 0x6fd4)[base+dispatch] == entry
    r = Sandbox(code)
    m = r.m
    put(m, OBJ+0x90, "Q", OBJ+0x8000)
    replies = {}
    for flag, mode, source in product((0, 1, 2, 255), (0, 1, 2, 3), (0, 1, 2, 255)):
        put(m, OBJ+0x3f0, "B", flag)
        put(m, OBJ+0x8000+kind, "I", mode)
        put(m, OBJ+gate, "B", source)
        v = r.call(entry, OBJ)
        assert v == (source & 1 if flag & 1 or mode != 2 else 0)
        replies[flag, mode, source] = v
    return replies[0, 2, 1], replies[1, 2, 1]


def embedded(m, shift):
    # Original target 5 providers, at the same boundaries as lec_staged.
    def part(start, stop, **regs):
        run(m, start+shift, stop+shift, **regs)
    part(0x2d4860, 0x2d4878, x1=STACK+0x1e0)
    part(0x2d480c, 0x2d482c, x19=STACK+0xc8, sp=STACK)
    part(0x2d4778, 0x2d4798, x19=STACK+0x80, sp=STACK)
    part(0x2d46d0, 0x2d471c, x0=5, x21=STACK+0x3c, x20=STACK+0x38,
         x19=STACK+0x34, sp=STACK)


class PublicReceiver(Receiver):
    def blts_feature(self, m, pc, *_):
        m.reg_write(X, self.support)
        m.reg_write(PC, pc+4)


class Trial:
    def __init__(self, code, shift, mini, block):
        self.shift, self.block = shift, block
        if shift:
            r, _, _ = staged.receiver(code, mini)
            r.at(0x2d2360, lambda m, pc, *_: PublicReceiver.blts_feature(r, m, pc))
        else:
            r = PublicReceiver(code)
            r.at(0x1a2a18, capacity)
            put(r.m, OBJ+0x68, "Q", META)
            put(r.m, META+0x28, "I", staged.SHARED-OUTPUT)
            put(r.m, STREAM, "Q", OUTPUT)
            r.m.mem_map(staged.SHARED, 0x12000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
            assert r.accept(*replay.isolated(code, mini))
        self.r, self.m = r, r.m
        self.writes = []
        self.m.hook_add(uc.UC_HOOK_MEM_WRITE, self.record, begin=STATS, end=STATS+139)
        replay.assume(r, 0x2c86a8+shift, STREAM)
        replay.assume(r, 0x2c8da8+shift, 5)
        r.at(0x2c8e3c+shift, self.second)
        self.m.ctl_flush_tb()
        assert get(self.m, CACHE, "B") == (0,)

    def record(self, m, access, addr, size, value, _):
        assert size == 4
        self.writes.append(((addr-STATS)//4, value & 0xffffffff))

    def second(self, m, pc, *_):
        self.checks += 1
        m.reg_write(X, self.last)
        m.reg_write(PC, pc+4)

    def deliver(self, support):
        self.r.support = support
        before = self.m.mem_read(CACHE, 124)
        self.m.mem_write(DATA, self.block)
        status = self.r.call(0x2cde88+self.shift, OBJ, DATA, 0, 0, 0, 0)
        assert status == (0 if support else 0x8000000b)
        if not support:
            assert before == self.m.mem_read(CACHE, 124)
        assert get(self.m, CACHE, "B") == (support or before[0],)

    def prepare(self, first, last):
        m, shift = self.m, self.shift
        self.last, self.checks = last, 0
        initial = tuple(0x54320000+i for i in range(35))
        put(m, STATS, "35I", *initial)
        self.writes.clear()
        put(m, STACK+0x20, "Q", STATE)
        # The two header halfwords saved by the enclosing routine.
        divisor, numerator = get(m, OBJ+0xd0, "2H")
        put(m, STACK+0x1c, "I", divisor)
        regs = dict(x0=first, x19=STREAM, x20=OBJ, x24=numerator, sp=STACK)
        if first and not get(m, CACHE, "B")[0]:
            run(m, 0x2c8678+shift, 0x2c8738+shift, **regs)
            embedded(m, shift)
            run(m, 0x2c87f0+shift, 0x2c8f6c+shift, x19=STREAM, x20=OBJ,
                x23=STREAM, x28=numerator, sp=STACK)
        else:
            run(m, 0x2c8678+shift, 0x2c8f6c+shift, **regs)
        assert self.checks == 1
        slots = [j for j, value in self.writes]
        if first:
            assert sorted(slots[:35]) == list(range(35))
        assert slots[35*first:] == ([] if last else [0, 1, 2])
        result = get(m, STATS, "35I")
        written = dict(self.writes)
        assert result == tuple(written.get(i, v) for i, v in enumerate(initial))
        return result

def compare_one(code, shift, source, block, replies):
    t = Trial(code, shift, source, block)
    results = []
    for cached in (False, True):
        if cached:
            t.deliver(replies[1])
        stable = {(i, j): t.prepare(i, j) for i, j in product(replies, repeat=2)}
        a, b, c, d = (stable[0, 0], stable[0, 1], stable[1, 0], stable[1, 1])
        assert a[:3] == c[:3] and a[3:] == b[3:]
        assert c[3:] == d[3:] and differences(c, d) == (0, 1, 2)
        t.deliver(replies[0])
        assert t.prepare(1, 1) == d
        results.append(stable)
    fallback, board = results
    for key in ((0, 0), (0, 1)):
        assert fallback[key] == board[key]
    assert differences(fallback[1, 1], board[1, 1]) == EXPECTED
    assert differences(fallback[1, 0], board[1, 0]) == EXPECTED[3:]
    return results


def paired(builds, source, block):
    answers = []
    for code, shift, replies in builds:
        a, other, first, cleared, back = (
            compare_one(code, shift, subset(source, mask), block, replies)
            for mask in (0, 14, 1, 15, 0))
        assert a == other == back and first == cleared
        for before, after in zip(a, cleared, strict=True):
            for key in before:
                assert differences(before[key], after[key]) == ((0, 1) if key == (1, 1) else ())
        answers.append((a, cleared))
    assert answers[0] == answers[1]
    return answers[0]


def audit(raw, vendor, other, newer=None, saved=None):
    assert sha256(raw).hexdigest() == replay.REFERENCE
    assert sha384(vendor).hexdigest() == replay.VENDOR
    assert sha256(other).hexdigest() == staged.STAGED
    if newer is not None:
        assert newer == vendor
        print("26B123 and public 26D5036g J604 vendor files match byte for byte.")
    parser = Parser(raw[4096:])
    parser.entire_vendor(vendor)
    (block,) = [payload for n, _, payload, _ in parser.requests if n == 70]
    assert len(block) == 124
    builds = [(data[4096:], shift, eligible(data[4096:], shift))
              for data, shift in ((raw, 0), (other, D))]
    assert all(keys == (0, 1) for _, _, keys in builds)
    paired(builds, balanced(), block)
    print("128 capability checks, 100 synthetic paths. Matched inputs agree across builds.")
    print("Block 70 versus embedded: 19/35. S3 versus zero: 2/35 on the stable 2-D path.")
    if saved is not None:
        paired(builds, read_blob(saved/"A-original.adcl"), block)
        print("Saved first-knot checks passed. No per-panel results emitted.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--files", type=Path)
    parser.add_argument("--pair", type=Path, help="Optional local first-knot example directory")
    args = parser.parse_args()
    if args.apple:
        from j604_lec_ah_windows import image
        from j604_lec_sampling_suite import read_source
        primary, vendor = read_source("26B123", replay.apple)
        other = read_source("t8132dcp.im4p", image, "t8132dcp.im4p", None)
        newer, _ = read_source("26D5036g", TOOLS["identify"], "26D5036g")
    else:
        from j604_lec_ah_windows import image
        primary = (args.files/"26B123.dcp").read_bytes()
        vendor = (args.files/"26B123.dven").read_bytes()
        other = image("t8132dcp.im4p", args.files)
        newer = (args.files/"26D5036g.dven").read_bytes()
    audit(primary, vendor, other, newer, args.pair)
