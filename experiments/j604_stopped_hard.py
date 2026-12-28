"""J604 26D5036l. Soft off -> hardware off -> hardware on, on one display.

Replay selected host and DCP instructions in private memory. Supply successful
external completions, a quiesce callback and ordinary, non-skipping options.
No live RPCs, display changes, user records or device power transitions.
"""
from itertools import product
import json
import struct

import unicorn as uc
from unicorn.arm64_const import UC_ARM64_REG_PC, UC_ARM64_REG_SP

from bcal_boot_order_static import DISPLAY, MAIN, SECONDARY, cfg, mandatory, reachable, slot, verify
from bcal_isolation import run as execute
from j604_bcal_gate import BLOCK, T2
from j604_bcal_gate_tail import BUS, HAL, S
from j604_bcal_off_frame import check_paths
from j604_first_pipe import ACTIVE, USER, module
from j604_first_repeat import (AP, AP_REPLY, AP_SOFT, AP_WORK, BLM, CTRL, D, HARD, HOST_SP,
                               KC, Lab, P, REPLY, SOFT, STACK, T1, THREAD, TIME, begin,
                               check as repeat_check, finish, fixture, receive, schedule, worker)
from j604_first_reset import ACK
from j604_loader_power import OUT

DEVICE, MODE, PENDING = D+0x6139, P+0x3EB0, D+0x4288
MESSAGE = AP+0x8000  # Separate from USER, which also exists in this combined fixture.
CANARY = 0x1234


def check(lab):
    d = lab.d
    repeat_check(lab)
    check_paths(d)
    for table, off, target, tag in (
        (MAIN, 0x588, 0x26275C, 0x982B), (MAIN, 0x5A0, 0x26274C, 0x2C79),
        (MAIN, 0x908, 0x261994, 0xF43D), (SECONDARY, 0xC0, 0x301BAC, 0x72E0),
        (SECONDARY, 0x8B0, 0x2FD2DC, 0x4577),
        (DISPLAY, 0x388, 0x297424, 0x8332), (DISPLAY, 0x380, 0x2975A4, 0x52F6),
        (MAIN, 0x40, 0x31E888, 0x3679)):
        slot(d, table, off, target, tag)
    verify(d, {
        0x28FAC4: 'ldr x9, [x19, #0x4288]', 0x28FAD4: 'cset w22, ne',
        0x290174: 'bl #0x2843a8', 0x291A54: 'bl #0x2843a8',
        0x31EA78: 'bl #0x30b714', 0x332EFC: 'bl #0x30b714', 0x333410: 'bl #0x30b714',
        0x30C71C: 'str w26, [x22, #0x3eb0]', 0x29133C: 'blraa x8, x16',
        0x301BB0: 'cmp w8, #4', 0x261994: 'ret', 0x26275C: 'ret',
        0x26274C: 'mov w0, wzr', 0x262750: 'ret',
    })
    g = cfg(d, 0x28F218, 0x291AF4)
    mandatory(g, 0x28F218, 0x2902F4, 0x28FB1C, 0x2900C4, 0x290174, 0x2902D4)
    assert not reachable(g, 0x29040C, 0x2902F4)
    assert not reachable(g, 0x291300, 0x2902F4)


