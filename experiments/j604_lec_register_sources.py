"""Check address and PZA name matches before treating them as field definitions.

Works only on pinned files or explicitly requested public Apple inputs. No IO
to a display. Reports counts, not binary contents or machine-specific data.
"""

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
from struct import pack, unpack_from

from j604_lec_lcd_family import extract, layout
from j604_lec_m3_control import REFERENCE, STAGED, apple, check, dcp_file
from j604_lec_reader_family import TH, inputs
from pza_switch_paths import A64

LEC = 0x6B4010
REGIONS = (0x6B8800, 0x6C0B40, 0x406B8800, 0x406C0B40, 0x406F5000)


def sources(args):
    check(__debug__, "use assertions")
    if args.staged or args.file:
        raw = args.file.read_bytes() if args.file else dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
        check(sha256(raw).hexdigest() == STAGED, "expected 26D5036l")
        return [("26D5036l", LEC, raw)]
    family = inputs(args.files, lambda k, c, z: (k, c, z))
    raw = (args.files / "26B123.dcp").read_bytes() if args.files else apple()[0]
    check(sha256(raw).hexdigest() == REFERENCE, "expected 26B123")
    return family + [("26B123", LEC, raw)]


def run(audit, description):
    parser = argparse.ArgumentParser(description=description)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--file", type=Path, help="decoded 26D5036l")
    group.add_argument("--staged", action="store_true", help="existing staged 26D5036l")
    group.add_argument("--files", type=Path, help="offline family directory, including 26B123.dcp")
    group.add_argument("--apple", action="store_true", help="public family from Apple in memory")
    audit(sources(parser.parse_args()))


def vectors(raw):
    """Candidate embedded Thumb vector starts. Not an inventory of running cores."""
    out = []
    for m in re.finditer(rb"[\x00\x80].[\x00-\x03]\x10...\0...\0...\0", raw, re.S):
        sp, reset, second = unpack_from("<3I", raw, m.start())
        if reset & 1 and 0x80 <= reset & 65535 < 0x1200 and 2 <= second-reset < 110:
            out.append((m.start(), sp, reset))
    return out


def offsets(raw, value):
    needle = pack("<I", value)
    return [m.start() for m in re.finditer(re.escape(needle), raw)]


def names(raw, counts):
    assert raw.count(b"PZA") == 3 and raw.count(b"wPZA") == 1
    assert raw.count(b"%s: PZA LUT points should be increasing\n\0") == 1
    assert raw.count(b"%s: PZA LUT configuration error\n\0") == 1
    p = raw.index(b"wPZA")
    pairs = [unpack_from("<fI", raw, p+8*i) for i in range(-4, 5)]
    assert all(a < c and b < d for (a, b), (c, d) in zip(pairs, pairs[1:]))
    folded = raw.lower()
    if folded.count(b"pza") > 3:
        assert folded.count(b"pza") == 4
        q = raw.index(b"Pza") - 2
        assert q % 4 == 0
        assert [(o, x) for _, _, o, x in A64.disasm_lite(raw[q:q+8], q)] == [
            ("ccmp", "w2, #0x10, #4, ne"), ("b.ne", f"#{hex(q+16)}")]
        counts["mixed case instruction"] += 1
    # The two apparent encodings here overlap by five bytes.
    little = [m.start() for m in re.finditer(b"p\0z\0a\0", folded)]
    big = [m.start() for m in re.finditer(b"\0p\0z\0a", folded)]
    assert big == [i-1 for i in little]
    for i in little:
        values = unpack_from("<10H", raw, i-6)
        assert all(a < b for a, b in zip(values, values[1:]))
        assert values[3:6] == (80, 90, 97)
    counts["numeric UTF16 matches"] += len(little)
    return sha256(raw[p-32:p+40]).digest()


def addresses(name, ctrl, raw, counts):
    vv = vectors(raw)
    counts["vector candidates"] += len(vv)
    for pos in offsets(raw, ctrl):
        assert ctrl == 0x290010
        start, sp, _ = max(v for v in vv if v[0] < pos)
        assert (pos-start) % 2 == 1
        ops = [(n, o, arg) for _, n, o, arg in TH.disasm_lite(raw[pos-3:pos+7], pos-3-start)]
        assert len(ops) == 3 and ops[0][0:2] in ((4, "ldrb.w"), (4, "ldr.w"))
        assert ops[0][2].startswith("r1, [")
        assert ops[1] == (2, "cmp", "r1, #0") and ops[2][:2] == (4, "beq.w")
        counts[f"Thumb overlap {sp:#x}"] += 1
    _, _, entry, lcd = extract(name, ctrl, raw)
    literal = layout(ctrl, entry, lcd)[-1]
    hits = offsets(raw, 0x40000000 + ctrl)
    assert len(hits) == int(literal)
    assert hits == [raw.index(lcd)+i for i in offsets(lcd, 0x40000000+ctrl)]
    counts["LCD literal"] += int(literal)
    if ctrl == LEC:
        counts["J604 layout"] += 1
        assert not any(offsets(raw, val) for val in REGIONS)


def audit(items):
    counts = Counter()
    numbers = set()
    for name, ctrl, raw in items:
        numbers.add(names(raw, counts))
        addresses(name, ctrl, raw, counts)
    assert len(numbers) == 1
    single = Counter({"vector candidates": 6, "J604 layout": 1, "LCD literal": 1})
    total = Counter({"vector candidates": 127, "J604 layout": 7, "LCD literal": 7,
                     "Thumb overlap 0x10012000": 14, "Thumb overlap 0x10017000": 2,
                     "mixed case instruction": 1, "numeric UTF16 matches": 30})
    assert counts == {1: single, 21: total-single, 22: total}[len(items)], counts
    print(len(items), "inputs. Two PZA messages and one numeric match per input.")
    print(dict(counts))


if __name__ == "__main__":
    run(audit, __doc__)
