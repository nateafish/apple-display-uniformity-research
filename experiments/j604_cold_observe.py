"""26D5036l J604. Compare two internal display sessions with normal UCAL lookup.

Input is existing log show --style ndjson output, potentially split across
multiple filters. Use the originating Mac's timebase. No log collection,
service calls or raw fields, identifiers or wall timestamps in the output.
"""
from collections import Counter, defaultdict
import json
import re
import struct
import sys
import uuid

import bcal_hibernate_static as kernel
from j604_ean_observe import category, match, ms_per_tick, read_log
from j604_loader_session import RT
from j604_native_loader import SOURCE, installed, stamp
from j604_preset_restore import CA, SKY, Images, info

MODE = 'Display 1 current mode (3024 x 1964) [2 1], preferred mode (3024 x 1964) [2 1]'
REQUEST = 'IOMFBDisplay::set_display_state display_id=1 current_state=off target_state=on'
ON = 'IOMFBDisplay::complete_display_state_transition display_id=1, current_state=on'
FAIL = 'Calibration failed to query calibrated backlight scaling factor from IOMFB'
ALLOC = 'Calibration toolbox command 0x1010005 allocated outbuffer of size 4'
ERROR = 'Calibration toolbox command 0x1010005 failed reason 0xe00002f0'
BRIGHT = re.compile(r'\[DCP:PipeDCP_H16GSC.cpp:2807\] brightness_changed: brightness value: (\d+)')
DCP = {
    '[DCP:nifiedPipeline.cpp:3270] virtual bool UnifiedPipeline::start_ios_gated(): Created AP Services': 'attach',
    '[DCP:nifiedPipeline.cpp:3301] start_ios_gated: trigger pending HPD notification': 'hpd',
    '[DCP:nifiedPipeline.cpp:3309] virtual bool UnifiedPipeline::start_ios_gated(): Flushed RTPs': 'flush',
    '[DCP:nifiedPipeline.cpp:2556] set_device_enabled_gated: current state: 1, requested state: 1': 'keep',
    '[DCP:ifiedPipeline.cpp:11984] Already set to timingID: 2 colorID: 1. 3024x1964 link: 1': 'internal',
    '[DCP:UPTSQManager.cpp:162] power_down_M3: disabling M3': 'tsq',
    '[DCP:UPTSQManager.cpp:148] power_down_M3: request mode change: Auto': 'tsq_auto',
    '[DCP:UPTSQManager.cpp:104] IOMFB: switch to normal mode succeeded': 'normal_ok',
    '[DCP:ipeDCP_H16GSC.cpp:13066] set_run_mode_safe: deferring: 4 -> 2': 'to_auto',
    '[DCP:ipeDCP_H16GSC.cpp:13066] set_run_mode_safe: deferring: 2 -> 4': 'to_normal',
}
SOURCES = {(3, 0, 2, 1): 'source2', (3, 1, 3, 1): 'source3', (3, 2, 4, 32): 'source4'}


def images():
    v = Images()
    v.label(CA, 0x18E3A8934, 'update_framebuffer_locked')
    v.label(CA, 0x18E386078, 'complete_display_state_transition')
    v.label(CA, 0x18E3B996C, 'set_display_state_locked')
    v.label(SKY, 0x182AC9838, 'apply_preset_update')
    assert v.read(0x182D419C1, len(FAIL)+1) == FAIL.encode()+b'\0'
    for pc, fmt in [(0x18E450A6F, b'Calibration toolbox command 0x%x allocated outbuffer of size %zu\n\0'),
                    (0x18E450AB1, b'Calibration toolbox command 0x%x failed reason 0x%x\n\0')]:
        assert v.read(pc, len(fmt)) == fmt
    v.check({
        0x18E3B8E30: 'str w19, [sp, #4]', 0x18E3B8E3C: 'stur x1, [sp, #0xa]',
        0x18E3B8E4C: 'add x3, x3, #0xa6f', 0x18E3B8E60: 'bl #0x1900f1b80',
        0x18E3B8E84: 'cbz w0, #0x18e3b8efc', 0x18E3B8E88: 'mov x20, x0',
        0x18E3B8EC0: 'str w19, [sp, #4]', 0x18E3B8ECC: 'stur w20, [sp, #0xa]',
        0x18E3B8EDC: 'add x3, x3, #0xab1', 0x18E3B8EF0: 'bl #0x1900f1b60',
        **{0x18DFCA000+p-4: 'bl #0x1900f1b80' for p in (0x3DF8BC, 0x3BC414, 0x3EFA68)},
        0x182ACAA54: 'mov w1, #5', 0x182ACAA58: 'movk w1, #0x101, lsl #16',
        0x182ACAA60: 'bl #0x182ad71bc', 0x182ACAA64: 'mov x21, x0',
        0x182ACAA84: 'b.ne #0x182acab18', 0x182ACAB1C: 'tbnz w21, #0, #0x182acab40',
        0x182ACAB3C: 'cbnz w0, #0x182acad1c', 0x1826B1000+0x419D44-4: 'bl #0x188071f50',
    })
    host = kernel.boot_image()
    nvme = []
    for kind, q, n in kernel.commands(host, 0):
        if kind != 0x80000035:
            continue
        _, off, k = struct.unpack_from('<QQI', host, q+8)
        if host[q+k:q+n].split(b'\0')[0].endswith(b'.IONVMeFamily'):
            nvme.extend(str(uuid.UUID(bytes=host[pos+8:pos+24]))
                        for t, pos, sz in kernel.commands(host, off) if t == 27)
    ean, = nvme
    ca, sky = (info('-uuid', f).split()[-1].lower() for f in (CA, SKY))
    return installed(), ca, sky, ean


