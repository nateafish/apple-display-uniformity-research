"""手动开始一轮。实时流和原时段回查各自经标准输入交给脱敏导出器。"""

import json
import math
import os
from datetime import datetime
from pathlib import Path
import select
import signal
import subprocess as sp
import sys
import time


EXPORT = Path(__file__).resolve().with_name("j604_macos_log_export.py")
LOG = ("/usr/bin/log",)
LIMIT = 600
MARKERS = {
    "Pro Display Calibrator": ("Display Command", "Setting up display for calibration",
        "Warm up", "Set to pattern", "App calibration commit", "Apply Table",
        "Calibration completed in"),
    "IOMFB_FDR_Loader": (": primary", "name = primary-1", "UserCal: powering", "Num Sources",
        "set BCAL data", "success ADCL:", "set PRC", "fetching signed bundle from fdr", "EAN read failed"),
    "WindowServer": ("IOMobileFramebufferSetPreset", "set BCAL data", "UserCalibration_ReadEAN failed",
        "UserCalibration_WriteEAN EANSize write failed",
        "IOMFBDisplay::complete_display_state_transition",
        "IOMFBDisplay::set_display_state", "Display 1 set power state"),
    "kernel": ("UserCal.cpp", "UserCal:", "trigger_user_cal_loader", "set BCAL data",
        "reloading ADCl FDR data", "ADCL already set", "ADCL blob parsing",
        "Quiescing callback", "set_device_enabled_gated", "hard_power_state",
        "set_run_mode_safe", "Wait for one frame after alpm disable",
        "Lower vid clock to 24Mhz", "set_lts_buffer", "load BLM M3 IMem",
        "handle_stage1_enable blm_en", "power_down_M3", "while display is on",
        "blm firmware disable"),
}


def branch(process, markers):
    # 按进程匹配，不要求发送者与进程同名。结果文字被隐藏时仍保留已知的块 47 位置。
    tests = [f'eventMessage CONTAINS[c] "{s}"' for s in markers]
    for pc in {"IOMFB_FDR_Loader": (0xD4C4, 0xE208, 0xE798), "WindowServer": (0x3DBC,)}.get(process, ()):
        tests.append(f"senderImageOffset == {pc}")
    dcp = ('(eventMessage CONTAINS "[DCP:" OR eventMessage CONTAINS "[DCP0:") AND '
           if process == "kernel" else "")
    return f'(process == "{process}" AND {dcp}({" OR ".join(tests)}))'


PRED = " OR ".join(branch(p, m) for p, m in MARKERS.items())
OPTIONS = ("--style", "ndjson", "--no-backtrace", "--predicate", PRED)


class Stop(Exception):
    pass


def check_errors(stderr):
    for line in stderr.lower().splitlines():
        if any(word in line for word in (b"permission", b"not permitted", b"denied",
                                         b"not authorized", b"requires root", b"privilege")):
            raise Stop("权限不足")
        if line.strip() and not line.startswith((b"filtering the log data", b"skipping info")):
            raise Stop("日志命令报告错误或警告")


def listen():
    proc = sp.Popen([*LOG, "stream", *OPTIONS, "--level", "debug", "--timeout", "11m"],
                    stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.PIPE)
    try:
        started = time.monotonic()
        begin = None
        while True:
            try:
                _, err = proc.communicate(timeout=0.25)
            except sp.TimeoutExpired as partial:
                check_errors(partial.stderr or b"")
                if len(partial.stdout or b"") > 8 * 1024 * 1024:
                    raise Stop("实时数据超过上限")
            else:
                check_errors(err)
                raise Stop("监听提前退出")
            elapsed = time.monotonic() - started
            if elapsed >= LIMIT:
                raise Stop("已到 10 分钟上限")
            if begin is None and elapsed >= 1:
                begin = time.time()
                print("监听进程已启动，尚未确认事件可见。收尾结束后在此按一次回车。", flush=True)
            if begin is not None and select.select([sys.stdin], [], [], 0)[0]:
                if sys.stdin.readline() != "\n":
                    raise Stop("未正常结束")
                end = time.time()
                break
        proc.send_signal(signal.SIGINT)
        raw, err = proc.communicate(timeout=3)
        check_errors(err)
        if proc.returncode not in (0, -signal.SIGINT, 130):
            raise Stop("实时流异常结束")
        if not 0 < end - begin <= LIMIT or abs(end - begin - (elapsed - 1)) > 2:
            raise Stop("操作期间时钟变化")
        return raw, begin, end
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()


