#!/usr/bin/env python3
"""Read-only summaries for a naturally new macOS boot. No raw log output."""
import argparse
import collections
import datetime as dt
import json
import plistlib
import re
import subprocess

KERNEL_MARKERS = {
    "dcp_bcal_submit_ok": "Parser i: set BCAL data succeeded",
    "dcp_bcal_submit_fail": "Parser e: set BCAL data failed",
    "dcp_adcl_parse_result": "IOMFB: ADCL blob parsing",
    "dcp_adcl_already_set": "IOMFB: ADCL already set!",
    "dcp_adcl_map_failed": "Could not map ADCL",
}
LOADER_MARKERS = {
    "bc_submit_ok": "Parser i: set BCAL data succeeded",
    "bc_submit_fail": "Parser e: set BCAL data failed",
    "loader_fdr_attempt": "fetching signed bundle from FDR",
    "loader_fdr_data_null": "AMFDRDataCopy returned a null CFDataRef",
    "loader_fdr_dict_null": "AMFDRSealingMapCopyLocalDict returned a null CFDictionaryRef",
}

DETAIL_PREDICATE = (
    'process == "IOMFB_FDR_Loader" OR eventMessage CONTAINS[c] "BCAL" OR '
    'eventMessage CONTAINS[c] "ADCL" OR eventMessage CONTAINS[c] "dcpexpert" OR '
    'eventMessage CONTAINS[c] "BLM" OR eventMessage CONTAINS[c] "13860" OR '
    'eventMessage CONTAINS[c] "20646" OR senderImagePath ENDSWITH[c] "/AppleMobileDispH16G-DCP"'
)
VERIFIED_ADCL = re.compile(r"\bAMFDRDataVerifyInternal:\s+Success\s+ADCL:([A-Za-z0-9_.+\-]+)")


def detailed_counts(lines, panel_id=None, boot=None):
    """Attach fixed stage labels to an expanded search without emitting messages."""
    out = collections.Counter({key: 0 for key in (
        "loader_source_iteration", "loader_fdr_fetch", "loader_adcl_version",
        "loader_adcl_verified", "loader_adcl_verified_for_internal_panel",
        "loader_system_lcdca", "loader_system_od", "loader_system_dbm",
        "loader_pdcc_ffr_fallback", "loader_adcl_negative", "loader_bc_submit_ok",
        "loader_bc_submit_fail", "other_bcal_mentions", "other_adcl_mentions",
        "display_dcp_sender", "display_blm_mentions", "display_13860_mentions",
        "display_20646_mentions", "display_adcl_parse_result", "display_adcl_map_failure",
        "display_adcl_already_set", "corerepair_adcl_mentions", "log_query_mentions", "bad_json",
    )})
    stages = []
    internal_verification_seconds = []
    for row in lines:
        if not row.strip():
            continue
        try:
            event = json.loads(row)
        except ValueError:
            out["bad_json"] += 1
            continue
        if not isinstance(event, dict):
            out["bad_json"] += 1
            continue
        process = (event.get("processImagePath") or "").rsplit("/", 1)[-1]
        message = event.get("eventMessage") or ""
        if process == "log":
            out["log_query_mentions"] += bool(re.search(r"\b(?:BCAL|ADCL)\b", message, re.I))
            continue
        if process == "IOMFB_FDR_Loader":
            verified = VERIFIED_ADCL.search(message)
            same_panel = verified is not None and verified[1] == panel_id
            labels = {
                "loader_source_iteration": "Num Sources" in message,
                "loader_fdr_fetch": LOADER_MARKERS["loader_fdr_attempt"] in message,
                "loader_adcl_version": "IOMFB: ADCL version is" in message,
                "loader_adcl_verified": verified is not None,
                "loader_adcl_verified_for_internal_panel": same_panel,
                "loader_system_lcdca": "Processing" in message and re.search(r"LCDCA", message, re.I),
                "loader_system_od": "Processing" in message and re.search(r"[-_]OD(?:\.|\b)", message, re.I),
                "loader_system_dbm": "Processing" in message and re.search(r"DBM", message, re.I),
                "loader_pdcc_ffr_fallback": "couldn't read FFR" in message,
                "loader_adcl_negative": any(s in message for s in (
                    "AMFDRDataCopy returned a null", "AMFDRSealingMapCopyLocalDict returned a null",
                    "FDR bundle is empty", "FDR bundle is not trusted", "fdr_open failed",
                )),
                "loader_bc_submit_ok": LOADER_MARKERS["bc_submit_ok"] in message,
                "loader_bc_submit_fail": LOADER_MARKERS["bc_submit_fail"] in message,
            }
            for key, matched in labels.items():
                if matched:
                    out[key] += 1
                    stages.append(key)
            if same_panel and boot is not None and event.get("timestamp"):
                try:
                    timestamp = dt.datetime.fromisoformat(event["timestamp"])
                except ValueError:
                    continue
                internal_verification_seconds.append(int(timestamp.timestamp()) - boot)
            continue
        sender = (event.get("senderImagePath") or "").rsplit("/", 1)[-1]
        blm = bool(re.search(r"\b(?:BLM\w*|PCC2DBLM)\b", message, re.I))
        display = sender == "AppleMobileDispH16G-DCP" or blm or bool(re.search(
            r"IOMFB|backlight|\bBCAL\b", message, re.I
        ))
        out["display_dcp_sender"] += sender == "AppleMobileDispH16G-DCP"
        out["display_blm_mentions"] += blm
        out["other_bcal_mentions"] += bool(re.search(r"\bBCAL\b", message, re.I))
        out["other_adcl_mentions"] += bool(re.search(r"\bADCL\b", message, re.I))
        out["corerepair_adcl_mentions"] += (
            sender == "CoreRepairCore" and bool(re.search(r"\bADCL\b", message, re.I))
        )
        out["display_13860_mentions"] += display and bool(re.search(r"\b13860\b", message))
        out["display_20646_mentions"] += display and bool(re.search(r"\b20646\b", message))
        for key, marker in (
            ("display_adcl_parse_result", "dcp_adcl_parse_result"),
            ("display_adcl_map_failure", "dcp_adcl_map_failed"),
            ("display_adcl_already_set", "dcp_adcl_already_set"),
        ):
            out[key] += KERNEL_MARKERS[marker] in message
    return {
        "matches": dict(out),
        "loader_stage_order": stages,
        "internal_verification_seconds_after_boot": internal_verification_seconds,
    }


