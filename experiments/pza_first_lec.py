"""J604 mapper configuration and saved row state. Unicorn RAM only."""

import json
from itertools import product

from pza_hw_control import instructions, sites
from pza_jobs import defaults
from pza_m3 import CACHE, image, uc
from pza_mapper import (
    CTRL,
    END,
    MAPPER,
    PORT,
    RAM,
    REPORT,
    STACK,
    check,
    get,
    prepare_mapper,
    put,
    reg,
    validate,
)
from pza_switch_paths import op, u32

BASE = 0x40000000
RETAINED = 0x40711000
CURRENT, OTHER = 0x406B8800, 0x406C0B40
OTHER_END = OTHER + 4 * 28000
LIMIT = PORT + 0x2C4


def observe(m):
    accesses = []

    def record(cpu, access, address, width, value, _):
        check(width == 4, "configuration access width")
        accesses.append((access, address, cpu.reg_read(reg.UC_ARM_REG_PC), value))

    m.hook_add(
        uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE,
        record,
        begin=BASE,
        end=0x40720000,
    )
    m.mem_write(CURRENT, b"\x2a" * (OTHER - CURRENT))
    m.mem_write(OTHER, b"\x5c" * (OTHER_END - OTHER))
    put(m, LIMIT, "I", 20646)
    return accesses


def writes_only(accesses):
    check(
        not any(CURRENT <= p < OTHER_END or p == LIMIT for _, p, _, _ in accesses),
        "access to a calibration bank or the global scalar",
    )
    return [(p, pc, v) for access, p, pc, v in accesses if access == uc.UC_MEM_WRITE]


def describe(writes):
    return [[hex(p - BASE), hex(pc), hex(v)] for p, pc, v in writes]


def first_job(d, params, shared, mask, sloper, single, phase):
    m, run, _, _ = prepare_mapper(d, params, single)
    accesses = observe(m)
    put(m, CTRL, "I", 0x11000 | mask << 2 | sloper << 20)
    put(m, CACHE + 0x31, "B", sloper)
    put(m, MAPPER, "BB", 1, 0)
    put(m, MAPPER + 0x20, "HH", 0x8000, 0x8000)
    m.mem_write(RAM + 0x104C, shared)
    run(0x101B1A, 0x100B36, r0=MAPPER, r1=phase, sp=STACK, lr=END | 1)
    check(m.reg_read(reg.UC_ARM_REG_LR) - 5 == 0x10219A, "mapper caller")
    run(0x100B36, 0x100E3E)
    writes = writes_only(accesses)
    check(
        len(writes) == 78 and writes[-1] == (PORT + 0x68, 0x100E3A, 1), "mapper launch"
    )
    control = [v for p, _, v in writes if p == CTRL]
    check(
        len(control) == 6 and all(v & 0x3C == mask << 2 for v in control),
        "control at launch",
    )
    final = {p: v for p, _, v in writes}
    check(final[PORT + 0x220] == 0, "mapper low configuration field")
    rows = final[PORT + 0x6C]
    check(rows and final[PORT + 0x1644] == (rows if sloper else 0), "Sloper control")
    return writes


