"""Exercise BLM pending flags at power transitions. No physical power or device API."""

import json
import struct
from itertools import product

from bcal_isolation import (
    META,
    OBJ,
    OUTPUT,
    SIZE,
    STACK,
    STREAM,
    WORK,
    X,
    check,
    get,
    put,
    run,
    uc,
)
from bcal_postpack import CTRL, END, LIMIT, SLOTS, banks, configure, fixture, scalar
from pza_split import SHARED, ZERO, layout, validate

MAIN = META + 0x1000
SEC = META + 0x6000
BLM = 0x3D98
BLOCKS = 0x3CE8
INDEX = (BLM - BLOCKS) // 8
PENDING = OBJ + 0x20


def setup(m, d):
    for off, target in [
        (0x87F1B0 + 0x30, 0x332D4C),
        (0x87F1B0 + 0x40, 0x31E888),
        (0x87F1B0 + 0x158, 0x265000),
        (0x87F1B0 + 0x1018, 0x304D70),
        (0x87F1B0 + 0x10A0, 0x2FF888),
        (0x87F1B0 + 0x10A8, 0x2FF144),
        (0x8A2AA8, 0x28E634),
        (0x87B408 + 0x30, 0x2D81D8),
        (0x87B408 + 0x40, 0x2CF178),
        (0x87B408 + 0x48, 0x2CEFBC),
        (0x87B408 + 0x120, 0x2C81D0),
    ]:
        check(struct.unpack_from("<I", d, off)[0] == target, "slot")
    for off, s in [
        (0x841D8E, b"::will_power_off("),
        (0x84228D, b"::did_power_on("),
        (0x84230E, b"did_program_static()"),
        (0x8451E4, b"VDCL blob parsing"),
    ]:
        check(s in d[off : d.index(0, off)], "parent function")
    layout(m, d)
    for page in (0x31E000, 0x265000, 0x333000, 0x273000, 0x2FF000, 0x304000, 0x28E000):
        m.mem_map(page, 4096, uc.UC_PROT_EXEC | uc.UC_PROT_READ)
        m.mem_write(page, d[page : page + 4096])
    put(m, MAIN + 0x90, "Q", SEC)
    put(m, MAIN + BLM, "Q", OBJ)
    # Leave unrelated module pointers null. Stop at each method boundary.
    run(m, 0x31EA00, 0x31EA20, x19=MAIN, x20=STREAM)
    check(
        (m.reg_read(X + 21), m.reg_read(X), m.reg_read(X + 1)) == (INDEX, OBJ, STREAM),
        "will_power_off dispatch",
    )
    run(m, 0x333174, 0x333194, x19=MAIN, x20=STREAM)
    check(
        (m.reg_read(X + 25), m.reg_read(X), m.reg_read(X + 1)) == (INDEX, OBJ, STREAM),
        "did_power_on dispatch",
    )
    # The pipeline constructor sets this byte. Only the successful tail is modeled.
    run(m, 0x273550, 0x273570, x19=MAIN)
    check(get(m, MAIN + 0x268, "B") == (1,), "initial selector")
    run(m, 0x333628, 0x333630, x19=MAIN)
    check(get(m, MAIN + 0x268, "B") == (0,), "selector reset")


def selector(m, initial, mode, flag):
    put(m, MAIN + 0x268, "B", initial)
    put(m, SEC + 0x613A, "B", flag)
    # 0x265034 asks an external provider. Supply its result, stop before epilogue.
    run(m, 0x265038, 0x265058, x0=mode, x19=MAIN)
    result = m.reg_read(X + 8) & 1
    run(m, 0x333234, 0x333254, x0=result, x19=MAIN, x26=MAIN + BLOCKS, x20=STREAM)
    check(
        (m.reg_read(X + 27), m.reg_read(X), m.reg_read(X + 1)) == (INDEX, OBJ, STREAM),
        "static dispatch",
    )
    skip = m.reg_read(X + 2)
    check(skip == int(mode == 2 and initial and flag), "wrong static gate")
    return skip


