#!/usr/bin/env python3
"""Analyze a sanitized J604 macOS capture round for UserCal reload vs. backlight stop order.

Usage:
    python3 -B scripts/j604_macos_reload_timeline.py ~/j604-round-1
    python3 -B scripts/j604_macos_reload_timeline.py path/to/history.json [--json]

Read a single sanitized export, or report both exports and coverage.json in a
directory. Boot aliases, process aliases and time origins are local to a batch.
"""

import argparse
from collections import Counter, defaultdict
import ctypes
import json
from pathlib import Path
import sys


DEFAULT_MS_PER_TICK = 1000.0 / 24_000_000.0  # Apple Silicon 24 MHz mach timebase


def ms_per_tick():
    if sys.platform != "darwin":
        return DEFAULT_MS_PER_TICK
    try:
        class Timebase(ctypes.Structure):
            _fields_ = [("numer", ctypes.c_uint32), ("denom", ctypes.c_uint32)]

        info = Timebase()
        lib = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        if lib.mach_timebase_info(ctypes.byref(info)) == 0 and info.denom:
            return (info.numer / info.denom) / 1_000_000.0
    except OSError:
        pass
    return DEFAULT_MS_PER_TICK


def event_tick(ev):
    if ev.get("boot") and type(ev.get("dt_ticks")) is int:
        return ev["dt_ticks"], True
    if type(ev.get("unverified_batch_ticks")) is int:
        return ev["unverified_batch_ticks"], False
    return None, False


def label_event(ev):
    name = ev.get("event", "")
    if name == "loader_source":
        if not all(type(ev.get(k)) is int for k in ("source", "keys")):
            return "loader_source_other"
        return f"loader_source(src=0x{ev.get('source'):x},keys=0x{ev.get('keys'):x})"
    if name in ("loader_bcal", "framework_bcal"):
        return f"{name}({ev.get('result', 'unknown')})"
    if name in ("dcp_device_power", "dcp_hard_power", "dcp_run_mode", "dcp_run_mode_defer"):
        return f"{name}({ev.get('transition', 'other')})"
    if name == "dcp_blm_enable" and "ltm" in ev:
        return f"dcp_blm_enable(ltm={ev['ltm']})"
    if "result" in ev:
        return f"{name}({ev['result']})"
    return name


SOURCES = {2: (0, 1), 3: (1, 1), 4: (2, 32)}
WORK = {"loader_before_down", "loader_before_up", "loader_source", "loader_source_other", "loader_bcal"}


def sequence_issues(events):
    """Require a unique sequence before choosing any down/source/up anchor."""
    loader = [e for e in events if e.get("process") == "loader"]
    work = [e for e in loader if e["event"] in WORK]
    primary = [e for e in loader if e["event"] == "primary"]
    if not work:
        return []
    issues = []
    anchors = work + primary  # The primary marker may come from a different thread.
    if any(not event_tick(e)[1] for e in anchors):
        issues.append("加载器事件缺启动标识或单调时间")
    if any(not e.get("pid") for e in anchors) or len({(e.get("boot"), e.get("pid")) for e in anchors}) != 1:
        issues.append("加载器进程或启动批次不唯一")
    if len({e["process_image"] for e in anchors if e.get("process_image")}) > 1:
        issues.append("加载器映像不同")
    if any(not e.get("thread") for e in work) or len({e.get("thread") for e in work}) != 1:
        issues.append("处理线程缺失或不一致")
    if any(e.get("sender") not in (None, "loader") for e in work):
        issues.append("加载器事件发送者冲突")
    names = Counter(e["event"] for e in anchors)
    if any(names[k] > 1 for k in ("primary", "loader_before_down", "loader_before_up")):
        issues.append("多个周期或重复的主屏、关屏、开屏标记")
    if any(e["event"] == "secondary_lookup" for e in loader):
        issues.append("另有副屏查找，来源归属不清")
    sources = [e for e in work if e["event"] == "loader_source"]
    if names["loader_source_other"] or any(
            type(e.get("source")) is not int or e["source"] not in SOURCES
            or e.get("keys") != SOURCES[e["source"]][1] or e.get("total", 3) != 3
            or e.get("index", SOURCES[e["source"]][0]) != SOURCES[e["source"]][0]
            for e in sources):
        issues.append("来源字段不符合本轮顺序")
    elif len({e["source"] for e in sources}) != len(sources):
        issues.append("同一来源重复出现")
    if not issues:
        positions = {"primary": 0, "loader_before_down": 1, "loader_before_up": 5}
        ordered = sorted(anchors, key=lambda e: e["dt_ticks"])
        steps = [e["source"] if e["event"] == "loader_source" else positions[e["event"]]
                 for e in ordered if e["event"] != "loader_bcal"]
        if steps != sorted(steps) or len({e["dt_ticks"] for e in anchors}) != len(anchors):
            issues.append("加载器锚点乱序或同刻，无法确定先后")
    return issues


