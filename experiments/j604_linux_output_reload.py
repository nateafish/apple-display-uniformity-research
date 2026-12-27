"""26B123 J604, private RAM: full BLM configuration and a pending reload.

No screen, OS service, boot, optical measurement or firmware edits. Stream
destinations are Python arrays. No source or output samples leave this process.
"""
import argparse
from hashlib import sha256, sha384
from pathlib import Path
from struct import unpack_from

import unicorn as uc

from bcal_isolation import BANK, LENGTH, N, OBJ, OUTPUT, SIZE, STACK, STREAM, WORK, X, get, put, run
from j604_adcl_audit import read_blob
from j604_linux_lus_check import REFERENCE, VENDOR, apple, check, verify
from j604_linux_output_only import DATA, PAD, OFFSET, Destination, Trial
from j604_linux_statistics import SHARED, STATS, pending
from j604_lus_isolation import readback, receiver_state
from j604_lus_replay import PC, fixture

SHIFT = 0x1000000
LUS = OUTPUT + 0x6E8000


def query(m, pc, *_):
    # Stop at the capacity provider after the original prologue has
    # computed the array offset from stream +8. No external service.
    check(m.reg_read(X+21) == STREAM, "stream")
    read, write = get(m, STREAM+8, "II")
    check(read in (0, SHIFT) and write == SHIFT, "bias")
    n = m.reg_read(X+3)
    start = m.reg_read(X+1) + read
    check((m.reg_read(X+22), m.reg_read(X+20), m.reg_read(X+23)) ==
          (start, n, m.reg_read(X+2)), "array offset or arguments")
    m.reg_write(X+19, start+4*n)
    m.reg_write(X, SHIFT+0x7B6000)
    m.reg_write(PC, 0x1A2A50)


def assume(r, pc, value):
    # Fixed replies only for missing display capabilities, dimensions and
    # preference availability. No interception of packing or statistics.
    def reply(m, site, *_):
        m.reg_write(X, value)
        m.reg_write(PC, site+4)
    r.at(pc, reply)


