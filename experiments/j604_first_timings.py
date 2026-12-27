"""26D5036l: what does the observed 2 -> 4 deferral require?

Pinned display and H16GSC tables, A64 direct-branch census, scalar flow and
selected paths in Unicorn. The timings byte is distinct from BLM activity.
No live service or log access. OS log exports are optional inputs.
"""
import json
import struct
import sys

import unicorn.arm64_const as arm

from bcal_boot_order_static import DISPLAY, MAIN, cfg, code, mandatory, reachable, slot, verify
from bcal_stream_phases_static import tagged_slots, targets
from j604_bcal_gate import D, P, Lab, image

TIME = D+0x6101
S = D+0x70000


def check(d):
    # Also pins eight direct edges to set_run_mode_safe and the five
    # recognized virtual sites of the 0x7c8 method.
    assert len(targets(d)) == 5
    slot(d, DISPLAY, 0x530, 0x2960F0, 0xFC49)
    slot(d, MAIN, 0x7C8, 0x30B674, 0x1397)
    assert tagged_slots(d, 0xFC49) == {0x870178: 0x33004, 0x8A2710: 0x2960F0}
    assert struct.pack('<I', 0x30B714) not in d
    assert d.startswith(b'IOMFB Cannot switch to normal mode without timings enabled', 0x842996)
    assert d.startswith(b'set_run_mode_safe\0', 0x842A86)
    assert d.startswith(b'%s: deferring: %u -> %u', 0x842AB8)
    verify(d, {
        0x27F904: 'mov w8, #0x60ed', 0x27F910: 'add x24, x0, x8',
        0x27F914: 'strb w1, [x24, #0x14]', 0x2960F0: 'mov w8, #0x6101',
        0x2960F4: 'add x8, x0, x8', 0x2960F8: 'ldrb w0, [x8]', 0x2960FC: 'ret',
        0x30B698: 'ldr x0, [x19, #0x90]', 0x30B6AC: 'mov x17, #0x530',
        0x30B6B8: 'movk x16, #0xfc49, lsl #48', 0x30B6BC: 'blraa x8, x16',
        0x310194: 'ldr x0, [x19, #0x90]', 0x3101A8: 'mov x17, #0x530',
        0x3101B4: 'movk x16, #0xfc49, lsl #48', 0x3101B8: 'blraa x8, x16',
        0x3101BC: 'cbz w0, #0x310100', 0x310210: 'bl #0x30b714',
        0x310264: 'bl #0x30b714', 0x31E910: 'mov w2, #1', 0x31EA74: 'mov w2, wzr',
        0x324D2C: 'mov w2, #1', 0x324D30: 'strb w9, [x8, #0x38]',
        0x332EF8: 'mov w2, #1', 0x33340C: 'mov w2, #2',
        0x30B740: 'mov w19, w2', 0x30B9F4: 'mov w2, #0x330a',
        0x30B9F8: 'stp x8, x19, [sp, #8]', 0x30BA00: 'bl #0x30938',
    })
    prop = cfg(d, 0x30FFEC, 0x31029C)
    for pc in (0x310210, 0x310264):
        mandatory(prop, 0x30FFEC, pc, 0x3101B8, 0x3101BC, 0x3101C0)
        assert not reachable(prop, 0x310100, pc)
    # Bound this check to the observed deferral diagnostic. x19 is a
    # callee-saved register, and is not redefined on any path to that log.
    mode = cfg(d, 0x30B714, 0x30BB4C)
    mandatory(mode, 0x30B714, 0x30BA00, 0x30B740, 0x30B9F8)
    uses = [(pc, op) for pc, (op, a) in code(d, 0x30B714, 0x30BB4C).items()
            if a.startswith(('w19,', 'x19,')) and reachable(mode, pc, 0x30BA00)]
    assert uses == [(0x30B740, 'mov'), (0x30B828, 'str'), (0x30B830, 'cmp'), (0x30B894, 'cmp')], uses


