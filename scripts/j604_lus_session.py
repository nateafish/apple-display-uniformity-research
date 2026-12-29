"""Bracket two independently initiated J604 LUS reads in one Linux journal.

Only creates small local checkpoints below ~/aurora-j604-local. Never reads
a display diagnostic, submits calibration or initiates a power transition.
The pure audit() function needs a source-specific decoder, not guessed log text.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys
import time

import j604_lus_compare as pair
import j604_lus_host as host
from j604_lus_compare import Invalid, check

PHASES = ("before-start", "before-end", "after-start", "after-end")
PROFILES = ("Wake", "Resume")
STAMP = "_SOURCE_MONOTONIC_TIMESTAMP"
FIELDS = ("_BOOT_ID", "_TRANSPORT", STAMP, "_SOURCE_BOOTTIME_TIMESTAMP", "MESSAGE")
JOURNAL = ["journalctl", "--quiet", "--no-pager", "--boot=0", "--dmesg",
           "--output=json", "--output-fields="+",".join(FIELDS)]


def kernel_records():
    # Keep no raw journal on disk. No sudo and no fallback to the previous boot.
    with subprocess.Popen(JOURNAL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
        try:
            for line in proc.stdout:
                yield json.loads(line, object_pairs_hook=pair.unique)
            check(proc.wait() == 0, "journal_unavailable")
        finally:
            if proc.poll() is None:
                proc.terminate()


def local_token(identity, path):
    boot, mod, note, build = identity
    return hashlib.sha256(b"\0".join((boot, str(mod).encode(), str(note).encode(),
                                      build.hex().encode(), os.fsencode(path)))).hexdigest()


def history(rows, boot, previous):
    # Journal position fences, never compare a userspace timestamp with printk.
    h, n, done = hashlib.sha256(), 0, 0
    for n, r in enumerate(rows, 1):
        check(type(r) is dict and r.get("_TRANSPORT") == "kernel" and
              r.get("_BOOT_ID") == boot.decode(), "journal_boot_or_transport")
        c = r.get("__CURSOR")
        check(type(c) is str and c and "\n" not in c, "cursor_missing")
        h.update(c.encode()+b"\n")
        while done < len(previous) and previous[done]["count"] == n:
            check(previous[done]["digest"] == h.hexdigest(), "journal_changed")
            done += 1
    check(n > 0, "kernel_journal_empty")
    check(done == len(previous), "journal_truncated")
    return n, h.hexdigest()


def confirm(marks, profile, token):
    check(profile in PROFILES and len(marks) <= len(PHASES), "profile_or_count")
    last = 0
    for i, m in enumerate(marks):
        check(type(m) is dict and set(m) ==
              {"phase", "profile", "token", "count", "digest", "local_ns"}, "checkpoint")
        check(m["phase"] == PHASES[i], "checkpoint_order")
        check(m["profile"] == profile and m["token"] == token, "identity_changed")
        check(type(m["count"]) is int and m["count"] > last and
              type(m["local_ns"]) is int and m["local_ns"] > 0, "no_new_kernel_records")
        check(i == 0 or m["local_ns"] > marks[i-1]["local_ns"], "local_order")
        last = m["count"]


def private_dir(home, run, create):
    check(re.fullmatch(r"[a-zA-Z0-9_-]{1,40}", run), "run_name")
    folder = home/"aurora-j604-local"
    for path in (folder, folder/"lus-pairs", folder/"lus-pairs"/run):
        if create and not path.exists():
            path.mkdir(mode=0o700)
        s = path.lstat()
        check(stat.S_ISDIR(s.st_mode) and s.st_uid == os.geteuid() and
              not s.st_mode & 0o022, "unsafe_directory")
    return path


def checkpoint(folder, phase, profile, current, path, rows, recheck):
    index = PHASES.index(phase) if phase in PHASES else len(PHASES)
    token = local_token(current, path)
    previous = []
    for i, step in enumerate(PHASES):
        target = folder/(step+".json")
        if i < index:
            previous.append(pair.read_json(target))
        else:
            check(not target.exists(), "duplicate_or_reversed_checkpoint")
    confirm(previous, profile, token)
    n, digest = history(rows, current[0], previous)
    check(recheck() == (current, path), "identity_changed")
    if index < len(PHASES):
        mark = dict(phase=phase, profile=profile, token=token, count=n,
                    digest=digest, local_ns=time.monotonic_ns())
        confirm(previous+[mark], profile, token)
        fd = os.open(folder/(phase+".json"), os.O_WRONLY | os.O_CREAT |
                     os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump(mark, stream)
            stream.flush()
            os.fsync(stream.fileno())
    return dict(scope="journal_boundaries_only", phase=phase, profile=profile,
                checkpoints=min(4, index+1), delivery_verified=False, display_requests=0)


def source_time(row):
    t = row.get(STAMP)
    check(type(t) is str and re.fullmatch("[0-9]{1,20}", t), "missing_source_time")
    check(row.get("_SOURCE_BOOTTIME_TIMESTAMP", t) == t, "source_clock_disagrees")
    return int(t)


def audit(rows, marks, current, path, profile, events, transition, variant):
    """Validate a complete projection of the local V5 events, including failures.

    The Linux adapter must account for every relevant event through after-end,
    reject lost/ambiguous messages and bind replies to the one outstanding 47.
    Indices are 1-based journal positions. A read event includes both groups.
    No CLI to attest a delivery from unchecked text or checkpoints alone.
    """
    check(len(marks) == 4, "missing_checkpoint")
    confirm(marks, profile, local_token(current, path))
    history(rows, current[0], marks)
    a, b, c, d = (m["count"] for m in marks)
    check(transition in ("deep", "dpms") and variant in ("original", "zero_offsets"),
          "operation")
    # Exact sequence for the one controlled handoff. Extra attempts, late replies,
    # rebinds, LUS faults and whole-bundle reloads must be kept as extra events.
    want = [
        ("initial", dict(cycle=0, ready=True, skipped=True)),
        ("read", dict(cycle=0, saved=True)),
        ("off", dict(cycle=1)),
        ("prc", dict(cycle=1, tables=72, uploaded=True, ret=0)),
        ("submit47", dict(cycle=1, variant=variant, ret=0)),
        ("reply47", dict(cycle=1, valid=True, size=4, status=0)),
        ("done47", dict(cycle=1, ret=0, locked=False)),
        ("power_request", dict(cycle=1)),
        ("power_on", dict(cycle=1, ret=0)),
    ]
    if transition == "deep":
        want.append(("suspend_exit", {}))
    want.append(("read", dict(cycle=1, reference_present=True)))
    # A deep-sleep entry may be either side of the first off acknowledgement.
    entries = [e for e in events if e.get("kind") == "suspend_deep"]
    check(len(entries) == int(transition == "deep"), "sleep_count")
    if entries:
        j = events.index(entries[0])
        check(j in (2, 3), "sleep_order")
        want.insert(j, ("suspend_deep", {}))
    check(len(want) == len(events), "extra_or_missing_event")
    last, times, snapshots = 0, {}, []
    prev_time = -1
    for i, (ev, (kind, expected)) in enumerate(zip(events, want)):
        pos = ev.get("index")
        check(type(pos) is int and last < pos <= d, "event_order")
        check(ev.get("kind") == kind, "unexpected_event")
        check(all(type(ev.get(k)) is type(v) and ev[k] == v for k, v in expected.items()),
              "invalid_"+kind)
        if i == 0:
            check(pos <= a, "initial_too_late")
        elif kind == "read":
            low, high = (a, b) if not snapshots else (c, d)
            start = ev.get("first_index")
            check(type(start) is int and low < start <= pos <= high, "read_boundary")
            check(prev_time <= source_time(rows[start-1]) <= source_time(rows[pos-1]),
                  "read_clock")
            snapshots.append(ev.get("snapshot"))
        else:
            check(b < pos <= c, "transition_boundary")
        t = source_time(rows[pos-1])
        check(t >= prev_time, "kernel_order")
        prev_time, last, times[kind] = t, pos, t
    comparison = pair.compare(*snapshots)
    return dict(scope="decoded_events", profile=profile, transition=transition,
                variant=variant, submit_to_reply_us=times["reply47"]-times["submit47"],
                reply_to_power_us=times["power_request"]-times["reply47"],
                content=comparison)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", help="New local name, never a device identifier")
    parser.add_argument("phase", choices=(*PHASES, "check"))
    parser.add_argument("profile", choices=PROFILES)
    parser.add_argument("module", help="Confirmed, unpacked local build of appledrm.ko")
    args = parser.parse_args()
    try:
        check(platform.system() == "Linux", "linux_only")
        check(os.geteuid() != 0, "use_normal_account")
        check(platform.release() == host.RELEASE, "kernel")

        def current():
            return host.identity(), host.panel(host.DT)

        identity, path = current()
        check(host.identify([(args.profile, args.module)], identity) == args.profile,
              "no_build_match")
        folder = private_dir(Path.home(), args.run, args.phase == PHASES[0])
        result = checkpoint(folder, args.phase, args.profile, identity, path,
                            kernel_records(), current)
        print(json.dumps(result, sort_keys=True))
        return 0
    except Invalid as exc:
        print(json.dumps({"unresolved": str(exc)}))
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
        print('{"unresolved":"local_input_unavailable"}')
    return 2


if __name__ == "__main__":
    sys.exit(main())
