"""J604 26D5036l, offline only. Follow one swap through UserCal request 3.

Read the pinned staged DCP. No registry, private panel records, transport,
scheduler or device calls. Run fragments on synthetic objects. A call boundary
is not evidence that a panel actually changed power or the host saw D103.
"""
import json
import struct
from itertools import product

import unicorn as uc
from unicorn.arm64_const import UC_ARM64_REG_PC

from bcal_boot_order_static import DISPLAY, MAIN, SECONDARY, cfg, mandatory, reachable, slot, verify, word
from j604_bcal_gate import D, G, P, T1, THREAD, Lab, image

PENDING, HEAD, FRAME = D+0x4288, D+0x4290, D+0x38000
USER, ENTRY, SP = D+0x3A000, D+0x3B000, D+0x6A000
TABLES = (0x8A2008, 0x8A2070)


def fixed(d):
    for table, offset, target, tag in (
        (MAIN, 0x6D8, 0x261D9C, 0x4760), (SECONDARY, 0x128, 0x301A34, 0x400F),
        (MAIN, 0x550, 0x315FE0, 0xEDD0), (MAIN, 0xB40, 0x2602C0, 0xE658),
        (DISPLAY, 0x588, 0x29489C, 0x7853), (DISPLAY, 0x598, 0x294498, 0x5AB0),
        (DISPLAY, 0x818, 0x28F218, 0x2A95), (DISPLAY, 0x820, 0x28F208, 0x5460),
        (DISPLAY, 0x7E0, 0x29278C, 0xE81C), (SECONDARY, 0x4B0, 0x25D680, 0x28AF),
        (MAIN, 0xBC8, 0x3073CC, 0xA6F1)):
        slot(d, table, offset, target, tag)
    assert d.startswith(b'DispTarget604\0', word(d, 0x87F0C0+4*8))
    assert d.startswith(b'clear_up_pending_swap_gated\0', 0x83878A)
    assert d.startswith(b'set_usercalibration_tc2d_mode\0', 0x83B28B)
    assert d.startswith(b'swap_begin_gated\0', 0x839304)
    verify(d, {
        0x32FF18: 'bl #0x275af8', 0x275BA4: 'b.eq #0x276038',
        0x276090: 'mov x17, #0x128', 0x27609C: 'movk x16, #0x400f, lsl #48',
        0x2760A4: 'tbnz w0, #0, #0x2760b4', 0x2760B0: 'bl #0x276310',
        0x276354: 'blraa x8, x16', 0x2763B8: 'bl #0x276428',
        0x276448: 'bl #0x2921b8', 0x276460: 'bl #0x1ece4c', 0x276678: 'bl #0x1ece4c',
        0x2762A4: 'bl #0x1a2724', 0x1ECF24: 'blraa x8, x16',
        0x289608: 'mov x17, #0x588', 0x289618: 'blraa x8, x16',
        0x30BA44: 'movk x16, #0x7853, lsl #48', 0x30BA48: 'blraa x8, x16',
        0x30BAFC: 'movk x17, #0x7853, lsl #48', 0x30BB00: 'blraa x8, x17',
        0x295580: 'str x20, [x19, #0x4288]', 0x295868: 'bl #0x280828',
        0x1DFCF0: 'str w2, [x1, #0x4ac]', 0x29222C: 'b #0x1e70d4',
        0x292388: 'mov x17, #0x598', 0x2923A4: 'movk x16, #0x5ab0, lsl #48',
        0x2946DC: 'bl #0x1e0028', 0x1E0120: 'cbz x8, #0x1e0158',
        0x1E12A4: 'str xzr, [x20, #0x4288]', 0x1E1304: 'mov w19, wzr',
        0x1E13B0: 'tbnz w19, #0, #0x1e1418', 0x1E1414: 'str xzr, [x20, #0x4288]',
        0x1E1500: 'mov x17, #0x820', 0x1E150C: 'movk x16, #0x5460, lsl #48',
        0x28F214: 'b #0x2cb9c', 0x290C64: 'mov x17, #0x598',
        0x290C84: 'mov x17, #0x7e0', 0x290C90: 'movk x16, #0xe81c, lsl #48',
        0x292874: 'bl #0x1e0028', 0x290514: 'cbz w0, #0x290d6c',
        0x25D680: 'mov w0, wzr', 0x25D684: 'ret',
    })
    g = cfg(d, 0x275AF8, 0x276310)
    mandatory(g, 0x276038, 0x2762A4, 0x2760A0, 0x2760A4, 0x2761A8)
    g[0x2760A4] = {0x2760A8}  # panel predicate returned zero
    mandatory(g, 0x276038, 0x2762A4, 0x2760B0)
    mandatory(cfg(d, 0x276428, 0x276694), 0x276428, 0x276690, 0x276448, 0x276460, 0x276678)
    mandatory(cfg(d, 0x294498, 0x294854), 0x294498, 0x2947D8, 0x2946DC)
    g = cfg(d, 0x1E70D4, 0x1E72D8)
    g[0x1E70F0] = {0x1E70F4}
    mandatory(g, 0x1E70D4, 0x1E72D4, 0x1E7234)
    # Non-null completion. Normal return, not traps. Both predecessors of the
    # cleanup loop either already cleared the slot or set w19=0 to clear it.
    g = cfg(d, 0x1E0028, 0x1E1824)
    g[0x1E0120] = {0x1E0124}
    mandatory(g, 0x1E0028, 0x1E15E8, 0x1E0C94, 0x1E13B0, 0x1E14EC, 0x1E1510)
    assert {p for p in g if 0x1E1308 in g[p]} == {0x1E12A8, 0x1E1304}
    mandatory(g, 0x1E0028, 0x1E12A8, 0x1E12A4)
    g[0x1E13B0] = {0x1E13B4}
    mandatory(g, 0x1E1304, 0x1E1510, 0x1E1414)
    g = cfg(d, 0x28F218, 0x291AF4)
    mandatory(g, 0x290634, 0x291670, 0x290700, 0x290C50, 0x290C94)
    mandatory(g, 0x28F218, 0x290DF4, 0x290510, 0x290514)
    g[0x290514] = {0x290D6C}  # secondary +0x4b0 returns zero
    assert not reachable(g, 0x28F218, 0x290DF4)


