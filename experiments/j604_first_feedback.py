"""Which 26D5036l BLM log paths actually sample the activity bit?

Link DCP and the matching M3's selected callback paths in synthetic RAM.
The delivery of a message is assumed. No physical power, memory or I/O.
"""
import json
import struct

import capstone as cs
import unicorn as uc
import unicorn.arm64_const as arm

from bcal_boot_order_static import BLM as TABLE, MAIN, SECONDARY, DCP_PARTS, slot, verify
from bcal_isolation import get, put
from j604_bcal_gate import D, P, image
from j604_bcal_gate_tail import BLM, BUS, RAM, S, Tail
from j604_first_latch import ACTIVE
from pza_m3 import CODE, RAM as M3RAM, image as program, reg

MSG = D+0x37000
FLAGS = P+0x161C8
CMD = RAM+0x7A4000+0xC34


def check(d, blob):
    slot(d, TABLE, 0x100, 0x2CE498, 0x5AA8)
    slot(d, TABLE, 0x110, 0x2CA5F0, 0x3A3E)
    slot(d, SECONDARY, 0x4C0, 0x3006C8, 0xBE3E)
    slot(d, SECONDARY, 0x68, 0x3025A8, 0xD506)
    slot(d, MAIN, 0x1008, 0x3006E8, 0xCAD0)
    slot(d, MAIN, 0x1010, 0x304DAC, 0x5496)
    assert d.startswith(b'handle_stage1_enable blm_en %d ltm_en %d', 0x84551B)
    assert d.startswith(b'Quiescing callback', 0x83EC44)
    verify(d, {
        0x33263C: 'ldr x0, [x8, #0x3d98]', 0x332650: 'mov x17, #0x100',
        0x33266C: 'braa x2, x16', 0x3324FC: 'ldr x0, [x8, #0x3d98]',
        0x332518: 'mov x17, #0x110', 0x2CE548: 'ldrb w8, [x19, #0xc0]',
        0x2CE5D0: 'ldrb w8, [x19, #0xc0]', 0x2CE634: 'ldrb w8, [x19, #0xc0]',
        0x2CE5F8: 'mov x17, #0x4c0', 0x2CE608: 'blraa x8, x16',
        0x2CE65C: 'mov x17, #0x4c0', 0x2CE66C: 'blraa x8, x16',
        0x3006D4: 'sub x0, x0, #0x10', 0x3006D8: 'bl #0x3006e8',
        0x300720: 'strb w9, [x8]', 0x300724: 'bl #0x3007b0',
        0x3007CC: 'ldrb w8, [x22, #0x1c9]', 0x3007D0: 'ldrb w9, [x22, #0x1c8]',
        0x3007F8: 'bl #0x30938', 0x3025B0: 'strb w1, [x8]', 0x304DB4: 'strb w1, [x8]',
        0x2D8228: 'and w2, w8, #0xffffc7ff', 0x2D8234: 'str w2, [x10, w8, uxtw]',
        0x2CA648: 'bl #0x30938', 0x2CA64C: 'strb w19, [x20, #0xc1]',
    })
    # All direct branches to these two routines and the recognized virtual
    # call tags in the executable ranges. Indirect aliases remain possible.
    tags = {0xBE3E: [], 0xCAD0: [], 0x5496: [], 0xD506: []}
    branches = {0x3006E8: [], 0x3007B0: []}
    for lo, hi in DCP_PARTS:
        for i, (w,) in enumerate(struct.iter_unpack('<I', d[lo:hi])):
            pc = lo+4*i
            if w & 0xFFE00000 == 0xF2E00000 and (tag := (w >> 5) & 0xFFFF) in tags:
                tags[tag].append(pc)
            if w & 0x7C000000 == 0x14000000:
                target = pc+4*(((w & 0x3FFFFFF)^0x2000000)-0x2000000)
                if target in branches:
                    branches[target].append(pc)
    assert tags == {0xBE3E: [0x2CE604, 0x2CE668], 0xCAD0: [], 0x5496: [],
                    0xD506: [0x2DEFD0, 0x2DFCAC]}, tags
    assert branches == {0x3006E8: [0x3006D8], 0x3007B0: [0x300724, 0x3025BC, 0x304DBC]}
    th = cs.Cs(cs.CS_ARCH_ARM, cs.CS_MODE_THUMB | cs.CS_MODE_MCLASS)
    for pc, op in {0x5ABC: 'movs r0, #0', 0x5ABE: 'movs r1, #0xd',
                   0x5AC0: 'movs r2, #0', 0x5AC2: 'bl #0x7010',
                   0x64C0: 'ubfx r5, r0, #0xb, #3', 0x6508: 'bl #0x57b2',
                   0x6512: 'bl #0x57cc', 0x57F0: 'b.w #0x57b2',
                   0x57BE: 'movs r0, #0x11', 0x57C0: 'movs r1, #0xf',
                   0x57C8: 'b.w #0x7010'}.items():
        assert ' '.join(next(th.disasm_lite(blob[pc:pc+4], pc))[2:]) == op


