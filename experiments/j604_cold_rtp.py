"""J604, macOS 26D5036l. Which ADCLLoadAll value can survive cold handoff?

Only simulate the property manager, queue and boolean conversion on synthetic
objects. No IOKit connection, IPC, system setting, or display operation.
"""
import json
import struct
import sys

import unicorn as uc

import bcal_hibernate_static as kernel
from bcal_boot_order_static import DISPLAY, MAIN, cfg, mandatory, slot, verify
from bcal_handoff_static import check as handoff
from j604_bcal_gate import D, P, Lab, image

KEY, BOOL, RELAY = 301, 0x89db90, 0x878718
MGR, BUCKETS, ITEM, SENDER, QUEUE, NODE = [D+0x40000+4096*i for i in range(6)]
LINK, STACK = 0xb33384, D+0x74000


def inspect_dcp(d):
    handoff(d)
    assert d[LINK] == 0
    assert d.startswith(b'ADCLLoadAll\0', struct.unpack_from('<I', d, 0x870510+KEY*8)[0])
    for row in ((MAIN, 0x38, 0x31ed78, 0x24bf), (MAIN, 0xa30, 0x2606a4, 0xb85b),
                (BOOL, 0x10, 0x1a354c, 0x996), (BOOL, 0x18, 0x1a3514, 0xf272),
                (RELAY, 0x18, 0x1ddb44, 0x5498), (RELAY, 0x20, 0x1dd6d4, 0xb7f8),
                (DISPLAY, 0x370, 0x2975f8, 0xbf62)):
        slot(d, *row)
    verify(d, {
        0x28e86c: 'adrp x16, #0x878000', 0x28e870: 'add x16, x16, #0x708',
        0x28e874: 'add x16, x16, #0x10', 0x28e884: 'str x16, [x20]',
        0x28e8a8: 'str x20, [x19, #0x6560]', 0x28e8ec: 'str x0, [x20, #0x28]',
        0x28e908: 'str wzr, [x21, #8]', 0x28e90c: 'str x20, [x21, #0x28]',
        0x283658: 'ldr x20, [x19, #0x6330]', 0x28365c: 'ldr x8, [x19, #0x6560]',
        0x283664: 'str x8, [x20, #0x1e20]', 0x28367c: 'ldr x8, [x20, #0x1e20]',
        0x283680: 'stp x0, x8, [x21, #8]', 0x2836a4: 'str x21, [x20, #0x1e28]',
        0x2836b8: 'str x0, [x21]', 0x320194: 'mov x17, #0xa30',
        0x3201a4: 'blraa x8, x16', 0x2606a4: 'ldr x0, [x0, #0x1e28]',
        0x3201a8: 'mov x20, x0', 0x3201f0: 'stp x20, x8, [sp, #0x40]',
        0x3242b4: 'bl #0x26657c', 0x2667ac: 'ldr x21, [x19, #0x1e28]',
        0x267050: 'mov w1, #0x12d', 0x267054: 'mov w2, #1', 0x267058: 'bl #0x1a31b0',
        0x1a3208: 'adrp x16, #0x89d000', 0x1a320c: 'add x16, x16, #0xb80',
        0x1a3210: 'add x16, x16, #0x10', 0x1a3228: 'strb w23, [x0, #0x40]',
        0x1a3294: 'b #0x1dd2e8', 0x1dd398: 'str x20, [x19, #0x28]',
        0x1dd3a8: 'ldr x8, [x16, #0x18]!', 0x1dd3b8: 'blraa x8, x16',
        0x3248b0: 'ldr x20, [sp, #0x40]', 0x324908: 'ldr x20, [sp, #0x40]',
        0x324940: 'mov w2, wzr', 0x324944: 'mov w1, #0x12d', 0x324948: 'bl #0x1a3664',
        0x1a36e4: 'ldr x8, [x16, #0x10]!', 0x1a354c: 'mov w0, wzr',
        0x1a36f0: 'cbz w0, #0x1a3744', 0x1a3760: 'b #0x1a3764',
        0x1a37ec: 'bl #0x1a38a8', 0x1a38d4: 'strb w22, [x1, #0x40]',
        0x1a386c: 'ldr x8, [x16, #0x18]!', 0x1a3874: 'blraa x8, x16',
        0x1a3540: 'ldr x4, [x16, #0x18]!', 0x1a3548: 'braa x4, x16',
        0x1ddbd4: 'ldr x4, [x16, #0x20]!', 0x1ddbf8: 'braa x4, x16',
        0x1dd748: 'str w19, [x8, #4]', 0x2999c0: 'strb w9, [x8, #0x384]',
        0x29a1e0: 'mov x17, #0x370', 0x29a1f0: 'blraa x8, x16',
        0x29766c: 'ldr x8, [x16, #0x18]!', 0x297674: 'blraa x8, x16',
        0x1ddc1c: 'bl #0x1a2724',
    })
    mandatory(cfg(d, 0x283144, 0x2842f8), 0x283144, 0x283918, 0x283664, 0x2836a4, 0x2836b8)
    mandatory(cfg(d, 0x26657c, 0x267e14), 0x26657c, 0x267e0c,
              0x2667ac, 0x267040, 0x267050, 0x267054, 0x267058)
    mandatory(cfg(d, 0x31ed78, 0x3268a0), 0x31ed78, 0x326840,
              0x3201a4, 0x3201f0, 0x3242b4, 0x32493c, 0x324940, 0x324948)
    mandatory(cfg(d, 0x29998c, 0x29a588), 0x29998c, 0x29a214,
              0x2999c0, 0x299fe0, 0x29a1f0)


