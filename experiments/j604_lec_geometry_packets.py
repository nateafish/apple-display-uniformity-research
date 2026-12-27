"""Trace synthetic frame events through both Mapper and LTS in the M4 BLM.

Offline CPU execution only. Vector order, completion status, timing and
each data plane are supplied by the experiment, never by a display.
"""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path
from struct import pack

from j604_lec_m3_control import STAGED, dcp_file
from j604_lec_m4_pair import MANIFEST, SITES, apple_member, blm, images, source
from j604_lec_packet_lanes import (BLM, CTRL, LEC, PACKETS, PORT, RAM, READ, SPI,
                                   WRITE, Lane, get, programs)

# Geometries and row groups compared separately in j604_lec_address_spaces.
# Keys: rows, columns, first row count. Values: two lengths including headers.
SHAPES = {(36, 56, 20): (2243, 1795), (36, 56, 24): (2691, 1347),
          (40, 64, 22): (2819, 2307), (40, 64, 27): (3459, 1667)}
WORKER = 0x33B4
SAVED = tuple(0xCA000300+i for i in range(8))
TASK = RAM+0x6760
ACTIVE = RAM+0x689C
SLOT = RAM+0x6890
STAMP = 0x4029806C
TABLE = RAM+0x6730


class Events(Lane):
    def begin(self, shape, bits, single):
        h, w, split = shape
        m, s = self.cpu, self.state
        self.prepare(bits, single, split, geometry=(h, w), tail=(0x450000,)*6)
        assert get(m, RAM+0x6842, "4H") == (w, h, 2, 0)
        assert get(m, RAM+0x684a, "8H") == (0, split, *([0]*6))
        assert get(m, RAM+0x685a, "8H") == (split-1, h-1, *([69]*6))
        assert get(m, RAM+0x687c, "I") == (0x11000 | bits << 2,)
        # Complete the link between initialized Mapper and LTS contexts.
        self.go(0x5376, 0x3584, r4=RAM+0x8404, r5=RAM)
        self.go(0x3584, 0x35C4)
        assert get(m, s+0x34, "I") == (self.mapper,)
        assert get(m, self.mapper+0x1DC, "4I") == (1, 0, 1, 0)
        assert get(m, s-4, "I") == (0,)
        assert get(m, TASK, "I") == (1,)
        assert get(m, TABLE+16, "I") == (0x10367D,)
        assert get(m, TABLE+28, "I") == (0x1038B7,)
        # Established operation, after the one-time work of vector 102.
        m.mem_write(RAM+0x8412, b"\x01")
        self.put(0x40298020, 4)
        self.put(0x4029804C, 0x1FF00 << 3)
        self.put(PORT+0x1650, 3 << 4)
        self.put(PORT+0x165C, 0x2256)
        self.put(PORT+0x1668, 0x152)
        self.put(PORT+0x1BC, *SAVED)

    def notify(self, vector):
        m = self.cpu
        self.events.clear()
        self.put(STAMP, 1000+vector)
        self.interrupt(vector)
        offset = vector-98
        dest, bit = divmod(offset, 32)
        assert dest in (0, 1)
        ack = (WRITE, PORT+0x20+8*dest, 4, 1 << bit)
        assert self.events[-1] == ack
        assert get(m, RAM+0x1498+4*(vector-57), "I") == (1000+vector,)
        if vector == 144:
            assert get(m, self.state-4, "I") == (0,)
            assert self.events[:-1] == [(READ, PORT+0x1BC+4*i, 4, None) for i in range(8)]
            assert get(m, self.state+0x38, "8I") == SAVED
        else:
            assert 102 <= vector < 142
            assert get(m, self.state-4, "I") == (1,)
            if vector % 2 == 0:
                assert get(m, self.mapper+0x1DC, "4I") == (1, 0, 1, 1)
            else:
                assert get(m, self.mapper+0x1DC, "4I") == (1, 1, 1, 6)
        return tuple(self.events[:-1])

    def pending(self):
        # A real LTS dispatch while the Mapper job owns the common slot.
        m = self.cpu
        assert get(m, SLOT, "I") == (0x102E2F,) and get(m, ACTIVE, "B") == (1,)
        before = tuple(self.events)
        self.go(WORKER)
        assert tuple(self.events) == before
        assert get(m, TASK, "I") == get(m, self.state-4, "I") == (1,)
        assert get(m, SLOT, "I") == (0x102E2F,) and get(m, ACTIVE, "B") == (1,)

    def collect(self, bits, *, first=True):
        m, s = self.cpu, self.state
        assert get(m, ACTIVE, "B") == (0,)
        assert get(m, PORT+0x1BC, "8I") == (0x8000,)*8
        self.events.clear()
        self.go(WORKER)
        assert get(m, PORT+0x1BC, "8I") == tuple(x & 65535 for x in SAVED)
        assert get(m, TASK, "I") == (2,) and get(m, s-4, "I") == (0,)
        assert get(m, SLOT, "I") == (0x1034A1,) and get(m, ACTIVE, "B") == (1,)
        assert get(m, PORT+0x200, "2I") == get(m, s+0xFC, "2I")
        assert get(m, PORT+0x6C, "I") == (0x11,)
        assert self.events[-1] == (WRITE, PORT+0x68, 4, 1)
        controls = [v for k, a, _, v in self.events if k == WRITE and a == CTRL]
        assert len(controls) == 6 and all(v & 60 == bits << 2 for v in controls)
        self.put(PORT+0x30, 1 << 12)
        self.put(STAMP, 2000)
        self.interrupt(84)
        assert get(m, TASK, "I") == get(m, s-4, "I") == (2,)
        assert get(m, ACTIVE, "B") == (0,)
        assert get(m, RAM+0x1500, "I") == (2000,)
        assert get(m, s+0x1D, "2B") == (1, 1)
        assert get(m, s+0x30, "B") == (int(first),)
        return tuple((k, a, n, v & ~60 if a == CTRL and k == WRITE else v)
                     for k, a, n, v in self.events)

    def tick(self, i):
        self.go(WORKER)
        last = i == self.height-1
        assert get(self.cpu, TASK, "I") == (1 if last else 2,)
        assert get(self.cpu, self.state-4, "I") == (0 if last else 2,)

    def frame(self, shape, single, bits, first):
        h, w, split = shape
        m = self.cpu
        self.begin(shape, bits, single)
        total = h*w
        data = pack(f">{total}H", *range(0x8000, 0x8000+total))
        cut = 2*w*split
        pieces = (data,) if single else (data[:cut], data[cut:])
        expected = (3+2*total,) if single else SHAPES[shape]
        out = [self.notify(144)]
        for i, fragment in enumerate(pieces):
            out.append(self.notify(first+i))
            out.append(self.submit(bits, single, split, 1-i, 1, 2, fragment, pending=self.pending))
            offset = 4096*(1-i)*(1-single)
            assert get(m, PORT+0x6F4, "II") == (expected[i] << 16, offset)
            assert get(m, SPI+0x210, "II") == (1+expected[i], 0)
        out.append(self.collect(bits))
        self.rows(tuple(range(1024, 1024+total)), tick=self.tick)
        assert get(m, CTRL, "I")[0] & 60 == bits << 2
        for i, fragment in enumerate(pieces):
            origin = PACKETS+4096*(1-i)*(1-single)+3
            assert m.mem_read(origin, len(fragment)) == fragment
        return tuple(out)


