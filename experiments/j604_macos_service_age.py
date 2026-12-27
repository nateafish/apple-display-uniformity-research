"""26D5036l, native macOS. Date the current panel's registry entry by ordering.
Uses ordinary registry enumeration and same-boot logs. Never opens a service.
Only aggregate counts and relative time are printed.
"""
from datetime import datetime
import json
from pathlib import Path
import re
import subprocess
import sys

from bcal_hibernate_static import boot_image, inspect, verify
import plistlib


def allocation():
    data = boot_image()
    symbols, _ = inspect(data)
    for pc, name in [(0xc4efcf4, '14attachToParent'), (0xc4ec47c, '4init'),
                     (0xc4f5a94, '18getRegistryEntryID')]:
        assert 'IORegistryEntry'+name in symbols[pc]
    verify(data, {
        0xc4f5a98: 'ldr x8, [x0, #0x10]', 0xc4f5aa0: 'ldr x0, [x8, #8]',
        0xc4efd48: 'ldr x8, [x20, #0x10]', 0xc4efd4c: 'ldr x9, [x8, #8]',
        0xc4efd50: 'cbz x9, #0xc4efd64', 0xc4efd58: 'b #0xc4efd88',
        0xc4efd64: 'adrp x9, #0xcb24000', 0xc4efd68: 'ldr x10, [x9, #0x358]',
        0xc4efd6c: 'add x10, x10, #1', 0xc4efd70: 'str x10, [x9, #0x358]',
        0xc4efd74: 'str x10, [x8, #8]',
        0xc4ec508: 'adrp x8, #0xcb24000', 0xc4ec50c: 'ldr x9, [x8, #0x358]',
        0xc4ec510: 'add x9, x9, #1', 0xc4ec514: 'str x9, [x8, #0x358]',
        0xc4ec518: 'ldr x8, [x21, #0x10]', 0xc4ec51c: 'str x9, [x8, #8]',
    })


def registry(mode, name):
    return plistlib.loads(subprocess.check_output(
        ['ioreg', '-r', '-l', '-d', '1', '-a', mode, name]))


def panel():
    ids = set()
    for cls in ('IOMobileFramebufferAP', 'UnifiedPipeline2', 'IOMobileFramebufferShim'):
        fb, = [v for v in registry('-c', cls) if v.get('IOMFBSupports2DBL') is True]
        assert fb['IOObjectClass'] == 'IOMobileFramebufferShim'
        ids.add(fb['IORegistryEntryID'])
    assert len(ids) == 1
    ep, = [v for v in registry('-n', 'dcpexpert-service') if v.get('role') == 'DCP']
    return ids.pop(), ep['IORegistryEntryID']


def summarize(rows, boot, ids, proxies):
    events = []
    for line in rows:
        if not line.startswith('{'):
            continue
        row = json.loads(line)
        if row.get('bootUUID', '').lower() != boot or not row.get('processImagePath','').endswith('/kernel'):
            continue
        events.append((datetime.fromisoformat(row['timestamp']), row.get('eventMessage','')))
    events.sort()
    created = [t for t,s in events if s.startswith('[DCP:') and 'Created AP Services' in s]
    if not created:
        return {'conclusive': False, 'reason': 'missing same-boot panel creation event'}
    seen = {}
    for t, s in events:
        for token in re.findall(r'AppleDCPDPTXRemotePortProxy<(0x[0-9a-fA-F]+)>',s):
            key = int(token, 16)
            if key in proxies and key > max(ids):
                seen.setdefault(key, []).append(t)
    if not seen:
        return {'conclusive': False, 'reason': 'no later live reference ID in this boot log'}
    first = min(ts[0] for ts in seen.values())
    markers = [t for t,s in events if 'PMRD: hibernateMode 0x0' in s and t>first]
    return dict(creation_events=len(created), distinct_later_references=len(seen),
                earliest_reference_vs_first_creation_ms=round((first-created[0]).total_seconds()*1000, 3),
                references_within_first_second=sum(abs((ts[0]-created[0]).total_seconds())<1 for ts in seen.values()),
                later_mode_zero_events=len(markers),
                mode_zero_events_bracketed=sum(any(ts[0]<t<ts[-1] for ts in seen.values()) for t in markers))


def main():
    allocation()
    boot = subprocess.check_output(['sysctl','-n','kern.bootsessionuuid'], text=True).strip().lower()
    ids = panel()
    if len(sys.argv) == 2:
        lines = Path(sys.argv[1]).read_text().splitlines()
    else:
        pred = ('process == "kernel" AND (eventMessage CONTAINS "AppleDCPDPTXRemotePortProxy<" '
                'OR eventMessage CONTAINS "Created AP Services" OR eventMessage CONTAINS "PMRD: hibernateMode")')
        lines = subprocess.check_output(['/usr/bin/log','show','--last','boot','--style','ndjson',
                                         '--info','--debug','--predicate',pred], text=True).splitlines()
    proxies = {r['IORegistryEntryID'] for r in registry('-c','AppleDCPDPTXRemotePortProxy')
               if r.get('IOObjectClass') == 'AppleDCPDPTXRemotePortProxy'}
    assert ids == panel()
    print(json.dumps(summarize(lines, boot, ids, proxies), indent=2))
    # Wrong boot and absent matching entries must not yield a positive comparison.
    assert summarize(lines, 'different-boot', ids, proxies)['conclusive'] is False
    assert summarize(lines, boot, ids, set())['conclusive'] is False


if __name__ == '__main__':
    if not __debug__ or len(sys.argv)>2:
        raise SystemExit('Run with assertions enabled and optionally one same-boot log file')
    main()
