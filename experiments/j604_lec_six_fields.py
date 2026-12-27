"""Distinguish six BCAL fields, LEC control bits and downstream software reports.

Read only two known DCP versions. Perturb synthetic data, never a panel
record. Job events and returned codes are supplied independently in RAM.
"""
import argparse
from collections import Counter
from hashlib import sha256, sha384
from pathlib import Path
from struct import pack

from j604_lec_bits_columns import GROUPS, N, PORT, WINDOWS, columns, staged
from j604_lec_current_reports import (Joint, REFERENCE, SHARED, STAGED, report,
                                      scaling, sources, uc)
from j604_lec_done_rows import WORDS


def change(mini, column, bit):
    data = bytearray(mini)
    off = columns.SAMPLES+column*2+bit//8
    for p in range(off, off+12*N, 12):
        data[p] ^= 1 << (bit % 8)
    assert sum(a != b for a, b in zip(mini, data, strict=True)) == N
    return bytes(data)


def pack_tables(raw, vendor, mini):
    if vendor:
        trace, coeff = columns.trial(raw[4096:], vendor, mini, 0)
        base = columns.BASE
    else:
        trace, coeff = staged.trial(raw[4096:], mini)
        base = staged.BANK
    ctrl = [v for a, v in trace if a-base == 16]
    assert len(ctrl) == 2 and all(w & 60 == 60 for w in ctrl)
    table = {PORT+a-base: v for a, v in trace}
    arrays = tuple(pack(f"<{(hi-lo)//4}I", *(table[a] for a in range(lo, hi, 4)))
                   for lo, hi in WINDOWS)
    return trace, arrays, coeff


def deltas(column, bit, base):
    start, stride, lo, hi, width = GROUPS[int(column >= 2)]
    assert lo <= column < hi and (width, stride) == ((14, 10) if column < 2 else (13, 3))
    if bit >= width:
        return {}
    loc = base+start+4*((column-lo)//2)
    return {loc+4*stride*i: 1 << (bit+16*(column % 2)) for i in range(N)}


def audit(raw, vendor=None):
    assert sha256(raw).hexdigest() == (REFERENCE if vendor else STAGED)
    if vendor:
        assert sha384(vendor).hexdigest() == columns.VENDOR
    name = "26B123" if vendor else "26D5036l"
    mini = columns.fixture()[0]
    trace, reference, original = pack_tables(raw, vendor, mini)
    o = Joint(raw, vendor)
    o.grid.m.mem_map(SHARED+0x2000, 0x2000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    factor, divisor = scaling(o.grid, 9)
    assert (reference, original) == (o.tables[0], o.tables[2])
    cleared, recomputed = o.tables[1], o.tables[3]

    def paired(arrays, bits, coeff=original):
        o.tables = (arrays, cleared, coeff, recomputed)
        out = report(o, 9, factor, divisor, bits, False, WORDS, WORDS, True, True)
        for (lo, hi), buf in zip(WINDOWS, arrays, strict=True):
            assert o.cpu.mem_read(lo, hi-lo) == buf
        return out

    ref = paired(reference, 15)
    assert all(paired(reference, bits) == ref for bits in range(15))
    totals = Counter()
    seen = {reference}
    for column in range(6):
        for bit in range(16):
            out, arrays, fresh = pack_tables(raw, vendor, change(mini, column, bit))
            expected = deltas(column, bit, columns.BASE if vendor else staged.BANK)
            for (a, before), (b, after) in zip(trace, out, strict=True):
                assert a == b and before ^ after == expected.pop(a, 0)
            assert not expected
            changed = [j for j in range(35) if fresh[j] != original[j]]
            # These fixtures choose the first knot. Other knots have their
            # own effects when selected by a different statistics input.
            assert changed == ([0, 1] if column == 2 and bit < 13 else [])
            totals["new_coefficients"] += bool(changed)
            if arrays == reference:
                assert bit >= (14 if column < 2 else 13)
                totals["discarded"] += 1
                continue
            assert arrays not in seen
            seen.add(arrays)
            totals["gain" if column < 2 else "offset"] += 1
            for bits in range(16):
                assert paired(arrays, bits) == ref
                totals["jobs"] += 1
    assert len(seen) == 81
    assert totals == dict(gain=28, offset=52, discarded=16, new_coefficients=13, jobs=1280)
    assert paired(cleared, 15) == ref
    other = paired(cleared, 15, recomputed)
    assert other[0] != ref[0] and other[3] != ref[3] and other[4] == ref[4]
    assert sum(x != y for x, y in zip(other[1], ref[1])) == (6 if vendor else 10)
    assert sum(x != y for x, y in zip(other[2], ref[2])) == 577
    assert paired(reference, 15) == ref
    print(name, "96 synthetic single-bit inputs over six fields:", dict(totals))
    print("81 tables x 16 control patterns. Fixed Mapper/LTS inputs and original coefficients.")
    print("Controls detected re-computation. No LEC electronics or light output simulated.")


def main():
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--files", type=Path, help="directory with 26B123.dcp and 26B123.dven")
    args = parser.parse_args()
    args.file = None
    if args.staged:
        audit(sources(args)[0][2])
    else:
        audit((args.files / "26B123.dcp").read_bytes(), (args.files / "26B123.dven").read_bytes())


if __name__ == "__main__":
    main()
