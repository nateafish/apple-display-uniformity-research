"""J604 26D5036l: when does a boot loader decide to include BCAL?

The booleans model existing observations and alternative launch reasons.
No service connection, driver call, stored record, or live setting change.
Only the modeled gain and BCAL handlers provide per-block side effects here.
"""
from itertools import product
import json
import sys

import unicorn as uc
import unicorn.arm64_const as reg

from j604_bcal_gate_outcomes import REJECT
from j604_loader_service import ALL, KEYS, USER
from j604_loader_signal import PENDING, USER as OBJECT
from j604_ucal_cycle import State
from j604_ucal_neutral import Children
from j604_ucal_panel import Lab
from j604_ucal_read import Read, expected_blocks
from j604_ucal_restore import Restore, checks


class Order(Read):
    def __init__(self, lab, record, user, flags):
        super().__init__(lab.code, lab.cases.factory, record, user=user, flags=flags, aligned=True)
        self.sequence = []

    def source(self, num):
        self.sequence.append('source'+str(num))
        super().source(num)

    def stub(self, u, pc, size, data):
        if pc == 0x35E60:
            self.sequence.append(KEYS[u.reg_read(reg.UC_ARM64_REG_X1)])
        elif pc == 0x35DF0:
            self.sequence.append('size')
        elif pc == 0x35DE0:
            self.sequence.append('body')
        elif pc == 0x35E30:
            self.sequence.append('power'+str(u.reg_read(reg.UC_ARM64_REG_X1)))
        elif pc == 0x35E40 and u.reg_read(reg.UC_ARM64_REG_X1) == 47:
            self.sequence.append('BCAL'+str(self.get(0x48050, 4)))
        return super().stub(u, pc, size, data)


def order(lab, key, record, user, flags):
    r = Order(lab, record, user, flags)
    power, status, error = r.play()
    first, last = bool(user or flags[0]), bool(user or flags[2])
    assert error is None and power == ([0, 1] if user else [])
    assert [(v, k) for k, v, _ in r.reads if k == USER] == [(user, USER)]
    assert tuple(v for k, v, _ in r.reads if k == ALL) == flags
    assert r.verified() == expected_blocks(key, False, last)
    want = [(2, 'A')] if first else []
    if key and last:
        want.append((4, key))
    assert r.samples == [lab.cases.pair[k][255:-1] for _, k in want]
    assert status == [(source, 'success') for source, _ in want]
    expected = [KEYS[USER], 'NormalModeEnable']
    if user:
        expected.append('power0')
    expected.extend([KEYS[ALL], 'source2'])
    if first:
        expected.append('BCAL2')
    expected.extend(['IOMFBCalDataCustomLocation', KEYS[ALL], 'source3', 'source3', 'source3',
                     KEYS[ALL], 'source4', 'size', 'body'])
    if key and last:
        expected.append('BCAL4')
    if user:
        expected.append('power1')
    expected.append('NormalModeEnable')
    assert r.sequence == expected
    return tuple(expected[:expected.index('body')])


def gain(lab, control, key, record, active):
    st = State(lab, control, 'A')
    if not active:
        st.panel.turn_off()
    s = st.gain.s
    assert s.state_value() == 1 and not s.get(PENDING, 'B')
    writes = []

    def watch(u, access, addr, size, value, arg):
        writes.append((addr, size))

    hooks = [s.cpu.hook_add(uc.UC_HOOK_MEM_WRITE, watch, begin=a, end=b) for a, b in
             ((PENDING, PENDING), (OBJECT+0x18, OBJECT+0x1B))]
    m = Restore(lab, st.gain, st.panel)
    assert m.query(record, padded=True) == 'replayed'
    assert m.events == [('block', k) for k in expected_blocks(key, False, True)]
    assert m.seen == ([REJECT if active else 0] if key else [])
    assert st.gain.read() == 1 and s.state_value() == 1
    assert not s.restore() and not s.cleanup(True, 0) and not writes
    assert s.state_value() == 1 and not s.get(PENDING, 'B')
    for hook in hooks:
        s.cpu.hook_del(hook)
    # Positive control in the same session. Only an imposed calibration
    # session, never a saved record or a query, supplies this request.
    assert s.request(1) and s.state_value() == 2
    assert s.request(2) and s.state_value() == 3
    assert s.restore() and s.state_value() == 1 and s.get(PENDING, 'B')
    assert s.cleanup(True, 0) and not s.get(PENDING, 'B') and not s.restore()


def audit():
    lab = Lab()
    records = Children(lab.cases).records()
    assert set(records) == {None, 'A', 'B'}
    control = checks(lab.d)
    prefixes = cases = trials = 0
    for user, flags in product((None, False, True), product((False, True), repeat=3)):
        before = {order(lab, key, record, user, flags) for key, record in records.items()}
        assert len(before) == 1
        cases += len(records)
        prefixes += 1
    for key, record in records.items():
        for active in (True, False):
            gain(lab, control, key, record, active)
            trials += 1
    assert cases == 72 and prefixes == 24 and trials == 6
    return dict(loader_cases=cases, matched_prefix_groups=prefixes, decisions_before_look_up=True,
                ordinary_loader_user_47=0, ordinary_loader_power=0,
                gain_trials=trials, gain_replay_triggers=0, explicit_session_controls=trials,
                active_mixed_rejections=2, inactive_mixed_acceptances=2,
                real_startup_properties=None, other_callback_effects=None, live_io=False)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
