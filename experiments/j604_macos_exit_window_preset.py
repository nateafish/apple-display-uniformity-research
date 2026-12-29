"""J604 26D5036l: can preset restoration itself reach the D106 removal call?

Pinned local DCP slices, ordinary preset and a synthetic video completion.
No service matching, display operations, property I/O or real thread timing.
"""
from collections import Counter
from itertools import product
import json
import struct

import unicorn as uc
import unicorn.arm64_const as arm

from bcal_boot_order_static import DISPLAY, MAIN, SECONDARY, slot, verify
from j604_bcal_gate import D, P, T1, T2, THREAD, BLOCK, image
from j604_loader_signal import Signal, USER, LINK, PENDING, USER_KEY, check_order
import j604_macos_exit_window_ticket as ticket

HARD, SOFT, CTRL = D+0x472C, D+0x4730, D+0x4734
FLAG, UPDATE, DONE, BUS = D+0x60E4, D+0x6B9A, D+0x60E8, D+0x55000


def bind(m, d):
    for page in (0x25D, 0x260, 0x261, 0x26A, 0x275, 0x276, 0x27F, 0x290,
                 0x29E, 0x2A3, 0x301, 0x307, 0x316, 0x332, 0x33B, 0x83B):
        pc = page << 12
        m.cpu.mem_map(pc, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.cpu.mem_write(pc, d[pc:pc+4096])
    for p in (0x9FF000, 0xB33000, 0x8A3000):
        m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m.put(P+0x1C8, USER)
    m.put(USER+8, P)
    m.put(P+0x370, 5, 'I')
    m.put(LINK, 1, 'B')
    m.put(D+0x6380, BUS)
    for p in (HARD, SOFT, CTRL):
        m.put(p, 1, 'I')
    assert m.get(P+0x90) == D and not m.get(PENDING, 'B')


def preset(m, d, state, refresh):
    bind(m, d)
    at_check = m.cpu.context_save()
    m.put(USER+0x18, state, 'I')
    m.go(0x32FE90, 0x32FED4)
    m.go(0x261D9C, 0x261DB0 if state >= 2 else 0x261E04)
    if state >= 2:
        m.go(0x261DF0, 0x261DF4)
        m.go(0x32FEEC, 0x32FEF0)
        m.go(0x32FF10, 0x32FF18)
        assert (m.reg(0), m.reg(1)) == (USER, 3)
        m.go(0x275B24, 0x276038)
        # Return from restoration. The two internal tickets were exercised
        # separately in ticket.trial, before this continuation.
        policy = int.from_bytes(d[0x9FFCBF:0x9FFCC7], 'little')
        assert policy == 2 and not d[0x9FFD94]
        assert Signal.exit_request(m, state, policy if refresh else 1, 0,
                                   int(not refresh), 0) == refresh
    else:
        m.go(0x32FEEC, 0x32FF1C)
    assert m.get(USER+0x18, 'I') == 1
    assert m.get(PENDING, 'B') == (state >= 2 and refresh)
    m.cpu.context_restore(at_check)


def controller(m, target):
    assert (m.reg(0), m.reg(2)) == (D, 1)
    desc = m.reg(1)
    assert struct.unpack('<4I4B', m.cpu.mem_read(desc, 20)) == (1, 0, 1, 0, 0, 1, 0, 0)
    assert m.get(UPDATE, 'B') == target and m.get(CTRL, 'I') == 1-target
    assert m.get(SOFT, 'I') == m.get(HARD, 'I') == m.get(FLAG, 'I') == 1
    m.go(0x28F218, 0x28F270)
    m.go(0x2604A0, 0x2604A4)
    m.go(0x28F288, 0x28F2A8)
    m.go(0x25D680, 0x25D684)
    m.go(0x28F2C0, 0x28F330)
    m.go(0x28F340, 0x28F34C)
    m.go(0x3073CC, 0x3073D8, x0=P)
    m.go(0x28F350, 0x28F358)
    m.go(0x28F35C, 0x28F3A8, x0=0)
    assert m.get(ticket.STARTED, 'I') == 1 and not m.get(D+0x4288)
    m.go(0x28F3AC, 0x28F544, x0=0)
    m.go(0x2975D4, 0x2975F4)
    m.go(0x28F55C, 0x28F880)
    assert m.reg(27) == D+0x430C and m.reg(21) == desc and m.reg(20) == 1
    m.go(0x28F884, 0x28F8EC, x0=0)
    m.go(0x28F8F0, 0x28F938, x0=0)
    m.go(0x28F94C, 0x28F958, x0=0)
    m.go(0x28F95C, 0x28F990, x0=0)
    m.go(0x261A0C, 0x261A10)
    m.go(0x28F9A8, 0x28F9F4)
    m.go(0x28F9F8, 0x28FA88, x0=1)
    m.go(0x3073CC, 0x3073D8, x0=P)
    m.go(0x28FAA0, 0x28FB1C)
    sp = m.cpu.reg_read(arm.UC_ARM64_REG_SP)
    assert [m.get(sp+i*8) for i in range(5)] == [target, target, 1-target, 1, target]
    m.go(0x28FB20, 0x28FDEC)
    m.go(0x28FDF0, 0x28FFE8 if target else 0x28FE58, x0=0)
    if not target:
        m.go(0x28FFCC, 0x28FFE8)
    m.go(0x28FFEC, 0x29001C, x0=0)
    m.go(0x2975A4, 0x2975B8)
    m.go(0x25D680, 0x25D684)
    if not target:
        m.go(0x290038, 0x290634)
        m.go(0x290638, 0x290648)
        assert m.reg(0) == P
        m.go(0x29065C, 0x29066C)
        assert m.get(CTRL, 'I') == 0
        return
    m.go(0x290038, 0x290068)
    m.go(0x290080, 0x290098)
    m.go(0x25D680, 0x25D684)
    m.go(0x2900B0, 0x2900BC)
    m.go(0x2900C0, 0x2900D4)
    m.go(0x25D680, 0x25D684)
    m.go(0x2900EC, 0x290164)
    assert m.get(CTRL, 'I') == 1
    m.go(0x290168, 0x290174)
    m.go(0x290218, 0x290228)
    m.go(0x261A0C, 0x261A10)
    m.go(0x290240, 0x2902E8)
    assert (m.reg(0), m.reg(1)) == (P, BUS)
    m.go(0x332D4C, 0x269654)
    assert m.reg(19) == P


def resume(m):
    outer = m.cpu.context_save()
    controller(m, 0)
    m.cpu.context_restore(outer)
    m.go(0x298C38, 0x298150, x0=0)
    assert m.state() == (T1, 1)
    m.go(0x298150, 0x2981D0)
    assert m.reg(0) == D and m.state() == (T1, 2)
    m.go(0x2981D0, 0x2982C4)
    m.go(0x2982C8, 0x2982D8)
    assert not m.get(DONE, 'B')
    m.go(0x298434, 0x298450)
    m.go(0x298458, 0x298470)
    # Successful video update. Supply matching output IDs at the call.
    assert m.reg(0) == ticket.VIDEO
    m.put(m.reg(3), m.reg(1), 'I')
    m.put(m.reg(4), m.reg(2), 'I')
    m.go(0x298474, 0x298494, x0=1)
    m.go(0x2984C4, 0x2984CC, x0=D)
    m.go(0x2984D8, 0x2984E4)
    assert m.reg(1) == 1
    m.go(0x27F4B4, 0x27F500)
    m.go(0x27F510, 0x27F528, x0=1)
    m.go(0x27F754, 0x27F778)
    m.go(0x301B80, 0x301B84)
    m.go(0x27F788, 0x27F7AC)
    m.go(0x301B40, 0x301B58)
    # Supply the successful panel query and execute its target load.
    m.go(0x316044, 0x316048, x19=P)
    m.go(0x301B70, 0x301B7C)
    m.go(0x27F7BC, 0x27F7CC)
    assert m.reg(0) == 1
    m.go(0x27F52C, 0x27F5F8)
    m.go(0x27F5FC, 0x27F64C, x0=0)
    m.go(0x27F658, 0x27F670)
    controller(m, 1)
    assert m.state() == (T1, 2) and not m.get(DONE, 'B')


def run(d, previous, changed, state=3, refresh=True, reply=0):
    captured, writes = [], []

    def at_preset(m):
        def record(cpu, access, address, size, value, data):
            writes.append((cpu.reg_read(arm.UC_ARM64_REG_PC), value, m.state()[1]))

        m.cpu.hook_add(uc.UC_HOOK_MEM_WRITE, record, begin=PENDING, end=PENDING)
        preset(m, d, state, refresh)
        captured.append(m)

    branch = ticket.trial(d, previous, changed, 0, at_preset=at_preset)
    m, = captured
    issued = state >= 2 and refresh
    assert m.get(PENDING, 'B') == issued
    expected = [(0x2762B0, 1, 1)] if issued else []
    assert writes == expected, writes
    if branch == 'already_set':
        return issued, None
    assert branch == 'preset_off_request'
    resume(m)
    assert m.get(P+0x1C8) == USER and m.get(USER+8) == P
    assert m.get(PENDING, 'B') == issued
    saved = m.cpu.context_save()
    m.enter(BLOCK, T2, blocked=True)
    m.cpu.context_restore(saved)
    m.put(THREAD, T1)
    assert m.state() == (T1, 2)
    requested = Signal.cleanup(m, True, reply)
    assert requested == issued
    assert writes == expected + ([(0x26A3A4, 0, 2)] if requested else []), writes
    payload = bytes(m.cpu.mem_read(m.reg(1), 64)) if requested else None
    assert not requested or payload.startswith(USER_KEY+b'\0')
    return issued, payload


def check(d):
    check_order(d)
    ticket.check(d)
    for table, off, target, tag in (
        (DISPLAY, 0xA30, 0x27F4B4, 0xB415), (DISPLAY, 0x380, 0x2975A4, 0x52F6),
        (MAIN, 0x6D8, 0x261D9C, 0x4760), (MAIN, 0x878, 0x261A0C, 0x3012),
        (SECONDARY, 0xE8, 0x301B80, 0x7F95), (SECONDARY, 0xF0, 0x301B40, 0x349F),
        (MAIN, 0x550, 0x315FE0, 0xEDD0),
    ):
        slot(d, table, off, target, tag)
    verify(d, {
        0x316018: 'cbz w0, #0x316048', 0x316044: 'ldr w0, [x19, #0x370]',
        0x2981D0: 'bl #0x298260', 0x298470: 'blraa x9, x17',
        0x298478: 'cbz w0, #0x298508', 0x2984D8: 'mov w1, #1',
        0x2984E4: 'blraa x9, x17', 0x27F53C: 'strb w9, [x8]',
        0x27F544: 'cbz w8, #0x27f5ec', 0x27F670: 'blraa x9, x17',
        0x290660: 'str wzr, [x27, #0x428]', 0x2900C4: 'str w20, [x27, #0x428]',
        0x332D78: 'bl #0x269654', 0x26A3A4: 'strb wzr, [x20, #0x371]',
        0x29EA08: 'bl #0x1a2724',
    })


def audit():
    d = image()
    check(d)
    counts = Counter()
    for prev, changed, state in product((0, 1), (0, 1), (2, 3)):
        issued, payload = run(d, prev, changed, state)
        assert issued and bool(payload) == (prev or changed)
        counts['D103_then_D106' if payload else 'D103_only'] += 1
    for state, refresh in ((1, True), (2, False), (3, False)):
        assert run(d, 1, 0, state, refresh) == (False, None)
    assert run(d, 1, 0, reply=1)[1]
    return dict(exit_states_2_3=counts, no_signal_controls=3,
                clear_even_on_nonzero_reply=True, live_timing=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
