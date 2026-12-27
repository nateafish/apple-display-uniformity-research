"""J604 off tail under the display lock, separate iomfb_mailbox loop.

Synthetic Unicorn RAM only. Stop at contention, with no scheduler or real
device interaction. Assume the normal off entry and a quiescing callback.
Use local scratch storage for all simulated registers. No BCAL required.
"""
import json
import unicorn as uc
from bcal_isolation import run
from bcal_boot_order_static import SECONDARY
from j604_bcal_gate import (
    Lab, D, P, L, POWER, BLOCK, THREAD, T1, T2, image, check_display,
    check_dispatch, check_lock, verify, slot, cfg, mandatory,
)
from j604_bcal_gate_waits import BLM
from j604_bcal_off_frame import check_paths

BOX, MG, MW, BUS, HAL, AUX, RAM, S = (
    D+i for i in (0x3c000,0x3d000,0x3e000,0x3a000,0x39000,0x38000,0x200000,0x70000))
Q0, Q1, IRQ0, IRQ1 = (D+i for i in (0x3b000,0x3b100,0x3b200,0x3b300))
ML, T3 = MW+0x20, T2+0x10000


def check(d):
    check_display(d)
    check_dispatch(d)
    check_lock(d)
    check_paths(d)
    assert d.startswith(b'iomfb_mailbox\0',0x830b55)
    for table,offset,fn,tag in [
        (SECONDARY,0x8b0,0x2fd2dc,0x4577),
        (0x879ef8,0x20,0x2b2e50,0xfba5), (0x879ef8,0x28,0x2b1ed4,0x3884),
        (0x879ef8,0xb8,0x2b1838,0x88b0), (0x879ef8,0x58,0x2b19f0,0x66eb),
        (0x879ef8,0x88,0x2ac308,0xd700), (0x879ef8,0x90,0x2ac300,0x71d0),
        (0x879e40,0x68,0x2b24d4,0x3060), (0x879e40,0x40,0x2b2bfc,0xaa04),
        (0x870fd8,0x50,0x1f91dc,0x95eb), (0x879df8,0x10,0x2b2414,0x97a7),
        (0x879df8,0x28,0x2b22cc,0x61ff), (0x879df8,0x30,0x2b22c4,0x3d2b),
    ]:
        slot(d,table,offset,fn,tag)
    verify(d, {
        0x324f6c:'ldr x8, [x19, #0x3d98]', 0x324f78:'str x22, [x8, #0x68]',
        0x324fc8:'mov x0, x22', 0x324fd0:'bl #0x2b2ce8', 0x324fd4:'str x0, [x19, #0x3f58]',
        0x2b2d34:'add x16, x16, #0xe30', 0x2b2d58:'bl #0x2b2c04', 0x2b2c20:'bl #0x1fcf14',
        0x1fcf84:'bl #0x27d7c0', 0x1fcf8c:'str x0, [x19, #0x38]',
        0x1fcfa8:'adrp x0, #0x830000', 0x1fcfb0:'add x0, x0, #0xb55',
        0x1fcfbc:'bl #0x27d68c', 0x1fcfc0:'str x0, [x19, #0x30]',
        0x1fcfc8:'ldr x1, [x19, #0x38]', 0x1fcfcc:'bl #0x27d57c',
        0x325040:'ldr x8, [x19, #0x3d98]', 0x325044:'ldr x0, [x19, #0x3f58]',
        0x325048:'str x0, [x8, #0x58]', 0x2ca750:'bl #0x2cb344',
        0x2cb5b4:'blraa x12, x16', 0x2cb254:'blraa x8, x16',
        0x2cb258:'ldr x0, [x20, #0x58]', 0x2cb25c:'cbz x0, #0x2cb324',
        0x2cb264:'bl #0x1fd664', 0x2cb268:'ldr x0, [x20, #0x58]', 0x2cb270:'bl #0x1fd538',
        0x1fd67c:'ldr x8, [x0, #0x38]', 0x1fd6e8:'bl #0x1fd758',
        0x1fd710:'casl x10, x8, [x19]', 0x1fd734:'bl #0x38c6b8',
        0x1fd550:'ldr x8, [x0, #0x38]', 0x1fd5bc:'bl #0x1fd62c',
        0x1fd5e4:'casl x10, x8, [x19]', 0x1fd608:'bl #0x38c6b8',
    })
    tail=cfg(d,0x2cb150,0x2cb344)
    mandatory(tail,0x2cb21c,0x2cb328,0x2cb254,0x2cb25c)
    mandatory(tail,0x2cb260,0x2cb328,0x2cb264,0x2cb270)


