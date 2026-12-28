"""J604 26D5036l. Does a repeated request for on cycle the backlight?

Host and DCP code slices, synthetic AP and display, one in-memory reply.
No device I/O. No work queues, transport, external notifications or power
changes are performed. Stop changed-state controls at the controller log.
"""
import json
import struct

import unicorn as uc

from bcal_boot_order_static import DISPLAY, MAIN, SECONDARY, slot, verify
from bcal_hibernate_static import BASE as KC, inspect, stub, verify as host_verify
from j604_bcal_gate import D, G, L, P, T1, THREAD
from j604_bcal_gate_outcomes import REJECT
from j604_first_gain_gate import Timed
from j604_first_lid import FRAME, OPTIONS, STORAGE, lid
from j604_first_link import setup, construct
from j604_first_origin import STACK
from j604_first_pipe import ACTIVE, TIME, BLM
from j604_first_serial import BASE, INPUT, REPLY
from j604_ucal_neutral import Children
from j604_ucal_panel import Lab, SIZE

AP = BASE+0x30000
HOST_SP = AP+0xB000
AP_SOFT, AP_REPLY, AP_WORK = AP+0x37C, AP+0x380, AP+0x190
HARD, SOFT, CTRL = D+0x472C, D+0x4730, D+0x4734


def check(lab):
    k, d = lab.host, lab.d
    sym, _ = inspect(k)
    assert sym[0xC46AF40] == '_OSBitAndAtomic'
    for pc, target in ((0xAE8E5E4, 0xC46AF40), (0x9B3FF1C, 0xAE6A37C),
                       (0xAE8EBF4, 0xAEA0BEC), (0xAE8ED04, 0xAE941F4)):
        stub(k, pc, target)
    host_verify(k, {
        0xAE970F4: 'mov w1, w19', 0xAE9711C: 'mov x2, #0', 0x9B309D4: 'mov x19, x1',
        0x9B30BC8: 'bl #0x9b3ff1c', 0xAE6A390: 'add x16, x16, #0x128',
        0xAE6A1C4: 'bl #0xae7de70', 0xAE6A1CC: 'bl #0xae7df3c',
        0xAE6A25C: 'str w20, [x21, #0x37c]', 0xAE6A280: 'str w8, [x21, #0x190]',
        0xAE6A2DC: 'add x16, x16, #0x234', 0xAE6A304: 'bl #0xae8ebf4',
        0xAE78260: 'add x16, x16, #0x304', 0xAE78280: 'bl #0xae8ed04',
        0xAE78354: 'ldr w20, [x19, #0x37c]', 0xAE783C0: 'bl #0xae8e5e4',
        0xC46AF48: 'ldclr w8, w0, [x1]', 0xAE78478: 'bl #0xae7dd04',
        0xAE7DD90: 'blraa x8, x16', 0xAE7DD9C: 'str w8, [x19]',
    })
    for table, off, target, tag in (
        (DISPLAY, 0x818, 0x28F218, 0x2A95), (MAIN, 0xAD0, 0x2604A0, 0x2D59),
        (SECONDARY, 0x4B0, 0x25D680, 0x28AF), (MAIN, 0xBC8, 0x3073CC, 0xA6F1),
        (DISPLAY, 0x378, 0x2975D4, 0xF0D6), (DISPLAY, 0xB10, 0x28C6CC, 0x8A2B),
        (DISPLAY, 0xB18, 0x28C6B0, 0xCBDF), (DISPLAY, 0x590, 0x294854, 0x1F31)):
        slot(d, table, off, target, tag)
    verify(d, {
        0x1F2770: 'bl #0x1edd0c', 0x1EDDD4: 'bl #0x1ece4c',
        0x1ECF24: 'blraa x8, x16', 0x1ECF2C: 'mov w8, #0x4730',
        0x28F390: 'bl #0x291af4', 0x28F8E0: 'cmp w24, w23', 0x28F910: 'b #0x2912dc',
        0x28F918: 'str w24, [x27, #0x424]', 0x28FB1C: 'bl #0x30938',
        0x291648: 'blraa x8, x16', 0x294854: 'ldr x8, [x0, #0x65a0]',
    })


