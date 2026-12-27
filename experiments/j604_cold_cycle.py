"""26D5036l J604: early gain, ordinary boot loader, late gain, next configuration.

Only the order comes from logs. Records, initial tables and backlight state are
assumed. Service replies and non-47/100 submissions are modeled. The ordinary
loader never triggers a display power transition in these tests. No live I/O,
user calibration creation, property change or storage operation.
"""
from itertools import product
import json
import struct
import sys

from j604_bcal_gate_outcomes import REJECT
from j604_cold_rtp import audit as relay
from j604_loader_power import LIMIT, OUT, CTRL
from j604_loader_service import ACTIVE, ALL, CUSTOM, KEYS, NORMAL, USER, Properties, match, services
from j604_ucal_cycle import State
from j604_ucal_default import Normal
from j604_ucal_grid import grid
from j604_ucal_neutral import Children
from j604_ucal_panel import Lab, SIZE, expected_blocks
from j604_ucal_restore import Restore, checks
from j604_ucal_v5 import MIXED

CONDITIONS = ('read_active', 'read_stopped', 'no_early_body', 'nonzero_gain')


def early(st, key, condition):
    assert st.gain.read() == 0 and st.panel.active() and st.panel.valid
    if condition == 'nonzero_gain':
        st.gain.write(struct.pack('<f', 1))
    if condition == 'read_stopped':
        # Independent counterfactual, not an effect of the APT callback.
        st.panel.turn_off()
    raw = None if condition == 'no_early_body' else st.record
    first = Restore(st.lab, st.gain, st.panel)
    route = first.query(raw, padded=True)
    if condition == 'nonzero_gain':
        assert route == 'direct' and not first.reads
    elif condition == 'no_early_body':
        assert route == 'absent' and first.reads == ['size', 'closed']
    else:
        assert route == 'replayed' and first.aggregate == [1] and st.gain.read() == 1
        assert first.reads == ['size', 'allocated', 'body', 'closed']
        assert first.events == [('block', k) for k in expected_blocks(key, False, True)]
        if key:
            assert (len(raw), len(first.data)) == (MIXED, 139264)
            assert first.frames[0][1][:SIZE] == st.lab.cases.pair[key][255:-1]
            active = condition == 'read_active'
            assert first.seen == [REJECT if active else 0]
            n = 0 if active else SIZE
            assert st.panel.receipts == [(key, first.seen[0], n, n)]
            assert first.per_block == [1]*74+[int(not active)]
            assert st.panel.valid == (not active)
        else:
            assert not first.seen and first.per_block == [1]*74
    if route != 'replayed' or not key:
        assert not st.panel.receipts and st.panel.valid
    if not st.panel.active():
        st.on()
        assert st.traces[-1][0] == (key or st.panel.current)
    if key and condition == 'read_stopped':
        assert st.traces[-1][0] == key
    return route


def ordinary(st, key, props):
    t = st.panel
    prior = (t.valid, t.current, t.output, list(t.receipts), t.zones())
    r = Normal(st, props)
    assert r.play() == ([], [], None)
    assert not r.samples and r.verified() == expected_blocks(key, False, False)
    assert r.closed == ((MIXED, 1544) if key else (113284, 1404))
    assert [v for k, v, _ in r.reads if k == USER] == [None]
    assert [v for k, v, _ in r.reads if k == ALL] == [False]*3
    assert [e for e in r.events if e[0] in ('normal', 'power')] == [('normal', 0), ('normal', 1)]
    assert not [e for e in r.events if e[:1] == ('block',) and e[2] == 47]
    assert st.gain.read() == 1 and st.query() == ('direct', [])
    assert prior == (t.valid, t.current, t.output, t.receipts, t.zones())


def cycle(lab, control, props, seed, key, record, condition):
    st = State(lab, control, seed)
    t = st.panel
    assert t.current == t.output == seed
    st.record = record
    early(st, key, condition)
    ordinary(st, key, props)
    want = seed
    if key and condition == 'read_stopped':
        want = key
    if key and condition == 'read_active':
        want = None
        assert t.current == t.output == seed and not t.valid
    assert t.active()
    # Extra simulated power cycle, never inferred from WindowServer session 2.
    t.turn_off()
    st.on()
    actual, trace, _, swap = st.traces[-1]
    assert actual == want and t.valid == bool(actual)
    if actual is None:
        assert t.get(OUT+LIMIT, 'I') == 13860 and swap is None
        assert len(trace) == 21639 and t.zones() == lab.zones[seed]
    else:
        assert t.get(OUT+LIMIT, 'I') == 20646 and len(swap) == 336
        assert len(trace) == 48012 and t.zones() == lab.zones[actual]
    return actual, st


