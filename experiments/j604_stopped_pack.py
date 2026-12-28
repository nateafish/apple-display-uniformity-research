"""J604 26D5036l. Can a manually scheduled UCAL read survive the next pack?

Same display, pipe, BLM, gain cache and anonymous register bank for repeated
off/on cycles. Original instruction slices with synthetic timing, other
modules, user record provider, completions and target-5 statistics inputs.
No real UCAL, service, DCP, M3, frame, power changes or optical measurement.
"""
import json
import struct

import unicorn as uc
from unicorn.arm64_const import UC_ARM64_REG_PC

from bcal_isolation import N, SIZE
from bcal_postpack import CTRL as WORD, LIMIT, SLOTS
from j604_bcal_gate import L
from j604_bcal_gate_outcomes import REJECT, STACK as CONFIG_SP, WORK
from j604_first_blocks import Replay
from j604_first_gain_gate import Timed
from j604_first_pipe import timings
from j604_first_replay import normal
from j604_loader_power import OUT, STATS, stats
from j604_stopped_hard import (ACTIVE, BLM, BUS, D, Lab, MODE, P, T1, USER, check, compare,
                               complete, controller_request, device, hardware, mode, power,
                               probe, ready, reply, stop)
from j604_ucal_neutral import Children
from j604_ucal_panel import expected_blocks
from j604_ucal_restore import B as FRAMEWORK


def read_coverage(m, task):
    touched = bytearray(SIZE)

    def touch(cpu, access, addr, n, val, data):
        lo, hi = max(0, addr-WORK), min(SIZE, addr-WORK+n)
        assert lo < hi
        touched[lo:hi] = bytes([1])*(hi-lo)

    h = m.cpu.hook_add(uc.UC_HOOK_MEM_READ, touch, begin=WORK, end=WORK+SIZE-1)
    try:
        result = task()
    finally:
        m.cpu.hook_del(h)
    return result, touched


def stats_words(m):
    assert not m.active() and m.state() == (T1, 1)
    assert power(m) == (1, 1, 1, 1, 1, 2, 1, 0)
    _, touched = read_coverage(m, lambda: stats(m.cpu, obj=BLM, stream=BUS, stack=CONFIG_SP))
    assert touched == (bytes(4)+bytes([1])*8)*N
    return tuple(m.get(STATS+4*i, 'I') for i in range(35))


def start(pipe, gain, *, queued=False):
    m = pipe.m
    host = controller_request(m, 1, queued)
    compare(m)
    m.go(0x28FFEC, 0x29001C, x0=0)
    m.go(0x25D680, 0x25D684)
    m.go(0x290038, 0x290068)
    m.go(0x290080, 0x290098)
    m.go(0x25D680, 0x25D684)
    m.go(0x2900B0, 0x2900BC)
    m.go(0x2900C0, 0x2900D4)
    m.go(0x25D680, 0x25D684)
    m.go(0x2900EC, 0x290164)
    device(m, 1)
    m.go(0x2902D4, 0x2902E8)
    assert (m.reg(0), m.reg(1)) == (P, BUS)
    assert power(m) == (1, 1, 1, 1, 0, 0, 0, 0)
    probe(m, gain)
    return m.cpu.context_save(), host


def pack(m, gain):
    assert m.get(D+0x6380) == BUS and m.get(BUS) == OUT
    mode(m, 0, 1)
    # Restart, not an initial attach. Reuse the previous selector and mask.
    assert not m.get(P+0x268, 'B') and m.mask() == 0x1FB
    m.go(0x333174, 0x333194, x19=P, x20=BUS)
    assert (m.reg(25), m.reg(0), m.reg(1)) == (22, BLM, BUS)
    m.go(0x2CF008, 0x2CF02C, x0=1, x19=BLM)
    assert not m.active()
    probe(m, gain)
    m.go(0x265038, 0x265058, x0=2, x19=P)
    m.go(0x333234, 0x333254, x0=m.reg(8) & 1, x19=P, x20=BUS, x26=P+0x3CE8)
    assert (m.reg(27), m.reg(0), m.reg(1), m.reg(2)) == (22, BLM, BUS, 0)
    probe(m, gain)
    writes, touched = read_coverage(m, lambda: m.step(0x2CF178, m.reg(2), stream=BUS))
    assert touched == bytes([int(m.valid)])*SIZE
    assert len(writes) == (48012 if m.valid else 21639)
    assert sum(p in SLOTS for p, _ in writes) == (13*N if m.valid else 0)
    assert m.mask() == 0x70 and not m.active()
    m.check_controls()
    assert m.get(OUT+WORD, 'I') == (0x11107C if m.valid else 0x111040)
    assert m.get(OUT+LIMIT, 'I') == (20646 if m.valid else 13860)
    m.go(0x333628, 0x333630, x19=P)
    mode(m, 1, 2)


