#!/usr/bin/env python3
"""Export one saved J604 unified-log NDJSON batch. No collection or system lookup.

    python3 -B scripts/j604_macos_log_export.py < live.ndjson > live.json
    python3 -B scripts/j604_macos_log_export.py history.ndjson > history.json

One invocation gives one JSON object. Keep batches separate. retained_count
counts input rows, never attempts. Aliases denote equal field values locally,
not instances. Display, calibration round, result source and hardware state
remain unresolved. Input coverage says nothing about the original query.

dt_ticks is relative to the first retained timed row per boot in input order.
Without a boot it stays null. unverified_batch_ticks preserves the numerical
difference from the first timed bootless row without claiming a shared boot.
The static site profile (26D5036l, Calibrator 214.3.5) is not a version check.
"""

import json
import re
import sys
from collections import Counter

# Pure tables only. The original observers also access installed components.
# experiments/j604_loader_launch.py, j604_loader_session.py, j604_loader_observe.py
FB_UUID = "f3a2e509-2787-3bda-87b0-90e19d4a5287"
RT_UUID = "85b5bc68-6183-3589-931a-29482df03f63"
CA_UUID = "d8f5e025-c50d-3305-904a-4c7a9ba102aa"
NAMES = {"IOMFB_FDR_Loader": "loader", "Pro Display Calibrator": "calibrator",
         "WindowServer": "windowserver", "kernel": "kernel"}
SENDERS = {**NAMES, "IOMobileFramebuffer": "framebuffer", "RTBuddy": "rtbuddy",
           "com.apple.driver.RTBuddy": "rtbuddy", "QuartzCore": "quartzcore"}
DCP = re.compile(r"\[(DCP0?):([^:\]]+):([0-9]{1,6})\]\s*(.*)", re.I)
PIPE = "UPPipeDCP_H16GSC.cpp"
DCP_SITES = {
    11109: (PIPE, "UserCal: calling get_aft_gain", "gain_object"),
    11123: (PIPE, "UserCal: calling set_aft_gain", "write_gain"),
    10900: (PIPE, "UserCal: Exit calibration", "preset_exit"),
    237: ("UserCal.cpp", "Trigger reload of calibration data", "exit_detail"),
    244: ("UserCal.cpp", "trigger_user_cal_loader", "exit_before_d103"),
    263: ("UserCal.cpp", "trigger_user_cal_loader", "reset_before_d103"),
    1306: ("DisplayDataBlockParser.cpp", "set BCAL data succeeded", "dcp_bcal_succeeded"),
    1307: ("DisplayDataBlockParser.cpp", "set BCAL data failed", "dcp_bcal_failed"),
    328: ("AppleDCPDisplayService.cpp", "reloading ADCl FDR data", "property_reload"),
    19614: (PIPE, "ADCL already set", "resource_already_set"),
    19623: (PIPE, "ADCL blob parsing", "resource_result"),
    4969: ("Block_PCC2DBlm_v5.cpp", "Quiescing callback", "dcp_blm_quiesce"),
    2556: ("UnifiedPipeline.cpp", "set_device_enabled_gated:", "dcp_device_power"),
    5280: ("UnifiedPipeline.cpp", "hard_power_state ", "dcp_hard_power"),
    13046: (PIPE, "set_run_mode_safe: no need to defer:", "dcp_run_mode"),
    13066: (PIPE, "set_run_mode_safe: deferring:", "dcp_run_mode_defer"),
    4160: ("UnifiedPipeline.cpp", "Wait for one frame after alpm disable", "dcp_wait_frame"),
    22045: (PIPE, "Lower vid clock to 24Mhz", "dcp_lower_clock"),
    6737: ("Block_PCC2DBlm_v5.cpp", "[set_lts_buffer]", "dcp_blm_lts"),
    249: ("MxHal_v1.cpp", "IOMFB: load BLM M3 IMem", "dcp_blm_load"),
    21228: (PIPE, "handle_stage1_enable blm_en 1", "dcp_blm_enable"),
    162: ("UPTSQManager.cpp", "power_down_M3: disabling M3", "dcp_m3_disable"),
}
DCP_POWER_STATES = {
    "hard_power_state 1 fTimingsUpdatePowerState 1 fControllerPowerState 1 fSoftPowerState 0  newCtrlrState 0": "soft_off",
    "hard_power_state 0 fTimingsUpdatePowerState 0 fControllerPowerState 1 fSoftPowerState 1  newCtrlrState 0": "mode_off",
    "hard_power_state 0 fTimingsUpdatePowerState 1 fControllerPowerState 0 fSoftPowerState 0  newCtrlrState 0": "hard_off",
    "hard_power_state 1 fTimingsUpdatePowerState 1 fControllerPowerState 0 fSoftPowerState 0  newCtrlrState 0": "hard_only",
    "hard_power_state 1 fTimingsUpdatePowerState 1 fControllerPowerState 0 fSoftPowerState 1  newCtrlrState 1": "ctrl_on",
}
DCP_DEV_STATES = {
    "set_device_enabled_gated: current state: 1, requested state: 0": "disable",
    "set_device_enabled_gated: current state: 0, requested state: 1": "enable",
    "set_device_enabled_gated: current state: 1, requested state: 1": "keep",
}
DCP_RUN_MODES = {
    "set_run_mode_safe: no need to defer: 1 -> 0": "1->0",
    "set_run_mode_safe: no need to defer: 0 -> 1": "0->1",
    "set_run_mode_safe: no need to defer: 1 -> 2": "1->2",
    "set_run_mode_safe: deferring: 4 -> 2": "4->2",
    "set_run_mode_safe: deferring: 2 -> 4": "2->4",
}
CA_EVENTS = {
    (0x3F00B8, "Display 1 set power state 0"): "ws_set_power_off",
    (0x3F00B8, "Display 1 set power state 1"): "ws_set_power_on",
    (0x3BC414, "IOMFBDisplay::complete_display_state_transition display_id=1, current_state=off"): "ws_state_off",
    (0x3BC414, "IOMFBDisplay::complete_display_state_transition display_id=1, current_state=on"): "ws_state_on",
    (0x3EFA68, "IOMFBDisplay::set_display_state display_id=1 current_state=off target_state=on"): "ws_request_on",
}

