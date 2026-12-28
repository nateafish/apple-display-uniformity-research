#!/usr/bin/env python3
"""Compare both ends of the AH eight-word record using only separate private RAM.

Run with --files DIR for entirely offline input, or --apple for pinned public
archive members. No device access or simulated transfer between the two sides.
"""

import argparse
import json
from pathlib import Path

import unicorn as uc
from unicorn import arm_const as arm

import j604_lec_2021 as old
import j604_lec_m4_pair as m4
from bcal_isolation import META, OBJ, OUTPUT, STREAM, get, put, run
from j604_lec_reader_family import fetch
from j604_lec_register_sources import TH
from j604_lec_writeback_rows import REFERENCE
from j604_linux_lus_check import MEMBER
from pza_external import apple_member, blms, normalized, sha


# Offsets into the pinned, normalized DCP files. Each slice ends at the
# instruction following the last store, before the ring rollover branch.
# start, size, ring offset, counter register, relative source offset
DIRECT, ALT, NEW = 0x290714, 0x291690, 0x6b5680
OLD = (
    ((0x11ecec, 0xd4, 0x23be8, 22, DIRECT), (0x1232ac, 0xd4, 0x24778, 22, ALT)),
    ((0x152100, 0xd4, 0x23be8, 22, DIRECT), (0x15738c, 0xd4, 0x24820, 22, ALT)),
    ((0x1255b8, 0xd4, 0x23be8, 22, DIRECT), (0x12a14c, 0xd4, 0x24820, 22, ALT)),
)
EARLY = {
    '24B2083-t8132.dcp': 0x27ef14,
    'MBP-24B2083-t604xdcp.im4p': 0x249700,
    'iPad16-21F84-t8132dcp.im4p': 0x2860f1,
}
LATE = {
    'MacBoo-26C62-t604xdcp.im4p': 0x283404,
    'MacBoo-26C62-t8132dcp.im4p': 0x2cf400,
    't8132dcp.im4p': 0x2cf798,
    't604xdcp.im4p': 0x28368c,
    't8132dcp_restore.im4p': 0x2ccd00,
    't604xdcp_restore.im4p': 0x2811a0,
    '26B123': 0x2cb308,
}
SHIFT = 0xf7c
CODE, BASE, COUNTER = 0x100000, 0x10000000, OBJ+0x38000
TIME = 0x83a50e1b
HIGH = 0x11223344
VALUES = (0x7631, 0x8104, 0xe3a6, 0x1b58, 0x6dc9, 0x352a)


def image(name, root):
    if name == "26B123":
        pin = dict(MEMBER, sha256=REFERENCE)
    elif name in m4.SITES:
        pin = m4.source(name)
    else:
        file = "pza_sources.json" if name.endswith(".dcp") else "pza_external_sources.json"
        pin = json.loads(Path(__file__).with_name(file).read_text())[name]
    if root:
        data = (root/("26B123.dcp" if name == "26B123" else name)).read_bytes()
    else:
        data = apple_member(pin) if "raw_sha256" in pin else fetch(pin)
    if sha(data) != pin["sha256"]:
        assert sha(data) == pin["raw_sha256"]
        data = normalized(data)
    assert sha(data) == pin["sha256"]
    return data


