"""Which bits of the saved J604 LEC word affect BLM outputs? Offline RAM only."""

import argparse
from hashlib import sha256
from itertools import product
from pathlib import Path
from struct import pack, unpack_from

import capstone as cs

from j604_lec_m3_control import (
    CACHE, CODE, CTRL, JOBS, PORT, RAM, REFERENCE, SAVED, STAGED, VERSIONS,
    apple, check, dcp_file, fixture, image, job, reg, uc,
)

# Compact Thumb offsets, entry and BX LR. Return to an unused RAM-emulator address.
RETURN = 0x8A00
FIXED = {
    0xE46: 0xE66, 0xE68: 0xE72, 0xE74: 0xE7E, 0xE80: 0xE8A,
    0xE9C: 0xEA6, 0xEA8: 0xEBA, 0xF22: 0xF2E, 0xF30: 0xF3C,
}
INDEXED = {0xEBC: 0xECA, 0xECC: 0xEDA, 0xEDC: 0xF04, 0xF06: 0xF20}


def direct(b):
    # Test every halfword boundary, including those after data in the image.
    dis = cs.Cs(cs.CS_ARCH_ARM, cs.CS_MODE_THUMB | cs.CS_MODE_MCLASS)
    seen = {}
    for p in range(0, len(b) - 3, 2):
        ins = next(dis.disasm_lite(b[p:p+4], p), None)
        if ins and ins[2] == "movw":
            v = int(ins[3].split("#")[1], 0)
            if CACHE & 65535 <= v < (CACHE & 65535) + 64:
                seen[p] = v
    assert set(seen) == {0x9C0, 0xCF0, 0xE50, *FIXED, *INDEXED} - {0xE46}
    assert set(seen.values()) == {CACHE & 65535}
    assert not any(pack("<I", CACHE + i) in b for i in range(64))
    return len(seen)


def observers(raw, b):
    m, put, run = fixture(raw, b)
    ctx = m.context_save()
    saved = [(a, bytes(m.mem_read(a, n))) for a, n in (
        (RAM, 0x12000), (PORT, 0x4000), (0x406E8000, 0x24000), (0x42204000, 4096))]
    events = []

    def reset():
        m.context_restore(ctx)
        for a, data in saved:
            m.mem_write(a, data)
        events.clear()

    def observe(cpu, kind, addr, n, value, _):
        pc = cpu.reg_read(reg.UC_ARM_REG_PC) - CODE
        events.append((pc, kind, addr, n, value if kind == uc.UC_MEM_WRITE else None))

    m.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, observe)
    # Some helpers already ran during fixture setup, before memory hooks.
    m.ctl_flush_tb()
    return m, put, run, events, reset


def helpers(raw, b):
    m, put, run, events, reset = observers(raw, b)
    count = 0
    highest = 0
    for start, end in {**FIXED, **INDEXED}.items():
        # Init copies eight entries. Also bound accesses for the full 4-bit
        # domain of the group count, not claiming 16 valid hardware groups.
        for index in range(16 if start in INDEXED else 1):
            ref = None
            for stored in (0, 0xFFFFFFFF):
                reset()
                put(SAVED, stored)
                assert b[end:end+2] == b"\x70\x47"
                run(start, RETURN, r0=index, lr=CODE + RETURN + 1)
                assert events
                reads = [(a, n) for _, k, a, n, _ in events if k == uc.UC_MEM_READ]
                if start in INDEXED:
                    offsets = [0xA] if start == 0xEBC else (
                        [0x1A] if start == 0xECC else [0x1A, 0xA])
                    assert reads[:len(offsets)] == [(CACHE + x + 2*index, 2) for x in offsets]
                for _, _, addr, width, _ in events:
                    assert addr + width <= SAVED or addr >= SAVED + 4
                    if CACHE <= addr < CACHE + 64:
                        highest = max(highest, addr + width - 1 - CACHE)
                state = (events.copy(), m.reg_read(reg.UC_ARM_REG_R0))
                if ref is None:
                    ref = state
                assert ref == state
                count += 1
    assert highest == 0x3B  # includes a 32-bit store at +0x38
    for flags, live in product(range(4), range(16)):
        reset()
        put(CTRL, 0x11000 | (live << 2) | ((flags >> 1) << 20),
            (2 << 24) | ((flags & 1) << 20))
        run(0x9E0, 0xA16, r4=CACHE, r5=CTRL, r6=0)
        put(CTRL, 0x11000 | ((15 - live) << 2) | ((1 - (flags >> 1)) << 20))
        run(0xA16, 0xA64)
        assert m.mem_read(SAVED, 4) == m.mem_read(CTRL, 4)
        for j, pc in enumerate((0xF22, 0xF30)):
            run(pc, RETURN, lr=CODE + RETURN + 1)
            assert m.reg_read(reg.UC_ARM_REG_R0) == (flags >> j) & 1
    return count


def influence(raw, b):
    m, put, run, events, reset = observers(raw, b)
    launches = 0
    for name, clear, background in product(JOBS, range(2), (0, 0xFFFFFFFF)):
        baseline = None
        for bit in [None, *range(32)]:
            reset()
            put(RAM + 0x63C0, clear << 3)
            put(CTRL, 0x11000 | (0xA << 2))
            put(SAVED, background ^ (0 if bit is None else 1 << bit))
            job(m, put, run, name)
            reads = [(pc, k, a, n) for pc, k, a, n, _ in events
                     if a < SAVED + 4 and a + n > SAVED]
            assert reads == [(0xDEC if name == "RXTC" else 0xE2A, uc.UC_MEM_READ, SAVED, 4)]
            assert unpack_from("<I", m.mem_read(CTRL, 4))[0] & 0x3C == (0xA << 2)
            if baseline is None:
                baseline = list(events)
            assert len(events) == len(baseline)
            delta = []
            for lhs, rhs in zip(baseline, events):
                assert lhs[:4] == rhs[:4]
                if lhs[-1] != rhs[-1]:
                    delta.append((*lhs[:4], lhs[-1] ^ rhs[-1]))
            expected = []
            if bit == 22 and not (name == "RXTC" and clear):
                pc = 0xDFE if name == "RXTC" else 0xE32
                expected.append((pc, uc.UC_MEM_WRITE, CTRL, 4, 1 << 22))
            assert delta == expected, (name, clear, background, bit, delta[:2])
            launches += 1
    return launches


def audit(raw):
    digest = sha256(raw).hexdigest()
    check(__debug__ and digest in (REFERENCE, STAGED), "pinned J604 DCP and assertions required")
    b = image(raw)
    bases = direct(b)
    calls = helpers(raw, b)
    launches = influence(raw, b)
    assert (bases, calls, launches) == (14, 144, 792)
    print(VERSIONS[digest][0], f"{bases} direct bases, {calls} helper calls, 64 byte-flag pairs.")
    print(f"{launches} launches. Only saved bit 22 affected a write. RXTC can suppress it.")
    print("No assignment of hardware functions to bits 2..5.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--apple", action="store_true", help="read public Apple asset in memory")
    group.add_argument("--staged", action="store_true", help="existing staged 26D5036l")
    group.add_argument("--file", type=Path, help="pinned decompressed DCP with 4 KiB header")
    args = parser.parse_args()
    if args.staged:
        audit(dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4"))
    else:
        audit(apple()[0] if args.apple else args.file.read_bytes())
