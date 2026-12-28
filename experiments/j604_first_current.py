"""J604 26D5036l. Report retained evidence for the first gain, on demand.

Default: read only the current kernel boot from the existing macOS log.
With paths: group earlier NDJSON exports by kernel boot. Never print raw
messages, identifiers or data. No log configuration, device request, sleep,
service launch, state change or inference of a physical power cycle.
"""
from collections import Counter, defaultdict
import json
import re
import subprocess
import sys

from j604_cold_current import recent, sysctl
from j604_cold_observe import images, label, ms_per_tick, read_log
from j604_first_attach import BANDWIDTH, READY
from j604_first_history import MORE, dcp
from j604_first_reset import MARKS
from j604_first_waits import LUT, MISSING
from j604_loader_launch import FB_UUID
from j604_loader_observe import FRAMEWORK_PC, PARSER_MESSAGES

GAIN = '[DCP:ipeDCP_H16GSC.cpp:11109] UserCal: calling get_aft_gain'
ORDER = 'attach flush keep setup to_normal ready normal_ok lut'.split()
ENABLE = 'load data init blm_en'.split()
POWER = {'ack', 'timeout', 'disable', 'enable', 'off_request', 'dark', 'off', 'hard', 'error',
         'other_power', 'to_auto', 'unknown_blm'}
REPORT = {'gain_object', 'alloc', 'command_error', 'scale_failure', 'on', 'request', 'positive',
          'size_zero', 'source4', 'loader_error', 'write_gain', 'framework_bcal_ok',
          'framework_bcal_failed', 'dcp_bcal_ok', 'dcp_bcal_failed', 'loader_block47',
          'read_error', 'missing', 'blm_ltm', 'light', 'preset', 'ean_ready',
          *POWER, *ORDER, *ENABLE}
BUILD = '26D5036l'
LITERAL = {**MORE, **MARKS, LUT: 'lut', MISSING: 'missing', GAIN: 'gain_object'}


def marker(row, ids):
    if (not all(isinstance(row.get(k), str) for k in
                ('processImagePath', 'senderImageUUID', 'eventMessage'))
            or type(row.get('senderProgramCounter')) is not int
            or not isinstance(row.get('processImageUUID', ''), str)):
        return None
    proc = (row.get('processImagePath') or '').split('/')[-1]
    if proc == 'kernel':
        msg = dcp(row)
        if not msg:
            return 'ean_ready' if label(row, ids) == 'ean_ready' else None
        literal = LITERAL.get(msg)
        if literal:
            return literal
        if msg.startswith(BANDWIDTH):
            return 'setup'
        if msg.startswith(READY):
            return 'ready'
        if msg.startswith('[DCP:nifiedPipeline.cpp:5280] hard_power_state '):
            return 'hard'
        if msg.startswith('[DCP:ck_PCC2DBlm_v5.cpp:') and any(
                token in msg.lower() for token in ('blm firmware disable', 'while display is on', 'failed with')):
            return 'error'
        if 'load BLM M3 ' in msg or 'blm_en ' in msg or 'Quiescing callback' in msg:
            return 'unknown_blm'
    elif proc == 'WindowServer' and (row.get('senderImageUUID') or '').lower() == FB_UUID:
        if row.get('senderProgramCounter') == FRAMEWORK_PC:
            return PARSER_MESSAGES.get((row.get('eventMessage') or '').strip())
    key = label(row, ids)
    return key if key != 'gain_object' else None  # require the exact J604 gain line


def collect(rows, ids, scale, current=None, *, limit=90000):
    groups = defaultdict(set)
    for r in rows:
        if not isinstance(r, dict) or not isinstance(r.get('bootUUID'), str):
            continue
        boot = r['bootUUID'].lower()
        if not re.fullmatch('[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}', boot):
            continue
        if current is not None and boot != current:
            continue
        t, pid, tid = (r.get(key) for key in ('machTimestamp', 'processID', 'threadID'))
        if not all(type(x) is int for x in (t, pid, tid)) or t <= 0 or tid <= 0 or pid < 0:
            continue
        if limit is not None and t*scale >= limit:
            continue
        k = marker(r, ids)
        if k in REPORT:
            groups[boot].add((t, k, pid, tid))
    return groups


