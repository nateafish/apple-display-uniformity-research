"""J604 26D5036l. Loader-controlled off -> full source list -> on.

Pass both API targets into the simulated AP power path, starting its worker
at a chosen boundary. The host APIs, file services, successful calls to other
modules, queue scheduling and transport are models. This never starts the
loader, connects to a display, or writes calibration to the system.
"""
import json
import struct

import unicorn as uc
from unicorn.arm64_const import UC_ARM64_REG_X0, UC_ARM64_REG_X1

from j604_first_repeat import (AP_REPLY, AP_SOFT, AP_WORK, SOFT, T1, THREAD, receive,
                               schedule, worker)
from j604_stopped_hard import hardware, power, reply
from j604_stopped_pack import (Children, Lab, LIMIT, OUT, P, REJECT, SIZE, Timed, USER, WORD,
                               check, expected_blocks, output_key, pack, ready, restart, start, stop)
from j604_ucal_neutral import CHIP, PROFILE, Color
from j604_ucal_panel import Dispatch
from j604_ucal_prc import Combined, PRC

ORDER = ('before_A', 'after_A', 'after_99', 'after_100', 'after_user_47', 'at_on')


class Cycle(Combined):
    def __init__(self, lab, raw, pipe, gain, after):
        m = pipe.m
        selected = after != 'normal_launch'
        Dispatch.__init__(self, lab, raw, m, 'worker', reload=selected)
        self.prc = PRC(lab.d, m)
        self.pipe, self.gain, self.after = pipe, gain, after
        self.cache = True
        self.timeline = []
        self.output = self.stats = None
        self.stopped = False
        for page in (0x26C000, 0x37F000, 0x25F000):
            if not any(a <= page <= b for a, b, _ in m.cpu.mem_regions()):
                m.cpu.mem_map(page, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
                m.cpu.mem_write(page, lab.d[page:page+4096])
        m.cpu.mem_map(CHIP, 0x5000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        assert not m.get(P+0xC8) and m.get(P+0x1C8) == USER
        m.put(P+0xC8, PROFILE)
        m.put(P+0x2CC, 1, 'B')

    def take(self, point):
        m = self.panel
        if self.after == point:
            assert not self.stopped and m.get(AP_WORK, 'I') == 1 and m.active()
            stop(self.pipe, self.gain, queued=True)
            assert not m.active() and not m.get(AP_REPLY, 'I')
            self.timeline.append('off_reply')
            self.stopped = True

    def light(self):
        m = self.panel
        pending = self.after == 'at_on'
        assert self.stopped != pending and m.get(AP_WORK, 'I') == pending
        assert not m.get(AP_SOFT, 'I') and m.get(SOFT, 'I') == pending
        m.put(THREAD, T1)
        schedule(m, 1, int(pending), retain=True,
                 on_wait=(lambda: self.take('at_on')) if pending else None)
        assert self.stopped and not m.get(AP_REPLY, 'I') and not m.active()
        self.timeline.append('on_queued')
        if not m.valid:
            before = m.zones()
            start(self.pipe, self.gain, queued=True)
            pack(m, self.gain)
            assert m.zones() == before and not m.active()
            self.timeline.append('fallback')
            return
        self.stats = restart(self.pipe, self.gain, queued=True)
        self.output = output_key(self.lab, m)
        assert m.get(AP_REPLY, 'I') == 1 and m.active()
        self.timeline.append('on_reply')

    def stub(self, u, pc, size, data):
        key = u.reg_read(UC_ARM64_REG_X1)
        super().stub(u, pc, size, data)
        m = self.panel
        if pc == 0x35E30 and key == 0:
            already = self.after == 'already_off'
            assert not self.down_error and m.active() != already
            assert m.get(SOFT, 'I') == m.get(AP_SOFT, 'I') == int(not already)
            m.put(THREAD, T1)
            schedule(m, 0, int(not already), retain=True)
            assert m.active() != already and m.get(SOFT, 'I') == int(not already)
            self.timeline.append('off_queued')
            if already:
                before = power(m)
                payload = worker(m, 0)
                saved = m.cpu.context_save(), m.reg(4)
                assert receive(m, payload, 0, 0, self.gain) == 'unchanged'
                reply(m, saved, 0)
                assert power(m) == before
                self.timeline.append('still_off')
                self.stopped = True
            self.take('before_A')
        if pc != 0x35E40 or key not in (47, 99, 100):
            return
        source = self.get(0x48050, 4)
        if key == 47:
            self.timeline.append('factory_47' if source == 2 else 'user_47')
            self.take('after_A' if source == 2 else 'after_user_47')
        else:
            assert source == 4 and not self.fw.extra and not u.reg_read(UC_ARM64_REG_X0)
            if key == 99:
                m.cpu.mem_write(CHIP, self.fw.header)
                Color.matrix(self, self.fw.header)
            else:
                self.gain.write(self.fw.header)
            self.timeline.append('user_'+str(key))
            self.take('after_'+str(key))


def trial(lab, record, key, point, stats, cached):
    pipe, gain = ready(lab)
    m = pipe.m
    if cached:
        gain.write(struct.pack('<f', 1))
    if point == 'already_off':
        stop(pipe, gain)
        for state in (0, 1):
            hardware(m, gain, state)
        assert power(m) == (1, 0, 0, 0, 0, 0, 0, 0)
    assert m.get(USER+0x1C, 'f') == int(cached)
    cycle = Cycle(lab, record, pipe, gain, point)
    events = cycle.run()
    selected = point != 'normal_launch'
    assert cycle.observed == [selected]
    assert cycle.selections == [(s, int(selected)) for s in (2, 3, 3, 3, 4)]
    assert cycle.verified() == expected_blocks(key, False, selected)
    assert len(cycle.slot) == (139264 if key else 114688)
    assert len(cycle.prc.calls) == 146 and len(cycle.prc.live) == 72
    assert m.get(USER+0x1C, 'f') == 1
    assert [e for e in cycle.fw.calls if e[0] in ('block', 'power')] == [
        e[:1]+e[2:] if e[0] == 'block' else e for e in events if e[0] in ('block', 'power')]
    submissions = [e[1:3] for e in events if e[0] == 'block']
    sites = [i+1 for i, (_, n) in enumerate(submissions) if n == 47]
    if selected:
        assert events[:2] == [('normal', 0), ('power', 0)]
        assert events[-2:] == [('power', 1), ('normal', 1)]
        assert len(submissions) == (173 if key else 172)
        assert sites == ([1, 100] if key else [1])
        assert cycle.frames[0][1:] == lab.reference
        first = point in ('before_A', 'already_off')
        last = point not in ('after_user_47', 'at_on')
        accepted = [(2, 'A', first)] + ([(4, key, last)] if key else [])
        expected = key if key and last else 'A' if first else None
        assert cycle.stopped and cycle.output == expected
        assert m.valid == (expected is not None)
        assert cycle.timeline.count('off_queued') == cycle.timeline.count('on_queued') == 1
        assert cycle.timeline[-1] == ('on_reply' if expected else 'fallback')
        if expected:
            assert stats.setdefault(expected, cycle.stats) == cycle.stats
            assert m.get(OUT+WORD, 'I') == 0x11107C and m.get(OUT+LIMIT, 'I') == 20646
            assert m.zones() == lab.zones[expected]
        else:
            assert m.zones() == lab.zones['A'] and m.get(OUT+LIMIT, 'I') == 13860
            assert m.get(OUT+WORD, 'I') == 0x111040 and not m.active()
    else:
        accepted = []
        assert len(submissions) == 169 and not sites and not cycle.frames
        assert cycle.timeline == ['user_99', 'user_100']
        assert not any(e[0] == 'power' for e in events)
        assert m.current == 'A' and m.valid and m.active() and not m.mask()
    assert cycle.results == [(src, 'success' if ok else 'failure') for src, _, ok in accepted]
    assert m.receipts == [(k, 0 if ok else REJECT, SIZE if ok else 0, SIZE if ok else 0)
                          for _, k, ok in accepted]
    if m.valid:
        # A gain query after the loader used the same gain object.
        later = Timed(lab, gain, pipe, 'stable')
        assert later.query(record, padded=True) == 'direct' and not later.seen and not later.reads
    return dict(record=key or 'ordinary', cached=cached, off_worker=point,
                count=len(submissions), indices47=sites,
                results=[label for src, label in cycle.results], repacked=cycle.output,
                valid=m.valid, order=cycle.timeline)


def audit():
    lab = Lab()
    check(lab)
    records = Children(lab.cases).records()
    results = []
    stats = {}
    for key, raw in records.items():
        for point in ('normal_launch', 'already_off', *ORDER):
            if key is None and point == 'after_user_47':
                continue
            row = trial(lab, raw, key, point, stats, False)
            cached = trial(lab, raw, key, point, stats, True)
            assert cached == dict(row, cached=True)
            results.extend((row, cached))
    assert len(results) == 46
    assert sum(x != y for x, y in zip(stats['A'], stats['B'], strict=True)) == 2
    return dict(trials=len(results), user_47_position=100, results=results,
                actual_launch_while_stopped=None, measured_local_dimming=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
