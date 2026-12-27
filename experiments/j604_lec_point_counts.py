"""Does the four-bit field track the number of entries in either zone table?

Positive, ordered synthetic axes, no private inputs. No board records, device
calls or firmware writes. Vary only synthetic data in isolated test objects.
"""
import argparse
from hashlib import sha256
from itertools import product
from pathlib import Path
from struct import pack, unpack_from

import unicorn as uc

from bcal_direction import dcp_file
from bcal_isolation import (
    ALLOC, BANK, DATA, LENGTH, META, N, OBJ, OUTPUT, STACK, STREAM, WORK,
    arm, f32, get, put, run,
)
import j604_lec_early_mac as early
from j604_lec_control_matrix import VERSIONS
from j604_lec_staged import capacity as staged_capacity
from j604_linux_lus_check import apple, check
from j604_linux_output_reload import LUS, assume
from j604_linux_statistics import SHARED, capacity as public_capacity
from j604_lus_replay import Sandbox
from pza_generations import fetch


SHAPES = [(a, b, c) for a, b, c in product(range(1, 7), range(1, 6), range(1, 6))
          if 2*N*(a+b*c) <= 32768]
SEED = (4, 1, 2)


def specimen(shape):
    # Keep the gain group and shared prefix of current samples identical
    # across the six A lengths when B and C are held fixed.
    a, b, c = shape
    columns = list(range(b*c))+list(range(9, 9+a))
    return b"".join(pack("<H", 1+((j*271+i*11) % 1300)) for i in range(N) for j in columns)


def modern(d, shift, shape, samples):
    r = Sandbox(d)
    m = r.m
    for addr, n in ((BANK, LENGTH), (SHARED, 0x12000), (LUS, 0x80000)):
        m.mem_map(addr, n, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    put(m, OBJ+0x2485C, "II", 36, 56)
    put(m, OBJ+0x2486C, "I", 2800)
    put(m, OBJ+0x68, "Q", META)
    put(m, META+0x28, "I", SHARED-OUTPUT)
    put(m, OBJ+8, "Q", META)
    put(m, META, "Q", META+0x1000)
    put(m, STREAM, "Q", OUTPUT)
    m.mem_write(DATA, early.descriptor(shape, samples, step=2048))
    m.mem_write(ALLOC, samples)
    if shift:
        r.at(0x1A3AA8, staged_capacity)
    else:
        r.at(0x1A2A18, public_capacity)
    for pc, value in ((0x2C3570, 1), (0x2C4130, 3024), (0x2C415C, 1964),
                      (0x2C480C, 0), (0x2C5598, 1)):
        assume(r, pc+shift, value)
    check(r.call(0x2D37BC+shift, OBJ, DATA, 0, 0, ALLOC, 32768) == 0, "accept")
    check(get(m, OBJ+0x1C8, "IIB") == (len(samples), N, 1)
          and m.mem_read(WORK, len(samples)) == samples, "receiver size")
    trace = []

    def record(cpu, access, address, width, value, ctx):
        check(width == 4, "word store")
        trace.append((address-BANK, value & 0xFFFFFFFF))

    m.hook_add(uc.UC_HOOK_MEM_WRITE, record, begin=OUTPUT, end=SHARED+0x11FFF)
    r.call(0x2C3D40+shift, OBJ, STREAM)
    check(m.mem_read(WORK, len(samples)) == samples, "sample integrity")
    return trace


def selectors(d, shift):
    # In the software statistic, isolate lookup from accumulation. For
    # each node, set just that sample to 80 and the other samples to 0.
    m = Sandbox(d).m
    cases = 0
    for count in range(1, 7):
        put(m, OBJ+0x1A0, "6H", *(2048*k for k in range(1, 7)))
        for selected in range(count):
            put(m, STACK+0x40, "6H", *(80*int(k == selected) for k in range(6)))
            for ref in range(1, 2*count+2):
                expected = 0
                if ref <= 2 and selected == 0 or ref >= 2*count and selected == count-1:
                    expected = 80
                elif 2 < ref < 2*count:
                    expected = max(0, 80-40*abs(ref-2*(selected+1)))
                m.reg_write(arm.UC_ARM64_REG_S1, unpack_from("<I", pack("<f", ref/16))[0])
                m.reg_write(arm.UC_ARM64_REG_D3, unpack_from("<Q", pack("<d", ref/16))[0])
                run(m, 0x2C8998+shift, 0x2C8A14+shift, x15=OBJ+0x1A0, x2=count-1,
                    x3=STACK+0x40, x13=ref*1024, x16=count, sp=STACK)
                check(16384*f32(m, 5) == expected, "node selection")
                cases += 1
    check(cases == 203, "lookup count")
    print("203 individual-node tests, including samples 5 and 6.")


def matrix(d, shift, path=None):
    index = 0x4C8 if path is None else 0x4D8
    check(len(SHAPES) == 50, "shape coverage")
    for shape in [SEED] + [t for t in SHAPES if t != SEED]:
        a, b, c = shape
        samples = specimen(shape)
        if path is None:
            trace = modern(d, shift, shape, samples)
            expected = 34904, [0x1103C, 0x1103C], [20646]
        else:
            r, trace = early.receiver(d, path, shape, samples, step=2048)
            check(r.call(path[3], OBJ, STREAM, 0) == 1, "legacy update")
            expected = ((29178, [0x11000, 0x1103C], [13860, 20646]) if path == early.EARLY
                        else (37576, [0x1103C], [20646]))
        actual = (len(trace), [w for p, w in trace if p == 16],
                  [w for p, w in trace if p == index-0x204])
        check(actual == expected, "control or limit")
        early.verify_zones(trace, shape, samples, shift=index-0x4D8)
        knots = [v for p, v in trace if index+4 <= p <= index+24]
        check(knots == [2048*j for j in range(1, a+1)]+[0x3FFF]*(6-a), "axis and padding")
        gaps = [v for p, v in trace if index+28 <= p <= index+44]
        check(gaps == [32768]*(a-1)+[0]*(6-a), "reciprocal intervals")
        if shape == SEED:
            baseline = trace
        if (b, c) == (1, 2):
            for (p, v), (q, w) in zip(baseline, trace, strict=True):
                check(p == q and (v == w or index <= p <= index+44
                                  or 0x4800 <= p < 0x4800+12*N), "extra difference")
    print("50 layouts. All 26208 zone words checked per layout. No count-dependent control bit.")


def audit(raw):
    key = sha256(raw).hexdigest()
    if key == early.SOURCE["sha256"]:
        print("20B29")
        for path in (early.EARLY, early.LATER):
            matrix(early.original(raw), None, path)
    else:
        check(key in VERSIONS, "unrecognized build")
        name, shift = VERSIONS[key]
        print(name)
        matrix(raw[4096:], shift)
        selectors(raw[4096:], shift)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--staged", action="store_true")
    source.add_argument("--apple", choices=["20B29", "26B123"])
    source.add_argument("--file", type=Path, help="decoded DCP including header")
    args = p.parse_args()
    if args.staged:
        audit(dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4"))
    elif args.apple:
        audit(fetch(early.SOURCE) if args.apple == "20B29" else apple()[0])
    else:
        audit(args.file.read_bytes())
