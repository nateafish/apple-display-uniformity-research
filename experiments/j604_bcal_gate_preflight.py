"""J604 A491 preflight. Test lookup, mapping and display locks independently.

Everything here runs in local Unicorn RAM. Use synthetic state, no actual
calibration contents, no hardware and no scheduler. Supply successful
allocations and an existing region. Tracing is inactive in the fixture. Resolve
indirect calls by the checked method slots in this exact firmware.
"""
import json
import unicorn as uc
from j604_bcal_gate import (
    Lab, D, P, M, G, L, POWER, THREAD, T1, T2, image, check_display,
    check_dispatch, check_lock, verify, slot, cfg, mandatory,
)
from j604_bcal_gate_waits import BLM

REG, ENTRY, DESC, ATTACH, REGION, HEADER, RAM, S = (
    D+i for i in (0x34000,0x35000,0x36000,0x37000,0x38000,0x39000,0x20000,0x76000))
MAP_LOCK, ACCOUNT, SIZE = 0xb1a5b0, D+0x3a000, 32768
SOURCE = 0x4000000  # arbitrary synthetic base for the simulated existing region


def check(d):
    check_display(d)
    check_dispatch(d)
    check_lock(d)
    for table,offset,fn,tag in [
        (0x87b6e0,0x98,0x2d7608,0x483e), (0x87b6e0,0,0x204c58,0x56b6),
        (0x8758a0,0x40,0x257730,0xd81), (0x8756e8,0,0x204c58,0x56b6),
        (0x8756e8,0x20,0x2574a8,0xeeae), (0x8756e8,0x38,0x257498,0xd03a),
        (0x8756e8,0x48,0x257488,0xa3df),
    ]:
        slot(d,table,offset,fn,tag)
    verify(d, {
        0x1f5cd8:'ldrb w10, [x24, #0x68]', 0x1f5d00:'strb w10, [sp, #0xc]',
        0x1dc898:'ldr x0, [x0, #0x11e8]', 0x1dc8a4:'bl #0x27d3c0',
        0x1dc9e8:'ldr x0, [x19, #0x11e8]', 0x1dc9ec:'bl #0x27d474',
        0x1dca7c:'bl #0x257db4', 0x2572f8:'bl #0x2f4e8',
        0x2f530:'bl #0x2caf8', 0x2f63c:'bl #0x2c9a8',
        0x1dcb2c:'bl #0x1e470', 0x2d7c5c:'ldrb w9, [x0, #0xc0]',
        0x291ba4:'str w8, [x20, #0x374]', 0x28c6e8:'str wzr, [x8, #0x374]',
        0x204a08:'bl #0x27d3c0', 0x204af4:'bl #0x27d474',
        0x2f578:'bl #0x1e944', 0x28f860:'bl #0x27d724',
    })
    mandatory(cfg(d,0x1dc880,0x1dca04),0x1dc880,0x1dca00,
              0x1dc8a4,0x1dc9ec)
    mandatory(cfg(d,0x1dca04,0x1dcdb4),0x1dca04,0x1dcc50,0x1dca58,0x1dca5c)