def analyze_report(report, scale=DEFAULT_MS_PER_TICK, *, gaps=()):
    events = report.get("events") or []
    issues = list(gaps) + sequence_issues(events)
    if issues:
        # Even a well-formed subsequence cannot resolve duplicate/missing delimiters.
        return dict(retained_count=len(events), usercal_reload_rounds=0, rounds=[],
                    uncertain=issues)
    by_boot = defaultdict(list)
    for ev in events:
        tick, verified = event_tick(ev)
        if tick is None or not verified:
            continue
        by_boot[(ev.get("boot"), verified)].append((tick, ev))

    rounds = []
    for (boot, verified_boot), items in by_boot.items():
        items.sort(key=lambda pair: (pair[0], pair[1].get("line", 0)))
        loader_by_pid = defaultdict(list)
        for tick, ev in items:
            if ev.get("process") == "loader":
                loader_by_pid[ev.get("pid")].append((tick, ev))

        for pid, l_items in loader_by_pid.items():
            downs = [(t, e) for t, e in l_items if e.get("event") == "loader_before_down"]
            ups = [(t, e) for t, e in l_items if e.get("event") == "loader_before_up"]
            if not downs and not ups:
                continue

            # sequence_issues has ruled out duplicate anchors and mixed workers.
            down_t = downs[0][0] if downs else None
            up_t = ups[0][0] if ups else None
            worker = (downs or ups)[0][1]["thread"]
            worker_items = [(t, e) for t, e in l_items if e.get("thread") == worker]
            sources = {e["source"]: t for t, e in worker_items if e["event"] == "loader_source"}
            src2, src3, src4 = (sources.get(i) for i in SOURCES)

            complete = bool(
                downs and ups and len(sources) == 3 and down_t < src2 < src3 < src4 < up_t
            )

            # Source-2 block 47 receipts strictly between Source 2 and Source 3 on the same thread.
            receipts = [(t, e) for t, e in worker_items if e.get("event") == "loader_bcal"]
            bounded = src2 is not None and src3 is not None
            bcal_between = [(t, e) for t, e in receipts if bounded and src2 < t < src3]

            if len(bcal_between) == 1:
                bcal_t, bcal_ev = bcal_between[0]
                bcal_result = bcal_ev.get("result", "unknown")
            else:
                bcal_t = None
                bcal_result = "ambiguous" if bcal_between or (receipts and not bounded) else "missing"

            anchor = down_t if down_t is not None else up_t
            win_start = anchor - int(10_000 / scale)
            win_end = (up_t if up_t is not None else anchor) + int(3_000 / scale)

            # Trigger check (UserCal.cpp:244 vs :263) before loader_before_down.
            exits = [(t, e) for t, e in items
                     if e.get("event") == "exit_before_d103" and win_start <= t <= anchor]
            resets = [(t, e) for t, e in items
                      if e.get("event") == "reset_before_d103" and win_start <= t <= anchor]
            if down_t is None:
                trigger_kind = "missing"
            elif len(exits) + len(resets) > 1 or any(t == down_t for t, _ in exits + resets):
                trigger_kind = "ambiguous"
            elif exits:
                trigger_kind = "exit_244"
            elif resets:
                trigger_kind = "reset_263"
            else:
                trigger_kind = "missing"

            # Backlight stop / re-enable events around the reload window.
            blm_start = anchor - int(500 / scale)
            window_items = [(t, e) for t, e in items if blm_start <= t <= win_end]

            def matching(name, start, transition=None):
                return [(t, e) for t, e in window_items if start is not None and t >= start
                        and e["event"] == name and (not transition or e.get("transition") == transition)]

            callbacks = matching("dcp_blm_quiesce", down_t)
            disables = matching("dcp_device_power", down_t, "disable")
            enables = matching("dcp_device_power", up_t, "enable")
            lights = matching("dcp_blm_enable", up_t)
            multiple_stops = any(len(group) > 1 for group in (callbacks, disables, enables))
            quiesce = callbacks[0] if callbacks and not multiple_stops else None
            disable = disables[0] if disables and not multiple_stops else None
            enable = enables[0] if enables and not multiple_stops else None
            blm_en = lights[0] if lights and not multiple_stops else None
            dcp_bcal = [
                (t, e) for t, e in window_items
                if e.get("event") in ("dcp_bcal_succeeded", "dcp_bcal_failed")
            ]

            def delta_ms(t_a, t_b):
                if t_a is None or t_b is None:
                    return None
                return round((t_b - t_a) * scale, 3)

            if bcal_result == "ambiguous" or multiple_stops:
                order_verdict = "indeterminate_ambiguous"
            elif bcal_t is None:
                order_verdict = "indeterminate_no_bcal"
            elif any(pair and pair[0] == bcal_t for pair in (quiesce, disable)):
                order_verdict = "tied_tick"
            elif quiesce and disable:
                q_t, d_t = quiesce[0], disable[0]
                if bcal_t > q_t and bcal_t > d_t:
                    order_verdict = "after_quiesce_and_disable"
                elif bcal_t > q_t and bcal_t < d_t:
                    order_verdict = "after_quiesce_before_disable"
                elif bcal_t < q_t:
                    order_verdict = "before_quiesce"
                else:
                    order_verdict = "tied_tick"
            elif disable and not quiesce:
                order_verdict = "after_disable_no_quiesce" if bcal_t > disable[0] else "before_disable_no_quiesce"
            elif quiesce and not disable:
                order_verdict = "after_quiesce_no_disable" if bcal_t > quiesce[0] else "before_quiesce_no_disable"
            else:
                order_verdict = "indeterminate_no_dcp_stop"

            timeline = []
            for t, e in items if down_t is not None else []:
                if (e.get("event") in ("exit_before_d103", "reset_before_d103", "preset_exit", "exit_detail")
                        and win_start <= t <= win_end) or (blm_start <= t <= win_end):
                    timeline.append(dict(
                        ms_from_down=round((t - anchor) * scale, 3),
                        process=e.get("process"),
                        sender=e.get("sender"),
                        thread=e.get("thread"),
                        label=label_event(e),
                    ))

            rounds.append(dict(
                boot=boot,
                verified_boot=verified_boot,
                loader_pid=pid,
                loader_worker_thread=worker,
                complete_usercal_reload=complete,
                trigger_kind=trigger_kind,
                source2_bcal_result=bcal_result,
                bcal_vs_backlight_stop=order_verdict,
                deltas_ms=dict(
                    down_to_quiesce=delta_ms(down_t, quiesce[0] if quiesce else None),
                    down_to_disable=delta_ms(down_t, disable[0] if disable else None),
                    down_to_source2_bcal=delta_ms(down_t, bcal_t),
                    quiesce_to_source2_bcal=delta_ms(quiesce[0] if quiesce else None, bcal_t),
                    disable_to_source2_bcal=delta_ms(disable[0] if disable else None, bcal_t),
                    source2_bcal_to_up=delta_ms(bcal_t, up_t),
                    up_to_enable=delta_ms(up_t, enable[0] if enable else None),
                    up_to_blm_en=delta_ms(up_t, blm_en[0] if blm_en else None),
                ),
                dcp_bcal_events=[label_event(e) for _, e in dcp_bcal],
                timeline=timeline,
            ))

    return dict(
        retained_count=report.get("retained_count", 0),
        usercal_reload_rounds=len(rounds),
        rounds=rounds,
    )


