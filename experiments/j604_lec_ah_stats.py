"""Test the two sides of AH event 0x12. No physical mirror is assumed.

M3 sees synthetic row results. DCP sees separately assigned synthetic words.
Only calculated values are checked, including a hypothetical identity copy.
"""
from itertools import product

from bcal_isolation import META, OBJ, OUTPUT, STREAM, get, put, uc
from j604_lec_ah_report import (
    AH, ASC, CHECKS, CLOCK, CTRL, DESCENDING, GROUPS, LEVEL, PORT, RAM, configuration,
    headroom, main, model, summaries,
)
from j604_lec_ah_report import prepare as ah_prepare
from j604_lec_las_luts import Luts
from j604_lec_packet_lanes import WRITE

SHORT = PORT+0x704
READ = 0x6b5680
TIME = 0x123456abc00
PAD = tuple((0xa001+i) << 16 for i in range(8))
DUMMY = tuple(0xb1110000+i*51+1 for i in range(8))
MASK = 0xffffffff


def fields(zones, mode):
    _, rows = summaries(zones)
    g = tuple(sum(rows[i:i+4]) for i in range(0, 36, 4))
    mean = sum(g)//9
    step = max(a-b for a, b in zip(g, g[-1:]+g[:-1]))
    metric = {0: max(g)-min(g), 1: step, 3: max(g)}[mode]
    scaled = ((sum((v-mean)**2 for v in g)+8192) >> 14) // 9
    return max(g), min(g), metric, mean, scaled


def record(cpu, previous, zones, mode):
    values = fields(zones, mode)
    k, = get(cpu, AH+0x47c, "I")
    if previous:
        state = tuple(v*(1024+k) - ((k*p) >> 10) for v, p in zip(values, previous))
    else:
        state = tuple(v << 10 for v in values)
    assert get(cpu, AH+0x428, "5q") == state
    return state


def emit(o, state, timestamp, index):
    m = o.cpu
    amount, = get(m, RAM+0x103c, "I")
    shifts = [(amount >> n) & (31 if n == 16 else 15) for n in (0, 8, 4, 12, 16)]
    narrowed = tuple((v >> (18+s)) & (MASK if i == 4 else 65535)
                     for i, (v, s) in enumerate(zip(state, shifts)))
    assert get(m, AH+0x450, "5Q") == narrowed
    chunks = timestamp & 65535, (timestamp >> 16) & 65535, *narrowed[:4], narrowed[4] & 65535, narrowed[4] >> 16
    expected = tuple(h | v for h, v in zip(PAD, chunks))
    writes = [(p, n, v) for kind, p, n, v in o.events if kind == WRITE]
    assert writes == [(SHORT+4*i, 4, v) for i, v in enumerate(expected)] + [(SHORT-4, 4, 3)]
    assert get(m, SHORT, "8I") == expected
    assert get(m, PORT+0x1680, "8I") == DUMMY
    assert get(m, RAM+0x414, "I") == (index,)
    assert get(m, RAM+0x214+4*index, "I") == (0x172,)
    assert get(m, RAM+0x314+4*index, "I") == (timestamp >> 32,)
    return expected


def produce(o, block, mode, bits, flag, plan, *, count=0, shifts=None):
    ah_prepare(o, block, bits, False)
    m, w = o.cpu, o.put
    w(RAM+0xc34, (get(m, RAM+0xc34, "I")[0] & ~32) | (flag << 5))
    if shifts is not None:
        w(RAM+0x103c, shifts)
    assert get(m, RAM+0x67cc, "B") == (1,)
    w(AH+0x478, count)
    w(SHORT, *PAD)
    w(PORT+0x1680, *DUMMY)
    state, sends = (), {}
    for i, zones in enumerate(plan, count+1):
        stamp = TIME+i
        w(CLOCK, (stamp << 6) & MASK, stamp >> 26)
        headroom(o, *summaries(zones), mode)
        state = record(m, state, zones, mode)
        assert get(m, AH+0x478, "I") == (i,)
        if i % 160 == 0:
            sends[i] = emit(o, state, stamp, len(sends)+1)
        else:
            assert not any(k == WRITE for k, *_ in o.events)
            assert get(m, RAM+0x414, "I") == (len(sends),)
    assert get(m, CTRL, "I")[0] & 60 == bits << 2
    return sends


