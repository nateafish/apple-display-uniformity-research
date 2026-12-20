"""Verify paired trials, reduce local diagnostic data and join historic controls.
Do not publish the original per-channel traces or the per-panel records.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from bcal_camera import camera, mirror
from factory_bcal import bcal, check, local_record, payload, split_adcl

GEOMETRY = {"near": (2, 2, 8), "lower": (28, 16, 6)}
SEQUENCE = "blrBRLLRBrlb"


def optical(root):
    g = bcal(split_adcl(payload(local_record()[0]))[b"BCAL"][0])[0]
    diff = mirror(g)
    photos = {}
    seen = set()
    for series in ("re106", "re105"):
        field, warnings, _ = camera(root, series, "ctrl", "white", seen)
        check(not warnings, "historical frame QC")
        photos[series] = field
    out = {}
    for name, (y, x, h) in GEOMETRY.items():
        roi = np.s_[y : y + h, x : x + 8]
        out[name] = {
            "rows": [y, y + h - 1],
            "mirror_columns": [x, x + 7],
            "pairs": 8 * h,
            "S1_to_S6_delta_means": diff[roi].mean((0, 1)).tolist(),
            "older_white_pct": {
                k: 100 * np.expm1(v[roi].mean() / 100) for k, v in photos.items()
            },
        }
    return out


def reduce_local(folder, camera_root):
    out = {}
    historic = optical(camera_root)
    for region in GEOMETRY:
        rows = [
            json.loads(s)
            for s in (folder / f"order-{region}.jsonl").read_text().splitlines()
        ]
        check("".join(r["state"] for r in rows) == SEQUENCE, "state sequence")
        for r in rows:
            check(
                r["region"] == region and len(r["lts"]) == 54 and min(r["lts"]) >= 0,
                "trial layout",
            )
        a = np.array([r["lts"] for r in rows])
        peaks = {}
        for order, codes in [("behind", "blr"), ("front", "BLR")]:
            b, l, r = [
                a[[i for i, c in enumerate(SEQUENCE) if c == k]].mean(0) for k in codes
            ]
            peaks[order] = [int((v - b).argmax()) for v in (l, r)]
        out[region] = {
            "optical": historic[region],
            "peaks": peaks,
            "trials": [
                {
                    **{
                        k: t[k]
                        for k in (
                            "state",
                            "nits",
                            "overlay_alpha",
                            "elapsed",
                            "last_update_s",
                            "lts_count",
                            "packets",
                            "max_zone_code",
                        )
                    },
                    "current_u14_18": round(t["mA"] * 262144),
                    "power_u16_16": sum(t["lts"]),
                }
                for t in rows
            ],
        }
    return out


def verify(out):
    check(set(out) == set(GEOMETRY), "geometry")
    all_trials = [t for region in out.values() for t in region["trials"]]
    check(len({t["nits"] for t in all_trials}) == 1, "brightness change")
    check(
        len({t["overlay_alpha"] for t in all_trials}) == 1
        and all(t["overlay_alpha"] > 0 for t in all_trials),
        "opacity change",
    )
    for region in out.values():
        rows = region["trials"]
        check("".join(r["state"] for r in rows) == SEQUENCE, "order")
        for r in rows:
            check(
                1.7 < r["last_update_s"] <= r["elapsed"] < 5
                and r["lts_count"] >= 3
                and r["packets"] >= 2,
                "diagnostics",
            )
        mA = np.array([r["current_u14_18"] for r in rows]) / 262144
        mW = np.array([r["power_u16_16"] for r in rows]) / 65.536
        for order, ref, idx in [
            ("behind", [0, 11], [(1, 2), (10, 9)]),
            ("front", [3, 8], [(5, 4), (6, 7)]),
        ]:
            left, right = zip(*idx)
            check(
                all(
                    rows[i]["state"].lower() == "l"
                    and rows[j]["state"].lower() == "r"
                    and abs(j - i) == 1
                    for i, j in idx
                ),
                "paired labels",
            )
            check(sum(i - j for i, j in idx) == 0, "unbalanced order")
            base = mA[ref].mean()
            inc = [mA[list(k)].mean() - base for k in (left, right)]
            region[order] = {
                "baseline_mA": base,
                "left_right_increment_mA": inc,
                "paired_mA": [mA[i] - mA[j] for i, j in idx],
                "paired_mW": [mW[i] - mW[j] for i, j in idx],
                "left_minus_right_mA": inc[0] - inc[1],
                "pct_of_right_increment": 100 * (inc[0] - inc[1]) / inc[1]
                if inc[1] > 0
                else None,
            }
        region["front_minus_behind_paired_mA"] = (
            region["front"]["left_minus_right_mA"]
            - region["behind"]["left_minus_right_mA"]
        )
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "input",
        type=Path,
        help="local directory of jsonl files, or the reduced JSON file",
    )
    p.add_argument("--camera-root", type=Path)
    args = p.parse_args()
    if args.input.is_dir():
        check(args.camera_root is not None, "missing camera root")
        out = verify(reduce_local(args.input, args.camera_root))
    else:
        old = json.loads(args.input.read_text())
        out = verify(json.loads(args.input.read_text()))
        check(old == out, "reduced arithmetic mismatch")
    print(json.dumps(out, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
