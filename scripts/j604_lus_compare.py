"""Compare two *saved* J604 LUS snapshots. Standard library only.

The two JSON forms are local interchange formats, not kernel log syntax.
No device operations. Never print source records, filenames, keys or checksums.
"""
import argparse
import json
import os
import re
import stat
import struct
import sys

GROUPS = (0, 2)
HEADER = struct.Struct("<I10I10H2B4H")
LIMIT = 4 * 1024 * 1024


class Invalid(ValueError):
    pass


def check(ok, code):
    if not ok:
        raise Invalid(code)


def unique(items):
    fields = dict(items)
    check(len(items) == len(fields), "duplicate_field")
    return fields


def read_regular(path):
    # Reject special files and links. Use only previously saved regular files.
    info = os.lstat(path)
    check(stat.S_ISREG(info.st_mode) and 0 < info.st_size <= LIMIT, "input_file")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        check(os.path.samestat(info, os.fstat(fd)), "file_changed")
        data = stream.read(LIMIT+1)
        check(len(data) == info.st_size, "file_changed")
    return data


def read_json(path):
    return json.loads(read_regular(path).decode("utf-8"), object_pairs_hook=unique)


def keys(header, group):
    check(group in GROUPS and len(header) in (74, 76), "configuration_size")
    fields = HEADER.unpack_from(header)
    check(fields[0] == 1 and fields[-4:] == (10, 9, 2, 4), "configuration_shape")
    x, y, z = fields[11:20], fields[1:11], fields[21:23]
    for values in (x, y, z):
        check(tuple(sorted(set(values))) == values, "axis_order")
    return tuple((i, j, layer, group) for layer, width in zip(z, (9, 4))
                 for i in x[:width] for j in y)


def body(block, key, data):
    if block == 55:
        check(len(key) == 1, "configuration_key")
        keys(data, key[0])
        return data[:74]
    check(block == 54 and len(key) == 4, "row_key")
    check(len(data) in (38, 68), "row_size")
    # Fixed J604 / 26B123 profile. The general callback can return other counts.
    check(struct.unpack_from("<II", data) == (1, 10), "row_shape")
    return data[:38]


def parse(snapshot):
    check(type(snapshot) is dict and len(snapshot) == 1, "format")
    if "groups" in snapshot:
        groups = {}
        seq = snapshot["groups"]
        check(type(seq) is list and len(seq) == 2, "group_count")
        for item in seq:
            check(type(item) is dict and set(item) == {"group", "rows", "crc32"}, "group_record")
            g = item["group"]
            check(type(g) is int and g in GROUPS and g not in groups, "group_key")
            check(type(item["rows"]) is int and item["rows"] == 130, "row_count")
            crc = item["crc32"]
            check(type(crc) is str and re.fullmatch(r"[0-9A-Fa-f]{8}", crc), "crc_format")
            groups[g] = crc.lower()
        return "group_crc32", groups

    seq = snapshot.get("blocks")
    check(type(seq) is list and len(seq) == 262, "block_count")
    table = {}
    for item in seq:
        check(type(item) is dict and set(item) == {"block", "key", "ret", "status", "data"},
              "block_record")
        for field in ("ret", "status"):
            check(type(item[field]) is int and item[field] == 0, field)
        block, key, data = item["block"], item["key"], item["data"]
        check(type(block) is int and block in (54, 55), "block_number")
        check(type(key) is list and len(key) in (1, 4)
              and all(type(k) is int and 0 <= k < 1 << 64 for k in key), "key")
        key = tuple(key)
        check(key not in table, "duplicate_key")
        check(type(data) is str and len(data) in (76, 136, 148, 152)
              and re.fullmatch(r"[0-9A-Fa-f]+", data), "data_format")
        table[key] = body(block, key, bytes.fromhex(data))
    expected = {(g,) for g in GROUPS}
    check(expected <= table.keys(), "missing_configuration")
    for g in GROUPS:
        expected.update(keys(table[g,], g))
    check(len(expected) == 262 and expected == table.keys(), "missing_or_unexpected_key")
    return "by_key", table


def compare(first, second):
    mode, a = parse(first)
    other, b = parse(second)
    check(mode == other, "mixed_formats")
    groups = []
    for g in GROUPS:
        if mode == "group_crc32":
            groups.append(dict(group=g, reported_rows=130, equal=a[g] == b[g]))
            continue
        same_header = a[g,] == b[g,]
        ka, kb = (set(keys(t[g,], g)) for t in (a, b))
        changed = sum(a[k] != b[k] for k in ka & kb)
        groups.append(dict(group=g, configuration_equal=same_header, shared_keys=len(ka & kb),
                           changed_rows=changed, only_before=len(ka-kb), only_after=len(kb-ka),
                           equal=same_header and ka == kb and not changed))
    return dict(method=mode, groups=groups, equal=all(g["equal"] for g in groups))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("before")
    cli.add_argument("after")
    args = cli.parse_args()
    try:
        check(not os.path.samefile(args.before, args.after), "same_file")
        report = compare(read_json(args.before), read_json(args.after))
        print(json.dumps(dict(scope="content_only", **report), sort_keys=True))
        return 0 if report["equal"] else 1
    except Invalid as exc:
        print(json.dumps(dict(invalid=str(exc))))
    except (OSError, ValueError, RecursionError):
        print('{"invalid":"unreadable_input"}')
    return 2


if __name__ == "__main__":
    sys.exit(main())
