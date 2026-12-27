"""J604 / 26B123. Read ONE preselected kernel log excerpt from stdin only.

Output: JSON counts and classifications; never reproduce input or arguments.
Exit 0 = both distributions match one reference, 1 = other/incomplete, 2 = invalid.
A match describes messages, not the live state, cause or restoration of a table.
"""
from collections import Counter
import json
import re
import sys

LIMIT = 16 * 1024 * 1024
ROWS = 260
MARKERS = {
    "start": b"set BCAL data succeeded",
    "end": b"Parser i: all done",
    "config": b"set LUS table config succeeded",
    "parser": b"Parser e: failed to set LUS LUT",
    "receiver": b"nonexistent or duplicate LUS entry",
}
EVENT = re.compile(b"|".join(map(re.escape, MARKERS.values())))
NAMES = {value: key for key, value in MARKERS.items()}
# An unreadable triple must not be replaced with unrelated numbers later in a line.
TRIPLE = re.compile(rb"[ \t]*(?:-[ \t]*)?\[[ \t]*([0-9]{1,10})[ \t]+"
                    rb"([0-9]{1,10})[ \t]+([0-9]{1,10})[ \t]*\]")
RECONVERTED = Counter({(9, 10, c): 40 for c in (0, 1)})
RECONVERTED.update({(a, 10, c): 20 for c, length in ((0, 7), (1, 2)) for a in range(length)})
DUPLICATE = Counter({(a, b, c): 2 for c, length in ((0, 9), (1, 4))
                     for a in range(length) for b in range(10)})
REFERENCES = {"second_conversion": RECONVERTED, "already_complete": DUPLICATE}


def classify(rows, unreadable):
    parsed = sum(rows.values())
    count = parsed + unreadable
    match = "incomplete"
    if count > ROWS:
        match = "excess"
    elif count == ROWS and unreadable:
        match = "unreadable"
    elif count == ROWS:
        match = next((k for k, ref in REFERENCES.items() if rows == ref), "different")
    return dict(messages=count, parsed=parsed, unreadable=unreadable,
                missing=max(0, ROWS - count), excess=max(0, count - ROWS), match=match)


def inspect(data):
    if len(data) > LIMIT:
        return {"window": "too_large"}, 2
    bounds = {key: data.count(MARKERS[key]) for key in ("start", "end")}
    if bounds != {"start": 1, "end": 1}:
        return dict(bounds, window="multiple" if max(bounds.values()) > 1 else "missing"), 2
    start = data.index(MARKERS["start"]) + len(MARKERS["start"])
    end = data.index(MARKERS["end"])
    if start >= end:
        return dict(bounds, window="reversed"), 2
    rows = {"parser": Counter(), "receiver": Counter()}
    hidden = Counter()
    configs = 0
    late = False
    for m in EVENT.finditer(data, start, end):
        name = NAMES[m.group()]
        if name == "config":
            configs += 1
            continue
        if configs != 2:
            late = True
        triple = TRIPLE.match(data, m.end(), end)
        if triple:
            rows[name][tuple(map(int, triple.groups()))] += 1
        else:
            hidden[name] += 1
    if configs != 2 or late:
        return dict(bounds, window="config_count" if configs != 2 else "config_order",
                    config=configs), 2
    result = dict(bounds, window="single", config=configs)
    for name, counts in rows.items():
        result[name] = classify(counts, hidden[name])
    a, b = result["parser"]["match"], result["receiver"]["match"]
    if a == b and a in REFERENCES:
        result["comparison"] = a
        return result, 0
    if a in REFERENCES and b in REFERENCES:
        result["comparison"] = "conflict"
    elif "different" in (a, b):
        result["comparison"] = "unmatched"
    else:
        result["comparison"] = "insufficient"
    return result, 1


def self_test():
    start, end, config = (MARKERS[k] + b"\n" for k in ("start", "end", "config"))

    def lines(side, counts):
        sep = b" - " if side == "receiver" else b" "
        return [b"[123] private-prefix " + MARKERS[side] + sep + b"[%d %d %d]\n" % key
                for key in counts.elements()]

    def sample(p, r):
        return start + config * 2 + b"".join(r + p) + end

    checks = 0

    def expect(condition):
        nonlocal checks
        if not condition:
            raise ValueError
        checks += 1

    p = lines("parser", RECONVERTED)
    r = lines("receiver", RECONVERTED)
    q = lines("receiver", DUPLICATE)
    for name, ref in REFERENCES.items():
        blob = sample(lines("parser", ref), lines("receiver", ref)[::-1])
        out, rc = inspect(p[0] + blob + r[0])
        expect(rc == 0 and out["comparison"] == name)
        expect(out["parser"]["messages"] == out["receiver"]["messages"] == ROWS)
        expect("private-prefix" not in json.dumps(out))
    expect(inspect(sample(p, q))[0]["comparison"] == "conflict")
    expect(inspect(sample(p, []))[0]["receiver"]["missing"] == ROWS)
    expect(inspect(sample(p[:-1], r))[0]["parser"]["missing"] == 1)
    expect(inspect(sample(p + p[:1], r))[0]["parser"]["excess"] == 1)
    expect(inspect(sample(p[:-1] + p[:1], r))[0]["parser"]["match"] == "different")
    masked = MARKERS["receiver"] + b" - [<private>] [9 10 0]\n"
    expect(inspect(sample(p, r[1:] + [masked]))[0]["receiver"]["match"] == "unreadable")
    full = sample(p, r)
    for bad in (full + full, full + end, start + full, full[:-len(end)], end + start,
                start + config + p[0] + config + end, start + config * 3 + end):
        expect(inspect(bad)[1] == 2)
    return {"self_test": "pass", "checks": checks}, 0


def main():
    try:
        if sys.argv[1:] == ["--self-test"]:
            result, status = self_test()
        elif len(sys.argv) == 1:
            result, status = inspect(sys.stdin.buffer.read(LIMIT + 1))
        else:
            result, status = {"window": "invalid_arguments"}, 2
    except Exception:
        result, status = {"window": "check_failed"}, 2
    print(json.dumps(result, sort_keys=True))
    return status


if __name__ == "__main__":
    sys.exit(main())
