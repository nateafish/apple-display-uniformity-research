"""Propagate immediate offsets across prologue markers in public M4 DCPs.

Only direct in-image branches. Calls are handled as in stream_flow. No live
interfaces, real memory mappings, execution outside the decoded text or
changes to the source image. Synthetic ARM words exercise positive controls.
"""

import argparse
from bisect import bisect_right
from collections import Counter
from pathlib import Path
from struct import pack

import j604_lec_stream_flow as flow


def analyze(code, *, limit=12):
    segments = list(flow.segments(code, full=True))
    starts = [a for a, _, _ in segments]
    assert starts[0] == 0 and segments[-1][1] == len(code)
    base, crossed = set(), set()
    internal, external, loaded, near = set(), {}, set(), set()
    counts, later = Counter(), Counter()
    # Keep callers separate. Unioning unrelated inputs at common copy and
    # zero-fill loops manufactures combinations that exhaust the value bound.
    pending, seen, capped = {}, set(), set()

    def branch(pc, op, target, state):
        if not 0 <= target < len(code):
            external[pc] = (target, state.copy())
            return
        assert target % 4 == 0
        internal.add(pc)
        if not state:
            return
        loaded.add(pc)
        for choices in state.values():
            if any(not tag & (flow.PC | flow.WIDE) and
                   0x6b0000 <= (n & ~flow.BIAS) < 0x6e0000 for n, tag in choices):
                near.add(pc)
                break
        key = target, frozenset(state.items())
        if key not in seen:
            pending[key] = state.copy()
            seen.add(key)

    for a, b, _ in segments:
        base.update(flow.trace(code, a, b, counts, branch=branch))
    assert len(internal)+len(external) == counts["outside"]
    counts.update(internal=len(internal), external=len(external))
    for iteration in range(limit):
        if not pending:
            break
        todo, pending = pending, {}
        counts["passes"] += 1
        counts["rescanned"] += len(todo)
        for (target, _), state in todo.items():
            a, b, _ = segments[bisect_right(starts, target)-1]
            n = later["wide"]
            crossed.update(flow.trace(code, a, b, later, entries={target: state}, branch=branch))
            if n != later["wide"]:
                capped.add(a)
    counts.update(loaded=len(loaded), near=len(near), targets=len({k for k, _ in seen}),
                  wide_after=later["wide"], wide_memory_after=later["wide_memory"])
    assert not pending and not capped
    assert not any(v for k, v in later.items() if k.startswith("wide"))
    return base, crossed-base, counts, external


def examples():
    # Each direct jump skips a prologue marker. Split the high and low
    # halves so the isolated target segment cannot identify the address.
    for address in (flow.CTRL, flow.CTRL+flow.BIAS, flow.OFFSET[0], flow.GAIN[0]):
        high = 0x52a00009 | (address >> 16) << 5
        low = 0x72800009 | (address & 65535) << 5
        for clear in (False, True):
            code = pack("<9I", high, 0x14000002, 0xd503237f, low,
                        0x14000002, 0xd503237f, 0x2a1f03e9 if clear else 0xd503201f,
                        0xb9000121, 0xd65f03c0)
            a, b, counts, *_ = analyze(code)
            assert not a and counts["internal"] == 2
            assert [v for pc, _, v, _, _ in b if pc == 28] == ([] if clear else [address])

def outside(raw, offset, records):
    """Classify destinations. The iPad prefix is not a section directory."""
    sections = [] if offset == 25 else list(flow.sections(raw))
    results = Counter()
    for target, state in records.values():
        if not 0 <= target+offset < len(raw):
            results["beyond"] += 1
        elif offset == 25:
            results["container"] += 1
        else:
            (label, a, b, start), = [r for r in sections if r[1] <= target < r[2]]
            assert label in ("__const", "__lcxx_override")
            results[label] += 1
            if label == "__lcxx_override":
                assert start == offset+a and a == target and b-a == 36
                body = raw[offset:]
                rows = list(flow.instructions(body, a, b))
                assert [op for _, op, *_ in rows] == [
                    "pacibsp", "stp", "mov", "bl", "cbz", "ldp", "retab", "bl", "b"]
                assert flow.num(rows[-1][2][-1]) == a
                assert not flow.trace(body, a, b, Counter(), entries={a: state})
    return results


def audit(modern):
    from j604_lec_ah_windows import EARLY, LATE
    assert set(modern) == set(EARLY) | set(LATE)
    examples()
    total, beyond = Counter(), Counter()
    for name, raw in modern.items():
        prefix, code = flow.span(raw)
        base, extra, count, edges = analyze(code)
        assert not extra and not count["near"]
        assert count["wide"] == 1
        assert not any(v for k, v in count.items() if k.startswith("wide_"))
        locations = flow.locations(base)
        assert len(locations) == 18
        assert Counter(op for _, op, role in locations if role == "ctrl") == {"ldr": 2, "str": 3}
        beyond.update(outside(raw, prefix, edges))
        print(name, count["internal"], count["external"], count["loaded"], count["passes"])
        total.update(count)
    assert (total["outside"], total["internal"], total["external"]) == (44167, 43611, 556)
    assert (total["loaded"], total["targets"], total["rescanned"]) == (20604, 9121, 23788)
    assert beyond == {"beyond": 404, "container": 119, "__const": 12, "__lcxx_override": 21}
    print("Direct cross-segment paths only.", dict(total), dict(beyond))


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    from j604_lec_ah_windows import EARLY, LATE, image
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--files", type=Path)
    args = parser.parse_args()
    audit({name: image(name, args.files) for name in (*EARLY, *LATE)})
