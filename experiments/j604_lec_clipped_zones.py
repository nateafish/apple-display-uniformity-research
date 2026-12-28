"""Test what the 35 coefficient words can distinguish in a first-knot case.

Private RAM only. The optional saved input never leaves memory, and its
values, counts and differences are not printed. All public examples are
synthetic. No live display calls, file outputs or hardware model.
"""

import argparse
from collections import Counter
from hashlib import sha256, sha384
from pathlib import Path
from struct import pack, pack_into, unpack, unpack_from

from bcal_isolation import OBJ, X, get
from j604_lec_columns import read_blob, subset
from j604_lec_fractional_knots import FIRST, N, fixture
from j604_lec_offset_codes import COEFF, arithmetic, measured, replay


def synthetic():
    data = bytearray(fixture(512, 1))
    for i in range(N):
        word = (0x1000 | (17*i & 0xfff)) if i % 4 == 0 else (80, 0, 96, 128)[i % 4]
        pack_into("<H", data, 259+12*i, word)
    return bytes(data)


def column(data):
    return tuple(unpack_from("<H", data, 259+12*i)[0] for i in range(N))


def replace(data, words):
    copy = bytearray(data)
    for i, word in zip(range(N), words, strict=True):
        pack_into("<H", copy, 259+12*i, word)
    return bytes(copy)


def single(value):
    return unpack("<f", pack("<f", value))[0]


def running(sums):
    total = 0.0
    for value in sums:
        yield total
        total = single(total+value)
    yield total


def coefficients(total, cap, ratio, left, right):
    # Evaluate the reducer separately. Match its float32 rounding after
    # each divide/multiply, including the conversions of two fixed points.
    unit = 1 << 25
    # 26B123 constant. Rounding the decimal 0.0156 to float32 is one ULP lower.
    constant = unpack("<f", pack("<I", 0x3c7f9725))[0]
    scale = single(single(ratio[0]/ratio[1])*constant)
    a = single(single((left & (unit-1))/unit)/scale)
    b = single(single(((right+unit) % (unit*2)-unit)/unit)/scale)
    mean = single(single(total/N)/cap)
    weight = single(mean*constant)
    return int(single(weight*a)*unit), int(single(single(weight*b)*unit)) & 0xffffffff


def observe(raw, vendor, original, group):
    code = raw[4096:]
    t = replay.Reload(code, vendor, original, group, 1)
    replay.configure(t, tuple((i*73 % N) << 37 for i in range(N)))
    selectors, before, after = [], [], []
    t.r.at(FIRST, lambda m, *_: selectors.append(m.reg_read(X+13)))
    t.r.at(0x2c8a14, lambda m, *_: before.append(tuple(measured(m, j) for j in (1, 5, 0))))
    t.r.at(0x2c8a2c, lambda m, *_: after.append(measured(m, 5)))
    partial, inputs = [], []

    def record(m, pc, *_):
        if pc == 0x2c8a2c:
            partial.append(measured(m, 2))
        elif pc == 0x2c8ad4:
            partial.append(measured(m, 2))
            inputs.append((m.reg_read(X+8), m.reg_read(X+9)))
        else:
            inputs.extend((m.reg_read(X+2), m.reg_read(X+8)))

    for pc in (0x2c8a2c, 0x2c8ad4, 0x2c8b0c):
        t.r.at(pc, record)
    t.m.ctl_flush_tb()

    def one(data, filtered=False):
        selectors.clear()
        before.clear()
        after.clear()
        partial.clear()
        inputs.clear()
        request = replay.isolated(code, data)
        assert t.r.accept(*request)
        t.samples = request[3]
        trace, bank = replay.full(t, zero=filtered)
        assert len(trace) == 36507 and len(before) == len(after) == len(selectors) == N
        assert dict(trace)[replay.BASE+16] == 0x11107c
        first = get(t.m, OBJ+0x1a0, "H")[0]
        ref, _, cap = before[0]
        assert 0 < ref < cap and int(ref) <= first and selectors == [int(ref)]*N
        for i, ((r, value, limit), result) in enumerate(zip(before, after, strict=True)):
            a, b, c, d = (v & 8191 for v in unpack_from("<4H", data, 259+12*i))
            expect = (a | b << 16, c | d << 16, 0)
            assert unpack_from("<3I", bank, 0x4800+12*i) == ((0, 0, 0) if filtered else expect)
            assert (r, value, limit) == (ref, arithmetic(a), cap)
            assert result == max(0, min(cap, single(r+value)))
        words = dict(trace)
        stats = tuple(words[COEFF+4*i] for i in range(35))
        assert list(running(after)) == partial and len(inputs) == 3
        assert coefficients(partial[-1], cap, *inputs) == stats[:2]
        return trace, bank, tuple(after), stats

    return one


