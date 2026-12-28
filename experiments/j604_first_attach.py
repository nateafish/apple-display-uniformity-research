"""J604 26D5036l. Compare AP late init and standalone bandwidth setup.

Use staged images and synthetic DCP objects only, with optional existing
boot log exports. RPC boundaries and bandwidth responses are modeled. A
sequence match cannot identify the actual caller or read a historical bit.
"""
from collections import defaultdict
import json
import re
import struct
import sys

import unicorn as uc
from unicorn.arm64_const import UC_ARM64_REG_PC, UC_ARM64_REG_SP

from bcal_boot_order_static import MAIN, SECONDARY, DCP_PARTS, calls, cfg, mandatory, slot, verify
from bcal_hibernate_static import BASE, inspect, pointer, verify as host_verify
from bcal_stream_phases_static import tagged_slots, targets
from j604_first_pipe import (ACTIVE, BUS, D, P, S, TIME, configuration, controller,
                             created, map_pages, timings)
from j604_first_timings import deferral
from j604_bcal_gate import image
from j604_bcal_gate_tail import Tail
from lec_axis_consumer_static import display_targets, module_enable

BANDWIDTH = '[DCP:ipeDCP_H16GSC.cpp:19815] IOMFB: _rt_bandwidth_pmc_bw_map physical address '
READY = ('[DCP:ipeDCP_H16GSC.cpp:12981] virtual IOMFBStatus IOMFB::UPPipeDCP_H16GSC::'
         'ready_for_run_mode_change(AppleRegisterStream *): initiating deferred run mode cha')
SETUP, LATE, SIGNAL = 0x9B11CA8, 0x9B1524C, 0x9B1150C


def host(kernel):
    symbols, regions = inspect(kernel)
    assert 'UnifiedPipeline219start_hardware_boot' in symbols[0x9B27E14]
    for site, tag, addr, part in [(0x82790C0, 0xD700, LATE, '9late_initEv'),
                                  (0x8279558, 0xDEFF, SETUP, '18rt_bandwidth_setupEv')]:
        pointer(kernel, site, addr, tag)
        assert 'UPPipeAP_H16GSC'+part in symbols[addr]
    assert 'late_init_signal' in symbols[SIGNAL]
    host_verify(kernel, {
        0x9B280EC: 'ldr x0, [x20, #0x4a8]', 0x9B28100: 'ldr x8, [x16, #0x50]!',
        0x9B28104: 'movk x16, #0xd700, lsl #48', 0x9B28108: 'blraa x8, x16',
        0x9B2810C: 'tbz w0, #0, #0x9b2817c',
        0x9B1545C: 'mov w1, #1', 0x9B15480: 'b #0x9b1150c',
        0x9B11560: 'mov w1, #0x3030', 0x9B11564: 'movk w1, #0x4130, lsl #16',
        0x9B11574: 'bl #0x9b404bc', 0x9B11CE4: 'mov w1, #0x3139',
        0x9B11CE8: 'movk w1, #0x4130, lsl #16', 0x9B11CFC: 'bl #0x9b404bc',
    })
    offsets = [(lo-BASE, hi-BASE) for lo, hi in regions]
    direct, tags = calls(kernel, offsets, [x-BASE for x in (LATE, SIGNAL, SETUP)], (0xD700, 0xDEFF))
    assert direct == {LATE-BASE: [], SIGNAL-BASE: [0x9B15480-BASE], SETUP-BASE: []}
    assert tags == {0xD700: [0x9B1527C-BASE, 0x9B28104-BASE], 0xDEFF: []}
    pattern = struct.pack('<II', 0x52800001 | (0x3139 << 5), 0x72A00001 | (0x4130 << 5))
    assert [BASE+l+x.start() for l, h in offsets
            for x in re.finditer(re.escape(pattern), kernel[l:h]) if x.start() % 4 == 0] == [0x9B11CE4]


