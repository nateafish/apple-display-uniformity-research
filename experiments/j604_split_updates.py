"""Compare J604 block 47 schedules through incremental and static work.

Run DCP methods on private memory only. Inputs include the dispatch order,
mock display service replies, temperature and the timing of block arrivals.
No actual frame submission, power action, hardware access or firmware changes.
"""
import argparse
from dataclasses import dataclass
from pathlib import Path
from struct import unpack_from

import j604_dual_reload as dual
from bcal_isolation import (
    BANK, META, N, OBJ, OUTPUT, SIZE, STACK, STREAM, WORK, X, arm, get, put, run, uc,
)
from j604_lec_dimension_calls import records
from j604_linux_output_reload import STATS, assume
from j604_lus_replay import PC
from j604_stop_report import ACTIVE, VALID, receive

TEMP, FRAME = META+0x8000, META+0xa000
N_FRAMES = 120
CONFIG, INCREMENTAL, FULL = 0x2cace8, 0x2d3e54, 0x2c3d40


def dispatch(code, shift):
    table, inc, sta = ((0x87b408, 0x31af14, 0x333240) if shift
                       else (0x875ea8, 0x316988, 0x32eb00))
    for offset, label, target in ((0x20, 0x7597, INCREMENTAL), (0x40, 0x4e2c, CONFIG),
                                  (0x120, 0x714c, FULL)):
        assert records(code, label)[table+offset] == target+shift
    # Two separate callers. First from a specific slot, then from a module loop.
    word = lambda pc: unpack_from("<I", code, pc)[0]
    assert word(inc) == 0xf9400260 | ((0x3d98 if shift else 0x3bd0)//8 << 10)
    assert word(inc+0x10) == 0xaa1603e2  # x2 = frame
    assert word(sta) == 0xf87b7b40       # x0 = modules[index]
    assert word(sta+16) == 0x12000322    # w2 = skip & 1
    for pc, label, slot in ((inc+0x28, 0x7597, 0x20), (sta+0x24, 0x4e2c, 0x40)):
        assert word(pc) == 0xf2e00010 | (label << 5)
        assert word(pc+4) == 0xd73f0910
        assert word(pc-(8 if slot == 0x20 else 4)) == 0xf8400e08 | (slot << 12)
    axes, grid = (0x20655c, 0x2063dc) if shift else (0x204c98, 0x204b18)
    base = 0x8715f0 if shift else 0x86c530
    assert records(code, 0x98fb)[base+0xa0] == axes
    assert records(code, 0xc811)[base+0xb0] == grid
    return axes, grid


def fixtures(t, getters):
    m = t.m
    # Give the real temperature getters a 4 by 5 axis selection and 18 by 18
    # grid. No change to the stored LUS values or current sample columns.
    m.mem_map(OUTPUT+0x82000, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    put(m, OBJ+0x60, "Q", TEMP)
    put(m, TEMP, "Q", TEMP+0x1000)
    put(m, TEMP+0x10a0, "3Q", getters[0], 0, getters[1])
    put(m, TEMP+0x10, "B", 1)
    put(m, TEMP+0x620, "II", 4, 5)
    put(m, TEMP+0x590, "4I", 0, 4, 8, 17)
    put(m, TEMP+0x5d8, "5I", 0, 3, 6, 10, 17)
    temperature(m, 0)

    def invoke(cpu, pc, width, _):
        to = cpu.reg_read(X+8)
        assert to == getters[int(pc-t.d == 0x2cb310)]
        cpu.reg_write(arm.UC_ARM64_REG_LR, pc+width)
        cpu.reg_write(PC, to)

    for site in (0x2cb0e0, 0x2cb1c8, 0x2cb310):
        t.at(site+t.d, invoke)
    # Only the two module eligibility replies and two trace calls.
    for site, value in ((0x2d3e78, 1), (0x2d3eac, 0), (0x2d3fbc, 0), (0x2cad10, 1)):
        assume(t, site+t.d, value)
    m.ctl_flush_tb()


def temperature(m, index):
    put(m, TEMP+0x80, "324I", *(((10+2*index) << 16)+2048*i for i in range(324)))


def stats(m):
    return bytes(m.mem_read(STATS, 35*4))


def zones(m):
    return tuple(bytes(m.mem_read(BANK+offset, 4*N*stride))
                 for offset, stride, *_ in dual.GROUPS)


def mask(m):
    return get(m, OBJ+0x20, "I")[0]


def call(t, method, arg=0):
    t.writes.clear()
    t.calls.clear()
    status = t.call(method+t.d, OBJ, STREAM, arg, 0)
    assert status == int(method == CONFIG)
    return tuple(t.writes)

def updates(t):
    m = t.m
    before = (stats(m), zones(m), bytes(m.mem_read(WORK, SIZE)))
    queued = dual.pending(m)
    assert mask(m) == 0x74 | queued
    frames = []
    reads = []

    def read(cpu, access, addr, width, value, context):
        reads.append(addr)

    hook = m.hook_add(uc.UC_HOOK_MEM_READ, read, begin=WORK, end=WORK+SIZE-1)
    try:
        for index in range(N_FRAMES):
            changed = index > 0 and index % 10 == 0
            if changed:
                temperature(m, index//10)
                t.call(0x2c1290+t.d, OBJ+0x30)  # temperature subscriber
                assert mask(m) == 0xc4 | queued
            put(m, FRAME+0x3d4, "I", index+1)
            stream = call(t, INCREMENTAL, FRAME)
            assert len(stream) == (346 if index == 0 else 344 if changed else 0)
            assert t.calls == ([0x2cb020] if stream else [])
            assert mask(m) == 4 | queued
            if stream:
                assert all(not (dual.OFFSET <= addr < dual.OFFSET+SIZE
                                or dual.GAIN <= addr < dual.GAIN+N*40
                                or STATS <= addr < STATS+140) for addr, _ in stream)
                frames.append(stream)
            assert before == (stats(m), zones(m), m.mem_read(WORK, SIZE))
    finally:
        m.hook_del(hook)
    assert not reads
    assert len(set(frames)) == len(frames) == 12
    # Positive skip reply: same module, pending still present, no output.
    assert call(t, CONFIG, 1) == () and mask(m) == 4 | queued
    assert before == (stats(m), zones(m), m.mem_read(WORK, SIZE))
    return tuple(frames)


@dataclass(frozen=True)
class Result:
    image: tuple
    preparation: tuple
    frames: tuple
    pending: int
    next_config: tuple
    full: tuple
    next_preparation: tuple


def cycle(code, shift, getters, group, board, reference, a, b, schedule, *, full_first=False):
    t = dual.new_display(code, shift, group, board, reference, a)
    m = t.m
    fixtures(t, getters)
    base = bytes(m.mem_read(dual.sources.CACHE, 124))
    prefix = bytes(m.mem_read(OBJ+0xc4, 0x1d0-0xc4))
    t.power_off()
    first = a if schedule in ("A", "AB", "A/B") else b
    second = b if first is a else a
    assert receive(t, first) == 0
    if schedule in ("AB", "BA"):
        assert receive(t, second) == 0
    image = t.static()
    assert len(image) == 46671
    assert t.calls == [0x2c3d84, 0x2c4910, 0x2cb020, 0x2c5550]
    applied = second if schedule in ("AB", "BA") else first
    t.zone_bytes(applied[3])
    if schedule in ("A/B", "B/A"):
        assert receive(t, second) == 0
    preparation = t.prepare()
    if schedule == "B//A":
        assert receive(t, a) == 0
    # Ordinary enable store. The order of each receiver call above is given
    # by the fixture, not a claim of concurrency or an available host pause.
    run(m, 0x2c6e94+shift, 0x2c6e9c+shift, x19=1, x20=OBJ, sp=STACK)
    assert get(m, ACTIVE, "B") == (1,)
    if schedule == "late":
        assert receive(t, a) == 0x8000000b
    valid = int(schedule != "late")
    assert get(m, VALID, "B") == (valid,)
    queued = dual.pending(m)
    assert queued == (2 if "/" in schedule else 0)
    source = second if queued else applied
    assert m.mem_read(WORK, SIZE) == source[3]
    t.zone_bytes(applied[3])
    assert t.lus(reference, 0xa5) == {38: 260}
    frames = updates(t)
    assert t.lus(reference, 0x5a) == {38: 260}
    old = stats(m)
    # On a second run try a full refresh while the pending bit is still set.
    early = None
    if full_first:
        assert queued
        early = call(t, FULL)
        assert stats(m) == old and dual.pending(m) == 2
        t.zone_bytes(source[3])
    rewritten = call(t, CONFIG)
    assert not dual.pending(m)
    assert t.calls == ([0x2c3d84, 0x2c4910] if queued else [0x2c3d84])
    assert stats(m) == old
    t.zone_bytes(source[3])
    full = call(t, FULL)
    assert early is None or early == full
    assert stats(m) == old
    t.zone_bytes(source[3])
    assert not dual.pending(m)
    assert m.mem_read(OBJ+0xc4, len(prefix)) == prefix
    assert m.mem_read(dual.sources.CACHE, len(base)) == base
    assert m.mem_read(WORK, SIZE) == source[3]
    assert get(m, VALID, "B") == (valid,)
    # Compare one separate preparation at the end of the simulated schedule.
    fresh = t.prepare()
    assert t.lus(reference, 0x3c) == {38: 260}
    return Result(image, preparation, frames, queued, rewritten, full, fresh)

def zeroed(stream):
    return tuple((a, 0 if dual.OFFSET <= a < dual.OFFSET+SIZE else v) for a, v in stream)


def treatments(code, shift, getters, group, board, reference, a, b):
    def step(name, **kw):
        return cycle(code, shift, getters, group, board, reference, a, b, name, **kw)

    original, cleared = step("A"), step("B")
    assert (len(original.next_config), len(original.full)) == (8530, 35127)
    assert original.image != cleared.image == zeroed(original.image)
    assert original.full != cleared.full == zeroed(original.full)
    assert original.next_config == cleared.next_config
    assert original.frames == cleared.frames
    assert original.preparation == original.next_preparation
    assert cleared.preparation == cleared.next_preparation
    assert [a for a, _ in original.preparation] == [a for a, _ in cleared.preparation]
    assert sorted(p for (p, v), (_, w) in zip(original.preparation, cleared.preparation, strict=True)
                  if v != w) == [STATS, STATS+4]
    # Two valid submissions before the very same static dispatch.
    assert step("AB") == cleared
    assert step("BA") == original
    mix, reverse = step("B/A"), step("A/B")
    assert mix.image == cleared.image and mix.preparation == original.preparation
    assert reverse.image == original.image and reverse.preparation == cleared.preparation
    assert mix.frames == reverse.frames == original.frames
    assert mix.full == original.full and reverse.full == cleared.full
    assert mix.next_preparation == original.preparation
    assert reverse.next_preparation == cleared.preparation
    assert len(mix.next_config) == 34904
    assert mix.next_config != reverse.next_config == zeroed(mix.next_config)
    assert step("B/A", full_first=True) == mix
    after = step("B//A")
    assert after == Result(mix.image, cleared.preparation, mix.frames, 2, mix.next_config,
                           mix.full, mix.next_preparation)
    late = step("late")
    assert late.frames == original.frames
    assert late.image == cleared.image and late.preparation == cleared.preparation
    assert (len(late.next_config), len(late.full)) == (8531, 8754)
    for stream in (late.next_config, late.full):
        assert [v for p, v in stream if p == BANK+0x2c4] == [13860]
        assert [v for p, v in stream if p == dual.CONTROL] == [0x111000]*2
        assert all(not (dual.OFFSET <= p < dual.OFFSET+SIZE or dual.GAIN <= p < dual.GAIN+40*N)
                   for p, _ in stream)
    return original, cleared, mix, reverse, after, late


def compare(primary, other, board, reference, mini):
    a, b = (dual.isolated(primary[4096:], block) for block in (mini, dual.subset(mini, 15)))
    assert a[:3] == b[:3] and a[3] != b[3]
    p, q = primary[4096:], other[4096:]
    shift = dual.sources.D
    first, second = dispatch(p, 0), dispatch(q, shift)
    for group in (0, 2):
        left = treatments(p, 0, first, group, board, reference, a, b)
        right = treatments(q, shift, second, group, board, reference, a, b)
        assert left == right


def audit(primary, vendor, other, saved=None):
    board, reference = dual.inputs(primary, vendor, other)
    compare(primary, other, board, reference, dual.balanced())
    print("PASS. 2 DCP builds x 2 group settings x 9 schedules x 120 incremental calls.")
    print("BCAL pending survives all increments including 12 distinct temperature grids.")
    print("Static consumes pending. Full rewrites both banks and leaves pending intact.")
    if saved is not None:
        compare(primary, other, board, reference, dual.read_blob(saved/"A-original.adcl"))
        print("Local comparison passed. No device or panel values emitted.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true", help="Pinned public files in memory")
    source.add_argument("--files", type=Path, help="Use saved inputs with no network access")
    parser.add_argument("--pair", type=Path, help="Optional local comparison directory")
    args = parser.parse_args()
    audit(*dual.files(args.files), args.pair)
