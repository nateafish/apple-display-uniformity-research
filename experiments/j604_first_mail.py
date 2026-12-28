"""J604 26D5036l. How much earlier activity can a BLM stop reply establish?

Use the embedded Thumb and A64 instructions in separate, synthetic address
spaces. Copy only the event data between them. Hardware, scheduling, initial
RAM and helpers are model inputs. No live mailbox, register or display access.
"""
import json
import sys

import unicorn as uc

from bcal_boot_order_static import cfg, mandatory, slot, verify
from bcal_isolation import get, put, run
from j604_bcal_gate import D, P, image
from j604_bcal_gate_tail import BLM, BOX, BUS, HAL, RAM, S, check as check_tail
from j604_first_feedback import CMD, Trace, check as check_feedback
from j604_first_latch import ACTIVE, enable
from pza_m3 import CODE, RAM as MR, image as program, reg

BASE = RAM+0x7A4000
RING, LISTENER, OWNER = D+0x36000, D+0x36800, D+0x36A00
STATE, MASK = 0x8418, 0x418


def event(blob, mask, command, *, mode='init', queue='free'):
    """Run end of initialization, then the stop request if the MCU is running."""
    u = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    u.mem_map(CODE, 0x9000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    u.mem_write(CODE, blob)
    for page, length in ((MR, 0x12000), (0x406B4000, 4096), (0x50004000, 4096)):
        u.mem_map(page, length, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    u.reg_write(reg.UC_ARM_REG_SP, MR+0x10000)
    u.reg_write(reg.UC_ARM_REG_R9, MR)
    sent = []

    def memory(offset):
        return get(u, MR+offset, 'I')[0]

    def run(start, end):
        u.emu_start(CODE+start+1, CODE+end, count=300)
        assert u.reg_read(reg.UC_ARM_REG_PC) == CODE+end

    def helper(cpu, pc, n, _):
        # External shutdown helpers return successfully. Observe 0x7010
        # instead of replacing the sender, its ring allocation or the write.
        if pc == CODE+0x7010:
            sent.append(tuple(cpu.reg_read(reg.UC_ARM_REG_R0+i) for i in range(3)))
        else:
            cpu.reg_write(reg.UC_ARM_REG_PC, (pc+n) | 1)

    for off in (0x57B6, 0x57BA, 0x57E0, 0x57E4, 0x57E8, 0x7010):
        u.hook_add(uc.UC_HOOK_CODE, helper, begin=CODE+off, end=CODE+off)
    put(u, MR+MASK, 'I', mask)
    if mode == 'init':
        u.reg_write(reg.UC_ARM_REG_R4, MR+0x8404)
        run(0x5ABC, 0x5ACA)
        assert memory(STATE) == 2 and sent.pop() == (0, 13, 0)
    else:
        put(u, MR+STATE, 'I', mode)
    if queue == 'full':
        put(u, MR+0x8434, 'I', memory(0x8438)+128)
    if queue == 'no_slot':
        put(u, MR+0x8450, 'I', memory(0x844C)+32)
    prev = memory(0x8434)
    put(u, MR+0xC34, 'I', command)
    put(u, 0x50004108, 'I', 0)
    u.reg_write(reg.UC_ARM_REG_R4, 0)
    run(0x64B4, 0x6518)
    assert memory(STATE) == 0
    assert sent == ([(17, 15, 0)] if mode else [])
    if not sent or not (mask & (1 << 17)) or queue != 'free':
        assert memory(0x8434) == prev and not get(u, 0x50004108, 'I')[0]
        return None
    assert memory(0x8434) == prev+1 and get(u, 0x50004108, 'I') == (0x100,)
    return prev & 127, bytes(u.mem_read(MR, 0xC34))


class Delivery(Trace):
    def __init__(self, d):
        super().__init__(d)
        for page in (0x83D000, 0x2CF000, 0x326000, 0x332000):
            self.cpu.mem_map(page, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            self.cpu.mem_write(page, d[page:page+4096])
        # Model a successful allocation and the owner's pipeline pointer.
        self.go(0x2B2C4C, 0x2B2C5C, x19=BOX, x20=HAL, x22=RING)
        self.go(0x326A0C, 0x326A14, x0=LISTENER, x16=0x8A0C38, x20=OWNER, x19=BOX)
        self.put(OWNER+0x160, P)
        assert self.get(BOX+0xB0, 'I') == 0x7A4000 and self.get(BOX+0x98) == LISTENER
        self.go(0x2D8490, 0x2D8498, x0=BLM)
        self.put(BOX+0x41, 0, 'B')
        self.go(0x325024, 0x325034, x19=P, x20=1, sp=S)
        assert self.get(BOX+0x41, 'B') == 1 and not self.get(ACTIVE, 'B')
        self.resume()

    def resume(self):
        # did_power_on clears +c0 and sets the group filter. Assume no
        # contention on the mailbox's own lock.
        self.go(0x2CF008, 0x2CF098, x0=1, x19=BLM, sp=S)
        self.go(0x2CF098, 0x2CF114)
        assert not self.get(ACTIVE, 'B') and self.get(BOX+0xAC, 'I') == 0xFFFFFFFF

    def request(self, blob):
        assert enable(self) == ['mode1', 'imem', 'dmem', 'mode2', 'active']
        assert self.get(BASE+MASK, 'I') == 0xFFFFFFFF
        self.put(CMD, 0x41000, 'I')
        self.go(0x2D81F4, 0x2D8274, x0=1, x19=BLM, x20=BUS)
        assert self.get(CMD, 'I') == 0x40000
        sent = event(blob, self.get(BASE+MASK, 'I'), self.get(CMD, 'I'))
        assert sent
        desc, shared = sent
        self.cpu.mem_write(BASE, shared)
        return desc

    def enqueue(self, desc, case):
        self.go(0x1FCE20, 0x1FCE38, x19=BOX)
        if case in ('no_group', 'occupied'):
            if case == 'no_group':
                self.put(BOX+0xAC, 1, 'I')
            else:
                self.put(RING+0x1C, 1, 'B')
            self.go(0x2B257C, 0x2B292C if case == 'no_group' else 0x2B2928, x0=BOX, x1=desc, sp=S)
            assert not self.get(ACTIVE+1, 'B') and not self.get(RING+8, 'I')
            return False
        self.go(0x2B257C, 0x2B2A5C, x0=BOX, x1=desc, sp=S)
        assert self.reg(16) == 0x2B2BA0
        self.go(0x2B2A60, 0x2B2A74)
        assert [self.reg(i) for i in (1, 2, 3)] == [0x2B2BA0, BOX, RING]
        assert get(self.cpu, RING+8, 'III') == (17, 15, 0)
        assert self.get(RING+0x18, 'I') == self.get(BOX+0x44, 'I')
        assert self.get(RING+0x1C, 'B') == 1
        return True

    def dispatch(self, expected):
        # Scheduler passes back the two captured arguments; no real scheduler.
        self.reads.clear()
        self.go(0x2B2BA0, 0x2B2BD8 if expected else 0x2B2BF4, x0=BOX, x1=RING, sp=S)
        if expected:
            assert self.reg(0) == LISTENER and self.reg(1) == RING
            self.go(0x3324D8, 0x332514, lr=0x2B2BE8)
            assert self.reg(0) == BLM
            self.go(0x2CA5F0, 0x2CA648, lr=0x33252C)
            assert (self.reg(2), self.reg(3)) == (4969, 0x83EC44)
            self.go(0x2CA64C, 0x2B2BF4)
        assert not self.reads and not self.get(RING+0x1C, 'B')
        assert self.get(ACTIVE+1, 'B') == expected

    def timeout(self):
        # Force all 40 waits to elapse before dispatch. Skip the timer,
        # diagnostic and statistics helper. Model an empty hardware mailbox.
        assert self.get(ACTIVE+1, 'B') == 0
        self.go(0x2CA708, 0x2CA70C, x19=BLM, x21=BUS, sp=S)
        for i in range(40):
            self.go(0x2CA70C, 0x2CA718)
            self.go(0x2CA71C, 0x2CA724 if i == 39 else 0x2CA70C)
        self.go(0x2CA724, 0x2CA740)
        assert self.reg(2) == 4941
        self.go(0x2CA744, 0x2CA750)
        self.go(0x2CA754, 0x2CB234)
        self.go(0x2CB244, 0x2CB250)
        self.go(0x2B1ED4, 0x2B1F60, lr=0x2CB258)
        self.go(0x2B1F68, 0x2B1F78)
        self.cpu.ctl_flush_tb()
        run(self.cpu, 0x2B1838, 0x2CB258, lr=0x2B1F7C)
        self.go(0x2CB258, 0x1FD820)
        self.empty()
        self.go(0x1FDD04, 0x2CB268)
        self.go(0x2CB268, 0x2CB328)
        assert not self.get(BOX+0x41, 'B') and self.get(BOX+0x44, 'I') == 1
        assert self.get(ACTIVE, 'B') == 1
        self.go(0x2CB328, 0x2CB32C)
        assert not self.get(ACTIVE, 'B')


def check(d):
    check_tail(d)
    slot(d, 0x879E40, 0x48, 0x2B257C, 0xC370)
    slot(d, 0x8A0C38, 0, 0x3324D8, 0x4537)
    assert d.startswith(b'UPAsynchronousScheduler.cpp\0', 0x832B64)
    verify(d, {
        0x325030: 'bl #0x1fd538', 0x32503C: 'bl #0x1fd664',
        0x32506C: 'ldr x1, [x19, #0x3ec0]', 0x325070: 'bl #0x326998',
        0x3269F0: 'adrp x16, #0x8a0000', 0x3269F4: 'add x16, x16, #0xc28',
        0x3269F8: 'add x16, x16, #0x10', 0x326A10: 'str x0, [x19, #0x98]',
        0x1FCE20: 'ldrb w8, [x19, #0x41]', 0x1FCEA4: 'blraa x8, x16',
        0x1FD644: 'str w8, [x1, #0x44]', 0x1FD65C: 'strb w8, [x1, #0x41]',
        0x2CF020: 'strb wzr, [x19, #0xc0]', 0x2CF094: 'bl #0x2b2d9c',
        0x2B2DA0: 'str w2, [x1, #0xac]', 0x2B2A30: 'ldr w12, [x19, #0x44]',
        0x2B2A4C: 'str w12, [x3, #0x18]', 0x2B2A74: 'bl #0x20a1e0',
        0x20A2C0: 'str x25, [x24, #8]', 0x20A2C4: 'stp x23, x22, [x24, #0x18]',
        0x2B2BB0: 'ldr w8, [x1, #0x18]', 0x2B2BB4: 'ldr w9, [x0, #0x44]',
        0x2B2BC0: 'b.ne #0x2b2be8', 0x2B2BE4: 'blraa x8, x16',
        0x332528: 'blraa x8, x16', 0x33252C: 'cbz w0, #0x3325cc',
        0x332540: 'ldr x8, [x8, #0x2768]',
    })
    g = cfg(d, 0x2B2BA0, 0x2B2BFC)
    mandatory(g, 0x2B2BA0, 0x2B2BE4, 0x2B2BB0, 0x2B2BB4, 0x2B2BC0)


def first_stop(paths):
    from j604_first_current import collect, images, ms_per_tick, read_log
    from j604_first_history import dcp
    rows = list(read_log(paths))
    scale = ms_per_tick()
    groups = collect(rows, images(), scale, limit=None)
    boot, = [b for b, group in groups.items() if any(k == 'ack' for t, k, *_ in group)]
    data = sorted(groups[boot])

    def first(which):
        return next(t for t, k, *_ in data if k == which)

    gain, stop = first('gain_object'), first('ack')
    assert first('off_request') < first('dark') < first('off') < stop < first('disable') < first('load')
    assert not any(k in ('hard', 'timeout', 'init', 'data', 'blm_en', 'blm_ltm', 'enable',
                         'unknown_blm', 'error') for t, k, *_ in data if gain <= t <= stop)
    records = sorted({(r['machTimestamp'], m) for r in rows
                      if (r.get('bootUUID') or '').lower() == boot and (m := dcp(r))
                      and gain <= r['machTimestamp'] <= stop})
    gap, prev, following = max((b-a, s, t) for (a, s), (b, t) in zip(records, records[1:]))
    assert prev.startswith('[DCP:PipeDCP_H16GSC.cpp:2807]') and following.startswith('[DCP:FramebufferDCP.cpp:4865]')
    assert round(gap*scale, 3) == 359339.531
    return dict(gain_to_ack_ms=round((stop-gain)*scale, 3), retained_internal_messages=len(records),
                longest_gap_ms=round(gap*scale, 3), ack_to_disable_ms=round((first('disable')-stop)*scale, 3))


def audit(paths=()):
    d = image()
    blob = program(bytes(4096)+d)
    check_feedback(d, blob)
    check(d)
    sent = 0
    for mode in (0, 1, 2, 'init'):
        for mask, queue in ((0xFFFFFFFF, 'free'), (1, 'free'), (0xFFFFFFFF, 'full'),
                            (0xFFFFFFFF, 'no_slot')):
            delivered = event(blob, mask, 0x40000, mode=mode, queue=queue) is not None
            assert delivered == bool(mode and mask > 1 and queue == 'free')
            sent += delivered
    results = {}
    for case in ('normal', 'after_close', 'reopened', 'isolated_resume', 'no_group', 'occupied'):
        m = Delivery(d)
        desc = m.request(blob)
        if not m.enqueue(desc, case):
            results[case] = 'not_queued'
            continue
        if case in ('after_close', 'reopened'):
            m.timeout()
            if case == 'reopened':
                m.go(0x2CB2DC, 0x2CB2EC, x20=BLM, sp=S)
                assert m.get(BOX+0x41, 'B') == 1
        elif case == 'isolated_resume':
            # Counterfactual control, without the preceding full power-off.
            m.resume()
        assert m.get(ACTIVE, 'B') == int(case == 'normal')
        m.dispatch(case in ('normal', 'isolated_resume'))
        results[case] = 'logged' if m.get(ACTIVE+1, 'B') else 'stale'
    return dict(m3_cases=16, m3_queued=sent, delivery=results, measured_at_gain=None,
                reference=first_stop(paths) if paths else None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(sys.argv[1:]), indent=2))
