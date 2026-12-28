"""Identify writers for six adjacent LEC words in isolated J604 replays.

Uses pinned Apple board + DCP inputs and synthetic calibration, history
and temperature. All status, bank and packet information stays in RAM.
No interpretation of silicon latching or independent enable semantics.
"""
import argparse
from collections import Counter
from hashlib import sha256, sha384
from itertools import product
from pathlib import Path
from struct import pack_into

import j604_lec_lac_replay as lac
import j604_lec_lus_temperature as temp
import j604_lec_reload_groups as groups
from j604_lec_lus_poll import FIRST, SECOND, REQUEST
from j604_lec_packet_lanes import CODE, GAP, reg, uc

BASE, OBJ, STREAM = lac.BASE, lac.OBJ, lac.STREAM
GAIN, GRID, PAGE, AXES, LIMIT, MERGE = range(0x1534, 0x154c, 4)
REQUEST_OFFSET, EXTRA, CTRL = 0x154c, 0x1de4, 0x10
assert [SECOND, FIRST, REQUEST] == [0x406b4000+i for i in (PAGE, LIMIT, REQUEST_OFFSET)]
WATCH = {*range(GAIN, REQUEST_OFFSET+8, 4), EXTRA, CTRL}


def only(words):
    return [(p-BASE, v) for p, v in words if p-BASE in WATCH]


def emit(t, pc, args, old, control):
    t.outputs.clear()
    t.port.reads.clear()
    for p in WATCH | {0x1654}:
        pack_into("<I", t.port.buffer, p, control if p == CTRL else old)
    t.r.call(pc, *args)
    return list(t.outputs), list(t.port.reads)


def layers(t, baseline):
    # The three direct children of the full writer, no extra configuration.
    contract = (OBJ, STREAM)
    calls = ((0x2c3d84, contract), (0x2c4910, contract), (0x2c5550, (*contract, 1)))
    pieces = []
    for (pc, args), length in zip(calls, (9875, 26374, 223), strict=True):
        words, reads = emit(t, pc, args, 0xa5a5a5a5, 0xa5a5a5a5)
        assert len(words) == length
        if pc == 0x2c4910:
            assert not reads and not only(words)
            addresses = [p-lac.BIAS for p, _ in words]
            assert addresses[:4] == [0x7a4ce0, 0x7a4c58, 0x7a4d24, 0x7a4c9c]
            assert addresses[4] == 0x6b42c4 and addresses[-1] == 0x6be67c
            assert sorted(addresses[166:]) == list(range(0x6b8800, 0x6b8800+12*lac.N, 4)) + \
                list(range(0x6c0b40, 0x6c0b40+40*lac.N, 4))
        elif pc == 0x2c5550:
            assert not reads and only(words) == [(PAGE, 1), (LIMIT, 1), (AXES, 1)]
            assert words[200][0] == BASE+PAGE
            assert words[201][0] == BASE+0x1648 and words[202][0] == BASE+LIMIT
            assert words[-1][0] == BASE+AXES
        pieces.extend(words)
    assert tuple(pieces) == baseline[:36472]


def history(t, counts):
    for old, bits in product((0, 0xeeeeeeee, 0xffffffff), range(16)):
        control = 0x111000 | bits << 2
        first, reads = emit(t, 0x2c2608, (OBJ, STREAM, lac.LS+0x5b8), old, control)
        assert len(first) == 1011 and reads == [(0x1654, 4), (MERGE, 4)]
        assert only(first) == [(GAIN, 1), (MERGE, old | 1)]
        assert [p for p, _ in first[:-3]] == list(range(
            lac.BIAS+lac.GAIN, lac.BIAS+lac.GAIN+2*lac.N, 4))
        second, reads = emit(t, 0x2c28e8, (STREAM, 0x2468ace), old, control)
        assert second == [(lac.SCALE+lac.BIAS, 0x468ace),
                          (BASE+MERGE, old | 0x11110000)]
        assert reads == [(MERGE, 4)]
        both, reads = emit(t, 0x2c2adc, (OBJ, STREAM), old, control)
        assert len(both) == 1147
        assert reads == [(CTRL, 4), (0x1654, 4), (MERGE, 4), (MERGE, 4)]
        assert only(both) == [(GAIN, 1), (MERGE, old | 1),
                              (MERGE, old | 0x11110001), (EXTRA, 0x111),
                              (CTRL, control | 64)]
        assert both[-3][0] == BASE+MERGE
        counts["LAC calls"] += 3


