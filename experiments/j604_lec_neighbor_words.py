#!/usr/bin/env python3
"""Offline comparison of the two copies next to the AH group and the row counter."""

import argparse
from itertools import product
from pathlib import Path

import unicorn as uc
from unicorn import arm_const as arm

from j604_lec_ah_windows import (
    BASE, CODE, DIRECT, EARLY, LATE, NEW, SHIFT, blms, get, image, old, put, sha,
)


# Compact offsets: start before the pair of stores, exclusive end after the
# copies, getter byte relative to RAM, row counter update, and cache load.
SITES = {
    27066: (0x29f8, 0x2a4a, 0x6545, 0x2b90, 0x7e2),
    28978: (0x2be6, 0x2c38, 0x91b9, 0x2d60, 0x7ea),
    28710: (0x2be6, 0x2c38, 0x91b9, 0x2d60, 0x7ea),
    30830: (0x30c2, 0x310e, 0x686d, 0x321c, 0x9bc),
    32822: (0x31fa, 0x3246, 0x6871, 0x3354, 0xa04),
    32818: (0x3158, 0x31a4, 0x6871, 0x331e, 0xa0c),
}
ROW = BASE+0xb000
SENTINEL = 0xa5a5a5a5


def execute(m, start, end):
    m.emu_start(CODE+start+1, CODE+end, count=70)
    assert m.reg_read(arm.UC_ARM_REG_PC) == CODE+end


def test(blob, early):
    start, end, enabled, step, init = SITES[len(blob)]
    ctrl = 0x40290010 if early else 0x406b4010
    record = 0x40000000 + (DIRECT if early else NEW-SHIFT)
    group = record+0xf4c
    dest = record+32
    m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    m.mem_map(CODE, 0x4000)
    # The relative call to the getter and its return stay in this code range.
    m.mem_write(CODE, blob[:0x4000])
    rw = uc.UC_PROT_READ | uc.UC_PROT_WRITE
    m.mem_map(BASE, 0x10000, rw)
    m.mem_map(ctrl & ~4095, 0x2000, rw)
    m.reg_write(arm.UC_ARM_REG_R8 if early else arm.UC_ARM_REG_R9, ROW)
    accesses = []
    m.hook_add(uc.UC_HOOK_MEM_WRITE | uc.UC_HOOK_MEM_READ,
               lambda _, t, a, n, v, u: accesses.append((t, a, n)),
               begin=ctrl & ~4095, end=(ctrl & ~4095)+0x1fff)
    read, write = uc.UC_MEM_READ, uc.UC_MEM_WRITE
    fixed = [(write, group-0x104, 4), (write, group-0x100, 4)]
    side = [(read, group+12, 4), (write, dest, 4),
            (read, group+24, 4), (write, dest+8, 4)]
    runs = 0
    for mode, getter, current, bits, lac in product(range(3), range(2), range(2), range(16), range(2)):
        limit, first, second = [(0, 0x76543210, 0x1894ab32),
                                (3, 0x12345610, 0x4567ff80),
                                (19, 0x123456c3, 0x4567ff80)][mode]
        # Give the saved copy and the later control different values. Check
        # bit 20 at both times independently, reversing bits 2..6 meanwhile.
        value = 0x11000 | (bits << 2) | (lac << 6)
        put(m, ctrl, "I", (value ^ 0x7c) | (getter << 20))
        put(m, BASE+enabled, "B", 0xff)
        m.reg_write(arm.UC_ARM_REG_R4, BASE+enabled-0x31)
        m.reg_write(arm.UC_ARM_REG_R5, ctrl)
        accesses.clear()
        execute(m, init, init+10)
        assert accesses == [(read, ctrl, 4)]
        assert get(m, BASE+enabled, "B") == (getter,)
        put(m, ctrl, "I", value | (current << 20))
        put(m, ROW+0x1d4, "I", 8)
        put(m, ROW+0x4c, "H", 5)
        put(m, group, "I", 0xd2a00007 | limit << 4)
        put(m, group+12, "IIII", first, 0x90123456, 0xaabc5678, second)
        put(m, dest, "3I", *([SENTINEL]*3))
        accesses.clear()
        execute(m, start, end)
        expected = fixed + [(read, group, 4)]*getter + [(read, ctrl, 4)] + side*lac
        assert accesses == expected
        assert get(m, group-0x104, "II") == (
            0x11111 if early else 0x11111111, 0x11111111)
        assert get(m, dest, "3I") == (
            first & 255 if lac else SENTINEL, SENTINEL, second if lac else SENTINEL)
        cap = limit if getter else 8
        assert get(m, ROW+0x1d4, "I") == (cap,)
        # Run only the later arithmetic with that cap. Intermediate decisions
        # and the number of real frames between row updates are not modeled.
        execute(m, step, step+24)
        assert get(m, ROW+0x4c, "H") == (min(6, cap),)
        assert accesses == expected
        runs += 1
    return runs


def audit(modern, earlier):
    assert set(modern) == set(EARLY) | set(LATE) and len(earlier) == 3
    total, names = 0, set()
    for is_old, dcps in ((True, earlier), (False, modern.values())):
        for dcp in dcps:
            blocks = list(blms(dcp))
            assert len(blocks) == 1+is_old
            code = blocks[-1][2]
            names.add(sha(code))
            total += test(code, is_old)
    assert len(names) == 6 and total == 4992
    print("13 writer paths (6 distinct), 4992 trials. Only bit 6 selects the two copies.")
    print("Cached bit 20 selects the five-bit limit. Current bit 20 does not.")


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
