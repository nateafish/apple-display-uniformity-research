"""Recheck the J604 evidence without running firmware or changing display state."""

import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "evidence/local"
RGB = LOCAL / "2026-12-20"
BCAL = LOCAL / "2026-12-20-bcal"
PYTHON = (sys.executable, "-B")
sys.path.insert(0, str(ROOT / "experiments"))


def run(*args):
    proc = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=180)
    if proc.returncode:
        raise RuntimeError(f"{args[0]} exited {proc.returncode}: {proc.stderr.strip()[-1400:]}")
    return proc.stdout


def verify_equal(actual, expected, label):
    if actual != expected:
        raise ValueError(f"{label} differs from the archived value")


def read_json(path):
    return json.loads(path.read_text())


def archive():
    listed = run("git", "ls-files", "-c", "-o", "--exclude-standard", "-z", "evidence")
    counts = Counter()
    missing = []
    for name in filter(None, listed.split("\0")):
        path = ROOT / name
        counts[path.suffix] += 1
        if path.suffix == ".json":
            read_json(path)
        if path.suffix == ".csv":
            with path.open(newline="") as stream:
                header, *rows = csv.reader(stream)
                if not rows or any(len(row) != len(header) for row in rows):
                    raise ValueError(f"CSV columns: {name}")
        if path.suffix == ".md":
            for target in re.findall(r"\]\(([^\s)]+)\)", path.read_text()):
                link = urlsplit(target.strip("<>"))
                if not link.scheme and not link.netloc and link.path:
                    if not (path.parent / unquote(link.path)).exists():
                        missing.append(f"{name} -> {target}")
    if missing:
        raise ValueError("missing relative links: " + "; ".join(missing))
    return dict(sorted(counts.items()))


def numeric():
    run(*PYTHON, "-m", "unittest", "discover", "-s", "experiments", "-p", "test_*.py")
    run("experiments/run-local.sh", "--check")
    run("node", "scripts/replay-c106-fixed-gain.mjs")
    run("node", "scripts/compare-notch-center-gray.mjs")
    order = json.loads(run(*PYTHON, "experiments/pza_order_analysis.py", str(BCAL / "pza-order.json")))
    lts = read_json(BCAL / "lts-pairs.json")
    for name, source, left, right in (("near", "first", 1, 2), ("near_wide", "followup", 1, 2),
                                     ("outer", "followup", 4, 5), ("lower", "followup", 7, 8)):
        rows = [r for r in lts[source]["trials"] if r[0] in (left, right)]
        pairs = []
        for a, b in zip(rows[::2], rows[1::2], strict=True):
            verify_equal({a[0], b[0]}, {left, right}, "mirror stimulus order")
            pairs.append(a[3] - b[3] if a[0] == left else b[3] - a[3])
        if not all(math.isclose(x, y, abs_tol=1e-9) for x, y in
                   zip(pairs, lts[name]["mA"]["pair_differences"], strict=True)):
            raise ValueError(f"mirror stimulus arithmetic: {name}")
    return {"mirror_left_minus_right_mA": [round(x, 4) for x in
            lts["near"]["mA"]["pair_differences"] + lts["near_wide"]["mA"]["pair_differences"]],
            "above_overlay_mA": [round(x, 4) for x in order["near"]["front"]["paired_mA"]]}


def roundtrip():
    command = (*PYTHON, "experiments/pza-roundtrip.py")
    run(*command, "--self-test")
    incomplete = subprocess.run((*command, "--input", "-"), cwd=ROOT,
                                input=run(*command, "--template"),
                                capture_output=True, text=True, timeout=30)
    verify_equal(incomplete.returncode, 2, "empty roundtrip template exit code")
    verdict = json.loads(incomplete.stdout)["verdict"]
    verify_equal(verdict, "INCONCLUSIVE", "empty roundtrip template verdict")
    return {"synthetic_self_test": "passed", "empty_template": verdict}


