"""Can a synthetic bit pattern survive a regular J604 configuration?

Synthetic calibration and private buffers only. No hardware access, firmware
edits, IPC or display changes. Does not model actual electrical effects.
"""
import argparse
from hashlib import sha256, sha384
from pathlib import Path
from struct import pack_into, unpack_from

from bcal_direction import dcp_file
from bcal_isolation import BANK, GROUPS, N, OBJ, STREAM, get, put
from j604_lec_columns import BASE, profile
from j604_lec_control_matrix import STAGED, VERSIONS
from j604_lec_staged import receiver
from j604_linux_lus_check import REFERENCE, VENDOR, apple, check
from j604_linux_output_reload import Reload, assume
from j604_linux_statistics import pending
from j604_lus_isolation import readback
from j604_lus_replay import fixture


def sequence(d, vendor, group, pattern, reference):
    mini = fixture()[0]
    if vendor is None:
        r, trace, _ = receiver(d, mini)
        base, shift, normal = BANK, 0x4490, 0x1103C
        assume(r, 0x2CF4F8, 1)
        lengths = (34904, 0, 34904, 8530)
        indices = (8401, 8529, 8534, 8663, 8696, 8706)

        def initialize(value, event):
            put(r.m, base+16, "I", value)

        def current():
            return get(r.m, base+16, "I")[0]
    else:
        t = Reload(d, vendor, mini, group, 1)
        profile(t, lac=1, sloper=1, marker=1)
        r, trace = t.r, t.outputs
        base, shift, normal = BASE, 0, 0x11107C
        lengths = (36468, 0, 36245, 9871)
        indices = (9742, 9870, 9875, 10004, 10037, 10047)

        def initialize(value, event):
            # Seed just the private fixture. LAC must set bit 6 and pass
            # along the synthetic field. No other change is allowed.
            pack_into("<I", t.port.buffer, 16, value & ~64)
            trace.clear()
            r.call(0x2C2ADC, OBJ, STREAM)
            check(len(trace) == 1147 and trace[-1] == (base+16, value), "LAC word")
            check(all(a != base+16 for a, _ in trace[:-1]), "extra LAC control store")
            compare(("LAC", event), trace[:-1])

        def current():
            return unpack_from("<I", t.port.buffer, 16)[0]

    def compare(event, actual):
        current_trace = tuple(actual)
        check(reference.setdefault(event, current_trace) == current_trace, "stream difference")

    assume(r, 0x2CAD10+shift, 1)  # Module available. Leave the actual guard and return intact.
    synthetic = (normal & ~60) | (pattern << 2)
    for event, count in zip(("full", "skipped", "pending", "basic"), lengths, strict=True):
        initialize(synthetic, event)
        check(current() == synthetic, "fixture")
        check(bool(pending(r.m)) == (event != "basic"), "pending before event")
        check(get(r.m, OBJ+0x20, "I")[0] & 1 == 0, "timing change not expected")
        trace.clear()
        if event == "full":
            r.call(0x2C3D40+shift, OBJ, STREAM)
        else:
            status = r.call(0x2CACE8+shift, OBJ, STREAM, int(event == "skipped"))
            check(status == 1, "static update status")
        check(len(trace) == count, "configuration length")
        check(bool(pending(r.m)) == (event in ("full", "skipped")), "pending after event")
        compare(event, trace)
        if event == "skipped":
            check(current() == synthetic, "guard")
            continue
        controls = [(n, v) for n, (a, v) in enumerate(trace) if a == base+16]
        check(controls == [(n, normal) for n in indices[:2]] and current() == normal,
              "control regeneration")
        for index, off in zip(indices[2:], (0x2C4, 0x4C8, 0xCB40, 0x4800), strict=True):
            first = next((i for i, (a, _) in enumerate(trace) if a == base+off), None)
            check(first == (None if event == "basic" else index), "configuration order")
        if event != "basic":
            check((trace[indices[2]][1], trace[indices[3]][1]) == (20646, 0x020104),
                  "limit and axes")
        for start, stride, *_ in GROUPS:
            lo, hi = base+start, base+start+4*stride*N
            actual = [a for a, _ in trace if lo <= a < hi]
            check(actual == ([] if event == "basic" else list(range(lo, hi, 4))), "zone stores")
    if vendor is not None:
        check(not t.source_writes, "BCAL source changed")
        readback(r, vendor, t.p.requests, full=True)


def audit(raw, vendor=None):
    key = sha256(raw).hexdigest()
    check(key == STAGED and vendor is None or key == REFERENCE and vendor is not None
          and sha384(vendor).hexdigest() == VENDOR, "build and board input")
    for group in ([None] if vendor is None else [0, 2]):
        reference = {}
        for pattern in range(16):
            sequence(raw[4096:], vendor, group, pattern, reference)
        if vendor is not None:
            # Only this read-modify-write companion word differs between
            # LAC before the initial configuration and all later LAC calls.
            first = reference["LAC", "full"]
            for event in ("skipped", "pending", "basic"):
                later = reference["LAC", event]
                delta = [(a, b) for (a, v), (b, w) in zip(first, later, strict=True)
                         if a != b or v != w]
                check(delta == [(BASE+0x1548, BASE+0x1548)], "LAC initialization history")
        print(VERSIONS[key][0], "isolated" if group is None else f"group {group}",
              "16 patterns. Same status for skip, pending and basic. "
              "Basic restores all four bits without writing either zone table.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--staged", action="store_true")
    src.add_argument("--apple", action="store_true")
    src.add_argument("--files", type=Path, nargs="+", help="DCP, plus J604 DVEn for 26B123")
    args = p.parse_args()
    if args.staged:
        audit(dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4"))
    elif args.apple:
        audit(*apple())
    elif len(args.files) in (1, 2):
        audit(*(path.read_bytes() for path in args.files))
    else:
        p.error("provide either a 26D5036l DCP or the two 26B123 files")