def machine(d, variant, bypass):
    pages = (0x5, 0x1DF, 0x1E0, 0x1E1, 0x1E7, 0x1E8, 0x1EC, 0x25D, 0x260, 0x261,
             0x275, 0x276, 0x280, 0x28F, 0x292, 0x294, 0x295, 0x298, 0x2A3, 0x301,
             0x306, 0x307, 0x316, 0x32F, 0x33B, 0x9FF)
    m = Lab(d, [p << 12 for p in pages])
    for p in (0x8A2000, 0xB33000):
        m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        m.cpu.mem_write(p, d[p:p+4096])
    m.put(0xB335A8, variant, 'I')
    for table in TABLES:
        addr = word(d, table+32)
        assert addr in (0xB337A4, 0xB33878) and not d[addr] & 1
        m.put(table+32, addr)  # resolve the on-disk pointer in private RAM
        if bypass:
            m.put(addr, 1, 'B')
    m.put(THREAD, T1)
    m.put(D+0x6330, P)
    m.put(D+0x6380, D+0x39000)
    m.put(P+0x370, 5, 'I')
    m.put(P+0x1C8, USER)
    m.put(USER+8, P)
    m.put(HEAD+8, HEAD)
    return m


def begin(m, stage):
    """One type-zero swap, no competing frame or optional tracking list."""
    if not stage:
        return
    source = FRAME+0x1000
    m.put(source, FRAME)
    m.put(FRAME+0xD90, source)
    m.put(FRAME+0x474, 7, 'I')
    m.go(0x1E8AB0, 0x1E8B78, x0=D, x1=source, x2=HEAD, x3=FRAME, sp=SP)
    assert not m.get(source) and m.get(HEAD) == FRAME and m.get(FRAME+0x4AC, 'I') == 1
    # Eligible queue head. Selection, validation and readiness checks succeed.
    m.go(0x2952BC, 0x2952F8, x0=0, x19=D, sp=SP)
    assert m.reg(20) == FRAME
    m.go(0x295534, 0x295554, x25=D+0x59F4)
    m.go(0x295558, 0x295590, x0=0)
    m.go(0x29561C, 0x295868)
    assert m.get(PENDING) == FRAME and not m.get(HEAD) and m.get(HEAD+8) == HEAD
    assert m.get(FRAME+0x4AC, 'I') == 2
    if stage == 4:
        m.go(0x306E50, 0x306E70, x19=FRAME, x20=P)
    if stage >= 3:
        m.go(0x280FC4, 0x280FE8, x19=D)
    assert m.get(FRAME+0x4AC, 'I') == stage


