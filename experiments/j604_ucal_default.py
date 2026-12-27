"""Model a later load using the J604 normal-session property snapshot.

No actual boot, gain request, power change or storage I/O. The service
simulator supplies UCAL even though storage acceptance is unknown. Both
possible initial tables are imposed and a later gain query is optional.
"""
import json
import sys

import unicorn.arm64_const as reg

from j604_bcal_gate_outcomes import REJECT
from j604_loader_service import ACTIVE, ALL, CUSTOM, KEYS, NORMAL, USER, Properties, match, services
from j604_ucal_cycle import State
from j604_ucal_neutral import Children
from j604_ucal_panel import Lab, SIZE
from j604_ucal_read import MemorySource, expected_blocks
from j604_ucal_restore import checks


class Normal(MemorySource, Properties):
    def __init__(self, state, props):
        lab = state.lab
        super().__init__(lab.code, lab.cases.factory, props)
        self.prepare(state.record, aligned=True)
        self.state = state

    def stub(self, u, pc, size, data):
        if pc == 0x35E40:
            key, ptr, n = [u.reg_read(reg.UC_ARM64_REG_X0+i) for i in range(1, 4)]
            assert key != 47  # any BCAL during this load contradicts the test
            if key == 100:
                assert self.get(0x48050, 4) == 4 and n == 4
                self.state.gain.write(bytes(u.mem_read(ptr, n)))
        super().stub(u, pc, size, data)


def audit():
    lab = Lab()
    selected = match(lab.v, services())
    assert selected['panel_match'] and selected['IOMFBSupports2DBL'] is True
    props = {p: selected[name] for p, name in KEYS.items()}
    assert props == {USER: None, ALL: False, NORMAL: True, ACTIVE: True, CUSTOM: None}
    control = checks(lab.d)
    ready = Children(lab.cases).records()
    rows = {'ordinary': ready[None], 'mixed_B': ready['B'], 'only_B': lab.cases.case('B', only=True)}
    results, trials = {}, 0
    for name, record in rows.items():
        only = name == 'only_B'
        for seed in 'AB':
            for active in (True, False):
                st = State(lab, control, seed)
                st.record = record
                t = st.panel
                assert st.gain.read() == 0 and t.output == seed
                r = Normal(st, props)
                assert r.play() == ([], [], None)
                assert r.verified() == expected_blocks(None if name == 'ordinary' else 'B', only, False)
                assert [v for k, v, _ in r.reads if k == USER] == [None]
                assert [v for k, v, _ in r.reads if k == ALL] == [False]*3
                assert not r.samples and not t.receipts and t.valid and t.current == seed
                assert st.gain.read() == (0 if only else 1)
                if not active:
                    t.turn_off()
                query, status = st.query()
                if only:
                    assert query == 'replayed' and status == [REJECT if active else 0]
                    assert t.receipts == [('B', REJECT, 0, 0) if active else ('B', 0, SIZE, SIZE)]
                else:
                    assert query == 'direct' and not status and not t.receipts
                if active:
                    t.turn_off()
                st.on()
                expected = (None if active else 'B') if only else seed
                assert st.traces[-1][0] == expected
                results.setdefault(name, {}).setdefault(seed, []).append(expected)
                trials += 1
    assert trials == 12 and results['mixed_B'] == results['ordinary']
    return dict(scenarios=trials, matching_properties={k: props[p] for p, k in KEYS.items()},
                loader_power_calls=0, loader_block47=0, mixed_user_calls=75,
                mixed_gain_query_47=0, query_states=['active', 'inactive'], next_valid=results,
                real_boot_properties=None, real_gain_query=None, storage_acceptance=None)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
