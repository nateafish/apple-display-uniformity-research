"""Correlate retained J604 loader and internal DCP messages, without triggering them.

Run with --last-minutes N or one or more saved NDJSON files. Output only
ordered categories and counts. A result log is not an optical or payload check.
"""
import argparse
from collections import Counter, defaultdict
import json
import re
import subprocess

from bcal_boot_order_static import cfg, mandatory, verify
from j604_bcal_gate import image
from j604_loader_launch import FB_UUID, observed_instances, read_log, test_log_matching
from j604_loader_session import RT
from j604_native_loader import installed
from j604_preset_restore import FB, Images, info

KEYS = ('UserCal.cpp', 'trigger_user_cal_loader', 'set_usercalibration_state',
        'UserCal:', 'IOMFBLaunchFDRUserCal', 'set BCAL data', 'BCAL data failed',
        'reloading ADCl', 'ADCL already set', 'ADCL blob parsing', 'CalibrationEnd',
        'calibration_end', 'calibration_begin', 'CalibrationBegin', 'IOMobileFramebufferSetPreset',
        'UserCalibration_ReadEAN', 'UserCalibration_WriteEAN', 'UserCalibration_EraseEAN')
START = re.compile(r'^\[DCP0?:([^:\]]+):(\d+)\]\s*(.*)$', re.I)
FRAMEWORK_PC = 0x3DBC
PARSER_MESSAGES = {'Parser i: set BCAL data succeeded': 'framework_bcal_ok',
                   'Parser e: set BCAL data failed': 'framework_bcal_failed'}
# Match the filename suffix: the DCP log prefix truncates long C++ file names.
SITES = {
    11109: ('UPPipeDCP_H16GSC.cpp', 'UserCal: calling get_aft_gain', 'gain_object'),
    11123: ('UPPipeDCP_H16GSC.cpp', 'UserCal: calling set_aft_gain', 'write_gain'),
    10900: ('UPPipeDCP_H16GSC.cpp', 'UserCal: Exit calibration', 'preset_exit'),
    237: ('UserCal.cpp', 'Trigger reload of calibration data', 'exit_detail'),
    244: ('UserCal.cpp', 'trigger_user_cal_loader', 'exit_before_d103'),
    263: ('UserCal.cpp', 'trigger_user_cal_loader', 'reset_before_d103'),
    1306: ('DisplayDataBlockParser.cpp', 'set BCAL data succeeded', 'dcp_bcal_ok'),
    1307: ('DisplayDataBlockParser.cpp', 'set BCAL data failed', 'dcp_bcal_failed'),
    328: ('AppleDCPDisplayService.cpp', 'reloading ADCl FDR data', 'property_reload'),
    19614: ('UPPipeDCP_H16GSC.cpp', 'ADCL already set', 'resource_already_set'),
    19623: ('UPPipeDCP_H16GSC.cpp', 'ADCL blob parsing', 'resource_result'),
}