def consume(c, sent, view, high, j):
    m = c.m
    # Equal biases, different source and read positions. Only the test
    # explicitly named "copy" feeds the same words to both positions.
    put(m, OUTPUT+0x6b4704, "8I", *sent)
    put(m, OUTPUT+READ, "8I", *view)
    put(m, META+16, "I", high)
    put(m, OBJ+0x259f0, "I", j)
    dst = OBJ+0x24870+j*32
    m.mem_write(dst, b"\xa5"*32)
    c.reads.clear()
    c.part(0x2ce798, 0x2ce86c, x0=STREAM, x19=OBJ, x20=META, x21=OBJ+0x259f0)
    assert get(m, OBJ+0x259f0, "I") == (j+1,)
    assert c.reads == [(READ+4*i, 4) for i in range(8)]
    half = [v & 65535 for v in view]
    expected = (half[0] | half[1] << 16, high, *half[2:6], half[6] | half[7] << 16)
    assert get(m, dst, "8I") == (*expected, 0xa5a5a5a5)
    return expected


def audit(raw, vendor=None):
    o, blob = model(raw, vendor)
    c = Luts(raw)
    c.reads = []
    c.m.hook_add(uc.UC_HOOK_MEM_READ, lambda m, k, p, n, v, _: c.reads.append((p-OUTPUT, n)),
                 begin=OUTPUT+0x6b4000, end=OUTPUT+0x6b5800)
    cfg = configuration(o.grid, blob, 3)
    plan = [CHECKS]*158+[GROUPS, CHECKS]+[ASC]*160
    reference = produce(o, cfg, 3, 15, 0, plan)
    assert list(reference) == [160, 320]
    assert get(o.cpu, AH+0x47c, "I") == ((102 if vendor else 0),)
    assert get(o.cpu, RAM+0x103c, "I") == (0,)
    constant = produce(o, cfg, 3, 15, 0, [CHECKS]*160)[160]
    assert tuple(x & 65535 for x in constant[2:]) == (1120, 1120, 1120, 1120, 0, 0)
    first = reference[160]
    expected = (1046, 1193, 1046, 1120, 64849, 65535)
    if vendor:
        assert tuple(x & 65535 for x in first[2:]) == expected
    else:
        assert first == constant
    # Repeat varied inputs and selector controls. The AH reduction phase
    # is already scheduled; this does not test task enablement elsewhere.
    ramp = tuple((i*9+1) % 3000 for i in range(2016))
    for bits, flag in product(range(16), range(2)):
        assert produce(o, cfg, 3, bits, flag, plan) == reference
    for mode in (0, 1, 3):
        other = configuration(o.grid, blob, mode)
        for knobs in (0, 0x54321):
            assert list(produce(o, other, mode, 15, 0, [LEVEL, ramp, DESCENDING, GROUPS],
                                count=157, shifts=knobs)) == [160]
    upper = TIME >> 32
    for j in (0, 139):
        distinct = consume(c, first, DUMMY, upper, j)
        assert distinct == consume(c, reference[320], DUMMY, upper, j)
        copy = consume(c, first, first, upper, j)
        assert distinct != copy and (copy[0] | copy[1] << 32) == TIME+160
        for i in range(8):
            change = list(first)
            change[i] ^= 0xffff0000
            assert copy == consume(c, first, change, upper, j)
            change[i] ^= 1
            assert copy != consume(c, first, change, upper, j)
    print("26B123" if vendor else "26D5036l",
          "AH tasks 160/320 each publish eight halfwords.",
          "DCP reads a different range; an identity transfer is hypothetical.")


if __name__ == "__main__":
    main(audit)
