"""Replay the embedded BLM Thumb control paths in Unicorn RAM only."""

import argparse
import json
import struct
from itertools import product
from pathlib import Path

import capstone as cs
import unicorn as uc
from lac_read import check, validate
from unicorn import arm_const as reg

CODE, RAM, STACK = 0x100000, 0x10000000, 0x10010000
PORT, CTRL = 0x406B4000, 0x406B4010
CACHE = RAM + 0x6840


def image(d):
    # Concatenated vector area and code. Only map Thumb code for execution.
    pos = d.index(struct.pack("<III", 0x10012000, 0x100925, 0x100941))
    desc = d.index(struct.pack("<III", pos - 4096, 0x400000, 0x3D4))
    check(
        struct.unpack_from("<III", d, desc + 32) == (pos - 4096 + 0x3D4, 0x200000, 0x7C5E),
        "image segments",
    )
    check(
        d[pos + 0x8032 :].startswith(b"debug.c\0BLM_M3")
        and b"mcpu_pcc2d_blm.c\0" in d[pos : pos + 0x8500],
        "BLM signature",
    )
    return d[pos : pos + 0x8032]


def sites(blob):
    thumb = cs.Cs(cs.CS_ARCH_ARM, cs.CS_MODE_THUMB | cs.CS_MODE_MCLASS)
    # Check every halfword for MOVW #0x4010 followed nearby by matching MOVT.
    found = []
    for i in range(0x3D4, len(blob) - 4, 2):
        if struct.unpack_from("<H", blob, i)[0] != 0xF244:
            continue
        ins = list(thumb.disasm_lite(blob[i : i + 16], CODE + i))
        if ins and ins[0][2] == "movw" and ins[0][3].endswith(", #0x4010"):
            name = ins[0][3].split(",")[0]
            if any(op == "movt" and args == name + ", #0x406b" for _, _, op, args in ins[1:]):
                found.append(hex(CODE + i))
    check(len(found) == 6, "review Thumb control sites")
    return found


def trace(blob):
    m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    m.mem_map(CODE, 0x9000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(CODE, blob)
    for addr, n in [(RAM, 0x12000), (PORT, 0x2000), (0x406E8000, 4096)]:
        m.mem_map(addr, n, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    writes = []

    def log(cpu, access, addr, n, value, ctx):
        writes.append((addr, value))

    m.hook_add(uc.UC_HOOK_MEM_WRITE, log, begin=PORT, end=PORT + 0x1FFF)

    def put(addr, *words):
        m.mem_write(addr, struct.pack("<" + "I" * len(words), *words))

    def run(start, end, **inputs):
        for key, value in inputs.items():
            m.reg_write(getattr(reg, "UC_ARM_REG_" + key.upper()), value)
        m.emu_start(start | 1, end, count=2048)
        check(m.reg_read(reg.UC_ARM_REG_PC) == end, "unexpected path")

    cases = 0
    for initial, b7, b10, b16, b21, stored, flag, mode in product([0, 1], repeat=8):
        # Last branch selector 1 requires mode 2 to avoid the diagnostic call.
        if b21 and not mode:
            continue
        reference = None
        for nibble in range(16):
            ctrl = (0xFFBFFFC3 if initial else 0) | (nibble << 2)
            m.mem_write(RAM, bytes(0x12000))
            m.mem_write(PORT, bytes(0x2000))
            put(CTRL, ctrl)
            put(CACHE + 0x3C, (stored << 22) | ((15 - nibble) << 2))
            put(RAM + 0x63C0, flag << 3)
            put(RAM + 0xC34, flag << 14)
            put(STACK, 0, mode + 1, b7, b10, b21)
            writes.clear()
            run(0x100B36, 0x100E3E, sp=STACK, r0=RAM, r1=RAM, r2=RAM, r3=b16)
            values = [v for a, v in writes if a == CTRL]
            target = (
                (b7 << 7)
                | (b10 << 10)
                | (b16 << 16)
                | (b21 << 21)
                | ((stored and not (b21 and flag)) << 22)
            )
            check(len(values) == 6 and values[-1] == (ctrl & ~0x610480) | target, "control output")
            check(all(v & 60 == nibble << 2 for v in values), "intermediate control bits")
            normalized = [(a, v & ~60 if a == CTRL else v) for a, v in writes]
            if reference is not None:
                check(reference == normalized, "other register differences")
            reference = normalized
            cases += 1

    for n, bit in product(range(16), range(2)):
        ctrl = n << 2
        put(CTRL, ctrl | (bit << 6))
        put(PORT + 0x165C, 0x1234)
        put(PORT + 0x1668, 0x5678)
        writes.clear()
        run(0x103184, 0x1031A4, r5=PORT + 0x1650)
        check(writes == ([(PORT + 0x724, 0x34), (PORT + 0x72C, 0x5678)] if bit else []), "bit 6")
        put(CTRL, ctrl | (bit << 20))
        run(0x100A0C, 0x100A16, r5=CTRL, r4=CACHE)
        check(m.mem_read(CACHE + 0x31, 1)[0] == bit, "bit 20")
        for start, end, set_bit in [
            (0x1056C8, 0x1056DA, 0),
            (0x105700, 0x105712, 1),
            (0x1057D0, 0x1057E0, 0),
        ]:
            put(CTRL, ctrl | (bit << 12))
            writes.clear()
            run(start, end)
            check(writes == [(CTRL, ctrl | (set_bit << 12))], "bit 12")
    return {
        "mode_cases": cases,
        "control_writes": cases * 6,
        "changed_bits": [7, 10, 16, 21, 22],
        "bits_2_to_5_preserved": True,
        "other_port_writes_identical_across_nibbles": True,
        "bit_6_conditional_pair": True,
        "bit_20_extracted": True,
        "bit_12_clear_set_clear": True,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--older", type=Path)
    args = p.parse_args()
    b = image(validate())
    same = None
    if args.older:
        same = b == image(args.older.read_bytes())
        check(same, "review other BLM image")
    print(
        json.dumps(
            {
                "vector_and_code_bytes": len(b),
                "same_as_comparator": same,
                "direct_sites": sites(b),
                "test": trace(b),
            },
            indent=2,
        )
    )
