"""26D5036l J604. Can the host reach block 47 while power-off is queued?

Only read the pinned kernel collection. Synthetic vote counts, scheduler,
objects and descriptor. No actual threads, DMA, RPC or device operations.
"""
import json
import struct

import unicorn as uc

import bcal_hibernate_static as kc
from j604_stopped_host import Host, AP, PM, EXPERT, COUNT, SP

EVENT, LOOP, ZERO, BRIDGE, SOURCE, JOB, META, ARRAY, THREAD, GATE = (
    AP+n for n in range(0xC000, 0xCA00, 0x100))
SCHED = AP+0x20000
PENDING = AP+0x190


def check(k):
    symbols, _ = kc.inspect(k)
    for pc, name in (
        (0xAE66404, 'set_block'), (0x934B75C, 'setPowerAssertion'),
        (0xAEA0BEC, 'startThreadWithAction'), (0xAEA132C, 'performActions_gated'),
        (0xAE78234, 'set_api_power_state_gated'), (0xAE78304, 'set_api_power_state_gated'),
        (0xC5474B0, 'checkForWork'), (0xC544014, 'signalWorkAvailable'),
        (0xC546EC4, 'normalInterruptOccurred')):
        assert name in symbols[pc]
    assert k.startswith(b'iomfb_api_pstate_sched\0', 0x76A29FA-kc.BASE)
    kc.stub(k, 0x9B401DC, 0xAE66404)
    kc.stub(k, 0xAE8EBF4, 0xAEA0BEC)
    kc.stub(k, 0xAE8E5E4, 0xC46AF40)
    for table, off, target, tag in (
        (0x827C898, 0xA60, 0x9B34E08, 0x769E),
        (0x7F3BCD8, 0x1E8, 0xC548624, 0xF9FF),
        (0x8632908, 0, 0xAEA1698, 0x3658),
        (0x8632648, 0x68, 0xAE9E3F0, 0x5109),
        (0x7F3CB88, 0x1F8, 0xC546F88, 0xA28C),
        (0x7F3CB88, 0x200, 0xC546EC4, 0xF125),
        (0x7F3B760, 0x190, 0xC544014, 0xEDEB),
        (0x7F3B760, 0x140, 0xC5445E8, 0x6E95),
        (0x7F3B760, 0x1C8, 0xC543A54, 0xFA0A),
        (0x7F3CB88, 0x140, 0xC5474B0, 0x234E),
        (0x7F3BCD8, 0x200, 0xC5483F0, 0x6DB9),
        (0x7F3BCD8, 0x208, 0xC5483B8, 0xF36C)):
        kc.pointer(k, table+off, target, tag)
    kc.verify(k, {
        0x9B26E80: 'add x0, x0, #0x9fa', 0x9B26E94: 'str x0, [x19, #0x178]',
        0xAEA1148: 'add x16, x16, #0x228', 0xAEA1164: 'bl #0xae9e57c',
        0xAEA1168: 'str x0, [x24, #0x30]', 0xAEA1178: 'bl #0xae93ed0',
        0xAE6A280: 'str w8, [x21, #0x190]', 0xAE6A2D0: 'bl #0xae87b20',
        0xAE6A304: 'bl #0xae8ebf4', 0xAE6A308: 'mov w0, #0',
        0xAEA0AF8: 'blraa x8, x16', 0xC546EE8: 'str w8, [x0, #0x54]',
        0xC54405C: 'strb w8, [x19, #0x38]!', 0xC543ACC: 'strb wzr, [x19, #0x38]',
        0xC543B10: 'blraa x8, x16', 0xC547594: 'blraa x20, x17',
        0xC54772C: 'str w22, [x19, #0x58]', 0xAEA1428: 'blraa x9, x17',
        0xAE78280: 'bl #0xae8ed04', 0xAE783C0: 'bl #0xae8e5e4',
        0x9B34E58: 'b.ne #0x9b34e88', 0x9B34EAC: 'bl #0x9b401dc',
        0xAE66504: 'cbz w0, #0xae66580', 0xAE66548: 'ldr x0, [x20, #0x148]',
        0xAE66574: 'bl #0xae8ed04', 0xAE78258: 'ldr x21, [x0, #0x148]',
        0xAE7DD90: 'blraa x8, x16', 0xAE8694C: 'bl #0xae7fccc',
        0x934B7CC: 'blraa x10, x17', 0xC548714: 'blraa x8, x17',
        0xAE78478: 'bl #0xae7dd04', 0xAE7857C: 'bl #0xae87b20',
        0xAE87A14: 'blraa x8, x16', 0xAE87A40: 'bl #0xae8e564',
        0x934B218: 'b.eq #0x934b36c', 0x934B140: 'blraa x8, x16',
        0x934B1D4: 'blraa x9, x17',
    })


class AtTransport(Exception):
    pass


