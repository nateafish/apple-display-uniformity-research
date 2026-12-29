"""Compare one or both saved J604 LUS reads with the public 26B123 board file.

Python standard library only. No device requests, writes, network or raw output.
For grouped snapshots explicitly supply the order, initial register and final
XOR confirmed in the local driver. Never infer them from an observed checksum.
"""
import argparse
from collections import Counter
from hashlib import sha384
from itertools import permutations
import json
import os
import struct
import sys
from zlib import crc32

import j604_lus_compare as pair
from j604_lus_compare import Invalid, check

# Public J604-dven.im4p, 26B123. Same manifest digest as j604_linux_lus_check.
VENDOR = ("8088d58e2cbfec1f870520cb6311bbe0727d76d717f012b3"
          "76bd3a97faae6f1257e0c3e11c8c1586c74c37ac3637bad7")
ORDERS = tuple("".join(p) for p in permutations("xyz"))
MASK = 0xffffffff
BITS = {"zero": 0, "ones": MASK}
# JSON null decodes to None. Only an omitted argument means "before only".
_NO_AFTER = object()


def block(number, key, data):
    # Normalized expected bytes, not a record of a hardware transaction.
    return dict(block=number, key=list(key), data=data.hex(), ret=0, status=0)


def reference(blob):
    check(len(blob) == 13983 and sha384(blob).hexdigest() == VENDOR, "wrong_board_file")
    check(blob[19:21] == b"\x04\x82" and int.from_bytes(blob[21:23], "big") == len(blob)-23,
          "wrapper")
    name, _, words = struct.unpack_from("<4sII", blob, 23)
    check(name == b"LCDA" and words*4 == len(blob)-23, "container")
    pos, counts, rows = 35, Counter(), {}
    while pos < len(blob):
        tag, version, words = struct.unpack_from("<4sII", blob, pos)
        end = pos+4*words
        check(pos+12 <= end <= len(blob), "length")
        counts[tag, 4*words] += 1
        if tag == b"PSLB":
            check((version, words) == (2 << 16, 13), "blsp")
            x, y, z, selector = struct.unpack_from("<HHBI", blob, pos+12)
            group = {0x11156f9: 1, 0x147ae15: 2}.get(selector, 0)
            key = (x, y << 8, z, group)
            check(group in pair.GROUPS and key not in rows, "board_key")
            planes = blob[pos+21:end-1]
            check(len(planes) == 30 and not blob[end-1], "row_layout")
            triples = bytes(planes[j+i] for i in range(10) for j in (0, 10, 20))
            rows[key] = struct.pack("<II", 1, 10)+triples
        pos = end
    check(counts == {(b"HALB", 316): 1, (b"PSLB", 52): 260, (b"STLB", 112): 1},
          "board_contents")
    records = []
    for g in pair.GROUPS:
        keys = [key for key in rows if key[-1] == g]
        x, y, z = [sorted(set(k[i] for k in keys)) for i in range(3)]
        check((len(x), len(y), len(z)) == (9, 10, 2), "axes")
        header = pair.HEADER.pack(1, *y, *x, 0, *z, 10, 9, 2, 4)
        expected = pair.keys(header, g)
        check(set(keys) == set(expected), "grid")
        records.append(block(55, (g,), header))
        records.extend(block(54, k, rows[k]) for k in expected)
    return dict(blocks=records)


def grouped(board, order, seed, final):
    check(order in ORDERS and seed in BITS and final in BITS, "explicit_crc_convention_required")
    mode, table = pair.parse(board)
    check(mode == "by_key", "board_format")
    result = []
    for g in pair.GROUPS:
        header = table[g,]
        axes = tuple("xyz".index(c) for c in order)
        keys = sorted(pair.keys(header, g), key=lambda k: tuple(k[i] for i in axes))
        payload = header+b"".join(table[k] for k in keys)
        check(len(payload) == 5014, "group_length")
        # zlib complements on entry and exit, unlike Linux crc32_le().
        crc = crc32(payload, BITS[seed] ^ MASK) ^ MASK ^ BITS[final]
        result.append(dict(group=g, rows=len(keys), crc32=f"{crc:08x}"))
    return dict(groups=result)


def evaluate(blob, before, after=_NO_AFTER, order=None, seed=None, final=None):
    expected = reference(blob)
    mode, _ = pair.parse(before)
    if mode == "group_crc32":
        expected = grouped(expected, order, seed, final)
    else:
        check(order is None and seed is None and final is None, "unexpected_crc_options")
    result = dict(scope="content_vs_26B123_board", before=pair.compare(expected, before))
    if after is not _NO_AFTER:
        check(after is not None, "null_after")
        result.update(after=pair.compare(expected, after), between=pair.compare(before, after))
    result["all_match"] = all(v["equal"] for v in result.values() if type(v) is dict)
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("vendor", help="Public 26B123 J604-dven.im4p")
    cli.add_argument("before", help="Saved normalized initial read")
    cli.add_argument("after", nargs="?", help="Optional independent normalized second read")
    cli.add_argument("--order", choices=ORDERS, help="Outermost through innermost axis")
    cli.add_argument("--seed", choices=BITS, help="Initial Linux crc32_le register")
    cli.add_argument("--final-xor", choices=BITS, help="Final XOR after processing all bytes")
    args = cli.parse_args()
    try:
        after = _NO_AFTER
        if args.after is not None:
            check(args.after != "", "empty_after_path")
            check(not os.path.samefile(args.before, args.after), "same_file")
            after = pair.read_json(args.after)
        result = evaluate(pair.read_regular(args.vendor), pair.read_json(args.before),
                          after, args.order, args.seed, args.final_xor)
        print(json.dumps(result, sort_keys=True))
        return 0 if result["all_match"] else 1
    except Invalid as exc:
        print(json.dumps(dict(invalid=str(exc))))
    except (OSError, ValueError, RecursionError, struct.error):
        print('{"invalid":"unreadable_input"}')
    return 2


if __name__ == "__main__":
    sys.exit(main())