class Tail(Lab):
    def __init__(self,d):
        super().__init__(d,(0x5000,0x1f9000,0x1fc000,0x1fd000,0x29e000,0x2ac000,0x2b1000,0x2b2000,
                            0x2ca000,0x2cb000,0x2fd000,0x324000,0x325000,
                            0x399000,0x39a000,0x3e0000,0x879000,0x8a3000))
        self.put(P+0x3d98,BLM)
        self.put(BLM+8,P+0x10)
        self.put(P+0x3f30,HAL)
        self.go(0x324f6c,0x324f7c,x19=P)
        assert self.get(BLM+0x68)==HAL
        self.cpu.mem_map(RAM,0x900000,uc.UC_PROT_READ|uc.UC_PROT_WRITE)
        self.put(BUS,RAM)
        self.put(BOX+0x18,BUS)
        # The same BLM resource initializer as in pza_split.layout.
        self.go(0x2b2e50,0x2b2094,sp=S,x0=HAL,x1=0x6b7fc8,x2=0x6b7fe8,x3=0)
        self.go(0x2b209c,0x2b20ec,x0=Q0)
        self.go(0x2b20f0,0x2b2154,x0=Q1)
        assert self.get(HAL+0x18,'I')==0x824000 and self.get(HAL+0x28,'I')==0x7a4000
        self.go(0x1fd0e0,0x1fd0e4,x19=BOX,x20=HAL)
        self.go(0x2ac308,0x2ac30c,x0=HAL)
        self.go(0x1fd12c,0x1fd130,x19=BOX)
        self.go(0x2ac300,0x2ac304,x0=HAL)
        self.go(0x1fd154,0x1fd158,x19=BOX)
        assert self.get(BOX+0x68)==Q0 and self.get(BOX+0x70)==Q1
        self.put(BOX+0x88,AUX+0x400)
        for offset,obj in [(0x50,IRQ0),(0xb8,IRQ1)]:
            self.put(BOX+offset,obj)
            self.put(obj+0x58,obj+0x200)
            self.put(obj+0x200,1,'B')
        self.put(BOX+0x90,AUX)
        self.put(BOX+0x41,1,'B')
        self.put(BOX+0x40,1,'B')
        # Successful mailbox creation and gate attachment.
        self.go(0x324fd4,0x324fd8,x0=BOX,x19=P)
        self.go(0x325040,0x32504c,x19=P)
        self.go(0x1fcf8c,0x1fcf90,x0=MG,x19=BOX)
        self.go(0x1d3614,0x1d3618,x20=MG,x21=BOX)
        self.go(0x27d2c8,0x27d2cc,x19=MW)
        self.go(0x27d2ec,0x27d2f0)
        self.go(0x1fcfc0,0x1fcfcc,x0=MW,x19=BOX)
        self.go(0x27d590,0x27d594)
        assert self.get(BLM+0x58)==BOX and self.get(BOX+0x38)==MG
        assert self.get(MG+0x10)==MW and self.get(MW+0x10)==ML and ML!=L
        self.put(BLM+0xc0,1,'B')
        self.put(BLM+0x1d0,1,'B')
        self.outer=self.enter(POWER,T1)
        self.stops=[]
        self.writes=[]
        def write(cpu,access,addr,size,value,data):
            self.writes.append((addr,value))
        for lo,hi in [(L+8,L+0x14),(ML+8,ML+0x14),(BLM+0xc0,BLM+0xc2)]:
            self.cpu.hook_add(uc.UC_HOOK_MEM_WRITE,write,begin=lo,end=hi-1)

    def busy(self,where,owner,active=1):
        assert self.get(ML+8)==owner and self.get(ML+0x10,'I')==int(bool(owner))
        assert self.get(BLM+0xc0,'B')==active and self.state()==(T1,1)
        before=self.cpu.context_save()
        self.enter(BLOCK,T2,blocked=True)
        assert self.reg(0)==L+8 and self.get(BLM+0x1d0,'B')==1
        self.cpu.context_restore(before)
        self.put(THREAD,T1)
        self.stops.append(where)

    def occupy(self):
        context=self.cpu.context_save()
        self.put(THREAD,T3)
        self.go(0x1fd538,0x1fd5bc,x0=BOX,x1=1,sp=S-0x3000)
        self.cpu.context_restore(context)
        self.put(THREAD,T1)
        assert self.get(ML+8)==T3

    def empty(self):
        # Model the interrupt sources with no external provider callback.
        # Both mailbox status calls report bit 3 set on scratch RAM.
        self.go(0x1fd820,0x1fd834)
        self.go(0x2b24d4,0x2b24fc,lr=0x1fd844)
        self.go(0x2b2500,0x2b2514)
        self.go(0x1f91dc,0x2b2534,lr=0x2b2520)
        self.go(0x2b2538,0x2b2560)
        self.go(0x2b2564,0x2b2574)
        self.go(0x1f91dc,0x1fd864)
        assert self.get(IRQ0+0x200,'B')==self.get(IRQ1+0x200,'B')==0
        self.go(0x2b19f0,0x1fd8b0,lr=0x1fd874)
        self.go(0x2b2414,0x1fd918,lr=0x1fd8c0)
        assert self.reg(0)==Q1 and self.reg(1)==BUS
        self.go(0x2b22cc,0x1fd928,lr=0x1fd928)
        assert self.reg(0)&8
        self.go(0x1fd928,0x1fd94c)
        self.go(0x2b2414,0x1fd974,lr=0x1fd95c)
        self.go(0x2b2414,0x1fd9d0,lr=0x1fd984)
        self.go(0x2b22c4,0x1fd9fc,lr=0x1fd9e0)
        assert self.reg(0)==Q0 and self.reg(1)==BUS
        self.go(0x2b22cc,0x1fda14,lr=0x1fda14,x2=0,x3=0)
        assert self.reg(0)&8
        self.go(0x1fda14,0x1fda74)
        self.go(0x2b2414,0x1fda90,lr=0x1fda84)
        self.go(0x2b2bfc,0x1fdd04,lr=0x1fdaa4,x0=BOX)
        assert self.get(BOX+0x40,'B')==0
        self.busy('empty_checked',T1)

    def shutdown(self,case):
        if case=='absent':
            self.put(BLM+0x58,0)
        self.go(0x2ca64c,0x2ca650,x19=1,x20=BLM)
        self.go(0x2ca704,0x2cb580,x19=BLM,x21=BUS,x22=0,sp=S)
        assert self.reg(0)==P+0x10
        self.busy('statistics',0)
        self.go(0x2cb598,0x2cb5b0)
        self.go(0x2fd2dc,0x2cb234,lr=0x2cb5b8)
        assert self.reg(0)==HAL
        self.go(0x2cb244,0x2cb250)
        self.go(0x2b1ed4,0x2b1f60,lr=0x2cb258)
        self.go(0x2b1f68,0x2b1f78)
        self.cpu.ctl_flush_tb()
        run(self.cpu,0x2b1838,0x2cb258,lr=0x2b1f7c)
        self.busy('before_mailbox',0)
        if case=='absent':
            self.go(0x2cb258,0x2cb328)
        else:
            if case=='first':
                self.occupy()
                self.go(0x2cb258,0x1fd734)
                assert self.reg(0)==ML+8
                self.busy('first_conflict',T3)
                return
            self.go(0x2cb258,0x1fd820)
            self.busy('first_inside',T1)
            self.empty()
            self.go(0x1fdd04,0x2cb268)
            self.busy('between_locks',0)
            if case=='second':
                self.occupy()
                self.go(0x2cb268,0x1fd608)
                assert self.reg(0)==ML+8
                self.busy('second_conflict',T3)
                return
            self.go(0x2cb268,0x1fd62c)
            self.busy('second_inside',T1)
            self.go(0x1fd62c,0x2cb328)
            assert self.get(BOX+0x41,'B')==0 and self.get(BOX+0x44,'I')==1
        self.busy('before_clear',0)
        self.go(0x2cb328,0x2cb32c)
        self.busy('after_clear',0,active=0)
        assert self.state()==(T1,1)


