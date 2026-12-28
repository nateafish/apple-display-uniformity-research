"""Trace both CPUs around LTS writeback. The gap between them is hypothetical.

Use only the private emulator and synthetic zone labels. No requests, device
access, or assumptions about a physical row-copy engine.
"""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from struct import pack

from bcal_isolation import get, uc
from j604_lec_lts_grid import BUF, OUTPUT, STACK, Grid
from j604_lec_m3_control import PORT, RAM, image
from j604_lec_packet_lanes import LTS, Lane
from j604_lec_register_sources import REFERENCE, sources

COUNT = 240
HEADER = RAM+0x3774
QUEUE = RAM+0x68d0
RIGHT = (8, 17, 26, 35, 44, 53)


def history(lane, grid, bits, labels):
    """Run the row arithmetic followed by the actual enqueue and vector 73."""
    h, w = grid.h, grid.w
    m, state = lane.cpu, lane.state
    lane.prepare(bits, 1, 20, geometry=(h, w), tail=(0x450000,)*6)
    assert get(m, state, "II") == (h, w)
    assert get(m, state+0x1d, "BB") == (1, 1)
    assert get(m, state+0x30, "B") == (1,)
    lane.put(state-4, 2)
    lane.put(state+0x14, COUNT, COUNT)
    # Synthetic identity in the low 14-bit branch. Distinguish every cell.
    assert len(labels) == h*w and all(0 <= v < 16384 for v in labels)
    lane.put(RAM+0x6334, 8192, 16384, 1 << 19, *range(11), *([1 << 22]*11), *([0]*10))
    m.mem_write(LTS, pack(f">{h*w}H", *labels))
    lane.history.clear()
    for i in range(h):
        lane.go(0x388a, 0x3b96 if i == h-1 else 0x3c08)
    assert lane.history == [(HEADER+4+4*i, 4, v*COUNT) for i, v in enumerate(labels)]
    lane.go(0x3c1a, 0x3b78, r8=state)
    assert get(m, state+0x18, "IB") == (COUNT, 1)
    hi, lo, stride, capacity = grid.descriptor
    lane.put(PORT+0x970, hi, lo, stride, capacity)
    lane.go(0x37c2, 0x3880)
    assert lane.history[-1] == (HEADER, 4, COUNT)
    width, rows = w*4, h+1
    size = width*rows
    assert get(m, QUEUE, "10I") == (
        1, 0x7a7774//4, size//2, width//2, rows, hi, lo//128, stride//128, capacity//128, 0x10348b)
    lane.interrupt(73)
    assert get(m, PORT+0x93c, "I") == (5,)
    assert get(m, PORT+0x944, "5I") == (0x7a7774, hi, lo, stride, capacity)
    assert get(m, PORT+0x166c, "3I") == (size, width, rows)
    src = bytes(m.mem_read(HEADER, size))
    assert src[:4+4*h*w] == pack(f"<{h*w+1}I", COUNT, *(v*COUNT for v in labels))
    return src


def observe(grid, data):
    """Read the proposed destination with DCP code and trace every word."""
    m, reads = grid.m, []
    assert len(data) == grid.descriptor[3]

    def record(cpu, kind, p, n, v, ctx):
        reads.append((p-BUF, n))

    hook = m.hook_add(uc.UC_HOOK_MEM_READ, record, begin=BUF, end=BUF+len(data)-1)
    try:
        m.ctl_flush_tb()
        m.mem_write(BUF, data)
        grid.part(0x2c751c, 0x2c7534, x21=216, sp=STACK)
        grid.part(0x2c75f4, 0x2c7778, x19=OUTPUT, x20=STACK+0x74, x21=STACK+0x62)
    finally:
        m.hook_del(hook)
    expected = [(0, 4)] + [(4+r*grid.stride+4*c, 4) for r in range(grid.h) for c in range(grid.w)]
    assert Counter(reads) == Counter(expected+[(4+4*c, 4) for c in grid.special])
    return get(m, OUTPUT, "54I")


def transfer(grid, src, mode, fill):
    """Three possible layouts, not a claim about how DMA works."""
    width, stride = grid.w*4, grid.stride
    buf = bytearray(pack("<I", fill)*(grid.descriptor[3]//4))
    if mode == "header":
        buf[:4] = src[:4]
        for r in range(grid.h):
            p = 4+r*stride
            buf[p:p+width] = src[4+r*width:4+(r+1)*width]
    else:
        assert mode in ("exact", "rounded")
        for r in range(grid.h+1):
            # Model full bursts only within our synthetic source extent.
            n = width if mode == "exact" else min(stride, len(src)-r*width)
            buf[r*stride:r*stride+n] = src[r*width:r*width+n]
    return bytes(buf)


def audit(raw):
    lane = Lane(raw, image(raw))
    for target in (5, 4):
        g = Grid(raw, target)
        n = g.h*g.w
        last = set(range(g.w-1, n, g.w))
        tests = (tuple(range(1, n+1)), tuple(8192*int(i in last) for i in range(n)),
                 tuple(8192*int(i % g.w == 0) for i in range(n)))
        for case, labels in enumerate(tests):
            src = history(lane, g, 15, labels)
            for bits in (14, 13, 11, 7, 0):
                assert history(lane, g, bits, labels) == src
            values = [v*COUNT for v in labels]
            ideal = g.reference(values)
            if case == 1:
                assert tuple(i for i, v in enumerate(ideal) if v) == RIGHT
            for mode in ("exact", "rounded", "header"):
                for fill in (0, 4096*COUNT):
                    data = transfer(g, src, mode, fill)
                    got = observe(g, data)
                    expected = values.copy()
                    if mode == "exact" and g.w == 56:
                        for i in last:
                            expected[i] = fill
                    assert got == g.reference(expected)
                    changed = tuple(i for i, (a, b) in enumerate(zip(got, ideal)) if a != b)
                    if mode == "exact" and g.w == 56 and (case != 2 or fill):
                        assert changed == RIGHT
                    else:
                        assert not changed
                    if case == 1 and not fill and mode == "exact":
                        assert any(got) == (g.w == 64)
                        g.receipt(got)
        print(f"{g.h}x{g.w}: source width {4*g.w}, pitch {g.stride}, count + {n} words,",
              f"exact-copy padding reads {g.h if g.w == 56 else 0}.")
    print("36 M3 runs, 36 DCP reductions. Transfer models only, no observed hardware data.")


def main(check=audit):
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--file", type=Path, help="local decoded 26D5036l")
    group.add_argument("--files", type=Path, help="local directory containing 26B123.dcp")
    group.add_argument("--apple", action="store_true", help="public 26B123 in memory")
    args = parser.parse_args()
    if args.staged or args.file:
        raw = sources(args)[0][2]
    else:
        if args.apple:
            from j604_linux_lus_check import MEMBER
            from pza_generations import fetch
            raw = fetch(MEMBER)
        else:
            raw = (args.files / "26B123.dcp").read_bytes()
        assert sha256(raw).hexdigest() == REFERENCE
    check(raw)


if __name__ == "__main__":
    main()