# experiments/j604_macos_cancel_signals.py. Return offsets, not call addresses.
COMMAND = r"Display Command -?[0-9]+: (succeeded|failed)"
APP_SITES = [
    (0x37DA8, 0x768, "setup_notice", r"Setting up display for calibration\.\.\."),
    (0x37448, 0x768, "begin_result", COMMAND),
    (0x36318, 0x708, "warm_notice", r"Warm up display for calibration\.\.\."),
    (0x36434, 0x708, "warm_mode", COMMAND),
    (0x364EC, 0x708, "warm_pattern", r"Set to pattern -?[0-9]+ (?:succeeded|<private>)"),
    (0x37E8C, 0x768, "warm_result", r"Warm up (succeeded|failed)"),
    (0x35C5C, 0x6CC, "commit_precheck", r"App calibration commit (failed) for display \S+"),
    (0x35CF4, 0x6CC, "commit_result", r"App calibration commit (succeeded|failed) for display \S+"),
    (0x38218, 0x768, "commit_caller", r"Apply Table -?[0-9]+: (succeeded|failed)"),
    (0x38884, 0x768, "post_commit_mode", COMMAND),
    (0x36FA8, 0x750, "elapsed", r"Calibration completed in [0-9.eE+-]+ minutes"),
    (0x38910, 0x768, "end_caller", COMMAND),
]
APP = {pc - delta * x: (name, re.compile(fmt), ("arm64e", "arm64e.x1")[x])
       for pc, delta, name, fmt in APP_SITES for x in (0, 1)}

# experiments/j604_native_loader.py, j604_loader_launch.py and j604_ean_status.py
SOURCE = re.compile(r"num sources ([0-9]{1,4}) curr\[\s*([0-9]{1,4})\s*\] "
                    r"->source (0x[0-9a-f]{1,16}) keys (0x[0-9a-f]{1,16})\b")
SOURCES = {(3, 0, 2, 1), (3, 1, 3, 1), (3, 2, 4, 32)}
BCAL = {"Parser i: set BCAL data succeeded": "succeeded",
        "Parser e: set BCAL data failed": "failed"}


def loader_marker(pc, msg):
    text = msg.lower()
    if pc == 0x38B0:
        if "num sources" in text:
            hits = SOURCE.findall(text)
            if len(hits) == 1 and text.count("num sources") == 1:
                a, b, c, d = hits[0]
                fields = (int(a), int(b), int(c, 16), int(d, 16))
                if fields in SOURCES:
                    return dict(event="loader_source", total=fields[0], index=fields[1],
                                source=fields[2], keys=fields[3])
            return dict(event="loader_source_other")
        if text in ("usercal: powering down", "usercal: powering up"):
            return dict(event="loader_before_down" if text.endswith("down") else "loader_before_up")
        if "fetching signed bundle from fdr" in text:
            return dict(event="loader_fetch")
    elif pc == 0xC6C:
        if re.search(r"\bsuccess adcl:", text):
            return dict(event="loader_adcl_succeeded")
        if "ean read failed" in text:
            return dict(event="loader_ean_read_failed")
    elif pc == 0xD4C4:
        # No result is assigned to a source, even if it immediately follows one.
        if msg in BCAL:
            return dict(event="loader_bcal", result=BCAL[msg], form="parser")
        if text in ("set bcal data succeeded", "set bcal data failed"):
            return dict(event="loader_bcal", result=text.split()[-1], form="bare")
        return dict(event="loader_bcal", result="unknown")
    elif pc == 0x22A00 and "set prc table config succeeded" in text:
        return dict(event="loader_prc_config_succeeded")
    elif pc == 0x22AF4 and "set prc luts succeeded" in text:
        return dict(event="loader_prc_luts_succeeded")
    elif pc in (0xE208, 0xE798):
        return dict(event="loader_psfa_site" if pc == 0xE208 else "loader_psfm_site")


