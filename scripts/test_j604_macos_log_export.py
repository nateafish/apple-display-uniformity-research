"""Synthetic NDJSON only. Run python3 -B scripts/test_j604_macos_log_export.py."""

import io
import json
import sys
import unittest
from unittest.mock import patch, mock_open

import j604_macos_log_export as tool
import j604_macos_reload_timeline as timeline


LOADER = "IOMFB_FDR_Loader"
APP = "Pro Display Calibrator"
FB = "IOMobileFramebuffer"
CA = "QuartzCore"
YES = "Parser i: set BCAL data succeeded"
NO = "Parser e: set BCAL data failed"
TICK = 918275643245
SOURCES = ["Num Sources 3 Curr[0] ->Source 0x2 keys 0x1",
           "Num Sources 3 Curr[ 1 ] ->Source 0x3 keys 0x1",
           "Num Sources 3 Curr[2] ->Source 0x4 keys 0x20"]


def sample(pc, message, *, proc=LOADER, sender=None, **extra):
    sender = sender or proc
    image = {LOADER: "synthetic-loader", APP: "synthetic-app", "kernel": "synthetic-kernel",
             "WindowServer": "synthetic-window", "RTBuddy": tool.RT_UUID, FB: tool.FB_UUID, CA: tool.CA_UUID}
    row = dict(processImagePath="/kernel" if proc == "kernel" else "/FAKE_PRIVATE/" + proc,
               senderImagePath="/FAKE_PRIVATE/" + sender, senderImageUUID=image[sender],
               processImageUUID=image[proc], processID=865432, threadID=765432,
               senderProgramCounter=pc, bootUUID="synthetic-boot", machTimestamp=TICK,
               timestamp="2037-12-19 23:44:55", eventMessage=message)
    return dict(row, **extra)


def data(*rows):
    return b"".join(json.dumps(row).encode() + b"\n" for row in rows)


def run(*rows):
    return tool.export(io.BytesIO(data(*rows)))


def cli(raw, *args):
    stdin = io.TextIOWrapper(io.BytesIO(raw))
    with patch.object(sys, "stdin", stdin), patch.object(sys, "stdout", io.StringIO()) as out, \
            patch.object(sys, "stderr", io.StringIO()) as err:
        code = tool.main(list(args))
        return code, json.loads(out.getvalue()), err.getvalue()