def panels(raw, vendor, group, values, counts):
    original, cleared = lac.fixture()
    t = lac.Reload(raw[4096:], vendor, original, group, 1)
    lac.configure(t, values)
    base, bank = lac.full(t)
    ref = only(base)
    assert ref == [(GAIN, 1), (MERGE, 0xa5a5a5a5), (MERGE, 0xb5b5a5a5),
                   (EXTRA, 0x111), (CTRL, 0x11107c), (CTRL, 0x11107c),
                   (PAGE, 1), (LIMIT, 1), (AXES, 1)]
    layers(t, base)
    history(t, counts)
    assert lac.full(t) == (base, bank)
    z, zbank = lac.full(t, zero=True)
    assert z == base and zbank != bank
    for mini in (cleared, original):
        item = lac.isolated(raw[4096:], mini)
        assert t.r.accept(*item)
        t.samples = item[3]
        changed, saved = lac.full(t)
        assert only(changed) == ref
        assert saved == (bank if mini == original else zbank)
        different = [p for (p, v), (q, w) in zip(base, changed, strict=True)
                     if (p, v) != (q, w) and p-BASE not in lac.DATA]
        assert different == ([] if mini == original else
                             [lac.STATS+lac.SHIFT, lac.STATS+lac.SHIFT+4])
    saved = list(t.p.requests)
    t.p.requests.clear()
    assert t.p.parse(original) == 1 and len(t.p.failures) == 260
    t.p.requests[:] = saved
    failed, _ = lac.full(t, complete=False)
    assert only(failed) == ref[:4]+[(CTRL, 0x1107c)]*2
    assert all(t.r.accept(*item) for item in saved[2:])
    assert lac.full(t) == (base, bank)
    counts["whole"] += 7
    return base


def temperature(raw, vendor, group, counts):
    test = temp.Temperatures(raw, vendor, group, False)
    for axes, drift in product((False, True), (0, 1, 1 << 16)):
        test.grid((temp.AXIS[4]+drift,)*324, axes=axes)
        assert only(test.t.outputs) == [(GRID, 1)]
        counts["grid"] += 1


def masks(raw, vendor, group, counts):
    values = groups.selections(raw, vendor, group)
    obj = groups.Session(raw)
    log = []

    def store(m, k, addr, n, value, _):
        assert n == 4
        log.append((m.reg_read(reg.UC_ARM_REG_PC)-CODE-GAP, addr, value))

    obj.cpu.hook_add(uc.UC_HOOK_MEM_WRITE, store, begin=REQUEST, end=REQUEST+7)
    polls = [(0x28a0, REQUEST, 0x10100)]*2
    task = [(0x316c, REQUEST, 0x11111111), (0x3172, REQUEST+4, 0x11111111)]
    for (a, b), route, gaps in product(groups.CASES, groups.ROUTES, range(3)):
        log.clear()
        obj.sequence(values[a], values[b], route, 3, 20, gaps)
        start = int(a != "F")
        restart = 0 if len(route) == 1 else (start if route[0] else int(b != "F"))
        assert log == polls*(start+restart)+task*2
        counts["sequences"] += 1
        counts["poll words"] += 2*(start+restart)
        counts["task words"] += 4


def audit(raw, vendor):
    assert sha256(raw).hexdigest() == lac.REFERENCE and sha384(vendor).hexdigest() == lac.VENDOR
    counts = Counter()
    high = tuple((i*73 % lac.N) << 37 for i in range(lac.N))
    for group in (0, 2):
        a, b = [panels(raw, vendor, group, h, counts) for h in (high, (0,)*lac.N)]
        assert only(a) == only(b)
        assert dict(a)[lac.BIAS+lac.SCALE] != dict(b)[lac.BIAS+lac.SCALE]
        assert all(p == q and (v == w or p == lac.BIAS+lac.SCALE or
                   0 <= p-lac.BIAS-lac.GAIN < 2*lac.N)
                   for (p, v), (q, w) in zip(a, b, strict=True))
        temperature(raw, vendor, group, counts)
        masks(raw, vendor, group, counts)
    print("Adjacent words and two BLM write sites", dict(counts))
    assert counts == {"whole": 28, "LAC calls": 576, "grid": 12, "sequences": 90,
                      "poll words": 240, "task words": 360}


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN"))
    args = parser.parse_args()
    audit(*(lac.apple() if args.apple else (p.read_bytes() for p in args.files)))