def label(row, ids):
    loader, ca, sky, ean = ids
    proc = (row.get('processImagePath') or '').split('/')[-1]
    sender = (row.get('senderImageUUID') or '').lower()
    pc, msg = row.get('senderProgramCounter'), (row.get('eventMessage') or '').strip()
    if proc == 'WindowServer' and sender == ca:
        if (pc, msg) == (0x3EEE64, ALLOC):
            return 'alloc'
        if (pc, msg) == (0x3EEEF4, ERROR):
            return 'command_error'
        return {(0x3DF8BC, MODE): 'mode', (0x3EFA68, REQUEST): 'request', (0x3BC414, ON): 'on'}.get((pc, msg))
    if proc == 'WindowServer' and sender == sky and pc == 0x419D44 and msg == FAIL:
        return 'scale_failure'
    if proc == 'kernel' and sender == ean and pc == 0x1EC00 and msg.endswith(':EAN StartDevice Done'):
        return 'ean_ready'
    if proc == 'kernel' and sender == RT and pc == 0x35234:
        if msg in DCP:
            return DCP[msg]
        hit = BRIGHT.fullmatch(msg)
        if hit and int(hit[1]) > 0:
            return 'positive'
        if msg.startswith('[DCP:MxHal_v1.cpp:249] IOMFB: load APT M3 IMem'):
            return 'apt'
        if msg.startswith('[DCP:ipeDCP_H16GSC.cpp:15580] prc_set_tab_config: polarities count:'):
            return 'prc'
        if msg.startswith('[DCP:ipeDCP_H16GSC.cpp:14052]') and 'apt_normal_mode_changed' in msg:
            if 'to auto mod' in msg:
                return 'apt_auto'
            if 'to normal m' in msg:
                return 'apt_normal'
        if msg.startswith('[DCP:') and ('set_device_enabled_gated: current state:' in msg or
                'set_run_mode_safe:' in msg or
                any(x in msg.lower() for x in ('blm_en ', 'load blm m3 imem', 'quiescing callback'))):
            return 'other_power'
    if proc == 'IOMFB_FDR_Loader' and sender == loader and (row.get('processImageUUID') or '').lower() == loader:
        if pc == 0x38B0 and (hit := SOURCE.search(msg)):
            return SOURCES.get(tuple(int(x, 0) for x in hit.groups()), 'other_source')
        if pc == 0xC6C and 'success adcl:' in msg.lower():
            return 'adcl'
        if pc == 0xC6C and msg == 'Get EANSize failed ret 0x0':
            return 'size_zero'
    return category(row, loader)


def collect(rows, ids, factor):
    groups = defaultdict(dict)
    for r in rows:
        boot, t = r.get('bootUUID'), r.get('machTimestamp')
        pid, tid = r.get('processID'), r.get('threadID')
        if not boot or type(t) is not int or not 0 < t*factor < 90000 or type(pid) is not int or not tid:
            continue
        kind = label(r, ids)
        if kind or (r.get('processImageUUID') or '').lower() == ids[0]:
            groups[boot][t, kind, pid, tid, r.get('senderProgramCounter')] = r
    return groups


