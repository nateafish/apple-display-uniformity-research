"""Offline controls for the J604 first-gain report. No live log query."""
import json
import sys

from j604_first_current import (ENABLE, GAIN, ORDER, POWER, collect, describe, images,
                                ms_per_tick, read_log)
from j604_first_history import dcp
from j604_loader_session import RT

UNKNOWN = ('activity_at_gain', 'physical_cold_start', 'bcal_source', 'local_dimming')
ATTACH = 'matched_attach_without_blm_marker'
CALLBACK = 'blm_callback_before_gain'
MISS = 'no_gain_retained'


def controls():
    total = 0

    def check(events, expected, *, paired=False, zero=False):
        nonlocal total
        r = describe(events, 0.01)
        assert r['pattern'] == expected and all(r[key] is None for key in UNKNOWN)
        assert r.get('paired_command_error') == ('0xe00002f0' if paired else None)
        assert (r.get('loader_zero_relative_ms') is not None) == zero
        assert (r.get('stage1_relative_ms') is not None) == (expected == CALLBACK)
        total += 1
        return r

    start = [(10*i, k, 0, 1) for i, k in enumerate(ORDER, 1)]
    query = [(200, 'gain_object', 0, 1)]
    base = start+query
    for i in range(len(ORDER)):
        partial = base[:i]+base[i+1:]
        result = check(partial, 'incomplete_or_different_attach')
        assert result['missing_or_repeated_attach'] == [ORDER[i]]
        check(base+[(start[i][0]+1, ORDER[i], 0, 1)], 'incomplete_or_different_attach')
        check(partial+[(start[i][0], ORDER[i], 0, 2)], ATTACH)
    check(base+base[::-1], ATTACH)
    check(start, MISS)
    check([(201, 'scale_failure', 3, 4)], MISS)
    check([(9, 'flush', 0, 1)]+base[:1]+base[2:], 'incomplete_or_different_attach')
    check(base+[(155, 'light', 0, 1)], 'power_or_blm_sequence_needs_review')
    phases = [(100+10*i, k, 0, 1) for i, k in enumerate(ENABLE)]
    lights = [(129, 'light', 0, 1), (131, 'light', 0, 1)]
    for light in [[], lights]:
        for ltm in [[], [(171, 'blm_ltm', 0, 1)], [(205, 'blm_ltm', 0, 1)]]:
            r = check(phases+light+ltm+query, CALLBACK)
            assert r['stage1_relative_ms'] == -0.7
    for i in range(len(phases)):
        check(phases[:i]+phases[i+1:]+query, 'power_or_blm_sequence_needs_review')
    for k in sorted(POWER | {'blm_ltm'}):
        for t in (100, 125, 130, 150):
            check(phases+query+[(t, k, 0, 1)], CALLBACK if k == 'blm_ltm' and t == 150
                  else 'power_or_blm_sequence_needs_review')
    host = [(120, 'request', 3, 4), (130, 'on', 3, 4), (198, 'alloc', 3, 4),
            (202, 'command_error', 3, 4), (203, 'scale_failure', 3, 4)]
    loader = [(300, 'source4', 8, 9), (301, 'size_zero', 8, 9), (302, 'loader_error', 8, 9)]
    check(base+host+loader, ATTACH, paired=True, zero=True)
    check(base+host+loader+[(201, 'gain_object', 0, 1)], ATTACH)
    for t, k, pid, tid in host+loader:
        wrong = [item for item in host+loader if item[1] != k]+[(t, k, pid, tid+1)]
        check(base+wrong, ATTACH, paired=t >= 300, zero=t < 300)
    for k in ('alloc', 'scale_failure', 'command_error'):
        check(base+host+loader+[(118, k, 3, 4)], 'earlier_gain_attempt_retained')
    for k in ('gain_object', 'ack', 'timeout', 'on'):
        check(base+host+loader+[(200, k, 0, 2)], 'ambiguous_time')
    check(base+host[:-1]+[(1199, 'scale_failure', 3, 4)], ATTACH)
    check(base+loader[1:], ATTACH)
    check(base+loader[:2]+[(299, 'loader_error', 8, 9)], ATTACH)

    ids = ('loader', 'ca', 'sky', 'ean')
    boot = '01234567-89ab-cdef-0123-456789abcdef'
    record = dict(machTimestamp=200, processID=0, threadID=1, eventMessage=GAIN, bootUUID=boot,
                  processImagePath='/kernel', senderProgramCounter=0x35234, senderImageUUID=RT)
    assert collect([record], ids, 1, boot) == {boot: set(query)}
    assert collect([dict(record, bootUUID=boot.upper())], ids, 1, boot) == {boot: set(query)}
    mutations = [dict(bootUUID='0'*8+boot[8:]), dict(senderProgramCounter=0),
                 dict(senderImageUUID='wrong'), dict(processImagePath='/WindowServer'),
                 dict(eventMessage=GAIN.replace('[DCP:', '[DCP0:')), dict(eventMessage=GAIN+'?'),
                 dict(machTimestamp=90000), dict(machTimestamp=0), dict(threadID=False)]
    mutations.extend({key: []} for key in record)
    for change in mutations:
        assert not collect([dict(record, **change)], ids, 1, boot)
    assert not collect([None, 'bad', [], {}], ids, 1)
    return dict(sequence_checks=total, rejected_rows=len(mutations))