def pattern(before):
    """Classify an ordered list of (tick, label) pairs ending before the query."""
    # A light request occurs on both sides of the callback in preset controls.
    # It neither proves activity nor interrupts the BLM initialization sequence.
    stages = [(t, k) for t, k in before if k in ENABLE or k in POWER or k in ('light', 'blm_ltm')]
    phase = [(t, k) for t, k in stages if k not in ('light', 'blm_ltm')]
    if [k for _, k in phase[-4:]] == ENABLE:
        times = [t for t, _ in phase[-4:]]
        if (sorted(set(times)) == times and
                sum(times[0] <= t <= times[-1] and k != 'light' for t, k in stages) == len(ENABLE)):
            return 'blm_callback_before_gain', times[-1]
    if stages:
        return 'power_or_blm_sequence_needs_review', None
    times = [t for t, k in before if k in ORDER]
    if [k for _, k in before if k in ORDER] == ORDER and sorted(set(times)) == times:
        return 'matched_attach_without_blm_marker', None
    return 'incomplete_or_different_attach', None


def describe(events, scale):
    events = sorted(set(events))
    by = defaultdict(list)
    for t, k, pid, tid in events:
        by[k].append((t, pid, tid))
    out = dict(pattern='no_gain_retained', observed_counts={k: len(by[k]) for k in sorted(by)},
               activity_at_gain=None, physical_cold_start=None, bcal_source=None, local_dimming=None)
    if not by['gain_object']:
        return out
    q = by['gain_object'][0][0]
    before = [(t, k) for t, k, *_ in events if t < q]
    shape, stage = pattern(before)
    counts = Counter(k for _, k in before)
    tied = sum(t == q for t, *_ in events) != 1
    earlier = counts['command_error'] or counts['scale_failure'] or counts['alloc'] > 1
    if tied or earlier:
        shape, stage = ('ambiguous_time' if tied else 'earlier_gain_attempt_retained'), None
    end = by['gain_object'][1][0] if len(by['gain_object']) > 1 else float('inf')

    def delta(t):
        return round((t-q)*scale, 4) if t is not None else None

    def one(k, low=0, high=q):
        matches = [x for x in by[k] if low < x[0] < high]
        return matches[0] if len(matches) == 1 else (None, None, None)

    # Do not infer the first WindowServer's result from a later lookup.
    h = [one(k) for k in ('request', 'on', 'alloc')]
    h.extend(one(k, q, end) for k in ('command_error', 'scale_failure'))
    times = [x[0] for x in h]
    match = (not tied and not earlier and all(times) and sorted(set(times)) == times
             and len({x[1:] for x in h}) == 1 and h[0][1] > 0 and (times[-1]-times[2])*scale <= 10)
    loader = [one(k, q, end) for k in ('source4', 'size_zero', 'loader_error')]
    lt = [x[0] for x in loader]
    zero = (not tied and not earlier and all(lt) and sorted(set(lt)) == lt
            and len({x[1:] for x in loader}) == 1 and loader[0][1] > 0)
    out.update(pattern=shape, missing_or_repeated_attach=[k for k in ORDER if not one(k)[0]],
               stage1_relative_ms=delta(stage), paired_command_error='0xe00002f0' if match else None,
               relative_ms={k: delta(one(k)[0]) for k in ('missing', 'attach', 'to_normal', 'normal_ok',
                                                            'lut', 'ean_ready')},
               host_on_relative_ms=delta(h[1][0]) if match else None,
               error_relative_ms=delta(h[3][0]) if match else None,
               earliest_positive_relative_ms=delta(by['positive'][0][0] if by['positive'] else None),
               loader_zero_relative_ms=delta(lt[1]) if zero else None)
    return out


def audit(paths=()):
    if sysctl('osversion') != BUILD or subprocess.check_output(
            ['/usr/sbin/sysctl', '-n', 'hw.model'], text=True).strip() != 'Mac16,1':
        raise RuntimeError('This evidence map needs Mac16,1 / 26D5036l')
    ids, scale = images(), ms_per_tick()
    current = None if paths else sysctl('bootsessionuuid').lower()
    groups = collect(read_log(paths) if paths else recent(), ids, scale, current)
    if not paths:
        if not current or current != sysctl('bootsessionuuid').lower():
            raise RuntimeError('The kernel boot changed')
        return describe(groups[current], scale)
    return [describe(events, scale) for events in groups.values()]


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(sys.argv[1:]), indent=2))
