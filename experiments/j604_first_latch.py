"""J604 26D5036l. Relate BLM timing enable, M3 load diagnostics and activity.

No live interface. Use anonymous Unicorn memory and the local staged image.
Exercise the two power modes, descriptor walk and control branches. Model
eligibility, allocation, callbacks and the downstream transfer, never a
physical device. A diagnostic is a call site, not a promise of log retention.
"""
import json
import struct

import unicorn as uc
import unicorn.arm64_const as arm

from bcal_boot_order_static import BLM as TABLE, cfg, mandatory, reachable, slot, verify
from bcal_isolation import run
from j604_bcal_gate import P, image
from j604_bcal_gate_tail import BLM, BUS, HAL, RAM, S, Tail

ACTIVE = BLM + 0xC0
DESC = 0x879EB8
LENGTHS = (0x8550, 0x9088)


def check(d):
    slot(d, TABLE, 0x108, 0x2CA6A4, 0x79AA)
    for offset, fn, tag in ((0x28, 0x2B1ED4, 0x3884), (0x40, 0x2B1BD0, 0xBDBA),
                            (0xB8, 0x2B1838, 0x88B0)):
        slot(d, 0x879EF8, offset, fn, tag)
    for pos, text in [(0x83D77F, b'BLM\0'), (0x83D4D9, b'MxHal_v1.cpp\0'),
                      (0x83D62C, b'IOMFB: load %s M3 %cMem : size 0x%x'),
                      (0x83D651, b'ID'), (0x83F92E, b'%s: program_mems failed'),
                      (0x83F9A5, b'%s: set_mcpu_power failed')]:
        assert d.startswith(text, pos)
    verify(d, {
        0x2D8494: 'strb wzr, [x0, #0xc0]', 0x2CF020: 'strb wzr, [x19, #0xc0]',
        0x2CA6E8: 'bl #0x2c68c0', 0x2CA6EC: 'cbz w0, #0x2ca944',
        0x2CA7C8: 'ldrb w8, [x19, #0xc0]', 0x2CA7CC: 'tbnz w8, #0, #0x2ca944',
        0x2CA884: 'bl #0x2cb150', 0x2CA888: 'cbz w0, #0x2ca8bc',
        0x2CA8B4: 'bl #0x30938', 0x2CA8BC: 'strb wzr, [x19, #0xc1]',
        0x2CB174: 'tbz w8, #0, #0x2cb180', 0x2CB18C: 'cbz w2, #0x2cb21c',
        0x2CB1B0: 'ldr x8, [x16, #0x28]!', 0x2CB1B8: 'blraa x8, x16',
        0x2CB1D8: 'ldr x8, [x16, #0x40]!', 0x2CB1E0: 'blraa x8, x16',
        0x2CB1E4: 'cbz w0, #0x2cb278', 0x2CB214: 'bl #0x30938',
        0x2CB28C: 'bl #0x2cb678', 0x2CB318: 'ldr x8, [x16, #0x28]!',
        0x2CB320: 'blraa x8, x16', 0x2CB328: 'strb w19, [x20, #0xc0]',
        0x2B1C0C: 'cbz w2, #0x2b1c34', 0x2B1C30: 'b.ne #0x2b1d80',
        0x2B1C8C: 'bl #0x2ae54', 0x2B1CCC: 'bl #0x30938',
        0x2B1D60: 'bl #0x1a3ca8', 0x2B1D68: 'bl #0x2b144',
        0x2B1D74: 'b.ne #0x2b1c70', 0x2B1D78: 'mov w0, wzr',
    })
    p = cfg(d, 0x2CB150, 0x2CB344)
    mandatory(p, 0x2CB190, 0x2CB328, 0x2CB1B8, 0x2CB1E0, 0x2CB1E4, 0x2CB320)
    assert all(not reachable(p, a, 0x2CB328) for a in (0x2CB178, 0x2CB1E8))
    q = cfg(d, 0x2B1BD0, 0x2B1E08)
    mandatory(q, 0x2B1C34, 0x2B1D78, 0x2B1CCC, 0x2B1D60, 0x2B1D74)
    assert not reachable(q, 0x2B1C34, 0x2B1D80)
    for i, length in enumerate(LENGTHS):
        n, table, count = struct.unpack_from('<QQQ', d, DESC+24*i)
        assert (n, count) == (length, (6, 3)[i])
        assert sum(struct.unpack_from('<Q', d, (table & 0xFFFFFFFF)+16*j+8)[0]
                   for j in range(count)) == n


