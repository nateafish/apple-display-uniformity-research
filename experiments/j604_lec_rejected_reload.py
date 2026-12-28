"""J604 26B123. Compare four combinations of BCAL and LUS acceptance.

Real receiver fragments, synthetic BCAL, pinned public board data, cached
BLTS and simulated activity. Explicitly call the writers in order. No live
service, power transition, display request, or inference of hardware state.
"""
import argparse
from collections import Counter
from hashlib import sha256, sha384
from itertools import product
from pathlib import Path
from struct import pack_into

from bcal_isolation import OBJ, STREAM, STACK, SIZE, WORK, get, put, run
import j604_lec_lac_replay as lac
from j604_lus_replay import DATA as PAYLOAD

ACTIVE, VALID, EXT = OBJ+0xc0, OBJ+0x1d0, OBJ+0x2be70
SAMPLE, STATS = 0x6b42c4, 0x7aa334
CTRL = 0x6b4010
SHARED = (0x7a4c3c, 0x7a4d24, 0x7a4c58, 0x7a4c9c, 0x7a4ce0, 0x7a4c54)
TABLES = ((0x6b8800, 12*lac.N), (0x6c0b40, 40*lac.N))
ROW = {a+4*i for a in (0x6b56b8, 0x6b56fc) for i in (7, 8, 9, 10, 11, 13, 14, 15, 16)}


def stage(t):
    # Call only the prologue ending before the first external lookup and
    # the cached coefficient branch ending after the three table copies.
    m = t.m
    assert get(m, EXT+0x660, "B") == (1,)
    cache = get(m, EXT+0x664, "3I")
    good = get(m, VALID, "B")[0]
    t.outputs.clear()
    t.stat_reads.clear()
    run(m, 0x2c71e8, 0x2c741c, x0=OBJ, x1=STREAM, sp=STACK)
    assert [p-lac.BIAS for p, v in t.outputs] == list(SHARED)
    a, b, c, d = get(m, OBJ+0xc8, "IIHH") if good else (2097151, 170394, 16383, 1331)
    shared = tuple(v for p, v in t.outputs)
    assert shared == (1, c, b, d, a, 0)
    t.outputs.clear()
    run(m, 0x2c86ac, 0x2c8c84, x20=OBJ, x24=EXT, x0=STREAM, sp=STACK)
    assert sorted(p-lac.BIAS for p, _ in t.outputs) == list(range(STATS, STATS+140, 4))
    stats = tuple(v for p, v in sorted(t.outputs))
    if good:
        assert sorted(t.stat_reads) == [(12*i+j, 2) for i in range(lac.N) for j in (4, 6, 8, 10)]
    else:
        assert not t.stat_reads and stats[:3] == cache
    return shared, stats


def tables(t):
    return tuple(bytes(t.port.buffer[p-0x6b4000:p-0x6b4000+n]) for p, n in TABLES)


def send(t, req, active):
    # The receiver itself writes VALID. Only the activity input is supplied.
    m = t.m
    assert get(m, VALID, "B") in ((0,), (1,))
    put(m, ACTIVE, "B", active)
    if active:
        assert get(m, VALID, "B") == (1,)
        t.source_writes.clear()
        m.mem_write(PAYLOAD, req[2])
        extra = PAYLOAD+4096
        m.mem_write(extra, req[3]+bytes(32768-SIZE))
        status = t.r.call(0x2d37bc, OBJ, PAYLOAD, 0, 0, extra, 32768)
        assert status == 0x8000000b and not t.source_writes
    else:
        assert t.r.accept(*req)
        t.samples = req[3]
    assert get(m, VALID, "B") == (1-int(active),)
    assert m.mem_read(WORK, SIZE) == t.samples
    put(m, ACTIVE, "B", 0)


def packed(t, *, good, complete):
    assert get(t.m, VALID, "B") == (int(good),)
    assert get(t.m, EXT+0x6e0, "B") == (0,)  # default row-crosstalk path
    t.port.zero = False
    for buf in (t.outputs, t.source_writes, t.calls, t.port.reads, t.stat_reads):
        buf.clear()
    before = tables(t)
    t.r.call(0x2c3d40, OBJ, STREAM)
    assert t.calls == [0x2c3d84, 0x2c4910, 0x2c5550]
    assert not t.source_writes and t.m.mem_read(WORK, SIZE) == t.samples
    writes = tuple((p-lac.BIAS, v) for p, v in t.outputs)
    assert len(writes) == (36472 if good else 10099)-(0 if complete else 223)
    ctrl = 0x11040 | int(complete) << 20 | (60 if good else 0)
    assert [v for p, v in writes if p == CTRL] == [ctrl, ctrl]
    assert [v for p, v in writes if p == SAMPLE] == [20646 if good else 13860]
    if not good:
        assert not t.stat_reads and before == tables(t)
        assert writes[1] == (SAMPLE, 13860)
        assert not any(a <= p < a+n for p, _ in writes for a, n in TABLES)
    return writes, tables(t), *stage(t)