def local_static():
    from bcal_direction import dcp_file, static_check
    from bcal_status import tree_control
    from dcp_config import tree
    from factory_bcal import bcal, geometry, local_record, payload, split_adcl
    from iboot_adcl_ack import check_ack, check_read_requests, scalar_refs
    from j604_bcal_default_psf import compare_white_tiles, decode_psf, usercal
    from pza_host_publisher import host_disassembly
    from pza_lec_completion import completion, output_buffers, pcc
    from pza_m3 import image
    from pza_reload_condition import inspect
    from pza_timing_override import verify

    firmware = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    verify_equal(hashlib.sha256(firmware).hexdigest(),
                 "2b9a8266d6d3865d407020b47f3f878a4b2b000bcef7cef462d625691ad2aff8", "DCP SHA-256")
    dcp = firmware[4096:]
    m3 = image(firmware)
    result = static_check()
    result["device_tree_copies"] = tree_control()
    _, cfg = tree(dcp, 0x8A3928)
    verify_equal(cfg["twod-backlight"]["spi-cs"], {"index": 10, "off": 0x7480E, "on": 0x874220}, "SPI-CS")

    checks = (("pza-reload-condition", inspect(dcp)), ("pza-lec-completion", {
        "lec_completion": completion(m3, dcp), "output_buffers": output_buffers(m3), "pcc_threshold": pcc(dcp),
    }))
    for label, current in checks:
        old = read_json(LOCAL / f"2026-12-21-bcal/{label}.json")
        verify_equal(current, {key: old[key] for key in current}, label)
    route_sites = {
        0x310048: "mov w1, #0x7c",
        0x31005C: "mov w8, #2",
        0x310060: "mov w9, #4",
        0x310064: "csel w25, w9, w8, ne",
        0x310210: "bl #0x30b714",
        0x2CFB10: "adrp x16, #0x2d7000",
        0x2CFB24: "str x19, [x21, #0x60]",
        0x2D7C68: "strb wzr, [x0, #0x1d0]",
    }
    verify(dcp, route_sites)
    result["mode_and_receiver_sites"] = len(route_sites)
    check_ack(dcp)
    check_read_requests(dcp)
    boot = read_json(LOCAL / "2026-12-23-bcal/iboot-adcl-ack.json")
    verify_equal(scalar_refs(firmware), boot["scalar"], "DCP scalar readback evidence")
    result["host_loader"] = host_disassembly()

    record, _ = local_record()
    parts = split_adcl(payload(record))
    grid, _ = bcal(parts[b"BCAL"][0])
    baseline = read_json(BCAL / "summary.json")
    verify_equal(list(grid.shape), baseline["shape"], "matched BCAL shape")
    verify_equal(geometry(parts, grid), baseline["geometry"], "notch geometry")
    planes, shape = decode_psf(dcp, parts)
    psf = read_json(LOCAL / "2026-12-22-bcal/bcal-default-psf.json")
    verify_equal((usercal(dcp), shape, compare_white_tiles(planes)),
                 (psf["usercal_overrides"], psf["optical_records"], psf["comparison_with_white_photo_tiles"]), "PSF")
    result["matched_BCAL_shape"] = list(grid.shape)
    return result


def camera(root):
    with TemporaryDirectory(prefix="j604-camera-") as directory:
        tiles = Path(directory) / "tiles.csv"
        run(*PYTHON, "experiments/notch-tiles.py", str(tiles), "--extract", str(root / "re106"))
        verify_equal(tiles.read_bytes(), (RGB / "tiles.csv").read_bytes(), "historical 72-pair extraction")
    current = json.loads(run(*PYTHON, "experiments/bcal_axis_optical.py", "--verify-staged", "--camera-root", str(root)))
    verify_equal(current, read_json(LOCAL / "2026-12-24-bcal/axis-optical.json"), "BCAL camera comparison")
    return {"BCAL_camera_frames": current["checked_frame_records"], "C106_camera_pairs": 72}


