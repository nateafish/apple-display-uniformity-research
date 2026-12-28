"""J604: use the end of late init to bound the mode wait on the normal pipe.

Static checks, staged firmware fragments, optional previously exported logs.
Model the wait only if still pending and holding the display lock. No device
traffic, timer or real scheduling. Power LUT and Backlight service messages
are not tests of the BLM activity flag.
"""
from collections import defaultdict
import json
import re
import struct
import sys

import unicorn as uc
from unicorn.arm64_const import UC_ARM64_REG_SP

from bcal_boot_order_static import DCP_PARTS, MAIN, SECONDARY, calls, cfg, mandatory, reachable, slot, verify
from j604_bcal_gate import D, G, L, P, POWER, T1, THREAD
from j604_bcal_gate_outcomes import REJECT
from j604_bcal_gate_waits import check_waits
from j604_first_attach import BANDWIDTH, READY
from j604_first_gain_gate import Gain, Timed
from j604_first_pipe import BLM, S, timings
from j604_first_replay import Pipe, normal
from j604_ucal_neutral import Children
from j604_ucal_panel import Lab

MISSING = '[DCP:nifiedPipeline.cpp:6949] IOMFB: Could not find Backlight service'
LUT = '[DCP:PipeDCP_H16GSC.cpp:1362] IOMFB init_power_lut: failed to read power-lut-data-x'


def check(d):
    check_waits(d)
    for table, offset, pc, tag in [
        (MAIN, 0x7C8, 0x30B674, 0x1397), (MAIN, 0x870, 0x261A14, 0x8DDC),
        (SECONDARY, 0xE0, 0x301B88, 0x7C6B), (MAIN, 0xAD8, 0x26048C, 0x269E),
        (MAIN, 0x12B0, 0x302D30, 0xD5BA), (MAIN, 0x12E0, 0x302CF0, 0xD752),
    ]:
        slot(d, table, offset, pc, tag)
    for line, pc in [(6949, 0x299EE4), (1362, 0x303E28), (12981, 0x30F51C), (11109, 0x32CB08)]:
        word = re.escape(struct.pack('<I', 0x52800002 | line << 5))
        assert [a+r.start() for a, b in DCP_PARTS for r in re.finditer(word, d[a:b])
                if not r.start() % 4] == [pc]
    for p, msg in [(0x838CA1, b'IOMFB: Could not find Backlight service\n'),
                   (0x84074A, b'power-lut-data-x'), (0x8407D4, b'init_power_lut'),
                   (0x8407E3, b'IOMFB %s: failed to read %s\n')]:
        assert d.startswith(msg+b'\0', p)
    verify(d, {
        0x299E98: 'b.ne #0x299ecc', 0x299EA0: 'cbz x0, #0x299ecc',
        0x299EE8: 'bl #0x30938', 0x299F10: 'str xzr, [x19, #0x5ad0]',
        0x3038F8: 'tbnz w0, #0, #0x303958', 0x30393C: 'blraa x8, x16',
        0x303940: 'ldr w8, [x19, #0x3eb0]', 0x303B6C: 'cbz x8, #0x303e08',
        0x303E30: 'b #0x304158', 0x30415C: 'bl #0x30938',
        0x304188: 'mov w0, #1', 0x304190: 'retab',
        0x30B744: 'ldr x21, [x8, #0x2768]', 0x30B7E4: 'bl #0x27d724',
        0x30BA48: 'blraa x8, x16', 0x30BA54: 'b.eq #0x30bab4', 0x30BA8C: 'bl #0x27d724',
        0x31643C: 'mov w0, #0x7d0', 0x316440: 'bl #0x2d580', 0x3164AC: 'bl #0x2629d0',
    })
    a = cfg(d, 0x303710, 0x3041C4)
    mandatory(a, 0x303710, 0x303E28, 0x303820, 0x3038F4, 0x3038F8, 0x303958, 0x303B64)
    assert reachable(a, 0x303710, 0x303E28, omit=0x30393C)  # special role
    a[0x3038F8].remove(0x303958)
    mandatory(a, 0x303710, 0x303E28, 0x30393C, 0x303940)
    mandatory(a, 0x303E28, 0x304190, 0x30415C, 0x304188)
    assert not reachable(a, 0x303E28, 0x30393C)
    # Limit the negative test to direct calls in the identified routines.
    parts = [(0x27F914, 0x27FAFC), (0x316294, 0x3164B0), (0x2629D0, 0x262DE4),
             (0x2CA6A4, 0x2CA888), (0x2CB150, 0x2CB32C), (0x2B1BD0, 0x2B1F7C)]
    found, _ = calls(d, parts, (0x27D724, 0x32C54, 0x32CC4, 0x385CAC, 0x2D580))
    assert found.pop(0x2D580) == [0x316440, 0x2CA718] and not any(found.values())


def service(m, present, ready):
    before = m.active(), m.get(BLM+0x1D0, 'B'), m.get(P+0x3D98)
    obj = D+0x36000 if present else 0
    m.put(D+0x5AD0, obj)
    m.put(S+12, ready, 'B')
    m.go(0x299E90, 0x299EB0 if present and ready else 0x299EE8, x19=D, sp=S)
    if present and ready:
        assert m.reg(0) == obj
    else:
        assert (m.reg(2), m.reg(3)) == (6949, 0x838CA1)
        # External service release is not executed.
        m.go(0x299F10, 0x299F14)
        assert not m.get(D+0x5AD0)
    assert before == (m.active(), m.get(BLM+0x1D0, 'B'), m.get(P+0x3D98))
    assert before[-1] == BLM