def marker(proc, sender, pc, msg):
    if (proc, sender) == ("loader", "loader"):
        return loader_marker(pc, msg)
    if (proc, sender) == ("loader", "framebuffer"):
        text = msg.lower()
        if pc == 0x364A4 and text.endswith(": primary"):
            return dict(event="primary")
        if pc == 0x31B1C and text.endswith("name = primary-1"):
            return dict(event="secondary_missing" if "found=0 " in text else "secondary_lookup")
    if (proc, sender) == ("windowserver", "framebuffer"):
        if pc == 0x3DBC:
            return dict(event="framework_bcal", result=BCAL.get(msg, "unknown"))
        if pc == 0x2A45C and "IOMobileFramebufferSetPreset" in msg:
            return dict(event="preset_call")
        if pc == 0x33B50 and msg.startswith("UserCalibration_ReadEAN failed:"):
            return dict(event="framework_ean_read_failed")
        if pc == 0x33E98 and msg.startswith("UserCalibration_WriteEAN EANSize write failed"):
            return dict(event="framework_ean_write_failed")
    if (proc, sender) == ("windowserver", "quartzcore"):
        label = CA_EVENTS.get((pc, msg))
        if label:
            return dict(event=label)
    if (proc, sender) == ("kernel", "rtbuddy") and pc == 0x35234:
        match = DCP.fullmatch(msg)
        if match:
            line = int(match[3])
            body = match[4].strip()
            if line in DCP_SITES:
                name, phrase, label = DCP_SITES[line]
                if match[2] in (name, name[-18:], name[-17:]) and phrase in body:
                    event = dict(event=label, prefix=match[1].upper(), file=name, site_line=line)
                    if label == "dcp_device_power":
                        event["transition"] = DCP_DEV_STATES.get(body, "other")
                    elif label == "dcp_hard_power":
                        event["transition"] = DCP_POWER_STATES.get(body, "other")
                    elif label in ("dcp_run_mode", "dcp_run_mode_defer"):
                        event["transition"] = DCP_RUN_MODES.get(body, "other")
                    elif label == "dcp_blm_enable":
                        if body.endswith("ltm_en 0"):
                            event["ltm"] = 0
                        elif body.endswith("ltm_en 1"):
                            event["ltm"] = 1
                    return event
            if match[2] in ("Block_PCC2DBlm_v5.cpp", "ck_PCC2DBlm_v5.cpp") and any(
                    tok in body.lower() for tok in ("while display is on", "blm firmware disable")):
                return dict(event="dcp_blm_error", prefix=match[1].upper(),
                            file="Block_PCC2DBlm_v5.cpp", site_line=line)
    if (proc, sender) == ("calibrator", "calibrator") and pc in APP:
        label, pattern, profile = APP[pc]
        match = pattern.fullmatch(msg)
        if match:
            event = dict(event=label, site_profile=profile)
            if match.groups():
                event["result"] = match[1]
            return event


def fields(row):
    """Never copy the input object or dynamically supplied field names."""
    missing, invalid = [], []

    def get(key):
        value = row.get(key)
        if value is None or (isinstance(value, str) and not value.strip()):
            missing.append(key)
        elif key.endswith("UUID"):
            if isinstance(value, str):
                value = value.strip().lower()
                if (re.fullmatch(r"[a-z0-9_.-]{1,128}", value)
                        and value not in ("unknown", "null", "none")
                        and value.replace("-", "").strip("0")):
                    return value
            invalid.append(key)
        elif key.endswith("Path") or key == "eventMessage":
            if isinstance(value, str):
                return value.strip()
            invalid.append(key)
        elif type(value) is int and 0 < value < 2**64:
            return value
        elif (key == "processID" and type(value) is int and value == 0
              and row.get("processImagePath") == "/kernel"):
            return 0
        else:
            invalid.append(key)
        return None

    keys = ("processImagePath", "senderImagePath", "processImageUUID", "senderImageUUID",
            "processID", "threadID", "bootUUID", "machTimestamp", "senderProgramCounter", "eventMessage")
    return {key: get(key) for key in keys}, missing, invalid


