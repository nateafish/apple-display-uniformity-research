"""Offline tests for J604 journal boundaries and decoded event ordering."""
import copy
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import j604_lus_session as session

BOOT = b"12"*16
ID = (BOOT, 101, 102, b"private-build")
PANEL = Path("/test-only/panel")
SYNTHETIC = dict(groups=[dict(group=n, rows=130, crc32="12345678") for n in (0, 2)])


def rejected(fn, code=None):
    try:
        fn()
    except session.Invalid as e:
        assert code is None or str(e) == code, (code, str(e))
        return
    raise AssertionError("invalid sequence accepted")


def fixture(deep, original, before, after):
    events = []

    def add(kind, index, **fields):
        events.append(dict(kind=kind, index=index, **fields))

    variant = "original" if original else "zero_offsets"
    add("initial", 1, cycle=0, ready=True, skipped=True)
    add("read", 4, first_index=3, cycle=0, saved=True, snapshot=copy.deepcopy(before))
    if deep:
        add("suspend_deep", 6)
    add("off", 7, cycle=1)
    add("prc", 8, cycle=1, tables=72, uploaded=True, ret=0)
    add("submit47", 9, cycle=1, variant=variant, ret=0)
    add("reply47", 10, cycle=1, valid=True, size=4, status=0)
    add("done47", 11, cycle=1, ret=0, locked=False)
    add("power_request", 12, cycle=1)
    add("power_on", 13, cycle=1, ret=0)
    if deep:
        add("suspend_exit", 14)
    add("read", 17, first_index=16, cycle=1, reference_present=True,
        snapshot=copy.deepcopy(after))
    # Synthetic positions. Reuse the observed spacing of one Wake reply.
    times = (1, 4, 8, 12, 13, 20, 25, 100, 152, 239, 253, 259, 590, 800, 850, 900, 960, 999)
    rows = [dict(_BOOT_ID=BOOT.decode(), _TRANSPORT="kernel", __CURSOR=f"private-{i}",
                 _SOURCE_MONOTONIC_TIMESTAMP=str(t), _SOURCE_BOOTTIME_TIMESTAMP=str(t),
                 __MONOTONIC_TIMESTAMP=str(8000-i), MESSAGE="private-message")
            for i, t in enumerate(times)]
    return events, rows, "deep" if deep else "dpms", variant


def run(home, deep=True, original=False, before=SYNTHETIC, after=SYNTHETIC):
    events, rows, transition, variant = fixture(deep, original, before, after)
    profile = "Wake" if deep else "Resume"
    folder = session.private_dir(home, transition+"-"+variant, True)

    def stage(i, count, current=ID, stream=rows, again=None):
        phase = (*session.PHASES, "check")[i]
        return session.checkpoint(folder, phase, profile, current, PANEL,
                                  stream[:count], lambda: (again or current, PANEL))

    marks = []
    for i, count in enumerate((2, 5, 15, 18)):
        if i:
            rejected(lambda: stage(i, marks[-1]["count"]), "no_new_kernel_records")
            rejected(lambda: stage(i, count, (BOOT, 102, 103, ID[-1])), "identity_changed")
        assert stage(i, count)["delivery_verified"] is False
        mark = folder/(session.PHASES[i]+".json")
        assert mark.stat().st_mode & 0o077 == 0
        assert "private-" not in mark.read_text() and BOOT.decode() not in mark.read_text()
        marks.append(session.pair.read_json(mark))
        rejected(lambda: stage(i, count), "duplicate_or_reversed_checkpoint")
    assert stage(4, 18)["checkpoints"] == 4
    rejected(lambda: stage(4, 16), "journal_truncated")
    rejected(lambda: stage(4, 18, again=(BOOT, 101, 105, ID[-1])), "identity_changed")
    rejected(lambda: stage(4, 18, (b"34"*16, *ID[1:])), "identity_changed")

    def assess(ev=events, stream=rows, points=marks, version=profile):
        return session.audit(stream, points, ID, PANEL, version, ev, transition, variant)

    out = assess()
    assert out["content"]["equal"] and out["submit_to_reply_us"] == 87
    assert out["reply_to_power_us"] == 20 and "12345678" not in json.dumps(out)
    rejected(lambda: assess(points=marks[:3]), "missing_checkpoint")
    rejected(lambda: assess(version="Auto"), "profile_or_count")
    for i in range(len(events)):
        rejected(lambda: assess(events[:i]+events[i+1:]))
        rejected(lambda: assess(events[:i]+[events[i]]+events[i:]))
    for extra in ("adcl", "lus_failure", "off", "rebind", "retry", "timeout", "lost"):
        rejected(lambda: assess(events[:-1]+[dict(kind=extra, index=15)]+events[-1:]))
    for kind, key, value in (
            ("initial", "skipped", False), ("initial", "ready", False), ("read", "saved", False),
            ("read", "first_index", 2), ("off", "index", 5), ("prc", "uploaded", False),
            ("prc", "tables", 71), ("submit47", "ret", -16), ("reply47", "valid", False),
            ("reply47", "cycle", 0), ("reply47", "status", 2), ("reply47", "size", 8),
            ("reply47", "status", False), ("reply47", "status", 0xffffffff),
            ("done47", "locked", True), ("done47", "ret", -110), ("power_on", "ret", -1)):
        bad = copy.deepcopy(events)
        next(e for e in bad if e["kind"] == kind)[key] = value
        rejected(lambda: assess(bad))
    for key, value in (("_BOOT_ID", "99"*16), ("_TRANSPORT", "journal"), ("__CURSOR", "other"),
                       (session.STAMP, None), ("_SOURCE_BOOTTIME_TIMESTAMP", "100")):
        bad = copy.deepcopy(rows)
        bad[9][key] = value
        rejected(lambda: assess(stream=bad))
    bad = copy.deepcopy(rows)
    bad[9][session.STAMP] = bad[9]["_SOURCE_BOOTTIME_TIMESTAMP"] = "100"
    rejected(lambda: assess(stream=bad), "kernel_order")
    if "groups" in after:
        changed = copy.deepcopy(events)
        changed[-1]["snapshot"]["groups"][0]["crc32"] = "98765432"
        report = assess(changed)
        assert not report["content"]["equal"] and report["content"]["groups"][1]["equal"]
    return out


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        rejected(lambda: session.private_dir(home, "../other", True), "run_name")
        for deep in (True, False):
            for original in (True, False):
                run(home, deep, original)
    print("PASS. Four synthetic pairs, boundaries, identity changes, order, late/error cases and CRC differences.")
