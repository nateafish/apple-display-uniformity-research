"""J604, 26D5036l. Do boot mode, A451 and block 47 share a display gate?

Run selected local instruction ranges with one synthetic display. Stop
contending workers at the scheduler and model retries as fresh entries.
The artificial interleavings are tests, not traces of a physical boot.
No device I/O, UCAL output or host changes.
"""
import json
import struct

import unicorn as uc

from bcal_boot_order_static import (DISPLAY, DCP_PARTS, MAIN, SERVICE, calls, cfg, dispatch,
                                    mandatory, mode_request, power_requests, slot, verify)
from j604_bcal_gate import (BLOCK, D, G, L, M, POWER, T1, T2, THREAD, check_dispatch,
                            check_display, check_lock)
from j604_bcal_gate_outcomes import ALLOC, CLOSURE, REJECT
from j604_first_pipe import ACTIVE, BLM, TIME, timings
from j604_first_replay import Pipe
from j604_ucal_neutral import Children
from j604_ucal_panel import DESCRIPTOR, Lab, SIZE
from j604_ucal_restore import Restore

BASE = 0x1580000
SERVICE_OBJ, TABLE = D+0x5A68, 0xB33050
OWNER, REGISTRY, ENTRY, STATE, INPUT, REPLY = (
    BASE+i for i in (0, 0x100, 0x1000, 0x2000, 0x3000, 0x3100))
# PCs where a helper has returned control to the Python coordinator.
POINTS = {0x27F918: 'timing', 0x27FAE4: 'pipeline', 0x262D74: 'video',
          0x2CA7E4: 'blm', 0x2B1CCC: 'segment', 0x2CB28C: 'stats',
          0x2CB314: 'mode2', 0x2CA8C0: 'latched'}
STAGES = ('timing', 'pipeline', 'video', 'blm', 'imem', 'dmem', 'stats', 'mode2', 'latched')


def check(d):
    check_display(d)
    check_dispatch(d)
    check_lock(d)
    dispatch(d)
    mode_request(d)
    power_requests(d)
    slot(d, SERVICE, 0x150, 0x281334, 0x45A9)
    slot(d, DISPLAY, 0x38, 0x29998C, 0x50CA)
    slot(d, MAIN, 0x878, 0x261A0C, 0x3012)
    direct, tags = calls(d, DCP_PARTS, (0x1B0C64, 0x1EE458, 0x27F8E8), (0x50CA, 0xA1E4))
    assert direct == {0x1B0C64: [0x33A5C4], 0x1EE458: [0x1F8E74],
                      0x27F8E8: [0x27F5C4, 0x290350, 0x290B90, 0x2916B0]}
    assert tags == {0x50CA: [0x1EE478], 0xA1E4: [0x1B1198]}
    verify(d, {
        0x3370EC: 'mov x0, x22', 0x337120: 'ldr x8, [x16, #0x150]',
        0x33712C: 'movk x17, #0x45a9, lsl #48', 0x337130: 'blraa x8, x17',
        0x281334: 'mov x8, #-0x3300', 0x281338: 'add x8, x0, x8',
        0x28133C: 'ldr x0, [x8]', 0x33714C: 'str x0, [x10, #0x10]',
        0x33A554: 'ldp x8, x23, [x21, #0x10]', 0x33A55C: 'ldp x10, x24, [x8, #0x10]',
        0x33A568: 'ldr x25, [x10, #0x10]', 0x33A588: 'casa x11, x10, [x22]',
        0x33A5F0: 'casl x10, x8, [x22]', 0x33A62C: 'bl #0x38c6b8',
        0x1F8E0C: 'ldr x8, [x9, #0x2758]', 0x1F8E18: 'ldp x9, x21, [x8, #0x10]',
        0x1F8E38: 'casa x11, x10, [x20]', 0x1F8E74: 'bl #0x1ee458',
        0x1F8EA0: 'casl x10, x8, [x20]', 0x1F8ED8: 'bl #0x38c6b8',
        0x1EE474: 'ldr x8, [x16, #0x38]!', 0x1EE47C: 'blraa x8, x16',
        0x29A23C: 'bl #0x2843a8', 0x29034C: 'mov w1, #1',
        0x290B8C: 'mov w1, wzr', 0x2916AC: 'mov w1, #1',
    })
    assert 0x5A68-0x3300 == 0x10+0x2758 == 0x2768
    mandatory(cfg(d, 0x33A458, 0x33A640), 0x33A458, 0x33A5F0,
              0x33A554, 0x33A588, 0x33A5C0, 0x33A5C4, 0x33A5D4)
    mandatory(cfg(d, 0x1F8DC4, 0x1F8EEC), 0x1F8DC4, 0x1F8EA0,
              0x1F8E0C, 0x1F8E38, 0x1F8E70, 0x1F8E74, 0x1F8E84)
    mandatory(cfg(d, 0x29998C, 0x29A588), 0x29998C, 0x29A23C, 0x299FE0, 0x29A214)


