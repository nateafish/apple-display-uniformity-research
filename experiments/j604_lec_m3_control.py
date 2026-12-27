"""J604 26B123 and 26D5036l. Synthetic LEC inputs and BLM M3 slices in private RAM.

Only code, constants and synthetic data are mapped in Unicorn. No display IO,
hardware model, real interrupts, per-panel data, firmware or device changes.
Offsets use compact Thumb labels, as in pza_m3.py.
"""

import argparse
from hashlib import sha256
from itertools import product
from pathlib import Path
from struct import pack, unpack_from

from j604_linux_lus_check import REFERENCE, apple, check
from bcal_direction import dcp_file
from j604_lec_control_matrix import STAGED, VERSIONS
from pza_m3 import CACHE, CODE, CTRL, PORT, RAM, STACK, image, reg, sites, trace, uc

MAPPER = RAM + 0x6A74
SAVED = CACHE + 0x3C
# Caller, common submit call, 7/10/16/21 flags, callback slot relative to RAM+6888.
JOBS = {
    "PL": (0x1B1A, 0x1C7A, 0, 1),
    "RXTC": (0x1B1A, 0x1D4A, 1 << 21, 4),
    "Mapper": (0x1B1A, 0x219A, 1 << 16, 2),
    "LTS": (0x375C, 0x37B8, 1 << 16, 2),
    "LAS": (0x3EE0, 0x3F3C, 1 << 10, 3),
    "AH": (0x46E8, 0x4744, 1 << 7 | 1 << 16, 0),
}


def fixture(raw, b):
    m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    m.mem_map(CODE, 0x9000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(CODE, b)
    d = raw[4096:]
    row, expected = ((0x874C28, 0x3E422A) if sha256(raw).hexdigest() == REFERENCE
                     else (0x87A008, 0x3E8A9A))
    src, target, length = unpack_from("<III", d, row)
    assert (src, target, length) == (expected, 0x400000, 0x3C)
    assert len(b) == 32818 and sha256(b+d[src:src+length]).hexdigest() == (
        "b1ecddb2b6340a59c41572a1e12df67e28094f99ba642ef5a58d359525fef242")
    m.mem_write(CODE + 0x8514, d[src:src + length])
    for addr, size in ((RAM, 0x12000), (0x40298000, 4096), (PORT, 0x4000),
                       (0x406E8000, 0x24000), (0x42204000, 4096)):
        m.mem_map(addr, size, uc.UC_PROT_READ | uc.UC_PROT_WRITE)

    def put(addr, *values):
        m.mem_write(addr, pack("<" + "I" * len(values), *values))

    def run(start, end, **inputs):
        for r, v in inputs.items():
            m.reg_write(getattr(reg, "UC_ARM_REG_" + r.upper()), v)
        m.emu_start((CODE + start) | 1, CODE + end, count=25000)
        assert m.reg_read(reg.UC_ARM_REG_PC) == CODE + end

    # Synthetic 56 x 36 geometry, 20+16 row groups. No external configuration.
    put(0x40298038, 36 << 8 | 56)
    put(CTRL, 0x11000, 2 << 24)
    put(PORT + 0x34, 19 << 16, 35 << 16 | 20)
    put(RAM + 0xC34, 1 << 19)
    put(RAM + 0x104C, 2097151, 28, 1311)
    run(0x9E0, 0xA16, r4=CACHE, r5=CTRL, r6=0)
    run(0xA16, 0xA64)
    run(0x34EA, 0x3584, r0=0, sp=STACK)
    run(0x26DE, 0x2724, r0=RAM + 0x100, sp=STACK)
    assert m.mem_read(MAPPER + 0x24, 4) == pack("<I", 2)
    return m, put, run


def job(m, put, run, name):
    start, call, flags, slot = JOBS[name]
    m.mem_write(MAPPER, bytes((1, name == "PL")))
    m.mem_write(MAPPER + 0x204, bytes((name == "RXTC",)))
    put(RAM + 0x689C, 0)
    run(start, 0xE3E, r0=MAPPER, r1=1, r8=RAM + 0x8000, r10=RAM + 0x8000, sp=STACK)
    # Saved Thumb return address in the submitter's 40-byte stack frame.
    saved_lr = m.reg_read(reg.UC_ARM_REG_SP) + 36
    assert unpack_from("<I", m.mem_read(saved_lr, 4))[0] == CODE + call + 5
    # Second stack argument distinguishes PL (0) from the five mode-2 jobs.
    assert m.mem_read(saved_lr + 8, 4) == pack("<I", 0 if name == "PL" else 2)
    slots = unpack_from("<5I", m.mem_read(RAM + 0x6888, 20))
    assert [i for i, f in enumerate(slots) if f] == [slot]
    assert slots[slot] == dict(PL=0x102D1B, RXTC=0x102DC5, Mapper=0x102E2F,
                               LTS=0x1034A1, LAS=0x103DBB, AH=0x10427D)[name]
    assert m.mem_read(PORT + 0x68, 4) == pack("<I", 1)
    assert unpack_from("<I", m.mem_read(CTRL, 4))[0] & 0x210480 == flags


def check_jobs(raw, b):
    m, put, run = fixture(raw, b)
    ctx = m.context_save()
    areas = [(addr, bytes(m.mem_read(addr, size))) for addr, size in
             ((RAM, 0x12000), (PORT, 0x4000), (0x406E8000, 0x24000), (0x42204000, 4096))]
    events, accesses, saved_reads = [], [], []

    def observe(cpu, access, addr, size, value, _):
        if not recording:
            return
        if addr <= CTRL + 3 and addr + size > CTRL:
            assert addr == CTRL
            assert size == 4
            pc = cpu.reg_read(reg.UC_ARM_REG_PC) - CODE
            step = len(accesses) // 2
            nibble = ((live + stride * step) % 16) << 2
            if access == uc.UC_MEM_READ:
                assert len(accesses) % 2 == 0
                if stride:
                    # Synthetic input schedule. Keep every other bit as written by M3.
                    put(CTRL, (word(CTRL) & ~0x3C) | nibble)
            else:
                assert len(accesses) % 2 and value & 0x3C == nibble
                value &= ~0x3C
            accesses.append(pc)
        if addr <= SAVED + 3 and addr + size > SAVED:
            assert addr == SAVED
            assert size == 4 and access == uc.UC_MEM_READ
            saved_reads.append(cpu.reg_read(reg.UC_ARM_REG_PC) - CODE)
        # Compare access order, widths, addresses and writes. Exclude read values
        # and the four live bits already checked individually on every store.
        events.append((access, addr, size, value if access == uc.UC_MEM_WRITE else 0))

    def word(addr):
        return unpack_from("<I", m.mem_read(addr, 4))[0]

    recording = False
    m.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, observe)
    # Recompile helpers already executed before the hooks were installed.
    m.ctl_flush_tb()
    count = 0
    for name in JOBS:
        # Two independent reads at init: bit 20 at a0c, entire word at a5e.
        # Deliberate disagreement with each other and/or the later live word.
        for sloper, stored22, clear22 in ((0, 0, 0), (0, 1, 0), (1, 1, 0), (0, 1, 1)):
            base = None
            for stored, live, stride in product(range(16), range(16), (0, 5)):
                m.context_restore(ctx)
                for addr, data in areas:
                    m.mem_write(addr, data)
                put(CTRL, 0x11000 | (sloper << 20))
                run(0x9E0, 0xA16, r4=CACHE, r5=CTRL, r6=0)
                cached = 0x11000 | (stored << 2) | ((1 - sloper) << 20) | (stored22 << 22)
                put(CTRL, cached)
                run(0xA16, 0xA64)
                assert m.mem_read(CACHE + 0x31, 1)[0] == sloper and word(SAVED) == cached
                put(CTRL, 0x11000 | (live << 2) | ((1 - sloper) << 20) | ((1 - stored22) << 22))
                put(RAM + 0x63C0, clear22 << 3)
                m.context_restore(ctx)
                accesses.clear()
                saved_reads.clear()
                events.clear()
                recording = True
                job(m, put, run, name)
                recording = False
                tail = [0xDDE, 0xDE8, 0xDFE] if name == "RXTC" else [0xE22, 0xE26, 0xE32]
                assert accesses == [0xC3E, 0xC4A, 0xC62, 0xC72, 0xC8A, 0xC9A, 0xCB2, 0xCC6, 0xDD0] + tail
                assert saved_reads == [0xDEC if name == "RXTC" else 0xE2A]
                assert word(CTRL) >> 22 & 1 == (stored22 and not (clear22 and name == "RXTC"))
                if name == "Mapper":
                    rows = word(PORT + 0x6C)
                    assert rows and word(PORT + 0x1644) == (rows if sloper else 0)
                if base is None:
                    base = list(events)
                assert events == base
                count += 1
    return count