def publish(raw, begin, end, dest, counts):
    lines = bytearray()
    counts.update(input_rows=0, with_boot=0, exported=0)
    for line in raw.splitlines():
        if not line.strip() or line.startswith((b"Filtering the log data", b"Skipping info")):
            continue
        row = json.loads(line)
        if not isinstance(row, dict):
            raise Stop("逐行 JSON 格式异常")
        if row.get("eventType") == "lossEvent" or row.get("dropped"):
            raise Stop("日志报告丢行")
        if "finished" in row and "eventType" not in row:
            continue
        if row.get("eventType") != "logEvent":
            raise Stop("收到非预期事件")
        text = row["timestamp"]
        if text[-5:-4] in ("+", "-"):
            text = text[:-2] + ":" + text[-2:]  # 兼容较早 Python 的 +0800 格式
        stamp = datetime.fromisoformat(text)
        if stamp.tzinfo is None:
            raise Stop("事件缺少时区")
        stamp = stamp.timestamp()
        if begin <= stamp <= end:
            counts["input_rows"] += 1
            lines.extend(line + b"\n")
    if not lines:
        raise Stop("操作时段内没有收到目标消息")
    result = sp.run([sys.executable, "-B", str(EXPORT)], input=bytes(lines),
                    capture_output=True, timeout=10)
    if result.returncode or result.stderr:
        raise Stop("脱敏导出器报错")
    report = json.loads(result.stdout)
    count = report.get("retained_count") if isinstance(report, dict) else None
    if type(count) is not int or not 0 <= count <= counts["input_rows"]:
        raise Stop("导出器返回的事件数无效")
    if not count:
        raise Stop("导出器未给出可复核事件")
    events = report.get("events")
    if not isinstance(events, list) or len(events) != count:
        raise Stop("导出事件数与内容不符")
    # 缺失字段清单可以列出 bootUUID 的字段名，禁止把它的原值带到结果中。
    raw_keys = {"eventMessage", "processImagePath", "senderImagePath", "bootUUID",
                "threadID", "processID", "processImageUUID", "senderImageUUID", "machTimestamp"}
    if b"/Users/" in result.stdout or any(not isinstance(e, dict) or raw_keys.intersection(e)
                                         for e in [report, *events]):
        raise Stop("导出仍含原始字段")
    excluded = report.get("coverage", {}).get("excluded", {})
    if any(excluded.get(k) for k in ("malformed", "non_object", "blank")):
        raise Stop("导出器发现坏行")
    counts["with_boot"] = sum(bool(event.get("boot")) for event in events)
    counts["exported"] = count
    with dest.open("x", encoding="utf-8") as out:
        json.dump(report, out, ensure_ascii=False, indent=2)
        out.write("\n")


def capture(folder):
    if not EXPORT.is_file():
        raise Stop("缺少 scripts/j604_macos_log_export.py，未开始监听")
    folder.mkdir(mode=0o700)
    status = {"both_exports_written": False, "event_coverage": "unknown",
              "manual_stop": False, "live": {}, "history": {}}
    phase = "实时"
    try:
        raw, begin, end = listen()
        status["manual_stop"] = True
        status["duration_ms"] = round((end - begin) * 1000)
        publish(raw, begin, end, folder / "live.json", status["live"])
        del raw
        phase = "回查"
        print("实时已保留", status["live"]["exported"], "条。正在回查同一时段。", flush=True)
        # 以整秒查询，随后按两批共用的精确起止时间裁剪。
        time.sleep(max(0, min(1, math.ceil(end) - time.time())))
        result = sp.run([*LOG, "show", *OPTIONS, "--info", "--debug", "--no-pager",
                         "--start", f"@{math.floor(begin)}", "--end", f"@{math.ceil(end)}"],
                        capture_output=True, timeout=20)
        check_errors(result.stderr)
        if result.returncode:
            raise Stop("日志回查失败")
        publish(result.stdout, begin, end, folder / "history.json", status["history"])
        status["both_exports_written"] = True
    except (Stop, KeyboardInterrupt, sp.TimeoutExpired, OSError, ValueError, KeyError, TypeError) as exc:
        why = str(exc) if isinstance(exc, Stop) else {
            KeyboardInterrupt: "手动中断", sp.TimeoutExpired: "超时", PermissionError: "权限不足",
            json.JSONDecodeError: "JSON 存在坏行或输出异常", KeyError: "事件缺少时间",
        }.get(type(exc), "命令、时间字段、文件或 JSON 异常")
        status["stop"] = phase + "阶段" + why
        raise Stop(status["stop"]) from None
    finally:
        with (folder / "coverage.json").open("x", encoding="utf-8") as out:
            json.dump(status, out, ensure_ascii=False, indent=2)
            out.write("\n")
    print("实时与回查分别保留", status["live"]["exported"], "和", status["history"]["exported"],
          "条。两批导出完成，关键事件是否齐全须另核。")


def main():
    if len(sys.argv) != 3 or sys.argv[1] != "--start" or sys.argv[2] not in map(str, range(1, 100)):
        print("手动开始用 python3 -IB scripts/j604_macos_capture.py --start 1，每轮换一个 1 至 99 的编号。")
        return 1
    if sys.platform != "darwin" or os.geteuid() == 0 or not sys.stdin.isatty():
        print("仅供 macOS 普通账户在交互终端手动运行，未开始。")
        return 1
    try:
        capture(Path.home() / f"j604-round-{sys.argv[2]}")
    except Stop as exc:
        print("已停止。", exc, "。覆盖不可判。", sep="")
    except FileExistsError:
        print("本轮目录已存在，未覆盖，未开始。")
    except OSError:
        print("无法建立本轮目录或写入报告，已停止。")
    else:
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
