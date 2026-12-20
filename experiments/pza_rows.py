"""J604 BLM row groups and post-LEC telemetry, entirely in emulated RAM."""

import json
import struct
from collections import Counter
from itertools import product

from bcal_isolation import check, get, put, uc
from bcal_postpack import fixture
from pza_m3 import CACHE, CODE, CTRL, PORT, RAM, STACK, image, reg, validate
from pza_telemetry import coeffs, constants, setup, target_number
from pza_tunables import comparison

STATE = RAM + 0x6C84
AH = RAM + 0x6F48
VALUES = 0x406E9000
PACKET = VALUES + 0xC000 + 0x5000
ROWS, COLS = 36, 56
N = ROWS * COLS


def simulator(d):
    m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    m.mem_map(CODE, 0x9000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(CODE, image(d))
    for a, n in [
        (RAM, 0x12000),
        (0x40298000, 4096),
        (PORT, 0x30000),
        (VALUES, 0x21000),
    ]:
        m.mem_map(a, n, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    events = []

    def record(cpu, access, p, n, v, user):
        events.append((access, p, n))

    m.hook_add(
        uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE,
        record,
        begin=0x40000000,
        end=0x40720000,
    )

    def run(start, stop, **regs):
        for name, v in regs.items():
            m.reg_write(getattr(reg, "UC_ARM_REG_" + name.upper()), v)
        m.emu_start(start | 1, stop, count=25000)
        check(m.reg_read(reg.UC_ARM_REG_PC) == stop, "M3 return")

    return m, run, events


def groups(m, run, events, params, bits):
    # Geometry is a synthetic value for the J604 panel, not a register dump.
    m.mem_write(RAM, bytes(0x12000))
    put(m, 0x40298038, "I", (ROWS << 8) | COLS)
    put(m, CTRL, "I", 0x11000 | (bits << 2))
    for key in ("config_blm_array_config", "config_staggering_grp_config"):
        for p, v in params[key]:
            put(m, 0x40000000 + int(p, 16), "I", int(v, 16))
    run(0x1009E0, 0x100A34, r4=CACHE, r5=CTRL, r6=0)
    cols, rows, ngroups = get(m, CACHE + 2, "3H")
    check((cols, rows, ngroups) == (56, 36, 2), "decoded dimensions")
    for i in (0, 1):
        run(0x100EDC, 0x108880, r0=i, lr=0x108881)
        lo = get(m, CACHE + 10 + 2 * i, "H")[0]
        hi = get(m, CACHE + 26 + 2 * i, "H")[0]
        check(m.reg_read(reg.UC_ARM_REG_R0) == (hi - lo + 1) * cols * 2, "group size")
    run(0x1034EA, 0x103584, r0=0, sp=STACK)
    check(get(m, STATE, "II") == (ROWS, COLS), "LTS dimensions")
    offsets = get(m, STATE + 0xFC, "2I")
    assigned = []
    # A full frame traverses this subrange without stopping at the index.
    m.ctl_remove_cache(0x1039EA, 0x103A4C)
    for row in range(ROWS):
        run(0x1039EA, 0x103A2A, r10=row, sp=STACK)
        assigned.append(m.reg_read(reg.UC_ARM_REG_R5))
    split = assigned.index(1)
    check(assigned == [0] * split + [1] * (ROWS - split), "unexpected group map")
    sizes = [split * 2 * cols, (rows - split) * 2 * cols]
    check(offsets == (0x5000, 0x5000 + sizes[0]), "segment starts")
    # Synthetic completion condition, execute callback up to its final tail branch.
    put(m, RAM + 0x6760, "I", 2)
    run(0x103474, 0x1034E6, sp=STACK)
    check(get(m, RAM + 0x6C80, "I") == (2,), "callback state")
    events.clear()
    return sizes


def frame(m, run, events, words, cal):
    m.mem_write(PACKET, struct.pack(">" + str(N) + "H", *words))
    put(m, RAM + 0x6334, "III", *cal)
    put(m, STATE + 0x1D, "BB", 0, 1)
    # Complete 36 synthetic row iterations. Stop before the unrelated timestamp path.
    for row in range(ROWS):
        run(0x10388A, 0x103B96 if row == ROWS - 1 else 0x103C08, sp=STACK)
        check(get(m, STATE + 8, "I") == (row + 1,), "row counter")
    reads = Counter(p for a, p, n in events)
    check(
        all(a == uc.UC_MEM_READ and n == 4 for a, p, n in events),
        "write in diagnostic loop",
    )
    check(
        reads
        == Counter({VALUES + i * 4: 1 for i in range(N)})
        + Counter({PACKET + i * 4: 2 for i in range(N // 2)}),
        "row addresses",
    )
    got = get(m, STATE + 0x168, "Q")[0]
    a, b, c = cal
    expect = sum(
        ((((v & 32767) * a) >> 15) + b) >> 5 if v & 32768 else ((v & 16383) * c) >> 19
        for v in words
    )
    check(got == expect, "frame current contribution")
    return got


def adjacent(m, run, events):
    results = []
    for low, high in product([0, 0xFFFFFFFF], repeat=2):
        events.clear()
        m.mem_write(AH, bytes(0x490))
        put(m, AH, "I", ROWS)
        put(m, PORT + 0x548, "I", low)
        put(m, PORT + 0x54C, "36H", *range(ROWS))
        put(m, PORT + 0x5D8, "36I", *range(1, ROWS + 1))
        put(m, PORT + 0x54C + 2 * ROWS, "I", high)
        put(m, PORT + 0x5D8 + 4 * ROWS, "I", high)
        run(0x10459A, 0x104644, r10=AH, sp=STACK)
        check(
            events
            == [(uc.UC_MEM_READ, PORT + 0x54C + 4 * (i // 2), 4) for i in range(ROWS)]
            + [(uc.UC_MEM_READ, PORT + 0x5D8 + 4 * i, 4) for i in range(ROWS)],
            "statistics range",
        )
        val = [get(m, AH + k, "I")[0] for k in (0x3C4, 0x484)]
        check(val == [35, 666], "row reductions")
        results.append(val)
    return {
        "tests": len(results),
        "max_and_sum": results[0],
        "first_read": hex(PORT + 0x54C),
    }


def main():
    d = validate()
    b = image(d)
    pos = d.index(b)
    # Read-only data is linked 0x2c bytes above the end of the packed code.
    check(
        d[pos + 0x825F - 0x2C :].startswith(b"ltsLecDoneCallBack\0")
        and d[pos + 0x8297 - 0x2C :].startswith(b"ltsComputeBacklightPower\0"),
        "function tags",
    )
    arm, state, _ = fixture()
    setup(arm, d[4096:])
    target = target_number(d[4096:])
    inp = constants(arm, target)
    cals = {k: coeffs(arm, state, inp, k) for k in ("factory", "all_zero", "invalid")}
    m, run, events = simulator(d)
    words = [((i * 137 + 3) & 0x3FFF) | (32768 if i % 3 else 0) for i in range(N)]
    cases = 0
    solution = {}
    refs = {}
    for variant, params in comparison()["variants"].items():
        for bits in range(16):
            for label, cal in cals.items():
                sizes = groups(m, run, events, params, bits)
                total = frame(m, run, events, words, cal)
                check(
                    total == refs.setdefault(label, total),
                    "unexpected control dependence",
                )
                check(
                    sizes == solution.setdefault(variant, sizes), "changed segmentation"
                )
                cases += 1
    check(len(set(refs.values())) == 3, "controls")
    print(
        json.dumps(
            {
                "terms_target": target,
                "frame_cases": cases,
                "bytes_per_group": solution,
                "terms": refs,
                "reads_per_frame": [N, N],
                "adjacent": adjacent(m, run, events),
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
