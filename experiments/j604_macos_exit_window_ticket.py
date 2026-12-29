"""26D5036l J604. Power tickets and the last two run-mode calls before stop.

Offline DCP slices, synthetic display, callbacks and lock owners only. Do not
trigger a preset change, a calibration exit, power transitions or a display RPC.
"""
from collections import Counter
from itertools import product
import json

import unicorn as uc

from bcal_boot_order_static import DCP_PARTS, calls, cfg, mandatory, verify
from j604_bcal_gate import D, G, P, T1, T2, L, Lab, POWER, BLOCK, image
from j604_macos_exit_window_eligibility import CURRENT, STARTED, LAST, SERVING, finish, transition
from j604_macos_exit_window_frame import fresh, power, stop
from j604_macos_exit_window_order import mode_call, drop, submit

S, BODY, VIDEO, TIMING, COLOR = (D+off for off in (0x60000, 0x50000, 0x51000, 0x52000, 0x53000))
INITIAL, BUSY = D+0x5B08, P+0x3F61


def check(d):
    assert calls(d, DCP_PARTS, [0x291AF4])[0][0x291AF4] == [0x28F390, 0x298778]
    verify(d, {
        0x330078: 'eor w8, w8, #1', 0x33007C: 'orr w3, w8, w22',
        0x33008C: 'strb wzr, [x21]', 0x2987D8: 'cbnz x24, #0x298948',
        0x298910: 'blraa x8, x17', 0x298C2C: 'mov w2, #1',
        0x291B74: 'bl #0x32c54', 0x291648: 'blraa x8, x16',
        0x28C74C: 'mov x17, #0x590', 0x28C764: 'movk x16, #0x1f31, lsl #48',
        0x31E914: 'bl #0x30b714', 0x31EA78: 'bl #0x30b714',
        0x30B7E4: 'bl #0x27d724', 0x30B880: 'bl #0x30bb4c',
        0x30B944: 'strb wzr, [x25, #0xf61]', 0x30BA8C: 'bl #0x27d724',
    })
    g = cfg(d, 0x28F218, 0x291AF4)
    mandatory(g, 0x28F390, 0x291670, 0x291624)
    g[0x291628] = {0x29162C}
    mandatory(g, 0x28F390, 0x291670, 0x291648)
    mandatory(cfg(d, 0x31E888, 0x31ED78), 0x31E888, 0x31ED34, 0x31E914, 0x31EA78)


