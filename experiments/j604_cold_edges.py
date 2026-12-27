"""J604 26D5036l. Which boot events can distinguish the actual BLM activity bit?

Only exported NDJSON, installed images and isolated instruction fragments.
Never query hardware or prepare any display request. Export only deltas and
match flags, never actual brightness, display identifiers or wall timestamps.
"""
from collections import defaultdict
import json
import re
import sys

import unicorn as uc

from j604_bcal_gate import D, P, Lab, image
from j604_bcal_gate_waits import BLM, S
from j604_cold_observe import BRIGHT, collect, images, ms_per_tick, read_log, session
from j604_loader_launch import FB_UUID
from j604_preset_restore import CA, FB, Images

SWAP = re.compile(r'Display 1 swap brightness: (\d+(?:\.\d+)?),')
ENUM = 'iomfb_populate_all_display_infos_block_invoke: Spawn separate thread and wait for all FBs to be enumerated'
SET = 'Display 1 set power state 1'
IDLE = 'service inactive: com.apple.iomfb_fdr_loader'


def mappings():
    v = Images()
    v.label(CA, 0x18E3B9CC4, 'update_power_state_locked')
    v.label(CA, 0x18E38E448, 'swap_brightness')
    v.label(FB, 0x1B6CCE8E4, 'iomfb_populate_all_display_infos_block_invoke')
    assert v.stub(0x190115E30) == 0x1B6CC27B0
    v.label(FB, 0x1B6CC27B0, '_IOMobileFramebufferRequestPowerChange')
    assert v.read(0x18E4511D3, 30) == b'Display %u set power state %d\0'
    fmt = b'%s: Spawn separate thread and wait for all FBs to be enumerated\n\0'
    assert v.read(0x1B6CE010C, len(fmt)) == fmt
    v.check({
        0x18E3BA090: 'stur w24, [sp, #0x3a]', 0x18E3BA0A0: 'add x3, x3, #0x1d3',
        0x18E3BA0B4: 'bl #0x1900f1b80', 0x18E3BA0BC: 'ldr x0, [x20, #0x64f8]',
        0x18E3BA0C0: 'mov x1, x24', 0x18E3BA0C4: 'bl #0x190115e30',
        0x18E3BA0C8: 'cmp w26, #1', 0x1B6CC27B4: 'ldr x2, [x0, #0xe20]',
        0x1B6CC27BC: 'braaz x2', 0x18E38F29C: 'bl #0x1900f1b80',
        0x1B6CCEE18: 'add x1, x1, #0x10c', 0x1B6CCEE20: 'bl #0x1b8119fe0',
    })


def observations(d, active, gain):
    """Run just the 1→1 check and gain handler. Do not infer reachability."""
    m = Lab(d, (0x284000, 0x32C000, 0x8A3000))
    user, buf = D+0x48000, D+0x49000
    m.put(D+0x6330, P)
    m.put(D+0x6139, 1, 'B')
    m.put(P+0x3D98, BLM)
    m.put(BLM+0xC0, active, 'B')
    m.put(P+0x1C8, user)
    m.put(user+0x1C, gain, 'f')
    m.put(buf, -1, 'f')
    touched = []
    hook = m.cpu.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE,
                          lambda u, access, p, n, v, _: touched.append(p),
                          begin=BLM, end=BLM+0x1FF)
    # Stop before the logger, then continue on its ordinary return.
    m.go(0x2843A8, 0x284420, x0=D, x1=1, sp=S)
    keep = m.reg(2), m.get(S-0x120+8), m.get(S-0x120+16)
    assert keep == (2556, 1, 1)
    m.go(0x284424, 0x284830)
    m.go(0x32CAC8, 0x32CB0C, x0=P, x1=buf, sp=S)
    line = m.reg(2)
    assert line == 11109
    m.go(0x32CB10, 0x32CB60)
    m.cpu.hook_del(hook)
    assert not touched and m.get(BLM+0xC0, 'B') == active
    result = m.get(buf, 'f')
    assert result == gain
    return keep, line, result


def additional(r, ids):
    proc = (r.get('processImagePath') or '').split('/')[-1]
    pc = r.get('senderProgramCounter')
    sender = (r.get('senderImageUUID') or '').lower()
    msg = (r.get('eventMessage') or '').strip()
    if proc == 'WindowServer' and sender == ids[1]:
        if pc == 0x3F00B8 and msg == SET:
            return 'set'
        if pc == 0x3C52A0 and (hit := SWAP.match(msg)) and float(hit[1]) > 0:
            return 'swap'
    if proc == 'launchd' and pc == 0x5C074 and msg == IDLE:
        return 'inactive'
    if (proc == 'IOMFB_FDR_Loader' and (r.get('processImageUUID') or '').lower() == ids[0]
            and sender == FB_UUID and pc == 0x35E24 and msg == ENUM):
        return 'enumerating'


