"""A short B/F/B control for ordinary opaque patches over/under NotchBalance.
Only our own test window is moved. The output is aggregate numeric data.
"""

import argparse
import json
import subprocess
import time
from pathlib import Path

from factory_bcal import check
from lts_pair import power, read


def condition(child, cmd, expected):
    child.stdin.write(cmd.encode("ascii"))
    child.stdin.flush()
    fields = child.stdout.readline().split()
    check(len(fields) == 3, "missing window status")
    order = "F" if expected.isupper() else "B"
    check(fields[0].decode("ascii") == order, "wrong relative order")
    check(int(fields[2]) == 0, "another window intersects the stimulus")
    return float(fields[1])


def capture(child, cmd):
    alpha = condition(child, cmd, cmd)
    start = time.monotonic()
    samples = {}
    while time.monotonic() - start < 2.96:
        stamp, channels, nits = read()
        samples.setdefault(stamp, (time.monotonic() - start, channels, nits))
        time.sleep(0.074)
    records = power()
    check(condition(child, "?", cmd) == alpha, "overlay opacity changed")
    age, channels, nits = list(samples.values())[-1]
    check(len(samples) >= 3 and age > 1.7, "not enough recent LTS data")
    check(len(records) >= 2, "not enough power packets")
    check(len({v[2] for v in samples.values()}) == 1, "brightness change")
    return {
        "state": cmd,
        "overlay_alpha": alpha,
        "elapsed": round(time.monotonic() - start, 3),
        "last_update_s": round(age, 3),
        "lts_count": len(samples),
        "packets": len(records),
        "nits": nits,
        "mA": records[-1][0] / 2**18,
        "max_zone_code": records[-1][4],
        "lts": channels.tolist(),
    }


def run(window, region):
    pids = subprocess.check_output(
        ["/usr/bin/pgrep", "-x", "NotchBalance"], text=True
    ).split()
    check(len(pids) == 1, "one running overlay required")
    read()
    power()  # consumes old diagnostic packets before starting
    with subprocess.Popen(
        [str(window.resolve()), pids[0], region],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    ) as child:
        try:
            for cmd in "blrBRLLRBrlb":
                result = capture(child, cmd)
                print(
                    json.dumps(dict(region=region, **result), allow_nan=False),
                    flush=True,
                )
        finally:
            child.stdin.close()
            child.wait(timeout=6)
        check(child.returncode == 0, "window failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("window", type=Path)
    parser.add_argument("region", choices=["near", "lower"])
    args = parser.parse_args()
    run(args.window, args.region)
