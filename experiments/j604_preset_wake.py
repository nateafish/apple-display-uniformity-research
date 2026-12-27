"""J604 26D5036l. Check the ordinary preset gate and summarize a local event window.

No display commands. Run only isolated arithmetic and branches in private emulator
memory. No firmware logging, external calls, device access or changes to presets.
"""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
import json
import re
import struct
import subprocess

from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_PROT_READ, UC_PROT_EXEC, UC_PROT_WRITE
from unicorn.arm64_const import (UC_ARM64_REG_PC as PC, UC_ARM64_REG_X0 as X0,
                                UC_ARM64_REG_X20 as X20, UC_ARM64_REG_X22 as X22)
from bcal_user_exit_static import DIGEST, dcp_file, transitions
from bcal_preset_led_static import host_preset, selector
from bcal_hibernate_static import audit
from j604_native_loader import installed, RESULTS, current_panel


def gate(d):
    # Normal block 62 case only. Four non-overlapping snippets: update the
    # reference flag, evaluate the state, return a boolean, and branch on it.
    u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    u.mem_map(0x260000, 0x10000, UC_PROT_READ | UC_PROT_EXEC)
    u.mem_map(0x320000, 0x10000, UC_PROT_READ | UC_PROT_EXEC)
    u.mem_map(0x100000, 0x10000, UC_PROT_READ | UC_PROT_WRITE)
    for a, b in ((0x32fe70, 0x32fe90), (0x261d9c, 0x261db0), (0x261df0, 0x261df4),
                 (0x261e00, 0x261e04), (0x32feec, 0x32fef0)):
        u.mem_write(a, d[a:b])

    def run(a, b, count):
        u.emu_start(a, b, count=count)
        return u.reg_read(PC)

    main, obj, flags, data = 0x100000, 0x101000, 0x102000, 0x103000
    result = {}
    for state in (None, 1, 2, 3):
        u.mem_write(main + 0x1c8, struct.pack('<Q', obj if state else 0))
        u.mem_write(obj + 0x18, struct.pack('<I', state or 0))
        for old in (0, 1):
            for new in (0, 1):
                u.reg_write(X20, data)
                u.reg_write(X22, flags)
                u.mem_write(flags, bytes([old, 0, 255]))
                u.mem_write(data + 8, bytes([1-new]))
                assert run(0x32fe70, 0x32fe90, 8) == 0x32fe90
                assert u.mem_read(flags, 3) == bytes([new, 0, old ^ new])
                u.reg_write(X0, main)
                p = run(0x261d9c, 0x261db0, 5 if state else 2)
                # Omit only the diagnostic log on the true path.
                if p == 0x261db0:
                    assert run(0x261df0, 0x261df4, 1) == 0x261df4
                else:
                    assert p == 0x261e00
                    assert run(p, p+4, 1) == p+4
                p = run(0x32feec, 0x32fef0, 1)
                assert p in (0x32fef0, 0x32ff1c)
                result[state, old, new] = p == 0x32fef0
                assert result[state, old, new] == (state in (2, 3))
    return {str(s): sum(hit for (v, _, _), hit in result.items() if v == s)
            for s in (None, 1, 2, 3)}


def static_checks():
    raw = dcp_file('*/boot/*/usr/standalone/firmware/FUD/DCP.img4')
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    d = raw[4096:]
    transitions(d)
    selector(d)
    return dict(preset=host_preset(), request3_branches_out_of_four=gate(d),
                wake_request=audit()['launch_request'])


