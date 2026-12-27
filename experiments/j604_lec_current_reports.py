"""Compare a synthetic LTS history, a current report and BLAH scaling.

BLAH describes the grouping. No physical current, light output or sensor
input is read. The only notifications and timestamps are simulated in RAM.
"""
import argparse
from hashlib import sha256, sha384
from itertools import product
from pathlib import Path
from struct import pack, unpack

from bcal_isolation import X, get, put, uc
from j604_lec_joint_queue import (COEFF, CTRL, HISTORY, N, RAM, REFERENCE, RETAINED,
                                  SAVED, STAGED, Joint, columns, contribution,
                                  relocated, sources)
from j604_lec_lts_grid import DESC, OBJ, SHARED, STACK, STREAM, quantize
from j604_lus_replay import Parser

STORED, CURRENT = RAM+0x85d8, RAM+0x8580
OUT, PENDING = RAM+0x36b8, RAM+0x36f8
CLOCK, AUX = 0x406b7c44, RAM+0xb200


def f32(v):
    return unpack("<f", pack("<f", v))[0]


def scaling(grid, groups, template=None):
    m, part = grid.m, grid.part
    data = STACK+0x600
    # Only use the data move part of the version 1 receiver. No new request.
    blob = template or pack("<I", 1)+bytes(368)
    assert len(blob) == 372 and blob[:4] == pack("<I", 1)
    m.mem_write(data, blob[:4]+bytes([groups])+blob[5:])
    saved = bytes(m.mem_read(OBJ, 0x1d4)), bytes(m.mem_read(OBJ+0x348, 512))
    m.mem_write(OBJ+0x1d4, bytes(372))
    part(0x2d56a8, 0x2d58a0, x19=OBJ, x20=data, sp=STACK)
    assert get(m, OBJ+0x1d4, "B") == (groups,) and get(m, OBJ+0x346, "B") == (1,)
    assert saved == (m.mem_read(OBJ, 0x1d4), m.mem_read(OBJ+0x348, 512))
    put(m, STREAM, "QII", SHARED, 0, 0)
    part(0x2cbd68, 0x2cbd9c, x19=STREAM, x20=OBJ)
    assert get(m, SHARED+0xd7c, "I") == (groups & 15,)
    part(0x2cd208, 0x2cd248 if groups else 0x2cd214, x20=OBJ, sp=STACK)
    if not groups:
        part(0x2cd23c, 0x2cd248, x0=grid.target)
    divisor = groups or grid.divisor
    assert m.reg_read(X+8) == divisor
    part(0x2cd248, 0x2cd284, x19=STREAM, x20=OBJ)
    factor, = get(m, SHARED+0x3708, "I")
    assert factor == int(f32(f32(15.6)/divisor)*65536) & 0x3ffff
    part(0x2c748c, 0x2c74e0 if groups else 0x2c74ac, x24=DESC, x22=OBJ, sp=STACK)
    if not groups:
        part(0x2c74d4, 0x2c74e0, x0=grid.target)
    assert m.reg_read(X+8) == divisor
    part(0x2c74e0, 0x2c74f4)
    assert get(m, STACK+0x38, "I") == (divisor,)
    return factor, divisor


