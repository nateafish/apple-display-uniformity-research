"""J604 26D5036l. What happens to the requeued swap before D103?

Read the pinned staged DCP only. Execute slices on isolated synthetic objects.
No real power, queue, AOT, calibration or host operations.
"""
from itertools import product
import json
import struct

import unicorn as uc

from bcal_boot_order_static import DISPLAY, MAIN, SECONDARY, cfg, mandatory, slot, verify, word
from j604_bcal_gate import D, P, T1, POWER, image
from j604_macos_exit_window import HEAD, PENDING, FRAME, begin, clear, complete, fixed
from j604_macos_exit_window_order import registered, SP, MAN

AOT = D+0x4C000


def check(d):
    fixed(d)
    assert d.startswith(b'AOTEnable\0', word(d, 0x870510+227*8))
    for table, offset, target, tag in (
        (DISPLAY, 0x378, 0x2975D4, 0xF0D6), (DISPLAY, 0x388, 0x297424, 0x8332),
        (DISPLAY, 0x380, 0x2975A4, 0x52F6), (MAIN, 0x570, 0x26279C, 0x8DC9),
        (MAIN, 0x878, 0x261A0C, 0x3012), (MAIN, 0xAD0, 0x2604A0, 0x2D59),
        (SECONDARY, 0xE8, 0x301B80, 0x7F95), (SECONDARY, 0xF0, 0x301B40, 0x349F)):
        slot(d, table, offset, target, tag)
    verify(d, {0x28F390: 'bl #0x291af4', 0x28FA4C: 'bl #0x2749f8',
               0x28FE40: 'tbnz w27, #0, #0x28ffcc', 0x290C94: 'blraa x8, x16',
               0x28FB44: 'tbz w8, #0, #0x28fddc', 0x28FB6C: 'strb w20, [x25, #0x713]',
               0x2927FC: 'tbnz w8, #0, #0x292880', 0x292844: 'str x20, [x19, #0x4288]'})
    g = cfg(d, 0x28F218, 0x291AF4)
    mandatory(g, 0x290634, 0x291670, 0x290700, 0x290C50, 0x290C94)
    mandatory(g, 0x28FE20, 0x291670, 0x28FFCC, 0x290008)
    # Current and target differ, target is off.
    g[0x29000C] = {0x290010}
    g[0x290040] = {0x290610}
    mandatory(g, 0x28FE20, 0x291670, 0x290040, 0x290634, 0x290700, 0x290C94)


def prop(m):
    m.go(0x1AC064, 0x1AC0D0)
    m.go(0x1A354C, 0x1A3550)
    m.go(0x1AC0E0, 0x1AC12C)