def restart(pipe, gain, *, queued=False):
    m = pipe.m
    assert m.valid
    caller, host = start(pipe, gain, queued=queued)
    pack(m, gain)
    zones = m.zones()
    m.cpu.context_restore(caller)
    m.go(0x2902F8, 0x290308)
    m.go(0x290318, 0x29032C, x0=1)
    m.go(0x25D680, 0x25D684)
    m.go(0x290344, 0x290350)
    assert (m.reg(0), m.reg(1)) == (D, 1)
    ctx = m.cpu.context_save()
    result = []
    seq = timings(m, *pipe.config, changed=False, video=False,
                  on_stats=lambda obj: result.append(stats_words(obj)))
    assert seq == ['mode1', 'imem', 'dmem', 'mode2', 'active'] and len(result) == 1
    m.cpu.context_restore(ctx)
    m.go(0x2903D0, 0x290428)
    m.go(0x2904E0, 0x2910FC)
    m.go(0x297424, 0x2974C4)
    m.go(0x291114, 0x29113C)
    m.go(0x291168, 0x2911D8)
    m.go(0x2911DC, 0x2911F8, x0=0)
    m.go(0x291228, 0x291234)
    probe(m, gain)
    complete(m, 1)
    reply(m, host, 1)
    assert power(m) == (1, 1, 1, 1, 1, 2, 2, 1)
    # Separately schedule the normal mode-4 request and an incremental update.
    normal(m)
    writes = m.step(0x2D82E4, stream=BUS)
    assert len(writes) == 336 and not any(p in SLOTS for p, _ in writes)
    assert m.get(MODE, 'I') == 4 and m.zones() == zones and not m.mask()
    m.check_controls()
    return result[0]


class Scheduled(Replay):
    """Supply the read, not its trigger. Split the query at an individual block."""

    def __init__(self, lab, pipe, gain, route, after, run_on):
        super().__init__(lab, pipe, route)
        self.gain, self.after, self.run_on = gain, after, run_on
        self.states = []

    def memory(self, u, pc, size, off):
        if off in (0xCAA8, 0xCB10):
            assert self.m.state() == (0, 0)
        super().memory(u, pc, size, off)

    def boundary(self, u, pc, size, data):
        assert self.m.state() == (0, 0)
        key = self.x(1) if pc == FRAMEWORK+0xBE88 else None
        super().boundary(u, pc, size, data)
        assert self.m.state() == (0, 0)
        if key is not None:
            self.states.append((key, int(self.m.active())))
            if key == self.after:
                self.run_on()


def output_key(lab, m):
    key, = [name for name, zones in lab.zones.items() if m.zones() == zones]
    assert key == m.output
    return key


