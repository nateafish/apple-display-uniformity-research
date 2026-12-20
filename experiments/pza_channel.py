"""Compare J604 LED channel selection, KSF and CalCLUT in private Unicorn memory.

No settings change or physical I/O. --read only reports selected registry scalars.
"""

import argparse
import json

from pza_led_gain import (
    CODE,
    DATA,
    META,
    OBJ,
    OUTPUT,
    RAM,
    SLOTS,
    STACK,
    STREAM,
    check,
    get,
    live,
    machine,
    put,
    reg,
    run,
    uc,
    validate,
)
from pza_led_route import LED


def start(d):
    m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    m.mem_map(CODE, 0x9000, 5)
    m.mem_write(CODE, d[0x3E8C6C:0x3F0F52])
    # Preserve the additional 0x2c and 2 byte gaps for referenced constants.
    m.mem_write(CODE + 0x8314, d[0x3F0F52:0x3F1082])
    for a, n in [(RAM, 0x20000), (0x40440000, 0x40000), (0x40298000, 4096)]:
        m.mem_map(a, n, 3)

    def step(a, b, **regs):
        for k, v in regs.items():
            m.reg_write(getattr(reg, "UC_ARM_REG_" + k.upper()), v)
        m.emu_start(a | 1, b, count=10000)
        check(m.reg_read(reg.UC_ARM_REG_PC) == b, "unexpected LED branch")

    return m, step


def channel(d, word):
    m, step = start(d)
    for i, q in enumerate(SLOTS):
        put(m, q + 4, "I", i + 100)
    put(m, RAM + 0xCD4E, "B", 36)
    put(m, RAM + 0xCD59, "B", 56)
    put(m, RAM + 0xB574, "I", word)
    step(0x101068, 0x10114C, r0=RAM, sp=RAM + 0x10000)
    step(0x1011F8, 0x101352, r6=0, r5=1)
    step(0x100D5C, 0x100F8E, r5=RAM + 0xCD4E, r8=RAM + 0xCD59)
    rows = [get(m, q + 12, "II") + get(m, q + 0x2C, "II") for q in SLOTS]
    check(rows[3][1] == rows[4][1] == 105, "channel 5 source")
    taps = []

    def hook(cpu, k, a, n, v, _):
        taps.append([hex(a), v])

    m.hook_add(uc.UC_HOOK_MEM_WRITE, hook, begin=0x40440000, end=0x4047FFFF)
    step(0x101604, 0x10161C)
    first = taps.copy()
    taps.clear()
    put(m, 0x4029804C, "I", 240)
    step(
        0x102122,
        0x1021D8,
        r4=RAM + 0xBD4C,
        r5=RAM + 0x13CB0,
        r10=RAM + 0x1000,
        r11=RAM + 0xCD50,
    )
    check(
        first == [["0x40479a84", 1], ["0x40479884", 1], ["0x40479684", 1]],
        "first triggers",
    )
    flags = [word >> i & 1 for i in (10, 11)]
    control = [rows[3][2], rows[4][2]]
    check(control == [3 - flags[0], 1 - flags[1]], "selection")
    expected = ([["0x40479684", 1]] if not flags[0] else []) + (
        [["0x4047991c", 60], ["0x40479884", 1]] if not flags[1] else []
    )
    check(taps == expected, "later triggers")
    return dict(
        shared_word=hex(word),
        input_tags=[rows[3][1], rows[4][1]],
        output_fields=control,
        first=first,
        later=taps,
    )


def ksf(d, w):
    m, step = start(d)
    rows = RAM + 0x8000
    put(m, RAM + 0xBA4C, "I", w)
    put(m, RAM + 0xBA58, "I", 96 << 16)
    put(m, RAM + 0xBAE0, "I", 32 << 6)
    put(m, rows, "97I", *range(97))
    step(0x101652, 0x10188E, r9=rows, r8=0, r11=0, sp=RAM + 0x10000)
    return get(m, 0x40468120, "97I")