def sites(d):
    assert d.startswith(b'UserCal: calling set_aft_gain\n\0', 0x84626C)
    verify(d, {0x32CA54: 'add x3, x3, #0x26c', 0x32CA5C: 'mov w2, #0x2b73',
               0x32CA60: 'bl #0x30938', 0x32CAA8: 'str s8, [x20, #0x1c]'})
    # The same wording appears in the framework, the loader and the device.
    # Validate the framework result site separately from the loader executable.
    v = Images()
    assert '0x1B6C99000    __TEXT' in info('-segments', FB)
    for pc, text in ((0x1B6CE0ACE, b'UserCalibration_ReadEAN failed:'),
                     (0x1B6CE0BA5, b'UserCalibration_WriteEAN EANSize write failed')):
        assert v.read(pc, len(text)) == text
    v.check({0x1B6CCCB4C: 'bl #0x1b8119fe0', 0x1B6CCCE94: 'bl #0x1b8119fe0'})
    v.check({0x1B6C9CD68: 'mov w0, #0x2f', 0x1B6C9CD78: 'blraaz x8',
             0x1B6C9CD90: 'cmp w0, #0', 0x1B6C9CD98: 'adrp x8, #0x1b6cd7000',
             0x1B6C9CD9C: 'add x8, x8, #0x896', 0x1B6C9CDA0: 'adrp x9, #0x1b6cd7000',
             0x1B6C9CDA4: 'add x9, x9, #0x873', 0x1B6C9CDA8: 'csel x21, x9, x8, ne',
             0x1B6C9CDB4: 'mov x1, x21', 0x1B6C99000+FRAMEWORK_PC-4: 'bl #0x1b8119fe0'})
    v.label('/usr/lib/system/libsystem_asl.dylib', v.stub(0x1B8119FE0), '_syslog')
    for addr, msg in zip([0x1B6CD7873, 0x1B6CD7896], PARSER_MESSAGES, strict=True):
        assert v.read(addr, len(msg)+2) == msg.encode()+b'\n\0'
    assert d.startswith(b'UserCal.cpp\0', 0x83B103)
    assert d.startswith(b' %s:trigger_user_cal_loader\n\0', 0x83B206)
    assert d.startswith(b' %s: Trigger reload of calibration data \n\0', 0x83B1DC)
    for p, line in ((0x32CB08, 11109), (0x32FF08, 10900), (0x2761F4, 237),
                    (0x276258, 244), (0x275CD4, 263), (0x1B7630, 1306),
                    (0x1B7650, 1307), (0x338694, 328), (0x2FF8D8, 19614),
                    (0x2FF9C4, 19623)):
        verify(d, {p: f'mov w2, #{line:#x}'})
    verify(d, {0x2761D0: 'b.ne #0x276200', 0x2761EC: 'add x3, x3, #0x1dc',
               0x27624C: 'add x1, x1, #0x103', 0x276250: 'add x3, x3, #0x206',
               0x275CC8: 'add x1, x1, #0x103', 0x275CCC: 'add x3, x3, #0x206',
               0x276260: 'bl #0x30938', 0x275CDC: 'bl #0x30938',
               0x2762A4: 'bl #0x1a2724', 0x275D20: 'bl #0x1a2724'})
    g = cfg(d, 0x275AF8, 0x276310)
    mandatory(g, 0x276038, 0x2762A4, 0x276250, 0x276258, 0x276260)
    mandatory(g, 0x275BB0, 0x275D20, 0x275CCC, 0x275CD4, 0x275CDC)


def device_event(row):
    if (row.get('processImagePath') != '/kernel' or
            (row.get('senderImageUUID') or '').lower() != RT or
            row.get('senderProgramCounter') != 0x35234):
        return None
    match = START.fullmatch((row.get('eventMessage') or '').strip())
    if not match:
        return None
    name, line, msg = match.groups()
    site = SITES.get(int(line))
    if site:
        source, literal, label = site
        if name in (source, source[-17:]) and literal in msg:
            return label
    if any(key in msg for key in ('trigger_user_cal_loader', 'set BCAL data',
                                  'reloading ADCl', 'Exit calibration')):
        return 'unassigned_dcp_marker'
    return None


def recent(minutes):
    if not 1 <= minutes <= 60*24*60:
        raise ValueError('Specify 1 to 86400 minutes')
    pred = ('process == "IOMFB_FDR_Loader" OR process == "Pro Display Calibrator" OR '
            'process == "com.apple.xpc.displaycalibratorXPCService" OR '
            '((process == "kernel" OR process == "WindowServer") AND (' +
            ' OR '.join('eventMessage CONTAINS[c] "'+s+'"' for s in KEYS) + '))')
    args = ['/usr/bin/log', 'show', '--style', 'ndjson', '--info', '--debug',
            '--last', f'{minutes}m', '--predicate', pred]
    with subprocess.Popen(args, stdout=subprocess.PIPE, text=True) as proc:
        for line in proc.stdout:
            if line.startswith('{'):
                yield json.loads(line)
        if proc.wait():
            raise RuntimeError('log show did not complete')


