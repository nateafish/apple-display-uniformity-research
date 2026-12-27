"""Compare reference boot with same-boot sleep and preset controls, 26D5036l.

No log query, live interface, display operation, or output of identifiers.
The optional exports must include a reference boot and complete controls.
Positive events establish visible message order, never the live BLM latch.
"""
from collections import defaultdict
import json
import sys

from j604_cold_edges import SET
from j604_cold_observe import collect, images, label, ms_per_tick, read_log, session
from j604_loader_session import RT

POWER = '[DCP:nifiedPipeline.cpp:2556] set_device_enabled_gated: current state: '
ENABLE = '[DCP:ipeDCP_H16GSC.cpp:21228] handle_stage1_enable blm_en 1 ltm_en '
EVENTS = {
    POWER+'1, requested state: 0': 'disable',
    POWER+'0, requested state: 1': 'enable',
    '[DCP:ck_PCC2DBlm_v5.cpp:4969] Quiescing callback': 'quiesce',
    '[DCP:MxHal_v1.cpp:249] IOMFB: load BLM M3 IMem : size 0x8550': 'load',
    ENABLE+'0': 'blm_en',
    ENABLE+'1': 'blm_ltm',
}
OFF = {
    (0x3F00B8, SET[:-1]+'0'): 'set0',
    (0x3F00B8, SET): 'set1',
    (0x3BC414, 'IOMFBDisplay::complete_display_state_transition display_id=1, current_state=off'): 'off',
}


def marker(row, ids):
    sender = (row.get('senderImageUUID') or '').lower()
    pc, msg = row.get('senderProgramCounter'), (row.get('eventMessage') or '').strip()
    proc = (row.get('processImagePath') or '').split('/')[-1]
    if proc == 'kernel' and sender == RT and pc == 0x35234 and msg in EVENTS:
        return EVENTS[msg]
    if proc == 'WindowServer' and sender == ids[1] and (pc, msg) in OFF:
        return OFF[pc, msg]
    return label(row, ids)


def compare(rows, ids, factor):
    early = collect(rows, ids, factor)
    later = {r.get('bootUUID') for r in rows if type(r.get('machTimestamp')) is int and
             r['machTimestamp']*factor >= 90000 and marker(r, ids) == 'quiesce'}
    boot, = [b for b, group in early.items() if b in later and session(group, ids[0], factor)]
    data = {}
    for r in rows:
        if r.get('bootUUID') != boot:
            continue
        t, pid, tid = (r.get(k) for k in ('machTimestamp', 'processID', 'threadID'))
        if type(t) is not int or t <= 0 or type(pid) is not int or not tid:
            continue
        k = marker(r, ids)
        if k:
            data[t, k, pid, tid] = r
    events = sorted(data)
    boot_markers = [k for t, k, *_ in events if t*factor < 90000]
    assert boot_markers.count('keep') == 1
    assert not set(boot_markers).intersection(set(EVENTS.values()) | {'set0', 'off'})
    anchors = [t for t, k, *_ in events if k == 'quiesce' and t*factor >= 90000]
    assert len(anchors) == 4

    def analyze(anchor):
        # Begin 300 ms before quiesce. End 400 ms after the first enable.
        # This includes both brief mode changes and a longer sleep.
        enabled = next(t for t, k, *_ in events if k == 'enable' and t > anchor)
        window = defaultdict(list)
        for t, k, pid, tid in events:
            if (anchor-t)*factor <= 300 and (t-enabled)*factor <= 400:
                window[k].append((t, pid, tid))

        def single(k):
            assert len(window[k]) == 1, k
            return window[k][0]

        def ordered(keys):
            ticks = [single(k)[0] for k in keys.split()]
            assert ticks == sorted(set(ticks))

        def elapsed(a, b):
            return round((single(b)[0]-single(a)[0])*factor, 3)

        assert not any(window[k] for k in ('loader_power', 'loader_block47', 'source4',
                                          'dcp_bcal_ok', 'dcp_bcal_failed'))
        ordered('quiesce disable enable load blm_en blm_ltm')
        if window['off']:
            ordered('set0 off quiesce disable set1 enable on load blm_en')
            assert len({single(k)[1] for k in ('set0', 'off', 'set1', 'on')}) == 1
            assert not window['gain_object'] and not window['preset']
            return dict(type='power', report_to_blm_load_ms=elapsed('on', 'load'),
                        report_to_blm_en_ms=elapsed('on', 'blm_en'))
        ordered('preset quiesce disable enable load blm_en alloc gain_object read_error command_error')
        assert not any(window[k] for k in ('set0', 'set1', 'on'))
        assert len({single(k)[1:] for k in ('preset', 'alloc', 'read_error', 'command_error')}) == 1
        return dict(type='preset', blm_en_to_gain_ms=elapsed('blm_en', 'gain_object'),
                    gain_to_ean_error_ms=elapsed('gain_object', 'read_error'))

    observed = [analyze(t) for t in anchors]
    assert [r['type'] for r in observed] == ['power', 'preset', 'preset', 'power']
    return dict(same_boot=True, boot_blm_markers=0, controls=observed, actual_activity_bit=None)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) < 2:
        raise SystemExit('Supply the same-boot NDJSON files with assertions enabled')
    print(json.dumps(compare(list(read_log(sys.argv[1:])), images(), ms_per_tick()), indent=2))
