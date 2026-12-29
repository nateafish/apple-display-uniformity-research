"""26D5036l J604. Distinguish queueing a swap from selecting it.

Offline fragments only. Synthetic event source, two distinct threads and one
ordinary frame. No display connection, host callback, swap, power operation
or scheduler is run. Reuse the existing exit-window model for enqueue/clear.
"""
from itertools import product
from struct import unpack

from bcal_boot_order_static import DISPLAY, MAIN, SECONDARY, calls, cfg, reachable, slot, verify
from j604_bcal_gate import D, G, L, P, POWER, T1, T2, THREAD, W, Lab, image
from j604_macos_exit_window import FRAME, HEAD, PENDING, SP, begin, clear, fixed

SOURCE = D+0x46000
RECORD = SOURCE+0x20
S = D+0x60000
EVENT_TABLE = 0x870fd8


def sites(d):
    fixed(d)
    for table, off, func, tag in (
        (DISPLAY, 0xb88, 0x28a854, 0xdcf4), (DISPLAY, 0x590, 0x294854, 0x1f31),
        (DISPLAY, 0x588, 0x29489c, 0x7853), (DISPLAY, 0x5a8, 0x1e4884, 0x4bc8),
        (DISPLAY, 0x560, 0x1e49ac, 0x6ac4), (DISPLAY, 0x848, 0x28f104, 0x8958),
        (DISPLAY, 0x378, 0x2975d4, 0xf0d6),
        (SECONDARY, 0xc0, 0x301bac, 0x72e0), (MAIN, 0x6e0, 0x261ce0, 0x8ecf),
        (EVENT_TABLE, 0x60, 0x1d354c, 0x8b05),
        (EVENT_TABLE, 0x68, 0x1f8f74, 0x608e),
    ):
        slot(d, table, off, func, tag)
    verify(d, {
        0x337014: 'str x21, [x22, #0x2770]', 0x28a854: 'ldr x0, [x0, #0x2770]',
        0x283bd0: 'adrp x16, #0x289000', 0x283bd4: 'add x16, x16, #0x5d0',
        0x283bf0: 'bl #0x1f95d8', 0x283bfc: 'str x0, [x19, #0x65a0]',
        0x283c20: 'bl #0x27d57c', 0x27d5f4: 'b #0x32b38',
        0x294868: 'ldaddal w9, w8, [x8]', 0x29488c: 'ldr x4, [x16, #0x68]!',
        0x1f8f74: 'ldr x1, [x0, #0x68]', 0x1f9118: 'strb w9, [x20, #1]',
        0x1f9130: 'b #0x2d668', 0x27d2e0: 'bl #0x329a0',
        0x32a1c: 'adrp x16, #0x32000', 0x32a20: 'add x16, x16, #0x770',
        0x327a0: 'b #0x327a4', 0x3281c: 'bl #0x32950', 0x32968: 'bl #0x2caf8',
        0x2cb38: 'b #0x38c6b8', 0x32850: 'strb wzr, [x28, #1]',
        0x32868: 'ldp x0, x8, [x28, #8]', 0x3286c: 'blraaz x8',
        0x1f9158: 'ldr x8, [x19, #0x80]', 0x1f9164: 'blraaz x8',
        0x32ff54: 'cbz w0, #0x33006c', 0x330084: 'bl #0x297f48',
        0x298110: 'bl #0x29871c', 0x298c34: 'blraa x8, x16',
        0x28f3d0: 'tbz w8, #0, #0x28f538', 0x28f4ec: 'movk x16, #0x1f31, lsl #48',
        0x28f52c: 'bl #0x27d724', 0x28f6a4: 'bl #0x27d724', 0x28f860: 'bl #0x27d724',
        0x2954dc: 'ldrb w8, [x25, #0xf0]', 0x295508: 'cbz w0, #0x295534',
        0x301bac: 'ldr w8, [x0, #0x3ea0]', 0x301bb0: 'cmp w8, #4',
        0x295530: 'tbz w0, #0, #0x295764', 0x295580: 'str x20, [x19, #0x4288]',
    })
    # The same numeric slot on a different object does not denote this method.
    paths = [(0x2762a4, 0x276310), (0x32ff1c, 0x330088), (0x297f48, 0x298138),
             (0x29871c, 0x298c38), (0x28f218, 0x28f86c)]
    direct, tags = calls(d, paths, [0x27d724], [0x1f31, 0x7853])
    assert tags == {0x1f31: [0x28f4ec], 0x7853: []}
    assert direct[0x27d724] == [0x28f52c, 0x28f6a4, 0x28f860]
    graph = cfg(d, 0x28f218, 0x291af4)
    assert 0x28f538 in graph[0x28f3d0]
    graph[0x28f3d0] = {0x28f538}
    assert all(not reachable(graph, 0x28f3c4, p) for p in (0x28f4f0, 0x28f52c))
    assert all(reachable(graph, 0x28f3c4, p) for p in (0x28f6a4, 0x28f860))