def summarize(rows, loader):
    """Separate boot timelines, process runs and firmware events.

    The timeline labels preserve order, not causation. A PID change or lookup
    of a second screen may never be used to complete a partial primary run.
    """
    boots, loader_rows = defaultdict(set), defaultdict(list)
    matched, other_lines = Counter(), set()
    for r in rows:
        b, t = r.get('bootUUID'), r.get('machTimestamp')
        if not b or not isinstance(t, int):
            continue
        proc = (r.get('processImagePath') or '').split('/')[-1]
        msg = (r.get('eventMessage') or '').strip()
        pc = r.get('senderProgramCounter')
        sender = (r.get('senderImageUUID') or '').lower()
        key = None
        if proc == 'kernel':
            key = device_event(r)
        elif proc == 'WindowServer' and sender == FB_UUID:
            if pc == 0x2A45C and 'IOMobileFramebufferSetPreset' in msg:
                key = 'preset_call'
            elif pc == 0x33B50 and msg.startswith('UserCalibration_ReadEAN failed:'):
                key = 'framework_ean_read_failure'
            elif pc == 0x33E98 and msg.startswith('UserCalibration_WriteEAN EANSize write failed'):
                key = 'framework_ean_write_failure'
            elif pc == FRAMEWORK_PC:
                key = PARSER_MESSAGES.get(msg, 'framework_bcal_result_unknown')
        elif proc == 'IOMFB_FDR_Loader':
            if (r.get('processImageUUID') or '').lower() != loader:
                other_lines.add((b, t, proc, r.get('processID'), 'different_loader_image'))
                continue
            loader_rows[b].append(r)
            if sender == loader:
                if pc == 0x38B0 and 'usercal: powering down' in msg.lower():
                    key = 'loader_before_down'
                elif pc == 0x38B0 and 'usercal: powering up' in msg.lower():
                    key = 'loader_before_up'
                elif pc == 0xD4C4:
                    key = 'loader_bcal_result_site'
                elif pc == 0xC6C and 'success adcl:' in msg.lower():
                    key = 'loader_adcl_success'
        elif proc in ('Pro Display Calibrator', 'com.apple.xpc.displaycalibratorXPCService'):
            other_lines.add((b, t, proc, r.get('processID'), 'calibrator_process_lines'))
        if key:
            boots[b].add((t, key))
    matched.update(k for *_, k in other_lines)
    reports = []
    for b in dict.fromkeys([*boots, *loader_rows]):
        timeline = sorted(boots[b])
        counts = Counter(k for t, k in timeline)
        matched.update(counts)
        reports.append(dict(order=[k for _, k in timeline],
                            time_ties=len(timeline) != len({t for t, _ in timeline}),
                            loader_runs=observed_instances(loader_rows[b], loader)))
    return dict(totals=dict(matched), boots=reports, verified_payload=None, live_backlight_state=None)


def test():
    test_log_matching()
    for line, (name, msg, label) in SITES.items():
        for n in (name, name[-17:]):
            r = dict(processImagePath='/kernel', senderImageUUID=RT, senderProgramCounter=0x35234,
                     bootUUID='test', machTimestamp=1, eventMessage=f'[DCP:{n}:{line}] {msg}')
            assert device_event(r) == label
            assert not device_event(dict(r, eventMessage=r['eventMessage'].replace('DCP:', 'DCPEXT:')))
            assert not device_event(dict(r, senderImageUUID='other'))
            assert not device_event(dict(r, senderProgramCounter=0))
            assert device_event(dict(r, eventMessage=f'[DCP:other.cpp:{line}] {msg}')) != label
    exit_row = dict(r, eventMessage='[DCP:UserCal.cpp:244] set_usercalibration_state:trigger_user_cal_loader')
    reset_row = dict(exit_row, bootUUID='second', eventMessage='[DCP:UserCal.cpp:263] trigger_user_cal_loader')
    result = summarize([reset_row, exit_row, exit_row], 'test')
    assert result['totals'] == {'reset_before_d103': 1, 'exit_before_d103': 1}
    assert len(result['boots']) == 2 and all(not b['loader_runs'] for b in result['boots'])
    for msg, label in PARSER_MESSAGES.items():
        fw = dict(r, processImagePath='/System/WindowServer', senderImageUUID=FB_UUID,
                  senderProgramCounter=FRAMEWORK_PC, eventMessage=msg)
        data = summarize([fw, fw, dict(fw, senderProgramCounter=0xD4C4),
                          dict(fw, senderImageUUID='other')], 'test')
        assert data['totals'] == {label: 1} and not data['boots'][0]['loader_runs']
    for pc, msg, key in [
        (0x33B50, 'UserCalibration_ReadEAN failed: 0xE00002F0', 'framework_ean_read_failure'),
        (0x33E98, 'UserCalibration_WriteEAN EANSize write failed', 'framework_ean_write_failure'),
    ]:
        row = dict(r, processImagePath='/System/WindowServer', senderImageUUID=FB_UUID,
                   senderProgramCounter=pc, eventMessage=msg)
        report = summarize([row, row, dict(row, senderProgramCounter=pc-4),
                            dict(row, senderImageUUID='other')], 'test')
        assert report['totals'] == {key: 1}


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--last-minutes', type=int)
    parser.add_argument('ndjson', nargs='*')
    args = parser.parse_args()
    if bool(args.ndjson) == (args.last_minutes is not None):
        parser.error('Provide NDJSON file(s) or --last-minutes N')
    sites(image())
    test()
    inputs = read_log(args.ndjson) if args.ndjson else recent(args.last_minutes)
    print(json.dumps(summarize(inputs, installed()), indent=2))
