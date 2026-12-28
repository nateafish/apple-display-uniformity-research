"""Move the full 26B123 statistic across four synthetic current knots.

The actual parser, receiver and statistic select the sample. The instrument
only observes comparisons and arithmetic. An output-only reference filter is
confined to private RAM. No panel, installed calibration or firmware changes.
"""

import argparse
from collections import Counter
from hashlib import sha256, sha384
from pathlib import Path
from struct import pack, pack_into, unpack

import j604_lec_lac_replay as replay
from bcal_isolation import X, arm, get

KNOTS = (1024, 2048, 3072, 4096)
LIMIT = 8192
N = replay.N
ZERO = (0, 0, 0, 0)
ALL = (40, 80, 120, 160)
BASE = replay.BASE
COEFF = replay.STATS+replay.SHIFT


def fixture(index, values):
    raw = bytearray(replay.fixture()[0])
    # Keep full scale 20646. Use an independent 8192 comparison ceiling and
    # a unit ratio. The eighth entry of a preceding twelve-point table now
    # controls which current knot is reached. No register-value injection.
    pack_into("<H", raw, 32, LIMIT)
    pack_into("<12H", raw, 36, *range(1024, 13312, 1024))
    multipliers = [4096]*12
    multipliers[7] = index*256
    pack_into("<12H", raw, 94, *multipliers)
    pack_into("<7H", raw, 241, *KNOTS, 2100, 400, 6700)
    for j in range(N):
        pack_into("<4H", raw, 259+12*j, *values)
    return bytes(raw)


def weight(index, j):
    # Twice the contribution of knot j, including both endpoints.
    return max(0, 2-abs(max(2, min(index, 8))-2*(j+1)))


def measured(m, register):
    word = m.reg_read(getattr(arm, "UC_ARM64_REG_S"+str(register)))
    return unpack("<f", pack("<I", word))[0] * 16384


class Sweep:
    def __init__(self, raw, vendor, group):
        self.code = raw[4096:]
        self.t = t = replay.Reload(self.code, vendor, fixture(1, ALL), group, 1)
        replay.configure(t, tuple((i*73 % N) << 37 for i in range(N)))
        self.samples, self.sums = Counter(), Counter()
        t.r.at(0x2c8a14, self.before)
        t.r.at(0x2c8a2c, self.after)
        t.m.ctl_flush_tb()
        self.runs = 0

    def before(self, m, *args):
        self.samples[m.reg_read(X+13) & 0x3fff, measured(m, 1),
                     measured(m, 5), measured(m, 0)] += 1

    def after(self, m, *args):
        self.sums[measured(m, 5)] += 1

    def submit(self, index, values):
        t = self.t
        req = replay.isolated(self.code, fixture(index, values))
        assert t.r.accept(*req)
        t.samples = req[3]
        assert get(t.m, replay.OBJ+0xc4, "H") == (20646,)
        assert get(t.m, replay.OBJ+0xd0, "HH") == (LIMIT, LIMIT)
        assert get(t.m, replay.OBJ+0x10e+14, "H") == (index*256,)
        assert get(t.m, replay.OBJ+0x1a0, "4H") == KNOTS

    def compute(self, index, values, filtered=False):
        ref = index*512
        offset = sum(v*weight(index, j) for j, v in enumerate(values))/2
        self.samples.clear()
        self.sums.clear()
        trace, buf = replay.full(self.t, zero=filtered)
        self.runs += 1
        assert self.samples == Counter({(ref, ref, offset, LIMIT): N})
        assert self.sums == Counter({min(LIMIT, ref+offset): N})
        assert len(trace) == 36507
        words = dict(trace)
        assert words[BASE+16] == 0x11107c
        return trace, buf, tuple(words[COEFF+4*i] for i in range(35))

    def run(self, index):
        self.submit(index, ZERO)
        base, blank, coeff = self.compute(index, ZERO)
        assert len(coeff) == 35
        changed = []
        for j in range(5):
            values = ALL if j == 4 else tuple(160*int(i == j) for i in range(4))
            self.submit(index, values)
            trace, buf, power = self.compute(index, values)
            assert buf != blank
            touched = {i for i, (x, y) in enumerate(zip(power, coeff)) if x != y}
            expected = bool(j == 4 or weight(index, j)) and index < 16
            assert touched == ({0, 1} if expected else set())
            assert all(p == q and (v == w or p-BASE in replay.DATA or p in (COEFF, COEFF+4))
                       for (p, v), (q, w) in zip(base, trace, strict=True))
            if touched and j != 4:
                changed.append(3+j)
            if j == 4:
                filtered = self.compute(index, values, filtered=True)
                assert filtered == (trace, blank, power)
                assert self.compute(index, values) == (trace, buf, power)
        return tuple(changed), coeff[:2], power[:2]


def audit(raw, vendor):
    assert sha256(raw).hexdigest() == replay.REFERENCE
    assert sha384(vendor).hexdigest() == replay.VENDOR
    results = []
    for group in (0, 2):
        model = Sweep(raw, vendor, group)
        results.append([model.run(i) for i in (*range(1, 10), 16)])
        assert model.runs == 80
    assert results[0] == results[1]
    for i, (selected, zero, all_four) in zip((*range(1, 10), 16), results[0], strict=True):
        print(i*512, "sensitive columns", selected, "zero", zero, "four", all_four)
    print("160 full passes. Software statistic only. Output filter preserves its entire trace.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN_IM4P"))
    args = parser.parse_args()
    audit(*(replay.apple() if args.apple else (p.read_bytes() for p in args.files)))
