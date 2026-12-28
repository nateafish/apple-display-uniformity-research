"""J604 26D5036l. Does the lid notification just before gain shut BLM down?

Selected macOS and DCP instructions on anonymous memory. Check both forms
of the lid handler and both optional follow-up routines, without assuming
which caller generated the retained message. No live calls or state changes.
"""
from collections import defaultdict
import json
import sys

import unicorn as uc

from bcal_boot_order_static import DISPLAY, MAIN, slot, verify
from bcal_hibernate_static import inspect, verify as host_verify
from j604_bcal_gate import D, P
from j604_bcal_gate_outcomes import REJECT
from j604_cold_edges import additional
from j604_cold_observe import collect, images, ms_per_tick, read_log, session
from j604_first_gain_gate import Timed
from j604_first_history import MORE, dcp
from j604_first_link import METHODS, construct, setup
from j604_first_origin import STACK, VIDEO
from j604_first_pipe import ACTIVE, BLM, TIME
from j604_first_serial import BASE, INPUT, REPLY, TABLE
from j604_ucal_neutral import Children
from j604_ucal_panel import Lab, SIZE

FRAME, OPTIONS, STORAGE = (BASE+n for n in (0x4000, 0x4100, 0x4200))


def check(lab):
    k, d = lab.host, lab.d
    symbols, _ = inspect(k)
    for p, name in ((0xAE63540, 'set_clamshell_state'), (0xAE69FD0, 'setPowerState'),
                    (0xAE6A128, 'set_api_power_state_gated'), (0xAE6A3BC, 'set_power_on_pending'),
                    (0xAE7DE70, 'set_dcp_clamshellstate'), (0xAE7DED0, 'send_clamshell_state_to_controller'),
                    (0xAE7DF3C, 'get_shared_disp_state')):
        assert name in symbols[p]
    host_verify(k, {
        0xAE63594: 'bl #0xae7de70', 0xAE6A054: 'bl #0xae7de70',
        0xAE6A1B8: 'ldr w1, [x21, #0x384]', 0xAE6A1C4: 'bl #0xae7de70',
        0xAE6A1CC: 'bl #0xae7df3c', 0xAE6A1D0: 'strb w0, [x21, #0x389]',
        0xAE6A280: 'str w8, [x21, #0x190]', 0xAE6A304: 'bl #0xae8ebf4',
        0xAE6A414: 'ldr w1, [x19, #0x384]', 0xAE6A41C: 'bl #0xae7de70',
        0xAE6A424: 'bl #0xae7ded0', 0xAE7DEA8: 'mov w1, #0x3338',
        0xAE7DEAC: 'movk w1, #0x4135, lsl #16', 0xAE7DEB0: 'mov w3, #4',
        0xAE7DF0C: 'mov w1, #0x3339', 0xAE7DF10: 'movk w1, #0x4135, lsl #16',
        0xAE7DF78: 'mov w1, #0x3430', 0xAE7DF7C: 'movk w1, #0x4135, lsl #16',
        0xAE7DF98: 'and w0, w8, #1',
    })
    slot(d, DISPLAY, 0x828, 0x28F17C, 0xE06F)
    slot(d, DISPLAY, 0x838, 0x28F144, 0x2A0E)
    slot(d, MAIN, 0x878, 0x261A0C, 0x3012)
    for name, (table, *_) in METHODS.items():
        slot(d, table, 0x250, 0x2A3D98 if name == 'ioav' else 0x2A34D4, 0xAB4E)
    verify(d, {
        0x1F249C: 'bl #0x1ee7d4', 0x1F24D8: 'bl #0x1ee7d4', 0x1EE818: 'bl #0x30938',
        0x1EE820: 'str w20, [x21, #0x74c]', 0x1EE850: 'mov x17, #0x828',
        0x1F23E4: 'mov x17, #0x828', 0x1F2348: 'mov x17, #0x838',
        0x28F158: 'mov x17, #0x878', 0x28F1B0: 'mov x17, #0x878',
        0x28F1DC: 'ldr x9, [x16, #0x250]', 0x261A0C: 'mov w0, wzr', 0x261A10: 'ret',
        0x2A3DB0: 'cbz w2, #0x2a3eb0', 0x2A34D4: 'ret',
    })
    assert d.startswith(b'clamshell value is %d ', 0x82AA14)


def forward(m):
    m.go(0x28F17C, 0x28F1AC, x0=D)
    assert m.reg(8) == P
    m.go(0x261A0C, 0x261A10, x0=P)
    m.go(0x28F1C8, 0x28F1D8)
    m.go(0x28F1E0, 0x28F1F4)
    assert [m.reg(i) for i in range(3)] == [VIDEO, 1, 0]
    m.go(0x2A3D98, 0x2A3EC0)
    m.go(0x28F1F8, 0x28F204)
    assert not m.reg(0)


