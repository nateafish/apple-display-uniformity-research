"""Correlate J604 lock ownership, the activity sample, and all BCAL cells.

Unicorn RAM only. The local factory record and S3-S6 control never leave
memory. Does not submit anything to a device, modify profiles or emit samples.
"""
import json

import unicorn as uc
import unicorn.arm64_const as arm

from bcal_hibernate_static import boot_image
from bcal_isolation import N, SIZE, run, put
from j604_bcal_pair import make_pair, compare
from j604_bcal_gate import (
    D, P, M, G, L, THREAD, T1, T2, POWER, BLOCK, check_display, check_lock, image,
)
from j604_bcal_gate_waits import BLM, check_waits, check_request
from j604_bcal_stream_gates import StreamLab, loop, check_workers, check_host


# Separate RAM for the parser, descriptor and attachment. Avoid the synthetic
# display and its two thread stacks from the gate experiment.
META,DATA,ALLOC,STACK = (0x1100000+i for i in (0,0x20000,0x30000,0x50000))
ENTRY, CLOSURE = D+0x36000,D+0x35000
WORK = BLM+0xf9c
REJECT = 0x8000000b


class Trial(StreamLab):
    def __init__(self,d,host,source):
        super().__init__(d,host)
        for page in (0x5000,0x1b7000,0x1c2000,0x2c8000,0x2c9000,0x2ca000,0x2cc000,
                     0x2ce000,0x2cf000,0x2d8000,0x399000,0x39a000,0x30b000):
            self.cpu.mem_map(page,4096,uc.UC_PROT_READ | (uc.UC_PROT_EXEC if page<0x399000 else 0))
            self.cpu.mem_write(page,d[page:page+4096])
        self.cpu.mem_map(META,0x60000,uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        self.put(BLM+0x68,META)
        put(self.cpu,BLM+0x2485c,'II',36,56)
        self.put(BLM+0x2486c,2800,'I')
        self.put(D+0x6330,P)
        # Normal registration for block 47, stopping before registry insertion.
        self.go(0x2cfa9c,0x2cfadc,x0=ENTRY,x19=BLM,x20=M)
        self.go(0x2cfaec,0x2cfb28)
        assert self.get(ENTRY+0x1c,'I') == 47 and self.get(ENTRY+0x60) == BLM
        assert self.get(ENTRY+0x38,'I') == 288 and self.get(ENTRY+0x18,'B') == 0
        self.source = source
        self.events = []
        self.prepare('B')
        self.submit(T2)
        self.verify_samples('B',True)
        self.go(0x2cb324,0x2cb32c,x19=1,x20=BLM)
        self.prepare('A')
        self.events.clear()

    def prepare(self,key):
        raw = self.source[key][12:]
        self.cpu.mem_write(DATA,raw)
        put(self.cpu,META+0x18,'QQ',DATA+12,len(raw)-12)
        run(self.cpu,0x1b7304,0x1b75d0,x0=META,x1=DATA,sp=STACK)
        assert self.reg(0) == 32768
        run(self.cpu,0x1b75d4,0x1b7610,x0=ALLOC)
        header = self.reg(1)
        assert (self.reg(0),self.reg(2)) == (47,288)
        assert self.get(header+0x10c,'I') == 32768 and self.get(header+0x110) == ALLOC
        assert self.get(header+0x118,'I') == N
        put(self.cpu,CLOSURE+0x20,'QQQQQ',M,header,288,0,0)

    def verify_samples(self,key,valid):
        assert self.get(BLM+0x1d0,'B') == valid
        assert bytes(self.cpu.mem_read(WORK,SIZE)) == self.source[key][255:-1]

    def reverse(self,active,paused):
        # Keep T2 in the receiver. Probe a fresh A535, or resumption of
        # T1's timed wait. Every attempt stops before scheduling.
        points=[]
        def contest(pc,key,valid):
            assert self.cpu.reg_read(arm.UC_ARM64_REG_PC)==pc
            current=self.cpu.context_save()
            assert self.state()==(T2,1)
            if paused is None:
                self.enter(POWER,T1,blocked=True)
            else:
                self.cpu.context_restore(paused)
                self.put(THREAD,T1)
                self.go(0x32d60,0x2cb38)
            assert self.reg(0)==L+8 and self.state()==(T2,1)
            assert self.get(BLM+0xc0,'B')==active
            self.verify_samples(key,valid)
            self.cpu.context_restore(current)
            self.put(THREAD,T2)
            points.append(hex(pc))
        contest(0x2d7c5c,'B',True)
        self.go(0x2d7c5c,0x2d7c60)
        assert self.reg(9)==active
        contest(0x2d7c60,'B',True)
        self.go(0x2d7c60,0x2d7c6c)
        contest(0x2d7c6c,'B',False)
        if active:
            self.go(0x2d7c6c,0x2d7f28)
            key='B'
        else:
            run(self.cpu,0x2d7c6c,0x2d8104)
            assert (self.reg(0),self.reg(1))==(WORK,ALLOC)
            contest(0x2d8104,'B',False)
            run(self.cpu,0x2d8104,0x2d8120)
            contest(0x2d8120,'A',False)
            self.go(0x2d8120,0x2d7f28)
            key='A'
        contest(0x2d7f28,key,not active)
        self.go(0x2d7f28,0x2d790c)
        contest(0x2d790c,key,not active)
        return points

    def submit(self,thread,blocked=False,probe=False,paused=None):
        self.put(THREAD,thread)
        before = self.state()
        state_before = self.cpu.mem_read(BLM,0x30000)
        # Give the closure its normal selected entry and mapped attachment.
        # Method selection is checked separately by check_display.
        self.go(0x1dcdf4,0x1dce10,x0=CLOSURE,x1=ENTRY,x2=ALLOC,x3=32768)
        self.go(0x1dce20,0x1dce2c)
        assert self.reg(5) == G
        self.go(0x2d77f4,0x2d7950 if blocked else 0x2d7908,sp=STACK-0x2000)
        if blocked:
            assert self.reg(0) == L+8 and self.state() == before
            assert self.cpu.mem_read(BLM,0x30000) == state_before
            self.events.append('contention')
            return
        assert self.state() == (thread,before[1]+1)
        self.go(0x2d7908,0x2d7c5c)
        assert (self.reg(0),self.reg(4),self.reg(5)) == (BLM,ALLOC,32768)
        assert self.state() == (thread,before[1]+1)
        active = self.get(BLM+0xc0,'B')
        if probe:
            # Check intervening ownership, including the full copy loop.
            # Failed attempts can report a store of the unchanged owner.
            stores = []
            def note(cpu,access,addr,size,value,data):
                stores.append((addr,value))
            hook=self.cpu.hook_add(uc.UC_HOOK_MEM_WRITE,note,begin=L+8,end=L+0x13)
            try:
                self.points=self.reverse(active,paused)
            finally:
                self.cpu.hook_del(hook)
            assert all(pair==(L+8,T2) for pair in stores)
        else:
            self.go(0x2d7c5c,0x2d7c60)
            assert self.reg(9)==active
            run(self.cpu,0x2d7c60,0x2d790c)
        self.events.append('read_active' if active else 'read_inactive')
        assert self.state() == (thread,before[1]+1)
        self.go(0x2d790c,0x2d7894)
        assert self.state() == before
        assert self.reg(0) == (REJECT if active else 0)
        if active:
            state_before[0x1d0] = 0
            assert self.cpu.mem_read(BLM,0x30000) == state_before
        self.events.append('rejected' if active else 'accepted')

    def quiet(self):
        put(self.cpu,META+0x600,'II',0x11,0xf)
        self.go(0x2ca600,0x2ca62c,x1=META+0x5f8,x0=BLM,sp=STACK-0x4000)
        self.go(0x2ca64c,0x2ca694)
        assert self.get(BLM+0xc1,'B') == self.get(BLM+0xc0,'B') == 1
        self.events.append('quiet')

    def off(self,skip):
        # Select the off branch and model successful intervening hardware calls.
        self.put(BLM+0x27f7e,int(skip),'B')
        self.go(0x2cb168,0x2cb32c if skip else 0x2cb21c,x0=BLM,x2=0)
        if not skip:
            self.go(0x2cb324,0x2cb32c)
        assert self.get(BLM+0xc0,'B') == int(skip)
        self.events.append('skip_clear' if skip else 'clear')

    def timed(self,mode):
        # Begin at one of the two call boundaries already exercised by
        # j604_bcal_gate_waits and j604_bcal_gate_mode. Time is not simulated.
        at = P+0x3eb8 if mode else D+0x6370
        if mode:
            self.go(0x30ba80,0x30ba8c,x20=P,x21=G,x27=0x3eb8)
        else:
            self.go(0x28f854,0x28f860,x19=D,x20=0x6370,x22=G)
        assert (self.reg(0),self.reg(1)) == (G,at)
        self.go(0x27d794,0x27d7a4,x21=G,x22=at)
        assert self.reg(0) == L
        self.go(0x32cc4,0x32d30,sp=STACK-0x4000)
        self.go(0x32d40,0x32d54)
        assert self.state() == (0,0)
        self.events.append('drop')
        paused = self.cpu.context_save()
        self.submit(T2,probe=True,paused=paused)
        assert self.owner(loop(0)) == (T1,2) and self.owner(loop(1)) == (T2,2)
        self.cpu.context_restore(paused)
        self.put(THREAD,T1)
        self.go(0x32d60,0x32d88)
        assert self.state() == (T1,1)
        self.events.append('retake')

    def schedule(self,case):
        # Stacks and ownership stay separate while alternating contexts.
        separate = case not in ('no_reload','reentry')
        self.select(11,0,1)
        first = self.dispatch(0)
        self.label(0,POWER)
        if separate:
            self.select(22,1,1)
            second = self.dispatch(1)
            self.label(1,BLOCK)
        if case == 'block_first':
            self.submit(T2,probe=True)
        power = self.enter(POWER,T1)
        self.events.append('power_lock')
        if case in ('swap_wait','mode_wait'):
            self.timed(case=='mode_wait')
        self.quiet()
        if case == 'reentry':
            # A lock-semantics control, not a second host transport.
            self.submit(T1)
        if case == 'held':
            self.submit(T2,blocked=True)
        self.off(case=='skip')
        if case == 'held':
            self.submit(T2,blocked=True)
        self.leave(POWER,T1,power)
        self.events.append('power_unlock')
        if case in ('held','skip','reactivated'):
            if case == 'reactivated':
                self.go(0x2cb324,0x2cb32c,x19=1,x20=BLM)
                self.events.append('active_again')
            self.submit(T2,probe=case=='held')
        if separate:
            self.finish(1,second)
        self.finish(0,first)
        assert self.state() == (0,0)

    def reconfigure(self,valid):
        # Exercise the base decision and an already-requested re-pack in an
        # empty private output buffer. This is not a readback of a live panel.
        out,stream = 0x3000000,META+0x10000
        bank = out+0x6b4000
        self.cpu.mem_map(out,4096,uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        self.cpu.mem_map(bank,0x30000,uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        self.put(stream,out)
        self.cpu.mem_write(bank,b'\xa5'*0x30000)
        self.go(0x2c824c,0x2c8358,x0=BLM,x1=stream,sp=STACK)
        assert self.reg(21) & 60 == (60 if valid else 0)
        touched = bytearray(SIZE)
        writes = []
        def read(cpu,access,addr,n,val,data):
            lo,hi = max(0,addr-WORK),min(SIZE,addr+n-WORK)
            assert lo < hi
            touched[lo:hi] = bytes([1])*(hi-lo)
        def write(cpu,access,addr,n,val,data):
            assert n == 4
            writes.append((addr-bank,val&0xffffffff))
        r = self.cpu.hook_add(uc.UC_HOOK_MEM_READ,read,begin=WORK,end=WORK+SIZE-1)
        w = self.cpu.hook_add(uc.UC_HOOK_MEM_WRITE,write,begin=out,end=bank+0x30000-1)
        try:
            run(self.cpu,0x2c8da0,0x2c99b8,x0=BLM,x1=stream,sp=STACK)
        finally:
            self.cpu.hook_del(r)
            self.cpu.hook_del(w)
        scale = self.get(bank+0x2c4,'I')
        assert sum(touched) == (SIZE if valid else 0)
        assert scale == (20646 if valid else 13860)
        assert len(writes) == (26374 if valid else 0)
        return dict(scale=scale,sample_bytes_read=sum(touched),pack_writes=len(writes)),writes


def results(d,h):
    a,b = make_pair()
    changed,pairs = compare(a,b)
    out,streams,contests = {},{},{}
    for case in ('block_first','swap_wait','mode_wait','reentry','held','skip',
                 'reactivated','no_reload'):
        m = Trial(d,h,dict(A=a,B=b))
        m.schedule(case)
        if case in ('block_first','swap_wait','mode_wait','held'):
            assert len(m.points)==(7 if case=='held' else 5)
            contests[case]=m.points
        key = 'A' if case == 'held' else 'B'
        valid = case in ('held','no_reload')
        m.verify_samples(key,valid)
        assert m.get(BLM+0xc0,'B') == int(case in ('skip','reactivated'))
        if case == 'held':
            assert m.events == ['power_lock','quiet','contention','clear','contention',
                                'power_unlock','read_inactive','accepted']
        if case == 'no_reload':
            assert m.events == ['power_lock','quiet','clear','power_unlock']
        if not valid:
            assert m.events.count('rejected') == 1
        out[case] = {'samples':key,'valid':valid,'events':m.events}
        if m.get(BLM+0xc0,'B') == 0:
            result,writes = m.reconfigure(valid)
            out[case]['next_config'] = result
            if valid:
                streams[key] = writes
            m.verify_samples(key,valid)
    assert [p for p,_ in streams['A']] == [p for p,_ in streams['B']]
    diffs = {p for (p,x),(_,y) in zip(streams['A'],streams['B']) if x != y}
    assert len(diffs) == pairs
    assert diffs == {0x4800+12*i+j for i in range(N) for j in (0,4)}
    assert all(y == 0 for p,y in streams['B'] if p in diffs)
    return {'zones':N,'changed_offsets':changed,'sample_bytes_checked_per_case':SIZE,
            'different_packed_words':len(diffs),'blocked_power_attempts':contests,'cases':out}


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    d,h = image(),boot_image()
    check_host(h)
    for test in (check_display,check_lock,check_request,check_waits,check_workers):
        test(d)
    print(json.dumps(results(d,h)))
