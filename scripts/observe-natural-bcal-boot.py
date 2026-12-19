#!/usr/bin/env python3
"""Read-only summaries for a naturally new macOS boot. No raw log output."""
import argparse
import collections
import datetime as dt
import json
import re
import subprocess

def counts(lines):
    out = collections.Counter({key: 0 for key in (
        "kernel_control", "loader", "bc_submit_ok", "bc_submit_fail",
        "bc_kernel_mentions", "bad_json")})
    for row in lines:
        if not row.strip():
            continue
        try:
            event = json.loads(row)
        except (ValueError, TypeError):
            out["bad_json"] += 1
            continue
        if not isinstance(event, dict):
            out["bad_json"] += 1
            continue
        name = event.get("processImagePath", "").rsplit("/", 1)[-1]
        msg = event.get("eventMessage", "")
        if name == "kernel":
            out["kernel_control"] += 1
            out["bc_kernel_mentions"] += bool(re.search(r"\bBCAL\b", msg))
        elif name == "IOMFB_FDR_Loader":
            out["loader"] += 1
            out["bc_submit_ok"] += "Parser i: set BCAL data succeeded" in msg
            out["bc_submit_fail"] += "Parser e: set BCAL data failed" in msg
    return dict(out)

def self_test():
    lines = [json.dumps(dict(processImagePath=p, eventMessage=m)) for p,m in [
        ("/usr/bin/IOMFB_FDR_Loader", "All done primary"),
        ("/usr/bin/IOMFB_FDR_Loader", "Parser e: set BCAL data failed"),
        ("/usr/bin/IOMFB_FDR_Loader", "Parser i: set BCAL data succeeded"),
        ("/usr/bin/unrelated", "Parser i: set BCAL data succeeded"),
        ("/kernel", "BCAL mentioned, no application confirmed"),
        ("/kernel", "other control")]]
    assert counts(lines) == dict(kernel_control=2, loader=3, bc_submit_ok=1,
        bc_submit_fail=1, bc_kernel_mentions=1, bad_json=0)
    assert counts(["{invalid"])["bad_json"] == 1
    print("self_test=pass")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--known-boot", type=int, help="Local epoch of the previous observed boot, not for publication")
    a = p.parse_args()
    if a.self_test:
        self_test()
        return
    if not a.known_boot or a.known_boot < 0:
        p.error("provide a previously recorded local --known-boot to gate collection")
    raw = subprocess.check_output(["/usr/sbin/sysctl","-n","kern.boottime"], text=True)
    m = re.search(r"\bsec\s*=\s*(\d+)", raw)
    if not m:
        raise SystemExit("boot_uncertain")
    boot = int(m[1])
    if boot <= a.known_boot:
        print("log_scan=skipped_unchanged_boot")
        return
    end = min(boot + 1800, int(dt.datetime.now().timestamp()))
    fmt = "%Y-%m-%d %H:%M:%S"
    result = subprocess.run(["/usr/bin/log","show","--style","ndjson","--info",
         "--start",dt.datetime.fromtimestamp(boot).strftime(fmt),
         "--end",dt.datetime.fromtimestamp(end).strftime(fmt),
         "--predicate",'process == "kernel" OR process == "IOMFB_FDR_Loader"'],
         capture_output=True, text=True, timeout=40, check=False)
    if result.returncode:
        raise SystemExit("log_scan=unavailable")
    report = counts(result.stdout.splitlines())
    report["interpretation"] = ("positive_control_seen_not_proof_of_completeness"
        if report["kernel_control"] else "boot_window_not_verified")
    report["physical_application"] = "not_observed"
    print(json.dumps(report, sort_keys=True))

if __name__ == "__main__":
    main()