def report(o, groups, factor, divisor, bits, zero, a, b, warm, fresh):
    o.start_pair(bits, zero, False)
    m, w = o.cpu, o.put
    w(RAM+0xd7c, groups & 15)
    w(RAM+0x36fc, 10, 1, 1, factor)
    o.go(0x410a, 0x4120)
    assert get(m, RAM+0x85c0, "B") == (1,)
    assert get(m, AUX, "5I") == (0,)*5
    totals, history = [], [0]*N
    for i, labels in enumerate((a, b)):
        w(CLOCK, (10+10*i)*64, 0)
        o.launch(120, pack(">2016H", *labels), SAVED if not i else RETAINED, i == 0)
        for k in range(36):
            o.tick(k)
        terms = [contribution(v, 1331, o.coeff) for v in labels]
        value = sum(x for x, _ in terms)
        assert get(m, STORED, "Q") == get(m, o.state+0x168, "Q") == (value,)
        totals.append((value*factor >> 18) & 0xffffffff)
        for k, (_, add) in enumerate(terms):
            history[k] += 120*add
        assert get(m, HISTORY, "2016I") == tuple(history)
        if not i:
            o.go(0x765c, r0=AUX)
            assert get(m, CURRENT, "I") == (0,)
            if warm:
                o.go(0x765c, r0=AUX)
                assert get(m, CURRENT, "I") == (totals[0],)
    assert get(m, RAM+0x85c4, "I") == (10,)
    assert get(m, CURRENT, "I") == (totals[0] if warm else 0,)
    if fresh:
        o.go(0x765c, r0=AUX)
    result = totals[1] if fresh else totals[0] if warm else 0
    assert get(m, CURRENT, "I") == (result,)
    # A duration equal to the threshold is still too early. Then hold the
    # previous acknowledgement pending and finally allow delivery.
    for threshold, pending in ((10, 0), (9, 1), (9, 0)):
        w(PENDING, pending, threshold)
        o.go(0x780c)
        ok = int(threshold < 10 and not pending)
        assert get(m, OUT, "I") == (result if ok else 0,)
        assert get(m, PENDING, "I") == (pending or ok,)
        assert get(m, RAM+0x218, "I") == (0x179 if ok else 0,)
    assert not o.touches and get(m, COEFF, "35I") == o.coeff
    assert get(m, CTRL, "I")[0] & 60 == bits << 2
    # Present a separate copy of the two-round history, not an observed
    # writeback. Whether one or both reports are fresh is controlled above.
    words = o.grid.words(history)
    def region(ids):
        return quantize(sum(history[i] for i in ids), 240, divisor)
    expected = [region(ids) for ids in o.grid.groups]
    expected[4] -= region(o.grid.special)
    assert words == tuple(expected)
    return (result, words, tuple(history), tuple(totals), o.trace.copy())


def audit(raw, vendor=None):
    assert sha256(raw).hexdigest() == (REFERENCE if vendor else STAGED)
    template = None
    if vendor:
        assert sha384(vendor).hexdigest() == columns.VENDOR
        parser = Parser(raw[4096:])
        parser.entire_vendor(vendor)
        template, = [block for kind, _, block, _ in parser.requests if kind == 48]
        assert len(template) == 372 and template[4] == 9
    o = Joint(raw, vendor)
    o.grid.m.mem_map(SHARED+0x2000, 0x2000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    labels, other = (tuple(range(start, start+N)) for start in (1024, 1280))
    alt = relocated(o.grid, labels)
    controls, trials = {}, 0
    for groups, scalar in zip((0, 6, 9, 10), (113595, 170393, 113595, 102236)):
        factor, divisor = scaling(o.grid, groups, template)
        assert factor == scalar
        base = {}
        for warm, fresh in product(range(2), repeat=2):
            row = report(o, groups, factor, divisor, 15, False, labels, other, warm, fresh)
            base[warm, fresh] = row
            trials += 1
        first, last = base[1, 1][3]
        assert 0 < first < last
        assert [v[0] for v in base.values()] == [0, last, first, last]
        assert all(v[1:4] == base[1, 1][1:4] for v in base.values())
        controls[groups] = base[1, 1]
        if groups != 9:
            continue
        for bits, zero, warm, fresh in product(range(16), range(2), range(2), range(2)):
            assert report(o, groups, factor, divisor, bits, zero, labels, other, warm, fresh) == base[warm, fresh]
            trials += 1
        # Relocate labels identically in both rounds. Even the joint
        # observation of the whole-screen scalar and all 54 bins can agree.
        a = report(o, groups, factor, divisor, 15, 0, labels, labels, True, True)
        b = report(o, groups, factor, divisor, 15, 0, alt, alt, True, True)
        assert a[:2] == b[:2] and a[3:] == b[3:]
        assert all(x != y for x, y in zip(a[2], b[2]))
        trials += 2
    assert controls[0] == controls[9]
    assert all(row[2] == controls[9][2] for row in controls.values())
    assert controls[6][0] > controls[9][0] > controls[10][0]
    assert all(a > b > c for a, b, c in zip(*(controls[g][1] for g in (6, 9, 10))))
    assert trials == 146
    print("26B123" if vendor else "26D5036l", trials, "two-round LTS and current report comparisons.")
    print("BLAH 9 versus 10: same history, different scalar and 54 bins.")
    print("Intra-region rotation: 2016 different entries, same two reports. No electrical measurements.")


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