def archived(paths):
    rows = list(read_log(paths))
    ids, scale = images(), ms_per_tick()
    boot_data = collect(rows, ids, scale)
    assert len(boot_data) == 3 and collect(reversed(rows), ids, scale) == boot_data
    assert collect(rows+rows, ids, scale) == boot_data
    follow = collect(rows, ids, scale, limit=None)
    samples, later, wrong = [], [], 0
    for boot, data in boot_data.items():
        result = describe(data, scale)
        assert result['pattern'] == ATTACH and result['paired_command_error'] == '0xe00002f0'
        assert result['observed_counts']['gain_object'] == 2 and not result['missing_or_repeated_attach']
        assert all(result[key] is None for key in UNKNOWN)
        samples.append([result['relative_ms']['lut'], result['host_on_relative_ms'],
                        result['error_relative_ms'], result['earliest_positive_relative_ms'],
                        result['loader_zero_relative_ms']])
        q = min(t for t, k, *_ in data if k == 'gain_object')
        matches = [r for r in rows if (r.get('bootUUID') or '').lower() == boot
                   and r.get('machTimestamp') == q and dcp(r) == GAIN]
        assert matches
        original = matches[0]
        other = next(b for b in boot_data if b != boot)
        retained = data-{e for e in data if e[:2] == (q, 'gain_object')}
        for change in [dict(bootUUID=other), dict(senderProgramCounter=0), dict(senderImageUUID='x'),
                       dict(processImagePath='/WindowServer'), dict(eventMessage=GAIN+'x'),
                       dict(eventMessage=GAIN.replace('[DCP:', '[DCP0:'))]:
            events = retained | collect([dict(original, **change)], ids, scale, boot)[boot]
            candidate = describe(events, scale)
            assert candidate['pattern'] == 'earlier_gain_attempt_retained'
            assert candidate['paired_command_error'] is None
            wrong += 1
        ordered = sorted(follow[boot])
        for tick, k, *_ in ordered:
            if k != 'ack' or tick*scale < 90000:
                continue
            end = next(t for t, kind, *_ in ordered if kind == 'enable' and t > tick)
            part = [e for e in ordered if (tick-e[0])*scale <= 300 and (e[0]-end)*scale <= 400]
            report = describe(part, scale)
            assert all(report[key] is None for key in UNKNOWN)
            later.append((report['pattern'], report.get('stage1_relative_ms')))
    assert sorted(samples) == [[-4788.8228, -4.4953, 0.1606, 1016.6259, 33742.7044],
                               [-4757.5646, -9.291, 1.6029, 1044.0553, 25680.4549],
                               [-4641.3909, -4.4467, 0.4899, 986.6501, 12161.2696]]
    assert later == [(MISS, None), (CALLBACK, -53.9438), (CALLBACK, -16.4768), (MISS, None)]
    return dict(matched_boots=len(samples), later_controls=len(later), wrong_gain_rejected=wrong,
                lut_ms=[x[0] for x in sorted(samples)], stage1_ms=[v for _, v in later if v is not None])


def audit(paths=()):
    return dict(synthetic=controls(), reference=archived(paths) if paths else None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(sys.argv[1:]), indent=2))
