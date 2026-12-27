"""Replay LTS and LAS on the same M3 scheduler in private RAM.

The arrival times, non-running callbacks and input labels are controlled.
No DMA engine, system requests, hardware register access or optical test.
"""
import argparse
from collections import Counter
from hashlib import sha256, sha384
from pathlib import Path
from struct import pack

from j604_lec_bank_events import (
    WORDS, COEFF, CTRL, HISTORY, LTS, N, PACKETS, PORT, RAM, REFERENCE, STAGED, TOTALS,
    Series, columns, contribution, get, inputs,
)
from j604_lec_geometry_packets import ACTIVE, SAVED, SLOT, TASK
from j604_lec_las_queue import CADENCE, descriptor
from j604_lec_lts_grid import Grid
from j604_lec_register_sources import sources

QUEUE = RAM+0x68d0
DEPTH = QUEUE+0x190
LAS, FLAG = RAM+0x6794, RAM+0x6df4
SCALING = PORT+0x1bc
RETAINED = tuple(v & 65535 for v in SAVED)
AFTER_LAS = (0x8000, 0x8000)+(0,)*6
ORDER = {"early": (0,), "middle": (0, 1), "late": (1, 0)}


class Joint(Series):
    def __init__(self, raw, vendor):
        self.trace = []
        super().__init__(raw)
        name = "26B123" if vendor else "26D5036l"
        self.grid = Grid(raw, 5)
        self.descriptors = (descriptor(name, raw[4096:])(36, 56, 0x201abcde000),
                            self.grid.descriptor)
        self.tables = inputs(raw, vendor, columns.fixture()[0])

    def record(self, m, k, p, n, v, ctx):
        super().record(m, k, p, n, v, ctx)
        k, p, n, value = self.events[-1]
        if p == CTRL and value is not None:
            assert value & 60 == self.bits << 2
            value &= ~60
        self.trace.append((k, p, n, value))

    def start_pair(self, bits, zero, recompute):
        self.bits = bits
        self.chosen = 0
        m = self.cpu
        self.trace.clear()
        self.open_series(20, 1, bits, self.tables[zero], self.tables[2+recompute], 0)
        flags = get(m, RAM+0xc34, "I")[0] | 256
        self.put(RAM+0xc34, flags)
        self.put(RAM+0xc40, 0xf000f0, 0, 0, 5)
        for a, words in zip((0x960, 0x970), self.descriptors):
            self.put(PORT+a, *words)
        # Register LTS and LAS through their actual registration code.
        self.go(0x35b8, 0x35ce, r9=self.state, r0=flags)
        self.go(0x53a0, 0x53b2, r4=RAM+0x8404, r5=RAM)
        assert get(m, RAM+0x8618, "6I") == (0, 0, 0, 0x103d11, 0x1033e1, 0)
        assert get(m, CTRL, "I")[0] & 60 == bits << 2

    def sweep(self):
        self.go(0x63ce, 0x64b4)  # one pass over the six slots, no waiting

    def launch(self, step, data, saved, first, ahead=False):
        m, s = self.cpu, self.state
        self.put(CADENCE, step)
        self.interrupt(144)
        assert get(m, s+0x38, "8I") == saved
        assert get(m, self.mapper+0x1f6, "B") == (1,)
        self.interrupt(102)
        assert get(m, self.mapper+0x1f6, "B") == (0,)
        self.submit(self.bits, 1, 20, 1, 1, 2, data, pending=self.pending)
        assert m.mem_read(PACKETS+3, 2*N) == data
        assert get(m, SCALING, "8I") == (0x8000,)*8
        if ahead:
            # Let LAS acquire the slot first. LTS has to wait one pass.
            self.sweep()
            assert get(m, LAS, "I") == (2,) and get(m, TASK, "I") == (1,)
            assert get(m, SCALING, "8I") == AFTER_LAS
            self.interrupt(147)
            self.sweep()
            assert get(m, DEPTH, "3I") == (1, 0, 1)
        else:
            # Let LTS acquire the slot before enabling the joint sweep.
            self.go(0x33b4)
        assert get(m, TASK, "I") == (2,) and get(m, ACTIVE, "B") == (1,)
        assert get(m, SLOT, "I") == (0x1034a1,)
        assert get(m, SCALING, "8I") == tuple(v & 65535 for v in saved)
        self.put(PORT+0x30, 1 << 12)
        self.interrupt(84)
        assert get(m, s-4, "I") == (2,) and get(m, ACTIVE, "B") == (0,)
        assert get(m, s+0x30, "B") == (int(first),)
        m.mem_write(LTS, data)

    def dequeue(self, which, index, total):
        m = self.cpu
        high, low, stride, size = self.descriptors[which]
        src, n, row, rows, callback = (
            (0x710000, 4032, 112, 36, 0x103da5) if not which else
            (0x7a7774, 8288, 224, 37, 0x10348b))
        assert get(m, QUEUE+40*index, "10I") == (
            which, src//4, n//2, row//2, rows, high, low//128, stride//128, size//128, callback)
        self.put(PORT+0x93c, 0)
        self.interrupt(73)
        assert get(m, PORT+0x944, "5I") == (src, high, low, stride, size)
        assert get(m, PORT+0x166c, "3I") == (n, row, rows)
        count, = get(m, RAM+0x414, "I")
        self.interrupt(148)
        assert get(m, DEPTH, "3I") == (total-index-1, index+1, total)
        assert get(m, FLAG if not which else self.state-4, "I") == (3,)
        self.sweep()
        assert get(m, RAM+0x414, "I") == (count+int(not which),)
        assert get(m, LAS if not which else TASK, "I") == (1,)
        assert get(m, FLAG if not which else self.state-4, "I") == (0,)

    def trial(self, step, delay, bits, zero, labels, recompute=False):
        assert 240 % step == 0 and 0 <= delay <= 38
        self.start_pair(bits, zero, recompute)
        m, s = self.cpu, self.state
        data = pack(f">{N}H", *labels)
        ahead = delay == 0
        scenario = "early" if delay < 36 else "middle" if delay == 36 else "late"
        order = ORDER[scenario]
        for j in range(240//step-1):
            self.launch(step, data, RETAINED if j else SAVED, not j)
            for i in range(36):
                self.tick(i)
            assert get(m, self.mapper+0x200, "I") == ((j+1)*step,)
            assert get(m, s+0x18, "IB") == ((j+1)*step, 0)
        self.launch(step, data, RETAINED, False, ahead)
        assert get(m, self.mapper+0x200, "I") == (0,)
        assert get(m, s+0x18, "I") == (240,)
        for j in range(39):
            if not ahead and j == delay:
                self.interrupt(147)
            self.sweep()
            assert get(m, s+8, "I") == (min(j+1, 36),)
        assert get(m, SCALING, "8I") == (RETAINED if ahead else AFTER_LAS)
        assert get(m, DEPTH, "3I") == (len(order), 0, len(order))
        assert get(m, s+0x18, "IB") == (240 if scenario == "early" else 0, 0)
        assert get(m, RAM+0xc44, "II") == (1, int(scenario != "early"))
        for i, which in enumerate(order):
            self.dequeue(which, i, len(order))
        elapsed = 240
        if scenario == "early":
            elapsed += step
            self.launch(step, data, RETAINED if ahead else AFTER_LAS, False)
            for _ in range(37):
                self.sweep()
            assert get(m, DEPTH, "3I") == (1, 1, 2)
            self.dequeue(1, 1, 2)
        assert get(m, RAM+0xc44, "II") == (1, 1)
        assert get(m, RAM+0x414, "I") == (1,) and get(m, RAM+0x218, "I") == (0x17a,)
        assert get(m, COEFF, "35I") == self.coeff and not self.touches
        assert get(m, s+0x28, "Q") == (TOTALS[0],)
        terms = [contribution(v, 1331, self.coeff) for v in labels]
        total = sum(a for a, _ in terms)
        assert get(m, s+0x168, "Q") == (total,)
        history = tuple(elapsed*b & 0xffffffff for _, b in terms)
        assert get(m, HISTORY-4, f"{N+1}I") == (elapsed, *history)
        # Supply only the 2016 entries and count. This translation to the
        # consumer row stride is a stated hypothesis, not a DMA emulation.
        summary = self.grid.words(history, 0xa5, elapsed)
        assert summary == self.grid.reference(history, elapsed)
        self.grid.receipt(summary)
        return self.trace.copy(), total, history, summary, elapsed


def relocated(grid, labels):
    result = list(labels)
    for group in [*grid.groups, grid.special]:
        ids = group if group == grid.special else tuple(k for k in group if k not in grid.special)
        for i, j in zip(ids, ids[1:]+ids[:1]):
            result[i] = labels[j]
    assert all(i != j for i, j in zip(result, labels))
    assert result[0] >> 8 == labels[0] >> 8
    return tuple(result)


def audit(raw, vendor=None):
    assert sha256(raw).hexdigest() == (REFERENCE if vendor else STAGED)
    if vendor:
        assert sha384(vendor).hexdigest() == columns.VENDOR
    o = Joint(raw, vendor)
    labels = tuple(range(1024, 1024+N))
    alt = relocated(o.grid, labels)
    totals = Counter()
    for delay in range(39):
        ref = o.trial(120, delay, 15, False, labels)
        totals["schedule"] += 1
        if delay not in (0, 35, 36, 37):
            continue
        for bits in range(16):
            for zero in (False, True):
                assert o.trial(120, delay, bits, zero, labels) == ref
                totals["fixed"] += 1
        other = o.trial(120, delay, 15, False, alt)
        assert ref[:2] == other[:2] and ref[3:] == other[3:]
        assert all(a != b for a, b in zip(ref[2], other[2]))
        totals["relocated"] += 1
    for step in (4, 60):
        for delay in (35, 36):
            a = o.trial(step, delay, 15, False, labels)
            b = o.trial(step, delay, 0, True, labels)
            assert a == b and a[-1] == (240+step if delay == 35 else 240)
            totals["step"] += 2
    # High-branch controls. Recomputing the two coefficients has input-
    # dependent effects. The summary may even round all results to zero.
    for values, different, channels in ((labels, 0, 0), (WORDS, 577, 6 if vendor else 10),
                                        (tuple(range(0xf800, 0xf800+N)), N, 0)):
        a = o.trial(120, 36, 15, False, values)
        assert a == o.trial(120, 36, 15, True, values)
        b = o.trial(120, 36, 15, True, values, True)
        assert a[0] == b[0] and (a[1] != b[1]) == bool(different)
        assert sum(i != j for i, j in zip(a[2], b[2])) == different
        assert sum(i != j for i, j in zip(a[3], b[3])) == channels
        if different == N:
            assert a[3] == b[3] == (0,)*54
        totals["coefficients"] += 3
    assert totals == dict(schedule=39, fixed=128, relocated=4, step=8, coefficients=9)
    print("26B123" if vendor else "26D5036l", sum(totals.values()), "paired-task trials", dict(totals))
    print("Recalculation changed 577 histories and", 6 if vendor else 10, "summary words on mixed labels.")
    print("Supplied events, common input labels, no hardware adoption or optical inference.")


def main():
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--files", type=Path, help="directory containing 26B123.dcp and 26B123.dven")
    args = parser.parse_args()
    args.file = None
    if args.staged:
        audit(sources(args)[0][2])
    else:
        audit((args.files / "26B123.dcp").read_bytes(), (args.files / "26B123.dven").read_bytes())


if __name__ == "__main__":
    main()
