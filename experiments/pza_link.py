"""J604 BLM base blocks and mapper branch search. All writes go to Unicorn RAM."""

import json
import struct

import bcal_isolation as bi
from pza_inputs import at, im, md, registrations, segs, where
from pza_mapper import (
    BASE,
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


def registration(d):
    check(
        struct.unpack_from("<I", d, 0x87B408 + 0x38)[0] == 0x2CF954, "BLM registration"
    )
    check(
        next(md.disasm_lite(d[0x2CF984:0x2CF988], 0x2CF984))[2:] == ("bl", "#0x2c587c"),
        "base call",
    )
    base = registrations(d, 0x2C58C0, 0x2C5A54)
    check(
        base
        == {
            44: {"fixed_bytes": 16, "set_handler": "0x2c6758"},
            45: {"fixed_bytes": 20, "set_handler": "0x2c60c4"},
        },
        "base entries",
    )
    b = min(v for v, *_ in segs)
    allowed = set()
    for i in range(5):
        p = 0x862E680 + 16 * i
        n = at(p + 8, "I")[0]
        check(0 < n < 100, "profile size")
        allowed.update(at(b + at(p, "I")[0], f"{n}I"))
    check(not (set(base) & allowed), "release profile changed")
    for table, slot, fn in [
        (0x880540, 0x360, 0x25D908),
        (0x880540, 0x3B8, 0x300AB8),
        (0x8A0148, 0x180, 0x24D808),
    ]:
        check(struct.unpack_from("<I", d, table + slot)[0] == fn, "sync dispatch")
    # AP target writer uses 0x19402c as its base. The DCP writer uses 0x194024.
    addresses = []
    for i, src in enumerate(
        (0xCCCD1D8, 0xCCCD1DC, 0xCCCD1E0, 0xCCCD1E4, 0xCD5D8F0, 0xCCCD1E8)
    ):
        p = 0x9AF8738 + 0x3C * i
        code = list(md.disasm_lite(im[where(p) : where(p) + 0x30], p))
        check(
            code[0][2:] == ("adrp", f"x8, #{src & ~4095:#x}")
            and code[1][2:] == ("ldr", f"w2, [x8, #{src & 4095:#x}]")
            and code[-1][2:] == ("add", f"w1, w21, #{0x968 + 4 * i:#x}"),
            "VFTG field",
        )
        q = (0x24D978, 0x24D9B4, 0x24D9F4, 0x24DACC, 0x24DB08, 0x24DB48)[i]
        check(
            next(md.disasm_lite(d[q : q + 4], q))[2:]
            == ("add", f"w1, w9, #{0x970 + 4 * i:#x}"),
            "DCP sync field",
        )
        addresses.append(hex(0x194024 + 0x970 + 4 * i))
    return {
        "inherited": base,
        "release_profiles_allowing_44_or_45": 0,
        "vftg_offsets": addresses,
    }


def link(flag, single):
    m = bi.machine(extra_code=((0x2C6000, 4096), (0x2CB000, 4096)))
    m.mem_map(bi.OUTPUT + 0x7A4000, 0x5000, 3)
    put(m, bi.STREAM, "Q", bi.OUTPUT)
    put(m, bi.META + 0x28, "I", 0x7A4000)
    # Synthetic frequencies only. No connection, no panel data.
    put(m, bi.DATA, "4I", 1, flag, 5000000, 6250000)
    bi.run(m, 0x2C6758, 0x5F00, x0=bi.OBJ, x1=bi.DATA, lr=0x5F00)
    check(
        m.reg_read(bi.X) == 0 and get(m, bi.OBJ + 0x78, "II") == (64, 80),
        "clock dividers",
    )
    if single:
        bi.run(m, 0x2CB9C0, 0x2CB9FC, x20=bi.OBJ)
    bi.run(m, 0x2CBCC8, 0x2CBCF8, x20=bi.OBJ, x19=bi.STREAM, x8=bi.META, x9=bi.OUTPUT)
    return get(m, bi.OUTPUT + 0x7A56A8, "I")[0]


def step(d, params, pl, rxt, phase=1, single=1, word=0):
    m, run, events, _ = prepare_mapper(d, params, single)
    put(m, RAM + 0x16A8, "I", word)
    put(m, MAPPER, "BB", 1, pl)
    put(m, MAPPER + 0x204, "B", rxt)
    put(m, MAPPER + 0x1DC + phase * 8, "I", 1)
    put(m, RAM + 0x689C, "B", 0)
    events.clear()
    run(0x101B1A, 0x100B36, r0=MAPPER, r1=phase, sp=STACK, lr=END | 1)
    caller = m.reg_read(reg.UC_ARM_REG_LR) - 5
    run(0x100B36, END)
    state = m.reg_read(reg.UC_ARM_REG_R0)
    check(
        (caller, state)
        == ((0x101C7A, 2) if pl else (0x101D4A, 3) if rxt else (0x10219A, 4)),
        "state",
    )
    ctrl = get(m, CTRL, "I")[0]
    check(ctrl & 0x3C == 0x3C, "BCAL field")
    result = {"caller": hex(caller), "next_state": state, "control": hex(ctrl)}
    if state != 4 or not word:
        return result
    # Enter state 4 directly. A physical LEC engine and completion event are not simulated.
    put(m, RAM + 0x68A0, "B", 0)
    sentinel = bytes([0x5A]) * 0x2000
    m.mem_write(BASE, sentinel)
    run(0x1021AA, END, r0=MAPPER, r1=phase, sp=STACK, lr=END | 1)
    start = get(m, PORT + 0x6F8, "I")[0]
    length = get(m, PORT + 0x6F4, "I")[0] >> 16
    check(
        m.reg_read(reg.UC_ARM_REG_R0) == 5
        and 3 < length <= 4035
        and start + length <= len(sentinel),
        "SPI range",
    )
    check(
        m.mem_read(BASE + start + 3, length - 3)
        == sentinel[start + 3 : start + length],
        "payload changed in SPI worker",
    )
    return {
        "phase": phase,
        "offset": hex(start),
        "length": length,
        "first_byte": hex(get(m, BASE + start, "B")[0]),
        "peripheral_counts": get(m, 0x42204210, "II"),
    }


def main():
    d = validate()
    v = json.loads(REPORT.read_text())["variants"]["604"]
    results = registration(d[4096:])
    results["first_worker_by_pl_rxt"] = {
        f"{p}{r}": step(d, v, p, r) for p in (0, 1) for r in (0, 1)
    }
    links = {}
    for single in (0, 1):
        for flag in (0, 1):
            word = link(flag, single)
            rows = [
                step(d, v, 0, 0, phase, single, word)
                for phase in ([1] if single else [1, 0])
            ]
            check(sum(x["length"] - 3 for x in rows) == 4032, "zone payload")
            links[f"single{single}_flag{flag}"] = rows
    results["spi_worker_synthetic_payload"] = links
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