def offscreen():
    current = run("experiments/run-local.sh", "--offscreen")
    names = ("gainmap-layer", "rgb-zones", "color-basis")
    expected = "".join((RGB / f"carenderer-{name}.txt").read_text() for name in names)
    verify_equal(current.splitlines(), expected.splitlines(), "offscreen renderer")
    with TemporaryDirectory(prefix="j604-stimulus-") as directory:
        binary = str(Path(directory) / "pza-order")
        run("xcrun", "clang", "-fobjc-arc", "-Wall", "-Wextra", "-Werror",
            "-framework", "AppKit", "-framework", "QuartzCore", "-framework", "CoreGraphics",
            "experiments/pza_order.m", "-o", binary)
        layout = json.loads(run(binary, "--describe"))
    for key, expected_geometry in (
        ("near_notch", {"window": [270, 40, 972, 406], "left": [486, 55, 216, 218], "right": [810, 55, 216, 218]}),
        ("lower_outer", {"window": [54, 652, 1404, 300], "left": [108, 764, 216, 163], "right": [1188, 764, 216, 163]}),
    ):
        verify_equal(layout[key], expected_geometry, key)
    verify_equal([layout[k] for k in ("screen_points", "scale", "color_space", "background", "bright_patch")],
                 [[1512, 982], 2, "sRGB", .12, .86], "stimulus display geometry and gray levels")
    template = json.loads(run(*PYTHON, "experiments/pza-roundtrip.py", "--template"))
    verify_equal(layout, template["plan"]["geometry"], "roundtrip template vs test window")
    return {"renderer_output_lines": len(current.splitlines()), "stimulus_geometries": 2}


def public():
    current = json.loads(run(*PYTHON, "experiments/pza_dp855_dispatch.py", "--apple"))
    request_sizes = [current[name]["request_bytes"] for name in ("X3090", "X3091")]
    dispatch_sizes = [current[name]["dispatcher_rows"] for name in ("X3090", "X3091")]
    verify_equal((request_sizes, dispatch_sizes, current["T8132_BLM"]["low_header_byte"]),
                 ([22, 22], [31, 31], ["0x3c", "0xb4"]), "public DP855/BLM disassembly")
    output = run(*PYTHON, "scripts/compare-public-j604-dven.py")
    if not output.rstrip().endswith("byte_identical True"):
        raise ValueError("J604 vendor calibration assets differ")
    variants = json.loads(run(*PYTHON, "scripts/compare-public-j604-dven.py", "--board-variants"))
    verify_equal(variants["declaring_board_classes"], 21, "25G83 manifest board count")
    return {"DP855_request_bytes": request_sizes,
            "J604_vendor_calibration": "26C60 and 26D5036g byte-identical", "25G83": variants}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--local", action="store_true", help="read pinned J604 firmware and matched FactoryData")
    cli.add_argument("--camera-root", type=Path, help="parent of historical re105 and re106")
    cli.add_argument("--offscreen", action="store_true", help="run renderer controls and fixed stimulus checks")
    cli.add_argument("--public", action="store_true", help="fetch pinned members from Apple using HTTP ranges")
    args = cli.parse_args()
    cases = [("archive", archive), ("archived_numbers", numeric), ("roundtrip_protocol", roundtrip)]
    if args.local:
        cases.append(("local_static", local_static))
    if args.camera_root:
        cases.append(("archived_camera", lambda: camera(args.camera_root.resolve())))
    if args.offscreen:
        cases.append(("offscreen", offscreen))
    if args.public:
        cases.append(("public_assets", public))
    passed = True
    for label, verify in cases:
        try:
            print(f"PASS {label} {json.dumps(verify())}", flush=True)
        except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
            print(f"FAIL {label} {error}", flush=True)
            passed = False
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
