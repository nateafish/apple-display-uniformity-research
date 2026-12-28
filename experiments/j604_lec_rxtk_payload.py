"""26B123 RXTK parser and receiver, followed by LEC and BLM table writers.

Only synthetic RXTK and BCAL in private RAM. No panel, firmware execution
on a device, service request or real calibration data. All sizes and lookup
shapes are fixed, including the two six-knot tables.
"""
import argparse
from collections import Counter
from hashlib import sha256, sha384
from itertools import product
from pathlib import Path
from struct import pack, unpack

from bcal_isolation import X, STACK, OBJ, STREAM, get, put, run
import j604_lus_replay as parser
import j604_lec_lac_replay as lac
import j604_lec_rejected_reload as reloads

BASES = (0x6b56b8, 0x6b56fc)
SHARED = 0x7aa3c0
PROFILE = (0, 1, 2, 3, 4, 8)
WIDTHS = ((4,)*12+(1,)*3+(3, 3, 2)+(4,)*6+(3,)*34+
          (4, 4, 4, 1, 3, 3, 1, 1, 4, 4, 1, 1, 1)+(3,)*140)
assert len(WIDTHS) == 211 and sum(WIDTHS) == 637


def fixture(scale, gates, marker):
    # First input word is the data version. The internal layout has its
    # own version and 32-bit slots, with nine zero words at the tail.
    vals = [0]*len(WIDTHS)
    vals[:3] = [0x208 | marker, scale, 0x4000400]
    vals[14:18] = [27, 1 << 20, 1 << 21, 2]
    vals[18:24] = [v << 28 for v in PROFILE]
    vals[24:56] = range(100, 132)
    vals[56:62] = [1 << 21, 1 << 23, 1 << 25, 1 << 26, 1 << 27, 2]
    vals[62:68] = [1 << 20, 1 << 22, 0, 1, 0x205, 1 << 16]
    vals[68:71] = [(gates >> i) & 1 for i in range(3)]
    vals[71:] = range(21, 161)
    body = pack("<I", 1)+b"".join(v.to_bytes(n, "little")
                                   for v, n in zip(vals, WIDTHS, strict=True))
    body += bytes((-len(body)) % 4)
    n = len(body)//4
    head = pack("<4sII4sII", b"LCDA", 3 << 16, n+6, b"KTXR", 1 << 16, n+3)
    assert len(head+body) == 668
    return head+body, (2, *vals, *([0]*9))


class Rows(parser.Parser):
    def __init__(self, body, target):
        super().__init__(body)
        self.target = target
        self.at(0x1ba9d4, self.transfer)

    def transfer(self, m, pc, *_):
        block, p, n, params, count = (m.reg_read(X+i) for i in range(5))
        assert (block, n, params, count) == (96, 884, 0, 0)
        data = bytes(m.mem_read(p, n))
        assert unpack("<221I", data) == self.expected
        self.handoffs += 1
        obj = self.target
        obj.m.mem_write(parser.DATA, data)
        status = obj.r.call(0x2cd7bc, OBJ, parser.DATA)
        assert status == 0
        assert get(obj.m, OBJ+0x2c550, "B") == (1,)
        assert get(obj.m, OBJ+0x2c554, "221I") == self.expected
        m.reg_write(X, int(status == 0))
        m.reg_write(parser.PC, pc+4)

    def receive(self, scale, gates, marker):
        data, self.expected = fixture(scale, gates, marker)
        self.handoffs = 0
        self.logs.clear()
        assert self.parse(data) == 1
        assert self.handoffs == 1 and self.logs == Counter({0x822ebb: 1, 0x822ef8: 1, 0x8218c0: 1})


