#!/usr/bin/env python3
"""Passive evaluator for a predeclared J604 PZA round trip. No device access."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

GEOMETRY = {
    "screen_points": [1512, 982], "scale": 2, "color_space": "sRGB",
    "background": 0.12, "bright_patch": 0.86,
    "near_notch": {"window": [270, 40, 972, 406], "left": [486, 55, 216, 218],
                   "right": [810, 55, 216, 218]},
    "lower_outer": {"window": [54, 652, 1404, 300], "left": [108, 764, 216, 163],
                    "right": [1188, 764, 216, 163]},
}
REGIONS = {"near_notch": ([2, 9], [2, 9]), "lower_outer": ([28, 33], [16, 23])}
STIMULI = tuple(f"{region}.{side}" for region in REGIONS for side in ("left", "right"))
PHASES = ("original", "off", "restore")
METRICS = ("peak_current_ma", "pwm_pct")
# Row-major 2016 zones, two valid 32-bit little-endian words per zone; padding excluded.
ZERO_SHA = hashlib.sha256(bytes(4032 * 4)).hexdigest()
HARDWARE = {"hardware_active_readback", "hardware_latched_trace"}
SETTING_KEYS = ("display_mode", "refresh_hz", "brightness_nits", "hdr", "true_tone",
                "night_shift", "auto_brightness", "power_source", "overlay_order",
                "overlay_id", "color_profile")
HASH_KEYS = ("original_pza_sha256", "s1s2_sha256", "statistics_input_sha256",
             "statistics_parameters_sha256")


def digest(value):
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                     allow_nan=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def zone_keys(region, side):
    rows, mirrors = REGIONS[region]
    return [f"{r},{27-m if side == 'left' else 28+m}"
            for r in range(rows[0], rows[1] + 1)
            for m in range(mirrors[0], mirrors[1] + 1)]


ALL_ZONES = set(k for r in REGIONS for s in ("left", "right") for k in zone_keys(r, s))


class Incomplete(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise Incomplete(message)


def number(value, label, minimum=None, maximum=None):
    require(type(value) in (int, float) and math.isfinite(value), f"{label}: finite number required")
    require(minimum is None or value >= minimum, f"{label}: below minimum")
    require(maximum is None or value <= maximum, f"{label}: above maximum")
    return float(value)


def text(value, label):
    require(isinstance(value, str) and bool(value.strip()), f"{label}: nonempty text required")
    return value


def sha(value, label):
    require(isinstance(value, str) and len(value) == 64 and
            all(c in "0123456789abcdef" for c in value), f"{label}: lowercase SHA-256 required")
    return value


def evidence(e, label, kinds, start, end, ids):
    require(isinstance(e, dict), f"{label}: evidence missing")
    require(e.get("kind") in kinds, f"{label}: independent evidence kind required")
    text(e.get("source"), f"{label}.source")
    attachment = e.get("attachment")
    require(isinstance(attachment, dict), f"{label}: measurement attachment reference required")
    text(attachment.get("path"), f"{label}.attachment.path")
    sha(attachment.get("sha256"), f"{label}.attachment.sha256")
    text(attachment.get("locator"), f"{label}.attachment.locator")
    record = text(e.get("record_id"), f"{label}.record_id")
    require(record not in ids, f"{label}: evidence record reused")
    ids.add(record)
    observed = number(e.get("observed_at"), f"{label}.observed_at")
    lo = number(e.get("coverage_start"), f"{label}.coverage_start")
    hi = number(e.get("coverage_end"), f"{label}.coverage_end")
    require(start <= observed <= end and lo <= start and hi >= end,
            f"{label}: evidence must cover phase and be observed during it")
    if e["kind"] == "validated_active_data_trace":
        text(e.get("validation_reference"), f"{label}.validation_reference")
    return e


def summary(values):
    return {"n": len(values), "mean": statistics.mean(values),
            "se": statistics.stdev(values) / math.sqrt(len(values))}


def verify_attachment(attachment, root):
    path = Path(attachment["path"])
    require(not path.is_absolute(), "attachment path must be relative to evidence root")
    root = Path(root).resolve()
    path = (root / path).resolve()
    require(path.is_relative_to(root) and path.is_file(), "attachment missing or outside evidence root")
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    require(h.hexdigest() == attachment["sha256"], "attachment SHA-256 mismatch")


def evaluate(data, allow_synthetic=False, evidence_root=None):
    failures, results = [], {}
    require(isinstance(data, dict), "input must be an object")
    require(data.get("schema") == 1, "schema must be 1")
    require(data.get("synthetic") is False or
            (allow_synthetic and data.get("synthetic") is True), "synthetic input cannot establish a real result")
    p = data.get("plan")
    require(isinstance(p, dict), "plan missing")
    text(p.get("seal_reference"), "plan.seal_reference")
    sealed = number(p.get("sealed_at"), "plan.sealed_at")
    require(p.get("model") == "Mac16,1" and p.get("board") == "J604", "model/board mismatch")
    text(p.get("system_build"), "plan.system_build")
    require(p.get("geometry") == GEOMETRY, "plan geometry differs from fixed stimulus")
    settings = p.get("settings")
    require(isinstance(settings, dict) and set(SETTING_KEYS) <= set(settings), "settings missing")
    for key in ("display_mode", "power_source", "overlay_order", "overlay_id", "color_profile"):
        text(settings[key], f"settings.{key}")
    for key in ("refresh_hz", "brightness_nits"):
        require(number(settings[key], f"settings.{key}", 0) > 0, f"{key} must be positive")
    for key in ("hdr", "true_tone", "night_shift", "auto_brightness"):
        require(type(settings[key]) is bool, f"settings.{key}: boolean required")
    for key in HASH_KEYS:
        sha(p.get(key), f"plan.{key}")
    require(p["original_pza_sha256"] != ZERO_SHA, "original table cannot equal zeroed table")
    require(p.get("off_mode") in ("zero", "bypass"), "off_mode must be zero or bypass")
    orders = p.get("stimulus_orders")
    require(isinstance(orders, list) and all(isinstance(v, list) and len(v) == 4 and
            set(v) == set(STIMULI) for v in orders), "stimulus_orders must contain stimulus permutations")
    n_min = p.get("min_repeats")
    require(type(n_min) is int and n_min >= 3, "min_repeats must be at least 3")
    require(len(orders) >= n_min, "not enough predeclared stimulus orders")
    guard = number(p.get("se_guard"), "se_guard", 0)
    rules = p.get("rules")
    require(isinstance(rules, dict), "rules missing")
    for r in REGIONS:
        rule = rules.get(r)
        require(isinstance(rule, dict), f"{r}: rule missing")
        require(rule.get("effect_metric") in METRICS and rule.get("dynamic_metric") in METRICS,
                f"{r}: unknown metric")
        require(type(rule.get("off_delta_sign")) is int and rule["off_delta_sign"] in (-1, 0, 1),
                f"{r}: off_delta_sign must be -1, 0 or 1")
        if r == "near_notch":
            require(rule["off_delta_sign"] != 0, "near_notch requires a signed effect hypothesis")
        if rule["off_delta_sign"]:
            require(number(rule.get("min_signed_delta"), f"{r}.min_signed_delta", 0) > 0,
                    f"{r}: min_signed_delta must be positive")
        elif rule.get("off_equivalence_tolerance") is not None:
            require(number(rule["off_equivalence_tolerance"], f"{r}.off_equivalence_tolerance", 0) > 0,
                    f"{r}: off equivalence tolerance must be positive")
        for key in ("restore_effect_tolerance", "dynamic_min",
                    "restore_peak_tolerance", "restore_pwm_tolerance"):
            require(number(rule.get(key), f"{r}.{key}", 0) > 0, f"{r}.{key}: must be positive")
    plan_hash = digest(p)
    phases = data.get("phases")
    require(isinstance(phases, list) and len(phases) == 3, "three phases required")
    ids, previous_end = set(), sealed
    all_stats, zone_stats, attachments = {}, {}, []
    for name, phase in zip(PHASES, phases):
        require(isinstance(phase, dict) and phase.get("name") == name, f"expected phase {name}")
        start = number(phase.get("start"), f"{name}.start")
        end = number(phase.get("end"), f"{name}.end")
        require(previous_end < start < end, f"{name}: phases must follow sealed plan in order")
        previous_end = end
        require(phase.get("plan_sha256") == plan_hash, f"{name}: plan hash mismatch")
        require(phase.get("geometry") == GEOMETRY and phase.get("settings") == settings,
                f"{name}: geometry or settings changed")
        for key in ("model", "board", "system_build"):
            require(phase.get(key) == p[key], f"{name}: {key} changed")
        adoption = evidence(phase.get("adoption"), f"{name}.adoption", HARDWARE, start, end, ids)
        preservation = evidence(phase.get("preservation"), f"{name}.preservation",
                                HARDWARE | {"validated_active_data_trace"}, start, end, ids)
        zones = evidence(phase.get("zone_evidence"), f"{name}.zone_evidence",
                         {"per_zone_current_pwm_readback", "calibrated_electrical_measurement"},
                         start, end, ids)
        conditions = evidence(phase.get("conditions_evidence"), f"{name}.conditions_evidence",
                              {"observed_compositor_state", "independent_optical_geometry"}, start, end, ids)
        for key in ("unoccluded", "window_order_verified", "stimulus_verified", "settings_verified"):
            require(conditions.get(key) is True, f"{name}: {key} not verified")
        attachments.extend(e["attachment"] for e in (adoption, preservation, zones, conditions))
        require(zones["source"] != adoption["source"], f"{name}: zone and adoption sources must be independent")
        bypass = name == "off" and p["off_mode"] == "bypass"
        selection = text(adoption.get("selection"), f"{name}.selection")
        if selection != ("bypass" if bypass else "table"):
            failures.append(f"{name}: active PZA selection differs from expected")
        if bypass:
            require("active_pza_sha256" in adoption and adoption["active_pza_sha256"] is None,
                    f"{name}: bypass requires null active table identity")
            if adoption.get("stored_pza_sha256") is not None:
                sha(adoption["stored_pza_sha256"], f"{name}.stored_pza_sha256")
        else:
            actual = sha(adoption.get("active_pza_sha256"), f"{name}.active_pza_sha256")
            expected = ZERO_SHA if name == "off" else p["original_pza_sha256"]
            if actual != expected:
                failures.append(f"{name}: adopted PZA table differs from expected")
        for key, expected in (("s1s2_sha256", p["s1s2_sha256"]),
                              ("mode", 20646),
                              ("statistics_input_sha256", p["statistics_input_sha256"]),
                              ("statistics_parameters_sha256", p["statistics_parameters_sha256"])):
            value = preservation.get(key)
            if key == "mode":
                require(type(value) is int, f"{name}: mode integer required")
            else:
                sha(value, f"{name}.{key}")
            if value != expected:
                failures.append(f"{name}: {key} was not preserved")
        trials = phase.get("trials")
        require(isinstance(trials, list) and len(trials) >= 4 * n_min, f"{name}: insufficient trials")
        by_repeat = {}
        trial_order = []
        last_at = start
        for trial in trials:
            require(isinstance(trial, dict), f"{name}: invalid trial")
            at = number(trial.get("at"), f"{name}.trial.at")
            require(last_at < at < end, f"{name}: trial times must increase within phase")
            last_at = at
            rep = text(trial.get("repeat"), f"{name}.repeat")
            stim = trial.get("stimulus")
            require(stim in STIMULI, f"{name}: unknown stimulus")
            group = by_repeat.setdefault(rep, {})
            require(stim not in group, f"{name}: duplicate stimulus in repeat {rep}")
            values = trial.get("zones")
            require(isinstance(values, dict) and set(values) == ALL_ZONES,
                    f"{name}: expected exactly the fixed 224 zone positions")
            parsed = {}
            for k, v in values.items():
                require(isinstance(v, dict), f"{name}: invalid zone {k}")
                parsed[k] = (number(v.get("peak_current_ma"), f"{name}.{k}.peak_current_ma", 0),
                             number(v.get("pwm_pct"), f"{name}.{k}.pwm_pct", 0, 100))
            group[stim] = parsed
            trial_order.append((rep, stim))
        expected_order = [(str(i), stim) for i, order in enumerate(orders) for stim in order]
        require(trial_order == expected_order, f"{name}: trial sequence differs from sealed plan")
        require(len(by_repeat) >= n_min and all(set(v) == set(STIMULI) for v in by_repeat.values()),
                f"{name}: incomplete repeats")
        if name in ("original", "restore"):
            zone_stats[name] = {
                stim: {k: [summary([group[stim][k][i] for group in by_repeat.values()])
                           for i in range(len(METRICS))] for k in ALL_ZONES}
                for stim in STIMULI
            }
        all_stats[name] = {}
        for r in REGIONS:
            rule = rules[r]
            ei, di = METRICS.index(rule["effect_metric"]), METRICS.index(rule["dynamic_metric"])
            series = {"effect": [], "dynamic_left": [], "dynamic_right": []}
            raw = {f"{s}.{m}": [] for s in ("left", "right") for m in METRICS}
            for group in by_repeat.values():
                left, right = group[f"{r}.left"], group[f"{r}.right"]

                def mean(frame, side, idx):
                    return statistics.mean(frame[k][idx] for k in zone_keys(r, side))

                # Signed difference between mirrored, identically illuminated areas.
                series["effect"].append(mean(left, "left", ei) - mean(right, "right", ei))
                series["dynamic_left"].append(mean(left, "left", di) - mean(right, "left", di))
                series["dynamic_right"].append(mean(right, "right", di) - mean(left, "right", di))
                for side, frame in (("left", left), ("right", right)):
                    for i, metric in enumerate(METRICS):
                        raw[f"{side}.{metric}"].append(mean(frame, side, i))
            stats = {k: summary(v) for k, v in series.items()}
            stats["lit_side_means"] = {k: summary(v) for k, v in raw.items()}
            all_stats[name][r] = stats
            for side in ("left", "right"):
                v = stats[f"dynamic_{side}"]
                if v["mean"] - guard * v["se"] < rule["dynamic_min"]:
                    failures.append(f"{name}.{r}: {side} dynamic response below threshold")
    comparisons = {}
    for r in REGIONS:
        rule = rules[r]
        orig = all_stats["original"][r]
        off = all_stats["off"][r]
        restored = all_stats["restore"][r]

        def difference(a, b):
            return a["mean"] - b["mean"], math.hypot(a["se"], b["se"])

        delta, se = difference(off["effect"], orig["effect"])
        comparisons[r] = {"off_minus_original": {"delta": delta, "se": se}}
        sign = rule["off_delta_sign"]
        if sign and sign * delta - guard * se < rule["min_signed_delta"]:
            failures.append(f"{r}: signed off effect below threshold")
        if not sign and rule.get("off_equivalence_tolerance") is not None:
            if abs(delta) + guard * se > rule["off_equivalence_tolerance"]:
                failures.append(f"{r}: off effect outside equivalence tolerance")
        delta, se = difference(restored["effect"], orig["effect"])
        comparisons[r]["restore_minus_original"] = {"delta": delta, "se": se}
        if abs(delta) + guard * se > rule["restore_effect_tolerance"]:
            failures.append(f"{r}: signed effect did not restore")
        for key, before in orig["lit_side_means"].items():
            delta, se = difference(restored["lit_side_means"][key], before)
            tol = rule["restore_peak_tolerance"] if key.endswith("peak_current_ma") else rule["restore_pwm_tolerance"]
            if abs(delta) + guard * se > tol:
                failures.append(f"{r}: {key} did not restore")
        # Check each zone under every stimulus, so opposing changes cannot cancel in a mean.
        max_restore = {metric: 0.0 for metric in METRICS}
        bad = 0
        for stim in STIMULI:
            for side in ("left", "right"):
                for key in zone_keys(r, side):
                    for i, metric in enumerate(METRICS):
                        a = zone_stats["restore"][stim][key][i]
                        b = zone_stats["original"][stim][key][i]
                        delta, se = difference(a, b)
                        bound = abs(delta) + guard * se
                        max_restore[metric] = max(max_restore[metric], bound)
                        tol = rule["restore_peak_tolerance"] if i == 0 else rule["restore_pwm_tolerance"]
                        bad += bound > tol
        comparisons[r]["zone_restore_max_guarded_delta"] = max_restore
        comparisons[r]["zone_restore_exceedances"] = bad
        if bad:
            failures.append(f"{r}: {bad} per-zone restoration limits exceeded")
    if not data["synthetic"]:
        require(evidence_root is not None, "evidence root required for real input")
        for attachment in attachments:
            verify_attachment(attachment, evidence_root)
    results["regional_statistics"] = all_stats
    results["comparisons"] = comparisons
    results["failures"] = failures
    results["verdict"] = "FAIL" if failures else ("SYNTHETIC_PASS" if data["synthetic"] else "PASS_ON_SUPPLIED_EVIDENCE")
    results["wake_first_frame"] = "NOT_EVALUATED"
    return results


def template():
    def ev():
        return dict(kind=None, source=None, record_id=None, observed_at=None, coverage_start=None,
                    coverage_end=None, attachment=dict(path=None, sha256=None, locator=None))

    phases = []
    for name in PHASES:
        adoption, preservation, zones, conditions = ev(), ev(), ev(), ev()
        adoption.update(active_pza_sha256=None, selection=None, stored_pza_sha256=None)
        preservation.update(mode=None, **{k: None for k in HASH_KEYS[1:]})
        conditions.update(unoccluded=None, window_order_verified=None, stimulus_verified=None,
                          settings_verified=None)
        phases.append(dict(name=name, start=None, end=None, plan_sha256=None, geometry=GEOMETRY,
                           settings=None, model="Mac16,1", board="J604", system_build=None,
                           adoption=adoption, preservation=preservation, zone_evidence=zones,
                           conditions_evidence=conditions, trials=[]))
    return {"schema": 1, "synthetic": False, "plan": {
        "seal_reference": None, "sealed_at": None, "model": "Mac16,1", "board": "J604",
        "system_build": None, "off_mode": None, "geometry": GEOMETRY,
        "settings": {k: None for k in SETTING_KEYS}, **{k: None for k in HASH_KEYS},
        "min_repeats": 3, "se_guard": 2, "stimulus_orders": [list(STIMULI), list(reversed(STIMULI)), list(reversed(STIMULI)), list(STIMULI)],
        "rules": {r: {"effect_metric": None, "dynamic_metric": None, "off_delta_sign": None,
                       "min_signed_delta": None, "off_equivalence_tolerance": None,
                       "restore_effect_tolerance": None,
                       "dynamic_min": None, "restore_peak_tolerance": None,
                       "restore_pwm_tolerance": None} for r in REGIONS}},
        "phases": phases}


def synthetic_fixture():
    # Artificial numbers exercise the evaluator only. They are not J604 measurements.
    d = template()
    d["phases"] = []
    d["synthetic"] = True
    p = d["plan"]
    p.update(seal_reference="synthetic-plan", sealed_at=0, system_build="synthetic-build", off_mode="zero")
    p["settings"] = dict(display_mode="synthetic", refresh_hz=60, brightness_nits=100,
                         hdr=False, true_tone=False, night_shift=False, auto_brightness=False,
                         power_source="synthetic", overlay_order="front", overlay_id="synthetic",
                         color_profile="sRGB")
    for i, k in enumerate(HASH_KEYS):
        p[k] = hashlib.sha256(f"synthetic-{i}".encode()).hexdigest()
    for r in REGIONS:
        p["rules"][r] = dict(effect_metric="peak_current_ma", dynamic_metric="pwm_pct",
                              off_delta_sign=1, min_signed_delta=0.5, restore_effect_tolerance=0.1,
                              dynamic_min=5, restore_peak_tolerance=0.1, restore_pwm_tolerance=0.1)
    phash = digest(p)
    for i, name in enumerate(PHASES):
        start, end = 10 + i * 100, 90 + i * 100

        def ev(kind, suffix, source):
            return dict(kind=kind, source=source, record_id=f"{name}-{suffix}",
                        observed_at=start + 1, coverage_start=start, coverage_end=end,
                        attachment=dict(path="synthetic.txt", sha256=hashlib.sha256(b"synthetic").hexdigest(),
                                        locator=f"{name}-{suffix}"))

        adoption = ev("hardware_active_readback", "adoption", "synthetic-hardware")
        adoption.update(selection="table", active_pza_sha256=ZERO_SHA if name == "off" else p["original_pza_sha256"])
        preservation = ev("hardware_active_readback", "preservation", "synthetic-hardware")
        preservation.update(mode=20646, **{k: p[k] for k in HASH_KEYS[1:]})
        ze = ev("per_zone_current_pwm_readback", "zones", "synthetic-zone-instrument")
        ce = ev("observed_compositor_state", "conditions", "synthetic-compositor")
        ce.update(unoccluded=True, window_order_verified=True, stimulus_verified=True, settings_verified=True)
        phase = dict(name=name, start=start, end=end, plan_sha256=phash, geometry=GEOMETRY,
                     settings=p["settings"], model=p["model"], board=p["board"],
                     system_build=p["system_build"], adoption=adoption, preservation=preservation,
                     zone_evidence=ze, conditions_evidence=ce, trials=[])
        for rep in range(len(p["stimulus_orders"])):
            for j, stim in enumerate(p["stimulus_orders"][rep]):
                values = {k: dict(peak_current_ma=1.0, pwm_pct=5.0) for k in ALL_ZONES}
                region, side = stim.split(".")
                for k in zone_keys(region, side):
                    values[k] = dict(peak_current_ma=3.0 + (1.0 if name == "off" and side == "left" else 0.0),
                                     pwm_pct=25.0)
                phase["trials"].append(dict(at=start + 2 + rep * 4 + j, repeat=str(rep),
                                            stimulus=stim, zones=values))
        d["phases"].append(phase)
    return d


def self_test():
    import copy
    good = synthetic_fixture()
    assert evaluate(good, True)["verdict"] == "SYNTHETIC_PASS"
    try:
        evaluate(good)
    except Incomplete:
        pass
    else:
        raise AssertionError("synthetic data accepted as real")
    mutations = [
        ("send-only", lambda d: d["phases"][1]["adoption"].update(kind="software_send")),
        ("changed-settings", lambda d: d["phases"][1]["settings"].update(brightness_nits=99)),
        ("missing-zone", lambda d: d["phases"][1]["trials"][0]["zones"].pop(next(iter(ALL_ZONES)))),
        ("missing-attachment", lambda d: d["phases"][1]["adoption"].pop("attachment")),
    ]
    for label, mutate in mutations:
        d = copy.deepcopy(good)
        # Detach the shared settings object for the changed-settings case.
        d["phases"][1]["settings"] = dict(d["phases"][1]["settings"])
        mutate(d)
        try:
            evaluate(d, True)
        except Incomplete:
            continue
        raise AssertionError(f"{label} was not inconclusive")
    bypass = copy.deepcopy(good)
    bypass["plan"]["off_mode"] = "bypass"
    for phase in bypass["phases"]:
        phase["plan_sha256"] = digest(bypass["plan"])
    bypass["phases"][1]["adoption"].update(selection="bypass", active_pza_sha256=None,
                                               stored_pza_sha256=bypass["plan"]["original_pza_sha256"])
    assert evaluate(bypass, True)["verdict"] == "SYNTHETIC_PASS"
    bypass["phases"][1]["adoption"]["selection"] = "table"
    assert evaluate(bypass, True)["verdict"] == "FAIL"
    d = copy.deepcopy(good)
    d["phases"][1]["adoption"]["active_pza_sha256"] = d["plan"]["original_pza_sha256"]
    assert evaluate(d, True)["verdict"] == "FAIL"
    d = copy.deepcopy(good)
    d["phases"][2]["preservation"]["mode"] = 13860
    assert evaluate(d, True)["verdict"] == "FAIL"
    d = copy.deepcopy(good)
    d["phases"][2]["adoption"]["active_pza_sha256"] = ZERO_SHA
    assert evaluate(d, True)["verdict"] == "FAIL"
    d = copy.deepcopy(good)
    for trial in d["phases"][1]["trials"]:
        for v in trial["zones"].values():
            v["peak_current_ma"] = 1.0
    result = evaluate(d, True)
    assert result["verdict"] == "FAIL" and any("signed off" in f for f in result["failures"])
    d = copy.deepcopy(good)
    for trial in d["phases"][2]["trials"]:
        for v in trial["zones"].values():
            v["pwm_pct"] = 5.0
    result = evaluate(d, True)
    assert result["verdict"] == "FAIL" and any("dynamic response" in f for f in result["failures"])
    control = copy.deepcopy(good)
    rule = control["plan"]["rules"]["lower_outer"]
    rule.update(off_delta_sign=0, min_signed_delta=None, off_equivalence_tolerance=None)
    for phase in control["phases"]:
        phase["plan_sha256"] = digest(control["plan"])
    assert evaluate(control, True)["verdict"] == "SYNTHETIC_PASS"
    rule["off_equivalence_tolerance"] = 0.1
    for phase in control["phases"]:
        phase["plan_sha256"] = digest(control["plan"])
    assert evaluate(control, True)["verdict"] == "FAIL"
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "synthetic.txt"
        path.write_bytes(b"synthetic")
        ref = good["phases"][0]["adoption"]["attachment"]
        verify_attachment(ref, tmp)
        path.write_bytes(b"changed")
        try:
            verify_attachment(ref, tmp)
        except Incomplete:
            pass
        else:
            raise AssertionError("changed attachment accepted")
    print("Synthetic self-test passed (no hardware evidence).")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--template", action="store_true", help="print an incomplete JSON template")
    group.add_argument("--self-test", action="store_true", help="run synthetic tests only")
    group.add_argument("--input", metavar="JSON", help="read a separately sourced JSON record; '-' means stdin")
    group.add_argument("--plan-hash", metavar="JSON", help="hash the plan object in a JSON record")
    group.add_argument("--zone-list", action="store_true", help="print fixed zone indices by region and side")
    parser.add_argument("--evidence-root", help="local attachment root, defaults to input directory or current directory for stdin")
    args = parser.parse_args()
    if args.template:
        print(json.dumps(template(), ensure_ascii=False, indent=2))
        return 0
    if args.self_test:
        self_test()
        return 0
    if args.zone_list:
        print(json.dumps({r: {s: zone_keys(r, s) for s in ("left", "right")} for r in REGIONS}, indent=2))
        return 0
    if args.plan_hash:
        try:
            with open(args.plan_hash, encoding="utf-8") as f:
                print(digest(json.load(f)["plan"]))
        except (OSError, ValueError, TypeError, KeyError) as exc:
            print(str(exc), file=sys.stderr)
            return 2
        return 0
    try:
        if args.input == "-":
            data = json.load(sys.stdin)
        else:
            with open(args.input, encoding="utf-8") as f:
                data = json.load(f)
        root = args.evidence_root or (Path.cwd() if args.input == "-" else Path(args.input).resolve().parent)
        out = evaluate(data, evidence_root=root)
    except (Incomplete, ValueError, TypeError, KeyError, OSError, OverflowError) as exc:
        out = {"verdict": "INCONCLUSIVE", "reason": str(exc), "wake_first_frame": "NOT_EVALUATED"}
    print(json.dumps(out, ensure_ascii=False, indent=2, allow_nan=False))
    return {"PASS_ON_SUPPLIED_EVIDENCE": 0, "FAIL": 1, "INCONCLUSIVE": 2}[out["verdict"]]


if __name__ == "__main__":
    sys.exit(main())
