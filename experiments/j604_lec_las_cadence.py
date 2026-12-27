"""LAS threshold and delayed DCP acknowledgement, with private RAM only.

A tick here is one execution of the eligible Mapper branch. It is not a frame.
No system block requests, physical addresses or devices are used as inputs.
"""
import argparse
from pathlib import Path

from j604_lec_las_queue import (
    BLM, CADENCE, CTRL, LAYOUT, LEC, META, RAM, RESULT, SITES, STEPS, STREAM,
    Lane, corpus, get, member, programs, put, run, sources, uc,
)


def controls(name, d):
    a, p, _, _ = LAYOUT[name]
    if name.startswith("iPad"):
        threshold, clear = a+0x3d88, p+0x2c0
    elif "24B2083" in name:
        threshold, clear = a+(0x3dcc if "604x" in name else 0x3db4), p+0x2d0
    else:
        threshold, clear = a+(0x3e80 if "604x" in name else 0x3e60), p+0x3a4

    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    m.mem_map(0, 0x400000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(0, d[:0x400000])
    for addr, size in ((META, 8192), (RESULT, 4096)):
        m.mem_map(addr, size, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    put(m, META+0x68, "Q", META+0x100)
    put(m, STREAM, "QII", RESULT, 0, 0)
    log = []
    m.hook_add(uc.UC_HOOK_MEM_WRITE, lambda m, k, a, n, v, _: log.append((a-RESULT, n, v)))
    run(m, threshold, threshold+20, x8=0, x9=RESULT, x10=0)
    word, = get(m, RESULT+0xc40, "I")
    assert log == [(0xc40, 4, 0x00f000f0)] and word == 0x00f000f0

    def ack(value):
        put(m, RESULT+0xc44, "I", value)
        log.clear()
        run(m, clear, clear+48, x19=META, x20=STREAM)
        result, = get(m, RESULT+0xc44, "I")
        assert log == [(0xc44, 4, value & ~1)] and result == value & ~1
        return result

    for v in [0, 0xffffffff]+[1 << i for i in range(32)]:
        ack(v)
    return word, ack


def replay(o, steps, word, ack, bits):
    init, _, gate, stop, _ = steps
    o.prepare(bits, 1, 20)
    m = o.cpu
    mask = get(m, RAM+0xc34, "I")[0] | 256
    o.put(RAM+0xc34, mask)
    o.go(init, init+18, r4=RAM+0x8404, r5=RAM)
    o.put(RAM+0xc40, word)
    threshold = word & 65535
    count, request, status = o.mapper+0x200, o.base+0x6df4, RAM+0xc44
    assert get(m, o.base+0x6794, "I") == (1,)
    o.events.clear()
    trials = 0

    def tick(expected, accepted):
        nonlocal trials
        o.go(gate, stop, r8=CADENCE, r9=o.mapper)
        assert get(m, count, "I") == (expected,)
        assert get(m, request, "I") == (int(accepted),)
        trials += 1

    # Unused high halves and unrelated bits carry nonzero labels.
    o.put(status, 0x13579bde)
    due = []
    for step in range(1, threshold+1):
        o.put(CADENCE, 0xa5a50000 | step)
        first = max(1, (threshold-step//2+step-1)//step)
        due.append(first)
        o.put(count, 0)
        o.put(request, 0)
        for i in range(1, first):
            tick(i*step, False)
        tick(0, True)
        # Distinguish rounding from exact multiples at the two nearest inputs.
        start = max(0, threshold-step-step//2)
        if start:
            o.put(request, 0)
            o.put(count, start-1)
            tick(start-1+step, False)
        o.put(request, 0)
        o.put(count, start)
        tick(0, True)

    o.put(request, 0)
    o.put(count, 232)
    o.put(CADENCE, 4)
    o.put(RAM+0xc34, mask & ~256)
    tick(232, False)
    o.put(RAM+0xc34, mask)
    o.put(status, 0x13579bdf)
    for value in (236, 240, 244):
        tick(value, False)
    o.put(status, ack(get(m, status, "I")[0]))
    assert get(m, count, "I") == (244,) and get(m, request, "I") == (0,)
    tick(0, True)
    assert not o.events
    assert get(m, CTRL, "I")[0] & 60 == bits << 2
    return tuple(due), trials


def audit(family, decoded=None):
    raw = {n: z for n, c, z in family if c == LEC} | (decoded or {})
    versions, results = set(), []
    for name, d in corpus(family, decoded or {}):
        word, ack = controls(name, d)
        b, = [b for _, _, sp, _, _, b in programs(name, LEC, raw[name]) if sp == BLM]
        versions.add(b)
        o = Lane(raw[name], b)
        results.extend(replay(o, STEPS[len(b)], word, ack, bits) for bits in range(16))
    n = 10 if decoded else 1
    assert len(versions) == (3 if decoded else 1)
    assert len(results) == 16*n and len(set(results)) == 1
    due, trials = results[0]
    samples = {k: due[k-1] for k in (1, 2, 3, 4, 5, 7, 10, 11, 160, 240)}
    assert tuple(samples.values()) == (240, 120, 80, 60, 48, 34, 24, 22, 1, 1)
    print(n, "DCP/M3 pairs,", len(versions), "programs,", trials*len(results), "branch executions.")
    print("Step to first eligible request:", samples, "Delayed flag: 236, 240, 244, then 0.")
    print("No physical time or LAS contents inferred.")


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
