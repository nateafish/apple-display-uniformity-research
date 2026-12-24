#!/usr/bin/env python3
"""Compare normal diagnostics around two fixed bright-patch updates."""
import json
from pathlib import Path
import re
import select
import subprocess
import sys
import time


def sample():
    result, stamp = {}, None
    for flag in ("-s", "-lts"):
        run = subprocess.run(["/usr/bin/IOMFBDiagnose", "-d", "0", flag],
                             capture_output=True, text=True, timeout=3)
        result[flag] = dict(exit=run.returncode, lines=len(run.stdout.splitlines()),
                            target_mentions=len(re.findall(
                                r"\b(?:0x)?(?:40|308)?6b(?:4010|8800)\b", run.stdout, re.I)),
                            swap_register_fields=run.stdout.count("Last Swap Written Registers"))
        if flag == "-lts" and run.returncode == 0:
            match = re.search(r"LTS_Timestamp\[(0x[\da-f]+)\]", run.stdout, re.I)
            if match:
                stamp = int(match[1], 16)
    return result, stamp


def observe(binary, region):
    pids = subprocess.check_output(["/usr/bin/pgrep", "-x", "NotchBalance"], text=True, timeout=2).split()
    if len(pids) != 1:
        raise RuntimeError("expected one running NotchBalance process")
    before, last_stamp = sample()
    result = {"region": region, "baseline": before,
              "baseline_lts_present": last_stamp is not None, "updates": []}
    with subprocess.Popen([str(binary.resolve(strict=True)), pids[0], region],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as window:
        try:
            for side, command in (("left", b"l"), ("right", b"r")):
                sent = time.monotonic()
                window.stdin.write(command)
                window.stdin.flush()
                if not select.select([window.stdout], [], [], 3)[0]:
                    raise RuntimeError("window acknowledgment timeout")
                fields = window.stdout.readline().split()
                if len(fields) != 3 or fields[0] != b"B":
                    raise RuntimeError("expected the validated window below NotchBalance")
                intersecting_windows = int(fields[2])
                verified_ms = round(1000 * (time.monotonic() - sent))
                samples = []
                for _ in range(2):
                    started_ms = round(1000 * (time.monotonic() - sent))
                    diagnostic, stamp = sample()
                    advanced = stamp > last_stamp if stamp is not None and last_stamp is not None else None
                    samples.append(dict(started_ms=started_ms, lts_advanced=advanced, diagnostic=diagnostic))
                    last_stamp = stamp
                    time.sleep(.35)
                result["updates"].append(dict(side=side, verified_ms=verified_ms, order="below_overlay",
                                              intersecting_windows=intersecting_windows, samples=samples))
        finally:
            window.stdin.close()
            try:
                status = window.wait(timeout=4)
            except subprocess.TimeoutExpired:
                window.kill()
                raise
    if status != 0:
        raise RuntimeError(f"window exited {status}")
    return result


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[2] not in ("near", "lower"):
        sys.exit("usage: lec-runtime-observe.py COMPILED_PZA_ORDER near|lower")
    print(json.dumps(observe(Path(sys.argv[1]), sys.argv[2]), indent=2))
