"""Can summaries distinguish one transition from 59 in an interval?

Inputs to Mapper, LTS, the LAS accumulator and the zone formatter are
deliberately matched. This does not identify a hardware sample point.
No device calls. The 60 rounds are jobs, not a measured duration.
"""
import argparse
from hashlib import sha256, sha384
from pathlib import Path
from struct import pack

from j604_lec_current_reports import (
    AUX, CLOCK, CURRENT, STORED, SHARED, Joint, REFERENCE, STAGED, scaling, uc,
)
from j604_lec_joint_queue import (
    COEFF, CTRL, DEPTH, HISTORY, N, PACKETS, RAM, RETAINED, SAVED, TOTALS, columns,
    contribution, get, sources,
)
from j604_lec_las_history import setup
from j604_lec_zone_format import formatter

STEP = 4
PERIOD = 240//STEP


def spatial(grouping):
    # Checkerboards of abstract positive codes. The first two positions are
    # paired in the same region. Keep the high byte of the first code fixed.
    a, b = [], []
    for k in range(N):
        y, x = divmod(k, 56)
        pair = (1024, 1279 if k < 2 else 8191)
        a.append(pair[(x+y) % 2])
        b.append(pair[1-(x+y) % 2])
    for region in (*grouping.groups, grouping.special):
        assert sorted(a[k] for k in region) == sorted(b[k] for k in region)
    assert all(x != y for x, y in zip(a, b)) and a[0] >> 8 == b[0] >> 8
    return tuple(a), tuple(b)