def identify(f, proc):
    image, sender = f["processImageUUID"], f["senderImageUUID"]
    if sender == FB_UUID:
        role = "framebuffer"
    elif sender == RT_UUID:
        role = "rtbuddy"
    elif sender == CA_UUID:
        role = "quartzcore"
    elif proc in ("loader", "calibrator") and image and sender == image:
        role = proc
    elif not sender or (proc in ("loader", "calibrator") and not image):
        return None, "incomplete"
    else:
        return None, "unrecognized_sender"
    path = f["senderImagePath"]
    if path and SENDERS.get(path.rsplit("/", 1)[-1]) != role:
        return None, "sender_conflict"
    if proc in ("loader", "calibrator") and image in (RT_UUID, FB_UUID, CA_UUID):
        return None, "sender_conflict"
    return role, None


def reject(_):
    raise ValueError


def unique_keys(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def export(lines):
    """Accept an iterable of NDJSON bytes. All state is local to this call."""
    events = []
    aliases = {key: {} for key in ("b", "p", "t", "i")}
    anchors, previous, seen = {}, {}, set()
    missing, invalid = Counter(), Counter()
    counts = Counter(dict.fromkeys(("blank", "malformed", "non_object", "other_process",
                                    "incomplete", "sender_conflict", "unrecognized_sender",
                                    "unmatched"), 0))

    def alias(group, value, *scope):
        if value is None:
            return None
        table = aliases[group]
        return table.setdefault((*scope, value), group + str(len(table) + 1))

    n = 0
    lines = iter(lines)
    read_error = False
    while True:
        try:
            line = next(lines)
        except StopIteration:
            break
        except OSError:
            read_error = True
            break
        n += 1
        if not line.strip():
            counts["blank"] += 1
            continue
        try:
            row = json.loads(line.decode("utf-8"), parse_constant=reject, object_pairs_hook=unique_keys)
        except (ValueError, RecursionError, OverflowError):
            counts["malformed"] += 1
            continue
        if not isinstance(row, dict):
            counts["non_object"] += 1
            continue
        path = row.get("processImagePath")
        if isinstance(path, str) and path.strip():
            proc = NAMES.get(path.rsplit("/", 1)[-1])
            if not proc or (proc == "kernel" and path != "/kernel"):
                counts["other_process"] += 1
                continue
        else:
            proc = None
        f, absent, bad = fields(row)
        missing.update(absent)
        invalid.update(bad)
        pc = f["senderProgramCounter"]
        if not proc or not pc:
            counts["incomplete"] += 1
            continue
        sender, reason = identify(f, proc)
        if reason:
            counts[reason] += 1
            continue
        item = marker(proc, sender, pc, f["eventMessage"] or "")
        if not item:
            counts["unmatched" if f["eventMessage"] else "incomplete"] += 1
            continue

        boot = alias("b", f["bootUUID"])
        pid = alias("p", f["processID"], boot)
        item.update(line=n, process=proc, sender=sender, pc=hex(pc), boot=boot, pid=pid,
                    thread=alias("t", f["threadID"], boot, pid),
                    process_image=alias("i", f["processImageUUID"]),
                    sender_image=alias("i", f["senderImageUUID"]),
                    missing=absent, invalid=bad, dt_ticks=None)
        tick = f["machTimestamp"]
        if tick is not None:
            key = "dt_ticks" if boot else "unverified_batch_ticks"
            item[key] = tick - anchors.setdefault(boot, tick)
            if (boot, tick) in seen:
                item["repeated_tick"] = True
            if boot in previous and tick < previous[boot]:
                item["decreasing_tick"] = True
            previous[boot] = tick
            seen.add((boot, tick))
        events.append(item)

    if read_error:
        status = "input_error"
    elif n == 0:
        status = "empty"
    elif n == counts["blank"]:
        status = "blank_only"
    elif n == counts["blank"] + counts["malformed"] + counts["non_object"]:
        status = "invalid_only"
    else:
        status = "retained" if events else "no_match"
    return dict(retained_count=len(events), events=events,
                coverage=dict(status=status, input_lines=n, excluded=dict(counts),
                              input_damaged=bool(read_error or counts["malformed"] or counts["non_object"]),
                              retained_without_boot=sum(e["boot"] is None for e in events),
                              retained_without_tick=sum("machTimestamp" in e["missing"] + e["invalid"]
                                                        for e in events),
                              missing=dict(missing), invalid=dict(invalid)))


def main(args):
    if args in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    try:
        if not args or args == ["-"]:
            result = export(sys.stdin.buffer)
        elif len(args) == 1 and not args[0].startswith("-"):
            with open(args[0], "rb") as source:
                result = export(source)
        else:
            raise ValueError
    except (OSError, ValueError):
        # A filename, exception string or CLI argument could be sensitive.
        result = dict(retained_count=0, events=[], coverage=dict(status="input_error", input_damaged=True))
    print(json.dumps(result, separators=(",", ":")))
    return 2 if result["coverage"]["status"] == "input_error" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