def fixture(lab, active):
    pipe, gain = setup(lab, active)
    m = pipe.m
    construct(m, 'ioav')
    for buf, base, pages in (
            (lab.host, KC, (0x9B30, 0xAE6A, 0xAE78, 0xAE7D, 0xC46A)),
            (lab.d, 0, (0x1F2, 0x28F, 0x261, 0x1EC, 0x28C, 0x291, 0x294, 0x1DE,
                        0x25D, 0x307, 0x290, 0x39A))):
        for page in pages:
            p = page << 12
            if not any(a <= p <= b for a, b, _ in m.cpu.mem_regions()):
                m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
                m.cpu.mem_write(p, buf[p-base:p-base+4096])
    m.cpu.mem_map(AP, 0xC000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m.put(THREAD, T1)
    m.put(AP+0x384, 1, 'I')
    m.put(AP+0x178, AP+0x6000)
    m.go(0x28ED8C, 0x28ED9C, x19=D, x22=D+0x6000)
    assert [m.get(p, 'I') for p in (HARD, SOFT, CTRL)] == [1, 1, 1]
    return pipe, gain


def schedule(m, target, initial, *, retain=False, on_wait=None):
    # No companion tile. For continuous trials keep
    # both the prior API target and the actual A535 reply.
    if not retain:
        m.put(AP_SOFT, 1-target, 'I')
        m.put(AP_REPLY, initial, 'I')
    assert m.get(AP_REPLY, 'I') == initial
    m.go(0x9B309D0, 0x9B309E8, x0=AP, x1=target, x2=0, sp=HOST_SP)
    assert not m.get(AP+0x87D8) and not m.get(AP+0x8800, 'B')
    m.go(0x9B30A38, 0x9B30BC8)
    m.go(0xAE6A37C, 0xAE6A398)
    assert [m.reg(i) for i in (16, 2, 3)] == [0xAE6A128, target, 0]
    if on_wait is None:
        m.go(0xAE6A128, 0xAE6A198, x0=AP, x1=target, x2=0, sp=HOST_SP)
    else:
        m.go(0xAE6A128, 0xAE6A170, x0=AP, x1=target, x2=0, sp=HOST_SP)
        assert m.get(AP_WORK, 'I') == 1 and (m.reg(1), m.reg(2)) == (AP_WORK, 2)
        saved = m.cpu.context_save()
        on_wait()
        m.cpu.context_restore(saved)
        assert not m.get(AP_WORK, 'I')
        m.go(0xAE6A174, 0xAE6A198, x0=0)
    m.go(0xAE6A1B8, 0xAE6A1C4)
    assert m.reg(1) == 1 and m.get(AP_WORK, 'I') == 0
    saved = m.cpu.context_save()
    lid(m, m.get(AP_REPLY, 'I'), 4, b'A540', retain=retain)
    shared = m.get(REPLY, 'B')
    m.cpu.context_restore(saved)
    # The worker is queued after the lid handling on this path. Skip trace
    # strings, idle assertions and the scheduler itself.
    m.go(0xAE6A1D0, 0xAE6A1E0, x0=shared)
    m.go(0xAE6A1E4, 0xAE6A210)
    m.go(0xAE6A25C, 0xAE6A288)
    assert m.get(AP_WORK, 'I') == 1 and m.get(AP_SOFT, 'I') == target
    m.go(0xAE6A2BC, 0xAE6A2D0)
    m.go(0xAE6A2D4, 0xAE6A2E4)
    assert m.reg(16) == 0xAE78234
    m.go(0xAE6A2E8, 0xAE6A304)
    assert [m.reg(i) for i in (3, 4, 5)] == [AP, target, 0]


def worker(m, target):
    # Invoke the selected scheduler and command-gate callbacks by hand.
    m.go(0xAE78234, 0xAE78268, x0=AP, x1=target, x2=0, sp=HOST_SP)
    assert m.reg(16) == 0xAE78304
    m.go(0xAE7826C, 0xAE78280)
    m.go(0xAE78304, 0xAE78378 if target else 0xAE783B8, x0=AP, x1=0,
         x2=m.reg(3), x3=m.reg(4), sp=HOST_SP)
    if target:
        m.go(0xAE78394, 0xAE783B8)
    assert (m.reg(20), m.reg(21), m.reg(23)) == (target, 0, 0)
    m.go(0xAE783B8, 0xAE783C0)
    assert (m.reg(0), m.reg(1)) == (0, AP_WORK)
    was_pending = m.get(AP_WORK, 'I')
    m.go(0xC46AF40, 0xC46AF4C)
    assert not m.get(AP_WORK, 'I') and m.reg(0) == was_pending
    if not was_pending:
        m.go(0xAE783C4, 0xAE78570)
        return None
    m.go(0xAE783C4, 0xAE78404)
    m.go(0xAE7842C, 0xAE78458 if target else 0xAE78438)
    m.go(0xAE78458, 0xAE7DD64)
    m.go(0xAE7DD74, 0xAE7DD90)
    assert m.reg(1) == int.from_bytes(b'A535', 'big') and (m.reg(3), m.reg(5)) == (16, 8)
    assert m.reg(19) == AP_REPLY
    payload = bytes(m.cpu.mem_read(m.reg(2), 16))
    assert struct.unpack_from('<Q5B', payload) == (target, 0, 0, 0, 0, 0)
    return payload


def while_unlocked(m, site, replay, raw):
    """Model completion of older work with BLM otherwise undisturbed."""
    ticket = site == 'ticket'
    if ticket:
        assert (m.reg(0), m.reg(1)) == (L, D+0x6364)
        start, register, drop, wait, resume, done = (0x32C54, 0x32C8C, 0x32C90,
                                                    0x32CA4, 0x32CA8, 0x32CC0)
    else:
        assert (m.reg(0), m.reg(1)) == (G, D+0x6370)
        start, register, drop, wait, resume, done = (0x32CC4, 0x32D30, 0x32D40,
                                                    0x32D54, 0x32D60, 0x32D88)
    outer = m.cpu.context_save()
    if not ticket:
        m.go(0x27D794, 0x27D7A4, x21=G, x22=D+0x6370)
    assert m.reg(0) == L and m.state() == (T1, 1)
    m.go(start, register, sp=STACK-0x400)
    m.go(drop, wait)
    assert m.state() == (0, 0) and m.reg(21) == 1
    saved = m.cpu.context_save()
    assert replay.query(raw, padded=True) == 'replayed'
    if ticket:
        m.go(0x28C6DC, 0x28C6F4, x0=D)
    else:
        m.put(D+0x4288, 0)
    m.cpu.context_restore(saved)
    m.put(THREAD, T1)
    m.go(resume, done)
    assert m.state() == (T1, 1)
    m.cpu.context_restore(outer)


def begin(m, payload, target, site=None, during=None, *, hard=False):
    """A535 dispatch through the existing-work checks, before the new state."""
    m.put(OPTIONS+0x28, STORAGE)
    m.put(OPTIONS+0x30, 16, 'I')
    m.put(OPTIONS+0x34, 0, 'I')
    m.cpu.mem_write(INPUT, payload)
    m.go(0x1F1648, 0x1F1D4C, x0=int.from_bytes(b'A535', 'big'))
    assert m.reg(16) == 0x1F26A8
    m.go(m.reg(16), 0x1EDD2C, x0=FRAME, x1=OPTIONS, x2=INPUT,
         x3=len(payload), x4=REPLY, x5=8, sp=STACK)
    # Omit clock query. Continue with actual lock, work record and flags.
    m.go(0x1EDD38, 0x1EDD3C)
    m.go(0x1EDD44, 0x1EDD5C)
    m.go(0x1EDD60, 0x1ECF08)
    desc = m.reg(24)
    assert m.state() == (T1, 1) and m.reg(19) == (0 if hard else REPLY)
    expected = (0, target, 1, 0, 1, 1, 0, 1) if hard else (1, 0, 0, target, 1, 1, 0, 0)
    assert struct.unpack('<4I4B', m.cpu.mem_read(desc, 20)) == expected
    m.go(0x1ECF18, 0x1ECF24)
    assert (m.reg(0), m.reg(1), m.reg(2)) == (D, desc, 0)
    m.go(0x28F218, 0x28F270)
    assert m.reg(0) == P
    m.go(0x2604A0, 0x2604A4)
    m.go(0x28F288, 0x28F2A8)
    m.go(0x25D680, 0x25D684)
    m.go(0x28F2C0, 0x28F330)
    m.go(0x28F340, 0x28F34C)
    m.go(0x3073CC, 0x3073D8, x0=P)
    m.go(0x28F350, 0x28F358)
    if site == 'ticket':
        m.put(D+0x636C, 0, 'I')
        m.go(0x28F35C, 0x291B54, x0=0)
        m.go(0x291B58, 0x291B74, x0=0)
        during()
        m.go(0x291B78, 0x291B7C)
        m.go(0x291B80, 0x28F3A8, x0=0)
    else:
        m.go(0x28F35C, 0x28F3A8, x0=0)
    assert m.get(D+0x6374, 'I') == 1 and not m.get(D+0x4288)
    m.go(0x28F3AC, 0x28F544, x0=0)
    assert m.reg(0) == D
    m.go(0x2975D4, 0x2975F4)
    if site in ('early_swap', 'late_swap'):
        m.put(D+0x4288, AP+0x9000)
        m.put(AP+0x94AC, 3, 'I')
        m.put(D+0x5AE4, int(site == 'early_swap'), 'B')
        if site == 'early_swap':
            m.go(0x28F55C, 0x28F66C)
            m.go(0x28F67C, 0x28F680)
            m.go(0x28F698, 0x28F6A4)
            during()
            m.go(0x28F6A8, 0x28F720)
            m.go(0x28F724, 0x28F880, x0=0)
        else:
            m.go(0x28F55C, 0x28F778)
            m.go(0x262640, 0x262644)
            m.go(0x28F790, 0x28F7A4)
            m.go(0x3073CC, 0x3073D8, x0=P)
            m.go(0x28F7BC, 0x28F82C)
            m.go(0x28F854, 0x28F860)
            during()
            m.go(0x28F864, 0x28F880)
    else:
        m.go(0x28F55C, 0x28F880)
    assert m.reg(27) == D+0x430C and m.reg(21) == desc and m.reg(20) == 0


def receive(m, payload, initial, target, gain=None, site=None, during=None):
    begin(m, payload, target, site, during)
    m.go(0x28F884, 0x28F8E0, x0=0)
    assert (m.reg(22), m.reg(23), m.reg(24)) == (1, initial, target)
    if gain is not None:
        ctx = m.cpu.context_save()
        gain.access(blocked=True)
        m.cpu.context_restore(ctx)
        m.put(THREAD, T1)
        assert m.state() == (T1, 1)
    if initial != target:
        m.go(0x28F8E0, 0x28F91C)
        assert m.get(SOFT, 'I') == target
        m.go(0x28F920, 0x28F938, x0=0)
        m.go(0x28F94C, 0x28F958, x0=0)
        m.go(0x28F95C, 0x28F990, x0=0)
        m.go(0x261A0C, 0x261A10)
        m.go(0x28F9A8, 0x28F9F4)
        m.go(0x28F9F8, 0x28FA4C if not target else 0x28FA88, x0=1)
        if not target:
            m.go(0x28FA50, 0x28FA88)
        m.go(0x3073CC, 0x3073D8, x0=P)
        m.go(0x28FAA0, 0x28FB1C)
        assert m.reg(2) == 5280
        assert [m.get(STACK-0x200+i*8) for i in range(5)] == [1, 1, initial, target, target]
        return 'controller_log'
    m.go(0x28F8E0, 0x28F8EC)
    m.go(0x28F8F0, 0x2912E4, x0=0)
    assert m.reg(20) == 0 and m.get(SOFT, 'I') == target
    m.go(0x2912E8, 0x291474, x0=0)
    finish(m, target)
    return 'unchanged'


def finish(m, target):
    """Complete the ticket and release the display lock, then check the reply."""
    m.go(0x291478, 0x2914E4, x0=0)
    m.go(0x2914E8, 0x291634, x0=0)
    assert m.reg(0) == D
    m.go(0x28C6CC, 0x28C6FC)
    m.go(0x28C70C, 0x28C714)
    m.go(0x28C6B0, 0x28C6C8)
    m.go(0x28C718, 0x28C748)
    m.go(0x28C758, 0x28C764)
    m.go(0x294854, 0x294898)
    assert m.get(D+0x6374, 'I') == 0 and m.state() == (T1, 1)
    m.go(0x29164C, 0x291670)
    m.go(0x1ECF28, 0x1ECF54)
    assert m.get(REPLY, 'I') == target
    m.go(0x1EDDD8, 0x1EDE28)
    assert m.state() == (0, 0) and not m.reg(0)
    m.go(0x1F2774, 0x1F26DC)
    assert not m.reg(0) and not m.get(OPTIONS+0x34, 'I')
    assert (m.get(REPLY, 'I'), m.get(REPLY+4, 'I')) == (target, 0)


def run(lab, raw, key, active, when):
    pipe, gain = fixture(lab, active)
    m = pipe.m
    schedule(m, 1, 1)
    assert m.get(SOFT, 'I') == m.get(AP_SOFT, 'I') == 1
    assert m.active() == active and m.valid and not gain.actions
    r = Timed(lab, gain, pipe, 'after')
    if when == 'before_worker':
        assert r.query(raw, padded=True) == 'replayed'
        m.put(THREAD, T1)

    accesses, unlocked = [], []

    def record(_, access, address, *args):
        if not unlocked or unlocked[-1] != 'paused':
            accesses.append(address)

    def during():
        unlocked.append('paused')
        while_unlocked(m, when, r, raw)
        unlocked.append('resumed')

    hooks = [m.cpu.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE,
                            record, begin=p, end=p)
             for p in (CTRL, TIME, ACTIVE, BLM+0x1D0)]
    payload = worker(m, 1)
    saved = m.cpu.context_save()
    reply = m.reg(4)
    assert receive(m, payload, 1, 1, gain, when, during) == 'unchanged'
    assert unlocked == ([] if when in ('before_worker', 'after_reply') else ['paused', 'resumed'])
    m.cpu.context_restore(saved)
    m.cpu.mem_write(reply, bytes(m.cpu.mem_read(REPLY, 8)))
    m.go(0xAE7DD94, 0xAE7DDA4)
    assert m.get(AP_REPLY, 'I') == 1 and not m.reg(0)
    assert worker(m, 1) is None  # queue flag was consumed
    for h in hooks:
        m.cpu.hook_del(h)
    assert not accesses and m.active() == active and m.get(CTRL, 'I') == 1
    if when == 'after_reply':
        assert r.query(raw, padded=True) == 'replayed'
    assert gain.actions == [(name, active) for name in ('get', 'set', 'get')]
    assert r.seen == [REJECT if active else 0]
    n = 0 if active else SIZE
    assert m.receipts == [(key, r.seen[0], n, n)]
    assert m.valid == (not active)
    return dict(initial_active=active, query=when,
                blocked_during_compare=True, controller_or_blm_accesses=len(accesses),
                active_at_gain=gain.actions[0][1], status47=hex(r.seen[0]), copied=n)


def changed(lab, initial):
    # Isolate the soft request. Keep hardware request and timing permission
    # nonzero. Stop before any actual controller action on the changed path.
    target = 1-initial
    pipe, _ = fixture(lab, initial)
    m = pipe.m
    m.put(CTRL, initial, 'I')
    schedule(m, target, initial)
    assert receive(m, worker(m, target), initial, target) == 'controller_log'
    return dict(soft_from=initial, soft_to=target, diagnostic=5280)


def audit():
    lab = Lab()
    check(lab)
    records = Children(lab.cases).records()
    cases = []
    for active in (1, 0):
        for when in ('before_worker', 'ticket', 'early_swap', 'late_swap', 'after_reply'):
            a, b = [run(lab, records[k], k, active, when) for k in 'AB']
            assert a == b
            cases.append(b)
    return dict(original_and_zeroed=cases, trials=2*len(cases),
                changes=[changed(lab, n) for n in (0, 1)])


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