def check(d):
    display_targets(d)
    module_enable(d)
    targets(d)
    slot(d, MAIN, 0x8F0, 0x309434, 0xF840)
    slot(d, MAIN, 0x810, 0x261AEC, 0xBE3B)
    slot(d, MAIN, 0x10C8, 0x303710, 0x3B7B)
    slot(d, SECONDARY, 0xE0, 0x301B88, 0x7C6B)
    assert tagged_slots(d, 0xF840).get(MAIN+0x8F0) == 0x309434
    assert calls(d, DCP_PARTS, [0x309434, 0x303710], [0xF840]) == (
        {0x309434: [], 0x303710: []}, {0xF840: [0x30381C, 0x335D8C]})
    assert 0x19FFBC+struct.unpack_from('<i', d, 0x1A0FF0+9*4)[0] == 0x1A0584
    assert d.startswith(b'IOMFB: _rt_bandwidth_pmc_bw_map physical address 0x%llx', 0x84533E)
    verify(d, {
        0x1A0584: 'adrp x16, #0x335000', 0x1A0588: 'add x16, x16, #0xd44',
        0x1A0590: 'b #0x1a08b0', 0x335D80: 'mov x17, #0x8f0', 0x335D90: 'blraa x8, x16',
        0x335D94: 'bl #0x1de370', 0x335DA4: 'str w8, [x19]', 0x335DB0: 'ret',
        0x303810: 'mov x17, #0x8f0', 0x303820: 'blraa x8, x16',
        0x3094E4: 'mov w2, #0x4d67', 0x3094EC: 'bl #0x30938',
        0x303824: 'cbz w0, #0x30387c', 0x303880: 'cmp w8, #4',
        0x303884: 'b.ne #0x3038d8', 0x3038F8: 'tbnz w0, #0, #0x303958',
        0x30393C: 'blraa x8, x16', 0x30F51C: 'mov w2, #0x32b5',
    })
    mandatory(cfg(d, 0x303710, 0x3041C4), 0x303710, 0x30393C, 0x303820, 0x3038F4, 0x303918)


def bandwidth(m):
    assert m.reg(0) == P and not m.get(P+0x3D0, 'B')
    m.go(0x309434, 0x30947C)
    sp = m.cpu.reg_read(UC_ARM64_REG_SP)
    assert m.reg(3) == sp+0x20 and m.reg(4) == 20
    m.cpu.mem_write(sp+0x20, bytes(20))  # anonymous successful service reply
    m.go(0x309480, 0x3094C0)
    m.go(0x3094C4, 0x3094EC, x0=0)
    assert (m.reg(1), m.reg(2), m.reg(3)) == (0x840601, 19815, 0x84533E)
    m.go(0x3094F0, 0x30950C)
    assert m.reg(0) == 0 and m.get(P+0x2D68, 'I') == 2