class Probe(Lab):
    def __init__(self,d):
        super().__init__(d,(0x5000,0x1e000,0x2c000,0x2f000,0x204000,0x257000,
                            0x275000,0x28c000,0x28e000,0x28f000,0x291000,0x297000,0x2cf000,
                            0x32000,0x38000,0x382000,0x384000,0x385000,0x386000,0x399000,0x875000,0x87b000))
        for page in (0x8a7000,0xb1a000,0xb30000,0xb3b000):
            self.cpu.mem_map(page,4096,uc.UC_PROT_READ|uc.UC_PROT_WRITE)
        self.put(D+0x6330,P)
        self.put(THREAD,T1)
        # Uncontended initial locks with zero reserved bits.
        for obj in (REG,ACCOUNT):
            self.go(0x27d524,0x27d540,x0=obj)
            self.go(0x27d558,0x27d568,x19=obj,x8=1)
            assert self.get(obj) == obj+8 and self.owner(obj) == (0,0)
        self.put(0xb30c28,ACCOUNT)
        self.go(0x2665c4,0x2665d8,x0=REG,x20=M)
        self.go(0x2cfa9c,0x2cfadc,x0=ENTRY,x19=BLM,x20=M)
        self.go(0x2cfaec,0x2cfb28)
        # Normal list insertion into an empty registry and its retain.
        self.go(0x1dc838,0x1dc868,x19=M,x20=ENTRY)
        self.go(0x204c58,0x204c64,x0=ENTRY)
        assert self.get(M+0x11f8)==ENTRY and self.get(ENTRY+8,'I')==2
        self.put(0xb3b478,REGION)
        self.put(REGION,RAM>>12)
        self.put(REGION+8,SIZE>>12)
        self.put(REGION+0x18,REGION)

    def owner(self,obj):
        return self.get(obj+8),self.get(obj+0x10,'I')

    def virtual(self,pc,target,stop):
        assert self.reg(8)&0xffffffff == target
        self.go(target,stop,lr=pc+4)

    def power(self,hold):
        # Start the first ticket. Verify the pipeline itself reports busy.
        self.go(0x28ed8c,0x28ed9c,x19=D,x22=D+0x6000)
        self.go(0x28c6b0,0x28c6c8,x0=D)
        assert self.reg(0)==0
        self.enter(POWER,T1)
        self.go(0x291af4,0x291bb8,x0=D,sp=S-0x2000)
        self.go(0x28c6b0,0x28c6c8,x0=D)
        assert self.reg(0)==1 and self.get(D+0x6374,'I')==1
        assert self.state()==(T1,1)
        if hold:
            return
        # Pending swap, skip trace and timer construction. Pause at the
        # scheduler boundary with the ticket still outstanding.
        self.put(D+0x4288,D+0x3c000)
        self.go(0x28f734,0x28f768,x19=D)
        self.go(0x28f7bc,0x28f82c,x0=0)
        self.go(0x28f854,0x28f860,x22=G)
        assert (self.reg(0),self.reg(1))==(G,D+0x6370)
        self.go(0x27d794,0x27d7a4,x21=G,x22=D+0x6370)
        assert self.reg(0)==L
        self.go(0x32cc4,0x32d30,sp=S-0x2000)
        self.go(0x32d40,0x32d54)
        assert self.state()==(0,0) and self.get(D+0x6374,'I')==1

    def simulate(self,condition,active):
        self.put(BLM+0xc0,active,'B')
        self.put(BLM+0x1d0,1,'B')
        self.power(condition=='display')
        # Use a third owner to model contention unrelated to the power thread.
        other = T2+0x10000
        self.put(THREAD,other)
        if condition in ('registry','account'):
            lock = REG if condition=='registry' else ACCOUNT
            self.go(0x27d3c0,0x27d438,x0=lock,sp=S-0x1000)
        elif condition=='mapping':
            self.go(0x2cb3c,0x2cb70,x0=MAP_LOCK)
        self.put(THREAD,T2)
        # Watch data reads as well as writes, even if the value is unchanged.
        touched = []
        def watch(cpu,access,addr,size,value,data):
            touched.append(addr)
        for lo,hi in [(D+0x6364,D+0x6378),(D+0x4288,D+0x4290),
                      (P+0x3eb0,P+0x3ec0),(P+0x3f61,P+0x3f62),
                      (BLM+0xc0,BLM+0xc2),(BLM+0x1d0,BLM+0x1d1)]:
            self.cpu.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE,
                              watch,begin=lo,end=hi-1)
        # Check that the firmware queue query is visible to the data watch.
        self.go(0x28c6b0,0x28c6c8,x0=D)
        assert self.reg(0)==1 and touched==[D+0x636c,D+0x6368]
        touched.clear()
        self.put(S,SOURCE)
        self.put(S+8,SIZE,'I')
        self.put(S+12,1,'B')  # external attachment, not the inline route
        self.go(0x2972cc,0x1dc880,x0=D,x1=0,x2=47,x3=0,x4=0,x5=0,x6=HEADER,x7=288,sp=S)
        assert (self.reg(0),self.reg(1),self.reg(2)) == (M,47,1)
        if condition=='registry':
            self.go(0x1dc880,0x27d43c)
            assert self.reg(0)==REG+8 and self.owner(REG)==(other,1)
            assert self.get(ENTRY+8,'I')==2 and not touched
            return 'wait_registry'
        self.go(0x1dc880,0x1dc96c)
        assert self.owner(REG)==(T2,1)
        self.virtual(0x1dc96c,0x2d7608,0x1dc9e4)
        self.virtual(0x1dc9e4,0x204c58,0x1dca7c)
        assert self.owner(REG)==(0,0) and self.get(ENTRY+8,'I')==3
        assert (self.reg(0),self.reg(1),self.reg(2))==(SOURCE,SIZE,1)
        self.go(0x1dca7c,0x257dd8)
        if condition=='account':
            self.go(0x257ddc,0x27d43c,x0=DESC)
            assert self.reg(0)==ACCOUNT+8 and self.owner(ACCOUNT)==(other,1)
            assert self.owner(REG)==(0,0) and not touched
            return 'wait_account'
        self.go(0x257ddc,0x1dcab8,x0=DESC)
        assert self.reg(0)==DESC+0x30
        self.virtual(0x1dcab8,0x257730,0x2577d4)
        self.go(0x2577d8,0x25726c,x0=ATTACH)
        self.virtual(0x25726c,0x2574a8,0x2572f8)
        assert self.owner(ACCOUNT)==(0,0) and self.get(0xb30c40,'I')==1
        assert (self.reg(0),self.reg(1),self.reg(3))==(SOURCE,SIZE,0x11b)
        if condition=='mapping':
            self.go(0x2572f8,0x2cb38)
            assert self.reg(0)==MAP_LOCK and self.get(MAP_LOCK)==other
            assert self.owner(REG)==(0,0) and not touched
            return 'wait_mapping'
        self.go(0x2572f8,0x2f578)
        assert self.get(MAP_LOCK)==T2 and self.reg(0)==RAM>>12
        # Supply a matching cached region lookup in simulated RAM.
        self.put(self.reg(1),SOURCE)
        self.go(0x2f57c,0x25779c,x0=0x11b)
        assert self.get(MAP_LOCK)==0 and self.get(REGION+0x10)==1
        self.virtual(0x25779c,0x204c58,0x1dcae0)
        self.virtual(0x1dcae0,0x257498,0x1dcb04)
        self.virtual(0x1dcb04,0x257488,0x1dcc50)
        assert (self.reg(1),self.reg(2),self.reg(3))==(ENTRY,RAM,SIZE)
        assert self.reg(9)&0xffffffff==0x1dcdf4
        self.go(0x1dcdf4,0x1dce30)
        assert self.reg(10)&0xffffffff==0x2d77f4
        assert [self.reg(i) for i in range(8)]==[ENTRY,HEADER,288,0,0,G,RAM,SIZE]
        if condition=='display':
            self.go(0x2d77f4,0x2d7950)
            assert self.reg(0)==L+8 and self.state()==(T1,1) and not touched
            return 'wait_display'
        self.go(0x2d77f4,0x2d7c60)
        assert self.state()==(T2,1) and self.reg(9)==active
        assert touched==[BLM+0xc0] and self.get(BLM+0x1d0,'B')==1
        return 'read_active' if active else 'read_inactive'


if __name__=='__main__':
    d=image()
    check(d)
    conditions = ('registry','account','mapping','display','free')
    print(json.dumps({str(a): {c: Probe(d).simulate(c,a) for c in conditions}
                      for a in (0,1)}, indent=2))