def trial(d, initial, timing, guard):
    m = registered(d)
    for page in (0x1E0, 0x1E1, 0x1EC, 0x25D, 0x262, 0x274, 0x27F, 0x290, 0x291,
                 0x292, 0x297, 0x307, 0x316):
        p = page << 12
        m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.cpu.mem_write(p, d[p:p+4096])
    m.go(0x28ED8C, 0x28ED9C, x19=D, x22=D+0x5AE4)
    m.go(0x2679F8, 0x1A31EC, x19=P, x21=MAN, sp=SP)
    m.go(0x1A31F0, 0x1A3234, x0=AOT)
    m.go(0x1A3270, 0x1DD39C)
    assert m.get(AOT+0x18, 'H') == 227 and m.get(AOT+0x48) == 0x267F14
    assert not m.get(AOT+0x40, 'B')
    m.put(AOT+0x40, initial, 'B')
    m.put(D+0x6109, initial, 'B')
    m.put(D+0x6B9A, timing, 'B')
    m.put(D+0x6380, D+0x39000)
    m.put(P+0x370, 5, 'I')
    m.enter(POWER, T1)
    m.enter(POWER, T1)
    begin(m, 2)
    clear(m, 2, 0)
    assert m.get(HEAD) == FRAME and not m.get(PENDING)
    for off in (0x472C, 0x4730, 0x4734, 0x4738):
        m.put(D+off, 1, 'I')
    # Internal off leg. Skip logging and supply successful status calls.
    m.go(0x1ECE4C, 0x1ECF08, x0=D, x1=0, x2=0, x3=0, x4=0, sp=SP)
    m.go(0x1ECF18, 0x1ECF24)
    desc = m.reg(1)
    assert struct.unpack('<4I4B', m.cpu.mem_read(desc, 20)) == (1, 0, 0, 0, 1, 1, 0, 0)
    m.go(0x28F218, 0x28F270)
    m.go(0x2604A0, 0x2604A4)
    m.go(0x28F288, 0x28F2A8)
    m.go(0x25D680, 0x25D684)
    m.go(0x28F2C0, 0x28F330)
    m.go(0x28F340, 0x28F34C)
    m.go(0x3073CC, 0x3073D8)
    m.go(0x28F350, 0x28F358)
    m.go(0x28F35C, 0x28F394, x0=0)
    assert m.get(D+0x6374, 'I') == 1
    m.go(0x28F394, 0x28F3A8)
    m.go(0x28F3AC, 0x28F544, x0=0)
    m.go(0x2975D4, 0x1AC064)
    prop(m)
    assert m.reg(0) == initial
    m.go(0x28F55C, 0x28F56C if initial else 0x28F880)
    if initial:
        m.go(0x28F584, 0x28F880, x0=guard)
    m.go(0x28F884, 0x28F91C, x0=0)
    assert not m.get(D+0x4730, 'I')
    m.go(0x28F94C, 0x28F958)
    m.go(0x28F95C, 0x28F990, x0=0)
    m.go(0x261A0C, 0x261A10)
    m.go(0x28F9A8, 0x28F9F4)
    m.go(0x27F754, 0x27F778)
    m.go(0x301B80, 0x301B84)
    m.go(0x27F788, 0x27F7AC)
    m.go(0x301B40, 0x301B58)
    m.go(0x316044, 0x316048, x19=P)
    m.go(0x301B70, 0x301B7C)
    m.go(0x27F7BC, 0x27F7CC)
    assert m.reg(0) == 1
    m.go(0x28F9F8, 0x28FA4C)
    saved = m.cpu.context_save()
    # Property setter and actual callback. No timer, observers or failures.
    m.go(0x2749F8, 0x1AC064)
    prop(m)
    assert m.reg(0) == initial
    m.go(0x274A20, 0x274A30)
    m.go(0x274A34, 0x1A36E0, x0=0)
    m.go(0x1A354C, 0x1A3550)
    m.go(0x1A36F0, 0x1A38F4)
    assert m.state() == (T1, 3) and m.reg(8) == 0x267F14
    assert m.get(m.reg(2), 'I') == initial
    m.go(0x267F14, 0x267F48 if initial else 0x267FB0)
    if initial:
        m.go(0x2767C4, 0x2767D4)
        m.go(0x28E634, 0x28E638)
        m.go(0x267F60, 0x267FC8)
        m.go(0x267FD8, 0x267FE4)
        m.go(0x26279C, 0x2627AC)
        m.go(0x267FE8, 0x268030)
    m.go(0x1A38F8, 0x1A3944)
    m.go(0x1A37F0, 0x1A3824)
    assert m.state() == (T1, 2) and not m.reg(20)
    assert not m.get(AOT+0x40, 'B') and not m.get(D+0x6109, 'B')
    m.cpu.context_restore(saved)
    m.go(0x28FA50, 0x1AC064)
    prop(m)
    assert not m.reg(0)
    m.go(0x28FA68, 0x28FA88)
    m.go(0x3073CC, 0x3073D8)
    m.go(0x28FAA0, 0x28FB1C)
    m.go(0x28FB20, 0x28FB44)
    assert m.reg(8) == 0 and m.reg(25)+0x713 == D+0x6108
    m.go(0x28FB44, 0x28FDEC)
    assert (m.reg(23), m.reg(22), m.reg(25)) == (1, 0, 0)
    assert not m.get(D+0x6108, 'B')
    m.go(0x28FDF0, 0x28FE40, x0=0)
    # Rejoin after external pipeline work. CFG checks above cover the join.
    m.go(0x28FFCC, 0x28FFE8)
    m.go(0x28FFEC, 0x290020, x0=0)
    m.go(0x2975A4, 0x2975B8)
    m.go(0x25D680, 0x25D684)
    m.go(0x290038, 0x290634)
    m.go(0x29065C, 0x290670)
    assert not m.get(D+0x4734, 'I')
    # Assume intervening off callbacks return, any temporary swap was cleared,
    # and no other actor modified this one-element queue.
    m.go(0x2921B8, 0x2923BC, x0=D)
    assert m.get(HEAD) == FRAME and not m.get(PENDING)
    m.go(0x290C50, 0x290C80, x19=D)
    # Positive control at the final drain only. Do not posit this flag
    # for the ordinary request. Reset it before testing the actual branch.
    assert not m.get(D+0x6108, 'B')
    m.put(D+0x6108, 1, 'B')
    m.go(0x29278C, 0x292890, x0=D, sp=SP)
    assert m.get(HEAD) == FRAME and not m.get(PENDING)
    m.put(D+0x6108, 0, 'B')
    m.go(0x29278C, 0x292868, x0=D, sp=SP)
    assert not m.get(HEAD) and m.get(PENDING) == FRAME
    m.go(0x29286C, 0x292874)
    assert (m.reg(0), m.reg(1)) == (D, 0)
    complete(m, 0)
    assert not m.get(HEAD) and not m.get(PENDING)
    assert m.state() == (T1, 2)


def audit():
    d = image()
    check(d)
    for timing, (initial, guard) in product((0, 1), ((0, 0), (1, 0), (1, 1))):
        trial(d, initial, timing, guard)
    return dict(trials=6, old_head_retained=0, pending_after_drain=0, live_receipt=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
