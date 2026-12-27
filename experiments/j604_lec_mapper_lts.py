"""Compare the actual Mapper and LTS submitters on the same emulated BLM state.

All events and register contents are synthetic. No panel data, hardware access,
LEC model, real interrupt, SPI transfer, or assumption of physical timing.
"""
import argparse
from hashlib import sha256
from itertools import product
from pathlib import Path

from bcal_isolation import get
from j604_lec_m3_control import (
    CACHE, CODE, CTRL, MAPPER, PORT, RAM, STACK, VERSIONS, apple, check,
    dcp_file, reg, uc,
)
from j604_lec_shared_parameter import DEFAULTS, FIELDS
from j604_lec_zone_history import Rows, STATE

ACTIVE = RAM + 0x689C
SLOT = RAM + 0x6890
END = 0x8100
EIGHT = tuple(range(8))
MODES = ((1, 1), (0, 1), (0, 0))
MARKERS = tuple(0xCAFE0201 + 3*i for i in EIGHT)


def one(trace, offset):
    value, = [v for a, v in trace if a == offset]
    return value


class Handoff(Rows):
    def __init__(self, raw):
        super().__init__(raw)
        self.writes = []
        self.reads = []
        self.m.hook_add(uc.UC_HOOK_MEM_WRITE | uc.UC_HOOK_MEM_READ, self.port,
                        begin=PORT, end=PORT+0x3FFF)
        self.m.ctl_flush_tb()

    def port(self, cpu, kind, addr, n, v, _):
        assert n == 4
        if kind == uc.UC_MEM_WRITE:
            self.writes.append((addr-PORT, v))
        else:
            self.reads.append((cpu.reg_read(reg.UC_ARM_REG_PC)-CODE, addr-PORT))

    def call(self, start, arg=0):
        self.run(start, END, r0=arg, lr=(CODE+END) | 1, sp=STACK)

    def take(self, bits):
        trace = tuple(self.writes)
        self.writes.clear()
        controls = [v for a, v in trace if a == CTRL-PORT]
        assert len(controls) == 6 and all(v & 60 == bits << 2 for v in controls)
        assert trace[-1] == (0x68, 1)
        return tuple((a, v & ~60 if a == CTRL-PORT else v) for a, v in trace)

    def pair(self, bits, split, mode, advance, timer, lac, sloper, mark=False):
        single, phase = mode
        m, w, run = self.m, self.put, self.run
        m.mem_write(PORT, bytes(0x4000))
        m.mem_write(0x406E8000, bytes(0x24000))
        # Only submissions. The 35 LTS conversion parameters are not needed.
        self.init(bits, (0,)*35, 1, 1, split)
        w(RAM+0xC34, (single << 19) | (1 << 9) | (1 << 15) | (timer << 14))
        w(CTRL, 0x11000 | bits << 2 | sloper << 20 | lac << 6)
        run(0x9E0, 0xA16, r4=CACHE, r5=CTRL, r6=0)
        run(0xA16, 0xA64)
        for o, v in zip(FIELDS, DEFAULTS):
            w(RAM+o, v)
        w(0x40298040, 0x123 << 12)
        # Single or dual phase. The PL/RXTC prepasses are off in this fixture.
        run(0x26DE, 0x2802, r0=RAM+0x8404, sp=STACK)
        run(0x5376, 0x3584, r4=RAM+0x8404, r5=RAM, sp=STACK)
        run(0x3584, 0x35C4)
        assert get(m, STATE+0x34, "I") == (MAPPER,)
        assert get(m, MAPPER+0x20, "HHI") == (0x8000, 0x8000, 2)
        assert get(m, MAPPER+0x1D8, "B") == (single,)
        if advance:
            self.call(0x3066, 2)
        groups = tuple(get(m, MAPPER+0x4C+48*i, "HH") for i in EIGHT)
        assert groups[:2] == ((advance, 2), (0, 1+single*advance))

        self.writes.clear()
        assert get(m, ACTIVE, "B") == (0,)
        run(0x1B1A, 0xE3E, r0=MAPPER, r1=phase, sp=STACK)
        mapper = self.take(bits)
        assert get(m, SLOT, "I") == (0x102E2F,)
        assert get(m, ACTIVE, "B") == (1,)
        # The callback expects phase entry 1 with state 4. Supply just the
        # matching state field. Use the saved Thumb address minus the text gap.
        assert get(m, MAPPER+0x1DC+8*phase, "I") == (1,)
        w(RAM+0x66BC+0x10+4, 4)
        self.call(0x2E02)
        assert get(m, MAPPER+0x1E0+8*phase, "I") == (4,)
        assert get(m, ACTIVE, "B") == (0,)

        if mark:
            w(PORT+0x1BC, *MARKERS)
        snapshot = get(m, PORT+0x1BC, "8I")
        assert snapshot == (MARKERS if mark else (0x8000,)*8)
        self.reads.clear()
        self.call(0x3066, 0)
        assert [a for pc, a in self.reads if pc == 0x3620] == [0x1BC+4*i for i in EIGHT]
        assert get(m, STATE+0x38, "8I") == snapshot
        assert get(m, STATE+0x148, "8H") == tuple(i for i, _ in groups)
        w(0x40298020, 4)
        w(0x4029804C, 0x1FF00 << 3)
        w(PORT+0x1650, 3 << 4)
        w(PORT+0x165C, 0x2256)
        w(PORT+0x1668, 0x152)
        self.call(0x3066, 2)
        extra = tuple(self.writes)
        self.writes.clear()
        assert extra == ((0x154C, 0x11111111), (0x1550, 0x11111111)) + (
            ((0x724, 0x56), (0x72C, 0x152)) if lac else ())
        assert get(m, MAPPER+0x1D4, "I") == (3 if sloper else 1,)
        assert get(m, RAM+0x6C80, "I") == (1,)
        run(0x3650, 0xE3E, sp=STACK)
        lts = self.take(bits)
        assert get(m, SLOT, "I") == (0x1034A1,)
        assert get(m, ACTIVE, "B") == (1,)
        assert tuple(one(lts, 0x1BC+4*i) for i in EIGHT) == tuple(x & 65535 for x in snapshot)
        return mapper, lts, extra


