"""26B123. Compare hypothetical sample times in private Python arrays.

No device access, system changes, edits to DCP instructions or hardware timing
model. All returned words, traces and private inputs stay in this process.
"""
import argparse
from hashlib import sha256, sha384
from pathlib import Path
from struct import pack_into, unpack_from

from bcal_isolation import BANK, N, SIZE
from j604_adcl_audit import read_blob
from j604_linux_lus_check import REFERENCE, VENDOR, apple, check
from j604_linux_output_only import DATA, MASK, OFFSET
from j604_linux_output_reload import LUS, SHIFT, Reload
from j604_lus_replay import fixture

ENTER, END, FULL, PENDING, ROWS, STATS = (
    0x2C4910, 0x2C5528, 0x2C3D68, 0x2CAFE8, 0x2C5550, 0x2C86AC)
ZONE = slice(OFFSET, OFFSET+SIZE)
BASE = BANK+SHIFT
ORDER = [BASE+off+4*k for i in range(N)
         for off, count in ((0xCB40+40*i, 10), (OFFSET+12*i, 3)) for k in range(count)]


class Timeline(Reload):
    def __init__(self, *args):
        super().__init__(*args)
        self.points = {}
        for pc in (ENTER, END, FULL, PENDING, ROWS, STATS):
            self.r.at(pc, self.observe)

    def observe(self, cpu, pc, *_):
        check(pc not in self.points, "duplicate marker")
        dest = self.port.buffer
        self.points[pc] = (len(self.outputs), bytes(dest[ZONE]))
        if self.late and pc in (FULL, PENDING):
            # Counterfactual second pass on a Python bytearray only. There
            # is no equivalent operation implied in the device or the OS.
            for pos in sorted(DATA):
                value, = unpack_from("<I", dest, pos)
                pack_into("<I", dest, pos, value & ~MASK)

    def step(self, mode, policy):
        self.points.clear()
        self.late = policy == "late"
        final = self.event(mode, policy == "during")
        trace = [addr for addr, _ in self.outputs]
        if mode == "idle":
            check(list(self.points) == [STATS], "unexpected idle path")
            return final
        ret = FULL if mode == "full" else PENDING
        rows = mode != "pending"
        check(list(self.points) == [ENTER, END, ret] + ([ROWS] if rows else []) + [STATS],
              "unexpected control flow")
        begin = self.points[ENTER][0]
        end, image = self.points[END]
        check(end-begin == 26374 and self.points[ret] == (end, image),
              "packer exit")
        check(trace[begin+166:end] == ORDER and
              not any(BASE+OFFSET <= a < BASE+OFFSET+SIZE or
                      BASE+0xCB40 <= a < BASE+0xCB40+40*N
                      for a in trace[:begin+166]+trace[end:]), "interleaved zone order")
        check(self.points[STATS][1] == final[0][ZONE], "statistics changed offset image")
        if rows:
            check(self.points[ROWS] == (end, final[0][ZONE]) and
                  sum(LUS+SHIFT <= a < LUS+SHIFT+800
                      for a in trace[end:self.points[STATS][0]]) == 200, "LUS order")
        return final


def compare(d, vendor, mini, group):
    base, early, late = (Timeline(d, vendor, mini, group, 1) for _ in range(3))
    for mode, apply in (("full", True), ("pending", True), ("idle", False),
                        ("repower", True), ("full", False), ("repower", True)):
        original = base.step(mode, "plain")
        first = early.step(mode, "during" if apply else "plain")
        second = late.step(mode, "late" if apply else "plain")
        check(first == second and first[1:] == original[1:], "late/early software comparison")
        ref = original[0]
        check(any(ref[ZONE]), "need nonzero control")
        if apply or mode == "idle":
            check(first[0] == ref[:OFFSET]+bytes(SIZE)+ref[OFFSET+SIZE:], "extra change")
        else:
            check(second == original, "normal pack failed to restore original")
        if apply:
            check(early.points[END][1] == bytes(SIZE) and late.points[END][1] == ref[ZONE],
                  "before return the two images must disagree")
        if mode in ("pending", "repower"):
            check(early.points[ENTER][1] == late.points[ENTER][1], "previous image")
        if mode == "pending":
            check(late.points[ENTER][1] == bytes(SIZE), "an earlier zero was not retained")
        if mode == "idle":
            check(early.luscaches() == late.luscaches() == base.luscaches(), "cached LUS")
    print(f"Group {group}: 6 triples. At return the images differ on all 4 interventions; "
          "later all 6 match. LUS 260/260; statistics 35/35.")


def snapshot_control(d, vendor):
    """A hypothetical whole-table sample at every data-word boundary.

    The synthetic source has no already-zero data words. Start from an
    already zero destination and compare a reload with and without a
    separate private staging copy. Counts say nothing about elapsed time.
    """
    t = Timeline(d, vendor, fixture()[0], 0, 1)
    t.step("full", "late")
    t.step("pending", "late")
    before = t.points[ENTER][1]
    after = t.points[END][1]
    writes = [(pos-OFFSET, val) for pos, val in t.port.trace if pos in DATA]
    check(before == bytes(SIZE) and [pos+OFFSET for pos, _ in writes] == sorted(DATA)
          and all(val and not val & ~MASK for _, val in writes), "synthetic source")
    shared = bytearray(before)
    filtered = bytearray(before)
    published = before
    for restoring in (True, False):
        mixed, split = 0, 0
        start, end = (before, after) if restoring else (after, before)
        check(shared == start, "wrong starting image")
        for n, (pos, val) in enumerate(writes, 1):
            pack_into("<I", shared, pos, val if restoring else val & ~MASK)
            pack_into("<I", filtered, pos, val & ~MASK)
            # The previous all-zero result stays published until both
            # passes finish in the hypothetical private-copy model.
            check(filtered == published == before, "unexpected visibility")
            mixed += shared != start and shared != end
            pair = unpack_from("<II", shared, 12*((n-1)//2))
            split += bool(pair[0]) != bool(pair[1])
        check(shared == end and (mixed, split) == (2*N-1, N), "intermediate snapshots")
    published = bytes(shared)
    check(published == filtered == before, "final publication")
    print("Synthetic only: each pass has 4031 mixed boundaries, including 2016 "
          "split zones. Zero stays visible in both protected models.")


def audit(raw, vendor, saved=None):
    check(sha256(raw).hexdigest() == REFERENCE and sha384(vendor).hexdigest() == VENDOR,
          "expected public 26B123")
    snapshot_control(raw[4096:], vendor)
    inputs = [fixture()[0]]
    if saved:
        inputs.append(read_blob(saved/"A-original.adcl"))
    for mini in inputs:
        for group in (0, 2):
            compare(raw[4096:], vendor, mini, group)
    print("No consumer, latch or Linux ownership was assumed or measured.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN_IM4P"))
    parser.add_argument("--pair", type=Path, help="read only A-original.adcl")
    args = parser.parse_args()
    public = apple() if args.apple else tuple(p.read_bytes() for p in args.files)
    audit(*public, args.pair)
