"""J604 26D5036l. Two fresh requests in one synthetic DCP receive batch.

Run the callback, worker wakeups, ready list, selection and tag dispatch.
Supply empty queues, equal initial priorities, no intervening dispatch,
successful service calls and an ordered input buffer. Local Unicorn only.
"""
from itertools import permutations
import json

import unicorn as uc

import j604_macos_exit_window_send as send
import j604_macos_loader_channels as ch
from j604_macos_notify_wait import RPC, POOL, busy, slot_at, lane_at
from j604_bcal_gate import image, D, THREAD, T1, T2, POWER, BLOCK, verify
from j604_bcal_gate_preflight import Probe

Q, LINK, CTX, BUF = 0xB1A260, 0x8A80D0, D+0x68000, D+0x69000
BG, MSG, RECEIVER = D+0x7F000, D+0x70000, D+0x6C000


def check(d):
    verify(d, {
        0x33773C: 'mov w4, #0x10', 0x329D4: 'mov w21, w4', 0x32A34: 'mov w5, w21',
        0x2C308: 'mov w20, w5', 0x2C3D0: 'strb w20, [x19, #0x29]',
        0x2C3D4: 'strb w20, [x19, #0x28]', 0x2EC60: 'adrp x16, #0x2e000',
        0x2EC64: 'add x16, x16, #0xd0c', 0x2EC70: 'stp x16, x19, [sp]',
        0x2ED30: 'mov w9, #8', 0x2ED50: 'str w9, [sp, #0xc]',
        0x2ED5C: 'blraaz x8', 0x2EDE0: 'blraaz x8', 0x2D6D0: 'bl #0x2c6a0',
        0x2CA24: 'cmp w9, w8', 0x2CA28: 'b.ls #0x2ca34',
        0x1D2C0: 'str x12, [x8, #0x88]',
    })


def setup(d, a, b):
    m = Probe(d)
    for page in (0x1D, 0x2C, 0x2D, 0x2E, 0x2F, 0x32, 0x19F, 0x1A0, 0x1A1,
                 0x1A2, 0x1F2, 0x1F5, 0x276, 0x2CB, 0x2D8, 0x337, 0x381,
                 0x382, 0x383, 0x384, 0x399, 0x3AE, 0x38C, 0x86D):
        p = page << 12
        if not any(lo <= p <= hi for lo, hi, _ in m.cpu.mem_regions()):
            m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            m.cpu.mem_write(p, d[p:p+4096])
    for p in (0xB2F000, 0xB33000, T1, T2):
        m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m.put(T1+0x10, 723)
    m.go(0x337614, 0x337640, x21=0, x22=0)
    assert m.reg(0) == POOL
    m.go(0x337644, 0x337690, x0=0)
    m.go(0x3376BC, 0x3376E4)
    m.go(0x3377B4, 0x337860)
    assert m.get(RPC+0x50) == POOL
    m.go(0x1A11E0, 0x1A1204, x19=RPC, x0=MSG)
    m.put(RPC+0x48, 0x40, 'I')
    m.put(0xB33384, 1, 'B')
    ch.dcp_start(m, a, b)
    for i in range(4):
        assert m.get(slot_at(4+i)+0x58) == lane_at(4+i)
        m.put(slot_at(4+i)+0x18, MSG+0x1400*i)
    m.put(Q+8, Q)
    m.put(LINK, 1, 'I')
    m.put(LINK+8, CTX+0x40)
    m.put(CTX+0x40, CTX)
    m.put(CTX+0x10, CTX+0x100)
    m.put(CTX+0x18, CTX+0x200)
    m.put(CTX+0x2C, 0x37, 'I')
    m.put(CTX+0x200+2*(0x37-0x12), 1, 'H')
    m.go(0x33769C, 0x2F030, x21=RPC, sp=BG)
    assert m.get(CTX+0x108) & 0xFFFFFFFF == 0x1A1B38 and m.get(CTX+0x110) == RPC
    return m