def empty(lab, control, props, seed):
    st = State(lab, control, seed)
    assert st.query() == ('absent', [])
    r = Properties(lab.code, lab.cases.factory, props)
    assert r.play() == ([], [], None) and not r.samples
    assert st.query() == ('absent', []) and st.gain.read() == 0
    assert not st.panel.receipts and st.panel.valid
    st.panel.turn_off()
    st.on()
    assert st.traces[-1][0] == seed
    return seed


def delayed(lab, control, props, records, seed, key, late, expected_stats):
    """Receiving a table while stopped and packing it for output are distinct."""
    st = State(lab, control, seed)
    t = st.panel
    st.record = records[key]
    t.turn_off()
    if late:
        t.start(False)
        assert len(t.static()) == 48012 and t.output == seed
    assert st.query() == ('replayed', [0]) and t.valid and t.current == key
    if not late:
        t.start(True)
        assert not t.static()
    assert t.output == seed and t.zones() == lab.zones[seed]
    assert t.enable() == expected_stats
    t.step(0x2D82E4)
    assert t.mask() == (2 if late else 0x10B) and t.active()
    ordinary(st, key, props)
    assert t.current == key and t.output == seed and t.zones() == lab.zones[seed]
    # Only this additional, explicitly scheduled pass packs the pending data.
    assert t.static() and not t.mask() and t.output == key and t.zones() == lab.zones[key]
    t.check_controls()
    return [seed, key, t.output]


def audit():
    all_records = relay()['did_boot_with_no_later_override']
    lab = Lab()
    selected = match(lab.v, services())
    assert selected['panel_match'] and selected['IOMFBSupports2DBL'] is True
    props = {k: selected[name] for k, name in KEYS.items()}
    assert props == {ALL: all_records, USER: None, CUSTOM: None, NORMAL: True, ACTIVE: True}
    control, records = checks(lab.d), Children(lab.cases).records()
    outcomes, successful, grids, controls = {}, {}, {}, {}
    trials = 0
    for seed in 'AB':
        outcomes[seed] = {'no_record': empty(lab, control, props, seed)}
        trials += 1
        for key, condition in product((None, 'A', 'B'), CONDITIONS):
            name = 'mixed_'+key if key else 'ordinary'
            actual, state = cycle(lab, control, props, seed, key, records[key], condition)
            outcomes[seed].setdefault(name, {})[condition] = actual
            trials += 1
            if seed == 'A' and key and condition == 'read_stopped':
                successful[key] = state.traces[-1]
                controls[key] = state.panel.get(OUT+CTRL, 'I')
                grids[key] = [grid(state.panel, lab, key, (1, 1), reverse) for reverse in (False, True)]
    assert trials == 26
    assert controls['A'] == controls['B']
    _, a, _, swap_a = successful['A']
    _, b, _, swap_b = successful['B']
    assert [p for p, _ in a] == [p for p, _ in b]
    assert sum(x != y for x, y in zip(a, b, strict=True)) == 4032
    assert swap_a == swap_b
    for left, right in zip(grids['A'], grids['B'], strict=True):
        assert left[1] == right[1] == controls['A'] and left[3] == right[3]
        assert sum(x != y for x, y in zip(left[0], right[0], strict=True)) == 4032
    schedules = {seed+key: [delayed(lab, control, props, records, seed, key, late, successful[key][2])
                            for late in (False, True)] for seed, key in ('AB', 'BA')}
    return dict(simulated_orders=trials, next_valid_configuration=outcomes, loader_47=0,
                delayed_first_packed_received_then_packed=schedules,
                power_requests_by_ordinary_loader=0, additional_grid_replays=4, grid_positions=2016,
                stopped_comparison=dict(configuration_writes=48012, changed_words=4032,
                                        controls_equal=True, next_step_writes_equal=336),
                real_boot_first_gain=None, real_early_backlight_state=None, real_record=None,
                physical_dimming=None)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
