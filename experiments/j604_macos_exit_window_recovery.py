"""J604 26D5036l, offline only. Test independent locks for the block types
in the recorded loader replay. Compare a subsequent stop with a subsequent
receipt, without any original payloads, loaders, registry or device requests.
"""
import json
from functools import lru_cache

import unicorn as uc

import bcal_validity_writers_static as validity
from bcal_boot_order_static import DCP_PARTS, calls, code, slot, word
from bcal_registration_static import ADD, Function, registrations
from j604_bcal_gate import D, M, G, L, THREAD, T1, T2, POWER, Lab, image
from j604_macos_exit_window_order import (
    BLM, ACTIVE, VALID, WORK, SP, N, ready, submit, pause, mode_call, resume,
)

# Construction fragment, registered method table, receiver. One synthetic
# target per trial, opaque beyond the wrapper. Stop before executing its body.
TYPES = {
    47:  (0x2CFA98, 0x87B6E0, 0x2D7C4C), 53:  (0x2D9990, 0x87C3F8, 0x2DAC5C),
    5:   (0x237DDC, 0x873D08, 0x2359C0), 3:   (0x237CA0, 0x873B38, 0x236730),
    69:  (0x225004, 0x873110, 0x225780), 8:   (0x1AC834, 0x86E290, 0x1ACF80),
    28:  (0x2ED748, 0x87DAC8, 0x2EE0AC), 27:  (0x2ED688, 0x87D9E0, 0x2EEC2C),
    99:  (0x269F58, 0x876700, 0x26C178), 100: (0x325E68, 0x8A14B0, 0x32CA18),
}
REG, CLOSURE, TARGET, BODY = (D+p for p in (0x55000, 0x56000, 0x57000, 0x58000))


def constructors(d):
    @lru_cache(None)
    def owner(first):
        end = next(q for q in range(first+4, first+0x9000, 4) if word(d, q) == 0xD503237F)
        return Function(d, first, end)

    found = {}
    for pc in calls(d, DCP_PARTS, [ADD])[0][ADD]:
        first = next(q for q in range(pc, pc-0x9000, -4) if word(d, q) == 0xD503237F)
        num, site, helper = owner(first).block(pc)
        if num in TYPES:
            assert num not in found and helper == (num == 100)
            found[num] = (pc, site)
    assert found.keys() == TYPES.keys()
    return found


def wrapper(d, num, pc, site, held, m=None):
    start, vt, callback = TYPES[num]
    p = word(d, vt+0x60)
    slot(d, vt, 0x60, p, 0x01DE)
    assert code(d, p+0x15C, p+0x160)[p+0x15C] == ('bl', '#0x38c6b8')
    assert code(d, p+0x17C, p+0x180)[p+0x17C] == ('braaz', 'x6')
    pages = {s & ~4095 for s in (start, pc, p, p+0x17C, 0x399910, 0x326F24)}
    if m is None:
        m = Lab(d, extra=pages)
        if held:
            m.enter(POWER, T1)
            m.enter(POWER, T1)
    else:
        assert num == 53 and m.state() == ((T1, 2) if held else (0, 0))
    m.put(TARGET+8, M)
    m.put(REG+0x18, 1, 'B')
    regs = dict(x0=REG, x19=TARGET, x20=M, x21=M, x23=1, x22=REG+0x100, x25=M, sp=D+0x70000)
    if num == 100:
        m.go(start, 0x326F80, **regs)
        m.go(0x326F84, 0x326F8C, x0=0)
        m.go(0x326F90, 0x326FC8)
        m.go(0x325E9C, pc)
    else:
        call = next(x for x, (op, arg) in code(d, site, pc).items() if op == 'bl')
        m.go(start, call, **regs)
        m.go(call+4, call+12, x0=0)
        end = {3: 0x237D40, 5: 0x237E88}.get(num, pc)
        m.go(call+16, end)
        if num == 5:
            m.go(0x237EC8, pc)
        if num == 3:
            m.go(0x237E68, 0x237E70)
    assert m.reg(0) == M and m.reg(1) == REG and m.get(REG+0x1C, 'I') == num
    assert m.get(REG+0x18, 'B') == 0 and (m.get(REG) & 0xFFFFFFFF) == vt
    assert m.get(REG+0x48) == callback and m.get(REG+0x60) == TARGET
    m.put(CLOSURE+0x20, M)
    m.put(CLOSURE+0x28, BODY)
    m.put(CLOSURE+0x30, m.get(REG+0x38, 'I'))
    m.put(CLOSURE+0x40, {27: 4, 3: 5}.get(num, 0))
    m.put(THREAD, T2)
    m.go(0x1DCDF4, 0x1DCE10, x0=CLOSURE, x1=REG, x2=D+0x60000, x3=4096)
    assert m.reg(5) == G
    m.go(0x1DCE20, 0x1DCE30)
    m.go(p, p+(0x15C if held else 0x17C), sp=D+0x76000)
    if held:
        assert m.reg(0) == L+8 and m.state() == (T1, 2)
    else:
        assert m.reg(0) == TARGET and m.reg(6) == callback and m.state() == (T2, 1)