def batch(d, packets, order, yielded=False):
    """packets[tag] = (slot index, wire, header). order is supplied at receive."""
    assert set(packets) == set(order) == set(send.TAGS) and len(order) == 2
    a, b = (packets[tag][0] for tag in send.TAGS)
    assert a != b and {a, b} <= set(range(4))
    m = setup(d, a, b)
    rows = []
    for tag in order:
        i, wire, header = packets[tag]
        lane, t = lane_at(4+i), T1 if i == a else T2
        m.put(THREAD, t)
        m.go(0x2C3D0, 0x2C3D8, x19=t, x20=16)
        m.go(0x2D844, 0x2D864, x19=lane+0x18)
        m.go(0x2D8D4, 0x2D8F8, x1=lane+0x18, x2=0, sp=BG-0x300-0x40*i)
        assert m.get(lane+0x18) == t and m.get(t+0x2A, 'B') == 3
        rows.append((i, t, tag, wire, header))

    # Supply the service's return buffer. The callback resolves each wire
    # index and wakes its actual waiter. No thread switch between records.
    for j, (_, _, _, wire, _) in enumerate(rows):
        m.put(BUF+16*j, wire)
        m.put(BUF+16*j+8, 0x37, 'I')
    m.put(THREAD, RECEIVER)
    m.put(RECEIVER+0x28, 16, 'B')
    m.put(BUF-4, 2, 'I')
    m.go(0x2ED6C, 0x2EDC0, sp=BUF-16, x23=BUF, x19=CTX)
    for j, (i, t, _, wire, _) in enumerate(rows):
        assert m.reg(20) == BUF+16*j and m.reg(21) == CTX+0x100
        m.go(0x2EDD8, 0x2D6A8)
        assert m.reg(0) == lane_at(4+i)+0x18 and m.get(slot_at(4+i)+0x48) == wire
        m.go(0x2D6AC, 0x2D6E0, x0=0)
        assert m.get(Q+8) == t and m.get(t+0x2A, 'B') == 0 and m.reg(20) == 0
        m.go(0x2D6E4, 0x2D704)
        m.go(0x1A1BE8, 0x1A1BFC)
        assert m.reg(0) == 1
        m.go(0x2EDE4, 0x2EDF0)
        m.go(0x2EDF4, 0x2EDC0 if not j else 0x2EE34)

    i, t, tag, wire, header = rows[0]
    assert m.get(Q) == t and m.get(t) == rows[1][1] and m.get(0xB1A150) == 1 << 16
    m.go(0x1D260, 0x1D2C4)
    assert m.get(THREAD) == t
    m.go(0x1D260, 0x1D2D0)
    assert m.get(THREAD) == t
    if yielded:
        # Counterfactual rotation. No claim that either handler asks for it.
        m.go(0x2D488, 0x2D4D4)
        assert m.get(Q) == rows[1][1] and m.get(Q+8) == t
        m.go(0x1D260, 0x1D2C4)
        i, t, tag, wire, header = rows[1]
        assert m.get(THREAD) == t
    worker(m, packets, tag, BG)
    assert m.state() == (0, 0)
    return m, tag


def worker(m, packets, tag, sp):
    i, wire, header = packets[tag]
    t = T1 if tag == 'A535' else T2
    lane = lane_at(4+i)
    assert m.get(THREAD) == t and m.get(lane) == t
    m.go(0x32818, 0x19FD74, x19=lane, x20=lane+0x18, x23=lane+0x30, x25=1, sp=sp)
    assert busy(m, POOL) == (0, 0) and busy(m, lane) == (t, 2)
    m.go(0x19FD74, 0x19FBE8)
    assert m.reg(0) == (wire >> 16) & 65535 == 0 and m.reg(1) == 12
    m.cpu.mem_write(m.get(slot_at(4+i)+0x18), header)
    m.go(0x19FDE4, 0x1A08D4)
    assert m.reg(24) & 0xFFFFFFFF == send.TAGS[tag][2]
    m.go(0x1A08D8, 0x1A0914)
    assert (m.reg(3), m.reg(5)) == send.TAGS[tag][:2]


def audit():
    d, k = image(), send.kc.boot_image()
    check(d)
    counts = [0, 0]
    for a, b in permutations(range(4), 2):
        packets = {}
        # Vary the other occupied slots to force each ordinary host choice.
        for i, tag in zip((a, b), send.TAGS):
            host = send.make(d, k)
            for j in range(i):
                host.put(send.slot(j)+0x60, 1, 'I')
            _, packet = send.begin(host, i, tag)
            packets[tag] = (i, *packet)
        for order in permutations(send.TAGS):
            for yielded in (False, True):
                m, tag = batch(d, packets, order, yielded)
                assert tag == order[int(yielded)]
                # Direct lock-only control, omitting the handler's own work.
                m.enter(POWER if tag == 'A535' else BLOCK, m.get(THREAD))
                assert m.state() == (T1 if tag == 'A535' else T2, 1)
                counts[int(yielded)] += 1
    assert counts == [24, 24]
    return dict(first_selected=counts[0], second_after_forced_rotation=counts[1],
                live_delivery=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
