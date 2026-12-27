"""Check literal word indices and relative register lists in same-address images.

This is a bounded test for tables, not a search for all computed addresses.
Only public release inputs and existing staged files, no device access.
"""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
from struct import pack, unpack_from

import j604_lec_host_names as host
from j604_lec_las_history import SITES, corpus, member
from j604_lec_register_sources import LEC, TH, extract, sources
from pza_access import decode

# Relative to the LEC group. The indices used below refer to this order.
POINTS = (16, 20, 52, 56, 0x2c4, 0x4c8, 0x3f04, 0x3f08, 0x4800, 0xcb40)
BASES = (0x6b4000, 0x16b4000, 0x406b4000)
SCALES = (1, 2, 4)
RADIUS = 1024


def positions(blob, tag):
    pos = -1
    while True:
        pos = blob.find(tag, pos+1)
        if pos < 0:
            break
        yield pos


def encodings():
    seen = set()
    for size in (2, 4):
        for unit in SCALES:
            # Relative to the group, or relative to the enclosing 64 KiB
            # region. Also retain just the low 16 bits of the scaled offsets.
            for origin in ((0, 0x4000, 0x6b4000) if size == 2 else (0,)):
                tags = tuple(((origin+x)//unit % (1 << (8*size))).to_bytes(size, "little")
                             for x in POINTS)
                if tags not in seen:
                    seen.add(tags)
                    yield size, unit, origin, tags


def candidates(blob, size, tags, counts):
    for p in positions(blob, tags[-1]):
        start = max(0, p-RADIUS)
        frame = blob[start:p+RADIUS+size]
        for i, name in ((8, "both"), (0, "control"), (1, "array")):
            if tags[i] not in frame:
                break
            counts[name] += 1
        else:
            hits = {i for i, tag in enumerate(tags) if tag in frame}
            counts["scale"] += 4 in hits
            counts["axes"] += 5 in hits
            counts["rows"] += {2, 3} <= hits
            counts["cycles"] += {6, 7} <= hits
            counts["scale_and_axes"] += {4, 5} <= hits
            if not (hits & {4, 5} or {2, 3} <= hits or {6, 7} <= hits):
                continue
            aligned = {i for i in hits if any((start+j-p) % size == 0
                                             for j in positions(frame, tags[i]))}
            if {0, 1, 8, 9} <= aligned and (aligned & {4, 5} or {2, 3} <= aligned
                                           or {6, 7} <= aligned):
                yield p, aligned


def check_scanner():
    rules = list(encodings())
    assert len(rules) == 11
    for size, _, _, tags in rules:
        # Positive control with a displaced starting point and gaps.
        fake = b"X"+b"ZZZZ".join(tags)
        matched, = candidates(fake, size, tags, Counter())
        assert matched == (fake.rindex(tags[9]), set(range(10)))
        assert not list(candidates(tags[-1]+bytes(2*RADIUS)+fake[:-size], size, tags, Counter()))
    return rules


def membership(kernel, p):
    for name, off in host.components(kernel, re.compile("")):
        for kind, c, _ in host.commands(kernel, off):
            if kind == 25:
                segment = kernel[c+8:c+24].rstrip(b"\0")
                f, n = unpack_from("<QQ", kernel, c+40)
                if segment != b"__LINKEDIT" and f <= p and p+4 <= f+n:
                    yield name, segment
            if kind == 2:
                f, n, strings, length = unpack_from("<4I", kernel, c+8)
                if f <= p < f+16*n:
                    assert (p-f) % 16 == 0
                    index, = unpack_from("<I", kernel, p)
                    assert index < length and kernel[strings+index:strings+index+2] == b"__"
                    yield name, b"symbol string index"


def lcd_word(name, data, pos):
    # In the t604x 26D pair a register move separates the PC load
    # and the read. In 26C62 a stack load follows the read.
    _, _, begin, text = extract(name, LEC, data)
    (pc, op, addr, operand), = decode(text, "thumb", 0, begin, len(text), region=(LEC, LEC+4))
    assert (op, addr, operand) == ("ldr", LEC, "r0, [r0]")
    sequence = [(p, op.removesuffix(".w"), arg) for p, _, op, arg in
                TH.disasm_lite(text[begin:pc+22], begin) if pc-4 <= p]
    i = next(i for i, (p, _, _) in enumerate(sequence) if p == pc)
    j = i-1
    if sequence[j][1:] == ("mov", "ip, fp"):
        j -= 1
    assert j >= 0
    p, op, arg = sequence[j]
    assert op == "ldr" and arg.startswith("r0, [pc, #")
    target = ((p+4) & ~3)+int(arg.split("#")[1][:-1], 0)
    assert target == text.index(pack("<I", LEC+0x40000000)) == pos-data.index(text)
    i += 1
    if sequence[i][1:] == ("ldr", "fp, [sp, #0x50]"):
        i += 1
    assert sequence[i][1:] == ("ubfx", "r1, r0, #0x14, #1")
    assert sequence[i+1][1:] == ("tst", "r0, #0x100000")
    assert sequence[i+2][1] == "strb" and sequence[i+2][2].startswith("r1, [")


def literals(name, data, kernel, counts, sequences):
    for origin in BASES:
        for unit in SCALES:
            for offset in (*POINTS, 0x940, 0x958, 0x95c, 0x14e0):
                value = (origin+offset)//unit
                for p in positions(data, pack("<I", value)):
                    if kernel:
                        (component, label), = membership(data, p)
                        if label == b"__TEXT_EXEC":
                            assert component == "kernel" and p % 4
                        elif label == b"__DATA_CONST":
                            assert component == "AppleMobileFileIntegrity"
                        else:
                            assert label == b"symbol string index"
                            if value == LEC//4:
                                assert component == "AppleSDXC"
                                counts["sdxc"] += 1
                        counts[label] += 1
                    elif value == 0x406b4010:
                        lcd_word(name, data, p)
                        counts["lcd"] += 1
                    elif value == 0x16b4010:
                        # Last byte of an addition, a load, first byte of cmp.
                        seq = [(n, op) for _, n, op, _ in TH.disasm_lite(data[p-7:p+5], 0)]
                        assert seq == [(4, "add.w"), (4, "add.w"), (2, "ldr"), (2, "cmp")]
                        counts["crossing"] += 1
                    else:
                        assert value == 0x16b8800//4
                        sequences.add(data[p-41:p+39])
                        rows = [unpack_from("<II", data, p-41+8*j) for j in range(10)]
                        assert all(a[0] < b[0] for a, b in zip(rows, rows[1:]))
                        assert all(a < 1 << 16 for _, a in rows)
                        assert rows[5] == (0x5ae20000, 0)
                        counts["numeric"] += 1


def audit(family, decoded, kernels):
    rules = check_scanner()
    entries = dict(corpus(family, decoded or {}))
    blobs = {k: v for k, ctrl, v in family if ctrl == LEC and k in entries}
    blobs.update(decoded or {})
    assert set(blobs) == set(entries)
    del entries
    absolute, rel = Counter(), Counter()
    matches, common = [], set()

    def check_blob(name, data, kernel=False):
        literals(name, data, kernel, absolute, common)
        for width, scale, origin, tags in rules:
            for p, aligned in candidates(data, width, tags, rel):
                assert kernel and name == "mac16j" and (width, scale, origin) == (2, 2, 0)
                assert aligned == {0, 1, 4, 8, 9}
                assert list(membership(data, p)) == [("AppleALSColorSensor", b"__TEXT_EXEC")]
                assert p % 4 == 0
                ins, = host.A64.disasm_lite(data[p:p+4], p)
                assert ins[2] == "bl"
                matches.append(name)

    for name, body in blobs.items():
        check_blob(name, body)
    for key, image in kernels.items():
        assert sha256(image).hexdigest() == host.SPECS[key][-1]
        check_blob(key, bytes(image), True)
    full = bool(decoded)
    assert set(kernels) == (set(host.SPECS) if full else {"mac16g"})
    assert len(common) == 1
    expected = Counter(lcd=7 if full else 1, numeric=10 if full else 1,
                       crossing=3 if full else 0, sdxc=int(full))
    expected.update({b"__TEXT_EXEC": 7 if full else 5, b"__DATA_CONST": 2 if full else 0,
                     b"symbol string index": 4 if full else 2})
    assert absolute == expected
    assert matches == (["mac16j"] if full else [])
    assert rel == (Counter(both=4582, control=669, array=213, rows=36, axes=8, scale=3)
                   if full else Counter(both=1418, control=216, array=78, rows=10, axes=6, scale=2))
    print("DCP count:", len(blobs), "kernel count:", len(kernels), "literal classifications:", dict(absolute))
    print("11 relative encodings with 1024-byte radius:", dict(rel))
    print("Aligned candidates in sensor code:", len(matches), "No register definition recovered.")


def main():
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--files", type=Path, help="register suite directory")
    args = parser.parse_args()
    args.file = None
    if args.staged:
        audit(sources(args), None, {"mac16g": host.staged_kernel()})
    else:
        kernels = {k: host.expand((args.files / ("kernelcache.release."+k)).read_bytes(), k)
                   for k in host.SPECS}
        audit(sources(args), {k: member(k, args.files) for k in SITES}, kernels)


if __name__ == "__main__":
    main()
