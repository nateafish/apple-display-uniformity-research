"""Follow the 'zerod' message through the BLM boot word using private Unicorn RAM."""

import json
from itertools import product

from bcal_isolation import META, OBJ, OUTPUT, STACK, STREAM, X, check, get, put, run, uc
from bcal_postpack import CTRL, END, LIMIT, PC, banks, configure, fixture, scalar
from pza_controls import controls, live
from pza_m3 import CACHE, PORT, RAM, validate
from pza_m3 import CTRL as MCU_CTRL
from pza_m3 import STACK as MSP
from pza_rows import simulator
from pza_split import SHARED, layout

MODE = OBJ + 0x27F7D
MASK = (1 << 21) - 1


def collect(d):
    m, state, _ = fixture()
    layout(m, d)
    m.mem_map(0x2CB000, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(0x2CB000, d[0x2CB000:0x2CC000])
    check(
        d[0x83F1CE:].startswith(b"blm is zerod %d Blm firmware disable %d"),
        "mode message",
    )
    check(controls(d)[196]["callback"] == "0x2d812c", "mode handler")
    for p in (0x2D8164, 0x2D81C4):
        # Skip only the diagnostic message.
        m.hook_add(
            uc.UC_HOOK_CODE,
            lambda c, addr, n, u: c.reg_write(PC, addr + 4),
            begin=p,
            end=p,
        )
    trace, _ = configure(m, state)
    original = banks(m)
    records = []
    words = {}
    for previous, active, value in product(range(2), range(2), range(3)):
        m.mem_write(OBJ, state)
        put(m, MODE, "BB", previous, 0)
        put(m, OBJ + 0xC0, "B", active)
        put(m, META + 0x440, "I", value)
        run(m, 0x2D812C, END, x0=OBJ, x1=META + 0x400, sp=STACK, lr=END)
        rc = m.reg_read(X) & 0xFFFFFFFF
        z, skip = get(m, MODE, "BB")
        check(rc == (0x8000000A if active else 0), "mode status")
        check(
            (z, skip)
            == (
                (previous if active or value == 2 else value),
                int(not active and value == 2),
            ),
            "flags",
        )
        # Only the initial guard of set_mcpu_power. Never emulate external power calls.
        run(
            m,
            0x2CB150,
            END if skip else 0x2CB180,
            x0=OBJ,
            x1=STREAM,
            x2=1,
            sp=STACK,
            lr=END,
        )
        check(get(m, OBJ + 0xC0, "B") == (active,), "power branch")
        if skip:
            check(m.reg_read(X) == 0, "power guard")
        records.append([previous, active, value, hex(rc), z, skip])
        if active or skip:
            continue
        modified = bytes(m.mem_read(OBJ, len(state)))
        res, _ = configure(m, modified)
        check(
            res == trace
            and banks(m) == original
            and scalar(m, LIMIT) == 20646
            and scalar(m, CTRL) == 0x1103C,
            "configured table differs",
        )
        # Fixed responses for adjacent boot settings as in pza_controls.boot_controls.
        put(m, OBJ + 0x346, "B", 1)
        put(m, OBJ + 0xF9A, "B", 1)
        put(m, OBJ + 0xA0, "B", 6)
        put(m, OBJ + 0xA2, "B", 1)
        run(
            m,
            0x2CB920,
            0x2CB930,
            x0=0,
            sp=STACK,
            x19=STREAM,
            x20=OBJ,
            x21=MODE,
            x24=META + 0x38000,
        )
        run(m, 0x2CB96C, 0x2CB97C)
        run(m, 0x2CB9BC, 0x2CB9C0)
        run(m, 0x2CBA30, 0x2CBA48, x0=1)
        run(m, 0x2CBA70, 0x2CBA80)
        run(m, 0x2CBAF4, 0x2CBC50)
        pair = get(m, OUTPUT + SHARED + 0xC34, "II")
        check(
            pair == words.setdefault(z, pair)
            and pair[1] == 0x1666
            and ((pair[0] >> 14) & 1) == z,
            "mode mailbox",
        )
    check(words[0][0] ^ words[1][0] == 1 << 14, "mode selector")
    return words, records


def processor(d, words):
    m, step, events = simulator(d)
    base = PORT + 0x14E8
    count = 0
    examples = []
    for z, nibble, guard, seq in product(
        range(2),
        range(16),
        (0, 0xFFFFFFFF),
        [(0, 0x12345, 0x87654), (0xFFFFFFFF, 0x12345678, 0)],
    ):
        m.mem_write(RAM, bytes(0x12000))
        put(m, RAM + 0xC34, "II", *words[z])
        ctrl = 0x11000 | nibble << 2
        put(m, MCU_CTRL, "I", ctrl)
        step(0x100A34, 0x100A64, r4=CACHE, r5=MCU_CTRL)
        prev = words[z][1] << 5
        check(
            get(m, CACHE + 0x34, "III") == (prev, prev, ctrl)
            and get(m, CACHE + 0x32, "B") == (z,),
            "initial mode",
        )
        for raw in seq:
            put(m, 0x4029804C, "I", raw)
            step(0x10312C, 0x103146, r8=0x40298020)
            cur = min((raw >> 3) & 0x3FFFFF, MASK)
            check(get(m, CACHE + 0x34, "II") == (cur, prev), "frame scalar")
            put(m, base, "II", guard, guard)
            put(m, PORT + 0x90, "I", guard)
            events.clear()
            step(0x100CDE, 0x100D5E, r8=MCU_CTRL, r9=base, r4=2, sp=MSP)
            expected = [base + 4, base] if z else []
            writes = [p for a, p, n in events if a == uc.UC_MEM_WRITE]
            check(writes == expected + [PORT + 0x90] * 2, "unexpected M3 port update")
            check(
                get(m, PORT + 0x90, "I") == ((guard & ~3) | (z * 3),),
                "pair enable mask",
            )
            obs = get(m, base, "II")
            expected = (
                ((guard & ~MASK) | prev, (guard & ~MASK) | cur) if z else (guard, guard)
            )
            check(obs == expected and get(m, MCU_CTRL, "I") == (ctrl,), "pair values")
            if guard == 0 and nibble == 15 and seq[0] == 0:
                examples.append([z, raw, *obs])
            count += 1
            prev = cur
    return {
        "frames": count,
        "pair_columns": [
            "mode_bit",
            "synthetic_word",
            "value_at_54e8",
            "value_at_54ec",
        ],
        "examples": examples,
    }


def main():
    d = validate()
    words, records = collect(d[4096:])
    print(
        json.dumps(
            {
                "reported": live(
                    [
                        "ModeBlm",
                        "BLMAHMode",
                        "PCC2DEnable",
                        "BypassPCC2DLed",
                        "DisablePCC2DBrc",
                        "IOMFBSupports2DBL",
                    ]
                ),
                "columns": [
                    "previous",
                    "active",
                    "requested",
                    "status",
                    "mode_flag",
                    "skip_power",
                ],
                "cases": records,
                "mailbox_examples": [list(map(hex, words[k])) for k in (0, 1)],
                "m3": processor(d, words),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