def bind(m, d):
    for p in (0x337000, 0x281000, 0x33A000, 0x1F8000, 0x1EE000):
        if any(a <= p <= b for a, b, _ in m.cpu.mem_regions()):
            assert m.cpu.mem_read(p, 4096) == d[p:p+4096]
            continue
        m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.cpu.mem_write(p, d[p:p+4096])
    m.cpu.mem_map(TABLE & ~4095, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m.cpu.mem_map(BASE, 0x8000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m.put(OWNER+0x90, D)
    m.put(REGISTRY, ENTRY)
    m.put(REGISTRY+8, STATE)
    m.put(TABLE, D+0x10)  # same display and epoch for all AP commands
    m.go(0x3370A0, 0x33711C, x19=OWNER, x24=REGISTRY, x8=0)
    assert (m.reg(0), m.get(ENTRY+0x18)) == (SERVICE_OBJ, SERVICE_OBJ)
    m.go(0x281334, 0x281340)
    m.go(0x337134, 0x337150)
    assert m.get(ENTRY+0x10) == m.get(D+0x2768) == G
    m.put(REGISTRY+0x10, 1, 'I')
    m.put(OWNER, REGISTRY)
    m.put(OWNER+8, STATE)
    m.go(0x1F1648, 0x1F1D3C, x0=int.from_bytes(b'A451', 'big'))
    assert m.reg(16) == 0x1F8DC4
    assert m.state() == (0, 0)


def start(m, lane, thread, blocked=False):
    m.put(THREAD, thread)
    if lane == 'power':
        return m.enter(POWER, thread, blocked)
    if lane == 'mode':
        m.go(0x33A458, 0x33A4AC, x0=OWNER, x1=INPUT, x2=REPLY, sp=BASE+0x5000)
        m.go(0x33A4B0, 0x33A62C if blocked else 0x33A5C4)
        assert (m.reg(22), m.reg(25)) == (L+8, L)
        if not blocked:
            assert (m.reg(0), m.reg(1), m.reg(3)) == (D, SERVICE_OBJ, ENTRY)
    else:
        assert lane == 'attach'
        m.go(0x1F8DC4, 0x1F8ED8 if blocked else 0x1F8E74, x0=INPUT,
             x4=REPLY+8, x5=4, sp=BASE+0x6000)
        assert (m.reg(20), m.reg(23)) == (L+8, L)
    assert m.reg(0) == (L+8 if blocked else D)
    return m.cpu.context_save()


def finish(m, lane, thread, saved):
    if lane == 'power':
        m.leave(POWER, thread, saved)
    else:
        m.cpu.context_restore(saved)
        m.put(THREAD, thread)
        if lane == 'mode':
            m.go(0x33A5C8, 0x33A624, x0=0)
        else:
            assert lane == 'attach'
            m.go(0x1F8E78, 0x1F8ED0, x0=0)
            assert m.get(REPLY+8, 'B') == 1
        assert not m.reg(0)


def controls(lab):
    # Same-thread recursion and reverse ordering are essential controls.
    m = Pipe(lab).m
    bind(m, lab.d)
    for lane in ('mode', 'power'):
        outer = start(m, 'attach', T2)
        assert m.state() == (T2, 1)
        start(m, lane, T1, True)
        assert m.state() == (T2, 1)
        finish(m, 'attach', T2, outer)
        assert m.state() == (0, 0)
        outer = start(m, lane, T1)
        for other in ('attach', 'block'):
            inner = start(m, other, T1) if other == 'attach' else m.enter(BLOCK, T1)
            assert m.state() == (T1, 2)
            if other == 'attach':
                finish(m, other, T1, inner)
            else:
                m.leave(BLOCK, T1, inner)
            assert m.state() == (T1, 1)
        finish(m, lane, T1, outer)
        assert m.state() == (0, 0)


class Delivery:
    """Grant an early query and even an early block 100, then race only 47."""
    def __init__(self, pipe, lane, at):
        self.pipe, self.lane, self.at = pipe, lane, at
        self.seen = []
        self.status = None

    def contend(self, header, attachment):
        m = self.pipe.m
        before = int(self.at == 'latched')
        assert m.get(TIME, 'B') == 1 and m.get(ACTIVE, 'B') == before
        assert m.get(BLM+0x1D0, 'B') == 1
        if not self.lane:
            # Counterfactual: no outer gate. A451 and the block may enter.
            saved = start(m, 'attach', T2)
            assert m.state() == (T2, 1)
            finish(m, 'attach', T2, saved)
            self.status = m.receive(header, attachment)
            assert self.status == (REJECT if before else 0)
            return
        assert m.state() == (T1, 1)
        start(m, 'attach', T2, True)
        assert m.state() == (T1, 1)
        m.cpu.mem_write(DESCRIPTOR, header)
        m.cpu.mem_write(ALLOC, attachment)
        m.cpu.mem_write(CLOSURE+0x20, struct.pack('<5Q', M, DESCRIPTOR, 288, 0, 0))
        m.submit(T2, blocked=True)
        assert m.events[-1] == 'contention' and m.state() == (T1, 1)
        assert not m.receipts and not any(row[0] == 0x2D7C5C for row in self.pipe.trace)
        assert m.get(BLM+0x1D0, 'B') == 1

    def receive(self, header, attachment):
        m = self.pipe.m
        assert m.state() == (0, 0) and not m.active()
        outer = start(m, self.lane, T1) if self.lane else None
        original = m.go

        def monitor(first, last, **regs):
            original(first, last, **regs)
            stage = POINTS.get(last)
            if not stage:
                return
            if stage == 'segment':
                stage = 'dmem' if 'imem' in self.seen else 'imem'
            self.seen.append(stage)
            assert m.state() == ((T1, 1) if self.lane else (0, 0))
            if stage == self.at:
                saved, thread = m.cpu.context_save(), m.get(THREAD)
                m.go = original
                try:
                    self.contend(header, attachment)
                finally:
                    m.cpu.context_restore(saved)
                    m.put(THREAD, thread)
                    m.go = monitor

        m.go = monitor
        try:
            sequence = timings(m, *self.pipe.config, changed=False, video=False)
        finally:
            m.go = original
        assert tuple(self.seen) == STAGES
        assert sequence == ['mode1', 'imem', 'dmem', 'mode2', 'active'] and m.active()
        if self.lane:
            finish(m, self.lane, T1, outer)
            assert m.state() == (0, 0)
            # Re-enter with unchanged inputs. No real-time scheduling assumed.
            acquired = start(m, 'attach', T2)
            assert m.state() == (T2, 1)
            finish(m, 'attach', T2, acquired)
            self.status = m.receive(header, attachment)
        return self.status


def audit():
    lab = Lab()
    check(lab.d)
    controls(lab)
    records = Children(lab.cases).records()
    summary = {}
    for lane in ('mode', 'power', None):
        passed = []
        for at in STAGES:
            for key in 'AB':
                pipe = Pipe(lab)
                m = pipe.m
                bind(m, lab.d)
                delivery = Delivery(pipe, lane, at)
                replay = Restore(lab, pipe.gain, delivery)
                assert replay.query(records[key], padded=True) == 'replayed'
                blocked = lane is not None or at == 'latched'
                size, status = (0, REJECT) if blocked else (SIZE, 0)
                assert replay.aggregate == [1] and replay.seen == [status]
                assert replay.per_block == [1]*74+[int(not blocked)]
                assert m.state() == (0, 0) and m.receipts == [(key, status, size, size)]
                assert m.active() and m.valid == (not blocked) and m.current == ('A' if blocked else key)
                assert [v for pc, _, v, _ in pipe.trace if pc == 0x2D7C5C] == [int(blocked)]
                assert [bit for pc, _, _, bit in pipe.trace if pc == 0x32CB18][0] == 0
                if not status:
                    passed.append(at+'_'+key)
        summary[lane or 'no_outer_gate'] = dict(tests=len(STAGES)*2, accepted=passed)
    return summary


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