def lid(m, pending, space, follow, *, retain=False):
    assert m.get(TABLE) == D+16
    if retain:
        assert m.get(D+0x4730, 'I') == pending
    else:
        m.put(D+0x4730, pending, 'I')
        m.put(D+0x474C, 0, 'I')
    previous = m.get(D+0x474C, 'I')
    m.put(INPUT, 1, 'I')
    m.put(OPTIONS+0x28, STORAGE)
    m.put(OPTIONS+0x30, space, 'I')
    m.put(OPTIONS+0x34, 0, 'I')
    m.go(0x1F1648, 0x1F1DBC, x0=int.from_bytes(b'A538', 'big'))
    assert m.reg(16) == 0x1F2428
    m.go(m.reg(16), 0x1EE818, x0=FRAME, x1=OPTIONS, x2=INPUT, x3=4, sp=STACK)
    assert m.reg(19) == D and m.reg(2) == 4865 and m.reg(3) == 0x82AA14
    assert m.get(STACK-0x70) == 1 and m.get(D+0x474C, 'I') == previous
    m.go(0x1EE81C, 0x1EE838 if pending else 0x1EE84C)
    assert m.get(D+0x474C, 'I') == 1
    if not pending:
        m.go(0x1EE85C, 0x1EE870)
        forward(m)
    m.go(0x1F24A0 if space else 0x1F24DC, 0x1F24EC)
    assert not m.reg(0) and not m.get(OPTIONS+0x34, 'I')
    if follow is None:
        return
    m.put(REPLY, 0xFFFFFFFF, 'I')
    m.go(0x1F1648, 0x1F1EA0, x0=int.from_bytes(follow, 'big'))
    handler = m.reg(16) & 0xFFFFFFFF
    assert handler == (0x1F2390 if follow == b'A539' else 0x1F22F4)
    m.go(handler, handler+0x50, x0=FRAME, x4=REPLY, x5=4, sp=STACK)
    assert m.reg(0) == D
    if follow == b'A539':
        forward(m)
        m.go(0x1F23F8, 0x1F240C)
        assert not m.get(REPLY, 'I')
    else:
        m.go(0x28F144, 0x28F154)
        assert m.reg(0) == P
        m.go(0x261A0C, 0x261A10)
        m.go(0x1F235C, 0x1F2374)
        assert not m.get(REPLY, 'B')


def exercise(lab, active, raw):
    pipe, gain = setup(lab, active)
    m = pipe.m
    for p in (0x1F2000, 0x28F000, 0x261000):
        if not any(a <= p <= b for a, b, _ in m.cpu.mem_regions()):
            m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            m.cpu.mem_write(p, lab.d[p:p+4096])
    construct(m, 'ioav')
    touches = []
    hooks = [m.cpu.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE,
                            lambda *a: touches.append(a[2]), begin=p, end=p)
             for p in (ACTIVE, TIME, BLM+0x1D0)]
    for pending in (1, 0):
        for space in (0, 4):
            for follow in (None, b'A539', b'A540'):
                lid(m, pending, space, follow)
    for h in hooks:
        m.cpu.hook_del(h)
    assert not touches and m.active() == active and m.get(TIME, 'B') == active
    assert m.valid and not m.receipts and m.state() == (0, 0)
    r = Timed(lab, gain, pipe, 'after')
    assert r.query(raw, padded=True) == 'replayed'
    assert r.seen == [REJECT if active else 0]
    assert gain.actions == [(k, active) for k in ('get', 'set', 'get')]
    n = 0 if active else SIZE
    assert m.receipts == [('B', r.seen[0], n, n)]
    return dict(start_active=active, sequences=12, monitored_accesses=len(touches),
                at_gain=gain.actions[0][1], status47=hex(r.seen[0]), copied=n)


def history(paths):
    ids, scale = images(), ms_per_tick()
    extra = defaultdict(set)

    def rows():
        for r in read_log(paths):
            t = r.get('machTimestamp')
            if type(t) is int and 0 < t*scale < 90000:
                label = additional(r, ids)
                if MORE.get(dcp(r)) == 'lid':
                    label = 'lid'
                if label in ('lid', 'set'):
                    extra[r.get('bootUUID')].add((t, label, r.get('processID'), r.get('threadID')))
            yield r

    out = []
    for boot, events in collect(rows(), ids, scale).items():
        if not session(events, ids[0], scale):
            continue
        log = defaultdict(list)
        for t, key, pid, tid in sorted(extra[boot] | {k[:4] for k in events if k[1]}):
            log[key].append((t, pid, tid))
        q = log['gain_object'][0][0]
        selected = {k: [v for v in log[k] if v[0] < q] for k in ('set', 'lid', 'request', 'on')}
        assert all(len(v) == 1 for v in selected.values())
        a, b, c, e = [v[0] for v in selected.values()]
        assert a[1:] == c[1:] == e[1:] and a[0] < b[0] < c[0] < e[0] < q
        out.append(dict(power_to_lid_ms=round((b[0]-a[0])*scale, 4),
                        lid_to_request_ms=round((c[0]-b[0])*scale, 4),
                        lid_to_gain_ms=round((q-b[0])*scale, 4)))
    assert len(out) == 3
    return out


def audit(paths=()):
    lab = Lab()
    check(lab)
    raw = Children(lab.cases).records()['B']
    return dict(offline=[exercise(lab, n, raw) for n in (0, 1)],
                reference=history(paths) if paths else None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(sys.argv[1:]), indent=2))