def ready(lab):
    pipe, gain = fixture(lab, 1)
    m = pipe.m
    for pg in (0xAE69000, 0x262000, 0x301000, 0x284000, 0x31E000, 0x332000, 0x29E000):
        if not any(a <= pg <= b for a, b, _ in m.cpu.mem_regions()):
            data, base = (lab.host, KC) if pg > KC else (lab.d, 0)
            m.cpu.mem_map(pg, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            m.cpu.mem_write(pg, data[pg-base:pg-base+4096])
    # Continue on the full output bank. Carry over the two HAL pages from
    # the initial, sparse timing fixture without changing any zone words.
    for off in (0x824000, 0x840000):
        m.cpu.mem_map(OUT+off, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        m.cpu.mem_write(OUT+off, bytes(m.cpu.mem_read(m.get(BUS)+off, 4096)))
    m.put(BUS, OUT)
    m.put(DEVICE, 1, 'B')
    m.put(AP_SOFT, 1, 'I')
    m.put(AP_REPLY, 1, 'I')
    assert power(m) == (1, 1, 1, 1, 1, 4, 2, 1)
    assert m.valid and not m.mask() and not m.get(PENDING)
    return pipe, gain


def power(m):
    assert m.get(USER+8) == P and m.get(P+0x1C8) == USER
    return tuple(m.get(p, 'I') for p in (HARD, SOFT, CTRL)) + (
        m.get(DEVICE, 'B'), m.get(TIME, 'B'), m.get(MODE, 'I'),
        m.get(HAL+0x48, 'I'), m.get(ACTIVE, 'B'))


def probe(m, gain):
    # Two independent other-thread attempts. Stop before their slow paths.
    saved = m.cpu.context_save()
    gain.access(blocked=True)
    m.enter(BLOCK, T2, blocked=True)
    m.cpu.context_restore(saved)
    m.put(THREAD, T1)
    assert m.state() == (T1, 1)


def device(m, target):
    saved = m.cpu.context_save()
    m.go(0x290168 if target else 0x291A4C, 0x284420)
    sp = m.cpu.reg_read(UC_ARM64_REG_SP)
    assert (m.reg(2), m.get(sp+8), m.get(sp+16)) == (2556, 1-target, target)
    if target:
        m.go(0x284424, 0x284498)
    else:
        m.go(0x284424, 0x284454)
        m.go(0x284468, 0x28448C)  # omit the +0x528 notification
    assert m.get(DEVICE, 'B') == target
    m.cpu.context_restore(saved)


def mode(m, old, target):
    # Only the request and final state write. Assume intermediate transitions,
    # hardware acknowledgements and clocks completed normally.
    pc = (0x31EA6C, 0x332EF0, 0x333404)[target]
    m.go(pc, pc+12, x19=P, x20=BUS)
    assert (m.reg(0), m.reg(1), m.reg(2)) == (P, BUS, target)
    assert m.get(MODE, 'I') == old
    m.go(0x30C71C, 0x30C728, x22=P, x26=target, x21=target)
    assert m.get(MODE, 'I') == target


def complete(m, target, *, hard=False):
    m.go(0x291294, 0x2912C4, x0=0)
    m.go(0x2912C8, 0x2912E4, x0=0)
    if hard and target:
        m.go(0x2912E8, 0x291330, x0=0)
        assert m.reg(0) == P+0x10
        m.go(0x301BAC, 0x301BB8)
        assert m.reg(0) == 1
        m.go(0x291340, 0x291384)
        m.go(0x26275C, 0x29139C, lr=0x29139C)
        m.go(0x29139C, 0x2913AC)
        m.go(0x26274C, 0x262750)
        m.go(0x2913C4, 0x291474)
    else:
        m.go(0x2912E8, 0x291474, x0=0)
    finish(m, CANARY if hard else target)
    assert m.state() == (0, 0)


def compare(m):
    m.go(0x28FB20, 0x28FDEC)
    m.go(0x28FDF0, 0x28FFE8, x0=0)


def controller_request(m, target, queued=False):
    m.put(THREAD, T1)
    if not queued:
        schedule(m, target, 1-target, retain=True)
    assert (m.get(AP_WORK, 'I'), m.get(AP_SOFT, 'I'), m.get(AP_REPLY, 'I')) == (1, target, 1-target)
    payload = worker(m, target)
    saved = m.cpu.context_save(), m.reg(4)
    assert receive(m, payload, 1-target, target) == 'controller_log'
    return saved


def reply(m, saved, target):
    ctx, out = saved
    m.cpu.context_restore(ctx)
    m.cpu.mem_write(out, bytes(m.cpu.mem_read(REPLY, 8)))
    m.go(0xAE7DD94, 0xAE7DDA4)
    assert m.get(AP_REPLY, 'I') == target and not m.reg(0)
    assert not m.get(AP_WORK, 'I') and m.state() == (0, 0)


def stop(pipe, gain, *, queued=False):
    m = pipe.m
    host = controller_request(m, 0, queued)
    m.go(0x28FB20, 0x28FDEC)
    m.go(0x28FDF0, 0x28FE58, x0=0)
    m.go(0x28FFCC, 0x28FFE8)
    m.go(0x28FFEC, 0x29001C, x0=0)
    m.go(0x25D680, 0x25D684)
    m.go(0x290038, 0x290634)
    assert m.reg(2) == 5408
    m.go(0x290638, 0x290648)
    ctx = m.cpu.context_save()
    m.go(0x31EA00, 0x31EA20, x19=P, x20=BUS)
    assert (m.reg(21), m.reg(0)) == (22, BLM)
    # The last successful enable already cleared the quiesce flag.
    assert not m.get(ACK, 'B')
    m.go(0x2D81F4, 0x2D8274, x0=1, x19=BLM, x20=BUS)
    assert m.mask() == 0x1FB
    mode(m, 4, 0)
    m.go(0x3073CC, 0x3073D8, x0=P)
    assert m.reg(0) == 0
    m.go(0x31EBF0, 0x31ED38)
    m.cpu.context_restore(ctx)
    m.go(0x29065C, 0x29066C)
    m.go(0x3073CC, 0x3073D8, x0=P)
    m.go(0x29082C, 0x290838)
    assert not m.get(ACK, 'B')
    m.cpu.mem_write(MESSAGE+8, struct.pack('<III', 17, 15, 0))
    m.go(0x2CA600, 0x2CA648, x0=BLM, x1=MESSAGE, sp=S-0x4000)
    assert m.reg(2) == 4969
    m.go(0x2CA64C, 0x2CA694)
    assert m.get(ACK, 'B') == 1 and power(m) == (1, 0, 0, 1, 1, 0, 2, 1)
    probe(m, gain)
    m.go(0x290A04, 0x290A24, x0=1)
    assert m.reg(2) == 4160

    m.cpu.context_restore(ctx)
    m.go(0x290B88, 0x27F918)
    m.go(0x27F918, 0x27FAE4)
    assert (m.reg(0), m.reg(1), m.reg(2)) == (P, BUS, 0)
    m.go(0x316294, 0x3162C8, sp=S)
    m.go(0x3162D8, 0x3162F0)
    m.go(0x3162F4, 0x316318, x0=0)
    m.go(0x316330, 0x262A08, x0=0)
    assert (m.reg(20), m.reg(21)) == (P, 0)
    m.go(0x28E640, 0x28E644)
    m.go(0x262A20, 0x262CB8)
    for i in range(2):
        inner = m.cpu.context_save()
        obj = module(m, pipe.config[0])
        m.cpu.context_restore(inner)
        assert obj == BLM
        if i == 0:
            m.go(0x262CD4, 0x262CE0, x0=obj)
    m.go(0x262CF8, 0x262D08, x0=obj)
    assert (m.reg(0), m.reg(1), m.reg(2)) == (BLM, BUS, 0)
    m.go(0x2CA6A4, 0x2CA6E8, sp=S, lr=0x262D24)
    if m.get(BLM+0x2C3A0, 'B') & 1:
        m.go(0x2CA6EC, 0x2CA750, x0=1)
    else:
        m.go(0x2CA6EC, 0x2CA7A8, x0=1)
        m.go(0x2CA7C0, 0x2CA750, x0=0)
    m.go(0x2CA750, 0x2CB580)
    assert m.reg(0) == P+0x10
    m.go(0x2CB598, 0x2CB5B0)
    m.go(0x2FD2DC, 0x2CB234, lr=0x2CB5B8)
    assert m.reg(0) == HAL
    m.go(0x2CB244, 0x2CB250)
    m.go(0x2B1ED4, 0x2B1F60, lr=0x2CB258)
    m.go(0x2B1F68, 0x2B1F78)
    m.cpu.ctl_flush_tb()
    execute(m.cpu, 0x2B1838, 0x2CB258, lr=0x2B1F7C)
    assert power(m) == (1, 0, 0, 1, 0, 0, 0, 1)
    m.go(0x2CB274, 0x2CB32C)  # mailbox work treated as complete
    assert not m.active()
    probe(m, gain)
    m.cpu.context_restore(ctx)
    device(m, 0)
    m.go(0x291A94, 0x2910FC)
    m.go(0x297424, 0x2974C4)
    m.go(0x291114, 0x29113C)
    m.go(0x291168, 0x291234)
    probe(m, gain)
    complete(m, 0)
    reply(m, host, 0)
    assert power(m) == (1, 0, 0, 0, 0, 0, 0, 0)


def hardware(m, gain, target):
    # IOService argument non-null, omit optional AP callback before setPowerState.
    m.put(THREAD, T1)
    m.go(0xAE69FD0, 0xAE69FFC, x0=AP, x1=target, x2=AP, sp=HOST_SP)
    m.go(0xAE6A058, 0xAE7DD64)
    m.go(0xAE7DD74, 0xAE7DD90)
    assert (m.reg(1), m.reg(3), m.reg(5)) == (int.from_bytes(b'A535', 'big'), 16, 8)
    payload = bytes(m.cpu.mem_read(m.reg(2), 16))
    assert struct.unpack_from('<Q5B', payload) == (target, 1, 0, 0, 1, 1)
    m.put(REPLY, CANARY, 'I')  # hard requests leave the soft-state word alone
    begin(m, payload, target, hard=True)
    m.go(0x28F884, 0x28F8EC, x0=0)
    m.go(0x28F8F0, 0x28F938, x0=0)
    m.go(0x28F94C, 0x28F958, x0=0)
    m.go(0x28F95C, 0x28F990, x0=0)
    m.go(0x261A0C, 0x261A10)
    m.go(0x28F9A8, 0x28F9F4)
    m.go(0x28F9F8, 0x28FA4C, x0=1)
    m.go(0x28FA50, 0x28FA88)
    m.go(0x3073CC, 0x3073D8, x0=P)
    m.go(0x28FAA0, 0x28FB1C)
    fields = [m.get(STACK-0x200+i*8) for i in range(5)]
    assert m.reg(2) == 5280 and fields == [target, 1, 0, 0, 0]
    probe(m, gain)
    compare(m)
    m.go(0x28FFEC, 0x2910FC, x0=0)
    m.go(0x297424, 0x2974C4)
    m.go(0x291114, 0x291280)
    complete(m, target, hard=True)
    assert power(m) == (target, 0, 0, 0, 0, 0, 0, 0)
    return fields


def truth_table(m):
    # At the compare only. A non-null swap is a counterfactual, not an
    # assertion that it survives the earlier work drains in begin().
    rows = []
    for eligible, soft, pending in product(range(2), repeat=3):
        m.put(SOFT, soft, 'I')
        m.put(PENDING, AP+0x9000 if pending else 0)
        m.go(0x28FAC0, 0x28FB1C, x19=D, x23=eligible, x27=D+0x430C,
             x28=D+0x60ED, sp=STACK)
        assert m.reg(22) == (eligible and (soft or pending))
        rows.append((eligible, soft, pending, m.reg(22)))
    return rows


def audit():
    lab = Lab()
    check(lab)
    pipe, gain = ready(lab)
    m = pipe.m
    writes = []

    def record(cpu, access, address, size, value, _):
        writes.append((cpu.reg_read(UC_ARM64_REG_PC), address, value))

    watched = [ACTIVE, USER+0x1C, BLM+0x1D0, MODE, DEVICE, TIME, SOFT, HARD, CTRL]
    hooks = [m.cpu.hook_add(uc.UC_HOOK_MEM_WRITE, record, begin=p, end=p) for p in watched]
    stop(pipe, gain)
    transition = len(writes)
    fields = [hardware(m, gain, target) for target in (0, 1)]
    for h in hooks:
        m.cpu.hook_del(h)
    assert writes[:transition] == [
        (0x28F918, SOFT, 0), (0x30C71C, MODE, 0), (0x290660, CTRL, 0),
        (0x27F914, TIME, 0), (0x2CB328, ACTIVE, 0), (0x284488, DEVICE, 0)]
    assert writes[transition:] == [(0x28F8BC, HARD, 0), (0x28F8BC, HARD, 1)]
    assert m.mask() == 0x1FB and m.valid and not gain.actions and not m.receipts
    return dict(hard_5280=fields, post_resume=power(m), write_sites=[hex(pc) for pc, *_ in writes],
                pending=hex(m.mask()),
                compare_only=truth_table(m))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
