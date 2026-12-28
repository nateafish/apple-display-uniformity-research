"""J604 26D5036l. Move the simulated power worker across the loader's calls.

Private CPU and memory emulation only. Reads the same local files and
registry metadata as j604_stopped_loader. Never runs a service or performs
device I/O. The cut is a schedule assumption, not a sample of real timing.
"""
import argparse
from collections import Counter
import gc
import json

from unicorn.arm64_const import UC_ARM64_REG_X1

from j604_loader_launch import user_sources
from j604_stopped_loader import (Children, Cycle, Lab, LIMIT, OUT, REJECT, SIZE,
                                 WORD, check, output_key, ready, restart, stop)


class Boundary(Cycle):
    """Complete queued power-off after exactly n complete SetBlock calls."""

    def __init__(self, lab, record, pipe, gain, n):
        super().__init__(lab, record, pipe, gain, 'chosen_cut')
        self.cut = n
        self.blocks = []
        self.applied_at = None

    def take(self, point):
        # This entry is reached after queuing off, before processing source 2.
        if point == 'before_A' and self.cut == 0:
            self.finish_off()

    def finish_off(self):
        assert self.applied_at is None
        self.applied_at = len(self.blocks)
        super().take('chosen_cut')

    def stub(self, u, pc, size, data):
        key = u.reg_read(UC_ARM64_REG_X1)
        super().stub(u, pc, size, data)
        if pc == 0x35E40:
            self.blocks.append((self.get(0x48050, 4), key))
            if len(self.blocks) == self.cut:
                self.finish_off()


def follow_up(lab, pipe, gain, action, first_stats):
    # Same simulated object throughout. A repeat A is an isolated receiver
    # control, not a new high-level loader run or a restoration procedure.
    m = pipe.m
    assert m.valid and m.active() and output_key(lab, m) == 'B'
    before = m.zones()
    if action == 'late_A':
        assert m.receive(*lab.reference) == REJECT
        assert not m.valid and m.current == 'B' and m.zones() == before
    stop(pipe, gain)
    if action != 'keep':
        assert m.receive(*lab.reference) == 0
        assert m.valid and m.current == 'A' and m.zones() == before
    more_stats = restart(pipe, gain)
    result = output_key(lab, m)
    changed = sum(x != y for x, y in zip(first_stats, more_stats, strict=True))
    assert m.valid and m.active()
    assert (result, changed) == (('B', 0) if action == 'keep' else ('A', 2))
    return dict(action=action, next_pack=result, stats_changed=changed)


def run(lab, records, key, n, extra=None):
    pipe, gain = ready(lab)
    m = pipe.m
    assert m.current == 'A' and m.valid and m.active()
    c = Boundary(lab, records[key], pipe, gain, n)
    events = c.run()
    assert c.applied_at == n and c.stopped
    assert c.blocks == [e[1:3] for e in events if e[0] == 'block']
    assert [e[1] for e in events if e[0] == 'power'] == [0, 1]
    assert len(c.blocks) == (173 if key else 172)
    assert not any(k in (54, 55) for _, k in c.blocks)
    assert len(c.prc.calls) == 146 and len(c.prc.live) == 72
    indices = [(i, s) for i, (s, k) in enumerate(c.blocks, 1) if k == 47]
    assert indices == ([(1, 2), (100, 4)] if key else [(1, 2)])
    assert c.blocks[97:99] == [(4, 99), (4, 100)]
    receipts = []
    for (i, source), (label, status, read, copied), (src, reply) in zip(
            indices, m.receipts, c.results, strict=True):
        assert label == ('A' if source == 2 else key) and source == src
        assert status == (0 if n < i else REJECT)
        assert (read, copied) == ((SIZE, SIZE) if status == 0 else (0, 0))
        assert reply == ('success' if status == 0 else 'failure')
        receipts.append(reply)
    expected = (key or 'A') if n < indices[-1][0] else None
    assert c.output == expected and m.valid == (expected is not None)
    assert m.current == (expected or 'A')
    assert m.zones() == lab.zones[expected or 'A']
    controls = (m.get(OUT+WORD, 'I'), m.get(OUT+LIMIT, 'I'))
    assert controls == ((0x11107C, 20646) if expected else (0x111040, 13860))
    if expected:
        assert m.active() and output_key(lab, m) == expected
    else:
        assert not m.active() and c.timeline[-1] == 'fallback'
    item = dict(record=key or 'ordinary', after=n, replies=receipts,
                valid=m.valid, repacked=c.output, limit=controls[1])
    if extra:
        item['follow_up'] = follow_up(lab, pipe, gain, extra, c.stats)
    return item


