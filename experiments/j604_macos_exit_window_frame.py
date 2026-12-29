"""J604 26D5036l. From one reserved swap to a synthetic first factory 47.

Read-only staged DCP. No real framebuffer, panel values, host calls or timers.
"""
import json

import unicorn as uc

from bcal_boot_order_static import DISPLAY, MAIN, slot, verify
from j604_bcal_gate import BLOCK, POWER, D, L, G, THREAD, P, T1, T2, image
from j604_macos_exit_window import HEAD, FRAME, PENDING, SP, complete
from j604_macos_exit_window_eligibility import (
    machine, STARTED, enter_swap, eligible, transition, check as check_selection,
)
from j604_macos_exit_window_order import (
    ACTIVE, BLM, VALID, MAN, prepare, submit, drop, registered, mode_call,
)
from j604_macos_exit_window_drain import AOT, prop
from j604_macos_swap_queue import signal, worker

RESERVED = D+0x42A0
STATUS = FRAME+0x4AC
SENDER = T2+0x10000


def fresh(d):
    m = machine(d)
    for page in (0x2CF, 0x2D8, 0x2CB, 0x1E6, 0x1E1, 0x8A3, 0x1EC, 0x280,
                 0x307, 0x1F2, 0x262, 0x25D, 0x1E0):
        p = page << 12
        m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.cpu.mem_write(p, d[p:p+4096])
    registered(d, m=m)
    m.go(0x2679F8, 0x1A31EC, x19=P, x21=MAN, sp=SP)
    m.go(0x1A31F0, 0x1A3234, x0=AOT)
    m.go(0x1A3270, 0x1DD39C)
    assert m.get(AOT+0x18, 'H') == 227 and not m.get(AOT+0x40, 'B')
    prepare(m)
    assert submit(m, 1) == 'accepted'
    m.put(ACTIVE, 1, 'B')
    assert not m.get(HEAD) and not m.get(PENDING)
    return m


def enqueue(m, held=0):
    # One reserved ordinary frame, no layers, matching completion fields.
    m.put(RESERVED, FRAME)
    m.put(RESERVED+8, FRAME+0xD88)
    m.put(FRAME+0xD90, RESERVED)
    m.put(FRAME+0x474, 7, 'I')
    m.put(THREAD, SENDER)
    m.go(0x1E8308, 0x1E851C if held else 0x1E8648, x19=D, x20=FRAME, x24=THREAD-0x88, sp=SP)
    if held:
        assert m.reg(0) == L+8 and m.state() == (T1, held)
        assert m.get(RESERVED) == FRAME and not m.get(HEAD) and not m.get(PENDING)
        return
    assert m.state() == (SENDER, 1)
    m.go(0x1E8668, 0x1E89DC)
    m.go(0x1E1C30, 0x1E1C34)
    m.go(0x1E89F4, 0x1E8A1C)
    assert m.get(HEAD) == FRAME and m.get(STATUS, 'I') == 1
    assert not m.get(RESERVED) and not m.get(PENDING)
    m.go(0x2973BC, 0x1AC064)
    prop(m)
    assert not m.reg(0)
    m.go(0x2973E8, 0x297420)
    m.go(0x1E8A34, 0x1E8A48)
    caller = m.cpu.context_save()
    signal(m)
    m.cpu.context_restore(caller)
    m.go(0x1E8A60, 0x1E88F0)
    m.go(0x1E8360, 0x1E8394)
    assert m.state() == (0, 0) and not m.get(PENDING)


def select_worker(m):
    worker(m, 0)
    saved = m.cpu.context_save()
    enter_swap(m)
    assert eligible(m)
    m.cpu.context_restore(saved)
    m.go(0x28961C, 0x289630)
    assert not m.get(D+0x6598, 'I')
    # Assume this was the last job in the work loop.
    m.go(0x328CC, 0x328D8, x19=L)
    assert m.state() == (0, 0)


def power(m):
    # Ordinary power-off payload with zero companion bits. Run the wire
    # argument loads, lock, descriptor builder, ticket and both wait tests.
    m.go(0x1F2748, 0x1F276C, x2=D+0x41000)
    m.go(0x1EDD44, 0x1EDD5C)
    outer = m.enter(POWER, T1)
    m.go(0x1ECE4C, 0x1ECF08)
    m.go(0x1ECF18, 0x1ECF24)
    desc = m.reg(1)
    assert m.get(desc+0x11, 'B') == 1 and not m.get(desc+0x12, 'B')
    m.go(0x28F218, 0x28F270)
    m.go(0x2604A0, 0x2604A4)
    m.go(0x28F288, 0x28F2A8)
    m.go(0x25D680, 0x25D684)
    m.go(0x28F2C0, 0x28F330)
    m.go(0x28F340, 0x28F34C)
    m.go(0x3073CC, 0x3073D8)
    m.go(0x28F350, 0x28F358)
    m.go(0x28F35C, 0x28F3A8, x0=0)
    assert m.get(STARTED, 'I') and m.reg(22) == G
    m.go(0x28F3AC, 0x28F544, x0=0)
    m.go(0x2975D4, 0x1AC064)
    prop(m)
    assert not m.reg(0)
    m.go(0x28F55C, 0x28F768 if m.get(PENDING) else 0x28F86C)
    assert m.state() == (T1, 1)
    if m.get(PENDING):
        m.go(0x262640, 0x262644)
        m.go(0x28F790, 0x28F7A4)
        m.go(0x3073CC, 0x3073D8)
        m.go(0x28F7BC, 0x28F82C)
        m.go(0x28F854, 0x28F860)
        wait = m.cpu.context_save()
        paused = drop(m, T1, 1, D+0x6370)
        return outer, (wait, paused)
    return outer, None