def inspect_host():
    h = kernel.boot_image()
    syms, _ = kernel.inspect(h)
    for pc, label in ((0x9b22218, 'D300_callback'), (0x8279af0, 'PropRelay'),
                      (0x9b23140, 'PropRelay7publish'), (0xae9a754, 'getRuntimePropertyType'),
                      (0xae9ada8, 'getRuntimePropertyName'), (0xc472398, 'OSBoolean11withBoolean')):
        assert label in syms[pc]
    kernel.pointer(h, 0x8279af0+16+24, 0x9b23140, 0x5498)
    for a, target in ((0x9b403ec, 0xae9a754), (0x9b403dc, 0xae9ada8), (0x9b405cc, 0xc472398)):
        kernel.stub(h, a, target)
    kernel.verify(h, {
        0x9b22230: 'cmp w3, #0x10', 0x9b222a4: 'ldrh w1, [x2]',
        0x9b222a8: 'ldr w8, [x2, #4]', 0x9b222ac: 'ldr x3, [x2, #8]',
        0x9b222c0: 'ldr x9, [x16, #0x18]!', 0x9b222c4: 'mov x2, x8',
        0x9b222cc: 'blraa x9, x16', 0x9b23168: 'mov x21, x2', 0x9b2316c: 'mov x22, x1',
        0x9b23188: 'bl #0x9b403ec', 0x9b2318c: 'cbz w0, #0x9b23254',
        0xae9a7a4: 'mov w8, #0', 0xae9a7bc: 'ldrsw x16, [x17, x16, lsl #2]',
        0xae9a7c0: 'adr x17, #0xae9a7c0', 0xae9a7d8: 'mov x0, x8',
        0x9b23254: 'cmp w21, #0', 0x9b23258: 'cset w0, ne',
        0x9b2325c: 'bl #0x9b405cc', 0x9b2326c: 'bl #0x9b403dc',
        0xae9aed8: 'b #0xae9ad80', 0xae9ad8c: 'adrp x8, #0x8631000',
        0xae9ad90: 'add x8, x8, #0xf8', 0xae9ad94: 'ldr x0, [x8, w0, uxtw #3]',
        0x9b23298: 'add x8, x16, #0x288', 0x9b232a4: 'mov x2, x23',
        0x9b232b0: 'blraa x9, x17',
    })
    assert 0xae9a7c0+struct.unpack_from('<i', h, 0xae9a7f8+4*KEY-kernel.BASE)[0] == 0xae9a7d4
    kernel.pointer(h, 0x86310f8+8*KEY, 0x7b18830)
    assert h.startswith(b'ADCLLoadAll\0', 0x7b18830-kernel.BASE)
    return h