class QueueHost(Host):
    def __init__(self, k):
        super().__init__(k)
        self.transition(1, 'pre')
        self.transition(1, 'post')
        for page in (0xC544, 0xC546, 0xC547, 0xC543, 0xAE9E, 0x934D, 0xC470, 0xAE78,
                     0xC46A, 0x934A, 0xAEA0, 0xAEA1):
            p = page << 12
            self.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            self.cpu.mem_write(p, k[p-kc.BASE:p-kc.BASE+4096])
        self.cpu.mem_map(SCHED, 0xC000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        for a, t in (
            (EVENT+0x40, ZERO), (EVENT+0x60, ZERO), (EVENT+0x30, LOOP),
            (LOOP+0x30, THREAD), (LOOP+0x18, EVENT), (EVENT+0x18, BRIDGE),
            (EVENT+0x20, 0xAE9E18C), (BRIDGE+0x10, SOURCE), (SOURCE+0x50, 0xAEA1228),
            (SOURCE+0x18, SCHED), (AP+0x178, SCHED), (AP+0x148, GATE),
            (PM+0x80, AP+0xCD00), (EXPERT+0x228, AP+0xCE00),
            (SCHED+0xB030, SOURCE), (SCHED+0xB040, SCHED+0xB038), (EXPERT+0x240, ARRAY)):
            self.put(a, t)
        self.touched = set()
        self.cpu.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, self.watch,
                          begin=AP+0x148, end=AP+0x193)
        self.put(AP+0x380, 1, 'I')
        self.put(EXPERT+0x250, 4, 'I')
        self.put(EXPERT+0x258, 1)
        self.put(EXPERT+0x280, 1, 'B')

    def watch(self, cpu, access, addr, size, data, user):
        for a in (AP+0x148, PENDING):
            if addr <= a < addr+size:
                self.touched.add(a)

    def go(self, start, end, **regs):
        # Extend the existing model immediately before the supplied PM return.
        if start == 0xAE86950:
            raise AtTransport
        if start == 0xAE87A18:
            saved = self.cpu.context_save()
            self.vote()
            self.cpu.context_restore(saved)
        super().go(start, end, **regs)
        if start == 0xAE87A18:
            # Diagnostic callback(s) return. Arrive at PM unlock on each pass.
            super().go(0xAE87AC4, 0xAE87B18 if self.get(COUNT, 'I') == 1 else 0xAE87A40)
            if self.get(COUNT, 'I') == 1:
                super().go(0xAE87B1C, 0xAE87A40)
            assert self.reg(19) == PM and self.reg(0) == self.get(PM+0x80)

    def vote(self):
        # Already powered, no change in progress. Model a successful OSArray
        # insertion and execute getCount and the actual no-change branch.
        assert not self.get(EXPERT+0x319, 'B')
        self.put(META, 1, 'B')
        self.put(META+1, 1, 'B')
        self.go(0x934DAF0, 0x934DB0C, x0=1, x19=EXPERT, x20=META+1, x23=META)
        self.go(0x934DB10, 0x934DB80)
        self.put(ARRAY+0x14, 1+self.get(COUNT, 'I'), 'I')
        self.go(0xC4706AC, 0xC4706B4, x0=ARRAY)
        self.go(0x934DC34, 0x934DC78)
        self.go(0x934DCA0, 0x934DCB0, sp=SP-0x1900)
        self.go(0x934B0F0, 0x934B188, x0=EXPERT, x1=SP-0x1900+12, sp=SP-0x1A00)
        self.go(0x934B1E8, 0x934B418)
        assert self.reg(19) == self.reg(20) == 4 and not self.reg(23)
        self.go(0x934B190, 0x934B198, x19=EXPERT)

    def enqueue(self):
        self.go(0xAE6A25C, 0xAE6A288, x21=AP, x20=0, x19=0, sp=SP)
        self.go(0xAE6A2BC, 0xAE6A2D0)
        assert self.power('queued', 1) and self.get(COUNT, 'I') == 1
        self.go(0xAE6A2D4, 0xAE6A304)
        assert self.reg(0) == SCHED+16 and self.reg(1) & 0xFFFFFFFF == 0xAE78234
        self.go(0xAEA0BEC, 0xAEA0C08)
        self.go(0xAEA09D8, 0xAEA0A1C)
        self.go(0xAEA0A20, 0xAEA0A30, x0=JOB)
        self.go(0xAEA0A34, 0xAEA0A68, x0=1)
        self.go(0xAEA0A84, 0xAEA0A90)
        saved = self.cpu.context_save()
        self.go(0xAEA1698, 0xAEA15C4)
        self.go(0xAEA15C8, 0xAEA1638)
        assert self.get(SCHED+0xB038) == JOB and self.get(SCHED+0xB048, 'I') == 1
        self.cpu.context_restore(saved)
        self.go(0xAEA0A94, 0xAEA0AE0, x0=0)
        assert self.reg(0) == SOURCE and self.get(JOB+0x11, 'B')
        # Supply initialized event source and normal, non-filtered interrupt.
        self.go(0xC546EC4, 0xC546F58, x0=EVENT)
        assert self.reg(0) == LOOP
        self.go(0xC544058, 0xC544068, x19=LOOP)
        assert self.reg(1) == THREAD and self.reg(0) == LOOP+0x38
        self.go(0xAE6A308, 0xAE6A30C)
        assert not self.reg(0) and self.get(PENDING, 'I') == 1

    def dispatch(self):
        self.touched.clear()
        self.go(0xC544620, 0xC544628, x19=LOOP)
        self.go(0xC543ACC, 0xC543AD4)
        self.go(0xC543AE0, 0xC543AF8)
        self.go(0xC5474B0, 0xC547594, x0=self.reg(20), sp=SP-0x4000)
        assert (self.reg(20), self.reg(2)) == (0xAE9E18C, 1)
        self.go(0xAE9E18C, 0xAE9E1A0)
        assert (self.reg(16), self.reg(0)) == (0xAEA1228, SCHED)
        self.go(0xAEA1228, 0xAEA1364)
        self.go(0xAEA1368, 0xAEA13B8)
        self.go(0xAEA13BC, 0xAEA1428)
        assert self.reg(9) & 0xFFFFFFFF == 0xAE78234
        assert [self.reg(i) for i in range(4)] == [AP, 0, 0, 0]
        self.go(0xAE78234, 0xAE78280)
        assert self.reg(0) == GATE and self.reg(1) & 0xFFFFFFFF == 0xAE78304
        self.go(0xAE78304, 0xAE783C0, x0=AP)
        self.go(0xC46AF40, 0xC46AF4C)
        assert self.reg(0) == 1
        self.go(0xAE783C4, 0xAE78404)
        self.go(0xAE7842C, 0xAE78438)
        self.go(0xAE78458, 0xAE78478)
        assert [self.reg(i) for i in (0, 1, 2, 5)] == [AP, 0, 0, 0]
        self.go(0xAE7DD04, 0xAE7DD64)
        self.go(0xAE7DD74, 0xAE7DD90)
        assert self.reg(1) == int.from_bytes(b'A535', 'big')
        assert self.cpu.mem_read(self.reg(2), 13) == bytes(13)
        assert self.touched == {AP+0x148, PENDING}

    def controls(self):
        # Two independent reasons for an Expert wait. Stop at sleep and
        # separately execute the corresponding wake argument preparation.
        self.put(EXPERT+0x258, 0)
        self.go(0x934DB10, 0x934DB38, x19=EXPERT, x20=META+1)
        assert self.get(EXPERT+0x281, 'B') and (self.reg(0), self.reg(1)) == (EXPERT, 1)
        self.go(0x934DB3C, 0x934DB40)
        self.go(0x934DB58, 0x934DB64)
        assert self.reg(1) == EXPERT+0x281
        self.go(0x934ACEC, 0x934ACF4, x19=EXPERT)
        self.go(0x934AD10, 0x934AD1C)
        assert not self.get(EXPERT+0x281, 'B') and self.reg(1) == EXPERT+0x281
        self.put(EXPERT+0x258, 1)
        self.put(EXPERT+0x319, 1, 'B')
        self.go(0x934B10C, 0x934B118, x0=EXPERT, x19=EXPERT)
        self.go(0x934B134, 0x934B140)
        assert self.reg(1) == EXPERT+0x319
        self.go(0x934B190, 0x934B198)
        self.go(0x934B1C4, 0x934B1D4)
        assert not self.get(EXPERT+0x319, 'B') and self.reg(1) == EXPERT+0x319


