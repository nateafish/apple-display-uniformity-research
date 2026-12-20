"""J604 offline packer, resource and control experiment. No host setters or live MMIO."""

import json
import struct
from collections import Counter

import numpy as np
from bcal_isolation import (
    META,
    OBJ,
    OUTPUT,
    SIZE,
    STACK,
    WORK,
    N,
    X,
    check,
    get,
    knee,
    put,
    run,
    uc,
)
from bcal_postpack import CTRL, LIMIT, PC, SLOTS, banks, configure, fixture, scalar
from pza_m3 import CODE, RAM, image, reg, validate

SHARED = 0x7A4000
MBOX = (0xCE0, 0xC58, 0xD24, 0xC9C)
PACK = (0x2C9714, 0x2C9738, 0x2C9860, 0x2C9880)
ZERO = 0x1800000  # Unicorn-only read-only second input
MASK = np.array([0x3FFF] * 2 + [0x1FFF] * 4, dtype="<u2")


def layout(m, d):
    # Use the resource initializer through the copy, before the allocator.
    check(struct.unpack_from("<I", d, 0x879F18)[0] == 0x2B2E50, "BLM method")
    check(d[0x83D77F:0x83D783] == b"BLM\0", "resource name")
    m.mem_map(0x2B2000, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(0x2B2000, d[0x2B2000:0x2B3000])
    run(m, 0x2B2E50, 0x2B2094, sp=STACK, x0=META, x1=0x6B7FC8, x2=0x6B7FE8, x3=0)
    check(
        get(m, META + 8, "QQ12I")
        == (
            0x83D77F,
            0x879EB8,
            0x824000,
            0x102,
            0x724000,
            0x4100,
            SHARED,
            0x4800,
            0,
            0x6B7FC8,
            0x6B7FE8,
            2,
            0,
            0,
        ),
        "resource mismatch",
    )
    m.mem_map(OUTPUT + SHARED, 0x5000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)


def check_mcu(d, fields):
    # Reproduce only the low endpoint of a separate interpolator. The other
    # 15 entries and run-time telemetry are unnecessary for this branch.
    c = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    c.mem_map(CODE, 0x9000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    c.mem_write(CODE, image(d))
    c.mem_map(RAM, 0x12000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    reads = []

    def record(cpu, access, p, n, v, ctx):
        reads.append(p - RAM)

    c.hook_add(uc.UC_HOOK_MEM_READ, record, begin=RAM + 0xC58, end=RAM + 0xD63)
    dst = RAM + 0x8000

    def endpoint(values, target):
        reads.clear()
        for k, v in zip(MBOX, values):
            put(c, RAM + k, "I", v)
        c.mem_write(dst, b"\xa5" * 0x24)
        for r, v in [
            (reg.UC_ARM_REG_R0, target),
            (reg.UC_ARM_REG_R1, dst),
            (reg.UC_ARM_REG_SP, RAM + 0x10000),
            (reg.UC_ARM_REG_LR, 0x108001),
        ]:
            c.reg_write(r, v)
        c.emu_start(0x10233F, 0x108000, count=4096)
        check(c.reg_read(reg.UC_ARM_REG_PC) == 0x108000, "M3 endpoint")
        check(reads == [0xC58, 0xC58, 0xCE0, 0xC9C, 0xD24], "endpoint loads")
        out = get(c, dst + 0x10, "HHIIII")
        high, low, b, a = values
        check(
            out[:4] == (a & 16383, b & 16383, low & 0x1FFFFF, high & 0x1FFFFF),
            "input map",
        )
        return out

    baseline = endpoint(fields, 0)
    check(baseline == endpoint(fields, fields[1]), "low endpoint")
    for i in range(4):
        j = fields.copy()
        j[i] ^= 1
        trial = endpoint(j, 0)
        check(
            [k for k in range(4) if baseline[k] != trial[k]] == [[3], [2], [1], [0]][i],
            "field sensitivity",
        )
        j[i] ^= 1 | (1 << (21 if i < 2 else 14))
        check(endpoint(j, 0) == baseline, "field width")
    return {"endpoint": list(baseline), "input_bits": [21, 21, 14, 14], "controls": 10}


def comparison(m, state):
    m.mem_map(ZERO, 0x6000, uc.UC_PROT_READ)
    samples = state[WORK - OBJ : WORK - OBJ + SIZE]
    split = False
    redirects = []
    hits = []

    def route(cpu, pc, size, user):
        check(cpu.reg_read(X + 23) == WORK, "packer using different source")
        redirects.append(split)
        if split:
            # Replace one emulated register value, never program code or device state.
            cpu.reg_write(X + 23, ZERO)

    def observe(cpu, access, p, n, v, ctx):
        check(access == uc.UC_MEM_READ and n == 2, "unexpected sample access")
        hits.append((cpu.reg_read(PC), p))

    m.hook_add(uc.UC_HOOK_CODE, route, begin=0x2C96BC, end=0x2C96BC)
    for p in (WORK, ZERO):
        m.hook_add(
            uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE,
            observe,
            begin=p,
            end=p + SIZE - 1,
        )

    def verify_reads(start):
        check(
            Counter(pc for pc, p in hits) == dict(zip(PACK, [N, N, N * 2, N * 2])),
            "packer sites",
        )
        check(
            sorted(p for pc, p in hits) == list(range(start, start + SIZE, 2)),
            "sample coverage",
        )
        hits.clear()

    def upstream():
        x = knee(m)
        check(
            Counter(pc for pc, p in hits) == {0x2CCDDC: 2 * N, 0x2CCE04: 2 * N},
            "knee sites",
        )
        check(
            sorted(p for pc, p in hits)
            == [WORK + i for i in range(SIZE) if i % 12 in (4, 6, 8, 10)],
            "knee inputs",
        )
        hits.clear()
        return x

    phases = []
    original = {}
    for label, pending, split, blank in (
        ("original", None, False, False),
        ("normal_update", 2, False, False),
        ("packer_zero", 2, True, True),
        ("no_repack", 0, False, True),
        ("restore_update", 2, False, False),
        ("full_zero", None, True, True),
        ("ordinary_reinit", None, False, False),
        ("zero_update", 2, True, True),
        ("zero_reinit", None, True, True),
        ("restore_full", None, False, False),
    ):
        redirects.clear()
        trace, _ = configure(m, state, pending=pending)
        check(redirects == ([] if pending == 0 else [split]), "route visits")
        if pending == 0:
            check(not hits, "unexpected sample load")
        else:
            verify_reads(ZERO if split else WORK)
        check(
            m.mem_read(WORK, SIZE) == samples and not any(m.mem_read(ZERO, SIZE)),
            "source mutated",
        )
        k = upstream()
        nonzone = [(a, b) for a, b in trace if a not in SLOTS]
        zone = [(a, b) for a, b in trace if a in SLOTS]
        fields = [scalar(m, SHARED + i) for i in MBOX]
        bits = scalar(m, CTRL)
        check(
            bits & 0x3C == 0x3C
            and scalar(m, LIMIT) == 20646
            and scalar(m, 0x6B44C8) == 0x20104,
            "global outputs",
        )
        if not original:
            check(
                [(a - SHARED, b) for a, b in trace if a >= SHARED]
                == list(zip(MBOX, fields)),
                "shared writes",
            )
            original = {
                "fields": fields,
                "knee": k,
                "base": nonzone,
                "zone": zone,
                "banks": banks(m),
                "ctrl": bits,
            }
            check(
                len(zone) == N * 13 and sum(v != 0 for _, v in zone) == 3 * N,
                "factory layout",
            )
        check(
            original["knee"] == k
            and original["ctrl"] == bits
            and fields == original["fields"],
            "global change",
        )
        if pending != 0:
            check(nonzone == original["base"], "nonzone write sequence")
            check(
                zone
                == (
                    [(a, 0) for a, _ in original["zone"]] if split else original["zone"]
                ),
                "zone writes",
            )
        else:
            check(not zone and nonzone == original["base"][:8530], "basic config")
        check(
            (
                all(not any(buf) for buf in banks(m))
                if blank
                else banks(m) == original["banks"]
            ),
            "persistent table state",
        )
        phases.append(
            [label, len(nonzone), len(zone), sum(v != 0 for _, v in zone), blank]
        )
    split = False
    grid = np.frombuffer(samples, dtype="<u2").reshape(N, 6)
    rng = np.random.default_rng(604)
    base0 = None
    for high in [0, 0xFFFF, *(rng.integers(0, 65536, size=(8, N, 6), dtype="<u2"))]:
        for keep in [False, True]:
            alt = (grid & MASK if keep else 0) | (high & ~MASK)
            if alt.shape == (6,):
                alt = np.tile(alt, (N, 1))
            trial = bytearray(state)
            trial[WORK - OBJ : WORK - OBJ + SIZE] = alt.tobytes()
            trace, _ = configure(m, bytes(trial), entry=0x2C8DA0)
            verify_reads(WORK)
            check(trace[:166] == original["base"][-166:], "common header")
            check(
                trace[166:]
                == (
                    original["zone"] if keep else [(a, 0) for a, _ in original["zone"]]
                ),
                "upper sample bits",
            )
            k = upstream()
            if not keep and base0 is None:
                base0 = k
            check(k == (original["knee"] if keep else base0), "upper bits at knee")
    check(base0 != original["knee"], "knee positive control")
    return {
        "mailbox_offsets": [hex(SHARED + i) for i in MBOX],
        "fields": original["fields"],
        "ctrl": hex(original["ctrl"]),
        "axis": hex(scalar(m, 0x6B44C8)),
        "ceiling": scalar(m, LIMIT),
        "factory_and_split": original["knee"],
        "zero_input": base0,
        "high_bit_variants_per_case": 10,
        "packer_reads": 6 * N,
        "independent_knee_reads": 4 * N,
        "phase_columns": [
            "action",
            "other_writes",
            "zone_writes",
            "nonzero_zone_writes",
            "banks_zero_after",
        ],
        "phases": phases,
    }


def main():
    m, s, _ = fixture()
    data = validate()
    layout(m, data[4096:])
    out = comparison(m, s)
    out["mcu_low_endpoint"] = check_mcu(data, out["fields"])
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