def complete(m, success):
    """Normal, non-LPR completion tail. Empty optional release lists."""
    m.go(0x1E0C7C, 0x1E0CA8, x8=success, x20=D, sp=SP)
    assert m.get(FRAME+0x4AC, 'I') == (5 if success else 8)
    m.go(0x1E0D64, 0x1E1404, x8=FRAME, fp=SP+0x300)
    assert m.reg(0) == FRAME
    m.go(0x1E1414, 0x1E1424)  # assume the release returned
    m.go(0x1E14E4, 0x1E14EC)
    assert m.reg(0) == HEAD
    m.go(0x1E14F0, 0x1E14FC)
    m.go(0x28F208, 0x28F214)
    assert m.reg(0) == D+0x6370 and not m.reg(1) and not m.get(PENDING)


def clear(m, stage, reset):
    if stage not in (3, 4):
        m.go(0x2921B8, 0x2923BC)
        assert m.get(HEAD) == (FRAME if stage else 0)
        return
    m.put(P+0x3F6C, reset, 'B')
    m.go(0x2921B8, 0x2921F8)
    m.go(0x3073CC, 0x3073D8)
    if reset:
        m.go(0x292210, 0x29222C)
        assert m.reg(0) == D and m.reg(1) == 0
        m.go(0x1E70D4, 0x1E7104)
        m.go(0x1E7190, 0x1E71A4)
        assert m.reg(1) == FRAME and m.reg(3) == 8
        m.go(0x1E7210, 0x1E7220)
        m.go(0x1E7230, 0x1E7238)
    else:
        # Main +0x3e8 says idle on both tests. Omit ancillary callbacks.
        m.go(0x292210, 0x292264)
        m.go(0x29227C, 0x292304, x0=0)
        m.go(0x29231C, 0x292384, x0=0)
        m.go(0x294498, 0x29454C)
        m.go(0x29454C, 0x294674)
        assert (m.reg(0), m.reg(1)) == (P, 7)
        m.go(0x29468C, 0x2946DC)
        assert m.reg(0) == D and m.reg(1) == 1
        complete(m, 1)


def power(m, on, drain):
    assert [m.reg(i) for i in range(5)] == [D, on, 0, 0, 0]
    outer = m.cpu.context_save()
    m.go(0x1ECE4C, 0x1ECF08)
    m.go(0x1ECF18, 0x1ECF24)
    desc = m.reg(1)
    assert struct.unpack('<4I4B', m.cpu.mem_read(desc, 20)) == (1, 0, 0, on, 1, 1, 0, 0)
    m.put(SP+0x68, D+0x59F5)
    m.go(0x28F61C, 0x28F86C, x19=D, x21=desc, sp=SP)
    # On a full controller-off branch, take the queue tail after any temporary
    # off swap has completed. Test both values of the queue-preservation flag.
    if not on:
        m.put(D+0x6108, int(not drain), 'B')
        have = bool(m.get(HEAD))
        m.go(0x29278C, 0x292868 if have and drain else 0x292880, x0=D, sp=SP)
        if have and drain:
            assert m.get(PENDING) == FRAME and not m.get(HEAD)
            assert m.get(FRAME+0x4AC, 'I') == 3
            m.go(0x29286C, 0x292874)
            assert m.reg(0) == D and m.reg(1) == 0
            complete(m, 0)
            m.go(0x292878, 0x292880, x19=D)
    # Other power work, video, notifications, and scheduling are external.
    m.cpu.context_restore(outer)
    assert not m.get(PENDING) and m.state() == (T1, 2)