def lut(m):
    # Missing X property, zero pointer in the returned property slot.
    m.go(0x303AFC, 0x303B0C, sp=S)
    m.go(0x303B38, 0x303B4C, x0=D)
    m.go(0x303B68, 0x30415C)
    assert (m.reg(1), m.reg(2), m.reg(3)) == (0x840601, 1362, 0x8407E3)
    sp = m.cpu.reg_read(UC_ARM64_REG_SP)
    assert (m.get(sp), m.get(sp+8)) == (0x8407D4, 0x84074A)
    m.go(0x304174, 0x304190)
    assert m.reg(0) == 1


def trial(lab, record, placement):
    pipe = Pipe(lab)
    m, gain = pipe.m, Gain(lab, pipe)
    for p in (0x299000, 0x304000):
        m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.cpu.mem_write(p, lab.d[p:p+4096])
    for ready in (0, 1):
        for present in (0, 1):
            service(m, present, ready)
    assert timings(m, *pipe.config, changed=False, video=False)[-1] == 'active'
    for ready in (0, 1):
        for present in (0, 1):
            service(m, present, ready)
    service(m, 0, 0)
    # Borrow the ordinary gate acquisition to model a waiting owner, not
    # the identity of the caller. Drop and reacquire using the mode helper.
    outer = m.enter(POWER, T1)
    replay = Timed(lab, gain, pipe, 'stable')
    stops = []

    def pending():
        assert m.state() == (T1, 1) and m.active()
        assert m.reg(21) == G and m.reg(19) == 4
        m.go(0x30BA4C, 0x30BA58)
        m.go(0x30BA80, 0x30BA8C)
        assert (m.reg(0), m.reg(1)) == (G, P+0x3EB8)
        m.go(0x27D794, 0x27D7A4, x21=G, x22=P+0x3EB8)
        assert m.reg(0) == L
        m.go(0x32CC4, 0x32D30, sp=S-0x800)
        m.go(0x32D40, 0x32D54)
        assert m.state() == (0, 0) and m.active()
        context = m.cpu.context_save()
        if placement == 'during':
            assert replay.query(record, padded=True) == 'replayed'
        stops.append(int(m.active()))
        m.cpu.context_restore(context)
        m.put(THREAD, T1)
        m.go(0x32D60, 0x32D88)
        assert m.state() == (T1, 1) and m.active()

    normal(m, on_pending=None if placement == 'no_wait' else pending)
    assert stops == ([] if placement == 'no_wait' else [1])
    m.leave(POWER, T1, outer)
    assert m.state() == (0, 0) and m.get(P+0x3EB0, 'I') == 4
    lut(m)
    if placement != 'during':
        assert replay.query(record, padded=True) == 'replayed'
    assert m.active() and gain.actions == [('get', 1), ('set', 1), ('get', 1)]
    assert replay.seen == [REJECT] and m.receipts[0][2:] == (0, 0)
    return dict(dropped=bool(stops), active_at_query=1, accepted=False)


def correlate(paths):
    from j604_cold_observe import DCP, collect, images, ms_per_tick, read_log, session
    from j604_first_history import dcp
    scale, ids = ms_per_tick(), images()
    rows = list(read_log(paths))
    markers = defaultdict(lambda: defaultdict(set))
    for r in rows:
        t = r.get('machTimestamp')
        if type(t) is not int or not 0 < t*scale < 90000 or not (msg := dcp(r)):
            continue
        k = {MISSING: 'missing', LUT: 'lut'}.get(msg, DCP.get(msg))
        if msg.startswith(BANDWIDTH):
            k = 'setup'
        if msg.startswith(READY):
            k = 'ready'
        if k:
            markers[r['bootUUID']][k].add(t)
    out = []
    for boot, group in collect(rows, ids, scale).items():
        if not session(group, ids[0], scale):
            continue
        t = min(t for t, k, *_ in group if k == 'gain_object')
        line = []
        for k in 'missing attach keep setup to_normal ready normal_ok lut'.split():
            hit, = [n for n in markers[boot][k] if n < t]
            line.append(hit)
        assert sorted(set(line)) == line
        def delta(a, b):
            return round((b-a)*scale, 3)
        out.append(dict(missing_to_attach_ms=delta(*line[:2]),
                        normal_to_lut_ms=delta(*line[-2:]), lut_to_gain_ms=delta(line[-1], t)))
    assert len(out) == 3
    return sorted(out, key=lambda x: -x['lut_to_gain_ms'])


def audit(paths=()):
    lab = Lab()
    check(lab.d)
    records = Children(lab.cases).records()
    trials = {place+'_'+k: trial(lab, records[k], place)
              for place in ('no_wait', 'during', 'after') for k in 'AB'}
    return dict(trials=trials, logs=correlate(paths) if paths else [], measured_active=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(sys.argv[1:]), indent=2))