def writer(vector, code, target, flag):
    """Stop at the call boundary. Check read-modify-writes and event arguments."""
    rows = list(TH.disasm_lite(code[vector:], vector))
    lo = target-4*flag
    register = "r6" if flag else "r3"
    i, = (i for i, (_, _, op, arg) in enumerate(rows)
          if op == "movw" and arg == f"{register}, #{lo & 0xffff:#x}"
          and rows[i+1][2:] == ("movt", f"{register}, #{lo >> 16:#x}"))
    end = next(p for p, _, op, _ in rows[i:] if op == "bl")
    start = rows[i][0]
    assert 0 < end-start < 0x90
    m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    m.mem_map(CODE, 4096)
    m.mem_write(CODE, code[start:end])
    m.mem_map(BASE, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m.mem_map(target & ~4095, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    for r in range(8, 12):
        m.reg_write(getattr(arm, f"UC_ARM_REG_R{r}"), BASE)
    m.reg_write(arm.UC_ARM_REG_R0, TIME)
    m.reg_write(arm.UC_ARM_REG_R1, HIGH)
    for addr, value in zip((0x450, 0x458, 0x460, 0x468, 0x470, 0x472), VALUES):
        put(m, BASE+addr, 'H', value)
    initial = tuple(0x9100ffff + (j << 16) for j in range(8))
    put(m, target-4, "9I", 0xf00d, *initial)
    writes = []
    m.hook_add(uc.UC_HOOK_MEM_WRITE, lambda _, t, a, n, v, u: writes.append((a, n)))
    m.emu_start(CODE+1, CODE+end-start, count=64)
    assert m.reg_read(arm.UC_ARM_REG_PC) == CODE+end-start
    assert [m.reg_read(r) for r in (arm.UC_ARM_REG_R0, arm.UC_ARM_REG_R1,
                                    arm.UC_ARM_REG_R2)] == [0x12, 0xb, HIGH]
    assert writes == [(target+4*j, 4) for j in range(8)] + [(target-4, 4)]*flag
    words = tuple((prev & 0xffff0000) | v for prev, v in
                  zip(initial, (TIME & 65535, TIME >> 16, *VALUES)))
    assert get(m, target-4, "9I") == (3 if flag else 0xf00d, *words)
    return words


def reader(dcp, site, words):
    start, size, ring, reg, source = site
    base = DIRECT if source in (DIRECT, ALT) else NEW-SHIFT
    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    m.mem_map(CODE, 4096)
    m.mem_write(CODE, dcp[start:start+size])
    rw = uc.UC_PROT_READ | uc.UC_PROT_WRITE
    m.mem_map(OBJ, 0x70000, rw)
    m.mem_map(OUTPUT+(base & ~4095), 0x2000, rw)
    regs = (dict(x19=STREAM, x20=OBJ, x21=META) if source == DIRECT
            else dict(x0=STREAM, x19=OBJ, x20=META))
    regs[f"x{reg}"] = COUNTER
    reads = []
    m.hook_add(uc.UC_HOOK_MEM_READ, lambda _, t, a, n, v, u: reads.append((a-OUTPUT, n)),
               begin=OUTPUT, end=OUTPUT+0x800000)
    put(m, META+16, "I", HIGH)
    other = tuple(x ^ 0xfe78 for x in words)
    runs = 0
    # Give the offsets different contents. Distinguish the low halves,
    # a separate stream bias and a changed ring slot independently.
    for j in (0, 139):
        dst = OBJ+ring+32*j
        for bias in (0, 0x40):
            put(m, STREAM, "QI", OUTPUT, bias)
            for a, b in ((words, other), (other, words), (words, words),
                         (other, other), (words, tuple(v ^ 0xffff0000 for v in words))):
                put(m, OUTPUT+base+bias, "8I", *a)
                put(m, OUTPUT+base+SHIFT+bias, "8I", *b)
                put(m, COUNTER, "I", j)
                m.mem_write(dst, b"\xa5"*32)
                reads.clear()
                run(m, CODE, CODE+size, **regs)
                assert reads == [(source+bias+4*i, 4) for i in range(8)]
                assert get(m, COUNTER, "I") == (j+1,)
                v = [x & 65535 for x in (a if source == DIRECT else b)]
                assert get(m, dst, "8I") == (
                    v[0] | v[1] << 16, HIGH, *v[2:6], v[6] | v[7] << 16, 0xa5a5a5a5)
                runs += 1
    return runs


def audit(modern, earlier):
    assert set(modern) == set(EARLY) | set(LATE)
    assert len(earlier) == len(OLD)
    assert len(set(map(sha, [*modern.values(), *earlier]))) == 13
    names = set()
    runs = 0
    for dcp, pair in zip(earlier, OLD):
        blocks = list(blms(dcp))
        assert len(blocks) == 2
        for j, ((_, vector, blob), site) in enumerate(zip(blocks, pair)):
            assert vector == 0x280 and site[-1]-DIRECT == j*SHIFT
            names.add(sha(blob))
            words = writer(vector, blob, 0x40000000+DIRECT, j == 1)
            runs += reader(dcp, site, words)
    print(f"2021: 3 DCP, 6 writers ({len(names)} distinct), 3 direct and 3 shifted readers")
    names.clear()
    for name, dcp in modern.items():
        (_, vector, blob), = blms(dcp)
        assert vector == 0x3d4 and NEW-0x6b4704 == SHIFT
        names.add(sha(blob))
        words = writer(vector, blob, 0x406b4704, True)
        site = ((EARLY[name], 0xcc, 0x24828, 22, NEW) if name in EARLY
                else (LATE[name], 0xd4, 0x24870, 21, NEW))
        runs += reader(dcp, site, words)
    assert len(names) == 3 and runs == 320
    print(f"M4: 10 DCP, 10 writers ({len(names)} distinct), 10 shifted readers")
    print(f"{runs} ring trials passed. Shift in relative addresses only. No hardware transfer tested.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--files", type=Path)
    mode.add_argument("--apple", action="store_true")
    args = parser.parse_args()
    earlier = [old.source(row, args.files)[1] for row in old.ENTRIES]
    modern = {name: image(name, args.files) for name in (*EARLY, *LATE)}
    audit(modern, earlier)


if __name__ == "__main__":
    main()
