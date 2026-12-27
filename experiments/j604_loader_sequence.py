"""J604. Keep one simulated BLM for save, reload, later displays and a new session.

Isolated, version-pinned emulations, joined at selected event boundaries only.
The event order, power completion, user source and host delivery are inputs.
The hypothetical B fixture is never produced by the emulated save. No driver,
device, EAN, filesystem output, changed system state or light measurement.
"""
import json
import struct
import unicorn.arm64_const as reg

from bcal_hibernate_static import boot_image
from factory_bcal import local_record, payload, split_adcl
from j604_bcal_pair import make_pair
from j604_loader_cycle import ERROR, user_layout
from j604_loader_framework import Framework, CheckedLaunch, Images, sites
from j604_loader_last import REJECT, capture
from j604_loader_power import Power, OUT, LIMIT, verify_paths
from j604_loader_reopen import Whole
from j604_loader_save import Save, verify_paths as save_checks
from j604_loader_session import Session, checks
from j604_usercal_order import check_result, load_images


class Retained:
    def __init__(self, ref, seed):
        self.ref = ref
        self.t = ref['new'](seed)
        self.s = Session(ref['d'], ref['role'])
        self.steps = []
        self.receiver = []
        self.runs = []
        self.whole = Whole(ref['d'], ref['raw'], lambda frame: self.t.send('A', framed=frame))
        self.user_flag = False

    def up(self, stage):
        t, s = self.t, self.s
        assert not t.active()
        # Simulate successful host notification and removal when requested.
        if s.cleanup(True, 0):
            assert self.user_flag
            self.user_flag = False
        else:
            assert not self.user_flag
        t.start(False)
        trace = t.static()
        t.check_controls()
        effective = None
        if t.valid:
            assert t.output == t.current and t.zones() == self.ref['zones'][t.current]
            assert len(trace) == 48012 and t.get(OUT+LIMIT, 'I') == 20646
            activation = t.enable()
            assert self.ref['stats'].setdefault(t.current, activation) == activation
            assert len(t.step(0x2D82E4)) == 336 and t.active() and t.mask() == 0
            effective = t.output
        else:
            assert t.get(OUT+LIMIT, 'I') == 13860
        self.steps.append((stage, effective))

    def save_and_restore(self, *, deliver=True):
        t, s = self.t, self.s
        before = t.output
        assert t.active() and t.valid and not self.user_flag
        assert s.request(1)
        save = Save(self.ref['v'], self.ref['ordinary'])
        assert save.play() == 0
        assert save.events == ([('power', 0), ('block', 99), ('block', 100), ('block', 5)]
                               + [('block', 3)]*72 + [('power', 1), ('storage_boundary', 113284),
                                                       ('request21', 2)])
        # Consume the emulated application events serially. Non-BCAL block
        # effects, actual storage and external service behavior are not modeled.
        for event in save.events:
            if event == ('power', 0):
                t.turn_off()
            elif event == ('power', 1):
                self.up('save')
                assert self.steps[-1] == ('save', before)
            elif event == ('request21', 2) and deliver:
                assert s.request(2)
        assert s.state_value() == (3 if deliver else 2)
        self.user_flag = s.restore()
        assert self.user_flag and s.state_value() == 1
        assert not s.restore()  # a second serialized preset update

    def again(self, whole=None):
        self.t.turn_off()
        if whole:
            status = self.whole.event(whole)
            assert status == 'accepted'
            self.receiver.append(('whole', 'A', status))
        self.up('later_'+(whole or 'plain'))

    def scan(self, source, off, late_property=False):
        assert off in ('before_A', 'after_A', 'after_all')
        r = Run(self, source, off, late_property)
        events = r.run()
        assert r.observed == [r.initial_flag] and not self.user_flag
        assert [n for kind, n, *_ in events if kind == 'power'] == ([0, 1] if r.initial_flag else [])
        assert [(s, 'success' if status == 0 else 'failure') for s, _, status in r.bcal] == r.results
        if source == 'hypothetical_B':
            assert events[-3:] == [('block', 4, 47, 288), ('power', 1), ('normal', 1)]
        self.runs.append(dict(user_cal=r.initial_flag, input_case=source, source_results=r.results))
        return r.results


