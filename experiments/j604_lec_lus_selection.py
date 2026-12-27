"""Direct LUS row selection versus all prepared pages, on synthetic BCAL.

26B123 uses the public board rows in private memory. The order control uses
separate synthetic records. Nothing is sent to a driver or display.
"""
import argparse
from hashlib import sha256, sha384
from pathlib import Path

from bcal_isolation import OBJ, SIZE, STACK, STREAM, X, get, put, run, uc
from j604_lec_register_sources import REFERENCE, STAGED, sources
from j604_linux_output_reload import LUS, OFFSET, SHIFT, VENDOR, Reload, fixture

# Positions in the 26B123 inner image. The corresponding 26D5036l fragments
# have a common displacement and are checked separately if supplied.
SET, PICK, ROW, FINISH = 0x2c13b8, 0x2c55a4, 0x2c5bd0, 0x2c5cd0
TESTS = (*range(13), 65535, 65536, 131070)
CLASSES = [list(range(8)), [8, 9, 11], [10, 12]]


def limits(group):
    return OBJ+0x348+group*72


def setter(m, total, delta=0):
    run(m, SET+delta, SET+delta+4, x0=OBJ, x1=total)
    assert get(m, OBJ+0x90, "I") == (total,)


def choose(m, delta=0):
    run(m, PICK+delta, ROW+delta, x19=STREAM, x20=OBJ, sp=STACK)
    return m.reg_read(X+22)


def public(d, vendor, group):
    t = Reload(d, vendor, fixture()[0], group, 1)
    m = t.m
    assert get(m, limits(group)+0x28, "9H") == tuple(range(2, 11))
    assert get(m, limits(group)+0x3e, "4H") == (10, 9, 2, 4)
    table, n = get(m, OBJ+0x430+32*group, "2Q")
    assert n == 130
    seen = []

    def row(cpu, *_):
        assert cpu.reg_read(X+22) == 0
        seen.append(cpu.reg_read(X+23)-table)

    t.r.at(0x2c5c44, row)
    baseline = None
    for total in TESTS:
        setter(m, total)
        for zero in (False, True):
            seen.clear()
            port, writes, reads, (obj, storage), shared = t.event("full", zero)
            assert seen == [68*2*i for i in range(10)]
            assert obj[0x90:0x94] == total.to_bytes(4, "little")
            if baseline is None:
                assert not total and not zero and any(port[OFFSET:OFFSET+SIZE])
                baseline = port, writes, reads, obj, storage, shared
            ref, stores, samples, state, arrays, memory = baseline
            assert (writes, reads, storage, shared) == (stores, samples, arrays, memory)
            assert obj[:0x90]+obj[0x94:] == state[:0x90]+state[0x94:]
            expected = ref[:OFFSET]+bytes(SIZE)+ref[OFFSET+SIZE:] if zero else ref
            assert port == expected
    # Compare the cache handoff with two different inputs on fresh instances.
    for total in (2, 10):
        u = Reload(d, vendor, fixture()[0], group, 1)
        setter(u.m, total)
        assert u.luscaches() == t.pages
    classes = [[j for j, p in enumerate(t.pages) if p == page]
               for i, page in enumerate(t.pages) if page not in t.pages[:i]]
    assert classes == CLASSES
    return t.pages


def mock(d, delta, descending, full):
    # Use new records with unique labels for each of the 130 rows.
    # Only the order of the synthetic thresholds differs between tests.
    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    m.mem_map(0, 0x400000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(0, d[:0x400000])
    data, dest = OBJ+0x1000, LUS+SHIFT
    for a, size in ((OBJ, 0x4000), (STACK & ~4095, 4096), (STREAM & ~4095, 4096),
                    (dest, 4096)):
        m.mem_map(a, size, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    put(m, OBJ+0xb0, "I", 0)
    put(m, OBJ+0x420, "4Q", data, 0, data, 130)
    thresholds = tuple(range(10, 1, -1) if descending else range(2, 11))
    put(m, limits(0)+0x28, "9H", *thresholds)
    put(m, limits(0)+0x3e, "4HB", 10, 9, 2, 4, 1)
    put(m, STREAM, "QII", dest-0x6e8000, 0, 0)
    for i in range(130):
        put(m, data+68*i, "I", i+1)
        put(m, data+68*i+60, "I", 1)
    n, indices = 0, set()
    for total in (range(131071) if full else TESTS):
        setter(m, total, delta)
        index = choose(m, delta)
        expected = 10-total if descending and 2 <= total <= 10 else 0
        assert index == expected
        indices.add(index)
        n += 1
        if total in TESTS:
            run(m, ROW+delta, FINISH+delta)
            tags = [1+20*index+2*j if index < 4 else 1+40+10*index+j for j in range(10)]
            assert get(m, dest, "200I") == tuple(tags)+(0,)*190
    assert indices == (set(range(9)) if descending else {0})
    return n


def audit(raw, vendor, staged=None, full=False):
    assert sha256(raw).hexdigest() == REFERENCE and sha384(vendor).hexdigest() == VENDOR
    d = raw[4096:]
    pages = [public(d, vendor, group) for group in (0, 2)]
    assert len(set(pages[0]+pages[1])) == 6
    checks = [mock(d, 0, order, full) for order in (False, True)]
    if staged is not None:
        assert sha256(staged).hexdigest() == STAGED
        other, delta = staged[4096:], 0x4490
        for i, j in ((SET, SET+8), (PICK, 0x2c5604), (0x2c5bb0, FINISH),
                     (0x2c6050, 0x2c60ec)):
            assert d[i:j] == other[i+delta:j+delta]
        checks += [mock(other, delta, order, full) for order in (False, True)]
    print("26B123: 64 configurations, 640 direct row selections, 4 cache builds.")
    print("13 pages per group, 3 byte patterns per group, 6 total. Direct index 0.")
    print(sum(checks), "synthetic selections. Only the reversed-order control used all nine indices.")


def main():
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", type=Path, required=True, help="directory with 26B123.dcp and 26B123.dven")
    parser.add_argument("--staged", action="store_true", help="also compare the 26D5036l fragments")
    parser.add_argument("--full", action="store_true", help="check all 131071 sums in the synthetic runs")
    args = parser.parse_args()
    args.file = None
    audit((args.files / "26B123.dcp").read_bytes(), (args.files / "26B123.dven").read_bytes(),
          sources(args)[0][2] if args.staged else None, args.full)


if __name__ == "__main__":
    main()