def link(events, extras, ids, factor):
    base = session(events, ids[0], factor)
    if not base:
        return None
    times = defaultdict(list)
    for t, k, pid, tid, pc in events:
        if k:
            times[k].append((t, pid, tid))
    for t, k, pid, tid in extras:
        times[k].append((t, pid, tid))
    for values in times.values():
        values.sort()
    if not (len(times['set']) == 2 and len(times['enumerating']) == len(times['inactive']) == 1
            and times['swap']):
        return None
    for i, (t, pid, tid) in enumerate(times['set']):
        if ((pid, tid) != times['on'][i][1:] or
                not times['mode'][i][0] < t < times['request'][i][0] < times['on'][i][0]):
            return None
    first = times['enumerating'][0]
    loader_rows = [e[0] for e, r in events.items() if
                   (r.get('processImageUUID') or '').lower() == ids[0]]
    if not loader_rows or first[0] != min(loader_rows) or first[1] != times['source4'][0][1]:
        return None
    t, pid, tid = times['swap'][0]
    if (pid, tid) != times['on'][0][1:]:
        return None
    swap = SWAP.match(extras[t, 'swap', pid, tid]['eventMessage'].strip())
    tick, proc, thread = times['positive'][0]
    bright = BRIGHT.fullmatch(events[tick, 'positive', proc, thread, 0x35234]['eventMessage'].strip())
    if not swap or not bright or float(swap[1])*65536 != int(bright[1]):
        return None

    def delta(a, b):
        return round((times[b][0][0]-times[a][0][0])*factor, 4)

    order = ('set', 'on', 'gain_object', 'swap', 'positive', 'enumerating', 'source4',
             'size_zero', 'loader_error', 'inactive')
    return dict(same_order=all(times[a][0][0] < times[b][0][0] for a, b in zip(order, order[1:])),
                power_request_log_to_first_gain_ms=delta('set', 'gain_object'),
                first_gain_to_first_positive_swap_ms=delta('gain_object', 'swap'),
                matched_swap_to_positive_dcp_ms=delta('swap', 'positive'),
                first_on_to_loader_enumeration_ms=delta('on', 'enumerating'),
                enumeration_to_source4_ms=delta('enumerating', 'source4'),
                source4_to_service_inactive_ms=delta('source4', 'inactive'),
                service_inactive_before_second_power_log=times['inactive'][0][0] < times['set'][1][0])


def controls(events, extras, ids, scale, expected):
    """Check the joins, including detecting changes to the observed order."""
    def lookup(k):
        return min(row for row in extras if row[1] == k)

    def altered(key, new=None, fields=None):
        data = extras.copy()
        r = data.pop(key)
        if new:
            t, k, pid, tid = new
            data[new] = r | dict(machTimestamp=t, processID=pid, threadID=tid) | (fields or {})
        return link(events, data, ids, scale)

    assert link(events, dict(reversed(list(extras.items()))), ids, scale) == expected
    for kind in ('set', 'enumerating', 'inactive'):
        assert altered(lookup(kind)) is None
    for kind in ('set', 'swap', 'enumerating'):
        t, label, pid, tid = key = lookup(kind)
        assert altered(key, (t, label, -1, tid)) is None
    first = lookup('swap')
    other = 'Display 1 swap brightness: 0,'
    assert altered(first, first, {'eventMessage': other}) is None
    if expected['same_order']:
        # The value still matches but the first swap now precedes the query.
        old, label, pid, tid = first
        t = min(e[0] for e in events if e[1] == 'gain_object')
        assert not altered(first, (t-1, label, pid, tid))['same_order']
        return 9
    return 8


def audit(paths):
    mappings()
    d = image()
    for gain in (0, 1):
        assert observations(d, 0, gain) == observations(d, 1, gain)
    result = dict(same_observations_for_two_activity_states=True, simulated_inputs=4,
                  actual_activity_at_gain=None, process_creation_time=None)
    if paths:
        ids, scale = images(), ms_per_tick()
        extra = defaultdict(dict)

        def rows():
            for r in read_log(paths):
                k = additional(r, ids)
                t, pid, tid = (r.get(x) for x in ('machTimestamp', 'processID', 'threadID'))
                if (k and r.get('bootUUID') and pid and tid and type(t) is int and 0 < t*scale < 90000):
                    extra[r['bootUUID']][t, k, pid, tid] = r
                yield r

        groups = collect(rows(), ids, scale)
        cases, checks = [], 0
        for boot, events in groups.items():
            row = link(events, extra[boot], ids, scale)
            if row:
                cases.append(row)
                checks += controls(events, extra[boot], ids, scale, row)
        result.update(matched=cases, other_or_incomplete=len(groups)-len(cases), replay_checks=checks)
    return result


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(sys.argv[1:]), indent=2))
