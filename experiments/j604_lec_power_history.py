"""BLM power-limit history and the scale words passed from Mapper to LTS.

Pinned DCP and embedded BLM in private RAM. Synthetic rows and callback
conditions only. No register IO, display, physical model or per-panel inputs.
"""
import argparse
from hashlib import sha256
from itertools import product
from pathlib import Path

import j604_lec_staged as a64
from bcal_isolation import get, put, run
from j604_lec_m3_control import (
    MAPPER, PORT, RAM, STACK, VERSIONS, apple, check, dcp_file,
)
from j604_lec_mapper_lts import ACTIVE, DEFAULTS, FIELDS, SLOT, Handoff, one
from j604_lec_zone_history import STATE

ZERO = (0,)*36
UPPER = (125000,)*18 + (0,)*18
LOWER = UPPER[::-1]
AT_LIMIT = (39424,)*36
SEQUENCES = (
    (UPPER,), (LOWER,), (UPPER, UPPER), (LOWER, LOWER),
    (UPPER, LOWER), (LOWER, UPPER),
    (ZERO, (32000,)*36, (76000,)*36, (123456,)*36, (5000,)*36, ZERO),
    (AT_LIMIT, (39423,)+AT_LIMIT[1:]),
    (AT_LIMIT, AT_LIMIT),
    (AT_LIMIT, (39425,)+AT_LIMIT[1:]),
)


def config(raw, shift):
    m = a64.Sandbox(raw[4096:]).m
    m.mem_map(a64.SHARED, 0x3000, 3)
    put(m, a64.OBJ+0x68, "Q", a64.META)
    put(m, a64.META+0x28, "I", 0x7A4000)
    put(m, a64.STREAM, "QIIQQ", a64.OUTPUT, 0, 0, 0, 0)
    put(m, a64.OBJ+0x2485C, "II", 36, 56)
    run(m, 0x2CC294+shift, 0x2CC3CC+shift,
        x19=a64.OBJ, x21=a64.OBJ+0x2485C, sp=a64.STACK)
    assert get(m, a64.OBJ+0xF9A, "B") == (1,)
    run(m, 0x2C81F8+shift, 0x2C8420+shift, x19=a64.STREAM, x20=a64.OBJ, sp=a64.STACK)
    vals = get(m, a64.SHARED+0x104C, "76I")
    assert vals[:3] == (2097151, 28, 1311)
    assert vals[-3:] == (0x56A00000, 0x56A00000, 0x4000)
    assert all(0 <= v <= 0x8000 for v in vals[3:39])
    modes = []
    for value in (0, 1, 2):
        put(m, a64.OBJ+0xA2, "B", value)
        run(m, 0x2C768C+shift, 0x2C76C0+shift, x20=a64.OBJ, x23=0, sp=a64.STACK)
        modes.append(m.reg_read(a64.X+23))
    assert modes == [0, 2, 6]
    return vals, modes[1:]


