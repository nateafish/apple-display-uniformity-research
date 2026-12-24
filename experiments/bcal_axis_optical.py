"""Compare both J604 BCAL banks with archived camera data. Print aggregates only."""

import argparse
import json
from pathlib import Path
import struct

import numpy as np

from bcal_camera import CORE, NEAR, camera, compare_field, mirror, residual
from bcal_direction import static_check
from factory_bcal import bcal, local_record, payload, split_adcl


REGIONS = {"near": NEAR, "core": CORE}


def spatial_summary(delta):
    out = {}
    for name, roi in REGIONS.items():
        samples = delta[roi]
        flat = samples.reshape(-1, 6)
        detrended = residual(samples).reshape(-1, 6)
        out[name] = {
            "pairs": len(flat),
            "mean_left_minus_right_code": flat.mean(0).round(4).tolist(),
            "nonzero_left_minus_right_pairs": np.count_nonzero(flat, axis=0).tolist(),
            "negative_left_minus_right_pairs": (flat < 0).sum(0).tolist(),
            "positive_left_minus_right_pairs": (flat > 0).sum(0).tolist(),
            "dual_axis_vs_current_r": np.corrcoef(flat.T)[:2, 2:].round(4).tolist(),
            "dual_axis_vs_current_residual_r": np.corrcoef(detrended.T)[:2, 2:].round(4).tolist(),
        }
    return out


def split_holdout(delta):
    # Leave the notch neighbourhood and two guard rows / pair columns out of fitting.
    train = np.zeros(delta.shape[:2], dtype=bool)
    train[CORE] = True
    train[:12, :12] = False
    row, distance = np.indices(train.shape)
    position = np.concatenate(
        [np.ones((*train.shape, 1)), np.eye(36)[row, 2:33], np.eye(28)[distance, :24]],
        axis=2,
    )
    designs = {"position": position}
    for label, bank in (("dual_axis", delta[..., :2]), ("current", delta[..., 2:]), ("both", delta)):
        designs[label] = np.concatenate([position, bank], axis=2)
    return train, designs


def holdout_mae(q, train, designs):
    out = {}
    for label, design in designs.items():
        coeff, _, rank, _ = np.linalg.lstsq(design[train], q[train], rcond=None)
        if rank != design.shape[-1]:
            raise ValueError(f"rank deficient: {label}")
        out[label] = round(float(np.mean(np.abs(q[NEAR] - design[NEAR] @ coeff))), 4)
    return out


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--camera-root", type=Path, required=True)
    cli.add_argument("--verify-staged", action="store_true")
    args = cli.parse_args()

    record, _ = local_record()
    body, = split_adcl(payload(record))[b"BCAL"]
    grid, sample_offset = bcal(body)
    a, b, c = struct.unpack_from("<3B", body, sample_offset - 17)
    taps = struct.unpack_from("<7H", body, sample_offset - 14)
    delta = mirror(grid)
    train, designs = split_holdout(delta)
    out = {
        "axes": {"sample_counts": [a, b, c], "A": taps[:a], "B": taps[a:a + b], "C": taps[a + b:]},
        "spatial": spatial_summary(delta),
        "held_out_pairs": delta[NEAR].size // grid.shape[-1],
        "fitting_pairs": int(train.sum()),
        "camera": {},
    }
    if args.verify_staged:
        out["static_check"] = static_check()

    seen = set()
    for series, focal_length in (("re106", 50), ("re105", 27)):
        for tone in ("white", "gray75", "gray50", "gray25"):
            q, warnings, _ = camera(args.camera_root, series, "ctrl", tone, seen)
            out["camera"][f"{focal_length}mm_{tone}"] = {
                "warnings": warnings,
                **{label: compare_field(delta[roi], q[roi]) for label, roi in REGIONS.items()},
                "near_holdout_mae_q": holdout_mae(q, train, designs),
            }
    out["checked_frame_records"] = len(seen)
    print(json.dumps(out, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
