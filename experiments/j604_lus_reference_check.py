"""Independent board reference and CRC conventions. Public reference in RAM only."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

import j604_lus_compare_check as captures
import j604_lus_reference as ref

pair, dual = captures.pair, captures.dual


def linux_crc(data, seed, final):
    # Independent bit-at-a-time reference for synthetic / public bytes.
    v = ref.BITS[seed]
    for x in data:
        v ^= x
        for _ in range(8):
            v = (v >> 1) ^ (0xedb88320 if v & 1 else 0)
    return f"{v ^ ref.BITS[final]:08x}"


def refused(fn, code):
    try:
        fn()
    except pair.Invalid as exc:
        assert str(exc) == code
        return
    raise AssertionError(code)


def audit(primary, vendor, secondary):
    assert ref.VENDOR == dual.VENDOR
    _, table = dual.inputs(primary, vendor, secondary)
    board = ref.reference(vendor)
    decoded = captures.board_snapshot(table)
    actual = pair.parse(decoded)[1]
    assert actual == pair.parse(board)[1]
    assert len(actual) == 262 and sum(map(len, actual.values())) == 10028
    assert ref.evaluate(vendor, decoded)["all_match"]
    assert ref.evaluate(vendor, decoded, board)["all_match"]
    refused(lambda: ref.reference(vendor[:-1]+bytes([vendor[-1] ^ 1])), "wrong_board_file")
    changed = deepcopy(decoded)
    row = next(r for r in changed["blocks"] if r["block"] == 54 and r["key"][-1] == 2)
    data = bytearray.fromhex(row["data"])
    data[37] ^= 1
    row["data"] = data.hex()
    result = ref.evaluate(vendor, changed, deepcopy(changed))
    assert result["between"]["equal"] and not result["all_match"]
    for point in ("before", "after"):
        left, right = result[point]["groups"]
        assert left["equal"] and not right["equal"] and right["changed_rows"] == 1
    for order in ref.ORDERS:
        for seed in ref.BITS:
            for final in ref.BITS:
                snapshot = ref.grouped(board, order, seed, final)
                for row in snapshot["groups"]:
                    g = row["group"]
                    keys = [k for k in actual if len(k) == 4 and k[-1] == g]
                    for axis in reversed(order):
                        keys.sort(key=lambda k: k[{"x": 0, "y": 1, "z": 2}[axis]])
                    data = actual[g,]+b"".join(actual[k] for k in keys)
                    assert row["crc32"] == linux_crc(data, seed, final)
                result = ref.evaluate(vendor, snapshot, deepcopy(snapshot), order, seed, final)
                assert result["all_match"]
                assert all(r["crc32"] not in json.dumps(result) for r in snapshot["groups"])
    refused(lambda: ref.evaluate(vendor, snapshot), "explicit_crc_convention_required")
    refused(lambda: ref.evaluate(vendor, decoded, snapshot), "mixed_formats")
    refused(lambda: ref.evaluate(vendor, decoded, order="zxy"), "unexpected_crc_options")
    baseline = captures.summary(decoded)
    assert baseline == ref.grouped(board, "zxy", "ones", "ones")
    different = ref.grouped(changed, "zxy", "ones", "ones")
    result = ref.evaluate(vendor, different, different, "zxy", "ones", "ones")
    assert result["between"]["equal"] and not result["all_match"]
    assert not result["before"]["groups"][1]["equal"]
    assert result["after"]["groups"][0]["equal"]
    print("PASS. Direct BLSP decoding matches both configurations and all 260 rows (10028 bytes).")
    print("48 public group CRC tests. The same error in both inputs fails the board comparison.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    cli = argparse.ArgumentParser(description=__doc__)
    source = cli.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true", help="Pinned public inputs in RAM")
    source.add_argument("--files", type=Path, help="Use previously saved public inputs")
    audit(*dual.files(cli.parse_args().files))
