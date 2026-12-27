"""Offline J604 staged 26D5036l control, packing and embedded statistics.

Isolated BCAL fixture, no BLTS/LUS input. Also test statistics interpolation
on both builds using synthetic single-zone data. No live services or outputs.
"""
import argparse
from hashlib import sha256
from pathlib import Path
from struct import pack, unpack_from

import unicorn as uc

from bcal_direction import dcp_file
from bcal_isolation import (
    BANK, GROUPS, LENGTH, META, N, OBJ, OUTPUT, SIZE, STACK, STREAM, WORK, X, arm,
    f32, get, put, receive, run,
)
from j604_adcl_audit import read_blob
from j604_lec_columns import SAMPLES, subset
from j604_lec_control_matrix import STAGED, VERSIONS
from j604_linux_lus_check import apple, check
from j604_linux_output_reload import LUS, SHARED, STATS, assume
from j604_lus_replay import PC, Sandbox, fixture


def knots(d, shift):
    # Isolate only the lookup after one zone has been fetched. All values
    # are exactly representable. Supply matching integer and floating inputs.
    m = Sandbox(d).m
    put(m, OBJ+0x1A0, "4H", 2048, 4096, 6144, 8192)
    for mask in range(16):
        points = [0 if mask & (1 << j) else 40*(j+1) for j in range(4)]
        put(m, STACK+0x40, "4H", *points)
        expected = [points[0], points[0]]
        for lo, hi in zip(points, points[1:]):
            expected.extend(((lo+hi)//2, hi))
        expected.append(points[-1])
        for i, reference in enumerate(expected, 1):
            m.reg_write(arm.UC_ARM64_REG_S1, unpack_from("<I", pack("<f", i/16))[0])
            m.reg_write(arm.UC_ARM64_REG_D3, unpack_from("<Q", pack("<d", i/16))[0])
            run(m, 0x2C8998+shift, 0x2C8A14+shift, x15=OBJ+0x1A0, x2=3,
                x3=STACK+0x40, x13=i*1024, x16=4, sp=STACK)
            check(16384*f32(m, 5) == reference, "statistics interpolation")
    print("144 synthetic selections matched: endpoints, all four knots and three midpoints.")


def capacity(m, pc, *_):
    check(m.reg_read(X+21) == STREAM and get(m, STREAM+8, "II") == (0, 0), "stream")
    start = m.reg_read(X+8)+m.reg_read(X+1)
    m.reg_write(X+22, start)
    m.reg_write(X+23, m.reg_read(X+2))
    m.reg_write(X+19, start+4*m.reg_read(X+3))
    m.reg_write(X, 0x7B6000)
    m.reg_write(PC, 0x1A3AD0)


def embedded(m):
    # Target 5. Run the original four embedded providers after their
    # capability/target queries, then the common statistics computation.
    run(m, 0x2CCB3C, 0x2CCBC8, x20=OBJ, x24=OBJ+0x2BE70, x0=STREAM, sp=STACK)
    run(m, 0x2D8CF0, 0x2D8D08, x1=STACK+0x1E0)
    run(m, 0x2D8C9C, 0x2D8CBC, x19=STACK+0xC8, sp=STACK)
    run(m, 0x2D8C08, 0x2D8C28, x19=STACK+0x80, sp=STACK)
    run(m, 0x2D8B60, 0x2D8BAC, x0=5, x21=STACK+0x3C, x20=STACK+0x38, x19=STACK+0x34, sp=STACK)
    run(m, 0x2CCC80, 0x2CD114, x20=OBJ, x23=STREAM, sp=STACK)


def receiver(d, mini):
    r = Sandbox(d)
    m = r.m
    for addr, n in ((BANK, LENGTH), (SHARED, 0x12000), (LUS, 0x80000)):
        m.mem_map(addr, n, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    check(len(mini) == SAMPLES+SIZE+1 and mini[:4] == b"LCDA" and mini[12:16] == b"LACB",
          "expected isolated BCAL input")
    sample = mini[SAMPLES:SAMPLES+SIZE]
    receive(m, mini[12:], sample)
    put(m, META+0x28, "I", SHARED-OUTPUT)
    put(m, OBJ+8, "Q", META)
    put(m, META, "Q", META+0x1000)
    r.at(0x1A3AA8, capacity)
    for pc, answer in ((0x2C7A00, 1), (0x2C85C0, 3024), (0x2C85EC, 1964),
                       (0x2C8C9C, 0), (0x2C9A28, 1)):
        assume(r, pc, answer)
    trace, selections = [], []

    def record(cpu, access, addr, n, value, _):
        check(n == 4, "stream width")
        trace.append((addr, value & 0xFFFFFFFF))

    m.hook_add(uc.UC_HOOK_MEM_WRITE, record, begin=OUTPUT, end=SHARED+0x11FFF)
    r.at(0x2CCE80, lambda cpu, pc, *_: selections.append(pc))
    return r, trace, selections


def trial(d, mini):
    r, trace, selections = receiver(d, mini)
    m = r.m
    sample = mini[SAMPLES:SAMPLES+SIZE]
    r.call(0x2C81D0, OBJ, STREAM)
    check(len(trace) == 34904 and [v for a, v in trace if a == BANK+16] == [0x1103C]*2,
          "staged control")
    check(get(m, BANK+0x2C4, "I") == (20646,) and get(m, BANK+0x4C8, "I") == (0x020104,),
          "full scale and axis counts")
    for start, stride, left, right, width in GROUPS:
        locations = [a for a, _ in trace if BANK+start <= a < BANK+start+4*stride*N]
        check(locations == list(range(BANK+start, BANK+start+4*stride*N, 4)), "zone coverage")
        for i in range(N):
            values = unpack_from("<6H", sample, 12*i)[left:right]
            bits = sum((value & ((1 << width)-1)) << (16*j) for j, value in enumerate(values))
            check(m.mem_read(BANK+start+4*stride*i, 4*stride) == bits.to_bytes(4*stride, "little"),
                  "staged zone output")
    embedded(m)
    check(len(selections) == N and m.mem_read(WORK, SIZE) == sample, "staged selection")
    check(sorted(a for a, _ in trace[34904:]) == list(range(STATS, STATS+140, 4)), "statistics")
    return trace[:34904], get(m, STATS, "35I")


def staged(d, mini):
    names = [unpack_from("<I", d, 0x87F0C0+8*i)[0] for i in range(12)]
    check([i+1 for i, p in enumerate(names) if d.startswith(b"DispTarget604\0", p)] == [5],
          "target selector")
    check([unpack_from("<I", d, 0x87B630+8*i)[0] for i in range(4)] ==
          [0x2D8CE0, 0x2D8C50, 0x2D8BBC, 0x2D8B18], "embedded providers")
    base, stats = trial(d, mini)
    alternate = set()
    for mask in range(1, 16):
        out, values = trial(d, subset(mini, mask))
        for (a, v), (addr, word) in zip(base, out, strict=True):
            check(a == addr and (word == v or BANK+0x4800 <= addr < BANK+0x4800+SIZE),
                  "extra stream change")
        check([j for j, (x, y) in enumerate(zip(stats, values)) if x != y] ==
              ([0, 1] if mask & 1 else []), "staged statistics delta")
        if mask & 1:
            alternate.add(values)
    check(len(alternate) == 1, "staged column effect")
    print("Staged, embedded parameters: 16 subsets, 34904 configuration writes each. "
          "S3 alone accounts for the first two statistics changes.")


def audit(raw, saved=None):
    key = sha256(raw).hexdigest()
    check(key in VERSIONS, "expected pinned build")
    label, shift = VERSIONS[key]
    print(label)
    d = raw[4096:]
    knots(d, shift)
    if key == STAGED:
        staged(d, fixture()[0])
        if saved:
            staged(d, read_blob(saved/"A-original.adcl"))
    else:
        check(saved is None, "use j604_lec_columns.py for 26B123 board data")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--staged", action="store_true")
    src.add_argument("--apple", action="store_true", help="26B123, interpolation only")
    src.add_argument("--file", type=Path, help="decoded DCP with 4096-byte header")
    p.add_argument("--pair", type=Path, help="26D5036l only, read only A-original.adcl")
    args = p.parse_args()
    if args.staged:
        audit(dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4"), args.pair)
    else:
        audit(apple()[0] if args.apple else args.file.read_bytes(), args.pair)