class Run(CheckedLaunch):
    def __init__(self, state, source, off, late_property):
        r = state.ref
        self.state, self.off, self.late = state, off, late_property
        self.initial_flag = state.user_flag
        raw = None if source == 'factory_missing' else r['raw']
        fixture = {'ordinary': r['ordinary'], 'factory_missing': r['ordinary'],
                   'hypothetical_B': r['pair']['B']}[source]
        super().__init__(r['code'], raw, fixture, Framework(r['v'], analytics=0), (),
                         reload=self.initial_flag)

    def response(self, source, key):
        if key != 47:
            return 0

        def reply(header):
            t = self.state.t
            size, addr, n = struct.unpack_from('<IQI', header, 0x10C)
            assert len(header) == 288 and (size, n) == (32768, 2016)
            attachment = bytes(self.u.mem_read(addr, size))
            label, = [k for k, raw in self.state.ref['pair'].items() if attachment[:24192] == raw[255:-1]]
            assert (source, label) in ((2, 'A'), (4, 'B'))
            rc = t.send(label, framed=(header, attachment))
            assert rc in (0, REJECT)
            self.state.receiver.append(('host', label, 'rejected' if rc else 'accepted'))
            return ERROR if rc else 0

        return reply

    def stub(self, u, pc, size, data):
        key = u.reg_read(reg.UC_ARM64_REG_X1)
        t = self.state.t
        super().stub(u, pc, size, data)
        if pc == 0x35E30 and key == 0 and self.off == 'before_A':
            t.turn_off()
        if pc == 0x35E40 and key == 47 and self.off == 'after_A' and len(self.bcal) == 1:
            t.turn_off()
        if pc == 0x35E30 and key == 1:
            if self.off == 'after_all':
                t.turn_off()
            assert not t.active()
            if self.late:
                status = self.state.whole.event('property')
                assert status == 'accepted'
                self.state.receiver.append(('whole', 'A', status))
            self.state.up('reload')


def audit():
    code, d = load_images()
    host, v = boot_image(), Images()
    sites(v)
    save_checks(v)
    verify_paths(d)
    assert hex(REJECT) in check_result(code, d)
    factory, flags = local_record(extra_flags=('ACSSSupported', 'ALSSSupported',
                                               'enableLAC', 'enableBLMSloper'))
    assert flags['ACSSSupported'] is False and flags['ALSSSupported'] is True
    assert flags['enableLAC'] and flags['enableBLMSloper'] and flags['IOMFBSupports2DBL']
    raw = payload(factory)
    pair, ref = dict(zip('AB', make_pair())), capture(raw)
    assert pair['A'][12:] == raw[12:24448]

    def new(seed):
        return Power(d, host, pair, ref, seed, (1, 1, 1))

    inputs = dict(v=v, code=code, raw=raw, pair=pair, ordinary=user_layout(split_adcl(raw)),
                  d=d, role=checks(d), new=new, stats={}, zones={k: new(k).zones() for k in pair})
    assert inputs['zones']['A'] != inputs['zones']['B']
    rows = {}
    for name, source, off, expected in [
        ('typical', 'ordinary', 'before_A', 'A'),
        ('still_active', 'ordinary', 'after_A', None),
        ('unavailable_factory', 'factory_missing', 'before_A', 'B'),
        ('early_cleanup', 'ordinary', 'before_A', 'B'),
        ('B_after_A', 'hypothetical_B', 'before_A', 'B'),
        ('B_after_rejection', 'hypothetical_B', 'after_A', 'B'),
        ('both_rejected', 'hypothetical_B', 'after_all', None),
        ('independent_A_before_pack', 'hypothetical_B', 'before_A', 'A'),
        ('independent_A_next_wake', 'hypothetical_B', 'before_A', 'B'),
        ('independent_A_while_active', 'hypothetical_B', 'before_A', 'B'),
        ('second_full_session', 'hypothetical_B', 'before_A', 'B'),
    ]:
        for delivered in (False, True):
            seed = 'A' if source == 'hypothetical_B' else 'B'
            c = Retained(inputs, seed)
            c.save_and_restore(deliver=delivered)
            if name == 'early_cleanup':
                c.again()
                assert not c.user_flag
            result = c.scan(source, off, name == 'independent_A_before_pack')
            assert c.steps[-1][1] == expected
            if name in ('early_cleanup', 'unavailable_factory'):
                assert not result and not c.receiver
            else:
                assert result[0] == (2, 'success' if off == 'before_A' else 'failure')
                assert len(result) == (2 if source == 'hypothetical_B' else 1)
                if len(result) == 2:
                    assert result[-1] == (4, 'failure' if off == 'after_all' else 'success')
            if expected:
                for _ in range(2):
                    c.again()
                    assert c.steps[-1] == ('later_plain', expected)
                if name == 'independent_A_next_wake':
                    c.again('property')
                    assert c.steps[-1][1] == 'A'
                if name == 'independent_A_while_active':
                    status = c.whole.event('property')
                    assert status == 'rejected' and not c.t.valid and c.t.active()
                    c.receiver.append(('whole', 'A', status))
                    c.again()
                    assert c.steps[-1][1] is None
                if name == 'second_full_session':
                    c.save_and_restore(deliver=delivered)
                    assert c.steps[-1] == ('save', 'B')
                    assert c.scan('ordinary', 'before_A') == [(2, 'success')]
                    assert c.steps[-1] == ('reload', 'A')
            assert len(c.runs) == (2 if name == 'second_full_session' else 1)
            assert c.runs[0]['user_cal'] == (name != 'early_cleanup')
            row = dict(initial=seed, loader_runs=c.runs, receipts=c.receiver, packed=c.steps)
            assert rows.setdefault(name, row) == row
    assert inputs['stats']['A'] != inputs['stats']['B']
    return dict(offline=True, live_io=0, same_blm_assumed=True, normal_save_produces_B=False,
                states_before_restore=[2, 3], dynamic_light_output=None, scenarios=rows)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
