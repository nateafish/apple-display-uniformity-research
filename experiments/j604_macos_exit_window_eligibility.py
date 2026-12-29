"""26D5036l J604: predicates BEFORE ordinary queue-head selection.

Read the pinned staged DCP. All objects, device responses and thread order
are synthetic. Do not issue a swap, property write, power request or RPC.
"""
from itertools import product
import json

import unicorn as uc

from bcal_boot_order_static import DISPLAY, MAIN, cfg, mandatory, reachable, slot, verify
from j604_bcal_gate import D, G, P, POWER, T1, image
from j604_macos_exit_window import HEAD, FRAME, PENDING, begin, clear
from j604_macos_exit_window_drain import prop
from j604_macos_swap_queue import S, setup, sites

SERVING, LAST, STARTED, OVERRIDE = (D+x for x in (0x6368, 0x636C, 0x6374, 0x6140))
CURRENT = P+0x3EB0
EXTRA = (0x25F, 0x260, 0x28C, 0x28E, 0x291, 0x30B, 0x30C, 0x30F, 0x317, 0x293, 0x316)


def check(d):
    sites(d)
    for table, off, target, tag in (
        (DISPLAY, 0x700, 0x293AF4, 0x45A), (MAIN, 0x438, 0x31692C, 0x44A9),
        (MAIN, 0x400, 0x317118, 0xF52), (MAIN, 0xCC0, 0x25FFCC, 0x2B28),
        (MAIN, 0x7B0, 0x30F5C4, 0xDC72), (MAIN, 0x7B8, 0x30F4AC, 0x3C99),
        (DISPLAY, 0xB18, 0x28C6B0, 0xCBDF), (DISPLAY, 0xB10, 0x28C6CC, 0x8A2B),
        (DISPLAY, 0xA08, 0x28CCF4, 0x9DCD), (DISPLAY, 0x9C0, 0x28CE20, 0xCB42)):
        slot(d, table, off, target, tag)
    verify(d, {
        0x298778: 'bl #0x291af4', 0x28F390: 'bl #0x291af4',
        0x291BA4: 'str w8, [x20, #0x374]', 0x28C6E8: 'str wzr, [x8, #0x374]',
        0x28F344: 'mov w21, #0x59f5', 0x28F39C: 'add x8, x19, x21',
        0x28F3FC: 'ldp x28, x25, [sp, #0x60]', 0x28F4A0: 'strb w27, [x25, #0x74b]',
        0x28FCAC: 'strb wzr, [x25, #0x74b]', 0x294934: 'mov w8, #0x59f4',
        0x29493C: 'add x25, x19, x8', 0x294B08: 'mov x17, #0x400',
        0x294C3C: 'ldr w8, [x25, #0x980]', 0x294C5C: 'mov x17, #0xb18',
        0x294C74: 'ldrb w8, [x25, #0x74c]', 0x294CE4: 'mov w21, wzr',
        0x294DB8: 'orr w8, w8, w21', 0x294DBC: 'tbnz w8, #0, #0x294e54',
        0x294E48: 'ldrb w8, [x25, #0x70d]', 0x294E50: 'tbz w8, #0, #0x29502c',
        0x30BA48: 'blraa x8, x16', 0x30BB00: 'blraa x8, x17',
    })
    g = cfg(d, 0x29489C, 0x29586C)
    mandatory(g, 0x29489C, 0x295580, 0x294AA4, 0x294C3C, 0x294C74, 0x294D98,
              0x294DBC, 0x294E50, 0x29502C, 0x295220, 0x295534)
    assert not reachable(g, 0x294E54, 0x295580)
    g[0x294C7C] = {0x294CFC}
    assert not reachable(g, 0x29489C, 0x294CE4)
    q = cfg(d, 0x28F218, 0x291AF4)
    mandatory(q, 0x28F218, 0x28F4A0, 0x28F3D0, 0x28F3FC, 0x28F438)
    q[0x28F3D0] = {0x28F538}
    assert not reachable(q, 0x28F218, 0x28F4A0)


def machine(d, mode=4):
    m = setup(d)
    for page in EXTRA:
        p = page << 12
        m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.cpu.mem_write(p, d[p:p+4096])
    m.go(0x28ED8C, 0x28ED9C, x19=D, x22=D+0x5AE4)
    m.put(D+0x6120, D+0x3B000)
    m.put(D+0x6380, D+0x3C000)
    m.put(D+0x4730, 1, 'I')
    m.put(D+0x4734, 1, 'I')
    m.put(D+0x6101, 1, 'B')
    m.put(CURRENT, mode, 'I')
    return m


def ticket(m):
    m.go(0x291AF4, 0x291BB8, x0=D, sp=S)
    assert m.get(STARTED, 'I') == 1 and m.get(SERVING, 'I') == m.get(LAST, 'I')