def format_report(summary, source_path):
    lines = [
        f"Source: {source_path}",
        f"Retained events: {summary['retained_count']}",
        f"UserCal reload rounds detected: {summary['usercal_reload_rounds']}",
    ]
    if summary.get("uncertain"):
        lines.append("不确定，未配对。" + "、".join(summary["uncertain"]))
        return "\n".join(lines)
    if not summary["rounds"]:
        lines.append("No IOMFB_FDR_Loader UserCal powering down/up round found in this export.")
        return "\n".join(lines)

    for idx, rnd in enumerate(summary["rounds"], 1):
        boot_note = rnd["boot"] if rnd["verified_boot"] else "UNVERIFIED (live stream without bootUUID)"
        lines.extend([
            "",
            f"=== Round {idx} (boot={boot_note}, loader_pid={rnd['loader_pid']}, thread={rnd['loader_worker_thread']}) ===",
            f"  Complete UserCal reload (down -> src2 -> src3 -> src4 -> up): {rnd['complete_usercal_reload']}",
            f"  DCP trigger before down: {rnd['trigger_kind']}",
            f"  Source 2 Block 47 (0xD4C4) result: {rnd['source2_bcal_result']}",
            f"  Block 47 vs Backlight stop order: {rnd['bcal_vs_backlight_stop']}",
        ])
        d = rnd["deltas_ms"]
        lines.append(
            f"  Deltas (ms): down->quiesce={d['down_to_quiesce']}, "
            f"down->disable={d['down_to_disable']}, "
            f"down->bcal47={d['down_to_source2_bcal']}, "
            f"quiesce->bcal47={d['quiesce_to_source2_bcal']}, "
            f"disable->bcal47={d['disable_to_source2_bcal']}, "
            f"bcal47->up={d['source2_bcal_to_up']}, "
            f"up->blm_en={d['up_to_blm_en']}"
        )
        lines.append("  Timeline (ms relative to UserCal: powering down):")
        for row in rnd["timeline"]:
            lines.append(
                f"    {row['ms_from_down']:+10.3f} ms  {row['process'] or '-':<12} {row['thread'] or '-':<4} {row['label']}"
            )
    return "\n".join(lines)


