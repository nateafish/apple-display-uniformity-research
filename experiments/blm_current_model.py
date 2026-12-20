"""Replay the embedded powerlog scalar path in synthetic memory. No device operations."""

import json
import struct

import unicorn as uc
from lac_read import check, validate
from pza_m3 import CODE, RAM, STACK, image
from unicorn import arm_const as reg

m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
m.mem_map(CODE, 0x9000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
m.mem_write(CODE, image(validate()))
m.mem_map(RAM, 0x12000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)


def put(addr, fmt, *vals):
    m.mem_write(RAM + addr, struct.pack("<" + fmt, *vals))


def run(pc, stop, **kwargs):
    for name, value in kwargs.items():
        m.reg_write(getattr(reg, "UC_ARM_REG_" + name.upper()), value)
    m.emu_start(pc | 1, stop, count=5000)
    check(m.reg_read(reg.UC_ARM_REG_PC) == stop, "unexpected stop")


def sample(terms, factor):
    m.mem_write(RAM, bytes(0x12000))
    # Begin at accumulation of each already converted contribution. The code
    # earlier in this loop has several decoding branches. No panel inputs here.
    put(0x6C84 + 0x1E, "B", 1)
    for v in terms:
        run(0x103A4C, 0x103A6C, r8=RAM + 0x6C84, r5=v, r10=0)
    run(0x103BEE, 0x103BFC, r8=RAM + 0x6C84, sp=STACK)
    run(0x107640, 0x107648, r8=STACK + 8, r11=RAM + 0x85C8)
    put(0x3708, "I", factor)
    # No time counter, real voltage or lookup values. Intervening arithmetic
    # for other output fields uses dummy zeros.
    run(0x1076EA, 0x1077EC, r4=RAM, r6=0, r9=RAM + 0x8578, r11=RAM + 0x85F0, sp=STACK)
    run(0x107878, 0x107898, r0=RAM, r3=RAM + 0x8578, r5=RAM + 0x73D8)
    return struct.unpack("<I", m.mem_read(RAM + 0x36B8, 4))[0]


if __name__ == "__main__":
    tests = []
    for terms in [[0, 0], [33, 70], [70, 33], [103, 0], [0xFFFFFF00, 0x20123]]:
        for factor in [1, 0x8000, 0x42123, 0x180100]:
            result = sample(terms, factor)
            expected = (((sum(terms) * factor) & ((1 << 64) - 1)) >> 18) & 0xFFFFFFFF
            check(result == expected, "scalar mismatch")
            tests.append([terms, factor, result])
    check(tests[4:8] != tests[:4] and len({t[2] for t in tests}) >= 5, "positive control")
    print(
        json.dumps(
            {
                "synthetic_cases": len(tests),
                "all_match": True,
                "different_distributions_same_sum": [tests[i][2] for i in [6, 10, 14]],
                "factor_control": [t[2] for t in tests[4:8]],
            },
            indent=2,
        )
    )