def compare(first, last, single):
    def delta(x, y):
        assert [t[:3] for t in x] == [t[:3] for t in y]
        return [a for (k, a, n, v), (_, _, _, w) in zip(x, y, strict=True) if v != w]

    seq = [delta(x, y) for x, y in zip(first, last, strict=True)]
    lengths = [SPI+0x210, PORT+0x6F4]
    join = [PORT+0x204]
    if single:
        assert seq == [[], [], join+lengths, join]
    else:
        assert seq == [[], [], lengths, [], [PACKETS]+lengths, join]


def engine(decoded):
    contents = set()
    for name, raw in decoded.items():
        assert sha256(raw).hexdigest() == source(name)["sha256"]
        parts = list(programs(name, LEC, raw))
        contents.add(blm(raw, parts))
    assert len(contents) == 1
    raw = decoded["t8132dcp.im4p"]
    b, = [b for _, _, sp, _, _, b in programs("M4", LEC, raw) if sp == BLM]
    return Events(raw, b)


def audit(decoded):
    o = engine(decoded)
    stats, traces = Counter(), {}
    for shape, single in product(SHAPES, (0, 1)):
        ref = None
        for vector, bits in product(range(102, 142, 2), range(16)):
            trial = o.frame(shape, single, bits, vector)
            if ref is None:
                ref = trial
            assert trial == ref
            stats["statistics"] += 1
            stats["busy"] += 2-single
            stats["rows"] += shape[0]
            stats["samples"] += shape[0]*shape[1]
        traces[shape, single] = ref
        print(shape, "one packet" if single else "two packets", "20 groups x 16 values")
    for single in (0, 1):
        compare(traces[(36, 56, 20), single], traces[(40, 64, 27), single], single)
    assert stats == dict(statistics=2560, busy=3840, rows=97280, samples=5857280)
    print(dict(stats), "Emulated notifications and placeholder data only.")


def main():
    if not __debug__:
        raise ValueError("use assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true", help="existing staged 26D5036l")
    group.add_argument("--file", type=Path, help="decoded 26D5036l")
    group.add_argument("--files", type=Path, help="same layout as j604_lec_m4_pair")
    group.add_argument("--apple", action="store_true", help="public 26D5036g members in RAM")
    args = parser.parse_args()
    if args.file or args.staged:
        raw = args.file.read_bytes() if args.file else dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
        assert sha256(raw).hexdigest() == STAGED
        audit({"t8132dcp.im4p": raw})
        return

    def read(spec):
        return apple_member(spec) if args.apple else (args.files / spec["member"]).read_bytes()

    audit(images(read(MANIFEST), {name: read(source(name)) for name in SITES}))


if __name__ == "__main__":
    main()