class Observation:
    def __init__(self, raw, vendor):
        self.o = Joint(raw, vendor)
        grid = self.o.grid
        grid.m.mem_map(SHARED+0x2000, 0x2000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        self.factor, divisor = scaling(grid, 9)
        assert divisor == 9
        self.codes = spatial(grid)
        self.data = [pack(">2016H", *row) for row in self.codes]
        n = "26B123" if vendor else "26D5036l"
        layout, _ = setup(n, raw[4096:])
        self.apply, self.read, self.reset, _ = layout(36, 56)
        _, self.zone = formatter(n if vendor else "t8132dcp.im4p", raw)

    def run(self, order, bits, zero):
        assert len(order) == PERIOD and set(order) == {0, 1}
        o, factor = self.o, self.factor
        o.start_pair(bits, zero, False)
        cpu, w = o.cpu, o.put
        w(RAM+0xd7c, 9)
        w(RAM+0x36fc, 10, 1, 1, factor)
        o.go(0x410a, 0x4120)
        terms = [tuple(contribution(x, 1331, o.coeff) for x in row) for row in self.codes]
        totals = [sum(t for t, _ in row) for row in terms]
        assert totals[0] == totals[1] > 0
        history = [0]*N
        reports, snapshots = [], {}
        for j, state in enumerate(order):
            w(CLOCK, (j+1)*10*64, 0)
            o.launch(STEP, self.data[state], RETAINED if j else SAVED, j == 0)
            # The zone formatter takes an independent copy of the synthetic
            # bytes. No read request or observation of an actual producer.
            payload = bytes(cpu.mem_read(PACKETS+3, 2*N))
            assert payload == self.data[state]
            if j in (0, 29, 59):
                snapshots[j] = self.zone(payload)
                assert snapshots[j] == self.codes[state]
            if j+1 == PERIOD:
                assert get(cpu, o.mapper+0x200, "I") == (0,)
                for k in range(39):
                    if k == 36:
                        o.interrupt(147)
                    o.sweep()
                assert get(cpu, DEPTH, "3I") == (2, 0, 2)
                o.dequeue(0, 0, 2)
                o.dequeue(1, 1, 2)
            else:
                for i in range(36):
                    o.tick(i)
                assert get(cpu, o.mapper+0x200, "I") == ((j+1)*STEP,)
                assert get(cpu, DEPTH, "3I") == (0, 0, 0)
            for k, (_, inc) in enumerate(terms[state]):
                history[k] += STEP*inc
            assert get(cpu, HISTORY, "2016I") == tuple(history)
            assert get(cpu, STORED, "Q") == (totals[state],)
            assert get(cpu, o.state+0x28, "Q") == (TOTALS[0],)
            if not j:
                o.go(0x765c, r0=AUX)
                assert get(cpu, CURRENT, "I") == (0,)
            o.go(0x765c, r0=AUX)
            count, = get(cpu, CURRENT, "I")
            assert count == ((totals[state]*factor >> 18) & 0xffffffff)
            reports.append(count)
        assert len(set(reports)) == 1 and reports[0] > 0
        assert get(cpu, RAM+0xc44, "2I") == (1, 1)
        assert get(cpu, CTRL, "I")[0] & 60 == bits << 2
        assert get(cpu, COEFF, "35I") == o.coeff and not o.touches
        # Give the consumer exactly the last code sheet at the one LAS event.
        # This is a sampling hypothesis, not an emulation of DMA.
        self.reset((0,)*N)
        self.apply(self.codes[order[-1]], 0)
        latest = self.read()
        assert latest == self.codes[order[-1]]
        summary = o.grid.words(history, 0xa5, 240)
        assert summary == o.grid.reference(history, 240)
        o.grid.receipt(summary)
        return o.trace.copy(), reports, tuple(history), summary, latest, snapshots


def audit(raw, vendor=None):
    assert sha256(raw).hexdigest() == (REFERENCE if vendor else STAGED)
    if vendor:
        assert sha384(vendor).hexdigest() == columns.VENDOR
    obj = Observation(raw, vendor)
    slow, fast = (0,)*30+(1,)*30, (0, 1)*30
    assert [sum(x != y for x, y in zip(t, t[1:])) for t in (slow, fast)] == [1, 59]
    assert sum(x != y for x, y in zip(slow, fast)) == 30
    reference = obj.run(slow, 15, False)
    assert len(reference[0]) == 255643
    assert reference[4] == obj.codes[1]
    assert all(x != y for x, y in zip(obj.codes[0], obj.codes[1]))
    trials = 1
    # Keep the same table and all four bits for the first comparison.
    # Repeat with simulated bit contrasts. These do not create the motion.
    for bits, zero in [(15, False), (14, False), (13, False), (11, False), (7, False),
                       (0, False), (15, True)]:
        row = obj.run(fast, bits, zero)
        assert reference[:5] == row[:5]
        assert all(reference[5][j] == row[5][j] for j in (0, 59))
        assert all(x != y for x, y in zip(reference[5][29], row[5][29]))
        trials += 1
        del row
    # Change the balance by exactly one job, keeping the same last sheet.
    row = obj.run((0,)*31+(1,)*29, 15, False)
    assert reference[:2] == row[:2] and reference[3:] == row[3:]
    assert all(x != y for x, y in zip(reference[2], row[2]))
    del row
    # Hold the balance, change the last sheet and its LAS sample.
    row = obj.run((1, 0)*30, 15, False)
    assert reference[:4] == row[:4]
    assert all(x != y for x, y in zip(reference[4], row[4]))
    assert row[5][59] == obj.codes[0]
    trials += 2
    assert trials == 10
    print("26B123" if vendor else "26D5036l", trials, "sequences of 60 jobs.",
          "1 vs 59 transitions: equal totals and final histories, distinct job 30.")
    print("Changing balance or the last sheet detected. Matched inputs only, no observed panel behavior.")


def main():
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--files", type=Path, help="directory with 26B123.dcp and 26B123.dven")
    args = parser.parse_args()
    args.file = None
    if args.staged:
        audit(sources(args)[0][2])
    else:
        audit((args.files / "26B123.dcp").read_bytes(), (args.files / "26B123.dven").read_bytes())


if __name__ == "__main__":
    main()