def experiment(m, state):
    m.mem_map(ZERO, 0x6000, uc.UC_PROT_READ)
    redirect = False
    hits = []

    def route(cpu, pc, n, ctx):
        check(cpu.reg_read(X + 23) == WORK, "unexpected sample pointer")
        hits.append(redirect)
        if redirect:
            cpu.reg_write(X + 23, ZERO)

    m.hook_add(uc.UC_HOOK_CODE, route, begin=0x2C96BC, end=0x2C96BC)
    trace, _ = configure(m, state)
    original = banks(m)
    expected = [(a, v) for a, v in trace if a in SLOTS]
    check(
        len(expected) == 26208 and sum(v != 0 for a, v in expected) == 6048, "baseline"
    )
    streams = []

    def writes(cpu, access, p, n, v, d):
        check(n == 4 and p % 4 == 0, "stream store")
        streams.append((p - OUTPUT, v & 0xFFFFFFFF))

    m.hook_add(uc.UC_HOOK_MEM_WRITE, writes, begin=OUTPUT, end=OUTPUT + 0x7A8FFF)

    def unchanged():
        check(
            scalar(m, LIMIT) == 20646
            and scalar(m, CTRL) == 0x1103C
            and get(m, OBJ + 0x1D0, "B") == (1,),
            "global parameters",
        )
        check(
            m.mem_read(WORK, SIZE) == state[WORK - OBJ : WORK - OBJ + SIZE],
            "source change",
        )

    def requested():
        return get(m, PENDING, "I")[0]

    def step(entry, skip=0):
        hits.clear()
        streams.clear()
        run(m, entry, END, x0=OBJ, x1=STREAM, x2=skip, lr=END, sp=STACK)
        unchanged()
        return [(a, v) for a, v in streams if a in SLOTS]

    def blank():
        return all(not any(a) for a in banks(m))

    def reset():
        nonlocal redirect
        redirect = True
        put(m, PENDING, "I", 2)
        check(
            step(0x2CF178) == [(a, 0) for a, v in expected]
            and blank()
            and requested() == 0,
            "initial zero",
        )
        redirect = False

    def off():
        put(m, OBJ + 8, "Q", MAIN + 0x10)
        put(m, OUTPUT + SHARED + 0xC34, "I", 0xFFFFFFFF)
        streams.clear()
        # Enabled BLM after the gate. Stop before platform queries and property 247.
        run(m, 0x2D81F4, 0x2D8274, x0=1, x19=OBJ, x20=STREAM, sp=STACK)
        check(streams == [(SHARED + 0xC34, 0xFFFFC7FF)], "standby bits")
        check(blank() and requested() == 0x1FB, "off transition")
        unchanged()

    def on():
        # BLM +0x48, normal path after service queries, before mailbox work.
        run(m, 0x2CF008, 0x2CF02C, x19=OBJ, x0=1)
        check(blank() and requested() == 0x1FB, "power-on prefix")
        # Replay the mailbox assignment without locks or any external calls.
        run(m, 0x2B2D9C, 0x2B2DA4, x1=META + 0x1A00, x2=0xFFFFFFFF)
        check(
            get(m, META + 0x1AAC, "I") == (0xFFFFFFFF,) and requested() == 0x1FB,
            "mailbox assignment",
        )

    def vendor():
        # The two statuses are supplied at the end of the vendor parser. Do not
        # load any vendor file. Omit the parallel BRC call and table dispatch.
        put(m, SEC + 0x6380, "Q", STREAM)
        outcomes = []
        for specific, shared, enabled in product(range(2), repeat=3):
            reset()
            run(
                m,
                0x2FF70C,
                0x2FF714 if specific or shared else 0x2FF3D4,
                x21=specific,
                x27=shared,
            )
            count = 0
            if specific or shared:
                run(m, 0x304D90, 0x304DA0, x0=enabled, x19=MAIN)
                obj = m.reg_read(X)
                check(obj == (OBJ if enabled else 0), "BLM selection")
                if obj:
                    run(m, 0x2FF820, 0x2FF828, x0=obj, x19=MAIN)
                    run(m, 0x28E634, 0x28E638)
                    run(m, 0x2FF84C, 0x2FF858)
                    check(
                        m.reg_read(X + 1) == STREAM and m.reg_read(X + 20) == OBJ,
                        "full dispatch arguments",
                    )
                    check(
                        requested() == 0
                        and step(0x2C81D0) == expected
                        and banks(m) == original,
                        "unconditional reload",
                    )
                    count = len(expected)
            check(blank() == (count == 0) and not requested(), "vendor outcome")
            outcomes.append([specific, shared, enabled, count])
        return outcomes

    # Test the two OR operations for all combinations of the nine known pending bits.
    put(m, OBJ + 8, "Q", MAIN + 0x10)
    for seed in range(512):
        put(m, PENDING, "I", seed)
        run(m, 0x2D81F8, 0x2D8210, x19=OBJ, x20=STREAM)
        check(requested() == seed | 0x1C1, "first mask")
        run(m, 0x2D825C, 0x2D8274, x19=OBJ)
        check(requested() == seed | 0x1FB, "second mask")
    check(requested() == 511, "mask preservation")
    output = []
    for initial, mode, flag in product(range(2), range(4), range(2)):
        reset()
        off()
        on()
        skip = selector(m, initial, mode, flag)
        zone = step(0x2CF178, skip)
        if skip:
            check(
                not streams and not hits and requested() == 0x1FB and blank(),
                "skip did not defer",
            )
        else:
            check(
                zone == expected
                and hits == [False]
                and requested() == 0x70
                and banks(m) == original,
                "ordinary reload",
            )
            clear = [(a, v) for a, v in streams if 0x6E9000 <= a < 0x6E9000 + 11200 * 4]
            check(
                clear == [(0x6E9000 + 4 * i, 0) for i in range(11200)], "separate reset"
            )
        pending = requested()
        run(m, 0x333628, 0x333630, x19=MAIN)
        # The adjacent per-swap method can consume bits 4 to 7, not bit 1.
        check(step(0x2D82E4) == [] and blank() == bool(skip), "per-swap storage")
        post = requested()
        check(post == (0x10B if skip else 0), "swap mask")
        again = selector(m, get(m, MAIN + 0x268, "B")[0], mode, flag)
        check(not again, "unexpected repeated skip")
        zone2 = step(0x2CF178, again)
        check(
            zone2 == (expected if skip else [])
            and banks(m) == original
            and requested() == 0,
            "second static",
        )
        output.append(
            [initial, mode, flag, skip, hex(pending), len(zone), hex(post), len(zone2)]
        )
    # Compare persistence of the synthetic split with a one-time change.
    reset()
    off()
    on()
    redirect = True
    zero = step(0x2CF178)
    check(zero == [(a, 0) for a, v in expected] and blank(), "reapply split")
    redirect = False
    check(step(0x2D82E4) == [] and requested() == 0 and blank(), "next swap")
    check(step(0x2CF178) == [] and blank(), "no automatic rollback without flag")
    check(step(0x2C81D0) == expected and banks(m) == original, "full restore")
    return {
        "vendor_columns": ["specific", "global", "blm_enabled", "zone_writes"],
        "vendor_cases": vendor(),
        "block_index": INDEX,
        "pending_mask_cases": 512,
        "after_enabled_off": "0x1fb",
        "columns": [
            "initial",
            "mode_result",
            "flag",
            "skip",
            "after_static",
            "zone_writes",
            "after_swap",
            "next_static_zone_writes",
        ],
        "paths": output,
        "reapplied_split_stays_zero_until_repack": True,
        "full_restore_nonzero": sum(v != 0 for a, v in expected),
    }


if __name__ == "__main__":
    cpu, baseline, _ = fixture(stream_capacity=0x7A9000)
    setup(cpu, validate()[4096:])
    print(json.dumps(experiment(cpu, baseline), indent=2))
