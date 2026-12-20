"""Can the separate BLM statistics input preserve the three output codes after zeroing PZA?
Unicorn RAM only, no API submission and no calibration data export.
"""

import json
import struct

from bcal_isolation import (
    DATA,
    META,
    OBJ,
    OUTPUT,
    SIZE,
    STACK,
    STREAM,
    X,
    bcal,
    check,
    get,
    local_record,
    payload,
    put,
    receive,
    run,
    split_adcl,
    uc,
)
from bcal_postpack import CTRL, LIMIT, SLOTS, banks, configure, fixture, scalar
from lac_read import validate
from pza_telemetry import SHARED, coeffs, constants, setup, target_number


def defaults(m, target):
    # Default tables from the three method bodies after capacity / target checks.
    run(m, 0x2D8CF0, 0x2D8D08, x1=STACK + 0x1E0)
    run(m, 0x2D8C9C, 0x2D8CBC, x19=STACK + 0xC8, sp=STACK)
    run(m, 0x2D8C08, 0x2D8C2C, x19=STACK + 0x80, sp=STACK)
    terms = constants(m, target)
    tables = (
        get(m, STACK + 0x1E0, "11I"),
        get(m, STACK + 0xC8, "11I"),
        get(m, STACK + 0x80, "10I"),
    )
    check(max(tables[1]) <= 65535, "middle table conversion")
    return terms, tables


def parse_blts(m, tables, inputs):
    # Compact arrays use 3, 2 and 3 bytes per unsigned item. Skip just the parser
    # log, and stop before dispatch. Do not create a package or contact any service.
    data = struct.pack("<H3I", 1, *inputs) + b"".join(
        n.to_bytes(width, "little")
        for width, values in zip((3, 2, 3), tables)
        for n in values
    )
    check(len(data) == 99, "BLTS data size")
    m.mem_write(DATA, data + b"\0")
    put(m, META + 0x18, "QQ", DATA, len(data) + 1)
    run(m, 0x1BB254, 0x1BB310, x0=META, x1=0x10000, sp=STACK)
    run(m, 0x1BB314, 0x1BB3EC)
    arg = m.reg_read(X + 1)
    check(
        m.reg_read(X) == 70
        and m.reg_read(X + 2) == 124
        and get(m, META + 0x18, "QQ") == (DATA + 99, 1),
        "BLTS parse",
    )
    check(
        get(m, arg, "4I11I11H2x10I")
        == (1, *inputs, *tables[0], *tables[1], *tables[2]),
        "decoded statistics",
    )
    return arg


def staged(m, s, tables, inputs):
    # Simulate the v1 BLTS receiver, starting after the 2D eligibility query.
    m.mem_write(OBJ, s)
    if inputs is not None:
        descriptor = parse_blts(m, tables, inputs)
        run(
            m,
            0x2D2364,
            0x2D23F8,
            x0=1,
            x19=descriptor,
            x21=OBJ,
            x20=0x8000000A,
            sp=STACK,
        )
        check(
            m.reg_read(X + 20) == 0 and get(m, OBJ + 0x2C4D0, "B") == (1,),
            "BLTS receiver",
        )
        dst = bytes(m.mem_read(OBJ, len(s)))
        check(
            s[:0x2C4D0] == dst[:0x2C4D0] and s[0x2C54C:] == dst[0x2C54C:],
            "BLTS footprint",
        )
        return dst
    check(not s[0x2C4D0], "unexpected BLTS flag")
    return s


def stats(m, s, custom, target):
    m.mem_write(OBJ, s)
    m.mem_write(STACK, b"\xa5" * 0x300)
    run(m, 0x2CB880, 0x2CB888, x20=OBJ)
    x24 = m.reg_read(X + 24)
    check(x24 == OBJ + 0x2BE70, "BLTS base")
    m.ctl_flush_tb()
    run(
        m,
        0x2CCB3C,
        0x2CCC80 if custom else 0x2CCBC8,
        x20=OBJ,
        x24=x24,
        x0=STREAM,
        sp=STACK,
    )
    if not custom:
        defaults(m, target)
    dest = OUTPUT + SHARED + 0x6334
    m.mem_write(dest, b"\xa5" * 140)
    records = []

    def log(_m, _access, addr, size, val, _user):
        check(size == 4, "statistics width")
        records.append([addr - dest, val & 0xFFFFFFFF])

    h = m.hook_add(uc.UC_HOOK_MEM_WRITE, log, begin=dest, end=dest + 139)
    try:
        m.ctl_flush_tb()
        run(m, 0x2CCC80, 0x2CD114, x20=OBJ, x23=STREAM, sp=STACK)
    finally:
        m.hook_del(h)
    check(
        sorted(x[0] for x in records) == list(range(0, 140, 4)), "35 statistics words"
    )
    return records