def trial(d, previous, changed, extra, *, at_preset=None):
    pages = (0x5, 0x32, 0x2C, 0x283, 0x284, 0x28C, 0x28E, 0x28F, 0x291, 0x297,
             0x298, 0x32F, 0x330, 0x381, 0x385, 0x38C, 0x39A)
    m = Lab(d, extra=[a << 12 for a in pages])
    m.cpu.mem_map(T1, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m.put(D+0x6330, P)
    m.go(0x283184, 0x283194, x0=D)
    m.go(0x28321C, 0x283288, x19=D, x24=D+0x6B80, sp=S)
    m.go(0x28ED8C, 0x28ED9C, x19=D, x22=D+0x5AE4)
    assert m.get(INITIAL, 'B') == 1 and m.get(SERVING) == 0xFFFFFFFF00000000
    m.put(D+0x6120, VIDEO)
    m.go(0x284C00, 0x284C10, x20=D+0x5A84, x22=VIDEO)
    assert m.get(D+0x60EA, 'B') == 1
    m.put(D+0x60DC, 1, 'I')
    m.put(D+0x60D8, 2, 'I')
    m.put(TIMING+0x18, TIMING)
    m.put(COLOR+0x18, COLOR)
    if previous:
        m.go(0x330088, 0x330090, x19=P, x21=INITIAL)
    assert m.get(INITIAL, 'B') == 1-previous
    m.enter(POWER, T1)
    nested = m.enter(POWER, T1)
    # Each ordinary internal request reaches the normal return. No other
    # request intervenes. Stop at each work notification, without servicing it.
    for i in range(2):
        m.go(0x28F384, 0x28F394, x19=D, x20=0, sp=S)
        assert m.get(SERVING, 'I') == m.get(LAST, 'I') == i and m.get(STARTED, 'I')
        m.go(0x291624, 0x291634)
        assert m.reg(0) == D
        assert finish(m)
        assert m.get(SERVING, 'I') == i+1 and not m.get(STARTED, 'I')
    assert m.state() == (T1, 2)
    m.leave(POWER, T1, nested)
    assert m.state() == (T1, 1)
    if extra:
        # Counterfactual: an additional unfinished request outside this pair.
        m.go(0x28F384, 0x28F394, x19=D, x20=0, sp=S)
    m.put(BODY+8, int(not changed), 'B')
    m.go(0x32FE70, 0x32FE90, x19=P, x20=BODY, x22=P+0x3F69)
    if at_preset is not None:
        at_preset(m)
    m.go(0x32FF1C, 0x32FF3C)
    m.go(0x32FF54, 0x297F8C, x0=0)
    m.go(0x297F9C, 0x297FA8)
    m.go(0x298098, 0x298778, x0=1)
    assert (m.reg(24), m.reg(22), m.reg(20)) == (previous | changed, 1, 2)
    assert m.state() == (T1, 2)
    if extra:
        m.go(0x298778, 0x291B54)
        m.go(0x291B58, 0x32C54, x0=0)
        assert m.reg(0) == L and m.reg(1) == D+0x6364
        m.go(0x32C54, 0x2CD8C)
        m.go(0x32C90, 0x32CA4)
        assert m.state() == (0, 0) and m.reg(21) == 2
        m.enter(BLOCK, T2)
        assert m.state() == (T2, 1)
        return 'extra_ticket_wait'
    m.go(0x298778, 0x298798)
    m.go(0x2987A8, 0x2987C0, x0=TIMING)
    if previous or changed:
        m.go(0x2987D0, 0x298950, x0=COLOR)
        m.go(0x2989D4, 0x2989E0)
        m.go(0x2989E4, 0x2989F8, x0=1)
        m.go(0x298A3C, 0x298C14, x0=0)
        m.go(0x298C24, 0x298C34)
        assert m.reg(2) == 1 and m.state() == (T1, 2)
        assert m.get(STARTED, 'I') == 1 and m.get(LAST, 'I') == 2
        return 'preset_off_request'
    # Identical IDs and remaining comparisons. Complete the preset ticket.
    m.go(0x2987D0, 0x2987F0, x0=COLOR)
    m.go(0x298800, 0x29881C, x0=1)
    m.go(0x29882C, 0x298848, x0=2)
    m.go(0x298858, 0x29886C, x0=32)
    m.go(0x298874, 0x29887C)
    m.go(0x298884, 0x29889C, x0=32)
    m.go(0x2988AC, 0x2988DC, x0=1)
    m.go(0x2988E0, 0x2988FC)
    saved = m.cpu.context_save()
    assert finish(m) and m.get(SERVING, 'I') == 3
    m.cpu.context_restore(saved)
    m.go(0x29893C, 0x29821C, x0=0)
    assert m.state() == (T1, 1) and m.reg(8) == 1
    m.go(0x29821C, 0x330090)
    assert not m.get(INITIAL, 'B')
    return 'already_set'


def shutdown(d, busy):
    m = fresh(d)
    p = 0x31E000
    m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.cpu.mem_write(p, d[p:p+4096])
    mode_call(m, switch=transition)
    assert not m.get(BUSY, 'B') and m.get(CURRENT, 'I') == 2
    outer, wait = power(m)
    assert not wait
    if busy:
        # Insert another ongoing transition after A352 for comparison.
        m.put(BUSY, 1, 'B')
    for start, end, target in ((0x31E908, 0x31E914, 1), (0x31EA6C, 0x31EA78, 0)):
        m.go(start, end, x19=P, x20=m.get(D+0x6380))
        assert m.reg(2) == target
        m.go(0x30B714, 0x30B794, sp=S)
        assert m.reg(21) == G
        if busy:
            m.go(0x30B798, 0x30B7B0)
            m.go(0x30B7D8, 0x30B7E4)
            drop(m, T1, 1, BUSY)
            assert submit(m, 2) == 'rejected'
            return 'busy_wait'
        m.go(0x30B798, 0x30B870)
        m.go(0x30B874, 0x30B880)
        assert (m.reg(0), m.reg(2), m.reg(24)) == (P, target, target+1)
        saved = m.cpu.context_save()
        # Only the mode store from the nested method. Assume normal success.
        m.go(0x30C71C, 0x30C728, x22=P, x26=target, x21=target)
        m.cpu.context_restore(saved)
        m.go(0x30B884, 0x30B950, x0=0)
        assert m.get(CURRENT, 'I') == target and not m.get(BUSY, 'B')
        assert m.state() == (T1, 1)
    stop(m, outer)
    assert submit(m, 2) == 'accepted'
    return 'direct_2_1_0'


def audit():
    d = image()
    check(d)
    result = Counter(trial(d, *args) for args in product((0, 1), repeat=3))
    return dict(ticket_trials=result, modes=[shutdown(d, b) for b in (0, 1)], live_receipt=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