class ExportTest(unittest.TestCase):
    def test_live_and_history_independent(self):
        rows = [sample(0x364A4, "display: primary", sender=FB, threadID=567891),
                sample(0x38B0, "UserCal: powering down"), sample(0x38B0, SOURCES[0]),
                sample(0xD4C4, YES), sample(0x38B0, SOURCES[1]), sample(0x38B0, SOURCES[2]),
                sample(0x38B0, "UserCal: powering up"),
                sample(0x31B1C, "Framebuffer found=0 Name = primary-1", sender=FB)]
        for i, row in enumerate(rows):
            row["machTimestamp"] += i * 13
        history = data(*rows)
        for row in rows:
            del row["bootUUID"]
        code, live, err = cli(data(*rows))
        self.assertEqual((code, err, live["retained_count"]), (0, "", 8))
        self.assertEqual(live["coverage"]["missing"], {"bootUUID": 8})
        self.assertEqual(live["coverage"]["retained_without_boot"], 8)
        self.assertTrue(all(r["boot"] is None and r["dt_ticks"] is None for r in live["events"]))
        self.assertEqual([r["unverified_batch_ticks"] for r in live["events"]], list(range(0, 104, 13)))
        with patch("builtins.open", mock_open(read_data=history)) as opened:
            code, saved, err = cli(b"", "FAKE_PRIVATE.ndjson")
        opened.assert_called_once_with("FAKE_PRIVATE.ndjson", "rb")
        self.assertEqual((code, err, saved["retained_count"]), (0, "", 8))
        self.assertEqual(saved["coverage"]["missing"], {})
        self.assertEqual(saved["coverage"]["retained_without_boot"], 0)
        items = saved["events"]
        self.assertEqual([r["dt_ticks"] for r in items], list(range(0, 104, 13)))
        self.assertEqual([r["event"] for r in items],
                         ["primary", "loader_before_down", "loader_source", "loader_bcal",
                          "loader_source", "loader_source", "loader_before_up", "secondary_missing"])
        self.assertEqual((items[0]["process"], items[0]["sender"]), ("loader", "framebuffer"))
        self.assertEqual(items[0]["pid"], items[1]["pid"])
        self.assertNotEqual(items[0]["thread"], items[1]["thread"])
        self.assertNotEqual(items[0]["process_image"], items[0]["sender_image"])
        self.assertEqual(items[1]["process_image"], items[1]["sender_image"])

    def test_sources_and_results_are_separate(self):
        rows = [sample(0x38B0, SOURCES[0]), sample(0xD4C4, YES), sample(0x38B0, SOURCES[1]),
                sample(0xD4C4, NO), sample(0x38B0, SOURCES[2]), sample(0xD4C4, "set BCAL data succeeded"),
                sample(0xD4C4, YES + " and failed"), sample(0x38B0, SOURCES[0] + SOURCES[1]),
                sample(0x38B0, "Num Sources 3 Curr[2] ->Source 0x4 keys 0xfeedf00d")]
        items = run(*rows)["events"]
        self.assertEqual([(r["total"], r["index"], r["source"], r["keys"])
                          for r in items if "source" in r], [(3, 0, 2, 1), (3, 1, 3, 1), (3, 2, 4, 32)])
        results = [r for r in items if r["event"] == "loader_bcal"]
        self.assertEqual([r["result"] for r in results], ["succeeded", "failed", "succeeded", "unknown"])
        self.assertTrue(all("source" not in r for r in results))
        self.assertEqual([r["event"] for r in items[-2:]], ["loader_source_other"] * 2)
        self.assertNotIn("factory", json.dumps(items))

    def test_windowserver_and_sender_mismatches(self):
        fw = sample(0x3DBC, YES, proc="WindowServer", sender=FB)
        loader = sample(0xD4C4, YES)
        result = run(fw, dict(fw, senderProgramCounter=0xD4C4),
                     dict(loader, processImagePath="/WindowServer"), dict(loader, senderImageUUID="wrong"),
                     dict(loader, senderImagePath="/other"), dict(fw, senderImageUUID="wrong"),
                     dict(loader, senderProgramCounter=0x3DBC), sample(0x364A4, "display: primary"),
                     dict(loader, processImagePath="/other"))
        self.assertEqual(result["retained_count"], 1)
        self.assertEqual(result["events"][0]["event"], "framework_bcal")
        self.assertEqual(result["coverage"]["excluded"]["sender_conflict"], 1)

    def test_dcp_and_external(self):
        exit_row = sample(0x35234, "[DCP:UserCal.cpp:244] set_usercalibration_state:trigger_user_cal_loader",
                          proc="kernel", sender="RTBuddy", processID=0, senderImagePath=None)
        out = run(exit_row, dict(exit_row, eventMessage="[DCP0:UserCal.cpp:263] trigger_user_cal_loader"),
                  dict(exit_row, eventMessage="[DCP:ipeDCP_H16GSC.cpp:11109] UserCal: calling get_aft_gain"),
                  dict(exit_row, eventMessage="[DCP:DisplayDataBlockParser.cpp:1306] " + YES),
                  dict(exit_row, eventMessage="[DCPEXT:UserCal.cpp:244] trigger_user_cal_loader"),
                  dict(exit_row, eventMessage="[DCP:Other.cpp:244] trigger_user_cal_loader"),
                  dict(exit_row, senderImageUUID="wrong"), dict(exit_row, senderProgramCounter=1))
        self.assertEqual([r["event"] for r in out["events"]],
                         ["exit_before_d103", "reset_before_d103", "gain_object", "dcp_bcal_succeeded"])
        self.assertEqual(out["events"][1]["site_line"], 263)
        self.assertEqual(out["events"][1]["prefix"], "DCP0")

    def test_app_markers(self):
        cmd = "Display Command 42: succeeded "
        sites = [(0x37DA8, "Setting up display for calibration..."), (0x37448, cmd),
                 (0x36318, "Warm up display for calibration..."), (0x36434, cmd),
                 (0x364EC, "Set to pattern 234 succeeded"), (0x36FA8, "Calibration completed in 1.1 minutes"),
                 (0x37E8C, "Warm up failed"), (0x35C5C, "App calibration commit failed for display 0x123abc"),
                 (0x35CF4, "App calibration commit succeeded for display <private>"),
                 (0x38218, "Apply Table 42: succeeded"), (0x38884, cmd), (0x38910, cmd),
                 (0x36CE0, cmd), (0x99999, cmd), (0x37448, "Warm up failed")]
        events = run(*(sample(pc, msg, proc=APP) for pc, msg in sites))["events"]
        self.assertEqual([r["event"] for r in events],
                         ["setup_notice", "begin_result", "warm_notice", "warm_mode", "warm_pattern",
                          "elapsed", "warm_result", "commit_precheck", "commit_result", "commit_caller",
                          "post_commit_mode", "end_caller", "begin_result"])
        self.assertEqual(events[-1]["site_profile"], "arm64e.x1")
        self.assertNotIn("result", events[4])
        self.assertEqual(events[6]["result"], "failed")

    def test_ordinary_controls(self):
        rows = [sample(0xC6C, "success ADCL: FAKE_PRIVATE"), sample(0x22A00, "set PRC table config succeeded"),
                sample(0x22AF4, "set PRC LUTs succeeded"), sample(0xC6C, "EAN read failed: 0x0"),
                sample(0x2A45C, "IOMobileFramebufferSetPreset", proc="WindowServer", sender=FB)]
        self.assertEqual([r["event"] for r in run(*rows)["events"]],
                         ["loader_adcl_succeeded", "loader_prc_config_succeeded", "loader_prc_luts_succeeded",
                          "loader_ean_read_failed", "preset_call"])

    def test_missing_and_invalid_fields(self):
        row = sample(0xD4C4, YES)
        result = run(dict(row, processID=None, threadID=False, machTimestamp=None, senderImagePath=None,
                          bootUUID="00000000-0000-0000-0000-000000000000"),
                     dict(row, processImageUUID=None), dict(row, senderImageUUID=None),
                     dict(row, senderProgramCounter=True), dict(row, processImagePath=None),
                     dict(row, eventMessage=None))
        self.assertEqual(result["retained_count"], 2)
        self.assertEqual(result["coverage"]["excluded"]["incomplete"], 4)
        self.assertEqual(result["coverage"]["retained_without_boot"], 1)
        self.assertEqual(result["coverage"]["retained_without_tick"], 1)
        first, second = result["events"]
        self.assertEqual((first["boot"], first["pid"], first["thread"], first["dt_ticks"]), (None,) * 4)
        self.assertEqual(set(first["invalid"]), {"bootUUID", "threadID"})
        self.assertEqual(set(first["missing"]), {"processID", "machTimestamp", "senderImagePath"})
        self.assertEqual(second["result"], "unknown")
        self.assertIn("eventMessage", second["missing"])

    def test_order_ties_boot_and_duplicates(self):
        row = sample(0xD4C4, YES)
        result = run(row, dict(row, machTimestamp=TICK - 7), row, dict(row, bootUUID="new-boot"),
                     dict(row, processID=174851, machTimestamp=TICK + 7))
        events = result["events"]
        self.assertEqual([r["dt_ticks"] for r in events], [0, -7, 0, 0, 7])
        self.assertTrue(events[1]["decreasing_tick"] and events[2]["repeated_tick"])
        self.assertNotEqual(events[0]["boot"], events[3]["boot"])
        self.assertNotEqual(events[0]["pid"], events[4]["pid"])
        self.assertEqual([r["line"] for r in events], [1, 2, 3, 4, 5])

    def test_input_conditions_and_privacy(self):
        for raw, status in [(b"", "empty"), (b"\n", "blank_only"), (b"{\n", "invalid_only"),
                            (data({"processImagePath": "/FAKE_PRIVATE"}), "no_match")]:
            code, result, err = cli(raw)
            self.assertEqual((code, result["retained_count"], err, result["coverage"]["status"]),
                             (0, 0, "", status))
        raw = (b'not json FAKE_PRIVATE\n\xff\n{"x":1,"x":2}\n["FAKE_PRIVATE"]\n\n' +
               data(sample(0xD4C4, YES, formatString="FAKE_PRIVATE"), sample(0x38B0, "FAKE_PRIVATE"),
                    sample(0xC6C, "success ADCL: FAKE_PRIVATE"), sample(0x364A4, "FAKE_PRIVATE: primary", sender=FB),
                    sample(0x38B0, "Num Sources 3 Curr[2] ->Source 0x4 keys 0xfeedf00d"),
                    sample(0xD4C4, YES, processImagePath="/FAKE_PRIVATE/other")))
        code, result, err = cli(raw)
        self.assertEqual((code, err, result["retained_count"]), (0, "", 4))
        self.assertTrue(result["coverage"]["input_damaged"])
        excl = result["coverage"]["excluded"]
        self.assertEqual([excl[k] for k in ("malformed", "blank", "non_object", "other_process", "unmatched")],
                         [3, 1, 1, 1, 1])
        self.assertEqual(sum(excl.values()) + result["retained_count"], result["coverage"]["input_lines"])
        for word in ("FAKE_PRIVATE", "synthetic-", YES, str(TICK), "865432", "765432", "2037-12-19",
                     "feedf00d", tool.FB_UUID, "formatString", "eventMessage", "/"):
            self.assertNotIn(word, json.dumps(result))
        with patch("builtins.open", side_effect=OSError("FAKE_PRIVATE")):
            code, failure, err = cli(b"", "FAKE_PRIVATE")
            self.assertEqual((code, failure["coverage"]["status"], err), (2, "input_error", ""))
            self.assertNotIn("FAKE_PRIVATE", json.dumps(failure))

    def test_read_interrupted(self):
        def interrupted():
            yield data(sample(0xD4C4, NO))
            raise OSError("FAKE_PRIVATE")

        result = tool.export(interrupted())
        self.assertEqual(result["retained_count"], 1)
        self.assertEqual(result["coverage"]["status"], "input_error")
        self.assertTrue(result["coverage"]["input_damaged"])
        self.assertNotIn("FAKE_PRIVATE", json.dumps(result))

    def test_backlight_and_reload_timeline(self):
        ms = 24_000  # 24 MHz ticks per ms

        def dcp(offset_ms, msg):
            return sample(0x35234, msg, proc="kernel", sender="RTBuddy",
                          processID=0, senderImagePath=None, machTimestamp=TICK + offset_ms * ms)

        def ldr(offset_ms, pc, msg, *, sender=None, tid=765432):
            return sample(pc, msg, sender=sender, threadID=tid, machTimestamp=TICK + offset_ms * ms)

        def ws(offset_ms, pc, msg):
            return sample(pc, msg, proc="WindowServer", sender=CA,
                          processID=123, threadID=456, machTimestamp=TICK + offset_ms * ms)

        # Case 1: Complete UserCal exit reload (:244), block 47 succeeds AFTER quiesce + disable.
        rows_after = [
            dcp(0, "[DCP:UserCal.cpp:244] set_usercalibration_state:trigger_user_cal_loader"),
            ldr(20, 0x364A4, "display: primary", sender=FB, tid=111),
            ldr(25, 0x38B0, "UserCal: powering down"),
            ws(28, 0x3F00B8, "Display 1 set power state 0"),
            dcp(30, "[DCP:nifiedPipeline.cpp:5280] hard_power_state 1 fTimingsUpdatePowerState 1 fControllerPowerState 1 fSoftPowerState 0  newCtrlrState 0"),
            dcp(32, "[DCP:ipeDCP_H16GSC.cpp:13046] set_run_mode_safe: no need to defer: 1 -> 0"),
            dcp(42, "[DCP:ck_PCC2DBlm_v5.cpp:4969] Quiescing callback"),
            dcp(60, "[DCP:nifiedPipeline.cpp:2556] set_device_enabled_gated: current state: 1, requested state: 0"),
            ldr(65, 0x38B0, SOURCES[0]),
            ldr(70, 0xD4C4, YES),
            ldr(80, 0x38B0, SOURCES[1]),
            ldr(90, 0x38B0, SOURCES[2]),
            ldr(100, 0x38B0, "UserCal: powering up"),
            dcp(120, "[DCP:nifiedPipeline.cpp:2556] set_device_enabled_gated: current state: 0, requested state: 1"),
            dcp(300, "[DCP:MxHal_v1.cpp:249] IOMFB: load BLM M3 IMem : size 0x8550"),
            dcp(320, "[DCP:ipeDCP_H16GSC.cpp:21228] handle_stage1_enable blm_en 1 ltm_en 0"),
            ws(330, 0x3BC414, "IOMFBDisplay::complete_display_state_transition display_id=1, current_state=on"),
        ]
        rep_after = run(*rows_after)
        self.assertEqual(rep_after["retained_count"], len(rows_after))
        summary_after = timeline.analyze_report(rep_after, timeline.DEFAULT_MS_PER_TICK)
        self.assertEqual(summary_after["usercal_reload_rounds"], 1)
        r1 = summary_after["rounds"][0]
        self.assertTrue(r1["complete_usercal_reload"])
        self.assertEqual(r1["trigger_kind"], "exit_244")
        self.assertEqual(r1["source2_bcal_result"], "succeeded")
        self.assertEqual(r1["bcal_vs_backlight_stop"], "after_quiesce_and_disable")
        self.assertEqual(r1["deltas_ms"]["quiesce_to_source2_bcal"], 28.0)
        self.assertEqual(r1["deltas_ms"]["disable_to_source2_bcal"], 10.0)

        # Case 2: Block 47 arrives AFTER quiesce but BEFORE disable, and fails (active rejection race).
        rows_race = [
            dcp(0, "[DCP:UserCal.cpp:244] set_usercalibration_state:trigger_user_cal_loader"),
            ldr(25, 0x38B0, "UserCal: powering down"),
            dcp(40, "[DCP:ck_PCC2DBlm_v5.cpp:4969] Quiescing callback"),
            ldr(45, 0x38B0, SOURCES[0]),
            ldr(50, 0xD4C4, NO),
            dcp(60, "[DCP:nifiedPipeline.cpp:2556] set_device_enabled_gated: current state: 1, requested state: 0"),
            ldr(80, 0x38B0, SOURCES[1]),
            ldr(90, 0x38B0, SOURCES[2]),
            ldr(100, 0x38B0, "UserCal: powering up"),
        ]
        summary_race = timeline.analyze_report(run(*rows_race), timeline.DEFAULT_MS_PER_TICK)
        r2 = summary_race["rounds"][0]
        self.assertTrue(r2["complete_usercal_reload"])
        self.assertEqual(r2["source2_bcal_result"], "failed")
        self.assertEqual(r2["bcal_vs_backlight_stop"], "after_quiesce_before_disable")
        self.assertEqual(r2["deltas_ms"]["disable_to_source2_bcal"], -10.0)


if __name__ == "__main__":
    unittest.main()
