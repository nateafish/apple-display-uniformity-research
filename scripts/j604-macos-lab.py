#!/usr/bin/env python3
"""Read-only J604 display service inventory. No service open, power requests or raw logs."""
import argparse
import collections
import ctypes
import datetime as dt
import json
import plistlib
import re
import subprocess
import sys
import time


def query(cmd, timeout=6):
    try:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return p.stdout if p.returncode == 0 else None


def field(cmd, pattern):
    value = (query(cmd) or b'').decode('ascii', 'replace').strip()
    return value if re.fullmatch(pattern, value) else 'unknown'


def plist(cmd, kind):
    data = query(cmd)
    if not data:
        return None
    try:
        obj = plistlib.loads(data)
    except Exception:
        return None
    return obj if isinstance(obj, kind) else None


def number(v):
    if isinstance(v, bytes) and len(v) in (4, 8):
        return int.from_bytes(v, 'little')
    if type(v) is int:
        return v
    if isinstance(v, str) and re.fullmatch(r'0x[0-9a-fA-F]+|[0-9]+', v):
        return int(v, 16 if v.startswith('0x') else 10)
    return None


def topology(data, driver=False):
    """Use the IOService ancestor chain. Keep names and entry IDs in memory only."""
    if not data:
        return None
    stack, found = [], []
    for row in data.decode('utf-8', 'replace').splitlines():
        level = row.find('+-o ')
        if level < 0:
            continue
        while stack and stack[-1][0] >= level:
            stack.pop()
        name = row[level + 4:].split('<class ', 1)[0].strip().split('@')[0].lower()
        if name == ('appledcpexpert' if driver else 'dcpexpert-service'):
            names = {value for _, value in stack}
            internal = bool(names & {'dcp', 'dcp0', 'disp0', 'display-subsystem', 'dcp0-expert'})
            external_expert = any(re.fullmatch(r'dcpext[0-9]+-expert', n) for n in names)
            external = any(re.fullmatch(r'dcp-?ext-?[0-9]*|ext-display-subsystem-?[0-9]*', n)
                           for n in names) or external_expert
            role = ('internal_candidate' if internal else 'external_candidate') \
                if internal != external else 'unknown'
            hit = re.search(r'\bid (0x[0-9a-fA-F]+)\b', row)
            found.append((role, number(hit.group(1)) if hit else None,
                          ('<class AppleDCPExpert,' if driver else '<class AFKEPInterfaceKextV2,') in row))
        stack.append((level, name))
    return found if stack else None


def inventory(tree, experts, endpoints):
    nodes = topology(tree)
    if nodes is None:
        return {'registry': 'unavailable'}
    out = {'endpoints': len(nodes), 'v2': sum(v for _, _, v in nodes),
           'ancestry': dict(collections.Counter(r for r, _, _ in nodes)),
           'expert_nodes': len(experts) if experts is not None else None,
           'internal_binding': 'unknown'}
    candidates = [i for r, i, v in nodes if r == 'internal_candidate' and v]
    if len(candidates) != 1 or candidates[0] is None or not experts:
        return out
    matched = [p for p in experts if isinstance(p, dict)
               and number(p.get('dcpexpert-epi')) == candidates[0]]
    same = [p for p in endpoints or [] if isinstance(p, dict)
            and number(p.get('IORegistryEntryID')) == candidates[0]]
    # Separate trees. Never substitute a role match for the published endpoint ID.
    if len(matched) == 1:
        out['internal_binding'] = 'single_candidate_matched'
    elif not matched and not any('dcpexpert-epi' in p for p in experts if isinstance(p, dict)):
        driver_ids = [i for r, i, ok in topology(tree, driver=True)
                      if r == 'internal_candidate' and ok]
        matched = [p for p in experts if isinstance(p, dict) and p.get('role') == 'DCP']
        if (len(driver_ids) != 1 or driver_ids[0] is None or len(matched) != 1
                or number(matched[0].get('IORegistryEntryID')) != driver_ids[0]
                or len(same) != 1 or same[0].get('role') != 'DCP'
                or sum(p.get('role') == 'DCP' for p in endpoints if isinstance(p, dict)) != 1):
            return out
        out['internal_binding'] = 'role_and_ancestry_only'
    else:
        return out
    state = number(matched[0].get('DCPExpertPowerState'))
    out['expert_power_code'] = state if state is not None and 0 <= state <= 255 else None
    retained = matched[0].get('DCPPowerRetained')
    out['retained'] = retained if type(retained) is bool else None
    # A class declaration alone conveys no permission to use a service.
    power = number(matched[0].get('DCPPowerState'))
    out['dcp_power_code'] = power if power is not None and 0 <= power <= 255 else None
    if len(same) == 1:
        out['client_class_key_present'] = 'IOUserClientClass' in same[0]
        debug = same[0].get('DebugState')
        if isinstance(debug, dict):
            out['endpoint'] = {k: debug[k] for k in ('isOpen', 'session-count', 'state',
                               'enqueued-commands', 'handled-responses')
                               if type(debug.get(k)) is int and 0 <= debug[k] <= 0xffffffff}
    return out