def resolve_input(path_str):
    p = Path(path_str).expanduser()
    if not (p.is_dir() or p.is_file()):
        raise FileNotFoundError
    return p


def read_object(path):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError
        return obj

    try:
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    except FileNotFoundError:
        return "missing", {}
    except (ValueError, OSError, RecursionError):
        return "invalid", {}
    return ("read", value) if isinstance(value, dict) else ("invalid", {})


def observations(events):
    # Inventory is independent of time, boot, Begin and the existence of a power pair.
    loader, other = Counter(), Counter()
    for e in events:
        target = loader if e.get("process") == "loader" else other
        target[label_event(e)] += 1
    missing = []
    for title, markers in (
            ("Begin 成功", ("begin_result(succeeded)",)),
            ("预热模式成功或图案", ("warm_mode(succeeded)", "warm_pattern")),
            ("预热失败", ("warm_result(failed)",)), ("内屏退出请求前标记", ("exit_before_d103",)),
            ("主屏标记", ("primary",)), ("关屏请求", ("loader_before_down",)),
            ("来源 2", ("loader_source(src=0x2,keys=0x1)",)),
            ("加载器块 47 结果", ("loader_bcal(succeeded)", "loader_bcal(failed)")),
            ("来源 3", ("loader_source(src=0x3,keys=0x1)",)),
            ("来源 4", ("loader_source(src=0x4,keys=0x20)",)),
            ("开屏请求", ("loader_before_up",)), ("背光静止回调", ("dcp_blm_quiesce",)),
            ("停用", ("dcp_device_power(disable)",)),
            ("背光启用", ("dcp_blm_enable", "dcp_blm_enable(ltm=0)", "dcp_blm_enable(ltm=1)"))):
        if not any(k in loader or k in other for k in markers):
            missing.append(title)
    return dict(loader_actions=dict(loader), other_events=dict(other), missing_evidence=missing,
                without_boot=sum(not e.get("boot") for e in events),
                without_tick=sum(event_tick(e)[0] is None for e in events),
                interruption_attribution="not_established")


