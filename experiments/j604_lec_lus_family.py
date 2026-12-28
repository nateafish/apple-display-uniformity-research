"""Independently match six M4 LCD fields against DCP stores, then replay two.

Addresses are compared between private emulators, never mapped on a display.
"""
import argparse
from bisect import bisect_left
from collections import Counter
from itertools import product
from pathlib import Path

from bcal_isolation import OBJ, OUTPUT, STACK, STREAM, get, put, run, uc
from j604_lec_ah_windows import EARLY, LATE, image
from j604_lec_lcd_window import audit as headers
from j604_lec_stream_flow import BIAS, PTR, PLUS12, scan, span

FIELDS = (0, 4, 8, 60, 112, 632)
LATE_GAPS = (0, 108, 224, 316, 476)
EARLY_GAPS = (0, 120, 248, 356, 488)


def matches(hits, base, early):
    pairs = {}
    for p, op, addr, flags, kind in hits:
        delta = addr-base
        if kind == "memory" and delta in FIELDS:
            assert (op, flags) == ("str", PTR | PLUS12) and delta not in pairs
            pairs[delta] = p
    assert set(pairs) == set(FIELDS)
    assert tuple(pairs[k]-pairs[0] for k in FIELDS[:-1]) == (
        EARLY_GAPS if early else LATE_GAPS)
    return pairs[0], pairs[632]


def emulate(raw, base, early, sites):
    start, code = span(raw)
    first, last = (p-start for p in sites)
    cpu = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    a = first & ~4095
    cpu.mem_map(a, ((last+4096) & ~4095)-a, 5)
    cpu.mem_write(a, code[a:last+4])
    for p in (OBJ, STREAM, STACK):
        cpu.mem_map(p, 4096, 3)
    writes = []

    def record(m, k, addr, width, value, _):
        if addr >= OUTPUT:
            assert width == 4
            writes.append((addr, value & 0xffffffff))

    cpu.hook_add(uc.UC_HOOK_MEM_WRITE, record)
    for bias in (0, BIAS):
        cpu.mem_map((OUTPUT+base+bias) & ~4095, 4096, 3)
    regs = dict(x19=STREAM, x20=OBJ, sp=STACK)
    trials = 0
    for bias, group in product((0, BIAS), (0, 2)):
        put(cpu, STREAM, "QII", OUTPUT, BIAS-bias, bias)
        put(cpu, OBJ+0xb0, "I", group)
        limits = OBJ+0x348+72*group
        dest = OUTPUT+base+bias
        for shape, valid in product(((10, 9, 4), (7, 6, 2)), (1, 0)):
            n, single, double = shape
            put(cpu, limits+0x3e, "4HB", n, single, 2, double, valid)
            header = (n << 8 | double << 4 | single) if valid else 0xa49
            writes.clear()
            run(cpu, first-(84 if early else 96), first+4, **regs)
            assert writes == [(dest, header)] and get(cpu, dest, "I") == (header,)
            trials += 1
        # Test the row calculation with an already clamped minimum and the
        # normal dimensions. Signed Q16 temperatures include a negative control.
        for scale in (0, -20):
            axis = tuple((scale+3*j) << 16 for j in range(10))
            put(cpu, limits, "10i", *axis)
            put(cpu, limits+0x3e, "4HB", 10, 9, 2, 4, 1)
            put(cpu, STACK, "Q", OBJ+0x348)
            for value in sorted({min(axis[-1], max(axis[0], t+d)) for t in axis for d in (-1, 0, 1)}):
                writes.clear()
                reg = "x24" if early else "x26"
                run(cpu, last-(92 if early else 100), last+4, **regs, **{reg: value & 0xffffffff})
                expected = bisect_left(axis, value)
                assert writes == [(dest+632, expected)]
                assert get(cpu, dest+632, "I") == (expected,)
                trials += 1
    assert trials == 240
    return trials


def targets(offsets):
    return {name: {0x80000+value+i for i in FIELDS} for name, value in offsets.items()}


def audit(modern, offsets=None, scans=None):
    assert set(modern) == set(EARLY) | set(LATE)
    offsets = headers(modern) if offsets is None else offsets
    counts = Counter()
    for name, raw in modern.items():
        base = 0x80000+offsets[name]
        terms = {base+v for v in FIELDS}
        hits, count = scans[name] if scans is not None else scan(raw, full=True, extra=terms)
        counts.update(count)
        early = name in EARLY
        sites = matches(hits, base, early)
        count = emulate(raw, base, early, sites)
        print(name, hex(base), hex(base+632), count, "replays")
    assert counts["instructions"] == 8579788
    print("6 matching memory sites per file. 2400 header and row tests. Synthetic values.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--files", type=Path)
    mode.add_argument("--apple", action="store_true")
    args = parser.parse_args()
    audit({name: image(name, args.files) for name in (*EARLY, *LATE)})