def compare(a, b, matched):
    original, saved, shared, stats = a
    rejected, unchanged, fallback, coeff = b
    assert saved == unchanged
    assert sum(x != y for x, y in zip(shared, fallback, strict=True)) == (0 if matched else 4)
    assert stats[2:] == coeff[2:]
    # Exclude exactly the BCAL writer and the single fallback full-scale write.
    keep = original[:9875]+original[9875+26374:]
    align = rejected[:1]+rejected[2:]
    assert [p for p, _ in keep] == [q for q, _ in align]
    delta = Counter(p for (p, v), (_, w) in zip(keep, align, strict=True) if v != w)
    assert delta == Counter(ROW)+Counter({CTRL: 2}), delta


def fixture(zero, matched):
    mini = bytearray(lac.fixture()[int(zero)])
    if matched:
        # Feed the three built-in constants through the original file parser.
        # The receiver calculates the fourth from these inputs.
        pack_into("<3s3sH", mini, 26, (2097151).to_bytes(3, "little"),
                  (170394).to_bytes(3, "little"), 16383)
    return bytes(mini)


def trial(raw, vendor, group, zero, matched):
    body = raw[4096:]
    original = fixture(zero, matched)
    request = lac.isolated(body, original)
    t = lac.Reload(body, vendor, original, group, 1)
    if matched:
        assert get(t.m, OBJ+0xc8, "IIHH") == (2097151, 170394, 16383, 1331)
    lac.configure(t, tuple((i*73 % lac.N) << 37 for i in range(lac.N)))
    # Finish the initial read/OR/write before comparing repeat calls.
    lac.full(t)
    a = packed(t, good=True, complete=True)
    send(t, request, False)
    assert packed(t, good=True, complete=True) == a
    send(t, request, True)
    b = packed(t, good=False, complete=True)
    compare(a, b, matched)
    send(t, request, False)
    assert packed(t, good=True, complete=True) == a
    saved = list(t.p.requests)
    t.p.requests.clear()
    assert t.p.parse(original) == 1
    assert [k for k, *_ in t.p.requests] == [47, 55, 55]+[54]*260
    assert len(t.p.failures) == 260 and t.r.reject == Counter({1: 80, 2: 180})
    f = packed(t, good=True, complete=False)
    send(t, request, True)
    g = packed(t, good=False, complete=False)
    compare(f, g, matched)
    for before, after in ((a, f), (b, g)):
        assert after[1:] == before[1:]
        assert after[0] == tuple((p, v ^ (1 << 20) if p == CTRL else v)
                                 for p, v in before[0][:-223])
    assert all(t.r.accept(*item) for item in saved[2:])
    assert packed(t, good=False, complete=True) == b
    send(t, request, False)
    assert packed(t, good=True, complete=True) == a
    return a, b


def audit(raw, vendor):
    assert sha256(raw).hexdigest() == lac.REFERENCE
    assert sha384(vendor).hexdigest() == lac.VENDOR
    for group, matched in product((0, 2), (True, False)):
        (a, b), (z, y) = [trial(raw, vendor, group, z, matched) for z in (False, True)]
        assert a[1][0] != z[1][0] and a[1][1] == z[1][1]
        assert a[2] == z[2] and a[3][2:] == z[3][2:]
        assert all(x != w for x, w in zip(a[3][:2], z[3][:2]))
        assert b[0] == y[0] and b[1] != y[1] and b[2:] == y[2:]
        assert z[3][:2] == (0, 0)
        assert b[3][2:] == z[3][2:]
        assert all(x > 0 and y > 0 and x != y for x, y in zip(b[3][:2], a[3][:2]))
    print("64 pack/prepare trials. Four states, two presets, two headers and two sample patterns.")
    print("Activity rejection keeps prior RAM. A full call drops 26374 writes, adds one,")
    print("changes both CTRL writes and 18 default RXTK words. LUS failures omit another 223.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN"))
    args = parser.parse_args()
    audit(*(lac.apple() if args.apple else (p.read_bytes() for p in args.files)))
