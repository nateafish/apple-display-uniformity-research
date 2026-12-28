"""J604 26D5036l. Order four archived controller cycles, without live I/O.

Keep the host display state, the DCP's device request, the BLM callback and
the static configuration calls separate. Logging time is not a measurement
of lock ownership or of a sample reaching the panel. No log contents leave
the process. Pass the same NDJSON exports as for j604_first_history.py.
"""
from collections import Counter, defaultdict
import json
import re
import sys

from bcal_boot_order_static import BLM, DCP_PARTS, calls, cfg, mandatory, slot, verify
from bcal_stream_phases_static import power_order
from j604_bcal_gate import image
from j604_cold_compare import compare, marker as state_marker
from j604_cold_observe import images, ms_per_tick, read_log
from j604_first_current import marker
from j604_first_history import dcp
from j604_loader_observe import device_event
from j604_loader_signal import check_order

RUN = '[DCP:ipeDCP_H16GSC.cpp:13046] set_run_mode_safe: no need to defer: '
POWER = ('[DCP:nifiedPipeline.cpp:5280] hard_power_state {} fTimingsUpdatePowerState {} '
         'fControllerPowerState {} fSoftPowerState {}  newCtrlrState {}')
LTS = re.compile(r'\[DCP:ck_PCC2DBlm_v5.cpp:6737\] \[set_lts_buffer\] buffer 0x[\da-f]+ '
                 r'Add_lo = 0x[\da-f]+, Add_hi = 0x[\da-f]+, size 0x2500 stride 0x100')
EXTRA = {
    POWER.format(1, 1, 1, 0, 0): 'soft_off',
    POWER.format(0, 0, 1, 1, 0): 'mode_off',
    POWER.format(0, 1, 0, 0, 0): 'hard_off',
    POWER.format(1, 1, 0, 0, 0): 'hard_only',
    POWER.format(1, 1, 0, 1, 1): 'ctrl_on',
    RUN+'1 -> 0': 'rm0', RUN+'0 -> 1': 'rm1', RUN+'1 -> 2': 'rm2',
    '[DCP:nifiedPipeline.cpp:4160] Wait for one frame after alpm disable': 'frame',
    '[DCP:ipeDCP_H16GSC.cpp:22045] Lower vid clock to 24Mhz': 'clock',
}
ORDER = ('off rm0 ack frame clock disable ctrl_on enable rm1 lts rm2 load data init blm_en').split()
CAL = set(('alloc gain_object write_gain read_error command_error scale_failure '
           'source2 source3 source4 loader_power loader_block47 size_zero adcl '
           'framework_bcal_ok framework_bcal_failed dcp_bcal_ok dcp_bcal_failed '
           'exit_detail exit_before_d103 reset_before_d103 property_reload resource_result '
           'resource_already_set preset_exit unassigned_dcp_marker loader_process').split())


def check(d):
    check_order(d)
    power_order(d)
    slot(d, BLM, 0x148, 0x2C77CC, 0x32AC)
    targets, tags = calls(d, DCP_PARTS, (0x2C79C0, 0x2C8214), (0x32AC,))
    assert targets == {0x2C79C0: [0x2C7940, 0x2C83B8], 0x2C8214: [0x2C81E8, 0x2CF3B8]}
    assert tags == {0x32AC: [0x2FF110, 0x303A70]}
    assert d.startswith(b'set_lts_buffer\0', 0x83EF43)
    assert d.startswith(b'set_device_enabled_gated\0', 0x838476)
    assert d.startswith(b'set_run_mode_safe\0', 0x842A86)
    verify(d, {
        0x29016C: 'mov w1, #1', 0x290174: 'bl #0x2843a8',
        0x291A50: 'mov w1, wzr', 0x291A54: 'bl #0x2843a8',
        0x2843EC: 'ldrb w8, [x27, #0x62d]', 0x284418: 'mov w2, #0x9fc',
        0x284420: 'bl #0x30938', 0x30B868: 'mov w2, #0x32f6', 0x30B870: 'bl #0x30938',
        0x2C7824: 'tbnz w8, #0, #0x2c7910', 0x2C792C: 'strb w22, [x21, #8]',
        0x2C7940: 'b #0x2c79c0', 0x2C7A0C: 'ldrb w8, [x20, #0x3e8]',
        0x2C7A74: 'add x9, x9, #0xf43', 0x2C7A84: 'mov w2, #0x1a51',
        0x2C7A90: 'bl #0x30938', 0x2C8294: 'ldrb w8, [x0, #0x1d0]',
        0x2C83B8: 'bl #0x2c79c0', 0x2C8820: 'ldrb w11, [x20, #0x1d0]',
        0x2CF46C: 'mov x0, x19', 0x2C8DC8: 'ldrb w8, [x0, #0x1d0]',
        0x2C8DD0: 'b.ne #0x2c99b8', 0x2C81F4: 'bl #0x2c8da0',
    })
    g = cfg(d, 0x28F218, 0x291AF4)
    mandatory(g, 0x28F218, 0x291A54, 0x290658, 0x290B90)
    mandatory(g, 0x28F218, 0x2902F4, 0x290174)
    base = cfg(d, 0x2C8214, 0x2C8DA0)
    mandatory(base, 0x2C8214, 0x2C8D7C, 0x2C8294, 0x2C83B8)
    mandatory(cfg(d, 0x2C77CC, 0x2C7944), 0x2C77CC, 0x2C7940, 0x2C7824, 0x2C792C)
    return dict(direct_lts_callers=2, basic_config_calls_lts=True, lts_proves_packing=False)


