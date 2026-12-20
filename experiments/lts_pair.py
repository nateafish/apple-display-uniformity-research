"""Sample only the LTS and powerlog summaries printed by the system utility."""

import argparse
import json
import re
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from factory_bcal import check


def diagnose(flag):
    return subprocess.check_output(["/usr/bin/IOMFBDiagnose", flag], text=True, timeout=3)


def read():
    text = diagnose("-lts")
    match = re.search(r"LTS_Timestamp\[(0x[\da-f]+)\], (.*)", text)
    check(match is not None, "LTS missing")
    a = np.array([int(z, 16) for z in match[2].strip().split(", ")])
    watts = int(re.search(r"LTS_Total_power = (0x[\da-f]+)", text)[1], 16)
    check(len(a) == 54 and a.sum() == watts, "LTS total")
    nits = float(re.search(r"Input brightness: ([0-9.]+)", text)[1])
    return int(match[1], 16), a, nits


def power():
    lines = diagnose("-powerlog").splitlines()
    out = []
    for line in lines:
        if line.startswith("packet_id["):
            fields = re.findall(r"0x[0-9a-f]+", line)
            check(len(fields) == 6 and "max_zone_current(0.14)" in line, "power record")
            out.append([int(z, 16) for z in fields])
    return out


def measure(path, controls):
    read()
    power()
    print(json.dumps({"utc": datetime.now(UTC).isoformat(timespec="seconds")}), flush=True)
    args = [str(path.resolve())]
    if controls:
        args.append("--controls")
    with subprocess.Popen(args, stdout=subprocess.PIPE) as p:
        for expected in (
            [0, 1, 2, 4, 5, 0, 5, 4, 2, 1, 0, 6, 8, 7, 6, 7, 8, 6]
            if controls
            else [0, 1, 2, 3, 2, 1, 0, 2, 1, 3, 1, 2, 0]
        ):
            check(p.stdout.readline().strip() == str(expected).encode(), "window sequence")
            start = time.monotonic()
            samples = {}
            while time.monotonic() - start < 2.90:
                t, a, nits = read()
                samples.setdefault(t, (time.monotonic() - start, a, nits))
                time.sleep(0.068)
            records = power()
            latest_t, a, nits = read()
            samples.setdefault(latest_t, (time.monotonic() - start, a, nits))
            elapsed = time.monotonic() - start
            age, latest, level = list(samples.values())[-1]
            print(
                json.dumps(
                    {
                        "condition": expected,
                        "elapsed": round(elapsed, 3),
                        "unique_times": len(samples),
                        "usable": elapsed < (3.28 if controls else 3.05)
                        and age > 1.70
                        and len(samples) >= 2,
                        "last_update_s": round(age, 3),
                        "nits": level,
                        "packets": len(records),
                        "last_mA": round(records[-1][0] / 2**18, 4) if records else None,
                        "max_zone_code": records[-1][4] if records else None,
                        "lts_total_W": round(latest.sum() / 65536, 6),
                        "lts": latest.tolist(),
                    }
                ),
                flush=True,
            )
        check(p.wait(timeout=3) == 0, "test window")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("window", type=Path)
    parser.add_argument("--controls", action="store_true")
    args = parser.parse_args()
    measure(args.window, args.controls)