def limit(total, ceiling, minimum):
    return 32768 if total <= ceiling else max(minimum, (ceiling << 15)//total)


class Power(Handoff):
    def begin(self, bits, split, single, cfg, mode):
        self.m.mem_write(PORT, bytes(0x4000))
        self.init(bits, (0,)*35, 1, 1, split)
        self.put(RAM+0xC34, (single << 19) | (1 << 9) | (1 << 15) | mode)
        self.put(RAM+0x104C, *cfg)
        for o, v in zip(FIELDS, DEFAULTS):
            self.put(RAM+o, v)
        self.put(0x40298040, 0x123 << 12)
        self.run(0x5352, 0x2802, sp=STACK)
        self.run(0x5376, 0x3584, r4=RAM+0x8404, r5=RAM, sp=STACK)
        self.run(0x3584, 0x35C4)
        assert get(self.m, MAPPER, "BB") == (1, 1)
        assert get(self.m, MAPPER+0x20, "HH") == cfg[-1:]*2
        assert get(self.m, RAM+0x117C, "36I") == ZERO
        self.previous = ZERO
        self.last = (0, 0, 0, cfg[-1], cfg[-1])
        self.bits, self.split, self.single, self.cfg = bits, split, single, cfg

    def reference(self, phase, rows):
        cfg, split = self.cfg, self.split
        terms = [v*w + old*(32768-w) for v, old, w in zip(rows, self.previous, cfg[3:39])]
        a, b, total, scale0, scale1 = self.last
        if self.single:
            total = sum(terms) >> 5
            scale1 = limit(total, cfg[-3], cfg[-1])
            self.previous = rows
        else:
            a = sum(terms[:split]) >> 5
            if phase:
                if a and b:
                    remaining = (cfg[-2] << 15) - b*scale0
                    assert remaining >= 0
                    scale1 = max(cfg[-1], min(scale0, remaining//a))
                else:
                    scale1 = 32768
                self.previous = rows[:split] + self.previous[split:]
            else:
                b = sum(terms[split:]) >> 5
                total = sum(terms) >> 5
                scale0 = limit(total, cfg[-3], cfg[-1])
                self.previous = self.previous[:split] + rows[split:]
        self.last = a, b, total, scale0, scale1
        return scale1 if phase else scale0

    def phase(self, phase, rows):
        m, w = self.m, self.put
        self.writes.clear()
        assert get(m, ACTIVE, "B") == (0,)
        self.run(0x1B1A, 0xE3E, r0=MAPPER, r1=phase, sp=STACK)
        pl = self.take(self.bits)
        assert get(m, RAM+0x688C, "I") == (0x102D1B,)
        # Supply only the scheduler state and a synthetic per-row PL result.
        w(RAM+0x66D0, 2)
        self.call(0x2CEE)
        assert get(m, ACTIVE, "B") == (0,)
        assert get(m, MAPPER+0x1E0+8*phase, "I") == (2,)
        w(PORT+0xA4, *rows)
        self.reads.clear()
        self.run(0x1C88, 0xE3E, r0=MAPPER, r1=phase, sp=STACK)
        output = self.take(self.bits)
        assert get(m, SLOT, "I") == (0x102E2F,)
        read = [(pc, a) for pc, a in self.reads if 0xA4 <= a < 0x134]
        first = [(0x1E40, 0xA4+4*i) for i in range(36)]
        other = range(self.split) if phase else range(self.split, 36)
        second = [(0x1EE0 if self.single else 0x1FEC, 0xA4+4*i)
                  for i in (range(36) if self.single else other)]
        assert read == first + second
        scale = self.reference(phase, rows)
        assert get(m, MAPPER+8, "QQQHH") == self.last
        assert get(m, RAM+0x117C, "36I") == self.previous
        assert all(one(output, 0x1BC+4*i) == scale for i in range(8))
        w(RAM+0x66D0, 4)
        self.call(0x2E02)
        assert get(m, ACTIVE, "B") == (0,)
        assert get(m, MAPPER+0x1E0+8*phase, "I") == (4,)
        return pl, output, scale

    def sample(self, bits, split, single, seq, cfg, mode):
        self.begin(bits, split, single, cfg, mode)
        launches = [self.phase(phase, rows) for rows in seq
                    for phase in ((1,) if single else (1, 0))]
        # LTS is asked to sample only after the final phase in this schedule.
        scale = launches[-1][2]
        self.call(0x5E7C)
        assert get(self.m, STATE+0x38, "8I") == (scale,)*8
        self.call(0x5EEC)
        assert get(self.m, RAM+0x6C80, "I") == (1,)
        self.writes.clear()
        self.run(0x3650, 0xE3E, sp=STACK)
        lts = self.take(bits)
        assert get(self.m, SLOT, "I") == (0x1034A1,)
        assert all(one(lts, 0x1BC+4*i) == scale for i in range(8))
        return launches, lts


def audit(raw):
    key = sha256(raw).hexdigest()
    check(__debug__ and key in VERSIONS, "need pinned J604 image and assertions")
    label, shift = VERSIONS[key]
    cfg, modes = config(raw, shift)
    h = Power(raw)
    pairs = total = 0
    for split, single, num in product((20, 24), range(2), range(len(SEQUENCES))):
        ref = None
        for mode, bits in product(modes, range(16)):
            result = h.sample(bits, split, single, SEQUENCES[num], cfg, mode)
            if ref is None:
                ref = result
            assert ref == result
            pairs += 1
            total += len(result[0])
        if single and num < 6:
            assert ref[0][-1][2] == (31630, 32768, 20669, 20669, 23792, 18271)[num]
        if single and num >= 7:
            assert h.last[2] == cfg[-3]+(num-8)*1024
            assert ref[0][-1][2] == (32768 if num <= 8 else 32767)
    assert (pairs, total) == (1280, 4224)
    print(label, total, "PL/Mapper pairs,", pairs, "final LTS launches.")
    print("All weighted sums, phase history, scale words and CTRL traces checked.")
    print("Synthetic row inputs. No electrical or optical measurements.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--apple", action="store_true")
    group.add_argument("--file", type=Path)
    args = parser.parse_args()
    if args.apple:
        audit(apple()[0])
    else:
        audit(args.file.read_bytes() if args.file else
              dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4"))