def panel_identifier():
    product, = plistlib.loads(subprocess.check_output([
        "/usr/sbin/ioreg", "-al", "-p", "IODeviceTree", "-r", "-n", "product", "-d", "1",
    ]))
    ident = product.get("coverglass-serial-number")
    raw = product.get("raw-panel-serial-number")
    if isinstance(ident, bytes) and isinstance(raw, bytes) and 8 <= len(ident) <= 64:
        if ident.isalnum() and ident in raw:
            return ident.decode("ascii")
    return None


def counts(lines):
    out = collections.Counter({key: 0 for key in (
        "kernel_control", "kernel_display_control", "loader", "bc_kernel_mentions",
        "bad_json", *KERNEL_MARKERS, *LOADER_MARKERS)})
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
            out["kernel_display_control"] += bool(re.search(r"IOMFB|AppleDCP|RTKit", msg))
            for key, marker in KERNEL_MARKERS.items():
                out[key] += marker in msg
        elif name == "IOMFB_FDR_Loader":
            out["loader"] += 1
            for key, marker in LOADER_MARKERS.items():
                out[key] += marker in msg
    return dict(out)

def self_test():
    lines = [json.dumps(dict(processImagePath=p, eventMessage=m)) for p,m in [
        ("/usr/bin/IOMFB_FDR_Loader", "All done primary"),
        ("/usr/bin/IOMFB_FDR_Loader", "Parser e: set BCAL data failed"),
        ("/usr/bin/IOMFB_FDR_Loader", "Parser i: set BCAL data succeeded"),
        ("/usr/bin/unrelated", "Parser i: set BCAL data succeeded"),
        ("/kernel", "IOMFB: ADCL blob parsing"),
        ("/kernel", "RTKit: Parser i: set BCAL data succeeded"),
        ("/kernel", "other control")]]
    result = counts(lines)
    expected = dict(kernel_control=3, kernel_display_control=2, loader=3, bc_submit_ok=1,
        bc_submit_fail=1, bc_kernel_mentions=1, bad_json=0, dcp_bcal_submit_ok=1,
        dcp_adcl_parse_result=1)
    assert all(result[key] == value for key, value in expected.items())
    assert not any(value for key, value in result.items() if key not in expected)
    assert counts(["{invalid"])["bad_json"] == 1
    detail = detailed_counts(lines)
    assert detail["loader_stage_order"] == ["loader_bc_submit_fail", "loader_bc_submit_ok"]
    assert detail["matches"]["display_adcl_parse_result"] == 1
    verification = json.dumps({
        "processImagePath": "/usr/bin/IOMFB_FDR_Loader",
        "eventMessage": "AMFDRDataVerifyInternal: AMFDRDataVerifyInternal: Success ADCL:TESTPANEL",
        "timestamp": "2026-01-01 00:00:03+0000",
    })
    matched = detailed_counts([verification], "TESTPANEL", 1767225600)
    assert matched["matches"]["loader_adcl_verified_for_internal_panel"] == 1
    assert matched["internal_verification_seconds_after_boot"] == [3]
    assert "TESTPANEL" not in json.dumps(matched)
    print("self_test=pass")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--source-detail", action="store_true", help="Targeted debug-level source and acceptance markers")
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
    options = ["--debug"] if a.source_detail else []
    predicate = DETAIL_PREDICATE if a.source_detail else 'process == "kernel" OR process == "IOMFB_FDR_Loader"'
    result = subprocess.run(["/usr/bin/log","show","--style","ndjson","--info", *options,
         "--start",dt.datetime.fromtimestamp(boot).strftime(fmt),
         "--end",dt.datetime.fromtimestamp(end).strftime(fmt), "--predicate", predicate],
         capture_output=True, text=True, timeout=40, check=False)
    if result.returncode:
        raise SystemExit("log_scan=unavailable")
    if a.source_detail:
        print(json.dumps(detailed_counts(result.stdout.splitlines(), panel_identifier(), boot),
                         sort_keys=True))
        return
    report = counts(result.stdout.splitlines())
    report["interpretation"] = ("positive_control_seen_not_proof_of_completeness"
        if report["kernel_control"] else "boot_window_not_verified")
    report["physical_application"] = "not_observed"
    print(json.dumps(report, sort_keys=True))

if __name__ == "__main__":
    main()
