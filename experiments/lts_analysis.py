"""Mirror tests with numeric diagnostics only. Never infer a 2016-current array from LTS."""

import argparse
import json
from pathlib import Path

import numpy as np
from bcal_camera import camera, mirror
from factory_bcal import bcal, check, local_record, payload, split_adcl


def source(path, sequence):
    start, *rows = [json.loads(z) for z in path.read_text().splitlines()]
    check([r["condition"] for r in rows] == sequence, "bad order")
    for r in rows:
        check(r["usable"] and r["packets"] >= 2 and len(r["lts"]) == 54, "missing samples")
        check(abs(sum(r["lts"]) / 65536 - r["lts_total_W"]) < 1e-6, "power mismatch")
    return start, rows


def summarize(rows, ref, left, right):
    ids = np.array([z["condition"] for z in rows])
    indices = [i for i, c in enumerate(ids) if c in (left, right)]
    pairs = []
    for i, j in zip(indices[::2], indices[1::2]):
        check(j == i + 1 and ids[i] != ids[j], "non-paired")
        pairs.append([i, j] if ids[i] == left else [j, i])
    result = {}
    for k, x in [
        ("mA", np.array([r["last_mA"] for r in rows])),
        ("mW", np.array([sum(r["lts"]) for r in rows]) / 65.536),
    ]:
        a, b, c = [x[ids == label].mean() for label in (ref, left, right)]
        result[k] = {
            "ref": a,
            "left": b,
            "right": c,
            "left_increment": b - a,
            "right_increment": c - a,
            "left_minus_right": b - c,
            "pair_differences": [x[i] - x[j] for i, j in pairs],
            "relative_increment_pct": 100 * (b - c) / (c - a),
        }
        if ref == 0 and 3 in ids:
            result[k]["both_minus_ref"] = x[ids == 3].mean() - a
            result[k]["both_minus_prediction"] = x[ids == 3].mean() + a - b - c
    a = np.array([r["lts"] for r in rows]) / 65.536
    diff = np.array([a[ids == z].mean(0) - a[ids == ref].mean(0) for z in (left, right)])
    result["peak_indices"] = np.argmax(diff, axis=1).tolist()
    result["peak_changes_mW"] = np.max(diff, axis=1).tolist()
    # Exploratory spatial check. Common channel set for left and right, chosen from these data.
    chosen = np.any(diff > 1, axis=0)
    result["channels_above_1mW"] = np.flatnonzero(chosen).tolist()
    result["subset_pair_differences_mW"] = [(a[i] - a[j])[chosen].sum() for i, j in pairs]
    return result


def optical(root):
    g = bcal(split_adcl(payload(local_record()[0]))[b"BCAL"][0])[0]
    seen = set()
    photos = {}
    for series in ("re106", "re105"):
        q, warnings, _ = camera(root, series, "ctrl", "white", seen)
        check(not warnings, "camera QC")
        photos[series] = q
    out = {}
    for name, y, x in [("near", 2, 2), ("outer", 2, 12), ("lower", 25, 2)]:
        roi = np.s_[y : y + 8, x : x + 8]
        out[name] = {
            "rows": [y, y + 7],
            "mirror_columns": [x, x + 7],
            "bcal_deltas": mirror(g)[roi].mean((0, 1)).tolist(),
            "camera_pct": {k: 100 * np.expm1(q[roi].mean() / 100) for k, q in photos.items()},
        }
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--camera-root", type=Path, required=True)
    args = parser.parse_args()
    sa, a = source(args.folder / "lts-pair.jsonl", [0, 1, 2, 3, 2, 1, 0, 2, 1, 3, 1, 2, 0])
    sb, b = source(
        args.folder / "lts-controls.jsonl", [0, 1, 2, 4, 5, 0, 5, 4, 2, 1, 0, 6, 8, 7, 6, 7, 8, 6]
    )
    check(len({r["nits"] for r in a + b}) == 1, "brightness changed")
    report = {
        "nits": a[0]["nits"],
        "first": sa,
        "followup": sb,
        "near": summarize(a, 0, 1, 2),
        "near_wide": summarize(b, 0, 1, 2),
        "outer": summarize(b, 0, 4, 5),
        "lower": summarize(b, 6, 7, 8),
        "optical": optical(args.camera_root),
    }
    # Include only short, numeric summaries of the controlled conditions.
    for key, rows in [("first", a), ("followup", b)]:
        report[key]["trials"] = [
            [
                r[k]
                for k in (
                    "condition",
                    "last_update_s",
                    "packets",
                    "last_mA",
                    "lts_total_W",
                    "max_zone_code",
                )
            ]
            for r in rows
        ]
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
