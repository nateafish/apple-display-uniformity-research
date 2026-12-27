"""Run the J604 LEC offline checks from pinned local inputs, without networking.

The optional family directory uses the file names in j604_lec_reader_family,
plus 26B123.dcp and 26B123.dven. Never writes an input, log or device.
"""

import argparse
from contextlib import redirect_stdout
from hashlib import sha256, sha384
from importlib import import_module
from io import StringIO
from pathlib import Path

from j604_lec_columns import VENDOR
from j604_lec_m3_control import REFERENCE, STAGED, check, dcp_file
import j604_lec_dcp_family as dcp
import j604_lec_lcd_family as lcd
import j604_lec_reader_family as blm

SINGLE = (
    "point_counts", "control_matrix", "m3_control", "cache_reads", "led_selector",
    "mapper_lts", "group_state", "power_history", "row_feedback", "completion_slots",
)
WITH_VENDOR = ("history_queue", "reconfigure")
WITH_PAIR = ("zone_history", "shared_parameter", "bits_columns", "done_rows")


def suite(staged=None, family=None, pair=None):
    check(__debug__, "checks need assertions enabled")
    check(staged is not None or family is not None, "choose at least one input")
    if pair is not None:
        check((pair / "A-original.adcl").is_file(), "expected an existing A-original.adcl")
    if staged is not None:
        check(sha256(staged).hexdigest() == STAGED, "expected 26D5036l")
    if family is not None:
        ref = (family / "26B123.dcp").read_bytes()
        vendor = (family / "26B123.dven").read_bytes()
        check(sha256(ref).hexdigest() == REFERENCE and sha384(vendor).hexdigest() == VENDOR,
              "expected 26B123 and matching J604 DVEn")
        items = blm.inputs(family, lambda name, ctrl, raw: (name, ctrl, raw))
        assert len(items) == 20
    successful = []

    def run(label, name, *inputs):
        print(label, name, end=" ... ", flush=True)
        module = import_module("j604_lec_" + name)
        with redirect_stdout(StringIO()):
            module.audit(*inputs)
        successful.append((label, name))
        print("OK", flush=True)

    def common(label, raw, board):
        for name in SINGLE:
            run(label, name, raw)
        for name in WITH_VENDOR:
            run(label, name, raw, board)
        for name in WITH_PAIR:
            run(label, name, raw, board, pair)

    if staged is not None:
        common("26D5036l", staged, None)
        run("26D5036l", "staged", staged, pair)
        run("26D5036l", "lcd_family", [lcd.j604(staged, True)], False)
        run("26D5036l", "dcp_family", [dcp.j604(staged, True)], False)
    if family is not None:
        common("26B123", ref, vendor)
        run("26B123", "columns", ref, vendor, pair)
        run("26B123", "other_writers", ref)
        (early,) = [raw for name, _, raw in items if name == "20B29.dcp"]
        run("20B29", "early_mac", early)
        run("20B29", "point_counts", early)
        run("family", "reader_family",
            [(x, c, b) for _, c, raw in items for _, x, b in blm.blms(raw)])
        run("family", "lcd_family", [lcd.extract(*r) for r in items] + [lcd.j604(ref)], True)
        run("family", "dcp_family", [dcp.scan(*r) for r in items] + [dcp.j604(ref)], True)

    n = (19 if staged is not None else 0) + (23 if family is not None else 0)
    assert len(set(successful)) == len(successful) == n
    print("Passed", n, "audit calls in", len({name for _, name in successful}), "modules.")
    print("Software replay only. No evidence of a physical selector or optical response.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    src = parser.add_mutually_exclusive_group()
    src.add_argument("--staged", action="store_true", help="existing local 26D5036l")
    src.add_argument("--file", type=Path, help="decompressed 26D5036l")
    parser.add_argument("--family", type=Path, help="local directory of 21 public inputs and DVEn")
    parser.add_argument("--pair", type=Path, help="also compare an existing A-original.adcl in this directory")
    args = parser.parse_args()
    if not (args.staged or args.file or args.family):
        parser.error("use --staged, --file or --family")
    raw = args.file.read_bytes() if args.file else None
    if args.staged:
        raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    suite(raw, args.family, args.pair)
