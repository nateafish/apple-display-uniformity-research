"""Pair live LAC and LAH summaries with the original camera measurements."""

import argparse
import json
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from bcal_camera import CORE, NEAR, camera, mirror, residual
from factory_bcal import bcal, check, local_record, payload, split_adcl
from lac_model import model
from lac_read import Reader


def r(a, b):
    x, y = a.flatten(), b.flatten()
    if not x.std() or not y.std():
        return None
    return round(float(np.corrcoef(x, y)[0, 1]), 4)


def geo(q):
    return round(float(100 * np.expm1(q.mean() / 100)), 4)


def comparisons(h, lac, codes, q):
    def region(roi):
        x, y, z, s = h[roi], lac[roi], q[roi], codes[roi]
        return {
            "n": z.size,
            "lac_mean_delta": float(y.mean()),
            "lac_r": r(y, z),
            "history_log_ratio_geo_pct": geo(x),
            "camera_geo_pct": geo(z),
            "history_r": r(x, z),
            "history_r_detrended": r(residual(x), residual(z)),
            "bcal_s3_r": r(s, z),
            "bcal_s3_r_detrended": r(residual(s), residual(z)),
        }

    return {"near": region(NEAR), "core": region(CORE)}


def controlled_window(reader, path):
    # Limit statistics to the central part of our own test window.
    rows = []
    with subprocess.Popen([str(path.resolve())], stdout=subprocess.PIPE) as p:
        for levels in ((82, 22), (22, 82), (82, 82), (52, 52), (82, 82)):
            check(p.stdout.readline() == b"start\n", "test window unavailable")
            start = time.monotonic()
            a = reader.read(59)
            check(p.stdout.readline() == b"end\n", "test window stopped")
            b = reader.read(59)
            elapsed = time.monotonic() - start
            delta = b.astype(float) - a
            left, right = delta[4:12, 18:26], delta[4:12, 30:38]
            rows.append(
                {
                    "srgb_percent": levels,
                    "seconds": round(elapsed, 2),
                    "left": float(left.mean()),
                    "right": float(right.mean()),
                    "different_pairs": int(np.count_nonzero(left[:, ::-1] != right)),
                }
            )
        check(p.wait(timeout=4) == 0, "window status")
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--camera-root", type=Path, required=True)
    parser.add_argument("--fig-dir", type=Path)
    parser.add_argument("--test-window", type=Path)
    args = parser.parse_args()
    reader = Reader()
    params = reader.params()
    read_utc = datetime.now(UTC).isoformat(timespec="seconds")
    history = reader.read(59)
    gains = reader.read(60)
    check(np.all(history > 0), "history has zeros")
    fit = model(history, params, gains)
    result = {
        "read_utc": read_utc,
        "model": "Mac16,1",
        "build": "26D5036g",
        "panel_match": True,
        "lac_ready": True,
        "format_bytes": [2, 8],
        "params": params,
        "history_model": fit,
    }
    result["lac"] = {
        "nonzero": int(np.count_nonzero(gains)),
        "min": int(gains.min()),
        "max": int(gains.max()),
    }
    result["history"] = {
        "min": int(history.min()),
        "max": int(history.max()),
        "distinct": int(np.unique(history).size),
        "six_lowest_match_notch": bool(set(np.argsort(history, axis=None)[:6]) == set(range(25, 31))),
    }
    (body,) = split_adcl(payload(local_record()[0]))[b"BCAL"]
    s = mirror(bcal(body)[0][:, :, 2])
    h = mirror(100 * np.log(history.astype(float)))
    l = mirror(gains.astype(float))
    seen = set()
    images = {}
    for series in ("re106", "re105"):
        for tone in ("white", "gray75", "gray50", "gray25"):
            q, warnings, _ = camera(args.camera_root, series, "ctrl", tone, seen)
            images[series + "_" + tone] = dict(warnings=warnings, **comparisons(h, l, s, q))
            if args.fig_dir and series == "re106" and tone == "white":
                from lac_plot import plot

                plot(args.fig_dir, l, h, s, q)
    result["ctrl"] = images
    result["camera_frames"] = len(seen)
    if args.test_window:
        result["window"] = controlled_window(reader, args.test_window)
    time.sleep(1.2)
    reader.ready()
    later = reader.read(59, 0x5A)
    again = reader.read(60, 0x5A)
    result["repeat"] = {
        "lac_equal": bool(np.array_equal(gains, again)),
        "history_increased": int((later > history).sum()),
        "history_decreased": int((later < history).sum()),
        "same_parameters": params == reader.params(),
        "lac_nonzero": int(np.count_nonzero(again)),
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
