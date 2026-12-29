"""What can 35 computed words plus both complete LUS groups distinguish?

Original offline routines, synthetic BCAL, pinned public board tables. Compare
the modeled static outputs directly. No live services or hardware access.
"""

from collections import Counter
from hashlib import sha256, sha384
from itertools import combinations

import j604_macos_lus_replay as read
from j604_lec_fractional_knots import AXIS, VALUES, fixture
from j604_macos_lus_source import arguments

dual = read.dual


def coefficients(stores):
    words = tuple(value for p, value in sorted(stores)
                  if dual.STATS <= p < dual.STATS + 140)
    assert len(words) == 35
    return words


def offsets(stores, mask):
    # Interpret the actual stores independently of the receiver's input.
    words = [value for p, value in stores if dual.OFFSET <= p < dual.OFFSET + 12*dual.N]
    assert len(words) == 3*dual.N and not any(words[2::3])
    want = tuple(0 if mask & (1 << i) else value for i, value in enumerate(VALUES))
    for lo, hi in zip(words[::3], words[1::3], strict=True):
        assert (lo & 65535, lo >> 16, hi & 65535, hi >> 16) == want
    return want


def fixed_outputs(stores):
    return tuple((p, value) for p, value in stores
                 if not dual.OFFSET <= p < dual.OFFSET + 12*dual.N)


def sweep(code, shift, group, board, reference, samples, selected, host, expected):
    t = dual.new_display(code, shift, group, board, reference, samples[0])
    baseline = None
    patterns, stats = [], []
    for mask, sample in enumerate(samples):
        off, stores, calculated = t.cycle(reference, sample[3], update=sample, fill=0x5a)
        if not mask:
            baseline = off, fixed_outputs(stores), calculated
        assert (off, fixed_outputs(stores)) == baseline[:2]
        patterns.append(offsets(stores, mask))
        stats.append(coefficients(calculated))
        if host is not None:
            assert read.sweep(t, host, expected, bool(mask & 1)) == 0
    assert len(set(patterns)) == 16
    # A pair should have identical statistics iff it agrees on the sampled columns.
    for i, j in combinations(range(16), 2):
        assert (stats[i] == stats[j]) == ((i ^ j) & selected == 0), (selected, i, j)
    distinct = 1 << selected.bit_count()
    assert sorted(Counter(stats).values()) == [16 // distinct]*distinct
    assert stats[selected] == stats[15] and stats[15 ^ selected] == stats[0]
    for i, j in ((selected, 15), (15 ^ selected, 0)):
        count = sum(a != b for a, b in zip(patterns[i], patterns[j], strict=True))
        assert count * dual.N == (4 - selected.bit_count()) * 2016

    # Retained source bytes, invalid BCAL. Then independently restore the original.
    t.set_block(samples[0], active=True)
    _, _, fallback = t.cycle(reference, samples[15][3], fill=0x9b)
    if host is not None:
        assert read.sweep(t, host, expected, False) == 0
    for a, b in combinations((stats[0], stats[15], coefficients(fallback)), 2):
        assert [i for i in range(35) if a[i] != b[i]] == [0, 1]
    off, stores, calculated = t.cycle(reference, samples[0][3], update=samples[0], fill=0x77)
    assert (off, fixed_outputs(stores), calculated) == baseline
    assert offsets(stores, 0) == patterns[0]
    if host is not None:
        assert read.sweep(t, host, expected, True) == 0
    return tuple(stats), coefficients(fallback)


def public_inputs(primary, vendor, newer):
    assert sha256(primary).hexdigest() == dual.REFERENCE
    assert sha384(vendor).hexdigest() == dual.VENDOR and vendor == newer
    parser = dual.Parser(primary[4096:])
    parser.entire_vendor(vendor)
    board = parser.requests
    assert [b[0] for b in board] == [48, 70, 55, 55] + [54]*260
    reference = dual.reference_for(vendor, board)
    _, expected = read.capture.pair.parse(read.reference.reference(newer))
    assert expected == read.capture.pair.parse(read.capture.board_snapshot(reference))[1]
    return primary[4096:], board, reference, expected


def audit(v, k, d, primary, vendor, newer):
    old, board, reference, expected = public_inputs(primary, vendor, newer)
    host = read.Host(v, k)
    cases = [(pt, 1 << i) for i, pt in enumerate(AXIS)]
    cases.extend(((a+b)//2, 3 << i) for i, (a, b) in enumerate(zip(AXIS, AXIS[1:])))
    for point, selected in cases:
        mini = fixture(point, 0)
        samples = [dual.isolated(old, dual.subset(mini, mask)) for mask in range(16)]
        assert all(sample[:3] == samples[0][:3] for sample in samples)
        for group in (0, 2):
            a = sweep(old, 0, group, board, reference, samples, selected, None, expected)
            b = sweep(d, dual.sources.D, group, board, reference, samples, selected, host, expected)
            assert a == b
        print(f"PASS. Point {point}, {2**selected.bit_count()} distinct coefficient sets, "
              "16 distinct offset tables, two builds and two groups.", flush=True)
    print("PASS. 504 full cycles including 28 fallback and 28 restoration controls.")
    print("PASS. 252 additional macOS LUS sweeps (66024 requests).")


if __name__ == '__main__':
    folder = arguments(__doc__)
    audit(read.route.Images(), read.route.host.boot_image(), read.route.gate.image(),
          *read.inputs(folder))
