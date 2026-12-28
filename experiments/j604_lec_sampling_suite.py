"""Run the J604 LEC configuration, statistics and controller checks together.

--files DIR only reads saved files. --apple opens pinned public archive
members in memory. --family adds old and contemporary displays. The second
26D image is supplied by the family set, --second, or an explicit --staged.
Optional --host-labels checks two pinned macOS components, without contacting
the display. No panel data, writes to devices, firmware outputs or log files.
"""

import argparse
import gc
from hashlib import sha256, sha384
from importlib import import_module
from pathlib import Path
from subprocess import CalledProcessError
from time import monotonic

import j604_lec_ah_windows as windows
from j604_lec_staged import STAGED
from j604_linux_lus_check import REFERENCE, TOOLS, VENDOR, apple

SECOND = "t8132dcp.im4p"
PER_IMAGE = ("writeback_rows", "pending_las", "las_luts", "lac_feedback", "log_tail")
WITH_VENDOR = ("ah_report", "power_records", "ah_stats", "axis_words")
PRIMARY = ("lac_replay", "reference_sweep", "lus_pages", "temp_binding", "table_flags",
           "rejected_reload", "rxtk_payload", "rxtk_rows", "offset_codes", "clipped_zones",
           "statistics_path")
PAIR = ("lcd_step", "lus_temperature", "fractional_knots", "observer_check")


def audit(primary, vendor, second=None, *, family=None, labels=False):
    if not __debug__:
        raise ValueError("enable assertions")
    assert sha256(primary).hexdigest() == REFERENCE
    assert sha384(vendor).hexdigest() == VENDOR
    if family is not None:
        modern, earlier, newer = family
        assert modern["26B123"] == primary
        if second is not None:
            assert second == modern[SECOND]
        second = modern[SECOND]
    if second is not None:
        assert sha256(second).hexdigest() == STAGED
    started = monotonic()
    done = []

    def run(name, *args, method="audit", **kwargs):
        print("Checking", name, method, flush=True)
        module = import_module("j604_lec_"+name)
        result = getattr(module, method)(*args, **kwargs)
        done.append((name, method))
        gc.collect()
        return result

    if labels:
        run("tcon_labels")
        run("power_records", method="host")
    for raw, extra in ((primary, vendor), (second, None)):
        if raw is not None:
            for name in PER_IMAGE:
                run(name, raw)
            for name in WITH_VENDOR:
                run(name, raw, extra)
    for name in PRIMARY:
        run(name, primary, vendor)
    for name in PAIR:
        # observer_check runs reload_groups.audit with independent observers.
        run(name, primary, vendor, second)
    if family is not None:
        assert len(earlier) == len(windows.old.ENTRIES)
        for i, data in enumerate(earlier):
            run("2021", i, data)
        for name in ("ah_windows", "neighbor_words"):
            run(name, modern, earlier)
        offsets = run("lcd_window", modern)
        from j604_lec_lus_family import targets
        scans = run("stream_flow", modern, full=True, additional=targets(offsets))
        run("lus_family", modern, offsets, scans)
        for name in ("thumb_paths", "lus_poll", "decode_family", "segment_branches", "trace_slots"):
            run(name, modern)
        run("dimension_calls", modern, vendor)
        run("blts_sources", primary, vendor, second, newer)
        run("blts_history", primary, vendor, second)
    expected = (1+int(second is not None))*(len(PER_IMAGE)+len(WITH_VENDOR))
    expected += len(PRIMARY)+len(PAIR)+2*int(labels)+16*int(family is not None)
    assert len(done) == expected
    print("PASS", len(done), "audit calls,", len(set(done)), "distinct checks,",
          round(monotonic()-started, 1), "seconds. No panel I/O.")
    return tuple(done)


def read_source(label, operation, *args):
    """Retry an incomplete public transfer, never a digest or content mismatch."""
    for attempt in range(3):
        try:
            return operation(*args)
        except ValueError as exc:
            if attempt == 2 or str(exc) not in ("range length", "short range"):
                raise
        except CalledProcessError as exc:
            if attempt == 2 or exc.returncode not in (18, 28, 52, 56, 92):
                raise
        print("Retrying incomplete public input", label, "attempt", attempt+2, flush=True)


def main():
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--files", type=Path)
    src.add_argument("--apple", action="store_true")
    other = parser.add_mutually_exclusive_group()
    other.add_argument("--staged", action="store_true")
    other.add_argument("--second", type=Path)
    parser.add_argument("--family", action="store_true")
    parser.add_argument("--host-labels", action="store_true")
    args = parser.parse_args()
    root = args.files
    if root is None:
        primary, vendor = read_source("26B123", apple)
    else:
        primary = (root/"26B123.dcp").read_bytes()
        vendor = (root/"26B123.dven").read_bytes()
    second = args.second.read_bytes() if args.second else None
    if args.staged:
        from j604_lec_register_sources import sources
        second = sources(argparse.Namespace(file=None, staged=True))[0][-1]
    family = None
    if args.family:
        def member(label, function, key):
            if root is None:
                return read_source(label, function, key, None)
            return function(key, root)

        modern = {name: (primary if name == "26B123" else member(name, windows.image, name))
                  for name in (*windows.EARLY, *windows.LATE)}
        earlier = [member(Path(row[1]).name, windows.old.source, row)[1]
                   for row in windows.old.ENTRIES]
        if root is None:
            newer, _ = read_source("26D5036g", TOOLS["identify"], "26D5036g")
        else:
            newer = (root/"26D5036g.dven").read_bytes()
        family = modern, earlier, newer
    audit(primary, vendor, second, family=family, labels=args.host_labels)


if __name__ == "__main__":
    main()