def compare(d):
    results={}
    for case,n in [('normal',8),('first',3),('second',6),('absent',4)]:
        m=Tail(d)
        m.shutdown(case)
        assert len(m.stops)==n
        # A failed CAS may appear as an unchanged store in Unicorn. Check
        # that no store to the display owner/depth changed either value.
        assert all(value==T1 for addr,value in m.writes if addr==L+8)
        assert not any(addr==L+0x10 for addr,value in m.writes)
        activity=[(a-BLM,v) for a,v in m.writes if a in (BLM+0xc0,BLM+0xc1)]
        done=case in ('normal','absent')
        assert activity==([(0xc1,1),(0xc0,0)] if done else [(0xc1,1)])
        owners=[v for a,v in m.writes if a==ML+8]
        if case=='normal':
            assert owners==[T1,0,T1,0]
        elif case=='absent':
            assert not owners
        else:
            assert owners[-1]==T3
        assert m.state()==(T1,1) and m.get(BLM+0x1d0,'B')==1
        results[case]=m.stops
    # Only ML is held. A different thread acquires L immediately.
    m=Tail(d)
    m.leave(POWER,T1,m.outer)
    m.occupy()
    token=m.enter(BLOCK,T2)
    assert m.get(ML+8)==T3 and m.state()==(T2,1)
    m.leave(BLOCK,T2,token)
    assert m.get(ML+8)==T3 and m.state()==(0,0)
    results['mailbox_only']='display_acquired'
    return results


if __name__=='__main__':
    d=image()
    check(d)
    print(json.dumps(compare(d),indent=2))
