"""Match J604 EAN read messages to preset updates in exported local logs.

Read exported NDJSON or a bounded local log interval; never request a
calibration, connect to storage or change the display. Return
aggregate intervals only, never dates, device IDs, raw logs or calibration.
"""
from collections import Counter, defaultdict
from itertools import chain
import argparse
import ctypes
import json

from j604_calibrator_toolbox import B, FB, IO, OB, SP, Fragment, Images
from j604_ean_gain import NO_RECORD
from j604_ean_status import classify
from j604_loader_launch import FB_UUID, read_log
from j604_loader_observe import device_event, recent
from j604_loader_session import RT
from j604_native_loader import installed

READ = 'UserCalibration_ReadEAN failed: 0xE00002F0'
PRESET = 'IOMobileFramebufferSetPreset'
ERROR = 0xE00002C7


def mapping():
    v = Images()
    v.label(FB, B+0xC9D4, '_UserCalibration_ReadEAN')
    v.label(IO, v.stub(0x1B811C720), '_IOConnectCallMethod')
    v.label('/usr/lib/system/libsystem_asl.dylib', v.stub(0x1B8119FE0), '_syslog')
    assert v.read(0x1B6CE0ACE, 37) == b'UserCalibration_ReadEAN failed: 0x%X\0'
    assert [B+p-0x1B6C99000 for p in (0x345C, 0xCB50)] == [0x2A45C, 0x33B50]
    v.check({B+p: op for p, op in {
        0x3458: 'bl #0x1b8119fe0', 0xCA08: 'mov w20, #0x2c2',
        0xCA0C: 'movk w20, #0xe000, lsl #16', 0xCAA8: 'bl #0x1b811c720',
        0xCB10: 'bl #0x1b811c720', 0xCB3C: 'str x23, [sp]',
        0xCB40: 'adrp x1, #0x1b6ce0000', 0xCB44: 'add x1, x1, #0xace',
        0xCB4C: 'bl #0x1b8119fe0', 0xCB50: 'mov x20, x23',
    }.items()})
    # Start *after* each simulated operation; do not open or read anything.
    for pc, status, length, expected in [(0xCAAC, 0, 0, NO_RECORD),
                                         (0xCAAC, ERROR, 0, NO_RECORD),
                                         (0xCB14, ERROR, 0, NO_RECORD),
                                         (0xCB20, 0, 0, 0xE00002BD)]:
        t = Fragment(v, B+0xC000)
        t.put(SP+0x18, length)
        t.run(B+pc, B+0xCB28, x0=status, x20=0xE00002C2)
        t.run(B+0xCB38, B+0xCB4C, x19=OB)
        assert t.x(1) == 0x1B6CE0ACE and t.get(SP) == expected
    return dict(zero_length=hex(NO_RECORD), query_error=hex(NO_RECORD),
                body_error=hex(NO_RECORD), allocation_error='0xe00002bd')


def category(row, loader):
    proc = (row.get('processImagePath') or '').split('/')[-1]
    sender = (row.get('senderImageUUID') or '').lower()
    pc = row.get('senderProgramCounter')
    msg = (row.get('eventMessage') or '').strip()
    if proc == 'WindowServer' and sender == FB_UUID:
        if pc == 0x2A45C and PRESET in msg:
            return 'preset'
        if pc == 0x33B50 and msg.startswith('UserCalibration_ReadEAN failed:'):
            return 'read_error' if msg == READ else 'other_error'
        if pc == 0x33E98 and msg.startswith('UserCalibration_WriteEAN EANSize write failed'):
            return 'write_error'
    if proc == 'kernel' and sender == RT and pc == 0x35234:
        return device_event(row)
    if proc == 'IOMFB_FDR_Loader' and (row.get('processImageUUID') or '').lower() == loader:
        if sender == loader and pc == 0xC6C and msg == 'EAN read failed: 0x0':
            return 'loader_error'
        if sender == loader and pc == 0xD4C4:
            return 'loader_block47'
        if sender == loader and pc == 0x38B0 and 'usercal: powering' in msg.lower():
            return 'loader_power'
    return None


