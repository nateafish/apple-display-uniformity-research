"""Follow row summaries into block 58 on private virtual CPUs.

No hardware access, live queries or panel data. M3 receives synthetic LTS
and AH inputs separately. Their real sampling times and taps are unknown.
"""
import argparse
from hashlib import sha256, sha384
from itertools import product
from pathlib import Path
from struct import pack

from j604_lec_current_reports import (
    CLOCK, COEFF, CTRL, CURRENT, HISTORY, Joint, N, PENDING, Parser, RAM, REFERENCE,
    RETAINED, SAVED, SHARED, STAGED, STORED, columns, contribution, get, scaling, uc,
)
from j604_lec_lts_grid import OBJ, STACK, STREAM
from j604_lec_packet_lanes import PORT, READ
from j604_lec_writeback_rows import sources

AH, PAGE, CACHE = RAM+0x6f48, RAM+0x36b0, RAM+0x85f0
FACTOR = 113595
ASC = tuple((r//4+1)*256 for r in range(36) for _ in range(56))
DESCENDING = ASC[::-1]
LEVEL = (1280,)*N
CHECKS = tuple(2048 if i % 2 else 512 for i in range(N))
GROUPS = (2048,)*(N//2-112) + (1280,)*224 + (512,)*(N//2-112)


def board_data(raw, vendor):
    assert sha256(raw).hexdigest() == (REFERENCE if vendor else STAGED)
    if vendor:
        assert sha384(vendor).hexdigest() == columns.VENDOR
        parser = Parser(raw[4096:])
        parser.entire_vendor(vendor)
        blob, = [value for kind, _, value, _ in parser.requests if kind == 48]
    else:
        # Fabricated group map, not a copy of any board LUT.
        data = bytearray(372)
        data[0], data[4], data[12] = 1, 9, 20
        data[16:52] = bytes(i//4 for i in range(36))
        data[86:88] = bytes((3, 3))
        data[88:97] = bytes(range(9))
        blob = bytes(data)
    assert len(blob) == 372 and blob[4] == 9
    assert blob[16:52] == bytes(i//4 for i in range(36))
    assert blob[86:88] == bytes((3, 3)) and blob[88:97] == bytes(range(9))
    return blob


def configuration(g, blob, mode):
    # Vary only the low selector in counterfactual cases. Use the original
    # receiver, followed by the AH portion of the DCP configuration stream.
    assert mode in (0, 1, 3)
    data = blob[:86] + bytes([mode]) + blob[87:]
    assert (data == blob) == (mode == 3)
    # The previous pass may have translated beyond scaling()'s shorter stop.
    g.m.ctl_flush_tb()
    assert scaling(g, 9, data) == (FACTOR, 9)
    assert get(g.m, OBJ+0x226, "2B") == (mode, 3)
    g.part(0x2cbd68, 0x2cc688, x19=STREAM, x20=OBJ, sp=STACK)
    assert get(g.m, SHARED+0xd98, "36I") == tuple(i//4 for i in range(36))
    assert get(g.m, SHARED+0xeb0, "9I") == tuple(range(9))
    assert get(g.m, SHARED+0xef0, "I") == (12+mode,)
    return bytes(g.m.mem_read(SHARED+0xd7c, 0x1040-0xd7c))


def prepare(o, block, bits, zero):
    o.start_pair(bits, zero, False)
    m, w = o.cpu, o.put
    m.mem_write(RAM+0xd7c, block)
    w(RAM+0xc34, get(m, RAM+0xc34, "I")[0] | 24)
    w(RAM+0xd74, 24, 64)  # synthetic initial state and timing divisor
    w(RAM+0x36fc, 9, 1, 1, FACTOR)
    o.go(0x410a, 0x4120)
    o.go(0x42bc, 0x43fe, r10=AH, r6=0)
    assert get(m, AH, "3I") == (36, 56, 9)


def summaries(zones):
    assert len(zones) == N and 0 <= min(zones) <= max(zones) < 16384
    rows = [zones[i:i+56] for i in range(0, N, 56)]
    return tuple(map(max, rows)), tuple(map(sum, rows))


def headroom(o, maxima, totals, mode, *, high=False):
    # These two sets of hardware results are inputs. Nothing in the model
    # derives them from BCAL or treats M3 as an electrical simulation.
    m, w = o.cpu, o.put
    assert len(maxima) == len(totals) == 36
    assert max(maxima) < 1 << 14 and max(totals) < 1 << 21
    peak_pad, sum_pad = (0xc000c000, 0xffe00000) if high else (0, 0)
    w(PORT+0x54c, *(lo | hi << 16 | peak_pad for lo, hi in zip(maxima[::2], maxima[1::2])))
    w(PORT+0x5d8, *(total | sum_pad for total in totals))
    w(RAM+0x6f40, 3)  # AH reduction task ready
    o.events.clear()
    o.go(0x456c, 0x4ec8)  # includes 0x765c, before any following output request
    reads = [PORT+0x54c+4*(r//2) for r in range(36)]
    reads += [PORT+0x5d8+4*r for r in range(36)]
    assert o.events[:72] == [(READ, p, 4, None) for p in reads]
    groups = tuple(sum(totals[i:i+4]) for i in range(0, 36, 4))
    step = max(a-b for a, b in zip(groups, groups[-1:]+groups[:-1]))
    metric = {0: max(groups)-min(groups), 1: step, 3: max(groups)}[mode]
    assert get(m, AH+0x384, "9I") == groups
    assert get(m, AH+0x3c4, "4I") == (max(maxima), max(groups), min(groups), metric)
    total, voltage = get(m, AH+0x484, "2I")
    assert total == sum(totals) and get(m, CACHE, "4I") == (total, voltage, max(maxima), metric)
    return voltage, max(maxima), metric


def run_pair(o, block, mode, bits, zero, a, b, *, high=False):
    prepare(o, block, bits, zero)
    m = o.cpu
    stages = []
    for i, (tags, zones) in enumerate(((1024, a), (1280, b))):
        o.put(CLOCK, (1+i)*10*64, 0)
        o.launch(120, pack(">2016H", *([tags]*N)), RETAINED if i else SAVED, i == 0)
        for k in range(36):
            o.tick(k)
        raw, _ = contribution(tags, 1331, o.coeff)
        assert get(m, STORED, "Q") == (raw*N,)
        stages.append(headroom(o, *summaries(zones), mode, high=high))
        if not i:
            assert get(m, CURRENT, "4I") == (0,)*4
    scalar = (raw*N*FACTOR >> 18) & 0xffffffff
    old, _ = contribution(1024, 1331, o.coeff)
    assert scalar != (old*N*FACTOR >> 18) & 0xffffffff
    assert get(m, CURRENT, "4I") == (scalar, *stages[0])
    o.go(0x780c)
    assert get(m, PENDING, "I") == (1,) and get(m, RAM+0x218, "I") == (0x179,)
    assert get(m, PAGE+8, "4I") == (scalar, *stages[0])
    assert get(m, CTRL, "I")[0] & 60 == bits << 2
    assert get(m, COEFF, "35I") == o.coeff and not o.touches
    return bytes(m.mem_read(PAGE, 76)), bytes(m.mem_read(HISTORY, 4*N)), tuple(stages)


def model(raw, vendor):
    blob = board_data(raw, vendor)
    o = Joint(raw, vendor)
    o.grid.m.mem_map(SHARED+0x2000, 0x2000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    return o, blob


def audit(raw, vendor=None):
    o, blob = model(raw, vendor)
    assert {sum(zones) for zones in (ASC, DESCENDING, CHECKS, GROUPS, LEVEL)} == {2580480}
    assert all(a != b for a, b in zip(CHECKS, CHECKS[::-1]))
    histories, scalars, trials = set(), set(), 0
    for mode, ordered in ((3, (516096, 516096)), (0, (458752, 458752)), (1, (57344, 458752))):
        cfg = configuration(o.grid, blob, mode)
        page, history, stages = run_pair(o, cfg, mode, 15, False, ASC, DESCENDING)
        assert tuple(m for v, p, m in stages) == ordered
        histories.add(history)
        scalars.add(page[8:12])
        trials += 1
        if mode != 3:
            continue
        template = run_pair(o, cfg, mode, 15, False, CHECKS, GROUPS)
        trials += 1
        scalars.add(template[0][8:12])
        histories.add(template[1])
        assert tuple(t[1:] for t in template[2]) == ((2048, 286720), (2048, 458752))
        assert run_pair(o, cfg, mode, 15, False, CHECKS[::-1], GROUPS) == template
        trials += 1
        for bits, zero, high in product(range(16), (False, True), (False, True)):
            assert run_pair(o, cfg, mode, bits, zero, CHECKS, GROUPS, high=high) == template
            trials += 1
        for a, b, peak, metric in ((GROUPS, CHECKS, 2048, 458752), (CHECKS, LEVEL, 2048, 286720),
                                    (LEVEL, CHECKS, 1280, 286720)):
            data, history, fields = run_pair(o, cfg, mode, 15, False, a, b)
            assert fields[0][1:] == (peak, metric) and fields[0] != fields[1]
            histories.add(history)
            scalars.add(data[8:12])
            trials += 1
    assert len(histories) == len(scalars) == 1 and trials == 72
    print("26B123 public BLAH" if vendor else "26D5036l synthetic groups", trials,
          "two-task trials. AH peak and group fields lag one reduction behind the latest LTS scalar.")


def main(check=audit):
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--file", type=Path, help="decoded 26D5036l")
    group.add_argument("--files", type=Path, nargs=2, help="26B123.dcp J604_DVEN.im4p")
    group.add_argument("--apple", action="store_true", help="two public 26B123 members in memory")
    args = parser.parse_args()
    if args.apple:
        from j604_linux_lus_check import apple
        check(*apple())
    elif args.files:
        check(*(p.read_bytes() for p in args.files))
    else:
        check(sources(args)[0][2])


if __name__ == "__main__":
    main()