def analyze_batch(path, scale, capture=None):
    state, report = read_object(path)
    if state != "read" or not isinstance(report.get("events"), list):
        return dict(status="missing" if state == "missing" else "invalid")
    events = [e for e in report["events"] if isinstance(e, dict)
              and isinstance(e.get("event"), str) and e["event"].isidentifier()
              and all(e.get(k) is None or isinstance(e[k], str)
                      for k in ("process", "sender", "pid", "boot", "thread", "process_image"))
              and type(e.get("line", 0)) is int]
    info = observations(events)
    gaps = []
    if len(events) != len(report["events"]) or report.get("retained_count", len(events)) != len(events):
        gaps.append("事件损坏或条数不符")
    metadata = report.get("coverage", {})
    if not isinstance(metadata, dict) or not isinstance(metadata.get("excluded", {}), dict):
        gaps.append("批内覆盖记录损坏")
    else:
        excluded = metadata.get("excluded", {})
        if (metadata.get("input_damaged") or metadata.get("status") in ("input_error", "invalid_only")
                or any(excluded.get(k) for k in ("malformed", "non_object", "incomplete", "sender_conflict"))):
            gaps.append("输入损坏、漏行或有无法辨认的事件")
    if capture:
        phase = "实时" if path.stem == "live" else "回查"
        counts = capture.get(path.stem, {})
        if str(capture.get("stop", "")).startswith(phase) or capture.get("manual_stop") is False:
            gaps.append("采集未正常结束")
        if not isinstance(counts, dict) or any(
                k in counts and counts[k] != n for k, n in (
                    ("exported", len(events)), ("with_boot", len(events) - info["without_boot"]),
                    ("input_rows", metadata.get("input_lines") if isinstance(metadata, dict) else None))
                if n is not None):
            gaps.append("采集条数与导出不符")
    normalized = dict(events=events, retained_count=len(events))
    summary = analyze_report(normalized, scale, gaps=gaps)
    state = "partial" if gaps or info["without_boot"] or info["without_tick"] else "ok" if events else "empty"
    return dict(status=state, **info, **summary)


def analyze_directory(directory, scale):
    state, coverage = read_object(directory / "coverage.json")
    if state == "read" and (coverage.get("stop") or coverage.get("both_exports_written") is False):
        state = "stopped"
    return dict(coverage_status=state, cross_batch_join=False,
                batches={name: analyze_batch(directory / (name + ".json"), scale, coverage)
                         for name in ("live", "history")})


def format_directory(result):
    states = {"missing": "文件缺失", "invalid": "文件损坏或不可读", "empty": "无保留事件",
              "partial": "有缺口", "ok": "已读", "read": "已读", "stopped": "采集曾中止"}
    lines = ["实时和回查独立判读，不相加、不跨批配对。采集情况文件" + states[result["coverage_status"]] + "。"]
    for key, name in (("live", "实时"), ("history", "回查")):
        batch = result["batches"][key]
        lines.append(f"\n【{name} {key}.json】{states[batch['status']]}")
        if batch["status"] in ("missing", "invalid"):
            lines.append("本批不可判。")
            continue
        lines.append(f"保留 {batch['retained_count']} 条，缺启动标识 {batch['without_boot']} 条，"
                     f"缺时间 {batch['without_tick']} 条。")
        for title, field in (("加载器独立记录", "loader_actions"), ("其他记录", "other_events")):
            counts = "、".join(f"{label} ×{n}" for label, n in batch[field].items())
            lines.append(f"{title}  {counts or '本批未捕获'}")
        if batch["missing_evidence"]:
            lines.append("缺少 " + "、".join(batch["missing_evidence"]))
        if batch.get("uncertain"):
            lines.append("不确定，未配对。" + "、".join(batch["uncertain"]))
        elif batch["rounds"]:
            lines.extend(format_report(batch, key + ".json").splitlines()[3:])
        else:
            lines.append("未捕获可配对的 UserCal 关开屏请求。")
        lines.append("无法归因于中断，需另核实同屏同轮与退出动作。")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="Round directory (e.g. ~/j604-round-1) or exported JSON file")
    parser.add_argument("--json", action="store_true", help="Output structured JSON instead of text")
    args = parser.parse_args(argv)

    try:
        source = resolve_input(args.path)
    except OSError:
        print("未找到输入文件或目录。", file=sys.stderr)
        return 1
    if source.is_dir():
        summary = analyze_directory(source, ms_per_tick())
        print(json.dumps(summary, ensure_ascii=False, indent=2) if args.json else format_directory(summary))
        return int(all(v["status"] in ("invalid", "missing") for v in summary["batches"].values()))
    else:
        batch = analyze_batch(source, ms_per_tick())
        if batch["status"] in ("invalid", "missing"):
            print("无法读取脱敏批次。", file=sys.stderr)
            return 1
        summary = {k: batch[k] for k in ("retained_count", "usercal_reload_rounds", "rounds", "uncertain")
                   if k in batch}
        print(json.dumps(summary, ensure_ascii=False, indent=2) if args.json else format_report(summary, source))
    return 0


if __name__ == "__main__":
    sys.exit(main())