def ms_per_tick():
    t = (ctypes.c_uint32*2)()
    assert ctypes.CDLL(None).mach_timebase_info(t) == 0 and all(t)
    return t[0]/t[1]/1e6


def match(rows, loader, factor):
    groups, raw = defaultdict(set), defaultdict(list)
    labels, intervals, after_loader = Counter(), [], []
    for r in rows:
        boot, t = r.get('bootUUID'), r.get('machTimestamp')
        pid, tid = r.get('processID'), r.get('threadID')
        if not boot or not tid or type(pid) is not int or type(t) is not int:
            continue
        key = category(r, loader)
        if key:
            groups[boot].add((t, key, pid, tid))
        if (r.get('processImageUUID') or '').lower() == loader:
            raw[boot].append(r)
    for boot, items in groups.items():
        ordered = sorted(items)
        counts = Counter(t for t, *_ in ordered)
        labels.update(k for t, k, *_ in ordered)
        zero = classify(raw[boot], loader)
        for i in range(2, len(ordered)):
            a, b, c = ordered[i-2:i+1]
            if [k for t, k, *_ in (a, b, c)] != ['preset', 'gain_object', 'read_error']:
                continue
            if a[2:] != c[2:] or not a[2] or any(counts[x[0]] > 1 for x in (a, b, c)):
                continue
            x, y = (b[0]-a[0])*factor, (c[0]-b[0])*factor
            if x > 1000 or y > 10:
                continue
            intervals.append((x, y))
            if i < 3 or ordered[i-3][1] != 'loader_error':
                continue
            d = ordered[i-3]
            if (zero['zero_size_runs'] == 1 and not zero['user_source_groups_unresolved']
                    and sum(k == 'loader_error' for _, k, *_ in ordered) == 1
                    and counts[d[0]] == 1 and 0 < (a[0]-d[0])*factor <= 1000):
                after_loader.append((a[0]-d[0])*factor)

    def span(values):
        values = list(values)
        return [round(f(values), 4) for f in (min, max)] if values else None

    return dict(loader=classify(chain.from_iterable(raw.values()), loader),
                counts=dict(sorted(labels.items())), paired=len(intervals),
                preset_to_gain_ms=span(x for x, _ in intervals),
                gain_to_failure_ms=span(y for _, y in intervals),
                pairs_following_zero_size_boot=len(after_loader),
                loader_error_to_preset_ms=span(after_loader))


def controls():
    def event(t, pc, text, kernel=False):
        return dict(bootUUID='sample', machTimestamp=t, processID=0 if kernel else 10,
                    threadID=11 if kernel else 12, processImagePath='/kernel' if kernel else 'WindowServer',
                    senderImageUUID=RT if kernel else FB_UUID, senderProgramCounter=pc, eventMessage=text)
    p = event(1, 0x2A45C, PRESET)
    g = event(10, 0x35234, '[DCP:ipeDCP_H16GSC.cpp:11109] UserCal: calling get_aft_gain', True)
    e = event(11, 0x33B50, READ)
    assert match([p, g, e]*2, 'loader', 1)['paired'] == 1
    for change in (dict(bootUUID='different'), dict(threadID=17), dict(processID=3),
                   dict(machTimestamp=10), dict(machTimestamp=21), dict(senderProgramCounter=1),
                   dict(senderImageUUID='other'), dict(eventMessage=READ+'1')):
        assert not match([p, g, e | change], 'loader', 1)['paired']
    assert not match([p, g, g | dict(machTimestamp=9), e], 'loader', 1)['paired']


def audit(paths=(), minutes=None):
    controls()
    out = dict(mapping=mapping(), synthetic_pairing_controls=10)
    if paths or minutes is not None:
        rows = read_log(paths) if paths else recent(minutes)
        out['observed'] = match(rows, installed(), ms_per_tick())
    return out


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--last-minutes', type=int)
    parser.add_argument('ndjson', nargs='*')
    args = parser.parse_args()
    if args.ndjson and args.last_minutes is not None:
        parser.error('Use local files or a log interval, not both')
    print(json.dumps(audit(args.ndjson, args.last_minutes), indent=2))
