"""Follow the LAS task, its descriptor and a simulated completion.

Descriptors contain arbitrary synthetic labels, never pointers to devices.
The harness exercises software only. No DMA or light output is simulated.
"""
import argparse
from collections import Counter
from itertools import product
from pathlib import Path

from j604_lec_geometry_packets import SHAPES
from j604_lec_las_history import LAYOUT, SITES, corpus, get, member, put, run, sources
from j604_lec_packet_lanes import BLM, CTRL, LEC, PORT, RAM, WRITE, Lane, programs, uc
from bcal_isolation import X
from pza_timing_override import code

# Compact positions. Open, dispatcher, threshold checks and DMA callback.
STEPS = {
    32818: (0x53a0, 0x3ce4, 0x3212, 0x327c, 0x103da5),
    32822: (0x53fa, 0x3d18, 0x32b2, 0x331c, 0x103dd5),
    30830: (0x5194, 0x3adc, 0x317a, 0x31e4, 0x103b99),
}
META, STREAM, RESULT = 0x500000, 0x501000, 0x800000
TEST_VALUE = 0x191abcdef00
CADENCE = 0x40298020


def descriptor(name, d):
    a, _, _, _ = LAYOUT[name]
    old = name.startswith("iPad") or "24B2083" in name
    site = a+(0x134 if name.startswith("MBP-24") else 0x13c if old else 0x1b4)
    start = site+(0x34 if old else 0x2c)
    end = site+(0x12c if old else 0x10c)
    assert code(d, end-4, end)[end-4] == ("str", "w2, [x8, w9, uxtw]")
    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    m.mem_map(0, 0x400000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(0, d[:0x400000])
    for addr, size in ((META, 8192), (RESULT, 4096)):
        m.mem_map(addr, size, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    put(m, STREAM, "QII", RESULT-0x6b4000, 0, 0)
    writes = []
    m.hook_add(uc.UC_HOOK_MEM_WRITE, lambda m, k, p, n, v, _: writes.append((p-RESULT, n, v)),
               begin=RESULT, end=RESULT+4095)
    record = META if old else META+0xe58
    run(m, site, site+8)
    label = m.reg_read(X+21)
    assert label == 0x6b4960

    def emit(h, w, value):
        writes.clear()
        put(m, record, "Q", value)
        run(m, a, a+20, x8=h, x9=w, x20=record+16)
        run(m, start, end, x0=STREAM, x20=META, x21=label)
        stride = (2*w+127) & ~127
        words = value >> 32, value & 0xffffffff, stride, stride*h
        assert writes == [(0x960+4*i, 4, words[i]) for i in (1, 0, 3, 2)]
        assert get(m, RESULT+0x960, "4I") == words
        return words

    return emit


def task(o, steps, shape, descriptor, bits, group, ok):
    h, w, split = shape
    init, work, gate, stop, callback = steps
    m, b, store = o.cpu, o.base, o.put
    task, status, queue = b+0x6794, b+0x6df4, b+0x68d0
    o.prepare(bits, 1, split, geometry=(h, w), tail=(0x450000,)*6)
    store(RAM+0xc34, get(m, RAM+0xc34, "I")[0] | 256)
    store(RAM+0xc40, 10, 0, 0, group | 0xa8)
    store(CADENCE, 4)
    store(PORT+0x960, *descriptor)
    o.go(init, init+18, r4=RAM+0x8404, r5=RAM)
    assert get(m, status+4, "II") == (h, w)
    assert get(m, status+4+0x118, "I") == (o.mapper,)
    assert get(m, task, "I") == (1,)
    # Threshold 10. One increment of 4 is too early, two plus half a tick suffice.
    for count, state in ((4, 0), (0, 1)):
        o.go(gate, stop, r8=CADENCE, r9=o.mapper)
        assert get(m, o.mapper+0x200, "I") == (count,)
        assert get(m, status, "I") == (state,)
    o.events.clear()
    o.go(work)
    assert get(m, task, "I") == (2,) and get(m, status, "I") == (0,)
    assert get(m, b+0x689c, "B") == (1,)
    assert get(m, status+4+8, "I") == (group,)
    ctrl = [v for k, a, _, v in o.events if k == WRITE and a == CTRL]
    assert len(ctrl) == (3 if steps == STEPS[30830] else 6)
    assert all(v & 60 == bits << 2 for v in ctrl)
    assert ctrl[-1] & 0x400
    assert get(m, PORT+0x70, "II") == (2 | group << 4,)*2
    assert get(m, PORT+0x6c, "I") == (0x11,)
    assert get(m, PORT+0x220, "I")[0] & 3 == 0
    assert get(m, PORT+0x200, "8I") == (0,)*8
    assert o.events[-1] == (WRITE, PORT+0x68, 4, 1)
    o.interrupt(147)
    assert get(m, status, "I") == (2,) and get(m, b+0x689c, "B") == (0,)
    o.go(work)
    assert get(m, task, "I") == (3,) and get(m, status, "I") == (0,)
    assert get(m, RAM+0xc44, "I") == (1,)
    high, low, stride, size = descriptor
    slots = high & 1023, low >> 7, stride >> 7, size >> 7
    assert get(m, queue, "10I") == (0, 0x1c4000, h*w, w, h, *slots, callback)
    assert get(m, queue+0x190, "3I") == (1, 0, 1)
    o.interrupt(73)
    assert get(m, queue+0x1a0, "B") == (1,)
    assert get(m, PORT+0x93c, "I") == (1,)
    assert get(m, PORT+0x944, "5I") == (0x710000, high & 1023, low & ~127, stride, size)
    assert get(m, PORT+0x166c, "3I") == (h*w*2, w*2, h)
    # No DMA engine. Supply either the completion or the error vector.
    o.interrupt(148 if ok else 150)
    assert get(m, queue+0x1a0, "B") == (0,)
    assert get(m, queue+0x190, "3I") == (int(not ok), int(ok), 1)
    assert get(m, status, "I") == (3 if ok else 4,)
    o.go(work)
    assert get(m, status, "I") == (0 if ok else 4,)
    assert get(m, task, "I") == (1 if ok else 3,)
    assert get(m, RAM+0x414, "I") == (int(ok),)
    if not ok:
        assert get(m, RAM+0x218, "I") == (0,)
        first = get(m, queue, "10I")
        # Supply idle and a new trigger as independent inputs. Check whether
        # the same queued descriptor is accepted, without adding a second one.
        store(PORT+0x93c, 0)
        o.interrupt(73)
        assert get(m, queue, "10I") == first
        assert get(m, queue+0x1a0, "B") == (1,)
        assert get(m, PORT+0x944, "5I") == (0x710000, high & 1023, low & ~127, stride, size)
        o.interrupt(148)
        assert get(m, queue+0x190, "3I") == (0, 1, 1)
        o.go(work)
        assert get(m, status, "I") == (0,) and get(m, task, "I") == (1,)
        assert get(m, RAM+0x414, "I") == (1,)
    assert get(m, RAM+0x218, "I") == (0x1a | (11 << 5),)
    for addr in (0x18, 0x118):
        assert get(m, RAM+addr, "I") == (0x1a if steps == STEPS[32818] else 0,)
    assert get(m, RAM+0xc44, "I") == (1,)
    assert get(m, CTRL, "I")[0] & 60 == bits << 2
    # Compare every observed port operation after removing only the tested bits.
    def normalized(addr, value):
        if value is None:
            return None
        if addr == CTRL:
            return value & ~60
        if addr in (PORT+0x70, PORT+0x74):
            return value & ~0x70
        return value
    return tuple((k, a, n, normalized(a, v)) for k, a, n, v in o.events)

def audit(family, decoded=None):
    raw = {n: z for n, c, z in family if c == LEC} | (decoded or {})
    versions, counts = set(), Counter()
    for name, d in corpus(family, decoded or {}):
        b, = [b for _, _, sp, _, _, b in programs(name, LEC, raw[name]) if sp == BLM]
        versions.add(b)
        o = Lane(raw[name], b)
        emit = descriptor(name, d)
        for shape in SHAPES:
            h, w, split = shape
            for ok in (True, False):
                desc = emit(h, w, TEST_VALUE)
                traces = {task(o, STEPS[len(b)], shape, desc, bits, group, ok)
                          for bits, group in product(range(16), range(8))}
                assert len(traces) == 1
                counts["first" if ok else "retry"] += 128
            # High bits beyond ten and low seven do reach the DCP descriptor.
            # The M3 only uses the middle range. Labels are not dereferenced.
            extra = emit(h, w, TEST_VALUE | (0xab << 43) | 0x7f)
            assert extra != desc
            task(o, STEPS[len(b)], shape, extra, 15, 0, True)
            counts["extra"] += 1
    n = 10 if decoded else 1
    assert len(versions) == (3 if decoded else 1)
    assert counts == {"first": n*512, "retry": n*512, "extra": n*4}
    print(n, "DCP and M3 pairs,", len(versions), "distinct BLM programs.", dict(counts))
    print("LAS descriptor, task and simulated notifications only. No hardware buffer contents.")


def main():
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--files", type=Path, help="register suite directory")
    args = parser.parse_args()
    args.file = args.apple = None
    audit(sources(args), None if args.staged else {name: member(name, args.files) for name in SITES})


if __name__ == "__main__":
    main()
