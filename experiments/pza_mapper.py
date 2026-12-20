"""Recover the J604 mapper handoff. All addresses below are offsets inside Unicorn.

No IOKit calls and no I/O to a panel, SPI controller, or driver. Group layouts
come from the earlier AP tunables report. Firmware is validated by lac_read.
"""

import json
import struct
from pathlib import Path

from pza_rows import (
    CACHE,
    COLS,
    CTRL,
    PACKET,
    PORT,
    RAM,
    ROWS,
    STACK,
    STATE,
    VALUES,
    check,
    get,
    image,
    put,
    reg,
    simulator,
    uc,
    validate,
)

MAPPER = RAM + 0x6A74
BASE = VALUES + 0xC000
END = 0x108880
REPORT = (
    Path(__file__).resolve().parents[1]
    / "evidence/local/2026-12-20-bcal/pza-tunables.json"
)


def dispatch(d):
    pos = d.index(image(d))
    slot = d.index(struct.pack("<III", pos - 4096, 0x400000, 0x3D4))
    gap = struct.unpack_from("<I", d, slot + 24)[0]
    data, kind, size = struct.unpack_from("<III", d, slot + 112)
    ram = struct.unpack_from("<I", d, slot + 104)[0]
    check((gap, ram, kind, size) == (0x2C, 0x66A0, 0x500000, 0x190), "packed map")
    rows = []
    for i in (3, 4, 5):
        key, event, worker, callback = struct.unpack_from(
            "<IIII", d, 4096 + data + 0x66BC - ram + 16 * i
        )
        check((key, event) == (i, 6 if i == 5 else i), "mapper state")
        rows.append([key, event, hex((worker & ~1) - gap), hex((callback & ~1) - gap)])
    check(rows[0][2] == "0x101d58" and rows[1][2] == "0x1021aa", "LEC/SPI handoff")
    return rows


def prepare_mapper(d, params, single):
    m, run, events = simulator(d)
    m.mem_map(0x42204000, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    put(m, 0x40298038, "I", ROWS << 8 | COLS)
    put(m, CTRL, "I", 0x1103C)
    for key in ("config_blm_array_config", "config_staggering_grp_config"):
        for p, v in params[key]:
            put(m, 0x40000000 + int(p, 16), "I", int(v, 16))
    run(0x1009E0, 0x100A34, r4=CACHE, r5=CTRL, r6=0)
    run(0x1034EA, 0x103584, r0=0, sp=STACK)
    offsets = get(m, STATE + 0xFC, "2I")
    check(BASE + offsets[0] == PACKET, "LTS")
    put(m, RAM + 0xC34, "I", single << 19)
    # Stop after mapper_open has selected its groups, before timing setup.
    run(0x1026DE, 0x102724, r0=RAM + 0x100, sp=STACK)
    check(get(m, MAPPER + 0x24, "I") == (2,), "two groups")
    check(get(m, MAPPER + 0x1D8, "B") == (single,), "phase mode")
    return m, run, events, offsets


def mapper(d, params, single):
    m, run, events, offsets = prepare_mapper(d, params, single)
    # Group offsets at the common tail of LecConfig. No LEC engine is modelled.
    run(0x1020CA, 0x102180, r9=MAPPER, r4=1, r11=1, sp=STACK)
    destinations = get(m, PORT + 0x200, "2I")
    check(
        destinations == tuple(get(m, MAPPER + 0x54 + 0x30 * i, "H")[0] for i in (0, 1)),
        "group offsets",
    )
    phases = []
    for phase in [1] if single else [1, 0]:
        put(m, RAM + 0x68A0, "B", 0)
        events.clear()
        run(0x1021AA, END, r0=MAPPER, r1=phase, sp=STACK, lr=END | 1)
        check(m.reg_read(reg.UC_ARM_REG_R0) == 5, "next state")
        hdr = [
            (p, n)
            for access, p, n in events
            if BASE <= p < BASE + 0x12000 and access == uc.UC_MEM_WRITE
        ]
        start = get(m, PORT + 0x6F8, "I")[0]
        length = get(m, PORT + 0x6F4, "I")[0] >> 16
        check(hdr == [(BASE + start, 4)], "header")
        phases.append({"phase": phase, "offset": hex(start), "length": length})
    check(sum(x["length"] - 3 for x in phases) == ROWS * COLS * 2, "layout")
    return {
        "phase_packets": phases,
        "group_offsets": list(map(hex, destinations)),
        "lts_offsets": list(map(hex, offsets)),
    }


def main():
    d = validate()
    check(
        d[4096 + 0x83F074 :].startswith(b"iomfb_blm_single_phase_mode_disable\0"),
        "single-phase option",
    )
    params = json.loads(REPORT.read_text())["variants"]
    print(
        json.dumps(
            {
                "address_origin": hex(BASE),
                "state_event_worker_callback_packed": dispatch(d),
                "groups": {
                    k: {"bit19_" + str(flag): mapper(d, v, flag) for flag in (0, 1)}
                    for k, v in params.items()
                },
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
