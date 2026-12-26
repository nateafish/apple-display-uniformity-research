"""Reconcile the public J604 BCAL summaries or rerun the pinned static checks.

Default: Python standard library, only committed text files. The optional
--staged path runs a fixed list of static checkers for J604 / 26D5036l.
It does not invoke reproduce-core.py or the original acquisition tools.
"""
import argparse
import csv
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence/local"
# Explicit names, no script discovery. No --local or fallback to runtime probes.
GROUPS = {
    "sources": (
        "bcal_iboot_adcl", "bcal_iboot_batch", "bcal_iboot_vendor", "bcal_boot_order",
        "bcal_loader_sources", "bcal_hibernate", "bcal_adcl_dispatch", "bcal_vendor_replay",
        "bcal_parser_identity", "bcal_adcl_result",
    ),
    "receiver": (
        "bcal_registration", "bcal_manager_slots", "bcal_validity_writers",
        "bcal_receipt_conditions", "bcal_indirect_stores",
    ),
    "selection": (
        "bcal_panel_predicate", "bcal_display_roles", "bcal_system_type",
        "bcal_boot_keys", "bcal_rtk_tunables", "bcal_psf_fallback", "bcal_user_exit",
        "bcal_preset_led",
    ),
    "reload": ("bcal_lifetimes", "lec_axis_consumer", "bcal_stream_phases"),
}


def require(flag, reason):
    if not flag:
        raise ValueError(reason)


def archive(root):
    def data(day, name):
        return json.loads((root / f"2026-12-{day}-bcal" / name).read_text(encoding="utf-8"))

    summary = data(20, "summary.json")
    info = data(20, "status.json")
    direction = data(20, "direction.json")
    optical = data(24, "axis-optical.json")
    index = root / "2026-12-26-bcal" / "adcl-dispatch.csv"
    with index.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    records = {r["fourcc"]: r for r in rows}  # PRC has a leading space
    require(len(rows) == len(records) == 47, "ADCL table cardinality")
    require(Counter(r["direct_flag_check"] for r in rows) ==
            {"host": 8, "DCP": 25, "neither": 14}, "full-flag group counts")
    counts = {t: int(r["cached_count"]) for t, r in records.items() if r["cached_count"]}
    require(counts == summary["child_counts"] == {"BCAL": 1, " PRC": 72, "PSFA": 1, "PSFM": 1},
            "archived child counts")
    require(records["BCAL"]["dcp_handler"] == "0x1b7304" and
            records["BCAL"]["direct_flag_check"] == "host", "BCAL dispatch")
    for row in rows:
        for prefix in ("host", "host_x1", "dcp"):
            fields = ("full_flag_literal", "conditional", "flag_false_path")
            expected = row["direct_flag_check"] == ("DCP" if prefix == "dcp" else "host")
            require(all(bool(row[f"{prefix}_{key}"]) == expected for key in fields),
                    f"flag columns for {row['fourcc']} in {prefix}")
    require(summary["panel_match"] and info["build"] == "26D5036g", "archive identity")
    require(direction["first_child_is_bcal"], "BCAL position")
    axes = optical["axes"]
    a, b, c = axes["sample_counts"]
    require((a, b, c) == (4, 1, 2), "axis counts")
    for k, count in zip("ABC", (a, b, c)):
        seq = axes[k]
        require(len(seq) == count and all(x < y for x, y in zip(seq, seq[1:])), f"axis {k}")
    height, width, stride = summary["shape"]
    require((height, width, stride) == (36, 56, a + b*c), "shape")
    target = info["offline"]["target"]
    require(target["geometry_initializers"] == [[height, width]]*2, "geometry")
    offset = 217 + 2*(a+b+c)
    size = height*width*stride*2
    require(offset == summary["sample_offset"] and size == target["sample_bytes"] and
            offset + size + 1 == summary["bcal_body_bytes"], "record length")
    require(((size+16383)//16384)*16384 == target["rounded_buffer_bytes"], "attachment size")
    require(direction["knee"]["scalar_match_fallback"] == [True]*4, "shared scalars")
    values = info["offline"]
    require((values["default_scalar"], values["panel_scalar"]) == (13860, 20646),
            "archived scalar pair")
    return {"source_build": info["build"], "records": sum(counts.values()),
            "zones": height*width, "axes": [a, b, c], "sample_bytes": size,
            "scalar_pair": [values["default_scalar"], values["panel_scalar"]]}


def staged(groups):
    passed, failed = [], []
    for group in groups:
        for name in GROUPS[group]:
            script = f"experiments/{name}_static.py"
            command = [sys.executable, "-B", script]
            try:
                result = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=180)
                success = result.returncode == 0 and bool(result.stdout.strip())
            except (OSError, subprocess.TimeoutExpired):
                success = False
            if success:
                passed.append(name)
            else:
                failed.append(name)
                # Leave local paths and raw error output out of the report.
                print("Failed. Inspect locally with python3 -B " + script, file=sys.stderr)
    return {"target_build": "26D5036l", "passed": passed, "failed": failed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staged", action="store_true", help="read pinned local system files")
    parser.add_argument("--group", choices=GROUPS, action="append",
                        help="limit --staged to the named group (repeatable)")
    args = parser.parse_args()
    if args.group and not args.staged:
        parser.error("--group requires --staged")
    if not __debug__:
        parser.error("run without -O or PYTHONOPTIMIZE")
    report = {"archive": archive(ARCHIVE), "staged": None, "hardware_adoption": "unmeasured"}
    if args.staged:
        report["staged"] = staged(dict.fromkeys(args.group or GROUPS))
    print(json.dumps(report, indent=2))
    return 1 if args.staged and report["staged"]["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