def led_state(m, mode, no_brc, boot):
    # Simulate mode 3 LED configuration. 'boot' stands for a lookup result,
    # not a recommendation or an operation on boot settings.
    put(m, OBJ + 0x40, "I", LED)
    put(m, OBJ + 0x45, "BB", 0, 0)
    put(m, STACK + 8, "I", boot or 0)
    run(m, 0x2E3558, 0x2E356C, x0=int(boot is not None), sp=STACK, x19=OBJ)
    override = get(m, OBJ + 0x46, "B")[0]
    put(m, STREAM, "Q", OUTPUT)
    m.ctl_flush_tb()
    run(m, 0x2E6270, 0x2E6284, x20=OBJ, x21=STREAM, x27=META)
    if override:
        run(m, 0x2E6288, 0x2E6310, x0=no_brc)
    else:
        m.ctl_flush_tb()
        run(m, 0x2E6288, 0x2E62A4, x0=no_brc)
        check(m.reg_read(uc.arm64_const.UC_ARM64_REG_X1) == 196, "mode getter")
        run(m, 0x2E62A8, 0x2E6310, x0=mode)
    return get(m, OUTPUT + LED + 0xB574, "I")[0]


def clut(m, off):
    put(m, DATA + 0x40, "I", off)
    run(m, 0x2BB0D0, 0x2BB0E8, x0=OBJ, x1=DATA)
    # Both bits in +0x1c are set as a positive control.
    put(m, OBJ + 0x38, "Q", META)
    put(m, META + 0x1C, "B", 3)
    put(m, OUTPUT + 0x83B0C, "I", 0xFF)
    put(m, OBJ + 0x4C, "I", 0xFF)
    run(m, 0x2BAF50, 0x2BAF7C, x0=0, x19=OBJ)
    run(m, 0x2BB1C8, 0x2BB288, x19=STREAM, x20=OBJ, x27=0x83B0C, sp=STACK)
    check(m.reg_read(uc.arm64_const.UC_ARM64_REG_X1) == 0xBB0004, "CalCLUT output")
    cmd = get(m, STACK + 0x30, "I")[0]
    run(m, 0x2BB28C, 0x2BB2C8)
    run(m, 0x2BB4F0, 0x2BB52C)
    return [cmd, get(m, OUTPUT + 0x83B0C, "I")[0]]


def switches(d):
    m = machine(extra_code=((0x2BA000, 8192), (0x2D9000, 4096), (0x2E3000, 0x4000)))
    for page, size in ((LED, 0xC000), (0x83000, 4096), (0x5D0000, 4096)):
        m.mem_map(OUTPUT + page, size, 3)
    out = {}
    for mode, no_brc, boot in (
        (0, 0, None),
        (1, 0, None),
        (0, 1, None),
        (1, 1, None),
        (0, 0, 0),
    ):
        word = led_state(m, mode, no_brc, boot)
        check(
            word == 0x4000 | (int(mode or boot == 0) << 11) | (no_brc << 10),
            "LED control",
        )
        out[f"mode{mode}_brcOff{no_brc}_{'absent' if boot is None else 'lookup0'}"] = (
            channel(d, word)
        )
    k = []
    for flag in (0, 1):
        put(m, OUTPUT + LED + 0xBA4C, "I", 7)
        put(m, OUTPUT + 0x5D0004, "I", 0xFF)
        m.ctl_flush_tb()
        run(m, 0x2E6218, 0x2E6270, x0=flag, x20=OBJ, x21=STREAM)
        shared = get(m, OUTPUT + LED + 0xBA4C, "I")[0]
        m.ctl_flush_tb()
        if flag:
            run(m, 0x2D9824, 0x2D9860, x0=1, x20=STREAM, sp=STACK)
            check(m.reg_read(uc.arm64_const.UC_ARM64_REG_X1) == 0x5D0004, "BRC output")
            brc = get(m, STACK + 0xC, "I")[0]
        else:
            run(m, 0x2D9824, 0x2D9864, x0=0, x20=STREAM, sp=STACK)
            brc = None
        vals = ksf(d, shared)
        check(
            vals == tuple(i if flag else max(i, 32) for i in range(97)),
            "LED test curve",
        )
        k.append(
            dict(
                disabled=bool(flag),
                other_command=brc,
                led_flags=shared,
                raised=sum(i != x for i, x in enumerate(vals)),
            )
        )
    cal = [clut(m, v) for v in (0, 1)]
    check(cal == [[49, 255], [48, 254]], "CalCLUT fields")
    return dict(led=out, ksf=k, calclut=cal)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--read", action="store_true")
    args = p.parse_args()
    result = switches(validate()[4096:])
    if args.read:
        result["reported"] = live(
            [
                "ModeBlm",
                "PCC2DEnable",
                "DisablePCC2DBrc",
                "BypassPCC2DLed",
                "PCC2DLedAccelOut",
                "DisableCalClut",
                "disableBLKSFComp",
            ]
        )
    print(json.dumps(result, indent=2))