def run(lab, records, reference, case, hard=True, route='cache'):
    pipe, gain = ready(lab)
    m = pipe.m
    assert m.zones() == lab.zones['A']
    started, receipts = [], []
    trace = []

    def watch(cpu, kind, addr, size, value, _):
        trace.append((cpu.reg_read(UC_ARM64_REG_PC), m.state(), int(m.active())))

    hooks = [m.cpu.hook_add(uc.UC_HOOK_CODE, watch_pc, trace, begin=a, end=a)
             for a in (0x2C8294, 0x2C8DC8)]
    hooks.append(m.cpu.hook_add(uc.UC_HOOK_MEM_WRITE, watch, begin=ACTIVE, end=ACTIVE))

    def run_on():
        value = restart(pipe, gain)
        k = output_key(lab, m)
        assert reference.setdefault(k, value) == value
        started.append(k)

    def factory():
        before = m.zones()
        status = m.receive(*lab.reference)
        assert status == 0 and before == m.zones()
        receipts.append(('A', 0, SIZE, SIZE))

    if case == 'cached':
        gain.write(struct.pack('<f', 1.0))
    stop(pipe, gain)
    if hard and case != 'before_hard':
        for v in (0, 1):
            hardware(m, gain, v)
    assert not m.active() and m.valid and m.state() == (0, 0)
    assert m.get(USER+0x1C, 'f') == int(case == 'cached')
    if case == 'factory_then_B':
        factory()

    split = {'after_gain': 100, 'after_47': 47}.get(case)
    key = None if case == 'ordinary' else 'A' if case == 'A' else 'B'
    if case == 'after_reply':
        run_on()
    query, blocks, seen = 'not scheduled', 0, []
    if case != 'none':
        replayer = Scheduled(lab, pipe, gain, route, split, run_on)
        raw = None if case == 'empty' else records[key]
        query = replayer.query(raw, padded=True)
        assert query == {'empty': 'absent', 'cached': 'direct'}.get(case, 'replayed')
        blocks = len(replayer.handled)
        seen = replayer.seen
        if query == 'replayed':
            assert replayer.handled == expected_blocks(key, False, True)
            assert replayer.aggregate == [1] and replayer.reads == ['size', 'allocated', 'body', 'closed']
            assert len(replayer.prc.calls) == 73 and len(replayer.prc.live) == 72
            assert len(replayer.data) == (139264 if key else 114688)
            if key:
                assert replayer.handled[:4] == [99, 100, 47, 5]
                late = case in ('after_reply', 'after_gain')
                count = 0 if late else SIZE
                status = REJECT if late else 0
                assert replayer.states[2] == (47, int(late))
                receipts.append((key, status, count, count))
            assert replayer.refreshed == ([] if route == 'cache' else [route])
        else:
            assert not blocks and not replayer.seen
    if case == 'B_then_factory':
        factory()
    if case == 'before_hard':
        for v in (0, 1):
            hardware(m, gain, v)
    if not started:
        run_on()

    expected = 'B' if case in ('B', 'before_hard', 'factory_then_B', 'after_47', 'again') else 'A'
    assert started == [expected] and m.current == expected
    assert m.valid == (case not in ('after_reply', 'after_gain'))
    assert m.receipts == receipts
    second = None
    if case in ('again', 'after_gain', 'B_then_factory', 'ordinary'):
        # Force another query, offering the opposite test record. Do not clear
        # the gain or rebuild the object between the two requests.
        stop(pipe, gain)
        if hard:
            for v in (0, 1):
                hardware(m, gain, v)
        later = Timed(lab, gain, pipe, 'stable')
        second = later.query(records['A' if expected == 'B' else 'B'], padded=True)
        assert second == 'direct' and not later.reads and not later.events
        assert m.receipts == receipts and m.current == expected
        if m.valid:
            run_on()
            assert started == [expected, expected]
        else:
            # End at the invalid flag. Do not force the normal, valid pack.
            assert case == 'after_gain' and not m.active()

    for h in hooks:
        m.cpu.hook_del(h)
    pcs = [pc for pc, *_ in trace]
    cycle = [0x2CB328, 0x2CF020, 0x2C8294, 0x2C8DC8, 0x2CB328]
    assert pcs == cycle*len(started)+([0x2CB328] if case == 'after_gain' else [])
    assert all(state == (T1, 1) for _, state, _ in trace)
    assert not any(a for pc, _, a in trace if pc in (0x2C8294, 0x2C8DC8))
    return dict(case=case, hard=hard, route=route, query=query, blocks=blocks,
                user47=[hex(c) for c in seen], output=started,
                next_query=second, valid=m.valid, gain=m.get(USER+0x1C, 'f'))


def watch_pc(cpu, pc, n, trace):
    owner, depth = struct.unpack('<QI', cpu.mem_read(L+8, 12))
    trace.append((pc, (owner, depth), cpu.mem_read(ACTIVE, 1)[0]))


def audit():
    lab = Lab()
    check(lab)
    records = Children(lab.cases).records()
    assert [len(records[k]) for k in (None, 'A', 'B')] == [113284, 137720, 137720]
    reference = {}
    cases = ('none', 'empty', 'ordinary', 'cached', 'A', 'B', 'factory_then_B',
             'B_then_factory', 'after_gain', 'after_47', 'after_reply', 'again')
    results = [run(lab, records, reference, c, h) for h in (False, True) for c in cases]
    results.append(run(lab, records, reference, 'before_hard'))
    for route in ('pending', 'timer', 'reason19'):
        results.append(run(lab, records, reference, 'B', route=route))
    a, b = (lab.zones[k] for k in 'AB')
    assert a[0] == b[0] and len(a[0]) == 40*N and len(a[1]) == len(b[1]) == 12*N
    assert b[1] == bytes(12*N)
    different = [i for i, (x, y) in enumerate(zip(struct.iter_unpack('<I', a[1]),
                                                 struct.iter_unpack('<I', b[1]), strict=True))
                 if x != y]
    assert different == [i for i in range(3*N) if i % 3 != 2]
    count = sum(x != y for x, y in zip(reference['A'], reference['B'], strict=True))
    assert count == 2
    return dict(trials=len(results), configurations=sum(len(r['output']) for r in results),
                offset_words_zeroed=len(different), stats_words_changed=count, controls='0x11107c',
                results=results, actual_trigger=None, optical_local_dimming=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