def setup(d):
    pages = (0x5, 0x2c, 0x2d, 0x32, 0x385, 0x386, 0x1df, 0x1e4, 0x1e8, 0x1f8,
             0x1f9, 0x261, 0x283, 0x289, 0x28a, 0x28f, 0x292, 0x294, 0x295, 0x297,
             0x298, 0x301, 0x337, 0x9ff)
    m = Lab(d, extra=[p << 12 for p in pages])
    m.put(THREAD, T1)
    m.put(D+0x6330, P)
    m.put(HEAD+8, HEAD)
    m.go(0x337014, 0x337018, x21=W, x22=D)
    m.go(0x28a854, 0x28a858, x0=D)
    assert m.reg(0) == W and m.get(W+0x10) == L and m.get(G+0x10) == W
    m.go(0x329f8, 0x32a1c, x19=L)
    # Supply successful allocation, class bookkeeping and an empty work list.
    m.go(0x283bd0, 0x283bf0, x19=D, sp=S)
    assert m.reg(0) == D and m.reg(1) & 0xffffffff == 0x2895d0
    m.go(0x1f95d8, 0x1f9608)
    m.go(0x1f9610, 0x1f964c, x0=SOURCE)
    m.go(0x1f8fac, 0x1d35e4)
    m.go(0x1d35f4, 0x1d35f8)
    m.go(0x1d3608, 0x1d360c)
    m.go(0x1d3610, 0x1d3644)
    m.go(0x1f9000, 0x1f9010)
    fields = {0: EVENT_TABLE, 0x18: D, 0x28: SOURCE, 0x30: 0x1f9140, 0x58: RECORD,
              0x60: 0, 0x68: 0x1f9080, 0x70: 0, 0x78: 0x1f9140, 0x80: 0x2895d0}
    assert all(m.get(SOURCE+off) & 0xffffffff == val for off, val in fields.items())
    m.go(0x283bfc, 0x283c00, x19=D, x0=SOURCE)
    m.go(0x283c1c, 0x27d594, x0=W)
    m.go(0x1d354c, 0x1d3550, x0=SOURCE)
    assert m.reg(0) == RECORD and m.get(SOURCE+0x10) == W
    m.go(0x32b60, 0x32bf0, x19=L, x20=RECORD)
    assert m.get(RECORD+0x18) == L and m.get(L+0x30) == RECORD
    return m

def signal(m):
    # Explicit opportunity for a signal. No claim that the preset supplied it.
    m.go(0x294854, 0x294880, x0=D, sp=S)
    assert m.reg(0) == SOURCE
    m.go(0x1f8f74, 0x1f8f78)
    assert m.reg(1) & 0xffffffff == 0x1f9080
    m.go(0x1f9080, 0x2d668)
    assert m.reg(0) == L+0x18
    m.go(0x2d680, 0x2d6f0)  # no waiter service
    assert (m.get(D+0x6598, 'I'), m.get(RECORD+1, 'B'), m.get(L+0x18)) == (1, 1, 1)


def worker(m, depth):
    # Test a fresh attempt at the same entrance at each lock depth. Stop
    # before the scheduler on contention, before selection on success.
    m.put(THREAD, T2)
    m.go(0x32818, 0x2cb38 if depth else 0x3286c, x19=L, x20=L+0x18, x23=L+0x30,
         x25=1, sp=S+0x1200)
    if depth:
        assert m.reg(0) == L+8 and m.state() == (T1, depth)
        assert m.get(RECORD+1, 'B') == 1 and m.get(D+0x6598, 'I') == 1
        return
    assert m.state() == (T2, 1) and not m.get(RECORD+1, 'B')
    assert m.reg(0) == SOURCE and m.reg(8) & 0xffffffff == 0x1f9140
    m.go(0x1f9140, 0x1f9164)
    assert m.reg(0) == D and m.reg(8) & 0xffffffff == 0x2895d0
    m.go(0x2895d0, 0x289604)
    assert m.reg(0) == D and not m.get(PENDING)