def stop(m, outer):
    # No early return in the backlight stop method; its child calls succeed.
    assert m.state() == (T1, 1)
    m.go(0x2CB168, 0x2CB21C, x0=BLM, x2=0, sp=SP)
    m.go(0x2CB324, 0x2CB32C)
    assert not m.get(ACTIVE, 'B')
    m.leave(POWER, T1, outer)
    assert m.state() == (0, 0)


def finish_frame(m, wait_pair):
    wait, paused = wait_pair
    # External completion runs with the display lock and wakes the waiter.
    # Reuse only the lock/unlock fragments, stopping before the power call.
    ctx = m.enter(POWER, SENDER)
    complete(m, 1)
    m.leave(POWER, SENDER, ctx)
    assert m.state() == (0, 0)
    m.put(THREAD, T1)
    m.cpu.context_restore(paused)
    m.go(0x32D60, 0x32D88)
    assert m.state() == (T1, 1)
    m.cpu.context_restore(wait)
    m.go(0x28F864, 0x28F86C)
    assert not m.get(PENDING)


def trial(d, order, first=False):
    m = fresh(d)
    if order == 'mode':
        enqueue(m)
    mode_call(m, switch=transition)
    assert m.get(P+0x3EB0, 'I') == 2 and m.state() == (0, 0)
    if order in ('event', 'worker'):
        enqueue(m)
    if order == 'worker':
        select_worker(m)
    chosen = order in ('mode', 'worker')
    if chosen:
        assert m.get(PENDING) == FRAME and m.get(STATUS, 'I') == 2
        # Assume successful dispatch, no completion yet.
        m.go(0x280FC4, 0x280FE8, x19=D, sp=SP)
        assert m.get(STATUS, 'I') == 3
    else:
        assert not m.get(PENDING)
    if order == 'before_power':
        assert submit(m, 2) == 'rejected'
        return 'rejected_before_power'
    outer, wait = power(m)
    assert bool(wait) == chosen
    if order == 'event':
        worker(m, 1)
        assert m.get(HEAD) == FRAME and not m.get(PENDING)
    if wait:
        if first:
            assert submit(m, 2) == 'rejected' and not m.get(VALID, 'B')
        finish_frame(m, wait)
    if not first:
        m.enter(BLOCK, T2, blocked=True)
        assert m.state() == (T1, 1) and m.get(VALID, 'B')
    stop(m, outer)
    if first:
        assert not m.get(VALID, 'B')
        return 'rejected_during_wait'
    assert submit(m, 2) == 'accepted'
    return 'accepted_after_stop'


def audit():
    d = image()
    check_selection(d)
    for table, off, target, tag in (
        (DISPLAY, 0x228, 0x1E7D5C, 0x6B11),
        (DISPLAY, 0x6F0, 0x293B64, 0x32A5), (MAIN, 0x848, 0x261AD0, 0x96A2),
        (DISPLAY, 0x7D0, 0x1E1C30, 0xBB56), (DISPLAY, 0x390, 0x2973BC, 0xA7),
        (MAIN, 0x620, 0x262640, 0xAD12)):
        slot(d, table, off, target, tag)
    verify(d, {
        0x1E7DE4: 'bl #0x1e7fec', 0x1EB9E8: 'bl #0x1e7fec',
        0x1E8018: 'mov x19, x0', 0x1E801C: 'mov x20, x1',
        0x1E8250: 'adrp x24, #0x8a8000', 0x1E831C: 'ldr x8, [x24, #0x88]',
        0x1E832C: 'casa x11, x10, [x22]', 0x1E835C: 'bl #0x1e85c4',
        0x1E851C: 'bl #0x38c6b8', 0x1E8388: 'casl x10, x8, [x22]',
        0x1E860C: 'ldr x8, [x19, #0x42a0]', 0x261AD0: 'ret',
        0x1E8A0C: 'bl #0x1e8a98', 0x1E8A38: 'cmp w8, #0x18',
        0x1E8A58: 'movk x16, #0x1f31, lsl #48', 0x1E8A5C: 'blraa x8, x16',
        0x1E8B6C: 'mov w2, #1', 0x328D4: 'bl #0x32984',
        0x2950B8: 'b.ne #0x29537c', 0x295394: 'b #0x294e20',
        0x28F860: 'bl #0x27d724', 0x28F868: 'cbnz x8, #0x28f768',
        0x2CB328: 'strb w19, [x20, #0xc0]',
    })
    for depth in (1, 2):
        m = fresh(d)
        for _ in range(depth):
            m.enter(POWER, T1)
        enqueue(m, depth)
    results = {o: trial(d, o) for o in ('before_power', 'empty', 'event', 'mode', 'worker')}
    for o in ('mode', 'worker'):
        results[o+'_47_first'] = trial(d, o, True)
    return dict(blocked_producer_depths=[1, 2], outcomes=results, live_receipt=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
