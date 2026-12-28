"""J604 26D5036l. What does video-interface link 1 at 11984 measure?

Exercise available getters with synthetic mode, provider and link objects.
Model device selection, allocation, clocks, external methods and scheduling.
Alternate inputs are counterexamples to a logical inference, not a sequence
of actions claimed to occur on the panel. No device I/O or persistent data.
"""
import json
import struct

import unicorn as uc

from bcal_boot_order_static import slot, verify
from j604_bcal_gate import D, THREAD, T1
from j604_first_gain_gate import Gain
from j604_first_origin import STACK, VIDEO, prepare, same_mode
from j604_first_pipe import TIME
from j604_first_replay import Pipe
from j604_first_serial import BASE
from j604_ucal_panel import Lab

ARENA = BASE+0x10000
GATE, LOOP, LOCK, TIMING, COLOR, ROUTE, ASYNC = (ARENA+i*0x100 for i in range(7))
SOURCE, PATH, CONNECTOR, PORT, STATUS = (ARENA+i*0x1000 for i in range(1, 6))
# address point, getTiming, getColor, getLink
METHODS = {
    'ioav': (0x8787F8, 0x2A8D6C, 0x2A8D74, 0x2A9084),
    'alternate': (0x878E30, 0x2AA388, 0x2AA390, 0x2AA398),
    'stub': (0x878BA8, 0x2A3628, 0x2A3630, 0x2A9E34),
}


def check(d):
    for table, timing, color, link in METHODS.values():
        slot(d, table, 0x98, timing, 0x7A1D)
        slot(d, table, 0x90, color, 0xE3AB)
        slot(d, table, 0x58, link, 0x52FE)
    for table, sub, method in ((0x855528, 0x8559A8, 0xEFE08),
                               (0x855A18, 0x855EE8, 0xF06D4),
                               (0x855F58, 0x856428, 0xF16F0)):
        slot(d, table, 0x358, 0xE651C, 0x8568)
        assert struct.unpack_from('<q', d, sub-16)[0] == -0x50
        slot(d, sub, 0x20, method, 0x6619)
    slot(d, 0x856498, 0x158, 0xF1EDC, 0x7D07)
    slot(d, 0x858BF8, 0x490, 0x154AF8, 0x6DB2)
    slot(d, 0x85CB20, 0x490, 0xB0538, 0x6DB2)
    slot(d, 0x863568, 0x190, 0xAA038, 0x88A3)
    slot(d, 0x84CDD8, 0x258, 0xA3940, 0xAC50)
    slot(d, 0x84CDD8, 0x250, 0x7B45C, 0x8779)
    verify(d, {
        0x283F30: 'mov w1, wzr', 0x283F3C: 'bl #0x2a3740', 0x283F44: 'str x0, [x19, #0x6120]',
        0x284034: 'str x8, [x19, #0x6130]', 0x284040: 'mov w1, #1',
        0x28404C: 'bl #0x2a3740', 0x284054: 'str x0, [x19, #0x6128]',
        0x28D990: 'str x8, [x19, #0x6120]', 0x28DF08: 'str x8, [x19, #0x6120]',
        0x2A9104: 'bl #0x2a9168', 0x2A91AC: 'mov x17, #0x358',
        0x2A91B8: 'movk x16, #0x8568, lsl #48', 0x2A91BC: 'blraa x8, x16',
        0xE6534: 'ldr x3, [x16, #0x20]!', 0xE6538: 'movk x16, #0x6619, lsl #48',
        0xEFE2C: 'mov x17, #0x490', 0xEFE38: 'movk x16, #0x6db2, lsl #48',
        0xF06F8: 'mov x17, #0x490', 0xF0704: 'movk x16, #0x6db2, lsl #48',
        0xF1714: 'mov x17, #0x158', 0xF1720: 'movk x16, #0x7d07, lsl #48',
        0xB0558: 'mov x17, #0x190', 0xB0564: 'movk x16, #0x88a3, lsl #48',
        0xAA058: 'mov x17, #0x258', 0xAA064: 'movk x16, #0xac50, lsl #48',
        0xA3964: 'mov x17, #0x250', 0xA3970: 'movk x16, #0x8779, lsl #48',
        0x7B4B4: 'add x19, x19, #0x3f4', 0x7B540: 'ldr w9, [x9, #0x3f4]',
        0x7CB20: 'str w8, [x20, #0x3f4]', 0x7CB90: 'cbnz w0, #0x7cc60',
        0x7CC68: 'str w8, [x20, #0x3f4]', 0x7BB00: 'str w8, [x20, #0x3f4]',
    })
    assert d.startswith(b'VideoInterfaceIOAV.cpp', 0x83B347)
    assert d.startswith(b'startLinkGated', 0x81DA7D)
    assert d.startswith(b'linkType=%s _linkStatusMask=%x', 0x80C4AC)