def trial(d, kind):
    m = Tail(d)
    map_pages(m, d)
    for p in (0x261000, 0x276000, 0x309000, 0x30F000, 0x333000, 0x335000, 0x336000):
        m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.cpu.mem_write(p, d[p:p+4096])
    m.cpu.mem_map(0xB33000, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m.put(0xB33670, P)
    m.put(D+0x6330, P)
    assert created(m, 0, 0)
    controller(m)
    feature, mode = configuration(m, int(kind != 'no_twod'), 2 if kind == 'type2' else 0, 0)
    if kind == 'incomplete':
        # Deliberately suspend before the pipeline call. This tests whether
        # the mode diagnostic alone would disambiguate such an interleaving.
        m.go(0x27F904, 0x27F918, x0=D, x1=1)
    elif kind != 'off':
        timings(m, feature, mode, changed=False, video=False)
    assert m.get(TIME, 'B') == (kind != 'off')
    active = int(kind in ('complete', 'standalone'))
    assert m.get(ACTIVE, 'B') == active
    m.put(P+0x3EB0, 2, 'I')
    m.go(0x333A5C, 0x333A64, x19=P)
    assert m.get(P+0x3EB4, 'I') == 2
    buf = D+0x38000
    reads = []
    def read(cpu, op, address, size, value, data):
        reads.append((cpu.reg_read(UC_ARM64_REG_PC), address))
    for a in (TIME, ACTIVE):
        m.cpu.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, read, begin=a, end=a)
    if kind == 'standalone':
        m.go(0x335D44, 0x335D74, x5=4, x4=buf, sp=S)
        bandwidth(m)
        m.go(0x335D98, 0x335DB0, x0=0)
        assert not reads and not m.get(P+0x3F61, 'B') and m.get(P+0x3EB4, 'I') == 2
        return [19815], active
    # A000 with the same Boolean that late_init passes. Anonymous I/O
    # buffers and success for the outer calls. No override supplied.
    m.put(buf+0x28, buf+0x80)
    m.put(buf+0x30, 4, 'I')
    m.put(buf+0x40, 1, 'I')
    m.go(0x3368EC, 0x336954, x1=buf, x2=buf+0x40, x3=4, x4=buf+0x50, x5=4, sp=S)
    assert (m.reg(0), m.reg(1)) == (P, 1)
    m.go(0x303710, 0x303750)
    m.go(0x30375C, 0x303768)
    m.go(0x2606A4, 0x2606A8)
    m.go(0x303778, 0x303784)
    m.go(0x261AEC, 0x261AF0)
    m.go(0x30379C, 0x3037B0)
    assert m.get(P+0x3EB4, 'I') == 4
    m.go(0x3037B4, 0x30380C, x0=0)
    bandwidth(m)
    m.go(0x303824, 0x3038E0)
    m.go(0x261A14, 0x261A2C)
    m.go(0x301B88, 0x301B94)
    m.go(0x261A44, 0x261A60)
    m.go(0x261A78, 0x261A88)
    m.go(0x26048C, 0x26049C)
    m.go(0x3038F8, 0x303904)
    m.go(0x2767C4, 0x2767CC)
    m.go(0x28E634, 0x28E638)
    m.go(0x30391C, 0x303928)
    assert (m.reg(0), m.reg(1)) == (P, BUS)
    if kind == 'type2':
        m.go(0x30B674, 0x30B714)
        assert m.reg(2) == 2
        m.go(0x30B714, 0x30B794)
        m.go(0x30B798, 0x30B950)
        assert not reads and not m.get(P+0x3F61, 'B')
        return [19815], active
    m.go(0x30B674, 0x30B6A8)
    m.go(0x2960F0, 0x2960FC)
    assert reads == [(0x2960F8, TIME)]
    if kind == 'off':
        m.go(0x30B6C0, 0x30B6FC)
        assert m.reg(2) == 12947 and not m.get(P+0x3F61, 'B')
        return [19815, 12947], active
    m.go(0x30B6C0, 0x30B714)
    assert deferral(m)
    m.go(0x30F4AC, 0x30F52C, x0=P, x1=BUS, sp=S-0x400)
    assert m.reg(2) == 12981 and m.reg(21) == 4
    assert reads == [(0x2960F8, TIME)] and m.get(ACTIVE, 'B') == active
    return [19815, 13066, 12981], active


def correlate(paths):
    from j604_cold_observe import DCP, collect, images, ms_per_tick, read_log, session
    from j604_first_history import dcp
    ids, scale = images(), ms_per_tick()
    rows = list(read_log(paths))
    groups = defaultdict(set)
    for r in rows:
        t = r.get('machTimestamp')
        if type(t) is int and 0 < t*scale < 90000 and (msg := dcp(r)):
            groups[r['bootUUID']].add((t, msg, r.get('threadID')))
    out = []
    for boot, events in collect(rows, ids, scale).items():
        if not session(events, ids[0], scale):
            continue
        gain = min(t for t, k, *_ in events if k == 'gain_object')
        w = sorted((t, msg, tid) for t, msg, tid in groups[boot] if t < gain)
        i, = [i for i, (_, msg, _) in enumerate(w) if msg.startswith(BANDWIDTH)]
        (a, _, x), (b, change, y), (c, action, z) = w[i:i+3]
        assert DCP.get(change) == 'to_normal' and action.startswith(READY)
        assert a < b < c and x == y == z and x
        out.append(dict(setup_to_deferral_us=round((b-a)*scale*1000, 3),
                        deferral_to_ready_us=round((c-b)*scale*1000, 3),
                        deferral_to_gain_ms=round((gain-b)*scale, 3)))
    assert len(out) == 3
    return sorted(out, key=lambda x: -x['deferral_to_gain_ms'])


def audit(paths=()):
    from bcal_hibernate_static import boot_image
    d = image()
    check(d)
    host(boot_image())
    results = {kind: trial(d, kind) for kind in
               ('complete', 'standalone', 'off', 'type2', 'no_twod', 'incomplete')}
    assert [k for k, (sequence, _) in results.items() if len(sequence) == 3] == [
        'complete', 'no_twod', 'incomplete']
    return dict(cases=results, reference=correlate(paths) if paths else [],
                caller_observed=None, real_latch=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(sys.argv[1:]), indent=2))
