"""Reference-only J604 26D5036l WindowServer display cycles.

Take the earlier NDJSON exports plus the second WindowServer capture. No
live access, raw message output, aliases across boots or state inference
from the absence of DCP messages. This is an exact reference regression.
"""
from collections import Counter, defaultdict
import json
import sys

from j604_stopped_cycle import images, ms_per_tick, read_log, tag

POWER = ('set0', 'off', 'set1', 'request', 'on')
CAL = ('preset', 'alloc', 'read_error', 'command_error', 'scale_failure')


def collect(rows, ids):
    groups = defaultdict(set)
    for r in rows:
        boot, pid, tid, t = (r.get(k) for k in ('bootUUID', 'processID', 'threadID', 'machTimestamp'))
        if not boot or not all(type(i) is int and i > 0 for i in (pid, tid, t)):
            continue
        if not (r.get('processImagePath') or '').endswith('/WindowServer'):
            continue
        k = tag(r, ids)
        if k in POWER or k in CAL:
            groups[boot.lower(), pid, tid].add((t, k))
    return groups


def analyze(group, scale):
    events = sorted(set(group))
    start = min(t for t, k in events if k == 'set0')
    power = [(t, k) for t, k in events if t >= start and k in POWER]
    count, remainder = divmod(len(power), len(POWER))
    assert count and not remainder and [k for _, k in power] == list(POWER)*count
    assert len({t for t, _ in power}) == len(power)
    result = []
    for i in range(0, len(power), len(POWER)):
        begin, _, set1, _, on = (t for t, _ in power[i:i+len(POWER)])
        next_off = power[i+len(POWER)][0] if i+len(POWER) < len(power) else None
        between = Counter(k for t, k in events if begin <= t <= on and k in CAL)
        later = [(k, t-on) for t, k in events if k in CAL
                 and t > on and (next_off is None or t < next_off) and (t-on)*scale <= 500]
        result.append(dict(before_or_at_on=dict(between), set1_to_on=round((on-set1)*scale, 3),
                           next_500ms=later))
    return result


def audit(paths):
    scale, ids = ms_per_tick(), images()
    rows = list(read_log(paths))
    groups = collect(rows, ids)
    key, = [k for k, seq in groups.items() if any(name == 'set0' for _, name in seq)]
    seq = groups[key]
    # Check the entire boot for these WindowServer events, not just the
    # selected thread. Exclude the two earlier startup sequences.
    start = min(t for t, k in seq if k == 'set0')
    assert not any(t >= start for other, events in groups.items() if other != key
                   and other[0] == key[0] for t, k in events)
    assert collect(reversed(rows+rows), ids) == groups
    result = analyze(seq, scale)
    assert len(result) == 13 and not any(r['before_or_at_on'] for r in result)
    assert sum(bool(r['next_500ms']) for r in result) == 1
    last = result[-1]['next_500ms']
    assert [k for k, _ in last] == list(CAL)
    assert [t for _, t in last] == sorted(set(t for _, t in last))
    splits = [[r['set1_to_on'] for r in result if a <= r['set1_to_on'] < b]
              for a, b in ((0, 1), (60, 70))]
    assert list(map(len, splits)) == [5, 8]
    end = max(t for t, k in seq if k == 'on')
    for t in (start, end, end-1):
        trial = analyze(seq | {(t, 'alloc')}, scale)
        assert sum(r['before_or_at_on'].get('alloc', 0) for r in trial) == 1
    for broken in (seq-{(end, 'on')}, seq | {(end-1, 'on')}):
        try:
            analyze(broken, scale)
        except AssertionError:
            continue
        raise AssertionError('incomplete or duplicated transition accepted')
    return dict(complete_host_pairs=len(result), observed_calibration_during=0,
                request_to_on_ms=[(len(s), min(s), max(s)) for s in splits],
                last_after_on_ms={k: round(t*scale, 4) for k, t in last},
                optical_local_dimming=None, activity_at_query=None)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) < 2:
        raise SystemExit('Supply the reference logs with assertions enabled')
    print(json.dumps(audit(sys.argv[1:]), indent=2))