def lus_reference(requests, group):
    # Decode the public board rows independently of the emulated BLM object.
    rows = {ix: body for block, ix, body, _ in requests if block == 54 and ix[-1] == group}
    check(len(rows) == 130, "LUS group size")

    def word(row, k):
        count, = unpack_from("<I", row, 4)
        check(0 < count <= 20, "row length")
        return row[8+3*k:11+3*k] + bytes(1) if k < count else bytes(4)

    order = [(i//2, i % 2) if i < 8 else (i-4, 0) for i in range(13)]
    return [b"".join(word(rows[i, j, z, group], k) for k in range(20) for j in range(10))
            for i, z in order]


class Reload(Trial):
    def __init__(self, d, vendor, mini, group, sloper, *, separate=False):
        super().__init__(d, vendor, mini, query=None)
        self.group = group
        self.sloper = sloper
        self.pages = lus_reference(self.p.requests, group)
        m = self.m
        self.r.at(0x1A2A34, query)
        self.low = self.port
        if separate:
            self.port = Destination(m, bank=BANK+SHIFT)
        else:
            m.mmio_map(BANK+SHIFT, LENGTH, self.port.read, None, self.port.write, None)
        m.mem_map(SHARED+SHIFT, 0x12000)
        m.mem_map(LUS+SHIFT, 0x80000)
        put(m, STREAM+8, "II", SHIFT, SHIFT)
        put(m, OBJ+0xB0, "I", group)
        put(m, OBJ+0xA0, "B", sloper << 5)
        for pc, result in ((0x2C3570, 1), (0x2C4130, 3024), (0x2C415C, 1964),
                           (0x2C480C, 0), (0x2C5598, 1), (0x2CB068, 1)):
            assume(self.r, pc, result)
        check(get(m, OBJ+0x60, "Q") == (0,) and get(m, OBJ+0xA8, "Q") == (0,),
              "unexpected optional objects")
        self.calls = []
        self.outputs = []
        m.hook_add(uc.UC_HOOK_MEM_WRITE, self.record, begin=OUTPUT, end=SHARED+SHIFT+0x11FFF)
        for pc in (0x2C3D84, 0x2C4910, 0x2C5550, 0x2CB020):
            self.r.at(pc, self.enter)

    def enter(self, m, pc, *_):
        self.calls.append(pc)

    def record(self, m, _, addr, width, value, ctx):
        check(width == 4, "stream width")
        self.outputs.append((addr, value & 0xFFFFFFFF))

    def luscaches(self):
        # The 13 x 200 words are intercepted at the handoff to the external
        # stream service. Return only synthetic cache tokens. No real buffers.
        pages = []

        def collect(m, pc, *_):
            pages.append(bytes(m.mem_read(m.reg_read(X+21), 800)))
            m.reg_write(X, OBJ+0x32000+32*len(pages))
            m.reg_write(PC, 0x2C5834)

        self.r.at(0x2C57D0, collect)
        run(self.m, 0x2C5550, 0x2C5924, x0=OBJ, x1=STREAM, x2=0, sp=STACK)
        check(pages == self.pages and get(self.m, OBJ+0x4E8, "B") == (1,),
              "cache sources")
        return pages

    def event(self, mode, zero, *, complete=True):
        m, port = self.m, self.port
        self.outputs.clear()
        self.calls.clear()
        port.zero = zero
        port.reads.clear()
        port.trace.clear()
        before = pending(m)
        if mode == "full":
            self.r.call(0x2C3D40, OBJ, STREAM)
            check(self.calls == [0x2C3D84, 0x2C4910, 0x2C5550] and pending(m) == before,
                  "full configuration")
        else:
            if mode == "repower":
                # Prefix after eligibility through the pending bits. Do not
                # run a whole power-off, start a controller or run live code.
                check(not before, "need a clean prior state")
                run(m, 0x2D3D64, 0x2D3DE4, x0=1, x19=OBJ, x20=STREAM, sp=STACK)
            check(bool(pending(m)) == (mode != "idle"), "wrong pending state")
            run(m, 0x2CAF18, 0x2CAF5C, x8=get(m, OBJ+0x20, "I")[0],
                x19=OBJ, x20=STREAM, sp=STACK)
            check(not pending(m) and (0x2C4910 in self.calls) == (mode != "idle"),
                  "pending reload")
        positions = [pos for pos, value in port.trace if pos in DATA or pos in PAD]
        check(sorted(positions) == (sorted(DATA | PAD) if mode != "idle" else []),
              "zone coverage")
        gate = [v for pos, v in port.trace if pos == 0x10]
        check(port.reads == [(0x10, 4)] and len(gate) == 2 and gate[0] == gate[1]
              and gate[0] & 60 == 60 and gate[0] >> 20 & 1 == (self.sloper and complete), "BLM controls")
        check(unpack_from("<I", port.buffer, 0x2C4) == (20646,)
              and unpack_from("<I", port.buffer, 0x4C8) == (0x020104,), "axis counts and limit")
        if mode in ("full", "repower"):
            # The fixture selects the first 10 rows on the direct LUS path.
            table = LUS+SHIFT
            writes = [a for a, _ in self.outputs if table <= a < table+800]
            check(0x2C5550 in self.calls and sorted(writes) ==
                  (list(range(table, table+800, 4)) if complete else []), "LUS store count")
            if complete:
                check(m.mem_read(table, 800) == self.pages[0], "first LUS page")
        check(all(addr >= OUTPUT+SHIFT for addr, _ in self.outputs), "unexpected low window")
        self.stat_reads.clear()
        start = len(self.outputs)
        run(m, 0x2C86AC, 0x2C8C84, x20=OBJ, x24=OBJ+0x2BE70, x0=STREAM, sp=STACK)
        writes = self.outputs[start:]
        check(sorted(a for a, _ in writes) == list(range(STATS+SHIFT, STATS+SHIFT+140, 4))
              and sorted(self.stat_reads) == [(i*12+k, 2) for i in range(N) for k in (4, 6, 8, 10)],
              "expected new statistics from all 8064 original offsets")
        check(not self.source_writes and m.mem_read(WORK, SIZE) == self.samples
              and m.mem_read(OBJ+0xC4, len(self.source)) == self.source, "source integrity")
        readback(self.r, self.vendor, self.p.requests, full=complete)
        return (bytes(port.buffer), tuple(self.outputs), tuple(self.stat_reads),
                receiver_state(self.r), bytes(m.mem_read(SHARED+SHIFT, 0x12000)))


def series(d, vendor, mini, group, sloper):
    ref, trial = (Reload(d, vendor, mini, group, sloper) for _ in range(2))
    kept = None
    for mode, enabled, expect_zero in (
            ("full", True, True), ("pending", True, True), ("idle", False, True),
            ("repower", False, False), ("full", True, True), ("repower", True, True),
            ("idle", False, True), ("full", False, False), ("repower", False, False)):
        base = ref.event(mode, False)
        actual = trial.event(mode, enabled)
        check(actual[1:] == base[1:], "output instructions, object or shared statistics changed")
        reference = bytearray(base[0])
        check(any(reference[OFFSET:OFFSET+SIZE]), "missing offsets")
        if expect_zero:
            reference[OFFSET:OFFSET+SIZE] = bytes(SIZE)
        check(actual[0] == reference, "selective result or restoration")
        stats = actual[-1][STATS-SHARED:STATS-SHARED+140]
        if kept is None:
            # Check the cache inputs while the simulated destination is zero.
            check(ref.luscaches() == trial.luscaches(), "LUS cache inputs changed")
            kept = stats
        check(stats == kept, "statistics drift")
    print(f"group {group}, Sloper {sloper}: 9 paired events, 35/35, 260/260, 13 x 200 words")


def replay_control(d, vendor, mini, group):
    # Deliberately reproduce a separate ADCL replay with retained BLSP rows.
    # The same original A is reaccepted. This is NOT an output-only operation.
    t = Reload(d, vendor, mini, group, 1)
    good = t.event("full", True)
    first = list(t.p.requests)
    t.p.requests.clear()
    check(t.p.parse(mini) == 1 and len(t.p.failures) == 260, "replay control")
    check([b for b, *_ in t.p.requests] == [47, 55, 55] + [54]*260,
          "replay did not send the expected rows")
    check(t.m.mem_read(WORK, SIZE) == t.samples, "unexpected input change")
    # Readback keys always come from the original successful board upload.
    t.p.requests[:] = first
    t.source_writes.clear()
    lost = t.event("full", True, complete=False)
    check(good[0][OFFSET:OFFSET+SIZE] == lost[0][OFFSET:OFFSET+SIZE] == bytes(SIZE)
          and good[-1][0x6334:0x63C0] == lost[-1][0x6334:0x63C0], "replay statistics")
    print(f"Retained list control, group {group}: 35/35 but 0/260 LUS, bit 20 off, 0/200 new stores.")


def split_control(d, vendor, mini):
    # 1 -> 2: read and write biases differ. Test BOTH hypothetical relations
    # between the two control-word locations, without assuming a real alias.
    # Supply the same prior valid control word with Sloper off. Request on.
    results = []
    for separate in (False, True):
        seen = []
        for zero in (False, True):
            t = Reload(d, vendor, mini, 0, 1, separate=separate)
            m = t.m
            t.low.buffer[16:20] = (0x1103C).to_bytes(4, "little")
            put(m, STREAM+8, "II", 0, SHIFT)
            t.port.zero = zero
            t.r.call(0x2C3D40, OBJ, STREAM)
            gates = [v for a, v in t.outputs if a == BANK+SHIFT+16]
            check(t.low.reads == [(16, 4)] and gates == [0x11103C, 0x1103C if separate else 0x11103C],
                  "split control word")
            low = sorted(a for a, _ in t.outputs if a < OUTPUT+SHIFT)
            check(low == list(range(BANK+0x16B8, BANK+0x1740, 4)), "low array writes")
            zone = [a-BANK-SHIFT for a, _ in t.outputs if
                    BANK+SHIFT+OFFSET <= a < BANK+SHIFT+OFFSET+SIZE]
            check(sorted(zone) == sorted(DATA | PAD), "split offset writes")
            before = len(t.outputs)
            t.stat_reads.clear()
            run(m, 0x2C86AC, 0x2C8C84, x20=OBJ, x24=OBJ+0x2BE70, x0=STREAM, sp=STACK)
            stats = dict(t.outputs[before:])
            slots = [STATS+4*k+(SHIFT if k < 3 else 0) for k in range(35)]
            check(len(t.outputs)-before == 35 and set(stats) == set(slots), "split statistics")
            check(not t.source_writes and m.mem_read(WORK, SIZE) == t.samples, "split BCAL")
            readback(t.r, vendor, t.p.requests, full=True)
            seen.append((bytes(t.port.buffer), t.outputs, receiver_state(t.r), [stats[s] for s in slots]))
        original, filtered = seen
        check(original[1:] == filtered[1:] and any(original[0][OFFSET:OFFSET+SIZE])
              and filtered[0] == original[0][:OFFSET]+bytes(SIZE)+original[0][OFFSET+SIZE:],
              "split output difference")
        results.append(original)
    # Compare the ordered writes. In the distinct-window model the 34
    # array words written low are not mirrored into the upper window.
    trace_a, trace_b = (row[1] for row in results)
    check(results[0][2:] == results[1][2:] and len(trace_a) == len(trace_b)
          and [(x, y) for x, y in zip(trace_a, trace_b) if x != y] ==
          [((BANK+SHIFT+16, 0x11103C), (BANK+SHIFT+16, 0x1103C))],
          "alias choice affected additional writes")
    print("Split biases: all offsets use the write side. Bit 20 follows readback in both models.")


def audit(raw, vendor, saved=None):
    check(sha256(raw).hexdigest() == REFERENCE and sha384(vendor).hexdigest() == VENDOR,
          "expected public 26B123")
    d = raw[4096:]
    verify(d, {0x1A2A20: "ldr w8, [x21, #8]", 0x1A2A2C: "add w22, w8, w1",
               0x2C57D0: "ldr x0, [x20, #8]", 0x2C5824: "bl #0x1a29fc",
               0x2C58DC: "strb w8, [x20, #0x4e8]", 0x2C5C88: "str w2, [x9, w8, uxtw]"})
    sources = [fixture()[0]]
    if saved:
        sources.append(read_blob(saved/"A-original.adcl"))
    for i, mini in enumerate(sources):
        print("Local original (aggregate only)" if i else "Synthetic original")
        for group in (0, 2):
            for enabled in (0, 1):
                series(d, vendor, mini, group, enabled)
            replay_control(d, vendor, mini, group)
        split_control(d, vendor, mini)
    print("Only the simulated streams, cached source rows and recomputation were checked.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--apple", action="store_true")
    src.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN_IM4P"))
    p.add_argument("--pair", type=Path, help="read only A-original.adcl")
    args = p.parse_args()
    public = apple() if args.apple else tuple(p.read_bytes() for p in args.files)
    audit(*public, args.pair)
