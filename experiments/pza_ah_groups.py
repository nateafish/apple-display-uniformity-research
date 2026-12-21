"""J604 block 48: trace synthetic group maps through active reception and AH processing.
No device requests. Each processor runs in independent Unicorn memory.
"""

import json

from bcal_isolation import META, OBJ, OUTPUT, STACK, X, check, get, put, run, uc
from bcal_postpack import END, banks, scalar
from pza_controls import controls
from pza_current_only import FRAME, FULL, OFF, ON, SHARED, Bench, validate
from pza_m3 import PORT, RAM, image
from pza_m3 import STACK as TS
from pza_rows import AH, ROWS, simulator

DATA = META + 0x36000
MAP = 0xD98


def receiver(b, groups, order):
    m = b.m
    prev = bytes(m.mem_read(OBJ, 0x30000))
    m.mem_write(DATA, bytes(372))
    put(m, DATA, "IBBBB", 1, groups, 4, 6, 1)
    put(m, DATA + 12, "I", 17)
    m.mem_write(DATA + 16, bytes(order))
    b.events.clear()
    run(m, 0x2D5678, END, x0=OBJ, x1=DATA, sp=STACK, lr=END)
    after = bytes(m.mem_read(OBJ, 0x30000))
    check(m.reg_read(X) == 0 and after[0x346] == 1, "AH receiver")
    check(
        prev[:0x1D4] == after[:0x1D4]
        and prev[0x348:] == after[0x348:]
        and not b.events,
        "outside AH",
    )
    check(after[0x1E0 : 0x1E0 + ROWS] == bytes(order), "row map")


def reduce_rows(dcp, stream, groups, order):
    c, step, events = simulator(dcp)
    c.mem_write(RAM, bytes(stream.mem_read(OUTPUT + SHARED, 0x2000)))
    put(c, AH, "I", ROWS)
    # Bring in the group count without simulating other AH services.
    step(0x1042FA, 0x104306, r5=RAM, r10=AH)
    check(get(c, AH + 8, "I")[0] == groups, "group count")
    put(c, PORT + 0x54C, "36H", *range(ROWS))
    put(c, PORT + 0x5D8, "36I", *range(1, ROWS + 1))
    events.clear()
    step(0x10459A, 0x104684, r10=AH, sp=TS)
    sums = get(c, AH + 0x384, f"{groups}I")
    expect = tuple(
        sum(i + 1 for i, g in enumerate(order) if g == k) for k in range(groups)
    )
    hi, lo = get(c, AH + 0x3C8, "2I")
    check(
        sums == expect
        and (hi, lo) == (max(expect), min(expect))
        and get(c, AH + 0x484, "I") == (666,),
        "row sums",
    )
    check(
        events
        == [(uc.UC_MEM_READ, PORT + 0x54C + 4 * (i // 2), 4) for i in range(ROWS)]
        + [(uc.UC_MEM_READ, PORT + 0x5D8 + 4 * i, 4) for i in range(ROWS)],
        "row inputs",
    )
    return sums


def report():
    dcp = validate()
    d = dcp[4096:]
    pos = dcp.index(image(dcp))
    check(
        dcp[pos + 0x8333 - 44 :].startswith(b"ah_thr.c\0")
        and dcp[pos + 0x8373 - 44 :].startswith(b"ah_open\0"),
        "AH identifiers",
    )
    ah = controls(d)[200]
    check(ah["name"] == "BLMAHMode" and ah["callback"] == "0x2d0b48", "AH mode")
    b = Bench()
    m = b.m
    m.mem_map(0x2D5000, 4096, 5)
    m.mem_write(0x2D5000, d[0x2D5000:0x2D6000])
    static, base = b.prepare(b.factory)
    factory = banks(m), b.stats()
    rows = {}
    for kind, n, group in (
        ("adjacent", 9, [i // 4 for i in range(ROWS)]),
        ("interleaved", 9, [i % 9 for i in range(ROWS)]),
        ("six", 6, [i // 6 for i in range(ROWS)]),
    ):
        sums = []
        settings = []
        for mode in (0, 1, 2):
            st, pw = b.prepare(b.factory)
            check(st == static and pw == base, "factory replay")
            receiver(b, n, group)
            put(m, DATA + 0x500, "I", 1)
            put(m, DATA + 0x400 + 64, "I", mode)
            run(
                m,
                0x2D0B48,
                END,
                x0=OBJ,
                x1=DATA + 0x400,
                x2=DATA + 0x500,
                lr=END,
                sp=STACK,
            )
            check(b.active() == 1 and b.pending() == 0 and not b.events, "active flags")
            check(not b.step(FRAME) and not b.step(ON, 1), "active calls")
            check(b.step(FULL) == static, "PZA and static controls")
            b.step(OFF)
            power = b.step(ON, 1)
            check((banks(m), b.stats()) == factory, "PZA and coefficients")
            check(
                [(p, v) for p, v in power if p < SHARED]
                == [(p, v) for p, v in base if p < SHARED],
                "nonshared writes",
            )
            check(get(m, OUTPUT + SHARED + MAP, "36I") == tuple(group), "row transfer")
            ctl = (scalar(m, SHARED + 0xC34) >> 3) & 3
            check(ctl == (0, 1, 3)[mode], "AH bits")
            settings.append(ctl)
            sums.append(reduce_rows(dcp, m, n, group))
        check(sums[0] == sums[1] == sums[2], "forced AH fragment")
        rows[kind] = {
            "groups": n,
            "shared_mode_field": settings,
            "after_restart_writes": len(power),
            "reciprocal_code": scalar(m, SHARED + 0x3708),
            "forced_m3_sums": sums[0],
        }
    return {
        "factory_writes": len(base),
        "scenarios": 9,
        "active_set_direct_writes": 0,
        "frame_pza_writes": 0,
        "static_exact_match": True,
        "mode": ah,
        "groups": rows,
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
