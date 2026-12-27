"""J604 macOS 26D5036l. Inspect a bounded slice of the current boot, on demand.

Use existing Unified Log messages and local metadata. No service open, trace
enablement, display operation, log file, identifier output or settings change.
Report observed events even if the exact two-session pattern is missing.
Never infer a hardware power cycle from a fresh kernel boot.
"""
from collections import Counter
from datetime import datetime
import json
import re
import subprocess
import sys

from j604_cold_edges import additional, link, mappings
from j604_cold_observe import images, label, ms_per_tick, read_log, session
from j604_cold_window import pair
from j604_loader_launch import FB_UUID
from j604_loader_observe import KEYS, PARSER_MESSAGES, FRAMEWORK_PC

KERNEL = ('[DCP:', '[DCP0:', 'EAN StartDevice Done', 'pmu fault log:')
WS = ('Display 1 ', 'IOMFBDisplay::', 'Server::set_display_state', 'Calibration toolbox command',
      'Calibration failed to query calibrated backlight', 'Parser ', *KEYS)


def predicate():
    def has(keys):
        return '('+' OR '.join('eventMessage CONTAINS[c] '+json.dumps(x) for x in keys)+')'

    return ('process == "IOMFB_FDR_Loader" OR '
            '(process == "launchd" AND eventMessage CONTAINS[c] "iomfb_fdr_loader") OR '
            '(process == "kernel" AND '+has(KERNEL)+') OR '
            '(process == "WindowServer" AND '+has(WS)+')')


def sysctl(key):
    return subprocess.check_output(['/usr/sbin/sysctl', '-n', 'kern.'+key], text=True).strip()


def recent():
    raw = sysctl('boottime')
    epoch = int(re.search(r'\bsec = (\d+)', raw)[1])

    def date(t):
        return datetime.fromtimestamp(t).strftime('%Y-%m-%d %H:%M:%S')

    # Wall time merely bounds the query. All event joins use kernel time.
    command = ['/usr/bin/log', 'show', '--style', 'ndjson', '--info', '--debug',
               '--start', date(epoch-30), '--end', date(epoch+120),
               '--predicate', predicate()]
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True) as p:
        for line in p.stdout:
            if line.startswith('{'):
                yield json.loads(line)
        if p.wait():
            raise RuntimeError('The boot log query did not complete')


def inspect(rows, ids, scale, boot):
    events, extras, observed, pmu = {}, {}, {}, set()
    mismatched = set()
    for row in rows:
        if (row.get('bootUUID') or '').lower() != boot:
            continue
        t, pid, tid = (row.get(k) for k in ('machTimestamp', 'processID', 'threadID'))
        if type(t) is not int or type(pid) is not int or not tid or not 0 < t*scale < 90000:
            continue
        pc = row.get('senderProgramCounter')
        proc = (row.get('processImagePath') or '').split('/')[-1]
        sender = (row.get('senderImageUUID') or '').lower()
        loader = (row.get('processImageUUID') or '').lower()
        msg = (row.get('eventMessage') or '').strip()
        if proc == 'kernel' and (row.get('senderImagePath') or '').endswith('/AppleSPMIPMU'):
            if pc == 0x7BAC and msg.startswith('pmu fault log:'):
                pmu.add(t)
        if proc == 'IOMFB_FDR_Loader' and loader != ids[0]:
            mismatched.add((t, pid, tid))
        k, extra = label(row, ids), additional(row, ids)
        if k or loader == ids[0] or (proc == 'WindowServer' and msg.startswith(
                ('Display 1 set power state ', 'Server::set_display_state display_id=1 ',
                 'IOMFBDisplay::set_display_state display_id=1 '))):
            events[t, k, pid, tid, pc] = row
        if extra:
            extras[t, extra, pid, tid] = row
        if proc == 'WindowServer' and sender == FB_UUID and pc == FRAMEWORK_PC:
            k = PARSER_MESSAGES.get(msg, 'framework_bcal_result_unknown')
        if k or extra:
            observed[t, pid, tid, pc] = k or extra
    base = session(events, ids[0], scale) if events else None
    edges = link(events, extras, ids, scale) if base else None
    transition = pair(events, ids, scale) if base else None
    counts = Counter(observed.values())
    times = {}
    for (t, *_), k in sorted(observed.items()):
        times.setdefault(k, t)

    def delta(a, b):
        if a in times and b in times:
            return round((times[b]-times[a])*scale, 3)
        return None

    return dict(earliest_ms_from_first_on={k: delta('on', k) for k in
                ('ean_ready', 'gain_object', 'positive', 'enumerating', 'source2', 'source4',
                 'loader_power', 'loader_block47', 'framework_bcal_ok', 'dcp_bcal_ok')},
                labels=dict(sorted(counts.items())), other_loader_rows=len(mismatched),
                pmu_rows=len(pmu), window_transitions=transition,
                observed_full_pattern=bool(base and edges and transition and not mismatched),
                actual_activity_bit=None, physical_cold_start=None,
                order_matches_reference=edges['same_order'] if edges else None,
                second_power_after_exit=edges['service_inactive_before_second_power_log'] if edges else None)


def audit(paths):
    mappings()
    ids, scale = images(), ms_per_tick()
    current = sysctl('bootsessionuuid').lower()
    assert re.fullmatch('[0-9a-f-]{36}', current)
    out = inspect(read_log(paths) if paths else recent(), ids, scale, current)
    if current != sysctl('bootsessionuuid').lower():
        raise RuntimeError('The boot session changed during the query')
    out['current_kernel_bootreason_present'] = bool(sysctl('bootreason'))
    out['current_shutdownreason_mentions_ap_restart'] = 'ap_restart' in sysctl('shutdownreason').split()
    return out


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(sys.argv[1:]), indent=2))