def select(m, ready, early, mode):
    # At the ordinary queue-head choice, after earlier eligibility tests
    # are assumed to have allowed this pass. Use type 0 and no tracked item.
    have = bool(m.get(HEAD))
    m.go(0x295220, 0x2952a4 if have else 0x2952e0, x19=D, sp=SP, x25=D+0x59f4)
    if not have:
        assert not m.get(PENDING)
        return
    m.go(0x28f104, 0x28f110)
    assert not m.reg(0)
    m.go(0x2952bc, 0x2952f8)
    assert m.reg(20) == FRAME and m.get(FRAME+0x4ac, 'I') == 2
    assert not m.get(D+0x42b8) and not m.get(P+0x1e28)
    m.go(0x1e4884, 0x1e4888)
    m.go(0x295310, 0x29544c)
    m.go(0x261ce0, 0x261d98)
    assert m.reg(0) == 1
    m.go(0x29546c, 0x295480)
    assert m.get(D+0x5ae4, 'B') == early
    m.go(0x295498, 0x2954f0 if early else 0x295518, x0=1)
    if early:
        assert m.reg(0) == P+0x10
        m.go(0x301bac, 0x301bb8)
        assert m.reg(0) == int(mode != 4)
        m.go(0x295508, 0x295534 if mode == 4 else 0x295518)
    if early and mode == 4:
        m.go(0x295534, 0x295554)
    else:
        assert m.reg(0) == D and m.reg(1) == FRAME
        m.go(0x1e49ac, 0x1e4c44)
        assert m.reg(0) == int(ready)
        m.go(0x295530, 0x295554 if ready else 0x295764)
    if ready or (early and mode == 4):
        m.go(0x295558, 0x295590, x0=0)
        m.go(0x29561c, 0x295868)
        assert m.get(PENDING) == FRAME and not m.get(HEAD)
    else:
        assert not m.get(PENDING) and m.get(HEAD) == FRAME


def preset(m, early):
    # Compare the same descriptor with two independent placements of the
    # selected frame. This does not advance wall time or change the lock.
    before = m.state()
    m.put(SP+0x68, D+0x59f5)
    m.put(D+0x5ae4, early, 'B')
    m.go(0x298be8, 0x298c14, sp=SP, x19=D)
    m.go(0x298c24, 0x298c34)
    p = m.reg(1)
    assert m.reg(0) == D and m.reg(2) == 1
    assert unpack('<4I4B', m.cpu.mem_read(p, 20)) == (1, 0, 1, 0, 0, 1, 0, 0)
    m.go(0x28f3c4, 0x28f538, x27=p, sp=SP, x19=D)
    m.go(0x28f538, 0x28f544)
    m.go(0x2975d4, 0x2975f4)
    assert m.reg(0) == 0
    end = (0x28f66c if early else 0x28f768) if m.get(PENDING) else 0x28f86c
    m.go(0x28f55c, end)
    assert m.state() == before
    return end


def audit(d):
    sites(d)
    selected = []
    for case, early, mode in product(('empty', 'held', 'ready'), (0, 1), (2, 4)):
        m = setup(d)
        m.put(P+0x3eb0, mode, 'I')
        m.put(D+0x5ae4, early, 'B')
        m.enter(POWER, T1)
        m.enter(POWER, T1)
        if case != 'empty':
            begin(m, 2)
            clear(m, 2, 0)
            if case == 'held':
                m.put(FRAME+0x478, 1, 'I')  # no matching completed field
        assert not m.get(PENDING) and bool(m.get(HEAD)) == (case != 'empty')
        signal(m)
        for depth in (2, 1):
            worker(m, depth)
            assert not m.get(PENDING) and bool(m.get(HEAD)) == (case != 'empty')
            m.put(THREAD, T1)
            assert preset(m, early) == 0x28f86c
            # Model a later normal release, not a yield during the preset.
            m.go(0x1eddd8, 0x1ede0c, x25=L, x20=L+8, x26=THREAD-0x88)
        assert m.state() == (0, 0)
        worker(m, 0)
        select(m, case == 'ready', early, mode)
        # Separate later check, not an assumption that this placement occurred.
        selected_now = case == 'ready' or (case == 'held' and early and mode == 4)
        assert bool(m.get(PENDING)) == bool(selected_now)
        if selected_now:
            selected.append((case, early, mode))
        assert preset(m, early) == ((0x28f66c if early else 0x28f768)
                                    if selected_now else 0x28f86c)
    assert len(selected) == 5 and selected[0] == ('held', 1, 4)
    print("PASS. All 24 contended attempts retain the event. No frame wait at either depth.")
    print("12 free attempts. Four ready heads selected, plus one mismatched head in mode 4.")


if __name__ == '__main__':
    if not __debug__:
        raise ValueError("enable assertions")
    audit(image())