def setup(lab, active):
    pipe = Pipe(lab)
    m, gain = pipe.m, Gain(lab, pipe)
    prepare(m, lab.d, 0)
    if active:
        pipe.open()
    for n in (0x2A3, 0x2A4, 0x2A7, 0x2A8, 0x2A9, 0x2AA, 0xE6, 0xEF, 0xF0,
              0xF1, 0x154, 0xB0, 0xAA, 0xA3, 0x7B, 0x7C, 0x380, 0x381):
        p = n << 12
        if not any(a <= p <= b for a, b, _ in m.cpu.mem_regions()):
            m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            m.cpu.mem_write(p, lab.d[p:p+4096])
    m.cpu.mem_map(ARENA, 0x10000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    for a, x in ((GATE+16, LOOP), (GATE+24, VIDEO), (LOOP+16, LOCK), (THREAD, T1),
                 (TIMING+24, TIMING), (COLOR+24, COLOR), (SOURCE+0x400, PATH),
                 (SOURCE+0x428, PATH), (PATH+0x58, CONNECTOR), (CONNECTOR+0x158, PORT)):
        m.put(a, x)
    return pipe, gain


def construct(m, kind):
    table, timing, color, _ = METHODS[kind]
    m.go(0x2A3740, 0x2A375C, x0=int(kind == 'stub'), x1=int(kind == 'alternate'), sp=STACK)
    call, store = {'ioav': (0x2A383C, 0x2A38A4), 'alternate': (0x2A3798, 0x2A37D8),
                   'stub': (0x2A37EC, 0x2A3824)}[kind]
    # Supply the normal platform choice or the stub fallback. Check table
    # addresses before pointer signing. Dispatch local methods explicitly.
    m.go(0x2A37E0 if kind == 'stub' else 0x2A3760, call, x0=0)
    m.go(call+4, store, x0=VIDEO)
    assert m.reg(16) == table
    if kind == 'ioav':
        m.put(VIDEO+0x30, GATE)
        m.go(0x2A43D4, 0x2A43D8, x19=VIDEO, x22=SOURCE)
        m.go(0x2A75FC, 0x2A7600, x19=VIDEO, x23=TIMING, x21=COLOR)
    elif kind == 'alternate':
        m.put(VIDEO+0x58, TIMING)
        m.put(VIDEO+0x60, COLOR)
        m.go(0x2AA3C0, 0x2AA3C8, x0=VIDEO)
    else:
        m.go(0x2A9E5C, 0x2A9E64, x0=VIDEO)
    m.go(timing, timing+4, x0=VIDEO)
    first = m.reg(0)
    m.go(color, color+4, x0=VIDEO)
    return first, m.reg(0)


def ioav(m, provider):
    m.go(0x2A9084, 0x2A91A8, x0=VIDEO, sp=STACK)
    assert (m.reg(0), m.reg(1)) == (SOURCE, 0) and m.get(LOCK+8) == T1
    m.go(0xE651C, 0xE6530)
    assert (m.reg(0), m.reg(1), m.reg(2)) == (SOURCE+0x50, 1, 0)
    a = (0xEFE08, 0xF06D4, 0xF16F0)[provider]
    m.go(a, a+0x20)
    assert m.reg(0) == PATH
    if provider == 2:
        m.go(0xF1EDC, 0xF1EEC)
    else:
        # Both selected (1, 0) call sites reach the same implementation.
        m.go(0x154AF8 if provider == 0 else 0xB0538, 0xB0554)
        assert m.reg(0) == CONNECTOR
        m.go(0xAA038, 0xAA054)
        assert (m.reg(0), m.reg(2)) == (PORT, 1)
        m.go(0xA3940, 0xA3960)
        m.go(0x7B45C, 0x7B488)
        m.go(0x7B4B4, 0x7B518)
        value = m.reg(0)
        m.put(ASYNC+16, PORT)
        m.put(ASYNC+32, STATUS)
        m.go(0x7B538, 0x7B548, x0=ASYNC)
        assert value == m.get(STATUS, 'I')
        m.go(0x7B520, 0x7B530)
        m.go(0xA3978, 0xA3988, x0=value)
    m.go(0x2A91C0, 0x2A91DC)
    m.go(0x2A9108, 0x2A914C)
    assert m.get(LOCK+8) == 0 and not m.get(LOCK+16, 'I')
    return m.reg(0)


def exercise(lab, active):
    pipe, gain = setup(lab, active)
    m = pipe.m
    before = (m.active(), m.get(TIME, 'B'))
    assert before == (bool(active), active)
    assert construct(m, 'stub') == (0, 0)
    m.go(0x2A9E34, 0x2A9E38, x0=VIDEO)
    assert m.reg(0) == 1
    modes = construct(m, 'alternate')
    assert modes == (TIMING, COLOR)
    m.go(0x2AA398, 0x2AA3B0, x0=VIDEO)
    assert m.reg(0) == 1
    same_mode(m, gain, (*modes, m.reg(0)))
    m.go(0x2AA3B4, 0x2AA3BC, x0=VIDEO, x1=0)
    m.go(0x2AA398, 0x2AA3B0, x0=VIDEO)
    assert not m.reg(0)
    modes = construct(m, 'ioav')
    assert modes == (TIMING, COLOR)
    seq = []
    for provider in (0, 1):
        mask = PORT+0x3F4
        m.put(mask, 1, 'I')  # unrelated bit 0 remains set throughout
        m.put(ROUTE+8, 1, 'I')
        assert ioav(m, provider) == 0
        for status in (1, 0):
            m.go(0x7CA50, 0x7CB24, x19=ROUTE, x20=PORT)
            assert m.get(mask, 'I') == 3
            seq.append(ioav(m, provider))
            if status:
                m.go(0x7CB90, 0x7CB94, x0=status)
                seq.append(ioav(m, provider))
                assert m.get(mask, 'I') == 1
        same_mode(m, gain, (*modes, seq[-1]))
        m.go(0x7BAD8, 0x7BB04, x19=ROUTE, x20=PORT)
        seq.append(ioav(m, provider))
    assert seq == [1, 0, 1, 0]*2
    for bit in [0, 1]:
        m.put(PATH+0x2C0, bit, 'B')
        assert ioav(m, 2) == bit
    same_mode(m, gain, (*modes, bit))
    assert before == (m.active(), m.get(TIME, 'B')) and not gain.actions
    assert gain.read() == 0 and gain.actions == [('get', active)]
    return dict(assumed_active=active, mask_path_link=seq, mode_matches=4,
                active_at_gain=gain.actions[0][1])


def audit():
    lab = Lab()
    check(lab.d)
    return [exercise(lab, n) for n in (0, 1)]


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