def trial(k, dispatch):
    m = QueueHost(k)
    m.enqueue()
    if dispatch:
        m.dispatch()
    assert PENDING in m.touched
    m.touched.clear()
    # Host-only attachment descriptor. No actual attachment or data read.
    buf = bytearray(288)
    struct.pack_into('<I', buf, 0, 1)
    struct.pack_into('<IQ', buf, 268, 32768, AP+0x19000)
    try:
        m.request('write', bytes(buf))
    except AtTransport:
        pass
    else:
        raise AssertionError('Expected to stop at the outbound A491 boundary')
    assert not m.touched
    assert m.trace == [('queued', 'acquire', 1), ('map', 'acquire', 2),
                       ('link', 'acquire', 3), ('rpc', 'A491', 47)]
    assert m.get(EVENT+0x54, 'I') == 1 and not m.get(EVENT+0x58, 'I')
    assert m.get(LOOP+0x38, 'B') == m.get(PENDING, 'I') == 1-int(dispatch)
    m.controls()
    return dict(pending=m.get(PENDING, 'I'), counts=[v[2] for v in m.trace[:-1]],
                reached='A491')


def audit():
    k = kc.boot_image()
    check(k)
    return dict(queued=trial(k, False), taken_before_A535=trial(k, True),
                other_wait_sites=2, live_receipt=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