class Trace(Tail):
    def __init__(self, d):
        super().__init__(d)
        for page in (0x2CE000, 0x2D8000, 0x300000, 0x302000, 0x304000):
            self.cpu.mem_map(page, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            self.cpu.mem_write(page, d[page:page+4096])
        self.reads = []
        self.cpu.hook_add(uc.UC_HOOK_MEM_READ,
                          lambda u, *_: self.reads.append(u.reg_read(arm.UC_ARM64_REG_PC)),
                          begin=ACTIVE, end=ACTIVE)

    def logged(self):
        sp = self.cpu.reg_read(arm.UC_ARM64_REG_SP)
        assert [self.reg(i) for i in (1, 2, 3)] == [0x840601, 21228, 0x84551B]
        return self.get(sp), self.get(sp+8)

    def ack(self, active, alternate):
        self.put(ACTIVE, active, 'B')
        self.put(FLAGS, 0, 'H')
        self.put(BLM+0x27F7D, int(alternate), 'B')
        put(self.cpu, MSG+8, 'III', 0, 13, 0)
        self.reads.clear()
        self.go(0x2CE498, 0x2CE4D4, x0=BLM, x1=MSG, sp=S)
        # Ordinary and alternate modes both look at the BLM activity byte.
        self.go(0x2CE4EC, 0x2CE5B8 if alternate else 0x2CE530, x0=3 if alternate else 0)
        site = 0x2CE5D0 if alternate else 0x2CE548
        if not active:
            self.go(site, 0x2CE60C if alternate else 0x2CE694, x0=BUS)
            if alternate:
                self.go(0x2CE634, 0x2CE694, x0=BUS)
            assert self.reads == ([site, 0x2CE634] if alternate else [site])
            assert self.get(FLAGS, 'B') == 0
            return None
        self.go(site, 0x2CE5F4 if alternate else 0x2CE658, x0=BUS)
        assert (self.reg(0), self.reg(1), self.reg(2)) == (P+0x10, BUS, 1)
        self.go(0x3006C8, 0x3007F8)
        assert self.reads == [site] and self.get(FLAGS, 'H') == 1
        return self.logged()


    def later(self, entry, saved):
        # A later LTM call can reprint the saved BLM field even when the
        # live activity byte differs. It must set the LTM field to nonzero.
        self.put(ACTIVE, 0, 'B')
        self.put(FLAGS, saved, 'H')
        self.reads.clear()
        self.go(entry, 0x3007F8, x0=P+(0x10 if entry == 0x3025A8 else 0), x1=1, sp=S)
        assert self.logged() == (saved, 1) and not self.reads

    def stop(self, blob, active, state, busy):
        # A conditional test of an independently running M3, not a claim
        # that both live DCP values are reachable in an ordinary boot.
        self.put(ACTIVE, active, 'H')
        self.put(CMD, (state << 11) | 0x40000, 'I')
        self.reads.clear()
        self.go(0x2D81F4, 0x2D8274, x0=1, x19=BLM, x20=BUS)
        assert self.get(CMD, 'I') == 0x40000
        sent, end = quiesce(blob, self.get(CMD, 'I'), state, busy)
        if state and not busy:
            assert sent == [(17, 15, 0)] and end == 0
            put(self.cpu, MSG+8, 'III', *sent[0])
            self.go(0x2CA600, 0x2CA648, x0=BLM, x1=MSG, sp=S)
            assert (self.reg(2), self.reg(3)) == (4969, 0x83EC44)
            self.go(0x2CA64C, 0x2CA694)
        else:
            assert not sent and end == state
        assert not self.reads
        assert self.get(ACTIVE+1, 'B') == bool(sent) and self.get(ACTIVE, 'B') == active
        return bool(sent)


def quiesce(blob, command, state, busy):
    # Only the request dispatch and event arguments are relevant. Skip
    # device-specific helpers and stop before queueing an actual event.
    u = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    u.mem_map(CODE, 0x9000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    u.mem_write(CODE, blob)
    for page, length in ((M3RAM, 0x12000), (0x406B4000, 4096)):
        u.mem_map(page, length, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    put(u, M3RAM+0xC34, 'I', command)
    put(u, M3RAM+0x8418, 'I', state)
    u.reg_write(reg.UC_ARM_REG_SP, M3RAM+0x10000)
    u.reg_write(reg.UC_ARM_REG_R9, M3RAM)
    u.reg_write(reg.UC_ARM_REG_R4, int(busy))
    sent = []

    def boundary(cpu, pc, n, _):
        if pc == CODE+0x7010:
            sent.append(tuple(cpu.reg_read(reg.UC_ARM_REG_R0+i) for i in range(3)))
            cpu.reg_write(reg.UC_ARM_REG_PC, cpu.reg_read(reg.UC_ARM_REG_LR) | 1)
        else:
            cpu.reg_write(reg.UC_ARM_REG_PC, (pc+n) | 1)

    for off in (0x57B6, 0x57BA, 0x57E0, 0x57E4, 0x57E8, 0x7010):
        u.hook_add(uc.UC_HOOK_CODE, boundary, begin=CODE+off, end=CODE+off)
    u.emu_start(CODE+0x64B5, CODE+0x6518, count=100)
    assert u.reg_read(reg.UC_ARM_REG_PC) == CODE+0x6518
    return sent, get(u, M3RAM+0x8418, 'I')[0]


def audit():
    d = image()
    blob = program(bytes(4096)+d)
    check(d, blob)
    m = Trace(d)
    for active in (0, 1):
        for alternate in (False, True):
            assert m.ack(active, alternate) == ((1, 0) if active else None)
        for entry in (0x3025A8, 0x304DAC):
            m.later(entry, active)
        for state in range(3):
            for busy in (False, True):
                assert m.stop(blob, active, state, busy) == bool(state and not busy)
    return dict(init_cases=4, ltm_cases=4, quiesce_cases=12,
                init_requires_active=True, ltm_samples_active=False, quiesce_samples_active=False)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