def paths(m, d):
    # Check current release profiles in the staged kernel, without launching the loader.
    from pza_inputs import ap, at, loader, registered, segs, string

    ap()
    base = min(s[0] for s in segs)
    owners = {47: [], 70: []}
    for i in range(5):
        p = 0x862E680 + 16 * i
        ids = at(base + at(p, "I")[0], f"{at(p + 8, 'I')[0]}I")
        for key, names in owners.items():
            if key in ids:
                names.append(string(base + at(0x862E648 + 8 * i, "I")[0]))
    check(list(owners.values()) == [["iomfb_fdr_loader"]] * 2, "release profiles")
    rows = registered(d)
    calls = loader(rows)
    check(rows[70] == {"set_handler": "0x2d2318", "fixed_bytes": 124}, "block 70")
    # The initializer clears more than the 124-byte statistics record.
    start = OBJ + 0x2C3B0
    m.mem_write(start - 1, b"\xa5" * 418)
    run(m, 0x2D8600, 0x2D8610, x19=OBJ, sp=STACK)
    check(
        bytes(m.mem_read(start - 1, 418)) == b"\xa5" + bytes(416) + b"\xa5",
        "broad reset",
    )
    return {
        "release_set_profiles": owners,
        "loader_sites": {k: calls[k] for k in owners},
        "initialization_clear_bytes": 416,
    }


def report():
    d = validate()[4096:]
    target = target_number(d)
    check(
        [struct.unpack_from("<I", d, 0x87B620 + i)[0] for i in (16, 24, 32, 40)]
        == [0x2D8CE0, 0x2D8C50, 0x2D8BBC, 0x2D8B18],
        "defaults",
    )
    raw = payload(local_record()[0])
    parts = split_adcl(raw)
    (body,) = parts[b"BCAL"]
    _, pos = bcal(body)
    check(
        raw[24 : 24 + len(body)] == body and b"BLTS" not in parts, "unexpected records"
    )
    block = raw[12 : 24 + len(body)]
    m, s, _ = fixture(stream_capacity=0x900000)
    setup(m, d)
    m.mem_map(0x1BB000, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(0x1BB000, d[0x1BB000:0x1BC000])
    m.mem_map(0x400000, 4096, uc.UC_PROT_READ)
    m.mem_write(0x400000, d[0x400000:0x401000])
    terms, tables = defaults(m, target)
    goal = coeffs(m, s, terms, "factory")
    blank = coeffs(m, s, terms, "all_zero")
    # Invert the measured scale for each of the two affected integer terms,
    # then evaluate nearby integers with the unmodified firmware calculation.
    solutions = []
    for index in (0, 1):
        approx = round(terms[index] * goal[index] / blank[index])
        values = []
        for option in range(approx - 4, approx + 5):
            trial = terms.copy()
            trial[index] = option
            if coeffs(m, s, trial, "all_zero")[index] == goal[index]:
                values.append(option)
        check(values, "no BLTS input")
        solutions.append(values)
    adjusted = [a[0] for a in solutions] + terms[2:]
    baseline = None
    result = {}
    held = None
    for label, clear, custom in (
        ("factory", False, None),
        ("unchanged_blts", False, terms),
        ("zero", True, None),
        ("zero_with_blts", True, adjusted),
        ("restore_47_only", False, None),
        ("restore_47_70_defaults", False, terms),
        ("restore", False, None),
    ):
        reuse = label.startswith("restore_47")
        m.mem_write(OBJ, held if reuse else bytes(len(s)))
        sample = bytes(SIZE) if clear else body[pos : pos + SIZE]
        start = 12 + pos
        simulated = block[:start] + sample + block[start + SIZE :]
        state = receive(m, simulated, sample)
        if reuse:
            check(
                state[0x2C4D0:0x2C54C] == held[0x2C4D0:0x2C54C],
                "47 refresh preserved 70",
            )
        if label != "restore_47_only":
            state = staged(m, state, tables, custom)
        if label in ("zero_with_blts", "restore_47_only"):
            held = state
        observations = stats(m, state, bool(state[0x2C4D0]), target)
        trace, _ = configure(m, state)
        packed = banks(m)
        regular = [t for t in trace if t[0] not in SLOTS]
        check(
            (scalar(m, CTRL), scalar(m, LIMIT), scalar(m, 0x6B44C8))
            == (0x1103C, 20646, 0x20104),
            "globals",
        )
        if baseline is None:
            baseline = (regular, observations, packed, trace)
        check(regular == baseline[0] and len(regular) == 8696, "nonzone writes")
        check([t[0] for t in trace] == [t[0] for t in baseline[3]], "order")
        check(observations[3:] == baseline[1][3:], "tables")
        check(
            (observations == baseline[1]) == (label not in ("zero", "restore_47_only")),
            "statistics comparison",
        )
        check(
            not any(map(any, packed)) if clear else packed == baseline[2],
            "zone payload",
        )
        if not clear:
            check(trace == baseline[3], "original writes")
        result[label] = {
            "ABC": [k[1] for k in observations[:3]],
            "statistics_words_changed": sum(
                a != b for a, b in zip(observations, baseline[1])
            ),
            "all_pza_zero": clear,
            "BLTS_flag": state[0x2C4D0],
        }
    return {
        "host": "Mac16,1 / 26D5036g",
        "BLTS_in_matched_container": False,
        "target": target,
        "normal_paths": paths(m, d),
        "BLTS_consumed_vs_fixed_bytes": [99, 124],
        "default_ABC_inputs": terms,
        "adjusted_ABC_inputs": adjusted,
        "nearby_solutions": solutions,
        "other_statistics_words_identical": 32,
        "other_config_stores_identical": len(baseline[0]),
        "upper": 20646,
        "zone_stores": len(SLOTS),
        "runs": result,
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