def deferral(m):
    assert (m.reg(0), m.reg(2)) == (P, 4)
    m.go(0x30B714, 0x30B794)
    m.go(0x30B798, 0x30B9D4)
    m.go(0x30B9D8, 0x30BA00)
    sp = m.cpu.reg_read(arm.UC_ARM64_REG_SP)
    assert (m.reg(1), m.reg(2), m.reg(3)) == (0x840601, 13066, 0x842AB8)
    assert (m.get(sp), m.get(sp+8), m.get(sp+16)) == (0x842A86, 2, 4)
    return True


def replay(d, enabled, caller):
    m = Lab(d, (0x27F000, 0x296000, 0x30B000, 0x310000))
    m.put(P+0x3EB0, 2, 'I')
    m.put(P+0x3EB4, 4, 'I')
    m.go(0x27F904, 0x27F918, x0=D, x1=int(enabled))
    assert m.get(TIME, 'B') == enabled
    if caller == 'target':
        m.go(0x30B674, 0x30B6A8, x0=P, x1=0, sp=S, lr=0x303940)
    else:
        # A stable old target of 4 would return early on a request for 4.
        # Select a successful eligibility check with the old target at 2.
        m.put(P+0x3EB4, 2, 'I')
        m.go(0x310058, 0x310070, x19=P, x20=0, x23=P+0x3000, x0=1, sp=S)
        m.go(0x310078, 0x31007C)
        m.go(0x310090, 0x310180, x0=1)
        assert (m.reg(21), m.reg(22), m.reg(25)) == (2, 1, 4)
        m.go(0x310184, 0x3101A4)
    assert m.reg(0) == D
    m.go(0x2960F0, 0x2960FC)
    assert m.reg(0) == enabled
    if caller == 'target':
        if not enabled:
            m.go(0x30B6C0, 0x30B6FC)
            assert (m.reg(2), m.reg(3)) == (12947, 0x842996)
            return False
        m.go(0x30B6C0, 0x30B714)
    else:
        if not enabled:
            m.go(0x3101BC, 0x310100)
            return False
        m.go(0x3101BC, 0x310200)
        assert m.reg(2) == 14052
        m.go(0x310204, 0x30B714)
        if caller == 'fallback':
            m.go(0x310214, 0x310244, x0=0x8000000A)
            assert m.reg(2) == 14057
            m.go(0x310248, 0x30B714)
            assert m.reg(2) == 2 and m.get(P+0x3EB4, 'I') == 2
            return False
    return deferral(m)


def audit(paths=()):
    d = image()
    check(d)
    for caller in ('target', 'property', 'fallback'):
        for enabled in (False, True):
            assert replay(d, enabled, caller) == (enabled and caller != 'fallback')
    result = dict(direct_callers=8, constant_other_modes=5, timing_gate_tests=6,
                  observed_blm_latch=None)
    if paths:
        from j604_cold_observe import collect, images, ms_per_tick, read_log, session
        ids, scale = images(), ms_per_tick()
        times = []
        for events in collect(read_log(paths), ids, scale).values():
            if not session(events, ids[0], scale):
                continue
            by = {k: sorted(t for t, kind, *_ in events if k == kind)
                  for k in ('keep', 'to_normal', 'normal_ok', 'gain_object', 'apt_auto', 'apt_normal')}
            keep, = by['keep']
            mode, second = by['to_normal']
            ok = by['normal_ok'][0]
            gain = by['gain_object'][0]
            assert keep < mode < ok < gain < by['apt_auto'][0] < by['apt_normal'][0] < second
            times.append(dict(keep_to_target_ms=round((mode-keep)*scale, 3),
                              target_to_gain_ms=round((gain-mode)*scale, 3),
                              normal_ok_to_gain_ms=round((gain-ok)*scale, 3)))
        assert len(times) == 3
        result['reference'] = sorted(times, key=lambda x: -x['target_to_gain_ms'])
    return result


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(sys.argv[1:]), indent=2))