def finish(m):
    m.go(0x28C6CC, 0x28C6FC, x0=D, sp=S)
    m.go(0x28C70C, 0x28C714)
    m.go(0x28C6B0, 0x28C6C8)
    m.go(0x28C718, 0x28C748 if not m.reg(0) else 0x28C730)
    assert not m.get(STARTED, 'I')
    # At the event request, or the wake for another waiting power ticket.
    return m.reg(0) == D


def enter_swap(m):
    m.go(0x29489C, 0x2948E0, x0=D, sp=S-0x2000)
    # No swap restriction from +0x9c0, same branch as the mode tests.
    m.go(0x301B88, 0x301B94, x0=P+0x10)
    m.go(0x261A44, 0x261A58)
    m.go(0x26048C, 0x26049C, x0=P)
    m.go(0x28CE5C, 0x28CECC)
    m.go(0x29490C, 0x294940, x19=D)
    m.go(0x30F5C4, 0x30F5D0)
    assert m.reg(0) == m.get(P+0x3F61, 'B')
    m.go(0x294964, 0x294A3C if m.reg(0) else 0x294AA4)


def eligible(m, link=1):
    """From 294aa4. One type-zero frame, status refresh OK."""
    pending = m.get(PENDING)
    assert m.reg(25) == D+0x59F4
    m.go(0x294AA4, 0x294AB0)
    m.go(0x294AC0, 0x294AC8)
    m.go(0x28CCF4, 0x28CD08)
    m.go(0x28CD0C, 0x28CD20)
    m.go(0x294ACC, 0x294B04)
    m.go(0x317118, 0x317150)
    allowed = bool(m.reg(0))
    m.go(0x294B1C, 0x294B34)
    m.go(0x294B44, 0x294C3C if link else 0x294B5C, x0=link)
    if not link:
        m.go(0x28C6B0, 0x28C6C8)
        m.go(0x294B74, 0x294BAC)
        m.go(0x294BB4, 0x294BE4)
        m.go(0x294BE8, 0x294C30, x0=0)
        m.go(0x294C34, 0x294C3C)
    started = m.get(STARTED, 'I')
    m.go(0x294C3C, 0x294C74 if started else 0x294C58)
    if not started:
        m.go(0x28C6B0, 0x28C6C8)
        m.go(0x294C70, 0x294C74)
    busy = started or m.get(SERVING, 'I') != (m.get(LAST, 'I')+1) & 0xFFFFFFFF
    assert m.reg(21) == int(busy)
    override = m.get(OVERRIDE, 'B')
    m.go(0x294C74, 0x294CB8 if override else 0x294CFC)
    if override:
        m.go(0x261CE0, 0x261D98)
        assert m.reg(0) == 1
        m.go(0x294CD0, 0x294CE0)
        m.go(0x294CE4, 0x294CFC, x0=0)
        assert not m.reg(21)
    m.go(0x294CFC, 0x294D0C)
    m.go(0x25FFCC, 0x25FFD0)
    assert m.reg(20) == int(allowed)
    passes = (allowed and (not busy or (override and link)) and
              m.get(D+0x4730, 'I') and m.get(D+0x4734, 'I') and m.get(D+0x6101, 'B'))
    m.go(0x294D24, 0x29502C if passes else 0x294E54)
    if not passes:
        m.go(0x294E54, 0x294EF8)
        assert m.get(PENDING) == pending
        return False
    if pending:
        assert pending == FRAME and not m.get(HEAD) and not m.get(D+0x5AE4, 'B')
        m.go(0x29502C, 0x294E2C)
        assert m.get(PENDING) == pending and m.reg(2) == FRAME
        return False
    m.go(0x29502C, 0x295134)
    # Assume housekeeping callbacks do not remove our only ready head.
    if m.get(P+0x1E28):
        m.go(0x2951B8, 0x1AC064)
        prop(m)
        assert not m.reg(0)
        m.go(0x2951D0, 0x295220)
    else:
        m.go(0x2951B8, 0x295220)
    # Ready, ordinary head. Allow both a fresh enqueue (1) and the returned
    # head (2); execution of 29566c must produce status 2 in either case.
    have = bool(m.get(HEAD))
    if have and m.get(P+0x1E28):
        m.go(0x295220, 0x1AC064)
        prop(m)
        assert not m.reg(0)
        m.go(0x295240, 0x2952A4)
    else:
        m.go(0x295220, 0x2952A4 if have else 0x2952E0)
    if not have:
        assert not m.get(PENDING)
        return False
    m.go(0x28F104, 0x28F110)
    assert not m.reg(0)
    m.go(0x2952BC, 0x2952F8)
    assert m.reg(20) == FRAME and m.get(FRAME+0x4AC, 'I') in (1, 2)
    assert not m.get(D+0x42B8) and not m.get(D+0x5AE4, 'B')
    m.go(0x1E4884, 0x1E4888)
    m.go(0x295310, 0x29544C)
    if m.get(P+0x1E28):
        m.go(0x261CE0, 0x1AC064)
        prop(m)
        assert not m.reg(0)
        m.go(0x261D10, 0x261D8C)
    else:
        m.go(0x261CE0, 0x261D98)
    assert m.reg(0) == 1
    m.go(0x29546C, 0x295480)
    m.go(0x293AF4, 0x293B18)
    m.go(0x31692C, 0x316930)
    m.go(0x293B30, 0x293B60)
    m.go(0x295498, 0x295518)
    assert m.reg(0) == D and m.reg(1) == FRAME
    m.go(0x1E49AC, 0x1E4C44)
    assert m.reg(0) == 1
    m.go(0x295530, 0x295554)
    m.go(0x295558, 0x295590, x0=0)
    m.go(0x29561C, 0x295868)
    assert m.get(FRAME+0x4AC, 'I') == 2
    assert m.get(PENDING) == FRAME and not m.get(HEAD)
    return True