def shared(t, gates):
    # The selected geometry in the original frame is a pointer at sp+0x10.
    # Check the whole emitted range, then compare the header and all arrays.
    m = t.m
    put(m, STACK+0x10, "Q", OBJ+0x2485c)
    t.outputs.clear()
    run(m, 0x2c8f6c, 0x2c9e94, x19=STREAM, x20=OBJ, x24=reloads.EXT, sp=STACK)
    assert len(t.outputs) == 184
    assert sorted(p-lac.BIAS for p, _ in t.outputs) == list(range(SHARED, SHARED+184*4, 4))
    words = tuple(v for _, v in sorted(t.outputs))
    assert words[:3] == (0x208 | gates, 0x9001b, 0x4000400)
    assert words[9:149] == tuple(range(21, 161))
    assert words[149:181] == (*range(116, 132), *range(100, 116))
    return words


def curve(sequence, scale):
    # The chosen scales give exact eighths. The first interval has no reciprocal.
    levels = [scale*i//8 for i in PROFILE]
    recips = [(1 << 26)//(levels[i]-levels[i-1]) for i in range(2, 6)]
    expected = [0]*6+levels+[0]+recips
    for base in BASES:
        assert [v for p, v in sequence if base <= p < base+68] == expected
    assert [v for p, v in sequence if p == 0x6b56a0] == [0x661d]


def check_group(raw, vendor, group, zero, counts):
    body = raw[4096:]
    mini = reloads.fixture(zero, True)
    t = lac.Reload(body, vendor, mini, group, 1)
    request = lac.isolated(body, mini)
    lac.configure(t, tuple((i*73 % lac.N) << 37 for i in range(lac.N)))
    lac.full(t)
    a = reloads.packed(t, good=True, complete=True)
    parser96 = Rows(body, t)
    previous = {}
    header = None
    for scale, gates, marker in product((8192, 16384), range(8), (0, 7)):
        parser96.receive(scale, gates, marker)
        emitted = shared(t, gates)
        assert emitted[181] == 8*(0x208 | marker)
        fixed = emitted[1:181]+emitted[182:]
        if header is None:
            header = fixed
        assert fixed == header
        active = reloads.packed(t, good=True, complete=True, attached=True)
        assert active[1:] == a[1:]
        assert all(p == q and (v == w or any(k <= p < k+68 for k in BASES))
                   for (p, v), (q, w) in zip(a[0], active[0], strict=True))
        curve(active[0], scale)
        if scale not in previous:
            previous[scale] = active[0]
        assert active[0] == previous[scale]
        reloads.send(t, request, True)
        missing = reloads.packed(t, good=False, complete=True, attached=True)
        assert shared(t, gates) == emitted
        assert missing[1:3] == active[1:3] and missing[3][2:] == active[3][2:]
        assert missing[3][:2] != active[3][:2]
        curve(missing[0], scale)
        # Remove the skipped BCAL block and the new fallback word.
        reference = active[0][:9875]+active[0][9875+26374:]
        aligned = missing[0][:1]+missing[0][2:]
        assert aligned == tuple((p, v & ~60 if p == reloads.CTRL else v) for p, v in reference)
        reloads.send(t, request, False)
        counts["RXTK"] += 1
        counts["shared"] += 2
        counts["pairs"] += 1
    left, right = previous.values()
    assert {p for (p, v), (q, w) in zip(left, right, strict=True) if v != w} == reloads.ROW


def audit(raw, vendor):
    assert sha256(raw).hexdigest() == lac.REFERENCE and sha384(vendor).hexdigest() == lac.VENDOR
    counts = Counter()
    for group, zero in product((0, 2), (False, True)):
        check_group(raw, vendor, group, zero, counts)
    assert counts == {"RXTK": 128, "shared": 256, "pairs": 128}
    print("RXTK v2 synthetic tests", dict(counts), "18 default differences disappear with RXTK.")
    print("Activity rejection still changes full scale, CTRL, table delivery and statistics.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--apple", action="store_true")
    mode.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN"))
    args = p.parse_args()
    audit(*(lac.apple() if args.apple else (path.read_bytes() for path in args.files)))