def events(lines, image):
    for line in lines:
        if not line.strip() or line.startswith('Filtering the log data using'):
            continue
        r = json.loads(line)
        if not r.get('timestamp') or not r.get('eventMessage'):
            continue
        process = (r.get('processImagePath') or '').split('/')[-1]
        msg = r['eventMessage'].lower()
        kinds = []
        if process == 'WindowServer' and 'iomobileframebuffersetpreset' in msg:
            if (r.get('senderImagePath') or '').endswith('/IOMobileFramebuffer'):
                kinds.append('preset_call')
        elif process == 'powerd':
            for key, label in [('entering sleep state', 'sleep'), ('darkwake to fullwake', 'full'),
                               ('darkwake from', 'dark'), ('wake from', 'wake')]:
                if key in msg:
                    kinds.append(label)
                    break
        elif process == 'IOMFB_FDR_Loader':
            kinds.append('loader_process_log')
            if (r.get('senderImageUUID') or '').lower() == image:
                for key, label in [('success adcl:', 'loader_adcl'), ('usercal: powering', 'user_power'),
                                   ('set bcal data succeeded', 'loader_ok'), ('set bcal data failed', 'loader_fail')]:
                    if key in msg:
                        kinds.append(label)
                if RESULTS.get(r.get('senderProgramCounter')) == 'BCAL':
                    kinds.append('loader_47_result')
        elif process == 'kernel' and re.search(r'\[dcp0?:', msg) and 'dcpext' not in msg:
            for key, label in [('created ap services', 'attach'), ('blm_en 1', 'blm_on'),
                               ('quiescing callback', 'quiesce'), ('calling get_aft_gain', 'gain'),
                               ('set bcal data succeeded', 'dcp_ok'), ('set bcal data failed', 'dcp_fail'),
                               ('reloading adcl', 'reload'), ('adcl blob parsing', 'parse'),
                               ('trigger_user_cal_loader', 'user_request'), ('usercal: set user cal state', 'user_state'),
                               ('iomfblaunchfdr', 'launch_property'), ('load blm m3 imem', 'blm_imem'),
                               ('load blm m3 dmem', 'blm_dmem'), ('clearing m3 reset', 'm3_release'),
                               ('set_device_enabled_gated: current state: 1, requested state: 0', 'off'),
                               ('set_device_enabled_gated: current state: 0, requested state: 1', 'on')]:
                if key in msg:
                    kinds.append(label)
        for k in kinds:
            yield r.get('bootUUID'), datetime.fromisoformat(r['timestamp']).timestamp(), k


def summary(lines, image):
    # A partial historical log from another boot is never a negative control.
    by_boot = {}
    for b, t, k in events(lines, image):
        if not b:
            raise ValueError('log show with bootUUID required')
        by_boot.setdefault(b, []).append((t, k))
    result = []
    for group in by_boot.values():
        group.sort()
        counts = Counter(k for _, k in group)
        pairs = []
        for i, (t, k) in enumerate(group):
            if k != 'preset_call':
                continue
            def nearest(labels, seq):
                return next((round(1000*(s-t), 2) for s, a in seq if a in labels), None)
            pairs.append(dict(previous_full_wake_ms=nearest({'full','wake'}, reversed(group[:i])),
                              previous_loader_adcl_ms=nearest({'loader_adcl'}, reversed(group[:i])),
                              next_gain_ms=nearest({'gain'}, group[i+1:])))
        anchor = group[0][0]
        timeline = [[round((t-anchor)*1000, 2), k] for t, k in group if k != 'loader_process_log']
        result.append(dict(counts=dict(counts), preset_calls=pairs, timeline_ms=timeline))
    return result


def recent(minutes):
    terms = ['preset', 'set_device_enabled_gated', 'created ap services', 'quiescing callback',
             'usercal:', 'trigger_user_cal_loader', 'iomfblaunchfdr', 'set bcal', 'adcl', 'blm_en',
             'load blm m3', 'clearing m3 reset', 'entering sleep state', 'wake from', 'darkwake to fullwake']
    pred = ('process == "IOMFB_FDR_Loader" OR ((process == "kernel" OR process == "powerd" OR '
            'process == "WindowServer") AND (' +
            ' OR '.join(f'eventMessage CONTAINS[c] "{k}"' for k in terms) + '))')
    data = subprocess.check_output(['/usr/bin/log', 'show', '--last', f'{minutes}m', '--style', 'ndjson',
                                    '--info', '--debug', '--predicate', pred], text=True, timeout=420)
    return summary(data.splitlines(), installed())


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--minutes', type=int, help='also summarize retained events over this interval')
    args = parser.parse_args()
    out = static_checks()
    if args.minutes is not None:
        if not 1 <= args.minutes <= 43200:
            parser.error('minutes must be between 1 and 43200')
        out.update(boots=recent(args.minutes), panel_now=current_panel())
    print(json.dumps(out, indent=2))