def tag(row, ids):
    msg = dcp(row)
    if msg:
        if LTS.fullmatch(msg):
            return 'lts'
        if msg in EXTRA:
            return EXTRA[msg]
        if msg.startswith(('[DCP:ck_PCC2DBlm_v5.cpp:6737]', '[DCP:nifiedPipeline.cpp:5280]')):
            return 'unmatched_transition'
    if (row.get('processImagePath') or '').endswith('/IOMFB_FDR_Loader'):
        return 'loader_process'
    return device_event(row) or marker(row, ids) or state_marker(row, ids)


def analyze(events, scale):
    ix = defaultdict(list)
    for t, key, pid, tid in sorted(set(events)):
        ix[key].append(t)
    assert not any(ix[k] for k in ('timeout', 'error', 'unknown_blm', 'unmatched_transition'))

    def ordered(names):
        ticks = []
        for key in names:
            assert len(ix[key]) == 1, (key, len(ix[key]))
            ticks.append(ix[key][0])
        assert ticks == sorted(set(ticks)), names

    def delta(a, b):
        return round((ix[b][0]-ix[a][0])*scale, 3)

    ordered(ORDER)
    if ix['mode_off']:
        kind = 'mode'
        ordered(['preset', 'mode_off', *ORDER, 'alloc', 'gain_object', 'read_error'])
        assert not any(ix[k] for k in ('soft_off', 'hard_off', 'hard_only', 'set0', 'set1', 'on'))
    else:
        kind = 'hard_cycle' if ix['hard_off'] else 'soft_cycle'
        middle = ['hard_off', 'hard_only'] if kind == 'hard_cycle' else []
        ordered(['set0', 'host_off', 'soft_off', *ORDER[:6], *middle, 'set1', *ORDER[6:]])
        ordered(['enable', 'request', 'on', 'load'])
        assert not ix['gain_object'] and not ix['preset'] and bool(ix['hard_only']) == bool(middle)

    def cal(a, b):
        # Include ties to avoid assigning a tied message to a safer side.
        return dict(Counter(k for t, k, *_ in set(events)
                            if k in CAL and ix[a][0] <= t <= ix[b][0]))

    return dict(kind=kind, ack_to_disable=delta('ack', 'disable'),
                off_to_disable=delta('host_off', 'disable') if ix['host_off'] else None,
                disable_to_hard_off=delta('disable', 'hard_off') if ix['hard_off'] else None,
                hard_only_to_set1=delta('hard_only', 'set1') if ix['hard_only'] else None,
                hard_only_to_ctrl=delta('hard_only', 'ctrl_on') if ix['hard_only'] else None,
                disable_to_ctrl=delta('disable', 'ctrl_on'), enable_to_lts=delta('enable', 'lts'),
                lts_to_mode2=delta('lts', 'rm2'), lts_to_blm_load=delta('lts', 'load'),
                lts_to_host_on=delta('lts', 'on') if ix['on'] else None,
                lts_to_gain=delta('lts', 'gain_object') if ix['gain_object'] else None,
                ack_through_stage1=cal('ack', 'blm_en'), device_off_to_lts=cal('disable', 'lts'))


def validate(seq, scale):
    ref = analyze(seq, scale)
    t, _, pid, tid = next(x for x in seq if x[1] == 'lts')
    assert analyze(seq*2, scale) == ref
    for bad in ([x for x in seq if x[1] != 'lts'], seq+[(t+1, 'lts', pid, tid)],
                seq+[(t+1, 'timeout', pid, tid)],
                [(t if k == 'rm2' else a, k, p, h) for a, k, p, h in seq]):
        try:
            analyze(bad, scale)
        except AssertionError:
            continue
        raise AssertionError('ambiguous or missing event accepted')
    for key in ('loader_process', 'framework_bcal_ok', 'dcp_bcal_failed', 'write_gain', 'property_reload'):
        trial = analyze(seq+[(t, key, pid, tid)], scale)
        assert trial['ack_through_stage1'] == trial['device_off_to_lts'] == {key: 1}
    return ref


def archive(paths):
    rows, ids, scale = list(read_log(paths)), images(), ms_per_tick()
    controls = compare(rows, ids, scale)['controls']
    grouped = defaultdict(set)
    for r in rows:
        t, pid, tid = (r.get(k) for k in ('machTimestamp', 'processID', 'threadID'))
        if not r.get('bootUUID') or not all(type(x) is int for x in (t, pid, tid)):
            continue
        if t <= 0 or pid < 0 or tid <= 0 or not (k := tag(r, ids)):
            continue
        if k == 'off' and not dcp(r):
            k = 'host_off'
        grouped[r['bootUUID']].add((t, k, pid, tid))
    seq, = [group for group in grouped.values() if any(k == 'ack' for _, k, *_ in group)]
    result = []
    for q, k, *_ in sorted(seq):
        if k != 'ack':
            continue
        en = min(t for t, v, *_ in seq if v == 'enable' and t > q)
        sample = [r for r in seq if (q-r[0])*scale <= 300 and (r[0]-en)*scale <= 400]
        result.append(validate(sample, scale))
    assert [r['kind'] for r in result] == ['soft_cycle', 'mode', 'mode', 'hard_cycle']
    for old, new in zip(controls, result, strict=True):
        assert not new['ack_through_stage1'] and not new['device_off_to_lts']
        assert (old['type'] == 'preset') == (new['kind'] == 'mode')
    assert result[0]['lts_to_host_on'] > 0 > result[-1]['lts_to_host_on']
    return result


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    result = check(image())
    if len(sys.argv) > 1:
        result['archived_ms'] = archive(sys.argv[1:])
    print(json.dumps(result, indent=2))