def screen():
    """Observe the unique built-in display even when other screens are online."""
    try:
        cg = ctypes.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
        u = ctypes.c_uint32
        ids, count = (u * 16)(), u()
        cg.CGGetOnlineDisplayList.argtypes = [u, ctypes.POINTER(u), ctypes.POINTER(u)]
        if cg.CGGetOnlineDisplayList(16, ids, ctypes.byref(count)) != 0:
            return 'unknown'
        for fn in (cg.CGDisplayIsBuiltin, cg.CGDisplayIsAsleep):
            fn.argtypes, fn.restype = [u], u
        builtins = [i for i in ids[:count.value] if cg.CGDisplayIsBuiltin(i)]
        if count.value >= len(ids) or len(builtins) != 1:
            return 'topology_uncertain'
        return 'asleep' if cg.CGDisplayIsAsleep(builtins[0]) else 'awake'
    except (AttributeError, OSError, ctypes.ArgumentError):
        return 'unknown'


def sample():
    cmd = ['/usr/sbin/ioreg', '-p', 'IOService']
    before = screen()
    tree = query(cmd + ['-w', '0'])
    experts = plist(cmd + ['-r', '-a', '-l', '-d', '1', '-c', 'AppleDCPExpert'], list)
    endpoints = plist(cmd + ['-r', '-a', '-l', '-d', '1', '-n', 'dcpexpert-service'], list)
    s = inventory(tree, experts, endpoints)
    s['screen'] = before if screen() == before else 'transition'
    return s


MARKERS = {
    'reload': 'reloading adcl fdr data',
    'bcal_ok': 'set bcal data succeeded',
    'bcal_error': 'set bcal data failed',
    'parse': 'adcl blob parsing',
    'already_set': 'adcl already set',
    'lus_error': 'failed to set lus lut',
    'display_off': 'power on -> off',
    'display_on': 'power off -> on',
    'backlight_off_request': 'iomfb enable_backlight_gated: enable: 0',
    'backlight_on_request': 'iomfb enable_backlight_gated: enable: 1',
    'backlight_enabling': 'enable_backlight_gated: enabling backlight',
    'm3_disabling': 'power_down_m3: disabling m3',
    'device_off_request': 'set_device_enabled_gated: current state: 1, requested state: 0',
    'device_on_request': 'set_device_enabled_gated: current state: 0, requested state: 1',
    'blm_m3_imem': 'load blm m3 imem',
    'blm_m3_dmem': 'load blm m3 dmem',
    'blm_enabled': 'blm_en 1',
    'loader_verified': 'success adcl:',
}


BOOT_MARKERS = {
    **MARKERS,
    'ap_services': 'start_ios_gated(): created ap services',
    'pending_hpd': 'start_ios_gated: trigger pending hpd notification',
    'flushed_rtps': 'start_ios_gated(): flushed rtps',
    'device_stays_on': 'set_device_enabled_gated: current state: 1, requested state: 1',
    'hardware_boot_error': 'start_hardware_boot failed',
    'apt_m3_imem': 'load apt m3 imem',
    'prc_config': 'prc_set_tab_config: polarities count',
}