def compare(raw, vendor, original, group, public):
    run = observe(raw, vendor, original, group)
    words = column(original)
    counts = Counter((arithmetic(v) > 0)-(arithmetic(v) < 0) for v in words)
    assert counts[-1] and counts[1]
    a = run(original)
    z = run(original, filtered=True)
    assert a[0] == z[0] and a[1] != z[1] and a[2:] == z[2:]
    control = bytearray(a[1])
    for j in replay.DATA:
        control[j:j+4] = bytes(4)
    assert control == z[1]
    variants = {
        "low": replace(original, (v ^ 0xfff if v & 4096 else v for v in words)),
        "negative": replace(original, (0 if v & 4096 else v for v in words)),
        "positive": replace(original, (0 if arithmetic(v) > 0 else v for v in words)),
        "reverse": replace(original, reversed(words)),
        "other": subset(original, 14),
        "first": subset(original, 1),
        "all": subset(original, 15),
    }
    trials = {key: run(value) for key, value in variants.items()}
    for trace, _, _, _ in trials.values():
        assert all(p == q and (v == w or p-replay.BASE in replay.DATA or
                   COEFF <= p < COEFF+8)
                   for (p, v), (q, w) in zip(trace, a[0], strict=True))
    low, negative, positive, reverse, other, first, all_zero = trials.values()
    assert a[1] != low[1] and a[2:] == low[2:]
    assert a[1] != other[1] and a[2:] == other[2:]
    assert first[2:] == all_zero[2:] and all_zero[1] == z[1]
    assert a[2] != reverse[2] and a[2][::-1] == reverse[2]
    assert 1 == len(set(all_zero[2]))
    ref = all_zero[2][0]
    assert all(n+p == v+ref for v, n, p in zip(a[2], negative[2], positive[2], strict=True))
    assert run(original) == a
    if public:
        assert counts == Counter({-1: 504, 0: 504, 1: 1008})
        assert a[3] == reverse[3] and all(x != y for x, y in zip(a[2], reverse[2]))
        assert all(a[3][:2] != row[3][:2] for row in (negative, positive, all_zero))
    return counts, a[2:], {k: v[2:] for k, v in trials.items()}

def reduction(raw, vendor, group):
    data = replace(synthetic(), [4096]*504+[0]*504+[2500]*504+[1500]*504)
    run = observe(raw, vendor, data, group)
    forward = run(data)
    reverse = run(replace(data, reversed(column(data))))
    assert forward[2] == reverse[2][::-1]
    for row, total, pair in ((forward, 2790290.0, (670120, 38235)),
                             (reverse, 2790252.0, (670111, 38234))):
        assert sum(row[2]) == 2790333.0
        assert list(running(row[2]))[-1] == total
        assert row[3][:2] == pair
    assert forward[3][2:] == reverse[3][2:]
    assert run(data) == forward


def audit(raw, vendor, saved=None):
    assert sha256(raw).hexdigest() == replay.REFERENCE
    assert sha384(vendor).hexdigest() == replay.VENDOR
    assert unpack_from("<I", raw, 4096+0x396114)[0] == 0x3c7f9725
    inputs = [synthetic()]
    if saved is not None:
        inputs.append(read_blob(saved/"A-original.adcl"))
    for index, data in enumerate(inputs):
        a, b = (compare(raw, vendor, data, g, index == 0) for g in (0, 2))
        assert a == b
    for group in (0, 2):
        reduction(raw, vendor, group)
    print("26 synthetic passes. Verified every running sum and the two final conversions.")
    print("Reversing S3 can leave all 35 words unchanged, or change two through float rounding.")
    if saved is not None:
        print("Saved first-knot checks passed. No per-panel results emitted.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN"))
    parser.add_argument("--pair", type=Path, help="Optional local first-knot example directory")
    args = parser.parse_args()
    main, vendor = replay.apple() if args.apple else (p.read_bytes() for p in args.files)
    audit(main, vendor, args.pair)
