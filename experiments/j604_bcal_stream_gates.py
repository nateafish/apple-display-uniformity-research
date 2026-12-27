"""J604 26D5036l: compare independent incoming stream workers in local RAM.

Only fresh, ordinary AP calls with available slots. No mailbox, payload, device,
scheduler or actual RPC. Synthetic thread identities and event lists. Stop at
each dispatch boundary. Assignment of the two operations is a test input.
"""
import json
from itertools import permutations

import unicorn as uc
from bcal_hibernate_static import BASE, boot_image, inspect, stub, verify as host_verify
from bcal_boot_order_static import word
from j604_bcal_gate import (
    BLOCK, POWER, D, L, T1, T2, THREAD, Lab, check_dispatch, image, verify,
)
from j604_bcal_gate_waits import BLM, PAGES, pending

LINK, PUBLIC, LOOPS, EVENTS = 0xb2f6e0,0xb2fac0,0xb2fb50,0xb2fd50
HOST, ARGS, FLAG, OUT = [D+i for i in (0x26000,0x27000,0x27100,0x27108)]
WORKERS = [T1,T2,T2+0x10000,T2+0x20000]


def stream(i):
    return LINK+0x218+0x68*i


def loop(i):
    return LOOPS+0x40*(4+i)


class StreamLab(Lab):
    def __init__(self, d, host):
        super().__init__(d,(*PAGES,0x337000,0x1a1000,0x381000,0x86d000,0x19f000,0x1a0000))
        self.cpu.mem_map(0xb2f000,4096,uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        self.cpu.mem_map(0xae80000,4096,uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        self.cpu.mem_write(0xae80000,host[0xae80000-BASE:0xae81000-BASE])
        self.go(0x3376bc,0x3376e4)
        self.go(0x337714,0x33771c)
        for i,t in enumerate(WORKERS):
            self.cpu.mem_map(t,4096,uc.UC_PROT_READ | uc.UC_PROT_WRITE)
            self.put(t+0x10,100+i)
            self.go(0x33771c,0x337740)
            assert self.reg(0) == loop(i)
            self.put(loop(i),t)  # model a successful worker allocation
            self.go(0x337748,0x337790,x21=LINK)
            ev = EVENTS+i*0x38
            assert (self.reg(0),self.reg(1)) == (loop(i),ev)
            self.go(0x32b60,0x32b64,x19=loop(i),x20=ev)
            self.put(loop(i)+0x30,ev)  # only one event in this fixture
            self.go(0x337798,0x3377ac)
            assert self.get(stream(i)+0x50) == ev
        self.put(THREAD,T1)
        self.go(0x3377b4,0x337858)
        self.go(0x337858,0x337860)
        assert self.get(LINK+0x50) == PUBLIC
        for i in range(4):
            assert self.get(stream(i)+0x58) == loop(i)
            assert self.get(stream(i)+0x38) == 100+i
        self.go(0x1a11f4,0x1a1204,x19=LINK)
        assert self.get(LINK+0x70,'I') == 1

    def select(self, host_id, i, fresh):
        for j,value in enumerate([HOST,host_id,FLAG,OUT]):
            self.put(ARGS+8*j,value)
        self.go(0xae8034c,0xae8045c,x0=ARGS)
        ptr = self.get(OUT)
        assert ptr == HOST+0x78+0x68*i and self.get(FLAG,'B') == fresh
        if not fresh:
            return
        # Only the slot, direction and fresh-call bits. No request data.
        self.go(0xae80030,0xae80038,x23=fresh)
        self.go(0xae80054,0xae80060,x19=ptr,x20=HOST,x24=0)
        self.go(0xae806c0,0xae80700)
        meta = self.reg(8)
        self.go(0x1a1b38,0x1a1bdc,x0=LINK,x1=meta,sp=D+0x60000)
        assert self.reg(10) == 1 and self.reg(9) == EVENTS+i*0x38
        assert self.get(stream(i)+0x60,'I') == 1
        assert self.get(EVENTS+i*0x38+1,'B') == 1

    def label(self,i,which):
        # Use only the tag selector. Dummy zero lengths skip cache operations.
        # The first section of the dispatcher, including length checks, is
        # outside this experiment. No synthetic packet is delivered.
        tag,stop,target = ((b'A535',0x1f1d4c,0x1f26a8) if which == POWER
                           else (b'A491',0x1f1cdc,0x1f5b58))
        self.put(D+0x30000,int.from_bytes(tag,'big'),'I')
        self.go(0x19fe48,stop,x8=D+0x30000,sp=D+0x48000)
        assert self.reg(16) == target
        self.go(stop,0x1a0914,x19=stream(i),x20=LINK,x21=0,x22=0)
        assert self.reg(0) == LINK and self.reg(1) == stream(i)

    def owner(self, lock):
        return self.get(lock+8),self.get(lock+0x10,'I')

    def dispatch(self,i):
        t,w,sp = WORKERS[i],loop(i),D+0x62000+i*0x2000
        self.put(THREAD,t)
        self.go(0x32818,0x3286c,x19=w,x20=w+0x18,x23=w+0x30,x25=1,sp=sp)
        assert self.reg(0) == LINK and self.owner(w) == (t,1)
        self.go(0x1a182c,0x1a18c8)
        assert self.owner(PUBLIC) == (t,1)
        self.go(0x1a1af0,0x1a1b34,x0=self.get(self.reg(0)+8))
        self.go(0x1a18cc,0x1a1984)
        assert self.owner(PUBLIC) == (0,0) and self.owner(w) == (t,2)
        action = self.get(self.reg(0)+8)
        assert self.get(action) == LINK and self.get(action+8) == stream(i)
        assert self.get(action+0x10,'B') == 1
        return self.cpu.context_save()

    def finish(self,i,saved):
        self.put(THREAD,WORKERS[i])
        self.cpu.context_restore(saved)
        self.go(0x1a1988,0x1a19c0,x0=0)
        assert self.owner(loop(i)) == (WORKERS[i],1)
        self.go(0x328cc,0x328d8,x19=loop(i))
        assert self.owner(loop(i)) == (0,0)


def probe(d,host):
    m = StreamLab(d,host)
    for i in range(4):
        m.select(11+i,i,1)
        m.select(11+i,i,0)
    saved = [m.dispatch(i) for i in range(4)]
    for i in range(4):
        assert m.owner(loop(i)) == (WORKERS[i],2)
        m.finish(i,saved[i])


def interleave(d,host):
    trials = 0
    for a,b in permutations(range(4),2):
        m = StreamLab(d,host)
        for i in range(max(a,b)+1):
            m.select(11+i,i,1)
        power = m.dispatch(a)
        m.label(a,POWER)
        outer = m.enter(POWER,WORKERS[a])
        block = m.dispatch(b)
        m.label(b,BLOCK)
        assert m.owner(PUBLIC) == (0,0)
        assert m.owner(loop(a)) == (WORKERS[a],2)
        assert m.owner(loop(b)) == (WORKERS[b],2)
        m.enter(BLOCK,WORKERS[b],blocked=True)
        assert m.state() == (WORKERS[a],1)
        if (a,b) == (0,1):
            # An alternative schedule, starting *before* a contention call.
            # Resume the power worker. Drop L in its pending-swap wait. Run
            # a fresh acquisition by the other worker rather than a wakeup.
            m.cpu.context_restore(outer)
            m.put(THREAD,T1)
            m.put(BLM+0xc0,1,'B')
            m.put(BLM+0x1d0,1,'B')
            pending(m,0x28f860,1)
            assert m.get(BLM+0x1d0,'B') == 0 and m.state() == (T1,1)
            assert m.owner(loop(a)) == (T1,2) and m.owner(loop(b)) == (T2,2)
        m.leave(POWER,WORKERS[a],outer)
        m.finish(b,block)
        m.finish(a,power)
        assert m.owner(L) == m.owner(PUBLIC) == (0,0)
        trials += 1
    return trials


def check_host(h):
    syms,_ = inspect(h)
    for site,target,name in [
        (0xae8f194,0xc6719c0,'_bzero'),(0xae8f1e4,0xbea7278,'_current_thread'),
        (0xae8e6c4,0xc545c04,'IOWorkLoop8workLoop'),
        (0xae8e774,0xc54960c,'IOCommandGate11commandGate'),
    ]:
        stub(h,site,target)
        assert name in syms[target]
    host_verify(h, {
        0xae7e6c8: 'add x0, x19, #0x1f0', 0xae7e6cc: 'mov w1, #0x3d0',
        0xae7e6d0: 'bl #0xae8f194', 0xae7e908: 'add x22, x19, #0xd8',
        0xae7e90c: 'add x23, x19, #0x98', 0xae7e910: 'mov w25, #8',
        0xae7e940: 'bl #0xae8e6c4', 0xae7e944: 'str x0, [x22, x24, lsl #3]',
        0xae7e954: 'bl #0xae8e774', 0xae7e958: 'str x0, [x23, x24, lsl #3]',
        0xae7e964: 'ldr x0, [x22, x24, lsl #3]', 0xae7e988: 'blraa x8, x16',
        0xae7ea04: 'b.ne #0xae7e914', 0xae7ee98: 'add x24, x19, #0x268',
        0xae7eea0: 'mov w26, #0x68', 0xae7eeb0: 'ldr x9, [x23, x20, lsl #3]',
        0xae7eeb4: 'stp x8, x9, [x27, #0x50]', 0xae7ef00: 'b.ne #0xae7eea4',
        0xae7e334: 'bl #0xae8f1e4', 0xae7e340: 'stp x19, x0, [sp]',
        0xae7e34c: 'ldr x0, [x19, #0x50]', 0xae7e3b4: 'ldur x8, [x29, #-0x30]',
        0xae7e3ec: 'ldurb w10, [x29, #-0x31]', 0xae7e3f0: 'and w10, w10, #1',
        0xae7e3f4: 'stp w9, w10, [sp, #0x30]', 0xae7e3f8: 'ldr x0, [x8, #0x58]',
        0xae7fe70: 'ldp w22, w23, [x0, #0x30]', 0xae7ffb0: 'b #0xae801ec',
        0xae80034: 'bfi x25, x23, #9, #1', 0xae80060: 'bl #0xae806ac',
        0xae806dc: 'ubfiz x9, x9, #0xa, #6', 0xae806f0: 'bfi x10, x8, #8, #1',
    })


def check_workers(d):
    check_dispatch(d)
    for i in range(4):
        assert d.startswith(f'iomfb_ap_callee_{i}'.encode()+b'\0',word(d,0x86ddf8+i*8))
    verify(d, {
        0x337660: 'add x21, x21, #0x6e0', 0x33769c: 'adrp x16, #0x1a1000',
        0x3376a0: 'add x16, x16, #0xb38', 0x3376b4: 'bl #0x2efd4',
        0x337740: 'bl #0x329a0', 0x33775c: 'adrp x16, #0x1a1000',
        0x337760: 'add x16, x16, #0x82c', 0x337774: 'stp x21, x16, [x24, #8]',
        0x337790: 'bl #0x32b38', 0x3377a8: 'str x24, [x26, x8]',
        0x3377b0: 'b.ne #0x33771c', 0x3377e0: 'str x14, [x12, #0x58]',
        0x3377f8: 'str x13, [x12, #0x38]', 0x337874: 'bl #0x1a11c0',
        0x32a20: 'add x16, x16, #0x770', 0x32a38: 'bl #0x2c2c8',
        0x32a3c: 'str x0, [x19]', 0x327a0: 'b #0x327a4',
        0x3281c: 'bl #0x32950', 0x32868: 'ldp x0, x8, [x28, #8]',
        0x3286c: 'blraaz x8', 0x328d4: 'bl #0x32984',
        0x1a1860: 'ldr x23, [x19, #0x50]', 0x1a1878: 'add x16, x16, #0xaf0',
        0x1a189c: 'casa x11, x10, [x20]', 0x1a18c8: 'bl #0x1a1144',
        0x1a18f4: 'casl x10, x8, [x20]', 0x1a1918: 'ldr x21, [x8, #0x58]',
        0x1a192c: 'adrp x16, #0x19f000', 0x1a1930: 'add x16, x16, #0xd74',
        0x1a1958: 'casa x11, x10, [x20]', 0x1a1984: 'bl #0x1a1144',
        0x1a1150: 'ldp x9, x8, [x0]', 0x1a1158: 'blraaz x9',
        0x19fd98: 'ldr x19, [x0, #8]', 0x19fdbc: 'ldr x20, [x0]',
        0x1a018c: 'bl #0x1f1648', 0x1a0914: 'blraaz x24',
    })


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    d,h = image(),boot_image()
    check_host(h)
    check_workers(d)
    probe(d,h)
    cases = interleave(d,h)
    assert cases == 12
    print(json.dumps({'incoming_workers':4, 'same_host_thread_reuses_slot':True,
                      'ordered_distinct_pairs':cases, 'lookup_lock_at_handler':'free',
                      'per_worker_depth_at_handler':2, 'held_display_gate':'contention',
                      'pending_swap_pair_0_1':'active rejection', 'live_messages':0}))