def mode_one(raw, b):
    # Separate synthetic mode 1, not selected by the six caller fixtures.
    # Here 0xd8e tests current bit 20 instead of the early Mapper snapshot.
    m, put, run = fixture(raw, b)
    reads = []
    m.hook_add(uc.UC_HOOK_MEM_READ, lambda _, op, a, n, v, ctx: reads.append((a, n)),
               begin=0x406E8640, end=0x406E8667)
    m.ctl_flush_tb()
    put(0x406E8640, *(i << 8 for i in range(10)))
    for bit, nibble in product(range(2), range(16)):
        reads.clear()
        put(CTRL, 0x11000 | (bit << 20) | (nibble << 2))
        put(STACK, 0, 1, 0, 0, 0)
        run(0xB36, 0xE3E, r0=RAM, r1=RAM, r2=RAM, r3=0, sp=STACK)
        assert reads == ([(0x406E8640 + 4 * i, 4) for i in range(10)] if bit else [])
        assert m.mem_read(PORT + 0x98, 4) == pack("<I", (9 if bit else 28) << 24 | 1 << 16)
        assert m.mem_read(CTRL, 1)[0] & 0x3C == nibble << 2


def audit(raw):
    check(__debug__ and sha256(raw).hexdigest() in (REFERENCE, STAGED), "need pinned DCP and assertions")
    b = image(raw)
    assert sites(b) == ["0x1009b0", "0x100b4c", "0x103184", "0x1056c8", "0x105700", "0x1057d0"]
    modes = trace(b)
    assert modes["mode_cases"] == 3072 and modes["control_writes"] == 18432
    print(VERSIONS[sha256(raw).hexdigest()][0], "mode cases: 3072. LAC bit 6, Sloper bit 20 and three bit 12 paths checked.")
    mode_one(raw, b)
    print("32 synthetic mode-1 checks: current bit 20 selects ten reads or none.")
    n = check_jobs(raw, b)
    assert n == 12288
    print(f"Six callers, {n} launches, {6*n} read/write pairs. Bits 2..5 follow each live input.")
    print("No bank selection, hardware field meanings or optical effect established.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--apple", action="store_true", help="read public Apple asset in memory")
    group.add_argument("--staged", action="store_true", help="existing staged 26D5036l")
    group.add_argument("--file", type=Path, help="pinned decompressed J604 DCP with 4 KiB header")
    args = parser.parse_args()
    if args.staged:
        audit(dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4"))
    else:
        audit(apple()[0] if args.apple else args.file.read_bytes())