def refused(d):
    m = ready(d)
    for p in (0x2CB000, 0x2D9000, 0x2DA000):
        m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.cpu.mem_write(p, d[p:p+4096])
    paused = pause(m)
    mode_call(m)
    assert submit(m, 2) == 'rejected'
    assert not m.get(VALID, 'B') and m.get(ACTIVE, 'B') == 1
    return m, paused


def next_block(d, entry):
    # Same BLM, same lock and actual 47 return before the first 53.
    # An independent trial at each stop. No execution of the 53 body.
    for held in (True, False):
        m, paused = refused(d)
        if held:
            resume(m, paused)
        wrapper(d, 53, *entry, held, m)
        assert not m.get(VALID, 'B') and m.get(ACTIVE, 'B') == 1


def stopped(m, skip=False):
    # Off branch only. Supply completion of intervening external operations.
    m.put(BLM+0x27F7E, int(skip), 'B')
    m.go(0x2CB168, 0x2CB32C if skip else 0x2CB21C, x0=BLM, x2=0, sp=SP)
    if not skip:
        m.go(0x2CB324, 0x2CB32C)
    assert m.get(ACTIVE, 'B') == int(skip)


def recovery(d):
    result = {}
    for case in ('stop_only', 'second_active', 'second_stopped', 'independent_resubmit'):
        m, paused = refused(d)
        resume(m, paused)
        # Check a subsequent stop fragment, not a scheduler or full off path.
        stopped(m, skip=case == 'second_active')
        assert not m.get(VALID, 'B') and m.cpu.mem_read(WORK, 4*N) == bytes([1])*(4*N)
        if case != 'stop_only':
            # Model that other work finished and both levels were released.
            # Replay the two matching release operations on this same lock.
            for n in (1, 0):
                m.go(0x1EDDD8, 0x1EDE0C, x25=L, x20=L+8, x26=THREAD-0x88)
                assert m.state() == (T1 if n else 0, n)
            result[case] = submit(m, 2 if case == 'independent_resubmit' else 3)
        else:
            result[case] = 'invalid'
        assert m.get(VALID, 'B') == int(case in ('second_stopped', 'independent_resubmit'))
    return result


def audit():
    d = image()
    assert registrations(d)['block_47_add'] == ['0x2cfb28']
    entries = constructors(d)
    for num, (pc, site) in entries.items():
        for held in (True, False):
            wrapper(d, num, pc, site, held)
    next_block(d, entries[53])
    src = validity.Sources(d)
    checked = validity.find_writers(d, src)
    validity.reset_and_neighbors(d)
    validity.receiver(d, src)
    return dict(types=sorted(entries), wrapper_trials=2*len(entries),
                after_rejection_53=['waits_if_relocked', 'enters_if_free'],
                fixed_writers=checked['fixed_byte_writers'], recovery=recovery(d),
                live_receipt=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