def logs(data, boot=None):
    if data is None:
        return {'status': 'unavailable'}
    counts, sequence, skipped, seen = collections.Counter(), [], 0, 0
    relative, origin, timed = [], None, 0
    handoff = []
    markers = MARKERS if boot is None else BOOT_MARKERS
    for line in data.splitlines():
        try:
            record = json.loads(line)
        except (ValueError, TypeError):
            skipped += 1
            continue
        if not isinstance(record, dict):
            continue
        source = str(record.get('processImagePath', '')).rsplit('/', 1)[-1]
        if source not in ('kernel', 'IOMFB_FDR_Loader'):
            continue
        if boot is not None:
            try:
                stamp = dt.datetime.strptime(record.get('timestamp'), '%Y-%m-%d %H:%M:%S.%f%z')
            except (TypeError, ValueError):
                skipped += 1
                continue
            if not boot <= stamp.timestamp() < boot + 60:
                continue
        seen += 1
        msg = str(record.get('eventMessage', '')).lower()
        tags = set(re.findall(r'\[(dcp(?:ext\d+|0)?):', msg))
        role = ('internal' if tags in ({'dcp'}, {'dcp0'}) else
                'external' if tags and all(t.startswith('dcpext') for t in tags) else 'unknown')
        for label, marker in markers.items():
            if label in ('display_off', 'display_on') and 'iomfb' not in msg:
                continue
            if marker in msg:
                key = ('kernel.' + role + '.' if source == 'kernel' else 'loader.') + label
                counts[key] += 1
                if not sequence or sequence[-1] != key:
                    sequence.append(key)
                if boot is not None:
                    if key.startswith('kernel.internal.') or key == 'loader.loader_verified':
                        handoff.append((stamp, key))
                    continue
                if source == 'kernel' and role == 'internal':
                    try:
                        stamp = dt.datetime.strptime(record.get('timestamp'), '%Y-%m-%d %H:%M:%S.%f%z')
                    except (TypeError, ValueError):
                        continue
                    if origin is None:
                        origin = stamp
                    timed += 1
                    if timed <= 64:
                        relative.append([label, round((stamp - origin).total_seconds() * 1000, 3)])
    if boot is not None:
        handoff.sort(key=lambda row: row[0])
        anchors = [t for t, k in handoff if k == 'kernel.internal.ap_services']
        return {'status': 'anchored' if anchors else 'no_internal_ap_marker',
                'ap_markers': len(anchors), 'counts': dict(counts), 'unparsed_rows': skipped,
                'ms_from_first_internal_ap': [
                    [k, round((t - anchors[0]).total_seconds() * 1000, 3)]
                    for t, k in handoff[:128]] if anchors else [],
                'truncated': len(handoff) > 128}
    return {'status': 'matches' if counts else 'no_visible_markers',
            'source_rows': seen, 'unparsed_rows': skipped, 'counts': dict(counts),
            'internal_ms_from_first_marker': relative, 'timeline_truncated': timed > len(relative),
            'first_48_groups': sequence[:48], 'truncated': len(sequence) > 48}


def recent(boot, start, *, handoff=False):
    start = max(boot, start)
    fmt = dt.datetime.fromtimestamp(start).strftime('%Y-%m-%d %H:%M:%S')
    keys = ('ADCL', 'BCAL', 'IOMFB', 'AppleDCP', 'LUS LUT', 'blm_en',
            'power off -> on', 'power on -> off', 'enable_backlight_gated',
            'power_down_M3', 'set_device_enabled_gated')
    if handoff:
        keys += ('[DCP:', '[DCP0:', 'start_ios_gated')
    filt = ' OR '.join('eventMessage CONTAINS[c] "' + k + '"' for k in keys)
    pred = 'process == "IOMFB_FDR_Loader" OR (process == "kernel" AND (' + filt + '))'
    end = ['--end', dt.datetime.fromtimestamp(boot + 60).strftime('%Y-%m-%d %H:%M:%S')] if handoff else []
    return logs(query(['/usr/bin/log', 'show', '--start', fmt, *end, '--style', 'ndjson',
                       '--info', '--predicate', pred], timeout=35), boot if handoff else None)


