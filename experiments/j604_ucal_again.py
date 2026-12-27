"""Following a successful J604 UCAL v5 B submission in synthetic memory.

The arrival of a separate factory read, choice of static pass and additional
off/on cycles are test inputs. None of these schedules observes real wakes.
"""
import json
import sys

from j604_bcal_gate_outcomes import REJECT
from j604_loader_power import OUT, LIMIT
from j604_loader_reopen import Whole
from j604_ucal_panel import Dispatch, Lab, SIZE, expected_blocks
from j604_ucal_prc import Combined, paths


def baseline(lab):
    t = lab.new('A')
    r = Combined(lab, lab.cases.case('B'), t, 'before_factory')
    r.run()
    assert r.verified() == expected_blocks('B', False, True)
    assert t.receipts == [(k, 0, SIZE, SIZE) for k in 'AB']
    original = r.traces[0]
    assert original[0] == 'B' and t.active()
    for _ in range(3):
        t.turn_off()
        r.light()
        assert r.traces[-1] == original and t.zones() == lab.zones['B']
        assert len(t.receipts) == 2 and t.valid and t.active()
        r.prc.check_nodes()
    return original


class Schedule(Dispatch):
    def __init__(self, lab, event):
        super().__init__(lab, lab.cases.case('B'), lab.new('A'), 'before_factory')
        self.event = event
        self.other = Whole(lab.d, lab.cases.factory, lambda f: self.panel.receive(*f))

    def extra(self, kind):
        return self.other.event(kind)

    def light(self):
        t = self.panel
        assert not t.active() and t.current == 'B' and t.valid
        assert t.receipts[-1] == ('B', 0, SIZE, SIZE)
        if self.event == 'defer':
            t.start(True)
            assert not t.static() and t.mask() == 0x1FB and t.pending()
            assert t.zones() == self.lab.zones['A']
            t.check_controls()
            stats, swap = t.enable(), t.step(0x2D82E4)
            assert t.mask() == 0x10B and t.zones() == self.lab.zones['A']
            assert t.output == 'A' and t.current == 'B' and t.active()
            self.traces.append(('A', [], stats, swap))
            # Explicit additional static pass, not a side effect of swap.
            trace = t.static()
            assert len(trace) == 47678 and t.mask() == 0 and not t.pending()
            assert t.output == 'B' and t.zones() == self.lab.zones['B']
            t.check_controls()
            return
        if self.event in ('property', 'resource'):
            assert self.extra(self.event) == 'accepted'
            assert t.receipts[-1] == ('A', 0, SIZE, SIZE)
        super().light()


def audit():
    lab = Lab()
    paths(lab.d)
    original = baseline(lab)
    for kind in ('defer', 'property', 'resource', 'active', 'off_again'):
        r = Schedule(lab, kind)
        r.run()
        t = r.panel
        assert r.verified() == expected_blocks('B', False, True)
        assert r.results == [(2, 'success'), (4, 'success')]
        assert t.receipts[:2] == [(k, 0, SIZE, SIZE) for k in 'AB']
        if kind == 'defer':
            assert r.traces[0][2] == original[2] and len(t.receipts) == 2
        elif kind in ('property', 'resource'):
            assert r.traces[0][0] == 'A' and t.zones() == lab.zones['A']
            assert t.active() and t.valid and len(t.receipts) == 3
        else:
            assert r.traces[0] == original
            if kind == 'active':
                assert r.extra('property') == 'rejected'
                assert t.receipts[-1] == ('A', REJECT, 0, 0)
                assert not t.valid and t.current == 'B' and t.active()
                t.turn_off()
                Dispatch.light(r)
                assert r.traces[-1][0] is None and t.get(OUT+LIMIT, 'I') == 13860
                assert t.zones() == lab.zones['B'] and not t.valid
            else:
                t.turn_off()
                assert r.extra('property') == 'accepted'
                Dispatch.light(r)
                assert r.traces[-1][0] == 'A' and t.zones() == lab.zones['A']
    return dict(scenarios=6, same_blm_no_sender='BBBB',
                deferred=dict(work='B', first_packed='A', stats_match='B', explicit_static='B'),
                before_pack=dict(property_event='A', resource_event='A'),
                after_pack_active=dict(extra_A='rejected', valid=False, next_scale=13860),
                after_pack_off=dict(extra_A='accepted', next_packed='A'),
                imposed_extra_reads=True, live_read_events=None, cold_restart=None)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