class Trace(Lab):
    """Short disjoint fragments. Allocation, external calls and locks are boundaries."""
    def __init__(self, d, host):
        super().__init__(d, (0x267000, 0x1a3000, 0x1dd000, 0x324000, 0x297000,
                             0x283000, 0x28e000, 0x299000, 0x260000, 0x320000))
        self.cpu.mem_map(LINK & ~4095, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        for p in (0x9b22000, 0x9b23000, 0xae9a000):
            self.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            self.cpu.mem_write(p, host[p-kernel.BASE:p-kernel.BASE+4096])
        self.put(D+0x6330, P)
        self.go(0x28e8a8, 0x28e8ac, x19=D, x20=SENDER)
        self.go(0x28e8b4, 0x28e8cc, x0=QUEUE)
        self.go(0x28e8ec, 0x28e8f0)
        self.go(0x28e8fc, 0x28e910, x21=QUEUE)
        self.go(0x283658, 0x283668, x19=D)
        self.go(0x283670, 0x283684, x0=MGR)
        self.go(0x2836a4, 0x2836a8)
        self.go(0x2836b8, 0x2836bc, x0=BUCKETS)
        assert self.get(MGR+16) == SENDER and self.get(QUEUE+0x28) == SENDER
        assert self.get(P+0x1e28) == MGR and self.get(QUEUE+0x18) == QUEUE+16

    def register(self):
        self.go(0x2667ac, 0x2667b0, x19=P)
        self.go(0x267040, 0x267058)
        assert (self.reg(0), self.reg(1), self.reg(2), self.reg(3)) == (MGR, KEY, 1, 0)
        self.go(0x1a31d0, 0x1a31ec)
        self.go(0x1a31f4, 0x1a3234, x0=ITEM)
        self.go(0x1dd340, 0x1dd39c, x19=ITEM, x20=MGR)
        assert self.get(BUCKETS+8*(KEY % 63)) == ITEM
        assert self.get(ITEM+0x40, 'B') == 1 and not self.get(ITEM+0x48)
        self.enqueue(first=True)

    def off(self):
        self.go(0x2606a4, 0x2606a8, x0=P)
        self.go(0x3201a8, 0x3201ac)
        self.go(0x3201f0, 0x3201f4, sp=STACK)
        for branch in (0x3248b0, 0x324908):
            self.go(branch, branch+4, x20=0)
            assert self.reg(20) == MGR
        self.go(0x32493c, 0x324948)
        self.go(0x1a367c, 0x1a36d0)
        assert self.reg(22) == ITEM and self.reg(20) == 0
        self.go(0x1a3748, 0x1a3750)
        self.go(0x1a378c, 0x1a3790)
        self.go(0x1a37d4, 0x1a37e4, x19=ITEM)
        self.go(0x1a38c0, 0x1a390c)
        assert not self.reg(20) and self.reg(21) == 1 and self.get(ITEM+0x40, 'B') == 0
        self.go(0x1a390c, 0x1a3930)
        assert not self.reg(21)
        self.enqueue(first=False)

    def enqueue(self, first):
        self.go(0x1a3514, 0x1a3534, x0=ITEM, x1=0)
        assert self.reg(0) == SENDER and self.reg(1) == KEY and self.reg(2) == int(first)
        self.go(0x1ddb5c, 0x1ddbbc)
        self.go(0x1ddbc0, 0x1ddbcc)
        self.go(0x1ddbd8, 0x1ddbdc)
        self.go(0x1dd6e8, 0x1dd6f8)
        self.go(0x1dd6fc, 0x1dd718 if first else 0x1dd748)
        if first:
            self.go(0x1dd724, 0x1dd74c, x0=NODE)
        else:
            assert self.reg(8) == NODE
            self.go(0x1dd748, 0x1dd74c)
        assert self.get(QUEUE+16) == NODE and not self.get(NODE+0x20)
        assert self.get(NODE, 'H') == KEY and self.get(NODE+4, 'I') == int(first)

    def drain(self):
        self.go(0x2999b0, 0x2999c4, x0=D)
        assert self.get(LINK, 'B') == 1
        self.go(0x2975f8, 0x297624, x0=D, sp=STACK)
        self.go(0x297628, 0x297660)
        assert self.reg(1) == KEY and self.reg(0) == SENDER
        assert not self.get(QUEUE+16) and self.get(QUEUE+0x18) == QUEUE+16
        # Link available, no competing deferred work. Stop before interprocessor I/O.
        self.go(0x1ddb5c, 0x1ddc1c, sp=STACK)
        assert self.reg(0).to_bytes(4, 'big') == b'D300' and self.reg(2) == 16
        assert self.get(STACK, 'I') == KEY and not self.get(STACK+8)
        self.go(0x9b222a4, 0x9b222b0, x2=STACK)
        self.go(0x9b222c4, 0x9b222c8)
        self.go(0x9b23164, 0x9b23170)
        assert self.reg(22) == KEY
        self.go(0xae9a764, 0xae9a7dc, x0=KEY)
        assert self.reg(0) == 0
        self.go(0x9b23254, 0x9b2325c)
        return bool(self.reg(0))


def audit():
    d = image()
    inspect_dcp(d)
    h = inspect_host()
    values = []
    for normal in (False, True):
        t = Trace(d, h)
        t.register()
        if normal:
            t.off()
        values.append(t.drain())
    assert values == [True, False]
    return dict(property='ADCLLoadAll', initial_only_control=values[0],
                did_boot_with_no_later_override=values[1], queued_entries_for_301=1,
                measured_during_boot=None, live_messages=0)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
