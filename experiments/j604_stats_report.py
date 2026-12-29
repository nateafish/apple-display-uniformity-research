"""What can block 71 tell us about which set of statistics was used?

Only synthetic M3 inputs are used. Transfer between the two CPUs is a choice
of models. An optional check uses previously published aggregate peak positions
and signs. No device query or panel values are produced.
"""
import argparse
from collections import Counter
from itertools import product
import json
from pathlib import Path
from struct import pack

from bcal_isolation import N, get
import j604_dual_reload as dual
from j604_lec_lts_grid import Grid, quantize
from j604_lec_m3_control import CODE, PORT, STACK
from j604_lec_packet_lanes import GAP
from j604_lec_writeback_rows import COUNT, HEADER, QUEUE, RIGHT, observe, transfer
from j604_lec_zone_history import Rows, contribution
import j604_stats_program as program

INTERIOR = tuple(i for i in range(54) if i not in RIGHT)
LAYOUTS = tuple(product(("exact", "rounded", "header"), (0, 4096*COUNT)))
WORDS = {
    "mixed": tuple((i*7919) & 0xffff for i in range(N)),
    "uniform": (0xff82,)*N,
    "low": (0x3fff,)*N,
}
LEVELS = tuple(523*i for i in range(N))


def enqueue(rows, grid, hist):
    hi, lo, stride, capacity = grid.descriptor
    rows.put(PORT+0x970, hi, lo, stride, capacity)
    rows.run(0x37c2, 0x3880, sp=STACK)
    assert get(rows.m, QUEUE, "10I") == (
        1, 0x7a7774//4, 8288//2, 224//2, 37, hi, lo//128, stride//128, capacity//128, 0x10348b)
    # The compact M3 fixture elides a gap below the executable code.
    vector, = get(rows.m, CODE+4*73, "I")
    assert vector == CODE+0x5d71
    rows.run(vector-1-CODE-GAP, 0x8400, sp=STACK, lr=CODE+0x8401)
    assert get(rows.m, PORT+0x93c, "I") == (5,)
    assert get(rows.m, PORT+0x944, "5I") == (0x7a7774, hi, lo, stride, capacity)
    assert get(rows.m, PORT+0x166c, "3I") == (8288, 224, 37)
    src = bytes(rows.m.mem_read(HEADER, 8288))
    assert src[:4*(N+1)] == pack(f"<{N+1}I", COUNT, *hist)
    return src


def report(rows, grid, coeff, split, words):
    rows.init(15, coeff, 1, 1, split)
    total, converted, hist = rows.frame(words, LEVELS, COUNT, due=True)
    src = enqueue(rows, grid, hist)
    reports = {}
    for mode, fill in LAYOUTS:
        data = transfer(grid, src, mode, fill)
        actual = observe(grid, data)
        expected = list(hist)
        if mode == "exact":
            expected[grid.w-1::grid.w] = [fill]*grid.h
        assert actual == grid.reference(expected, COUNT)
        grid.receipt(actual)
        reports[mode, fill] = actual
    for i in INTERIOR:
        assert len({r[i] for r in reports.values()}) == 1
    return total, converted, hist, reports


def changed(a, b):
    return tuple(i for i, (x, y) in enumerate(zip(a, b, strict=True)) if x != y)


def check(old, current, scalar_only, split, name, public):
    assert old[0] == current[0] == scalar_only[0]
    assert current[1] == scalar_only[1]
    assert any(old[2]) and any(current[2]) and not any(scalar_only[2])
    for key in LAYOUTS:
        zeros = scalar_only[3][key]
        assert tuple(i for i, x in enumerate(zeros) if x) == (
            RIGHT if key == ("exact", 4096*COUNT) else ())
        if public:
            assert all(old[3][key][i] and current[3][key][i] for i in INTERIOR)
    if name == "low":
        assert old == current
    if not public:
        return
    assert (old[1] != current[1]) == (name != "low")
    counts = {"mixed": (408, 402), "uniform": (896, 672), "low": (0, 0)}
    assert len(changed(old[2], current[2])) == counts[name][int(split == 24)]
    for key in LAYOUTS:
        expected = ()
        if name == "mixed":
            expected = (13, 17, 21, 22, 31, 40) if key == ("exact", 0) else (13, 21, 22, 31, 40)
        assert changed(old[3][key], current[3][key]) == expected


def uniform_sweep(grid, original, cleared, split):
    """Arithmetic check for a header separate from the 36 uninterrupted rows.

    All 2,016 words are identical. Only the two row scales can make the
    histories differ within a frame. The M3 and DCP instructions themselves
    are exercised separately on the three cases in WORDS.
    """
    weights = []
    for members in (*grid.groups, grid.special):
        above = sum(i < split*grid.w for i in members)
        weights.append((above, len(members)-above))
    unique = set(weights)

    def reduce_uniform(pair):
        first, second = pair
        values = {key: quantize(COUNT*(key[0]*first+key[1]*second), COUNT, grid.divisor)
                  for key in unique}
        sums = [values[key] for key in weights]
        sums[4] = (sums[4]-sums.pop()) & 0xffffffff
        return sums

    counts = Counter()
    for word in range(65536):
        old, new = (tuple(contribution(word, scale, c)[1] for scale in (315, 10502))
                    for c in (original, cleared))
        if word < 0x8000:
            assert old == new
            continue
        if old == new:
            counts["same"] += 1
            continue
        assert max(*old, *new)*COUNT < 1 << 32
        a, b = reduce_uniform(old), reduce_uniform(new)
        if a == b:
            counts["hidden"] += 1
        else:
            assert any(a[i] != b[i] for i in INTERIOR)
            counts["visible"] += 1
        if word == 0xff82:
            assert a == b
            for pair, result in ((old, a), (new, b)):
                history = [COUNT*pair[int(i >= split*grid.w)] for i in range(N)]
                assert grid.reference(history, COUNT) == tuple(result)
    assert counts == {"same": 13027, "hidden": 2216 if split == 20 else 3666,
                      "visible": 17525 if split == 20 else 16075}


def compare(primary, other, board, ref, mini, public):
    a, b = (dual.isolated(primary[4096:], block) for block in (mini, dual.subset(mini, 15)))
    assert a[:3] == b[:3] and a[3] != b[3]
    expected = {}
    baseline = None
    for raw, shift in ((primary, 0), (other, dual.sources.D)):
        code, grid = raw[4096:], Grid(raw, 5)
        getters = program.paths(code, shift)
        for group in (0, 2):
            def views(before, after):
                return program.trial(code, shift, getters, board, ref, group, before, after, False)[2:]

            original, original_low, original_high = views(a, a)
            cleared, prior, scalar_only = views(a, b)
            restored, prior_b, restored_high = views(b, a)
            assert original == original_low == prior == restored
            assert prior_b == cleared and restored_high == original_high
            assert changed(original, cleared) == (0, 1)
            if baseline is None:
                baseline = original, cleared
                if public:
                    assert scalar_only == cleared[:3]+(0,)*32
                    for word in range(65536):
                        for scale in (315, 10502):
                            assert contribution(word, scale, scalar_only)[1] == 0
                    for partition in (20, 24):
                        uniform_sweep(grid, original, cleared, partition)
            assert baseline == (original, cleared)
            for split, name in product((20, 24), WORDS):
                # Each isolated frame starts with an idle transfer port.
                results = tuple(report(Rows(raw), grid, coeff, split, WORDS[name])
                                for coeff in (original, cleared, scalar_only, restored))
                assert results[0] == results[3]
                assert expected.setdefault((split, name), results) == results
                check(*results[:3], split, name, public)


def earlier_summary(path):
    """Use just the peak locations and their signs from the published aggregate."""
    data = json.loads(path.read_text())
    seen = set()
    for label in ("near", "near_wide", "outer", "lower"):
        pair = data[label]
        peaks, increases = pair["peak_indices"], pair["peak_changes_mW"]
        assert len(peaks) == len(increases) == 2
        assert all(i in INTERIOR and value > 0 for i, value in zip(peaks, increases, strict=True))
        seen.update(peaks)
    assert len(seen) == 6
    print("Earlier macOS aggregate: positive peaks in six distinct non-edge entries.")
    print("Incompatible with continuous scalar-only operation from reset in the tested models.")


def audit(primary, vendor, other, saved=None):
    board, ref = dual.inputs(primary, vendor, other)
    compare(primary, other, board, ref, dual.balanced(), True)
    print("PASS. Two builds and two groups. 96 synthetic M3 frames, 576 block 71 copies.")
    print("Mixed input: 5 stable differences. At 0xff82, 896 or 672 histories differ, 0 of 54 sums.")
    print("Uniform sweep: 2216 or 3666 of 19741 history changes hidden in the 54 sums.")
    print("The last column depends on the transfer model. No hardware mapping inferred.")
    if saved is not None:
        compare(primary, other, board, ref, dual.read_blob(saved/"A-original.adcl"), False)
        print("Local comparison passed. No panel values or counts emitted.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--files", type=Path, help="Use saved inputs with no network access")
    source.add_argument("--apple", action="store_true", help="Pinned public files in memory")
    parser.add_argument("--pair", type=Path, help="Optional local comparison directory")
    parser.add_argument("--summary", type=Path, help="Published lts-pairs.json, optional")
    args = parser.parse_args()
    audit(*dual.files(args.files), args.pair)
    if args.summary:
        earlier_summary(args.summary)
