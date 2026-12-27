"""J604 save, preset exit, gain and last load on a common emulated timeline.

The test feeds a record to the framework's in-memory parser. It intercepts
the save boundary before any storage code. Whether an OS accepts or supplies
this record is an explicit assumption, never a result. No device, disk service,
or process launch. Only the 47/100 handlers and modeled power order are linked.
"""
import json
import sys

import unicorn.arm64_const as reg

from j604_bcal_gate_outcomes import REJECT
from j604_calibrator_toolbox import B, OB, SAVE, SP
from j604_loader_save import Save
from j604_ucal_panel import Dispatch, Lab, SIZE, expected_blocks
from j604_ucal_restore import Gain, Restore, checks, mixed_control


class State:
    def __init__(self, lab, control, seed):
        self.lab, self.panel = lab, lab.new(seed)
        self.gain, self.user = Gain(lab.d, control), False
        self.traces = []
        self.record = None

    def on(self):
        assert self.gain.s.cleanup(True, 0) == self.user
        self.user = False
        Dispatch.light(self)

    def query(self):
        m = Restore(self.lab, self.gain, self.panel)
        result = m.query(self.record, padded=True)
        assert all(event == 'block' for event, k in m.events)
        return result, m.seen


class Apply(Save):
    def __init__(self, state, raw):
        super().__init__(state.lab.v, bytes(4))
        self.state, self.size = state, len(raw)
        self.addr = self.alloc(len(raw))
        self.u.mem_write(self.addr, raw)

    def boundary(self, u, pc, size, data):
        st = self.state
        if pc == B+0xC7DC:
            # No storage writer is executed. A private byte string is the
            # surrogate for subsequent reads, including any later restore.
            assert (self.x(0), self.x(1)) == (self.addr, self.size)
            assert st.record is None
            st.record = bytes(u.mem_read(self.addr, self.size))
            self.events.append(('memory', self.size))
            u.reg_write(reg.UC_ARM64_REG_X0, 0)
            u.reg_write(reg.UC_ARM64_REG_PC, pc+4)
            return
        if pc == B+0xBE88 and self.x(1) == 100:
            st.gain.write(bytes(u.mem_read(self.x(2), self.x(3))))
        super().boundary(u, pc, size, data)
        if pc == B+0xCBF0:
            st.panel.turn_off()
        elif pc in (B+0xCCB4, B+0xCD20):
            st.on()
        elif pc == B+0xBE88 and self.events[-1] == ('block', 47):
            assert st.panel.receive(*self.frames[-1]) == 0
        elif pc == B+0xC05C:
            assert st.record is not None and st.gain.s.request(2)

    def play(self):
        assert self.state.gain.s.request(1)
        for i, value in enumerate((OB, self.addr, self.size, 1)):
            self.u.reg_write(reg.UC_ARM64_REG_X0+i, value)
        for i, value in [(19, 0xE00002C2), (20, OB), (23, self.addr), (24, self.size), (26, SAVE)]:
            self.u.reg_write(reg.UC_ARM64_REG_X0+i, value)
        self.u.emu_start(B+0xC7CC, B+0xBF48, timeout=6_000_000, count=5_000_000)
        assert self.u.reg_read(reg.UC_ARM64_REG_PC) == B+0xBF48
        assert self.u.reg_read(reg.UC_ARM64_REG_SP) == SP and self.x(0) == 0
        assert self.aggregate == [1] and self.state.gain.s.state_value() == 3


class Reload(Dispatch):
    def __init__(self, state, when):
        self.state = state
        super().__init__(state.lab, state.record, state.panel, when, reload=state.user)

    def light(self):
        self.state.on()

    def stub(self, u, pc, size, data):
        k = u.reg_read(reg.UC_ARM64_REG_X1)
        super().stub(u, pc, size, data)
        if pc == 0x35E40 and k == 100:
            assert self.fw.selector == 100
            self.state.gain.write(self.fw.header)


def trial(lab, control, key, only, when, *, nonzero=False, query=None):
    st = State(lab, control, 'A' if key == 'B' else 'B')
    assert not nonzero or (key == 'B' and not only)
    raw = mixed_control(lab.cases) if nonzero else lab.cases.case(key, only=only)
    initial = Apply(st, raw)
    initial.play()
    assert st.record == raw
    calls = expected_blocks(key, only, True)
    assert initial.events == [('power', 0)]+[('block', k) for k in calls]+[
        ('power', 1), ('memory', len(raw)), ('request21', 2)]
    t, s = st.panel, st.gain.s
    assert t.valid and t.active() and st.traces[0][0] == (key or 'B')
    assert st.gain.read() == (0.75 if nonzero else 0)
    assert t.receipts == ([(key, 0, SIZE, SIZE)] if key else [])
    st.user = s.restore()
    assert st.user and s.state_value() == 1 and not s.restore()
    assert st.gain.read() == (0.75 if nonzero else 0)

    def active_read():
        assert t.active() and t.valid and t.output == 'B' and key == 'B'
        result = st.query()
        if nonzero:
            assert result == ('direct', []) and t.valid
        else:
            assert result == ('replayed', [REJECT]) and not t.valid
            assert t.receipts[-1] == ('B', REJECT, 0, 0)

    if query == 'before':
        active_read()
    begin = len(t.receipts)
    r = Reload(st, when)
    r.run()
    assert r.observed == [True] and not st.user
    assert r.verified() == calls
    assert [k for k, *_ in t.receipts[begin:]] == ['A']+([key] if key else [])
    if key:
        (_, h, body) = r.frames[-1]
        (h0, body0), = initial.frames
        assert h[:272]+h[280:] == h0[:272]+h0[280:] and body == body0
    final = (key if when != 'after_sources' else None) if key else (
        'A' if when == 'before_factory' else None)
    assert st.traces[-1][0] == final and t.valid == bool(final)
    if query == 'after':
        active_read()
    assert len(st.traces) == 2
    if t.active():
        t.turn_off()
        st.on()
        assert st.traces[-1][0] == (None if query == 'after' and not nonzero else final)
    return [tr[0] for tr in st.traces]



def audit():
    lab = Lab()
    control = checks(lab.d)
    cases, scheduled = {}, {}
    order = ('before_factory', 'after_factory', 'after_sources')
    for key, only in ((None, False), ('A', True), ('B', True), ('A', False), ('B', False)):
        name = ('only_' if only else 'mixed_')+key if key else 'ordinary'
        cases[name] = [trial(lab, control, key, only, off) for off in order]
    assert cases['ordinary'] == [['B', 'A', 'A'], ['B', None], ['B', None]]
    for key in 'AB':
        assert cases['only_'+key] == cases['mixed_'+key] == [[key]*3, [key]*3, [key, None]]
    for off in order[:2]:
        for gain in (False, True):
            for when in ('before', 'after'):
                name = off+('_nonzero_' if gain else '_zero_')+when
                out = trial(lab, control, 'B', False, off, nonzero=gain, query=when)
                assert out == ['B', 'B', ('B' if gain or when == 'before' else None)]
                scheduled[name] = out
    return dict(scenarios=sum(map(len, cases.values()))+len(scheduled), off_order=order,
                stages=['save', 'reload', 'further_repack_if_enabled'], series=cases,
                gain_query_relative_to_reload=scheduled, saved_bytes='private mock only',
                storage_acceptance=None, service_timing=None, dynamic_dimming=None)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