def compare(mapper, lts, split, mode, advance, timer, sloper, mark):
    single, phase = mode
    # Compare every port write in sequence, including repeated writes.
    assert len(mapper) == len(lts) == 78 + 2*timer
    assert [a for a, v in mapper] == [a for a, v in lts]
    mask = 0x11 if single else 1 << (4*(1-phase))
    expected = {
        0x200: (3 if single else 0x1003, 0x5000),
        0x204: (3 + (112*split if single else 0), 0x5000+112*split),
        0x6C: (mask, 0x11),
        0x1644: (mask*sloper, 0),
        0x70: (16*advance+2, 16*advance+1),
        0x74: (1+advance*single, 1),
    }
    for i in EIGHT:
        if i >= 2:
            expected[0x70+4*i] = (0, 1)
        expected[0x1BC+4*i] = (0x8000, (MARKERS[i] & 65535) if mark else 0x8000)
    for a, pair in expected.items():
        assert (one(mapper, a), one(lts, a)) == pair
    if timer:
        assert (one(mapper, 0x14EC), one(lts, 0x14EC)) == (0, 0x1FF00)
    # In RAM, the two stores to +0x90 can see the previous job's last value.
    for trace, expected90 in ((mapper, (2, 3)), (lts, (3, 3))):
        assert tuple(v for a, v in trace if a == 0x90) == (expected90 if timer else (0, 0))
    allow = set(expected) | {0x90, 0x14EC}
    assert all(a in allow or u == v for (a, u), (_, v) in zip(mapper, lts))
    assert one(mapper, 0x220) == one(lts, 0x220) == 0


def audit(raw):
    key = sha256(raw).hexdigest()
    check(__debug__ and key in VERSIONS, "need pinned J604 image and assertions")
    h = Handoff(raw)
    count = 0
    for split, mode, step, timer, lac, slope in product((20, 24), MODES, *([range(2)]*4)):
        ref = None
        for bits in range(16):
            result = h.pair(bits, split, mode, step, timer, lac, slope)
            compare(*result[:2], split, mode, step, timer, slope, False)
            if ref is None:
                ref = result
            assert ref == result
            count += 1
        marked = h.pair(15, split, mode, step, timer, lac, slope, True)
        compare(*marked[:2], split, mode, step, timer, slope, True)
        assert ref[0] == marked[0] and ref[2] == marked[2]
        assert [a for (a, v), (_, z) in zip(ref[1], marked[1]) if v != z] == [
            0x1BC+4*i for i in EIGHT]
    assert count == 1536
    print(VERSIONS[key][0], "1536 Mapper/LTS pairs and 96 marker pairs.")
    print("Checked 78/80 writes per job. Six CTRL stores preserve the nibble in each.")
    print("Synthetic events only. No test of arithmetic inside LEC or display output.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--apple", action="store_true")
    group.add_argument("--file", type=Path, help="decoded pinned DCP")
    args = parser.parse_args()
    if args.apple:
        audit(apple()[0])
    else:
        audit(args.file.read_bytes() if args.file else
              dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4"))
