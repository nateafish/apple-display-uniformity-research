"""26D5036l J604: follow DCP's own property 124 before D103.

No host request, device access or real properties. The other eight entries
are skipped explicitly. Do not infer an IORegistry value from this test.
"""
import json

import unicorn as uc

import bcal_hibernate_static as kernel
from j604_cold_rtp import inspect_dcp, inspect_host, LINK
from bcal_boot_order_static import SECONDARY, cfg, mandatory, slot, verify
from j604_bcal_gate import D, P, T1, POWER, image
from j604_macos_exit_window import USER, begin, fixed
from j604_macos_exit_window_order import ID, MAN, OBJ, PROP, SP, registered, deferred

BASE, LIST, SAVED, COUNT = 0x96D920, 0xB33368, 0xB33370, 0xB33374


def setup(d, h, initial):
    m = registered(d, initial)
    for page in (0x275000, 0x299000, 0x2A3000, 0x323000):
        m.cpu.mem_map(page, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.cpu.mem_write(page, d[page:page+4096])
    for page in (0x96D000, 0xB33000):
        m.cpu.mem_map(page, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        m.cpu.mem_write(page, d[page:page+4096])
    for p in (0x9B22000, 0x9B23000, 0xAE9A000):
        m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.cpu.mem_write(p, h[p-kernel.BASE:p-kernel.BASE+4096])
    m.go(0x2999B0, 0x2999C4, x0=D)
    assert m.get(LINK, 'B') == 1
    m.go(0x323810, 0x323828, x19=P, x24=USER, sp=SP)
    # Same zero panel predicate as the primary trial, checked separately.
    m.go(0x323840, 0x323888, x0=0)
    assert m.get(P+0x1C8) == USER and not m.get(SAVED, 'B')
    assert m.get(LIST) == BASE and m.get(COUNT, 'I') == 9
    assert m.get(BASE, 'H') == ID and m.get(BASE+2, 'H') == m.get(BASE+8) == 0
    assert all(m.get(BASE+24*i, 'H') != ID for i in range(1, 9))
    return m


def save(m, initial):
    m.go(0x275B24, 0x275D84, x0=USER, x1=1, sp=SP)
    m.go(0x2A3340, 0x2A3344)
    assert m.get(USER+0x18, 'I') == 2
    m.go(0x275D94, 0x275E6C)
    m.go(0x2606A4, 0x2606A8)
    assert m.reg(0) == MAN
    m.go(0x275E84, 0x1AC0D0)
    assert m.reg(0) == PROP
    m.go(0x1A354C, 0x1A3550)
    m.go(0x1AC0E0, 0x1AC12C)
    m.go(0x275E98, 0x275DB8)
    assert m.get(BASE+16) == initial
    # Give the other entries successful reads, without modifying property 124.
    m.go(0x275EB8, 0x275ECC)
    assert m.get(SAVED, 'B') == 1


def publish(m, value):
    # Link up and no competing deferred work. Hand the simulated message to
    # a copy of the host decoder, never to the host itself.
    assert not m.get(PROP+0x30, 'B')
    m.go(0x1A3824, 0x1A3868)
    m.go(0x1A3514, 0x1A353C)
    assert (m.reg(0), m.reg(1), m.reg(2), m.reg(3)) == (OBJ, ID, value, 0)
    m.go(0x1DDB44, 0x1DDC1C)
    assert m.reg(0) == int.from_bytes(b'D300', 'big') and m.reg(2) == 16
    msg = m.reg(1)
    assert m.get(msg, 'H') == ID and m.get(msg+4, 'I') == value
    m.go(0x9B222A4, 0x9B222B0, x2=msg)
    m.go(0x9B222C4, 0x9B222C8)
    m.go(0x9B23164, 0x9B23170)
    assert m.reg(22) == ID
    m.go(0xAE9A764, 0xAE9A7DC, x0=ID)
    assert m.reg(0) == 0
    m.go(0x9B23254, 0x9B2325C)
    assert m.reg(0) == value


def first(m, entering, value, *, defer=False, rc=0):
    # First record only. Tail-branch to the same property setter used by A352.
    assert (m.reg(0), m.reg(1)) == (USER, int(entering))
    before = m.get(PROP+0x40, 'B')
    m.go(0x2A3348, 0x2A3458)
    m.go(0x2606A4, 0x2606A8)
    assert m.reg(0) == MAN
    m.go(0x2A3470, 0x2A3488)
    assert (m.reg(1), m.reg(2)) == (ID, value)
    caller = m.cpu.context_save()
    m.go(0x1A3664, 0x1A36E0)
    assert m.reg(0) == PROP
    m.go(0x1A354C, 0x1A3550)
    m.go(0x1A36F0, 0x1A38F4)
    assert (m.reg(0), m.reg(1), m.reg(8)) == (P, PROP, 0x268400)
    assert m.state() == (T1, 2) and m.get(PROP+0x40, 'B') == value
    assert m.get(m.reg(2), 'I') == int(before != value)
    if defer:
        deferred(m, thread=T1, depth=2, current=2)
        assert m.state() == (0, 0) and m.get(SAVED, 'B') == 1
        return
    if value == before:
        m.go(0x268400, 0x268518)
        assert m.reg(0) == rc == 0
    m.go(0x1A38F8, 0x1A3944, x0=rc)
    m.go(0x1A37F0, 0x1A3824)
    assert m.get(PROP+0x40, 'B') == (before if rc else value)
    assert m.state() == (T1, 1)
    if rc:
        m.go(0x1A3824, 0x1A3878)
    else:
        publish(m, value)
    m.cpu.context_restore(caller)
    # Model the return of the setter, including any outgoing notification.
    # Walk the remaining table, skipping the work for each unrelated entry.
    for i in range(1, 9):
        m.go(0x2A348C, 0x2A33AC, x0=rc if i == 1 else 0)
        assert m.reg(21) != ID
    m.go(0x2A348C, 0x2A34BC)
    assert m.get(SAVED, 'B') == int(entering)


def trial(d, h, initial, *, defer=False, rc=0):
    m = setup(d, h, initial)
    outer = m.enter(POWER, T1)
    save(m, initial)
    first(m, True, 0)
    assert m.get(PROP+0x40, 'B') == 0
    m.leave(POWER, T1, outer)
    assert m.state() == (0, 0)
    if defer:
        begin(m, 3)
    m.enter(POWER, T1)
    m.go(0x275B24, 0x276078, x0=USER, x1=3, sp=SP)
    first(m, False, initial, defer=defer, rc=rc)
    return m.get(PROP+0x40, 'B')


def audit():
    d = image()
    fixed(d)
    inspect_dcp(d)
    h = inspect_host()
    kernel.pointer(h, 0x86310F8+8*ID, 0x7B17B9F)
    assert h.startswith(b'NormalModeEnable\0', 0x7B17B9F-kernel.BASE)
    slot(d, SECONDARY, 0x128, 0x301A34, 0x400F)
    slot(d, 0x8787E0, 0, 0x2A3340, 0x6D69)
    verify(d, {0x32382C: 'mov x17, #0x128', 0x323838: 'movk x16, #0x400f, lsl #48',
               0x32383C: 'blraa x8, x16', 0x275ECC: 'bl #0x2a3348',
               0x276078: 'bl #0x2a3348', 0x2A3488: 'bl #0x1a3664'})
    mandatory(cfg(d, 0x275AF8, 0x276310), 0x276038, 0x2762A4, 0x276078, 0x2760A0)
    assert [trial(d, h, i) for i in (0, 1)] == [0, 1]
    assert trial(d, h, 1, rc=0x8000000B) == 0
    trial(d, h, 1, defer=True)
    m = setup(d, h, 1)
    m.go(0x275B24, 0x276078, x0=USER, x1=3, sp=SP)
    m.go(0x2A3348, 0x2A34A4)
    assert m.get(PROP+0x40, 'B') == 1 and not m.get(SAVED, 'B')
    return dict(first_property=ID, restored_D300_values=[0, 1], failed_restore=0,
                unsaved='skipped', wait_2_to_4='before_D103', host_value=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