def retained(d, params):
    m, run, _, _ = prepare_mapper(d, params, 1)
    accesses = observe(m)
    m.mem_map(RETAINED, 0x1000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    base = RAM + 0x100
    groups = ((1, 12), (13, 35))
    scales = (0x6500, 0x7300)
    put(m, MAPPER + 0x24, "I", len(groups))
    put(m, MAPPER + 0x1D4, "I", len(groups) - 1)
    put(m, MAPPER + 0x20, "HH", *scales)
    for i, bounds in enumerate(groups):
        put(m, MAPPER + 0x4C + i * 0x30, "HH", *bounds)
    run(0x102C58, 0x102CD8, sp=STACK)
    check(get(m, RETAINED, "8I") == (2, 1, 12, 1, 35, 13, *scales), "snapshot contents")
    snapshot = describe(writes_only(accesses))
    check(len(snapshot) == 8, "snapshot length")
    reopened = {}
    for mode in (0, 1):
        accesses.clear()
        put(m, CTRL + 4, "I", len(groups) << 24)
        put(m, RAM + 0xC34, "I", mode << 18 | 1 << 19)
        put(m, base, "B", 0)
        run(0x1026DE, 0x102802, sp=STACK, r0=base)
        writes_only(accesses)
        reads = [
            (p, pc)
            for access, p, pc, _ in accesses
            if access == uc.UC_MEM_READ and RETAINED <= p < RETAINED + 0x1000
        ]
        check(
            [p for p, _ in reads] == [RETAINED + 4 * i for i in range(8 * mode)],
            "snapshot reads",
        )
        got_scales = get(m, MAPPER + 0x20, "HH")
        got_groups = [
            get(m, MAPPER + 0x4C + 0x30 * i, "HH") for i in range(len(groups))
        ]
        check(got_scales == (scales if mode else (0x8000, 0x8000)), "scales")
        check(not mode or tuple(got_groups) == groups, "group bounds")
        reopened[str(mode)] = {
            "snapshot_reads": [[hex(p - BASE), hex(pc)] for p, pc in reads],
            "scales": got_scales,
            "groups": got_groups,
        }

    starts = {}
    for start, stop, registers in (
        (0x105A7E, 0x105AB4, {"r4": RAM + 0x8404, "r6": 1}),
        (0x105718, 0x105742, {"r4": CTRL}),
    ):
        accesses.clear()
        put(m, PORT + 0x58, "3I", 4, 0xFFFFFFFF, 2 << 16)
        run(start, stop, **registers)
        writes = writes_only(accesses)
        check(
            [(p, v) for p, _, v in writes]
            == [(PORT + 0x5C, 0xF0FFFFFD), (PORT + 0x58, 0x1000005)],
            "common start writes",
        )
        starts[hex(start)] = describe(writes)
    return {"snapshot": snapshot, "reopen_by_shared_bit_18": reopened, "start": starts}


def row_statistics(d, params):
    m, run, _, _ = prepare_mapper(d, params, 1)
    accesses = observe(m)
    put(m, MAPPER, "BB", 1, 1)
    put(m, MAPPER + 0x20, "HH", 0x8000, 0x8000)
    put(m, RAM + 0x1058, "36I", *([0x4000] * 36))
    put(m, RAM + 0x1178, "I", 0x8000)
    put(m, RAM + 0x1170, "II", 0x1000000, 0x2000000)
    rows = tuple(range(100, 136))
    put(m, PORT + 0xA4, "36I", *rows)
    run(0x101D58, 0x100B36, r0=MAPPER, r1=1, sp=STACK, lr=END | 1)
    writes_only(accesses)
    reads = [(p, pc) for kind, p, pc, _ in accesses if kind == uc.UC_MEM_READ]
    check(
        reads
        == [
            (PORT + 0xA4 + 4 * i, pc) for pc in (0x101E40, 0x101EE0) for i in range(36)
        ],
        "row statistic addresses",
    )
    total = get(m, MAPPER + 0x18, "Q")[0]
    check(
        total == sum(rows) * 512 and get(m, RAM + 0x117C, "36I") == rows,
        "row statistics",
    )
    return {
        "read_sites_and_counts": {"0x101e40": 36, "0x101ee0": 36},
        "synthetic_total": total,
    }


def landmarks(d):
    thumb = instructions(image(d), 0x3D4, 0x8032)
    m3 = sites(
        thumb,
        {
            0xA94: "str r1, [r0, #0x64]",
            0xE3A: "str.w r1, [r8, #0x58]",
            0x1DA2: "bne.w #0x20be",
            0x2160: "movs r4, #0",
            0x216A: "str r4, [sp, #0x228]",
            0x217C: "bl #0xa6a",
            0x219A: "bl #0xb36",
            0x2730: "strb r1, [r5, #1]",
            0x57E8: "bl #0x53c8",
            0x53FA: "b.w #0x2c58",
        },
    )
    full = d[4096:]
    address_slots = (0x878178, 0x880D60, 0x89D740)
    check(
        all(
            u32(full, p) == 0x25BFD4 and u32(full, p + 4) == 0x80119282
            for p in address_slots
        ),
        "BLM restore selector",
    )
    pcs = (
        0x2CB934,
        0x2CB958,
        0x2CB960,
        0x2CB968,
        0x2CBC00,
        0x25C00C,
        0x25C020,
        0x25C030,
    )
    return {"arm64": {hex(pc): op(full, pc) for pc in pcs}, "thumb_m3": m3}


def without_pza_bits(writes):
    return [(p, pc, v & ~0x3C if p == CTRL else v) for p, pc, v in writes]


def main():
    d = validate()
    params = json.loads(REPORT.read_text())["variants"]["604"]
    _, shared, _ = defaults(False)
    examples = []
    masks = (0, 1, 2, 4, 8, 15)
    for (single, phase), sloper in product(((1, 1), (0, 0), (0, 1)), (0, 1)):
        normal = first_job(d, params, shared, 15, sloper, single, phase)
        for mask in masks[:-1]:
            variant = first_job(d, params, shared, mask, sloper, single, phase)
            check(
                without_pza_bits(normal) == without_pza_bits(variant),
                "extra PZA write change",
            )
        final = {p: v for p, _, v in normal}
        examples.append(
            {
                "single": bool(single),
                "phase": phase,
                "sloper": bool(sloper),
                "row_mask": hex(final[PORT + 0x6C]),
                "sloper_mask": hex(final[PORT + 0x1644]),
                "write_count": len(normal),
            }
        )
        if single and not sloper:
            trace = describe(normal)
    print(
        json.dumps(
            {
                "build": "26D5036g",
                "compared_control_nibbles": masks,
                "first_mapper_job": examples,
                "first_mapper_job_example_trace": trace,
                "pre_lec_row_statistics": row_statistics(d, params),
                "retained_mapper": retained(d, params),
                "sites": landmarks(d),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
