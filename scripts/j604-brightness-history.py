#!/usr/bin/env python3
"""Summarize current-boot built-in display brightness changes. No settings are changed."""
import ctypes as c
import datetime as dt
import json
import re
import subprocess as sp

DCP = ("created ap services", "power on -> off", "power off -> on",
       "quiescing callback", "load blm m3 imem", "blm_en 1", "adcl", "bcal")
SWAP = re.compile(r"\bDisplay (\d+) swap brightness:\s*([0-9]+(?:\.[0-9]+)?(?:[eE][+-]?\d+)?)(?![.\w])")


def current_events():
    cg = c.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
    ids, count = (c.c_uint32 * 32)(), c.c_uint32()
    if cg.CGGetOnlineDisplayList(len(ids), ids, c.byref(count)):
        raise RuntimeError("Cannot enumerate displays")
    panel, = [i for i in ids[:count.value] if cg.CGDisplayIsBuiltin(i)]
    boot = sp.check_output(['sysctl', '-n', 'kern.bootsessionuuid'], text=True).strip().lower()
    info = sp.check_output(['sysctl', '-n', 'kern.boottime'], text=True)
    start = dt.datetime.fromtimestamp(int(re.search(r'sec = (\d+)', info)[1]))
    terms = ' OR '.join(f'eventMessage CONTAINS[c] "{k}"' for k in DCP)
    pred = ('(process == "WindowServer" AND eventMessage CONTAINS "swap brightness:") OR '
            '(process == "IOMFB_FDR_Loader") OR (process == "kernel" AND '
            '(eventMessage CONTAINS[c] "[DCP:" OR eventMessage CONTAINS[c] "[DCP0:") '
            f'AND ({terms}))')
    cmd = ['/usr/bin/log', 'show', '--start', start.strftime('%Y-%m-%d %H:%M:%S'),
           '--style', 'ndjson', '--info', '--predicate', pred]
    with sp.Popen(cmd, stdout=sp.PIPE) as p:
        for line in p.stdout:
            row = json.loads(line)
            if row.get('bootUUID', '').lower() != boot or not row.get('timestamp'):
                continue
            t = dt.datetime.strptime(row['timestamp'], '%Y-%m-%d %H:%M:%S.%f%z').timestamp()
            src = row.get('processImagePath', '').split('/')[-1]
            msg = row.get('eventMessage', '')
            if src == 'WindowServer':
                match = SWAP.search(msg)
                if match and int(match[1]) == panel:
                    yield t, 'swap', float(match[2])
            elif src == 'IOMFB_FDR_Loader':
                yield t, 'loader', None
            elif src == 'kernel' and 'dcpext' not in msg.lower():
                for term in DCP:
                    if term in msg.lower():
                        yield t, term, None
        if p.wait():
            raise RuntimeError("log show failed")


def summarize(events):
    rows = sorted(events)
    origins = [t for t, k, _ in rows if k == DCP[0]]
    if not origins:
        raise ValueError("No internal DCP attach marker retained in this boot")
    origin = origins[0]
    def rel(t):
        return round(t - origin, 3)

    groups, swaps = [], []
    for t, k, value in rows:
        if k != 'swap':
            continue
        if not swaps or t - swaps[-1][0] > 0.25 or not swaps[-1][1] or not value:
            groups.append([])
        swaps.append((t, value))
        groups[-1].append((t, value))

    def markers(begin, end):
        return {key: sum(begin <= t <= end and k == key for t, k, _ in rows)
                for key in ('loader', 'adcl', 'bcal', *DCP[:6])}

    ramps = []
    for group in groups:
        a, v = group[0]
        b, w = group[-1]
        if len(group) < 3 or a < origin or abs(w - v) < 0.1 * v:
            continue
        ramps.append(dict(start_s=rel(a), end_s=rel(b), first=v, last=w, n=len(group),
                          nearby=markers(a - 5, b + 5)))
    return dict(reference="first retained internal DCP attach", numeric_swaps=len(swaps),
                ramps=ramps, dcp_events=[(rel(t), k) for t, k, _ in rows if k in DCP],
                zero_neighbors=[[(rel(s), v) for s, v in swaps[max(i-1, 0):i+2]]
                                for i, (_, v) in enumerate(swaps) if v == 0],
                boot_markers=markers(float('-inf'), float('inf')))


if __name__ == '__main__':
    print(json.dumps(summarize(current_events()), indent=2))