def session(events, loader, factor):
    """Match the two-session zero-length pattern. Report relative order separately."""
    index = defaultdict(list)
    for t, k, pid, tid, pc in events:
        if k:
            index[k].append((t, pid, tid, pc))
    if not index['internal'] or not index['positive']:
        return None
    for name, values in index.items():
        values.sort()
    expected = Counter('attach hpd flush keep ean_ready apt_auto to_auto tsq_auto tsq source2 adcl prc source3 source4 '
                       'size_zero loader_error apt_normal preset read_error'.split())
    for name in ('mode', 'request', 'on', 'alloc', 'gain_object', 'command_error',
                 'scale_failure', 'apt', 'to_normal', 'normal_ok'):
        expected[name] = 2
    if {k: len(v) for k, v in index.items() if k not in ('internal', 'positive')} != expected:
        return None
    flat = {}
    for k, values in index.items():
        if k in ('positive', 'internal'):
            flat[k] = values[0]
        elif len(values) == 1:
            flat[k] = values[0]
        else:
            for n, v in enumerate(values, 1):
                flat[k+str(n)] = v
    if len({v[0] for v in flat.values()}) != len(flat):
        return None
    times = {k: v[0] for k, v in flat.items()}

    def ordered(names):
        a = [times[k] for k in names.split()]
        return a == sorted(a)

    def together(names):
        workers = {flat[k][1:3] for k in names.split()}
        return len(workers) == 1 and all(next(iter(workers)))

    if not (ordered('attach hpd flush keep') and ordered('source2 adcl source3 source4 size_zero loader_error')
            and together('source2 adcl source3 source4 size_zero loader_error')
            and together('mode1 request1 on1 alloc1 command_error1 scale_failure1')
            and together('mode2 request2 on2 preset alloc2 read_error command_error2 scale_failure2')
            and flat['on1'][1] != flat['on2'][1]
            and ordered('mode1 request1 on1 alloc1 gain_object1 command_error1 scale_failure1 '
                        'mode2 request2 on2 preset alloc2 gain_object2 read_error command_error2 scale_failure2')):
        return None
    for n in ('1', '2'):
        if (times['scale_failure'+n]-times['alloc'+n])*factor > 10:
            return None
    matched = match(events.values(), loader, factor)
    if matched['loader']['zero_size_runs'] != 1 or matched['loader']['user_source_groups_unresolved']:
        return None

    def interval(a, b):
        return round((times[b]-times[a])*factor, 3)

    def civil(name):
        t, pid, tid, pc = flat[name]
        return stamp(events[t, name, pid, tid, pc])

    return dict(ms_from_attach={k: interval('attach', k) for k in sorted(times, key=times.get) if k != 'internal'},
                wall_adcl_ms=round((civil('adcl')-civil('attach')).total_seconds()*1000, 3),
                source4_minus_first_on_ms=interval('on1', 'source4'),
                second_on_minus_source4_ms=interval('source4', 'on2'),
                source4_minus_first_positive_ms=interval('positive', 'source4'),
                gain_after_first_on_ms=interval('on1', 'gain_object1'),
                first_gain_to_positive_ms=interval('gain_object1', 'positive'),
                last_error_paired=matched['pairs_following_zero_size_boot'] == 1,
                apt_order=ordered('to_normal1 apt1 normal_ok1 apt_auto to_auto tsq_auto tsq source2 adcl '
                                  'prc source4 loader_error apt_normal to_normal2 apt2 normal_ok2'))


def controls(events, ids, scale, expected):
    """Re-order, duplicate and perturb only copies of a previously matched export."""
    rows = [r for key, r in sorted(events.items(), key=lambda e: e[0][0])]

    def test(data):
        return [out for group in collect(data, ids, scale).values()
                if (out := session(group, ids[0], scale)) is not None]

    assert test(rows[::-1]+rows) == [expected]
    first, second = [i for i, r in enumerate(rows) if label(r, ids) == 'on']
    cases = [
        (first, dict(bootUUID='separate-boot')),
        (first, dict(threadID=-1)),
        (first, dict(senderImageUUID='wrong-image')),
        (first, dict(senderProgramCounter=1)),
        (first, dict(eventMessage=ON.replace('id=1,', 'id=10,'))),
        (second, dict(processID=rows[first]['processID'])),
        (second, dict(machTimestamp=rows[first]['machTimestamp'])),
        (second, dict(machTimestamp=0)),
        (next(i for i, r in enumerate(rows) if label(r, ids) == 'size_zero'),
         dict(eventMessage='Get EANSize failed ret 0x1')),
    ]
    for i, changes in cases:
        assert not test(rows[:i]+[rows[i] | changes]+rows[i+1:])
    assert not test(rows[:first]+rows[first+1:])
    assert not test(rows+[rows[second] | dict(machTimestamp=rows[second]['machTimestamp']+1)])
    return len(cases)+3


def audit(paths):
    ids, scale = images(), ms_per_tick()
    result = dict(image_checks=True)
    if not paths:
        return result
    groups = collect(read_log(paths), ids, scale)
    result.update(matched=[], other_or_incomplete=0, replay_checks=0)
    for group in groups.values():
        case = session(group, ids[0], scale)
        if case is None:
            result['other_or_incomplete'] += 1
        else:
            result['matched'].append(case)
            result['replay_checks'] += controls(group, ids, scale, case)
    return result


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(sys.argv[1:]), indent=2))
