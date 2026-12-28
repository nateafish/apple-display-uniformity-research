"""Which fixed LTS inputs separate block 70 selection from an S3 change?

Two CPU programs and synthetic inputs only. Reuse the two real coefficient
sources verified in blts_sources. The packet labels are also injected into
a separate area for LTS. No assumption that the real hardware does this.
"""

import argparse
from collections import Counter
from hashlib import sha256, sha384
from pathlib import Path

import j604_lec_blts_sources as sources
import j604_lec_matched_words as matched
from j604_lec_ah_windows import image
from j604_lec_clipped_zones import N, read_blob, replay
from j604_lec_sampling_suite import read_source

LOW = (62, 89, 16446, 16473)


def sweep(raw, banks, coefficients):
    o = matched.vis.Witness(raw)
    rows = []
    for bank, coeff in zip(banks, coefficients, strict=True):
        term, history = matched.sweep(o, bank, coeff)
        assert all(v % 4 == 0 for v in history)
        rows.append((term, history))
    # Across low inputs, switching the table without switching providers
    # leaves the low-input conversion and history lookup curve unchanged.
    (ta, ha), (tb, hb), (tx, hx), (ty, hy) = rows
    assert (ta[:32768], ha[:32768]) == (tb[:32768], hb[:32768])
    assert (tx[:32768], hx[:32768]) == (ty[:32768], hy[:32768])
    only_history = tuple(i for i in range(32768) if ta[i] == tx[i] and ha[i] != hx[i])
    assert only_history == LOW
    counts = Counter((ta[i] != tx[i], ha[i] != hx[i]) for i in range(32768))
    assert counts == {(False, False): 102, (False, True): 4, (True, False): 638,
                      (True, True): 32024}
    separated = [i for i in range(32768, 65536)
                 if len({(t[i], h[i]) for t, h in rows}) == 4]
    assert separated
    for index in (*LOW, separated[0]):
        results = []
        for bank, coeff, (t, h) in zip(banks, coefficients, rows, strict=True):
            _, sums, history, _ = matched.both(o, bank, coeff, (index,)*N)
            assert sums[1] == N*t[index] and history == (h[index],)*N
            results.append((sums, history))
        if index in LOW:
            assert len({sums for sums, _ in results}) == 1
            assert len({hist for _, hist in results}) == 2
            assert results[0] == results[1] and results[2] == results[3]
        else:
            assert len(set(results)) == 4
    return rows, separated


def compare(primary, vendor, other, mini, public):
    a, b, original, cleared = matched.vis.inputs(primary, vendor, mini)
    x, y, embedded, zero = matched.vis.inputs(other, None, mini)
    assert (a, b) == (x, y)
    assert sources.differences(original, embedded) == sources.EXPECTED
    assert sources.differences(cleared, zero) == sources.EXPECTED
    configs = (a, b, a, b), (original, cleared, embedded, zero)
    rows, codes = sweep(primary, *configs)
    assert sweep(other, *configs) == (rows, codes)
    if public:
        assert len(codes) == 21412 and codes[0] == 0x8ff9
        assert [(t[codes[0]], h[codes[0]]) for t, h in rows] == [
            (1408, 936), (1409, 936), (1406, 932), (1407, 936)]
        assert [(t[62], h[62]) for t, h in rows] == [
            (3051, 1932), (3051, 1932), (3051, 1936), (3051, 1936)]
    return rows


def audit(primary, vendor, other, saved=None):
    assert sha256(primary).hexdigest() == replay.REFERENCE
    assert sha384(vendor).hexdigest() == replay.VENDOR
    assert sha256(other).hexdigest() == sources.staged.STAGED
    compare(primary, vendor, other, sources.balanced(), True)
    print("Two programs, eight full code sweeps, 40 uniform marker frames.")
    print("4 low inputs change history without totals. 21412 high inputs separate four cases.")
    if saved is not None:
        compare(primary, vendor, other, read_blob(saved/"A-original.adcl"), False)
        print("Saved first-knot checks passed. No per-panel results emitted.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--files", type=Path)
    parser.add_argument("--pair", type=Path, help="Optional local first-knot example directory")
    args = parser.parse_args()
    if args.apple:
        primary, vendor = read_source("26B123", replay.apple)
        other = read_source("t8132dcp.im4p", image, "t8132dcp.im4p", None)
    else:
        primary = (args.files/"26B123.dcp").read_bytes()
        vendor = (args.files/"26B123.dven").read_bytes()
        other = image("t8132dcp.im4p", args.files)
    audit(primary, vendor, other, args.pair)
