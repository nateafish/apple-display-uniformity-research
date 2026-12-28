"""J604 26D5036l, offline tail test based on the 60c19b6 experiments.

A RAM buffer deliberately keeps a complete stale B after a shorter overwrite.
A service reply may give the new or old size before or after page alignment.
No EAN service is opened. The loader uses synthetic SetBlock success.
The independent gain query starts at zero with the emulated backlight off.
No device changes or persistent records. This does not model actual media.
"""
import json
import sys
import unicorn as uc

from j604_ucal_cycle import Apply, Reload, State
from j604_ucal_neutral import Children
from j604_ucal_panel import Lab, SIZE as SAMPLES
from j604_ucal_read import Read, expected_blocks
from j604_ucal_restore import B, Restore, checks
from j604_ucal_v5 import SIZE, MIXED, CHILD


def allow_busy_host(emu):
    # The standard 12-second wall clock can expire inside another emulator's
    # callback on a loaded machine. Keep all instruction limits and checks.
    original = emu.emu_start

    def run(begin, until, timeout=0, count=0):
        return original(begin, until, timeout=timeout * 8, count=count)
    emu.emu_start = run


def aligned(n):
    return (n + 4095) & ~4095


class TailGain(Restore):
    """Only the synthetic storage response differs from the original Restore."""
    def __init__(self, lab, state, returned):
        super().__init__(lab, state.gain, state.panel)
        self.returned = returned
        self.parser_sizes = []
        self.u.hook_add(uc.UC_HOOK_CODE, self.observe, begin=B+0xC674, end=B+0xC674)

    def observe(self, u, pc, size, data):
        self.parser_sizes.append(self.x(2))

    def memory(self, u, pc, size, off):
        if off == 0xCAA8:
            # The framework now sees the full offered length, then receives
            # every byte of this object via the ordinary simulated read.
            self.data = self.returned
        super().memory(u, pc, size, off)


def loader(lab, record, returned, key, user):
    r = Read(lab.code, lab.cases.factory, record, user=user)
    r.slot = returned
    allow_busy_host(r.u)
    power, status, fatal = r.play()
    calls = r.verified()
    assert fatal is None and power == ([0, 1] if user else [])
    assert calls == expected_blocks(key, False, bool(user))
    sources = [s for s, result in status if result == 'success']
    assert len(status) == len(sources)
    assert sources == (([2, 4] if key else [2]) if user else [])
    assert r.samples == [lab.cases.pair['A' if s == 2 else 'B'][255:-1] for s in sources]
    assert r.closed == (len(record), len(returned)-len(record))
    return dict(verified=True, consumed=r.closed[0], unused=r.closed[1],
                calls=len(calls), source4_47=calls.count(47), sources47=sources)


def gain(lab, control, record, returned, key):
    state = State(lab, control, 'A')
    state.panel.turn_off()
    assert state.gain.read() == 0
    g = TailGain(lab, state, returned)
    allow_busy_host(g.u)
    result = g.query(record)
    assert g.data == returned and g.parser_sizes == [len(record)]
    assert result == 'replayed' and g.aggregate == [1]
    assert g.events == [('block', n) for n in expected_blocks(key, False, True)]
    assert state.panel.receipts == ([('B', 0, SAMPLES, SAMPLES)] if key else [])
    assert state.gain.read() == 1
    return dict(route=result, parser_bytes=g.parser_sizes[0],
                calls=len(g.events), calls47=len(g.seen), statuses47=g.seen)


def memory_overwrite(lab, control, mixed, ordinary):
    # The existing Apply emulator captures the bytes at the save boundary.
    # Its external write call is never executed. Use the same panel object
    # and the same simulated slot through both saves and both exit reloads.
    state = State(lab, control, 'A')
    slot = bytearray(aligned(MIXED))
    stages = []
    for raw, key in ((mixed, 'B'), (ordinary, None)):
        state.record = None
        save = Apply(state, raw)
        allow_busy_host(save.u)
        save.play()
        assert state.record == raw and state.gain.read() == 1
        slot[:len(state.record)] = state.record
        assert [e[1] for e in save.events if e[0] == 'block'] == expected_blocks(key, False, True)
        assert state.traces[-1][0] == 'B'
        state.user = state.gain.s.restore()
        assert state.user
        reload = Reload(state, 'before_factory')
        reload.slot = bytes(slot)
        allow_busy_host(reload.u)
        reload.run()
        assert reload.verified() == expected_blocks(key, False, True)
        assert reload.closed == (len(raw), len(slot)-len(raw))
        assert state.traces[-1][0] == (key or 'A')
        stages.append(dict(save_bytes=len(raw), saved_47=len(save.frames),
                           reloaded_47_sources=[s for s, _, _ in reload.frames],
                           repacks=[t[0] for t in state.traces[-2:]]))
    assert slot[:SIZE] == ordinary and slot[SIZE:MIXED] == mixed[SIZE:]
    assert len(slot[SIZE:MIXED]) == CHILD and bytes(slot[SIZE:MIXED]) == lab.cases.pair['B'][12:]
    return bytes(slot), stages


def audit():
    lab = Lab()
    control = checks(lab.d)
    records = Children(lab.cases).records()
    plain, mixed = records[None], records['B']
    assert (len(plain), len(mixed)) == (SIZE, MIXED)
    stale, stages = memory_overwrite(lab, control, mixed, plain)
    rows = []
    for case, record, key, slot, lengths in (
        ('ordinary', plain, None, plain+bytes(len(stale)-SIZE), [SIZE, aligned(SIZE), MIXED, aligned(MIXED)]),
        ('mixed_B', mixed, 'B', mixed+bytes(len(stale)-MIXED), [MIXED, aligned(MIXED)]),
        ('short_over_B', plain, None, stale, [SIZE, aligned(SIZE), MIXED, aligned(MIXED)]),
    ):
        for n in lengths:
            returned = slot[:n]
            assert len(returned) == n and returned.startswith(record)
            normal = loader(lab, record, returned, key, None)
            selected = loader(lab, record, returned, key, True)
            framework = gain(lab, control, record, returned, key)
            rows.append(dict(case=case, returned=n, normal=normal, usercal=selected, gain=framework))
    assert len(rows) == 10
    for clean, old in zip(rows[:4], rows[-4:], strict=True):
        assert old == dict(clean, case='short_over_B')
    return dict(build='26D5036l', recorded_bytes_persisted=0,
                actual_ean_overwrite_behavior=None, actual_display_output=None,
                imposed_stopped_before_factory=True, retained_complete_tail_bytes=CHILD,
                save_and_exit=stages, rows=rows)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), separators=(',', ':')))
