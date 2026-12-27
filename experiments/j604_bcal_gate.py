"""J604 26D5036l: compare the two DCP command-gate paths in one display epoch.

Check the staged image only. Exercise selected arithmetic, object loads, lock
and release fragments on synthetic local objects. Stop before the gated work,
scheduler, or any interprocessor call. No live device or calibration data.
"""
import hashlib
import json
import struct

import unicorn as uc
import unicorn.arm64_const as arm

from bcal_boot_order_static import (
    DCP_PARTS, DIGEST, DISPLAY, cfg, dcp_file, mandatory, slot, verify,
)
from bcal_lifetimes_static import startup
from bcal_manager_slots_static import records, local_input


def image():
    raw = dcp_file('*/boot/*/usr/standalone/firmware/FUD/DCP.img4')
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    return raw[4096:]


def check_display(d):
    startup(d)
    records(d)
    local_input(d)
    # Display D owns command gate G and main pipeline P. P retains the
    # back-reference to D. On attach, G+0x10 points to the work loop W.
    verify(d, {
        0x28e684: 'mov x19, x0', 0x28e688: 'bl #0x1ed400',
        0x1ed428: 'mov x19, x0', 0x1ed644: 'mov x0, x19',
        0x1ed650: 'bl #0x27d7c0', 0x1ed654: 'ldr x8, [x19, #0x2770]',
        0x1ed658: 'str x0, [x19, #0x2768]', 0x1ed65c: 'cbz x8, #0x1ed668',
        0x1ed660: 'mov x1, x0', 0x1ed664: 'b #0x1ed690',
        0x27d7d0: 'mov x19, x0', 0x27d814: 'mov x1, x19',
        0x27d81c: 'bl #0x1d35c4', 0x1d35e0: 'mov x20, x0',
        0x1d35f4: 'mov x21, x1', 0x1d3614: 'str x21, [x20, #0x18]',
        0x1ed67c: 'bl #0x27d68c', 0x1ed680: 'str x0, [x19, #0x2770]',
        0x1ed688: 'ldr x1, [x19, #0x2768]', 0x1ed68c: 'mov x8, x0',
        0x1ed690: 'mov x0, x8', 0x1ed694: 'bl #0x27d57c',
        0x27d590: 'str x0, [x1, #0x10]', 0x27d700: 'bl #0x27d26c',
        0x27d2a8: 'mov x19, x0', 0x27d2c8: 'add x20, x19, #0x20',
        0x27d2e0: 'bl #0x329a0', 0x27d2ec: 'str x20, [x19, #0x10]',
        0x28ed5c: 'mov x1, x19', 0x33367c: 'bl #0x273510',
        0x273530: 'str x1, [x0, #0x90]',
        0x3242b0: 'mov x0, x19', 0x3242b4: 'bl #0x26657c',
        0x26659c: 'mov x19, x0', 0x2665ac: 'ldr x8, [x19, #0x90]',
        0x2665b0: 'str x0, [x19, #0x1e18]', 0x2665b8: 'ldr x8, [x8, #0x2768]',
        0x2665bc: 'str x8, [x0, #0x11f0]', 0x2665c0: 'bl #0x27d504',
        0x2665cc: 'str x0, [x20, #0x11e8]', 0x1ed1f8: 'str xzr, [x19, #0x2768]',
    })
    # Only immediate unsigned STR Xn, [Xm,#0x2768], not arbitrary aliases.
    stores = [lo+4*i for lo, hi in DCP_PARTS
              for i,(w,) in enumerate(struct.iter_unpack('<I', d[lo:hi]))
              if w & 0xfffffc00 == 0xf9000000 | ((0x2768//8) << 10)]
    assert stores == [0x1ed1f8, 0x1ed658], stores


def check_dispatch(d):
    slot(d, DISPLAY, 0x3d0, 0x2972cc, 0x2c95)
    slot(d, DISPLAY, 0x818, 0x28f218, 0x2a95)
    # Both wrappers index the same display table and use the same adjustment.
    verify(d, {
        0x1f1cd4: 'adrp x16, #0x1f5000', 0x1f1cd8: 'add x16, x16, #0xb58',
        0x1f1d44: 'adrp x16, #0x1f2000', 0x1f1d48: 'add x16, x16, #0x6a8',
        0x1f272c: 'ldr w8, [x0, #0x38]', 0x1f2730: 'adrp x10, #0xb33000',
        0x1f2734: 'add x10, x10, #0x50', 0x1f2738: 'add x9, x8, x8, lsl #1',
        0x1f273c: 'lsl x9, x9, #4', 0x1f2740: 'ldr x9, [x10, x9]',
        0x1f276c: 'sub x0, x9, #0x10', 0x1f2770: 'bl #0x1edd0c',
        0x1f5bbc: 'mov x22, x0', 0x1f5c98: 'ldr w8, [x22, #0x38]',
        0x1f5c9c: 'adrp x10, #0xb33000', 0x1f5ca0: 'add x10, x10, #0x50',
        0x1f5ca4: 'add x9, x8, x8, lsl #1', 0x1f5ca8: 'lsl x9, x9, #4',
        0x1f5cac: 'ldr x0, [x10, x9]', 0x1f5cb8: 'ldr x16, [x0, #-0x10]!',
        0x1f5ce8: 'mov x17, #0x3d0', 0x1f5d10: 'blraa x11, x16',
        0x2972f8: 'mov x26, x0', 0x29733c: 'ldr x0, [x26, #0x6330]',
        0x29736c: 'bl #0x2754b0', 0x2754bc: 'ldr x0, [x0, #0x1e18]',
        0x27551c: 'adrp x16, #0x1dc000', 0x275520: 'add x16, x16, #0xdf4',
        0x275548: 'stp x0, x6, [sp, #0x28]', 0x27554c: 'add x6, sp, #8',
        0x275550: 'mov w2, #1', 0x275554: 'stp x16, x15, [sp, #0x18]',
        0x275568: 'bl #0x1dca04', 0x1dca3c: 'mov x21, x6',
        0x1dca68: 'str x21, [sp, #8]', 0x1dcc34: 'ldr x23, [sp, #8]',
        0x1dcc3c: 'mov x0, x23', 0x1dcdf8: 'ldp x10, x1, [x0, #0x20]',
        0x1dce0c: 'ldr x5, [x10, #0x11f0]',
        0x1edd38: 'mov x25, x0', 0x1edd60: 'ldr x8, [x25, #0x2768]',
        0x1eddd4: 'bl #0x1ece4c', 0x1ece74: 'mov x20, x0',
        0x1ecf04: 'mov x0, x20', 0x1ecf0c: 'mov x17, #0x818',
        0x1ecf20: 'movk x16, #0x2a95, lsl #48', 0x1ecf24: 'blraa x8, x16',
    })
    mandatory(cfg(d,0x1ece4c,0x1ecf58), 0x1ece4c,0x1ecf54, 0x1ecf24)


def check_lock(d):
    verify(d, {
        0x2d7898: 'ldp x8, x20, [x5, #0x10]', 0x2d78a0: 'ldr x21, [x8, #0x10]',
        0x2d78b4: 'ldr x9, [x19, #8]!', 0x2d78cc: 'casa x11, x10, [x19]',
        0x2d7904: 'str w8, [x21, #0x10]', 0x2d7918: 'str w8, [x21, #0x10]',
        0x2d7934: 'casl x10, x8, [x19]', 0x2d7944: 'bl #0x38c514',
        0x2d7950: 'bl #0x38c6b8',
        0x1edd6c: 'ldp x9, x22, [x8, #0x10]', 0x1edd78: 'ldr x25, [x9, #0x10]',
        0x1edd84: 'ldr x9, [x20, #8]!', 0x1edd98: 'casa x11, x10, [x20]',
        0x1eddd0: 'str w8, [x25, #0x10]', 0x1edde4: 'str w8, [x25, #0x10]',
        0x1ede00: 'casl x10, x8, [x20]', 0x1ede30: 'bl #0x38c6b8',
        0x1ede3c: 'bl #0x38c514',
    })
    for begin, end, lock, inc, call, dec, release in [
        (0x1edd60,0x1ede44,0x1edd98,0x1eddd0,0x1eddd4,0x1edde4,0x1ede28),
        (0x2d7898,0x2d7958,0x2d78cc,0x2d7904,0x2d7908,0x2d7918,0x2d7880),
    ]:
        graph = cfg(d,min(begin,release),end)
        mandatory(graph, begin, release, lock, inc, call, dec)


# Only plain data, local constants and code slices are mapped. The register
# values below never designate a live process, endpoint or hardware device.
D, P, M, G, W = 0x1000000, 0x1010000, 0x1030000, 0x1032000, 0x1033000
L = W+0x20
THREAD = 0x8a8088
T1, T2 = 0x2000000, 0x2010000
POWER, BLOCK = 'power', 'block'


class Lab:
    def __init__(self, d, extra=()):
        cpu = self.cpu = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        cpu.ctl_set_cpu_model(arm.UC_CPU_ARM64_MAX)
        for p in sorted({0x1f1000,0x1ed000,0x2d7000,0x266000,0x1dc000,
                         0x27d000,0x273000,0x1d3000, *extra}):
            cpu.mem_map(p,4096,uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            cpu.mem_write(p,d[p:p+4096])
        cpu.mem_map(THREAD & ~4095,4096,uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        cpu.mem_map(D,0x80000,uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        # Supply successful allocations, then execute the actual binding stores.
        self.go(0x1ed658,0x1ed65c,x19=D,x0=G)
        self.go(0x1d3614,0x1d3618,x20=G,x21=D)
        self.go(0x27d590,0x27d594,x1=G,x0=W)
        self.go(0x27d2c8,0x27d2cc,x19=W)
        self.go(0x27d2ec,0x27d2f0)
        self.go(0x273530,0x273534,x0=P,x1=D)
        self.go(0x2665ac,0x2665c0,x19=P,x0=M)
        assert self.get(P+0x1e18) == M and self.get(M+0x11f0) == self.get(D+0x2768) == G
        assert self.get(G+0x10) == W and self.get(W+0x10) == L

    def go(self, start, end, **regs):
        for name, val in regs.items():
            self.cpu.reg_write(getattr(arm,'UC_ARM64_REG_'+name.upper()),val)
        self.cpu.ctl_flush_tb()
        self.cpu.emu_start(start,end,count=300)
        pc = self.cpu.reg_read(arm.UC_ARM64_REG_PC)
        assert pc == end, (hex(start),hex(pc),hex(end))

    def reg(self, n):
        return self.cpu.reg_read(arm.UC_ARM64_REG_X0+n)

    def put(self, p, val, fmt='Q'):
        self.cpu.mem_write(p,struct.pack('<'+fmt,val))

    def get(self, p, fmt='Q'):
        return struct.unpack('<'+fmt,self.cpu.mem_read(p,struct.calcsize(fmt)))[0]

    def state(self):
        return self.get(L+8),self.get(L+0x10,'I')

    def enter(self, which, thread, blocked=False):
        self.put(THREAD, thread)
        if which == POWER:
            self.go(0x1edd60,0x1ede30 if blocked else 0x1eddd4,sp=D+0x71000,x25=D)
            assert self.reg(20) == L+8 and self.reg(25) == L
        else:
            # Closure +0x20 contains M. Stop before the indirect method call.
            closure = D+0x35000
            self.put(closure+0x20,M)
            self.go(0x1dcdf4,0x1dce10,x0=closure,x1=D+0x36000)
            assert self.reg(5) == G
            self.go(0x2d7898,0x2d7950 if blocked else 0x2d7908,sp=D+0x75000)
            assert self.reg(19) == L+8 and self.reg(21) == L
        assert self.reg(0) == (L+8 if blocked else D)
        return self.cpu.context_save()

    def leave(self, which, thread, saved):
        self.cpu.context_restore(saved)
        self.put(THREAD, thread)
        if which == POWER:
            self.go(0x1eddd8,0x1ede0c)
        else:
            self.go(0x2d790c,0x2d7880)


def compare(d):
    m = Lab(d)
    for tag, stop, handler in [(b'A491',0x1f1cdc,0x1f5b58),(b'A535',0x1f1d4c,0x1f26a8)]:
        m.go(0x1f1648,stop,x0=int.from_bytes(tag,'big'))
        assert m.reg(16) == handler
    for first,second in [(POWER,BLOCK),(BLOCK,POWER)]:
        outer = m.enter(first,T1)
        assert m.state() == (T1,1)
        m.enter(second,T2,blocked=True)
        assert m.state() == (T1,1)
        inner = m.enter(second,T1)
        assert m.state() == (T1,2)
        m.leave(second,T1,inner)
        assert m.state() == (T1,1)
        m.leave(first,T1,outer)
        assert m.state() == (0,0)
        # Fresh acquisition, not an emulation of a scheduler wakeup.
        fresh = m.enter(second,T2)
        assert m.state() == (T2,1)
        m.leave(second,T2,fresh)
        assert m.state() == (0,0)
    # Negative control: the same display gets a new gate with another loop.
    # The manager is deliberately left stale. An identity test must notice.
    g2,w2 = G+0x2000,W+0x2000
    m.put(D+0x2768,g2)
    m.put(g2+0x10,w2)
    m.put(g2+0x18,D)
    m.put(w2+0x10,w2+0x20)
    m.put(THREAD,T1)
    m.go(0x1edd60,0x1eddd4,sp=D+0x71000,x25=D)
    assert m.reg(20) == w2+0x28 and m.state() == (0,0)
    m.enter(BLOCK,T2)
    assert m.state() == (T2,1) and m.get(w2+0x28) == T1
    return {'same_display_and_gate': True, 'orders_tested': 2, 'different_thread': 'contention',
            'same_thread_depth': [1,2,1,0], 'separate_loop_control': 'independent'}


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    d = image()
    check_display(d)
    check_dispatch(d)
    check_lock(d)
    print(json.dumps(compare(d)))