def jobs():
    # All 174 boundaries in the mixed B sequence. Controls around both 47s.
    for n in range(174):
        yield 'B', n, {0: 'keep', 1: 'restore_A', 99: 'late_A'}.get(n)
    for key, cuts in [('A', (0, 1, 99, 100, 173)), (None, (0, 1, 99, 172))]:
        for cut in cuts:
            yield key, cut, None


def log_contrasts(groups):
    """Project emulated calls onto retained source markers, not real log data."""
    def classify(replies, drop_user=False):
        first, *last = replies
        marks = ['primary', 'down', 'factory', 'bcal_'+first, 'system', 'user']
        if not drop_user:
            marks.extend('bcal_'+result for result in last)
        marks.extend(('up', 'secondary_missing'))
        return user_sources([(i, None, k) for i, k in enumerate(marks)])

    by_record = {(g['record'], tuple(g['replies'])): g['repacked'] for g in groups}
    assert len(by_record) == 8
    patterns = {tuple(classify(r)['markers']) for _, r in by_record}
    assert len(patterns) == 5
    contrasts = []
    for first in ('success', 'failure'):
        pair = (first, 'success')
        assert by_record['A', pair] == 'A' and by_record['B', pair] == 'B'
        assert classify(pair)['last_logged_bcal'] == dict(source='user', result='success')
        retained = classify(pair, drop_user=True)
        assert retained == classify((first,))
        contrasts.append(dict(factory_reply=first, ordinary_output=by_record['ordinary', (first,)],
                              mixed_B_output=by_record['B', pair],
                              last_visible_if_user_reply_missing=retained['last_logged_bcal']))
    return dict(synthetic_only=True, distinct_marker_sequences=len(patterns),
                when_user_success_missing=contrasts)


def summarize(rows):
    assert Counter((r['record'], r['after']) for r in rows) == Counter(
        (k or 'ordinary', n) for k, n, _ in jobs())
    bins = Counter((r['record'], tuple(r['replies']), r['repacked']) for r in rows)
    assert len(bins) == 8
    groups = [dict(record=k, replies=replies, repacked=out, count=count)
              for (k, replies, out), count in bins.items()]
    return dict(version='26D5036l', total=len(rows), groups=groups,
                log_contrasts=log_contrasts(groups),
                follow_up=[dict(after=r['after'], **r['follow_up'])
                           for r in rows if 'follow_up' in r],
                actual_schedule=None, panel_readback=None, optical_measurement=None)


def main():
    if not __debug__:
        raise SystemExit('Assertions required')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--part', type=int, default=0)
    parser.add_argument('--parts', type=int, default=1)
    args = parser.parse_args()
    if not 0 <= args.part < args.parts <= len(list(jobs())):
        parser.error('require 0 <= part < parts <= 183')
    lab = Lab()
    check(lab)
    records = Children(lab.cases).records()
    rows = []
    for key, n, extra in list(jobs())[args.part::args.parts]:
        row = run(lab, records, key, n, extra)
        rows.append(row)
        if args.parts > 1:
            print(json.dumps(row), flush=True)
        gc.collect()
    if args.parts == 1:
        print(json.dumps(summarize(rows), indent=2))


if __name__ == '__main__':
    main()
