"""Sweep every halfword through the 26B123 receiver, packer and statistic.

The columns each permute all 65536 words. Adjacent columns have opposite
bit 12 deliberately. The controller does not run, and no readback or real
device response is claimed.
"""
import argparse
from collections import Counter
from hashlib import sha256, sha384
from pathlib import Path
from struct import pack_into, unpack_from

from j604_lec_reference_sweep import (
    BASE, COEFF, LIMIT, N, ZERO, fixture, measured, replay, weight,
)

MASKS = (0, 0x1fff, 0x2aaa, 0x5a5a)
INDICES = (2, 3, 4, 5, 6, 7, 8, 16)
COUNT = 1 << 16
assert all((a ^ b) & 0x1000 for a, b in zip(MASKS, MASKS[1:]))


def arithmetic(code):
    return (code & 4095) - ((code & 4096) << 2)


def batch(index, start):
    data = bytearray(fixture(index, ZERO))
    for i in range(N):
        tag = (i+start) & 65535
        pack_into("<4H", data, 259+12*i, *(tag ^ mask for mask in MASKS))
    return bytes(data)


class Codes:
    def __init__(self, raw, vendor):
        self.code = raw[4096:]
        t = self.t = replay.Reload(self.code, vendor, batch(2, 0), 0, 1)
        replay.configure(t, tuple((i*73 % N) << 37 for i in range(N)))
        t.r.at(0x2c8a14, self.pre)
        t.r.at(0x2c8a2c, self.post)
        t.m.ctl_flush_tb()

    def pre(self, m, *_):
        assert measured(m, 1) == self.ref and measured(m, 0) == LIMIT
        self.offsets.append(measured(m, 5))

    def post(self, m, *_):
        self.results.append(measured(m, 5))

    def one(self, index, start):
        t = self.t
        req = replay.isolated(self.code, batch(index, start))
        assert t.r.accept(*req)
        t.samples = req[3]
        self.ref = index*512
        self.offsets, self.results = [], []
        trace, buf = replay.full(t)
        assert len(self.offsets) == len(self.results) == N
        assert dict(trace)[BASE+16] == 0x11107c
        factors = tuple(weight(index, j) for j in range(4))
        for i, (offset, result) in enumerate(zip(self.offsets, self.results, strict=True)):
            tag = (i+start) & 65535
            a, b, c, d = values = [(tag ^ mask) & 8191 for mask in MASKS]
            assert unpack_from("<3I", buf, 0x4800+12*i) == (a | b << 16, c | d << 16, 0)
            expect = sum(arithmetic(v)*k for v, k in zip(values, factors, strict=True))/2
            assert offset == expect
            assert result == min(LIMIT, max(0, self.ref+expect))
        if index % 2:
            assert dict(trace)[COEFF] == dict(trace)[COEFF+4] == 0
        # The final pass wraps to keep the 36x56 shape. Count each tag once.
        n = min(N, COUNT-start)
        return self.offsets[:n], self.results[:n]

    def check(self, index):
        offsets, values = Counter(), Counter()
        for start in range(0, COUNT, N):
            a, b = self.one(index, start)
            offsets.update(a)
            values.update(b)
        assert sum(values.values()) == sum(offsets.values()) == COUNT
        if index % 2:
            assert max(offsets) <= -4097 and values == {0: COUNT}
        else:
            assert len(offsets) == 8192 and set(offsets.values()) == {8}
            assert min(offsets) == -16384 and max(offsets) == 4095
            assert values[0] == COUNT//2
            if index == 16:
                assert values == {0: COUNT//2, LIMIT: COUNT//2}
            else:
                assert len(values) == 4097 and values[index*512] == 8
        print("Reference", index*512, "offset/result distinct", len(offsets), len(values),
              "at zero", values[0], "at cap", values[LIMIT])


def audit(raw, vendor):
    assert sha256(raw).hexdigest() == replay.REFERENCE
    assert sha384(vendor).hexdigest() == replay.VENDOR
    test = Codes(raw, vendor)
    for index in INDICES:
        test.check(index)
    print("264 full passes, 524288 unique (reference, input tag) pairs. No optical interpretation.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--apple", action="store_true")
    group.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN"))
    args = p.parse_args()
    audit(*(replay.apple() if args.apple else (p.read_bytes() for p in args.files)))