def transition(m, target):
    """One deferred mode change. Supply successful hardware transition.
    Inspect the second selection even if the first already chose a head.
    """
    assert not m.get(PENDING)
    old = m.get(CURRENT, 'I')
    assert old != target and 4 in (old, target)
    before = m.state()
    m.go(0x30B714, 0x30B794, x0=P, x1=m.get(D+0x6380), x2=target, sp=S)
    m.go(0x30B798, 0x30B9D4)
    m.go(0x30B9D8, 0x30BA00)
    m.go(0x30BA04, 0x30BA2C)
    assert m.reg(0) == D and m.reg(21) == G and m.get(P+0x3F61, 'B') == 1
    assert m.get(P+0x3EB8, 'I') == target
    caller = m.cpu.context_save()
    enter_swap(m)
    assert m.reg(0) == P
    m.go(0x30F4AC, 0x30F52C)
    m.go(0x30F54C, 0x30F558)
    assert m.reg(2) == target and m.get(P+0x3EB8, 'I') == 0xFFFFFFFF
    callback = m.cpu.context_save()
    m.go(0x30C71C, 0x30C728, x22=P, x26=target, x21=target)
    m.cpu.context_restore(callback)
    m.go(0x30F55C, 0x30F58C, x0=0)
    assert m.reg(0) == P+0x3EB8
    m.go(0x30F590, 0x30F5BC)
    m.go(0x294A60, 0x294AA4)
    chosen = eligible(m)
    m.cpu.context_restore(caller)
    m.go(0x30BA4C, 0x30BAD4)
    m.go(0x30BAD8, 0x30BAEC)
    assert m.reg(0) == D and m.get(P+0x3F61, 'B') == 0
    enter_swap(m)
    assert not eligible(m)
    assert m.state() == before and m.get(CURRENT, 'I') == target
    return chosen


def audit():
    d = image()
    check(d)
    counts = {}
    for step, mode, link in product(('idle', 'started', 'waiting', 'finished', 'override'),
                                    (0, 1, 2, 4), (0, 1)):
        m = machine(d, mode)
        m.enter(POWER, T1)
        begin(m, 2)
        clear(m, 2, 0)
        assert m.get(HEAD) == FRAME and not m.get(PENDING)
        if step != 'idle':
            ticket(m)
        if step == 'finished':
            assert finish(m)
        if step == 'waiting':
            m.go(0x291B10, 0x291B30, x0=D)
            assert not finish(m)
        if step == 'override':
            # Control only: the actual preset skips the +0x12 branch.
            m.go(0x28F49C, 0x28F4A4, x19=D, x25=D+0x59F5, x27=1)
        enter_swap(m)
        chosen = eligible(m, link)
        assert chosen == (mode >= 2 and (step in ('idle', 'finished') or
                                         (step == 'override' and link == 1)))
        assert m.state() == (T1, 1)
        counts[step] = counts.get(step, 0)+int(chosen)
    selected = []
    for old, target in ((4, 1), (2, 4), (4, 2)):
        for started in (False, True):
            m = machine(d, old)
            m.enter(POWER, T1)
            begin(m, 2)
            clear(m, 2, 0)
            if started:
                ticket(m)
            ok = transition(m, target)
            assert ok == (not started and target >= 2)
            if ok:
                selected.append([old, target])
    return dict(trials=40, selected=counts, transitions=6,
                selected_without_ticket=selected, live_receipt=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
