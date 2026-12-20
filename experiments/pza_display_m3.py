"""Check the separate LCD control M3's literal loads in emulated memory only."""

import json
import struct
from itertools import product

from pza_m3 import CODE, CTRL, RAM, check, reg, uc, validate


def scan(d):
    off = d.index(struct.pack("<III", 0x1000C000, 0x100401, 0x100415))
    desc = d.index(struct.pack("<III", off - 4096, 0x400000, 0x3E0))
    check(
        struct.unpack_from("<III", d, desc + 32)
        == (off - 4096 + 0x3E0, 0x400000, 0x7F6A),
        "image map",
    )
    check(
        b"ctrlm3_pcc2d.c\0" in d[off : off + 0x9100]
        and b"pdc_control_lcd.c\0" in d[off : off + 0x9100],
        "LCD image",
    )
    blob = d[off : off + 0x3E0 + 0x7F6A]
    # Thumb T1/T2 PC-relative literal loads. Include both signs for T2.
    refs = []
    for i in range(0x3E0, len(blob) - 3, 2):
        half, low = struct.unpack_from("<HH", blob, i)
        if half & 0xF800 == 0x4800:
            delta = (half & 255) * 4
        elif half in (0xF8DF, 0xF85F):
            delta = (low & 4095) * (1 if half == 0xF8DF else -1)
        else:
            continue
        pos = ((i + 4) & ~3) + delta
        if 0 <= pos <= len(blob) - 4:
            (target,) = struct.unpack_from("<I", blob, pos)
            if 0x406B4000 <= target < 0x406E2000:
                refs.append((CODE + i, CODE + pos, target))
    check(
        refs == [(0x102146, 0x1022F8, 0x406B553C), (0x1036DE, 0x1039CC, CTRL)],
        "control literals",
    )
    return blob, refs


def replay(blob):
    cpu = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    cpu.mem_map(CODE, 0x9000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    cpu.mem_write(CODE, blob)
    port = CTRL - 16
    for p, n in [(RAM, 0xC000), (port, 0x2000)]:
        cpu.mem_map(p, n, uc.UC_PROT_READ | uc.UC_PROT_WRITE)

    def put(p, x):
        cpu.mem_write(p, struct.pack("<I", x))

    accesses = []

    def record(cpu, access, p, n, value, _):
        accesses.append((access, p, n, value if access == uc.UC_MEM_WRITE else None))

    cpu.hook_add(
        uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE,
        record,
        begin=port,
        end=port + 0x1FFF,
    )

    def execute(start, end, **regs):
        accesses.clear()
        for name, x in regs.items():
            cpu.reg_write(getattr(reg, "UC_ARM_REG_" + name.upper()), x)
        cpu.emu_start(start | 1, end, count=128)
        check(cpu.reg_read(reg.UC_ARM_REG_PC) == end, "unexpected path")

    ctx, src, dst = RAM + 0x1000, RAM + 0x2000, RAM + 0x3000
    put(ctx + 0x288, src)
    put(ctx + 0x28C, dst)
    total = 0
    for mode, idx, enable, rest in product(
        (0, 1, 2, 4), range(5), range(2), [0, 0xFFFFFFFF]
    ):
        put(RAM + 0x240, mode)
        put(src, idx)
        expected = idx * 4 if not mode & 0xFD and idx in (1, 2) else idx
        reference = None
        for bits in range(16):
            put(CTRL, (rest & ~0x10003C) | (enable << 20) | (bits << 2))
            put(dst + 0x60, 0xA5)
            put(ctx + 0x389, 0xAA)
            execute(0x1036DE, 0x10369A, r6=ctx, sp=RAM + 0xB000)
            check(accesses == [(uc.UC_MEM_READ, CTRL, 4, None)], "control word I/O")
            check(
                cpu.mem_read(ctx + 0x389, 1)[0] == enable
                and cpu.mem_read(dst + 0x60, 1)[0] == (expected if enable else 0xA5),
                "index",
            )
            current = bytes(cpu.mem_read(RAM, 0x4000))
            check(reference is None or reference == current, "unexpected dependency")
            reference = current
            total += 1
    # Separate nearby transaction, including both values of the request bit.
    stack = RAM + 0xB000
    put(stack + 16, src)
    for bits, requested in product(range(16), range(2)):
        put(CTRL, bits << 2)
        put(src + 0x40, (requested << 10) | 0xA5)
        execute(0x10213E, 0x102150, r5=src, sp=stack)
        check(
            accesses == ([(uc.UC_MEM_WRITE, 0x406B553C, 4, 1)] if requested else []),
            "other strobe",
        )
        check(
            cpu.mem_read(src + 0x40, 1)[0] == (0 if requested else 0xA5), "side effect"
        )
    return {
        "literal_cases": total,
        "bit20_controls_index": True,
        "no_bits_2_5_effect_on_tested_RAM": True,
        "separate_request_cases": 32,
    }


if __name__ == "__main__":
    block, sites = scan(validate())
    print(
        json.dumps(
            {"references": [[hex(v) for v in row] for row in sites], **replay(block)},
            indent=2,
        )
    )
