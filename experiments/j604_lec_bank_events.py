"""Follow four consecutive J604 BLM jobs from group events to both statistics.

Only pinned DCP programs and synthetic calibration, events and data in RAM.
No real frame measurement. Neither hardware outputs nor events are inferred.
"""
import argparse
from hashlib import sha256, sha384
from itertools import product
from pathlib import Path
from struct import pack

from j604_lec_done_rows import (COEFF, HISTORY, WINDOWS, WORDS, columns,
                                contribution, inputs)
from j604_lec_geometry_packets import Events
from j604_lec_m3_control import REFERENCE, STAGED, VERSIONS, apple, dcp_file
from j604_lec_packet_lanes import (BLM, CTRL, DATA, LEC, LTS, N, PACKETS, PORT,
                                   RAM, READ, WRITE, get, programs, uc)

INDEX = PORT+0x60
STRIDE = 0x2BC0
CACHE = RAM+0x6840
MARKS = pack(f">{N}H", *range(0x8000, 0x8000+N))
BANKS = tuple(tuple((k << 18) + 107*i for i in range(N)) for k in range(4))
TOTALS = tuple(map(sum, BANKS))
assert max(map(max, BANKS)) < 2**21 and len(set(TOTALS)) == 4
SCHEDULE = ((75, 144, 102), (144, 102, 75), (144, 102), (144, 102))