def self_test():
    tree = b"""+-o Root
  +-o dcp@1  <class example, id 0x1>
  | +-o dcpexpert-service  <class AFKEPInterfaceKextV2, id 0xf123>
  +-o dcpext0@2  <class example, id 0x2>
  | +-o dcpexpert-service  <class AFKEPInterfaceKextV2, id 0xf124>
  +-o dcpext1  <class example, id 0x3>
    +-o dcpexpert-service  <class AFKEPInterfaceKextV2, id 0xf125>
"""
    p = [{'dcpexpert-epi': 0xf123, 'DCPExpertPowerState': 2, 'extra': 'PRIVATE'}]
    ep = [{'IORegistryEntryID': 0xf123, 'IOUserClientClass': 'PRIVATE'}]
    result = inventory(tree, p, ep)
    assert result['ancestry'] == {'internal_candidate': 1, 'external_candidate': 2}
    assert result['expert_power_code'] == 2 and result['client_class_key_present']
    assert inventory(tree + tree, p, ep)['internal_binding'] == 'unknown'
    assert inventory(tree, p + p, ep)['internal_binding'] == 'unknown'
    assert inventory(None, None, None)['registry'] == 'unavailable'
    assert inventory(tree.replace(b'dcp@', b'xyz@'), p, ep)['internal_binding'] == 'unknown'
    assert inventory(tree, None, [])['internal_binding'] == 'unknown'
    role_tree = tree + b"""  +-o dcp0-expert@1  <class example, id 0xf121>
    +-o AppleDCPExpert  <class AppleDCPExpert, id 0xf122>
"""
    e = [{'role': 'DCP', 'IORegistryEntryID': 0xf122}]
    a = [{'role': 'DCP', 'IORegistryEntryID': 0xf123, 'DebugState': {'isOpen': 0, 'other': 'PRIVATE'}}]
    sample_role = inventory(role_tree, e, a)
    assert sample_role['internal_binding'] == 'role_and_ancestry_only'
    assert sample_role['endpoint'] == {'isOpen': 0}
    assert inventory(role_tree, e * 2, a)['internal_binding'] == 'unknown'
    assert inventory(role_tree, e, a * 2)['internal_binding'] == 'unknown'
    assert inventory(role_tree, [dict(e[0], **{'dcpexpert-epi': 7})], a)['internal_binding'] == 'unknown'
    assert inventory(role_tree, e, [dict(a[0], role='DCPEXT0')])['internal_binding'] == 'unknown'
    assert logs(None)['status'] == 'unavailable'
    assert logs(b'')['status'] == 'no_visible_markers'
    events = [('kernel', 'unrelated power off -> on'), ('other', 'set BCAL data succeeded'), ('kernel', 'reloading ADCl FDR data'),
              ('kernel', 'set BCAL data succeeded'), ('kernel', 'IOMFB: power off -> on'),
              ('IOMFB_FDR_Loader', 'set BCAL data failed'),
              ('kernel', '[DCPEXT0:foo] IOMFB: power on -> off'),
              ('kernel', '[DCP:foo] IOMFB: power off -> on')]
    raw = '\n'.join(json.dumps({'processImagePath': '/' + src,
                                'eventMessage': msg + ' PRIVATE'}) for src, msg in events)
    log = logs(raw)
    assert log['first_48_groups'] == ['kernel.unknown.reload', 'kernel.unknown.bcal_ok',
                                      'kernel.unknown.display_on', 'loader.bcal_error',
                                      'kernel.external.display_off', 'kernel.internal.display_on']
    assert not re.search('PRIVATE|f123|61731', json.dumps([result, log]))
    rows = [json.dumps({'processImagePath': '/kernel', 'eventMessage': msg,
                        'timestamp': f'2026-12-27 11:01:02.{i:03}000+0800'})
            for i, msg in enumerate(('[DCPEXT1:foo] IOMFB: power off -> on',
                                     '[DCP:foo] IOMFB: power off -> on',
                                     '[DCP:foo] enable_backlight_gated: enable: 1, skip backlight',
                                     '[DCP:foo] IOMFB enable_backlight_gated: enable: 1'))]
    assert logs('\n'.join(rows))['internal_ms_from_first_marker'] == [
        ['display_on', 0], ['backlight_on_request', 2]]
    fixture = '\n'.join(json.dumps({'processImagePath': '/' + src, 'eventMessage': msg + ' PRIVATE',
                                    'timestamp': '1970-01-01 00:' + t + '.000000+0000'})
                        for t, src, msg in [
                            ('00:03', 'kernel', '[DCP:foo] load APT M3 IMem'),
                            ('00:01', 'kernel', '[DCPEXT0:foo] start_ios_gated(): Created AP Services'),
                            ('00:02', 'kernel', '[DCP:foo] start_ios_gated(): Created AP Services'),
                            ('00:04', 'IOMFB_FDR_Loader', 'success ADCL:'),
                            ('01:00', 'kernel', '[DCP:foo] load BLM M3 IMem')])
    handoff = logs(fixture, 0)
    assert handoff['ms_from_first_internal_ap'] == [
        ['kernel.internal.ap_services', 0], ['kernel.internal.apt_m3_imem', 1000],
        ['loader.loader_verified', 2000]]
    assert 'PRIVATE' not in json.dumps(handoff)
    assert logs(b'', 0)['status'] == 'no_internal_ap_marker'
    print('self-test passed')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--self-test', action='store_true')
    ap.add_argument('--boot-handoff', action='store_true',
                    help='Summarize only the first minute of the current boot from retained logs')
    ap.add_argument('--watch', type=int, default=0, metavar='SECONDS',
                    help='Observe changes for up to 120 s, without requesting screen sleep')
    args = ap.parse_args()
    if args.self_test:
        if not __debug__:
            ap.error('self-test needs assertions')
        return self_test()
    if not 0 <= args.watch <= 120:
        ap.error('watch must be 0..120')
    if sys.platform != 'darwin':
        raise SystemExit('macOS required. For fixture tests use --self-test.')
    if field(['/usr/sbin/sysctl', '-n', 'hw.model'], 'Mac16,1') != 'Mac16,1':
        raise SystemExit('J604 not confirmed')
    start = int(time.time())
    build = field(['/usr/bin/sw_vers', '-buildVersion'], r'\d{2}[A-Z]\d{1,6}[a-z]?')
    if args.boot_handoff:
        if args.watch:
            ap.error('--boot-handoff cannot be combined with --watch')
        raw = query(['/usr/sbin/sysctl', '-n', 'kern.boottime']) or b''
        match = re.search(rb'\bsec\s*=\s*(\d+)', raw)
        if not match or not 0 < int(match[1]) <= start:
            raise SystemExit('Boot time unavailable')
        boot = int(match[1])
        print(json.dumps({'build': build, 'elapsed_60s': start >= boot + 60,
                          'boot_handoff': recent(boot, boot, handoff=True)}))
        return
    disk = plist(['/usr/sbin/diskutil', 'info', '-plist', '/'], dict) or {}
    free = number(disk.get('APFSContainerFree'))
    print(json.dumps({'build': build, 'same_build_as_v3_reference': build == '26B123'
                      if build != 'unknown' else None,
                      'shared_container_free_GiB': free // (1 << 30) if free is not None else None}))
    t0, last = time.monotonic(), None
    while True:
        snap = sample()
        t = time.monotonic() - t0
        if snap != last:
            print(json.dumps({'elapsed_s': round(t, 2), 'snapshot': snap}), flush=True)
            last = snap
        if t >= args.watch:
            break
        time.sleep(min(1, args.watch - t))
    raw = query(['/usr/sbin/sysctl', '-n', 'kern.boottime']) or b''
    match = re.search(rb'\bsec\s*=\s*(\d+)', raw)
    if not match or not 0 < int(match[1]) <= start:
        print('{"log":"boot_time_unavailable"}')
        return
    boot = int(match[1])
    window = start - (5 if args.watch else 1800)
    print(json.dumps({'window': 'since_boot' if boot >= window else 'recent',
                      'log': recent(boot, window)}))


if __name__ == '__main__':
    main()