def power(m, mode, ret):
    assert [m.reg(i) for i in range(4)] == [HAL, BUS, mode, 0]
    m.go(0x2B1ED4, 0x2B1F60, lr=ret)
    m.go(0x2B1F68, 0x2B1F78)
    m.cpu.ctl_flush_tb()
    run(m.cpu, 0x2B1838, ret, lr=0x2B1F7C)
    assert m.get(HAL+0x48, 'I') == mode and m.get(ACTIVE, 'B') == 0
    assert m.get(m.get(BUS)+0x824028, 'I') == {1: 0x12, 2: 0x10}[mode]


def program(m, events):
    assert [m.reg(i) for i in range(3)] == [HAL, BUS, 0]
    m.go(0x2B1BD0, 0x2B1C34, lr=0x2CB1E4)
    assert m.get(HAL+0x10) == DESC and m.get(HAL+0x3C, 'I') == 2
    scratch = RAM+0x40000
    pc = 0x2B1C34
    for i, n in enumerate(LENGTHS):
        m.go(pc, 0x2B1C8C)
        assert m.reg(0) == n and m.reg(26) == i
        m.go(0x2B1C90, 0x2B1CCC, x0=scratch)
        sp = m.cpu.reg_read(arm.UC_ARM64_REG_SP)
        assert (m.reg(1), m.reg(2), m.reg(3)) == (0x83D4D9, 249, 0x83D62C)
        assert [m.get(sp+8*j) for j in range(3)] == [0x83D77F, b'ID'[i], n]
        assert m.get(ACTIVE, 'B') == 0
        events.append(('imem', 'dmem')[i])
        # Omit the payload copies. Check the actual call to transfer words.
        m.go(0x2B1D34, 0x2B1D60)
        assert [m.reg(j) for j in range(6)] == [m.get(BUS), 0, (0x724000, 0x7A4000)[i],
                                               scratch, n//4, 1]
        pc = 0x2B1D6C  # after transfer and free
    m.go(pc, 0x2CB1E4)
    assert m.reg(0) == 0 and m.get(ACTIVE, 'B') == 0


def trial(d, *, active=False, resume=False, eligible=True, skip=False, failed=False):
    m = Tail(d)
    for page in (0x83D000, 0x2CF000, 0x2D8000):
        m.cpu.mem_map(page, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.cpu.mem_write(page, d[page:page+4096])
    # Select an initial state. On entry to ordinary powered-on configuration,
    # the constructor or did_power_on has written zero. The inherited control
    # instead keeps Tail's existing active bit.
    if not active:
        if resume:
            m.go(0x2CF008, 0x2CF02C, x0=1, x19=BLM)
        else:
            m.go(0x2D8490, 0x2D8498, x0=BLM)
    assert m.get(ACTIVE, 'B') == active
    m.put(BLM+0x2C3A0, int(resume), 'B')
    m.put(BLM+0x27F7E, int(skip), 'B')
    events = enable(m, eligible=eligible, failed=failed)
    # At the end only, run the receiver prefix on the very same object.
    # Stop before reading a header on the inactive branch.
    value = m.get(ACTIVE, 'B')
    outer = m.reg(0)
    assert m.get(BLM+0x1D0, 'B') == 1
    m.go(0x2D7C5C, 0x2D7F28 if value else 0x2D7C70, x0=BLM)
    assert m.reg(9) == value and m.get(BLM+0x1D0, 'B') == 0
    if value:
        assert m.reg(8) == 0x8000000B
    return dict(events=events, active=value, outer=outer,
                receiver='reject' if value else 'examine_header')


def enable(m, *, eligible=True, failed=False, pcc=0, on_stats=None):
    active = m.get(ACTIVE, 'B') & 1
    resume = m.get(BLM+0x2C3A0, 'B') & 1
    skip = m.get(BLM+0x27F7E, 'B') & 1
    events = []

    def latch(u, _, addr, size, value, data):
        assert (u.reg_read(arm.UC_ARM64_REG_PC), addr, size, value) == (0x2CB328, ACTIVE, 1, 1)
        events.append('active')

    hook = m.cpu.hook_add(uc.UC_HOOK_MEM_WRITE, latch, begin=ACTIVE, end=ACTIVE)
    try:
        run_enable(m, eligible, active, resume, skip, failed, pcc, events, on_stats)
    finally:
        m.cpu.hook_del(hook)
    return events


def run_enable(m, eligible, active, resume, skip, failed, pcc, events, on_stats=None):
    m.go(0x2CA6A4, 0x2CA6E8, x0=BLM, x1=BUS, x2=1, sp=S, lr=0x262DE4)
    if not eligible:
        m.go(0x2CA6EC, 0x2CA944, x0=0)
    else:
        if resume:
            m.go(0x2CA6EC, 0x2CA7C8, x0=1)
        else:
            m.go(0x2CA6EC, 0x2CA7A8, x0=1)
            assert m.reg(0) == P+0x10
            m.go(0x2CA7C0, 0x2CA7C8, x0=0)
        m.go(0x2CA7C8, 0x2CA944 if active else 0x2CA7E4)
    if eligible and not active:
        m.go(0x2CA7FC, 0x2CA814)
        m.go(0x2CA82C, 0x2CB174, x0=pcc)
        assert (m.reg(0), m.reg(1), m.reg(2)) == (BLM, BUS, 1)
        if not skip:
            m.go(0x2CB174, 0x2CB1AC)
            power(m, 1, 0x2CB1BC)
            events.append('mode1')
            m.go(0x2CB1BC, 0x2CB1D4)
            if failed:
                # Hypothetical error at the interface, not observed in the
                # normal two-segment descriptor with version checking off.
                m.go(0x2CB1E4, 0x2CB214, x0=0x8000000A)
                assert m.reg(3) == 0x83F92E
                m.go(0x2CB218, 0x2CA8B4)
                assert m.reg(3) == 0x83F9A5
                m.go(0x2CA8B8, 0x2CA8C0)
                events.append('error')
            else:
                program(m, events)
                m.go(0x2CB1E4, 0x2CB27C)
                m.go(0x2CB280, 0x2CB28C, x0=1)
                # Optionally exercise the sample-dependent statistics here.
                if on_stats:
                    assert (m.reg(0), m.reg(1)) == (BLM, BUS)
                    saved = m.cpu.context_save()
                    on_stats(m)
                    m.cpu.context_restore(saved)
                # Model successful mailbox work.
                m.go(0x2CB290, 0x2CB2E8)
                m.go(0x2CB2EC, 0x2CB2F4)
                m.go(0x2CB2F8, 0x2CB314)
                power(m, 2, 0x2CB324)
                events.append('mode2')
                m.go(0x2CB324, 0x2CA8C0)
        else:
            m.go(0x2CB174, 0x2CA8C0)
        # Select the ordinary exit without extra init polling.
        m.go(0x2CA8C0, 0x2CA8D8)
        m.go(0x2CA8F0, 0x2CA904, x0=0)
        m.go(0x2CA920, 0x2CA944, x0=0)
    m.go(0x2CA944, 0x2CA980)
    assert m.reg(0) == 1 and m.cpu.reg_read(arm.UC_ARM64_REG_SP) == S


def audit():
    d = image()
    check(d)
    out = {}
    for resume in (False, True):
        for key, kwargs in [('enabled', {}), ('inherited', dict(active=True)),
                            ('excluded', dict(eligible=False)), ('skipped', dict(skip=True)),
                            ('synthetic_error', dict(failed=True))]:
            t = trial(d, resume=resume, **kwargs)
            expected = {'enabled': ['mode1', 'imem', 'dmem', 'mode2', 'active'],
                        'synthetic_error': ['mode1', 'error']}.get(key, [])
            assert t['events'] == expected and t['active'] == int(key in ('enabled', 'inherited'))
            out[('again_' if resume else 'initial_')+key] = t
    return out


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
