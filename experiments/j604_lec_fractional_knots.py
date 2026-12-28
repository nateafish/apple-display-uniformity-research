"""Follow fractional inputs through the four BCAL knots, in private RAM.

Separate the integer interval search, floating point interpolation and final
clamp. All fixtures are synthetic. Only arithmetic checkpoints are compared
between the two builds, whose surrounding calibration inputs differ.
"""

import argparse
from collections import Counter
from hashlib import sha256, sha384
from pathlib import Path
from struct import pack_into

import j604_lec_lac_replay as replay
import j604_lec_reference_sweep as sweep
import j604_lec_staged as staged
from bcal_isolation import OBJ, STREAM, WORK, X, get

N = replay.N
AXIS = (512, 1024, 1536, 2048)
VALUES = (80, 592, 1104, 1616)
FIRST, LAST, UPPER, MIX, ADD, DONE = (0x2c89f0, 0x2c89e8, 0x2c8a3c,
                                       0x2c8ab4, 0x2c8a14, 0x2c8a2c)


def fixture(point, delta, values=VALUES):
    data = bytearray(sweep.fixture(4, values))
    pack_into("<H", data, 32, 4096+delta)
    pack_into("<12H", data, 94, *([point]*12))
    pack_into("<4H", data, 241, *AXIS)
    return bytes(data)


def predict(ref, values):
    # First inclusive interval in ascending order. In the boundary bin
    # the floating input may already be greater than its upper endpoint.
    integer = int(ref)
    if integer <= AXIS[0]:
        return (FIRST,), values[0]
    if integer > AXIS[-1]:
        return (LAST,), values[-1]
    j = next(i for i, k in enumerate(AXIS) if integer <= k)
    if ref >= AXIS[j]:
        return (UPPER,), values[j]
    weight = (ref-AXIS[j-1])/(AXIS[j]-AXIS[j-1])
    return (UPPER, MIX), values[j-1]*(1-weight)+values[j]*weight


class Observe:
    def __init__(self, r, shift):
        self.routes, self.before, self.after = Counter(), Counter(), Counter()

        def checkpoint(m, pc, *_):
            tag = pc-shift
            if tag == ADD:
                self.before[m.reg_read(X+13), sweep.measured(m, 1),
                            sweep.measured(m, 5), sweep.measured(m, 0)] += 1
            elif tag == DONE:
                self.after[sweep.measured(m, 5)] += 1
            else:
                self.routes[tag] += 1

        for pc in (FIRST, LAST, UPPER, MIX, ADD, DONE):
            r.at(pc+shift, checkpoint)
        r.m.ctl_flush_tb()

    def check(self, point, delta, values):
        ceiling = 4096+delta
        ref = point*ceiling/4096
        route, offset = predict(ref, values)
        assert self.routes == Counter({pc: N for pc in route})
        assert self.before == Counter({(int(ref), ref, offset, ceiling): N})
        assert self.after == Counter({max(0, min(ceiling, ref+offset)): N})
        for c in (self.routes, self.before, self.after):
            c.clear()
        return offset


def primary(raw, vendor, group):
    code = raw[4096:]
    t = replay.Reload(code, vendor, fixture(512, 0), group, 1)
    replay.configure(t, tuple((i*73 % N) << 37 for i in range(N)))
    observer = Observe(t.r, 0)

    def run(mini):
        request = replay.isolated(code, mini)
        assert t.r.accept(*request)
        t.samples = request[3]
        trace, _ = replay.full(t)
        assert len(trace) == 36507
        words = dict(trace)
        return tuple(words[sweep.COEFF+4*i] for i in range(35))

    return observer, run


def secondary(other):
    assert sha256(other).hexdigest() == staged.STAGED
    r, trace, selections = staged.receiver(other[4096:], fixture(512, 0))
    observer = Observe(r, staged.VERSIONS[staged.STAGED][1])

    def run(mini):
        trace.clear()
        selections.clear()
        sample = mini[staged.SAMPLES:-1]
        staged.receive(r.m, mini[12:], sample)
        r.call(0x2c81d0, OBJ, STREAM)
        staged.embedded(r.m)
        assert len(trace) == 34939
        assert sorted(a for a, _ in trace[-35:]) == list(range(staged.STATS, staged.STATS+140, 4))
        assert r.m.mem_read(WORK, staged.SIZE) == sample
        return get(r.m, staged.STATS, "35I")

    return observer, run

def sweep_model(observer, run):
    baseline = {}
    for point in AXIS:
        for delta in range(-8, 9):
            result = run(fixture(point, delta))
            offset = observer.check(point, delta, VALUES)
            baseline[point, delta] = offset, result
        assert baseline[point, 0][0] == baseline[point, 1][0]
        assert baseline[point, 0][1] != baseline[point, 1][1]
    for j, point in enumerate(AXIS[:-1]):
        values = list(VALUES)
        values[j+1] += 128
        for delta in (0, 1, 2, 3, 4, 7, 8):
            result = run(fixture(point, delta, values))
            offset = observer.check(point, delta, values)
            changed = point*delta >= 4096
            old_offset, old_result = baseline[point, delta]
            assert (offset != old_offset) == changed
            assert (result != old_result) == changed
    return baseline


def audit(raw, vendor, other=None):
    assert sha256(raw).hexdigest() == replay.REFERENCE
    assert sha384(vendor).hexdigest() == replay.VENDOR
    a = sweep_model(*primary(raw, vendor, 0))
    b = sweep_model(*primary(raw, vendor, 2))
    assert a == b
    if other is not None:
        c = sweep_model(*secondary(other))
        assert [c[k][0] for k in a] == [a[k][0] for k in a]
    count = 89*(2+int(other is not None))
    print(count, "passes,", count*N, "zone additions checked. Next column starts at knot+1.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN"))
    other = parser.add_mutually_exclusive_group()
    other.add_argument("--staged", action="store_true")
    other.add_argument("--second", type=Path)
    args = parser.parse_args()
    main, vendor = replay.apple() if args.apple else (p.read_bytes() for p in args.files)
    second = args.second.read_bytes() if args.second else None
    if args.staged:
        from j604_lec_register_sources import sources
        second = sources(argparse.Namespace(file=None, staged=True))[0][-1]
    audit(main, vendor, second)
