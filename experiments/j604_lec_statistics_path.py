"""Carry the same 26B123 tables and coefficients through two offline programs.

All 16-bit LTS words are injected downstream. The simulated packet bytes are
test markers, not the source of those words. There is no simulated LED curve
or inference of actual zone current. Optional local data produces no counts.
"""

import argparse
from collections import Counter
from hashlib import sha256, sha384
from itertools import product
from pathlib import Path

import j604_lec_clipped_zones as clipping
import j604_lec_matched_words as matched
from j604_lec_clipped_zones import N, read_blob, replay, subset


def balanced():
    return clipping.replace(clipping.synthetic(), ((4096, 0, 255, 256)[j % 4] for j in range(N)))


def tables(bank):
    start = matched.vis.PORT
    return tuple(bank[lo-start:hi-start] for lo, hi in matched.vis.WINDOWS)


def configs(raw, vendor, mini, group):
    run = clipping.observe(raw, vendor, mini, group)
    a = run(mini)
    z = run(mini, filtered=True)
    assert run(mini) == a
    b = run(subset(mini, 15))
    assert run(mini) == a
    assert len(a[0]) == 36507 and a[0] == z[0] and a[2:] == z[2:]
    assert z[1] == b[1] and z[1] != a[1]
    expected = bytearray(a[1])
    for off in replay.DATA:
        expected[off:off+4] = bytes(4)
    assert expected == z[1]
    assert [i for i in range(35) if a[3][i] != b[3][i]] == [0, 1]
    return tables(a[1]), tables(z[1]), a[3], b[3]


def paired(raw, vendor, mini, public):
    arrays, cleared, original, computed = inputs = configs(raw, vendor, mini, 0)
    assert inputs == configs(raw, vendor, mini, 2)
    assert inputs == matched.vis.inputs(raw, vendor, mini)
    assert arrays[0] == cleared[0] and arrays[1] != cleared[1] == bytes(12*N)
    o = matched.vis.Witness(raw)

    def run(bank, coeff):
        return matched.sweep(o, bank, coeff)

    terms, history = run(arrays, original)
    assert run(cleared, original) == (terms, history)
    altered, changes = run(cleared, computed)
    assert run(arrays, original) == (terms, history)
    assert terms[:32768] == altered[:32768] and history[:32768] == changes[:32768]
    bins = Counter()
    markers = {}
    for i in range(32768, 65536):
        key = (terms[i] != altered[i], history[i] != changes[i])
        bins[key] += 1
        markers.setdefault(key, i)
    assert not bins[False, True] and bins[True, True] and bins[True, False]
    if public:
        assert bins == Counter({(False, False): 2171, (True, False): 17645, (True, True): 12952})

    # The same two diagnostic words distinguish both types of change.
    # Hold coefficients and labels constant for all 16 control combinations.
    for split, single, key in product((20, 24), range(2), ((True, False), (True, True))):
        labels = (markers[key],)*N
        a = matched.both(o, arrays, original, labels, 15, split, single)
        for mask in range(16):
            z = matched.both(o, cleared, original, labels, mask, split, single)
            assert z[:3] == a[:3]
            expect = bytearray(a[3])
            expect[0x687c] ^= (mask ^ 15) << 2
            assert z[3] == expect
        b = matched.both(o, cleared, computed, labels, 15, split, single)
        assert a[0] == b[0] and a[1][0] == b[1][0] and a[1][1] != b[1][1]
        assert all((x != y) == key[1] for x, y in zip(a[2], b[2], strict=True))
        assert matched.both(o, arrays, original, labels, 15, split, single) == a
    return bins


def audit(raw, vendor, saved=None):
    assert sha256(raw).hexdigest() == replay.REFERENCE
    assert sha384(vendor).hexdigest() == replay.VENDOR
    counts = paired(raw, vendor, balanced(), True)
    print("Synthetic 26B123, high bit set. Unchanged / total only / total and history:",
          counts[False, False], counts[True, False], counts[True, True])
    print("Four 65536-code sweeps and 152 marker frames. No hardware response modeled.")
    if saved is not None:
        paired(raw, vendor, read_blob(saved/"A-original.adcl"), False)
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