class Series(Events):
    def __init__(self, raw):
        body, = [b for _, _, sp, _, _, b in programs("J604", LEC, raw) if sp == BLM]
        super().__init__(raw, body)
        self.touches = []
        self.cpu.mem_map(PORT+0x4000, 0x1D000, uc.UC_PROT_READ)
        for lo, hi in WINDOWS:
            self.cpu.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE,
                              self.watch, begin=lo, end=hi-1)
        self.cpu.ctl_flush_tb()

    def watch(self, m, kind, addr, n, v, _):
        self.touches.append((kind, addr, n))

    def go(self, offset, *args, **kw):
        if offset == self.cache:
            self.put(INDEX, 0x51980000 | self.initial)
            self.put(COEFF, *self.coeff)
            for (lo, hi), buf in zip(WINDOWS, self.arrays, strict=True):
                assert hi-lo == len(buf)
                self.cpu.mem_write(lo, buf)
        super().go(offset, *args, **kw)

    def open_series(self, split, single, bits, arrays, coeff, initial):
        self.arrays, self.coeff, self.initial = arrays, coeff, initial
        self.touches.clear()
        self.begin((36, 56, split), bits, single)
        assert get(self.cpu, self.state+0x10, "I") == (initial,)
        assert get(self.cpu, CACHE, "H") == (0,)
        assert get(self.cpu, RAM+0x672C, "B") == (1,)
        for k, values in enumerate(BANKS):
            self.put(DATA+STRIDE*k, *(v | 0xA5A00000 for v in values))

    def notifications(self, sequence, sample, expected, refresh):
        m, a = self.cpu, self.mapper
        self.put(INDEX, 0xC8140000 | sample)
        self.events.clear()
        for v in sequence:
            self.interrupt(v)
        gates = [(k, p, n, v) for k, p, n, v in self.events if p in (INDEX, PORT+0x54)]
        pair = [(READ, INDEX, 4, None), (WRITE, PORT+0x54, 4, 0x10001)]
        assert gates == (pair if refresh else [])
        assert get(m, CACHE, "H") == (expected,)
        assert get(m, a+0x1E4, "2I") == (1, 1)
        assert get(m, self.state-4, "I") == (int(144 in sequence),)
        return tuple(self.events)

    def pending(self):
        super().pending()
        # The pending attempt has copied the snapshot before discovering
        # the busy Mapper slot. It has not taken a new hardware sample.
        assert get(self.cpu, self.state+0x10, "I") == (self.chosen,)

    def read_rows(self, expected, history):
        m, s = self.cpu, self.state
        assert get(m, s+0x58, "2H") == (1331, 1331)
        m.mem_write(LTS, pack(f">{N}H", *WORDS))
        self.history.clear()
        self.events.clear()
        for i in range(36):
            self.tick(i)
        assert len(self.events) == 2*N
        assert self.events[::2] == [(READ, DATA+STRIDE*self.chosen+4*i, 4, None) for i in range(N)]
        assert self.events[1::2] == [(READ, LTS+4*(i//2), 4, None) for i in range(N)]
        assert get(m, s+0x28, "Q") == (TOTALS[self.chosen],)
        assert get(m, s+0x168, "Q") == (expected,)
        assert get(m, HISTORY, f"{N}I") == history
        assert self.history == [(HISTORY+4*i, 4, v) for i, v in enumerate(history)]
        assert get(m, COEFF, "35I") == self.coeff

    def four(self, split, single, bits, offset, arrays, coeff, reference):
        m = self.cpu
        initial = (offset+2) % 4
        self.open_series(split, single, bits, arrays, coeff, initial)
        cut = split*112
        pieces = (MARKS,) if single else (MARKS[:cut], MARKS[cut:])
        series = []
        for t, sequence in enumerate(SCHEDULE):
            sample = (offset+3-t) % 4
            self.chosen = (offset+(3 if t < 2 else 1)) % 4
            out = [self.notifications(sequence, sample, self.chosen, t in (0, 2))]
            assert get(m, self.mapper+0x1EE, "B") == (int(t == 1),)
            # Change the live index again before any Mapper/LTS submission.
            self.put(INDEX, 0x1C0C0000 | ((self.chosen+1) % 4))
            for i, piece in enumerate(pieces):
                if i:
                    self.interrupt(103)
                out.append(self.submit(bits, single, split, 1-i, 1, 2, piece, pending=self.pending))
            assert get(m, RAM+0x672C, "B") == (0,)
            assert get(m, self.mapper+0x48, "I") == (0,)
            first = PACKETS+4096*(1-single)
            assert get(m, first, "3B") == (60, 192 if single or not t else 128, 128)
            out.append(self.collect(bits, first=t == 0))
            assert all(p != INDEX for trace in out[1:] for _, p, _, _ in trace)
            assert get(m, self.state+0x10, "I") == (self.chosen,)
            total, increments = reference
            self.read_rows(total, tuple(((t+1)*v) & 0xFFFFFFFF for v in increments))
            for i, piece in enumerate(pieces):
                pos = PACKETS+4096*(1-single)*(1-i)+3
                assert m.mem_read(pos, len(piece)) == piece
            assert get(m, CTRL, "I")[0] & 60 == bits << 2
            series.append(tuple(out))
        assert not self.touches
        for (lo, hi), buf in zip(WINDOWS, arrays, strict=True):
            assert m.mem_read(lo, hi-lo) == buf
        return tuple(series)


def gate_cases(o, arrays, coeff):
    # Only event routing, no task launches. Exercise every adjacent group.
    count = 0
    trials = [(75, 102), (75, 144, 102), (144, 102), (144, 102, 75)]
    trials.extend((144, i, 102) for i in range(75, 83))
    for split, single, bits, sequence in product((20, 24), range(2), range(16), trials):
        o.open_series(split, single, bits, arrays, coeff, 2)
        refresh = sequence in ((75, 144, 102), (144, 75, 102))
        ops = o.notifications(sequence, 3, 3 if refresh else 0, refresh)
        flags = get(o.cpu, o.mapper+0x1EE, "8B")
        assert flags == tuple(int(v in sequence and not refresh) for v in range(75, 83))
        assert get(o.cpu, o.state+0x10, "I") == (2,)
        assert [v for typ, a, _, v in ops if typ == WRITE and a == PORT+0x18] == [
            1 << (v-72) for v in sequence if 75 <= v < 83]
        assert not o.touches
        count += 1
    assert count == 768
    return count


def expected(coeff):
    terms = [contribution(x, 1331, coeff) for x in WORDS]
    return sum(t for t, _ in terms), tuple(4*u for _, u in terms)


def audit(raw, vendor=None):
    key = sha256(raw).hexdigest()
    assert key in VERSIONS
    if key == REFERENCE:
        assert vendor is not None and sha384(vendor).hexdigest() == columns.VENDOR
    else:
        assert key == STAGED and vendor is None
    a, b, before, after = inputs(raw, vendor, columns.fixture()[0])
    assert [i for i in range(35) if before[i] != after[i]] == [0, 1]
    old, new = expected(before), expected(after)
    assert old[0] != new[0] and old[1] != new[1]
    o = Series(raw)
    cases = gate_cases(o, a, before)
    series = 0
    for split, single, rotation in product((20, 24), range(2), range(4)):
        ref = None
        for arrays, bits in product((a, b), range(16)):
            current = o.four(split, single, bits, rotation, arrays, before, old)
            if ref is None:
                ref = current
            assert current == ref
            series += 1
        # This comparison retains equal port logs, while the independently
        # verified second total and history now follow *new*, not *old*.
        assert o.four(split, single, 15, rotation, b, after, new) == ref
    assert series == 512
    print(VERSIONS[key][0], cases, "gate cases,", 4*series, "consecutive tasks in groups of four,",
          "64 coefficient controls. Four synthetic banks, no LEC emulation.")


def main():
    if not __debug__:
        raise ValueError("use assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--apple", action="store_true", help="public 26B123 DCP and board data")
    group.add_argument("--file", type=Path, help="decoded 26D5036l")
    group.add_argument("--files", nargs=2, type=Path, metavar=("DCP_26B123", "J604_DVEN"))
    args = parser.parse_args()
    if args.file or args.staged:
        raw = args.file.read_bytes() if args.file else dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
        audit(raw)
    else:
        pair = apple() if args.apple else tuple(p.read_bytes() for p in args.files)
        audit(*pair)


if __name__ == "__main__":
    main()