def trial(d, initial, variant, stage, reset=0, drain=True, bypass=False):
    m = machine(d, variant, bypass)
    writes = []

    def store(cpu, access, address, size, value, data):
        assert size == 8 and value in (FRAME, 0)
        writes.append(cpu.reg_read(UC_ARM64_REG_PC))

    m.cpu.hook_add(uc.UC_HOOK_MEM_WRITE, store, begin=PENDING, end=PENDING+7)
    begin(m, stage)
    m.put(USER+0x18, initial, 'I')
    m.put(ENTRY+0x38, 56, 'I')
    m.put(ENTRY+0x48, 0x32FD80)
    m.put(ENTRY+0x60, P)
    m.go(0x32F928, 0x32FAA4, x0=ENTRY, x1=ENTRY+128, x2=56, x3=0, x4=0,
         x5=G, x6=0, x7=0, sp=SP-0x1000)
    assert m.state() == (T1, 1) and m.reg(6) == 0x32FD80
    m.go(0x261D9C, 0x261DB0, x0=P)
    m.go(0x261DF0, 0x261DF4)
    m.go(0x32FEEC, 0x32FEF0)
    m.go(0x32FF10, 0x32FF18, x19=P)
    m.go(0x275B24, 0x276078)
    m.go(0x27607C, 0x27608C)
    m.go(0x301A34, 0x301A5C)
    # Supported target query. The target getter has already resolved 604.
    m.go(0x301A74, 0x301A8C, x0=1)
    m.go(0x316044, 0x316048, x19=P)
    m.go(0x301AA8, 0x301AEC)
    assert m.reg(0) == int(bypass)
    m.go(0x2760A4, 0x2760B4 if bypass else 0x2760B0, x19=USER)
    if not bypass:
        assert (m.reg(0), m.reg(1)) == (P, 1)
        m.go(0x276310, 0x276340)
        m.go(0x2602C0, 0x2602C8)
        assert m.reg(0) == G
        m.go(0x276358, 0x2763B8)
        assert m.state() == (T1, 2) and m.reg(0) == D
        outer = m.cpu.context_save()
        m.go(0x276428, 0x276448)
        callback = m.cpu.context_save()
        clear(m, stage, reset)
        assert not m.get(PENDING)
        m.cpu.context_restore(callback)
        m.go(0x27644C, 0x276460)
        power(m, 0, drain)
        m.go(0x276464, 0x2764D4)
        assert m.reg(22) == 1 and m.reg(0) == P
        m.go(0x276570, 0x276638)
        m.go(0x276660, 0x276678)
        assert m.get(USER+0x24, 'I') == 1
        power(m, 1, drain)
        m.cpu.context_restore(outer)
        m.go(0x2763BC, 0x2763FC)
    # Assume intervening restore callbacks return without a new swap.
    m.go(0x276114, 0x276158 if initial == 3 else 0x276120, x19=USER)
    m.go(0x33B430, 0x33B464, sp=SP)
    m.go(0x2761AC, 0x276204, x19=USER)
    m.go(0x27628C, 0x2762A4)
    assert m.reg(0) == int.from_bytes(b'D103', 'big') and m.state() == (T1, 1)
    assert bool(m.get(PENDING)) == bypass
    assert bool(m.get(HEAD)) == (stage == 2 and not drain)
    expected = [0x295580] if stage else []
    if stage and not bypass:
        expected.append(0x2923B8 if stage == 2 else 0x1E7234 if reset else 0x1E1414)
        if stage == 2 and drain:
            expected += [0x292844, 0x1E1414]
    assert writes == expected
    # Pass the result, without fabricating a pending swap, to both tests
    # used for a later preset mode change. Vary the early-wait flag.
    for early in (0, 1):
        m.put(D+0x5AE4, early, 'B')
        m.put(SP+0x68, D+0x59F5)
        m.go(0x28F62C, (0x28F66C if early else 0x28F768) if bypass else 0x28F86C,
             x19=D, sp=SP)
    return bool(m.get(PENDING)), bool(m.get(HEAD))


def audit():
    d = image()
    fixed(d)
    cases = [(0, 0, True), (2, 0, True), (2, 0, False),
             (3, 0, True), (3, 1, True), (4, 0, True), (4, 1, True)]
    results, controls = [], []
    for initial, variant in product((2, 3), (0, 1)):
        results.extend(trial(d, initial, variant, *case) for case in cases)
        controls.append(trial(d, initial, variant, 3, bypass=True))
    assert not any(p for p, q in results) and all(p for p, q in controls)
    return dict(staged_predicate_cases=len(results), pending_at_D103=sum(p for p, q in results),
                queued_at_D103=sum(q for p, q in results), forced_bypass_controls=len(controls),
                pending_in_controls=sum(p for p, q in controls), live_receipt=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
