"""Read-only J604 scalar checks. Replays restored AP kernel and DCP in different emulators."""

import json
import struct

from bcal_isolation import OBJ, STACK, X, arm, check, get, put, run, uc
from bcal_postpack import CTRL, LIMIT, SLOTS, banks, configure, fixture, scalar
from factory_bcal import registry
from pza_inputs import at, im, md, string, where

ONE = 1 << 16


def host():
    (b,) = registry("-p", "IODeviceTree", "-r", "-n", "backlight", "-d", "1")
    (live,) = registry("-r", "-c", "AppleARMBacklight", "-d", "1")
    params = live["backlight-calibration-parameters"]

    def read(key):
        return struct.unpack("<i", b[key])[0]

    products = [read(k) for k in ("LmaxProduct", "LmidProduct", "LminProduct")]
    currents = [
        read(k)
        for k in (
            "calibratedMaxCurrent",
            "calibratedMidCurrent",
            "milliAmps2DACPart2MaxCurrent",
        )
    ]
    coeff = [
        read(k)
        for k in ("mA2Nits2ndOrderCoef", "mA2Nits1stOrderCoef", "mA2Nits0thOrderCoef")
    ]
    check(
        currents
        == [
            params[k]
            for k in (
                "current-for-max-backlight",
                "current-for-mid-backlight",
                "hardware-max-current-limit",
            )
        ],
        "AP live inputs",
    )
    start = 0x8CD5000
    n = 0xA000
    p = where(start, n)
    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    m.ctl_set_cpu_model(arm.UC_CPU_ARM64_MAX)
    m.mem_map(start, n, 5)
    m.mem_write(start, bytes(im[p : p + n]))
    m.mem_map(OBJ, 4096, 3)
    m.mem_map(STACK - 4096, 8192, 3)
    put(m, OBJ + 0x190, "3i", *products)
    put(m, OBJ + 0x1A8, "3i", *currents)
    put(m, OBJ + 0x2BC, "3i", *coeff)
    put(m, OBJ + 0x21A, "B", 1)
    run(m, 0x8CD59EC, 0x8CD5A90, sp=STACK, x19=OBJ)
    panel = get(m, OBJ + 0x19C, "3i") + get(m, OBJ + 0x1B4, "i")
    check(
        panel
        == tuple(
            params[k]
            for k in (
                "lMaxPanel",
                "lMidPanel",
                "lMinPanel",
                "milliAmps2NitsScaleFactor",
            )
        ),
        "reconstructed scalars",
    )

    def ins(pc):
        p = where(pc, 4)
        return next(md.disasm_lite(im[p : p + 4], pc))[2:]

    for pc, key, off, store, expected in (
        (
            0x8CDA248,
            "CompensationTweak",
            0xB08,
            0x8CDA26C,
            ("str", "d8, [x26, #0x300]"),
        ),
        (0x8CDA290, "scaler", 0xB1A, 0x8CDA2CC, ("str", "w0, [x26, #0x304]")),
        (0x8CDA2F4, "cap", 0xB21, 0x8CDA330, ("str", "w0, [x26, #0x300]")),
        (0x8CDB418, "pcc-enable", 0xB25, 0x8CDB458, ("strb", "w8, [x19, #0x219]")),
    ):
        check(
            string(0x717C000 + off) == key
            and ins(pc) == ("add", f"x1, x1, #{hex(off)}")
            and ins(store) == expected,
            "property",
        )
    check(
        "Trinity update" in string(0x717D796)
        and "Harmony scaler update" in string(0x717D806),
        "scalar paths",
    )
    default = at(0x7170230, "2I")
    check(default == (1000 * ONE, ONE), "defaults")
    put(m, STACK + 0x58, "Q", OBJ)
    trials = 0
    # Both simulated settings use synthetic factors, never submit properties.
    for cap, scale in [default, (ONE + ONE // 4, ONE // 2), (ONE, 0)]:
        put(m, OBJ + 0x300, "2i", cap, scale)
        for x in (
            0,
            ONE // 2,
            ONE,
            ONE + 1,
            ONE + ONE // 8,
            ONE + ONE // 2,
            2 * ONE,
            4 * ONE,
        ):
            y = x if x <= ONE else min(cap, ONE + ((scale * (x - ONE)) >> 16))
            run(m, 0x8CDA580, 0x8CDA618, sp=STACK, w0=x)
            check(m.reg_read(X + 21) == y, "scalar path 1")
            put(m, OBJ + 0x219, "B", 1)
            run(m, 0x8CDDFDC, 0x8CDE094, w21=ONE, x20=OBJ, w22=x)
            check(
                get(m, OBJ + 0x150, "I") == (y,)
                and m.reg_read(X + 25) == (panel[0] * y) >> 16,
                "Trinity factor",
            )
            put(m, OBJ + 0x219, "B", 0)
            run(m, 0x8CDDFDC, 0x8CDE198, w21=ONE, x20=OBJ, w22=x)
            check(m.reg_read(X + 21) == y, "Harmony factor")
            trials += 1
    # Compare all three implementations in this restored kernel slice.
    for fn in (0x9B16998, 0x9B25148, 0x9B3E3C0):
        check(
            ins(fn + 4) == ("mov", "w0, #0") and ins(fn + 8) == ("ret", ""),
            "temp query",
        )
    for fn in (0x9B16A7C, 0x9B2529C, 0x9B3E514):
        check(
            ins(fn + 4) == ("mov", "w0, #0x2c7")
            and ins(fn + 8) == ("movk", "w0, #0xe000, lsl #16")
            and ins(fn + 12) == ("ret", ""),
            "temp setter",
        )
    return {
        "device_tree_use_trinity": read("use-trinity"),
        "live_current_Q16": currents,
        "live_current_mA": [v / ONE for v in currents],
        "replayed_panel_and_scale_Q16": panel,
        "matching_live_scalars": len(panel),
        "simulated_factor_cases": trials,
        "default_cap_and_scaler_Q16": default,
        "temperature_methods": {"pairs": 3, "need": 0, "set_return": "0xe00002c7"},
    }


def dcp():
    m, original, _ = fixture()
    trace, _ = configure(m, original)
    before = banks(m)
    check(scalar(m, LIMIT) == 20646, "bound")
    # Counterfactual only. Keep the valid flag and all other BCAL inputs fixed.
    alt = bytearray(original)
    struct.pack_into("<H", alt, 0xC4, 13860)
    new, _ = configure(m, bytes(alt))
    check([p for p, v in trace] == [p for p, v in new], "write order")
    changed = [(p, a, b) for (p, a), (_, b) in zip(trace, new) if a != b]
    check(
        len(changed) == 21
        and not any(p in SLOTS or p == CTRL for p, a, b in changed)
        and banks(m) == before,
        "bound isolation",
    )
    check(
        (0x6B44C4, 21130, 0) in changed and (0x6B453C, 4461, 8128) in changed,
        "reciprocals",
    )
    restored, _ = configure(m, original)
    check(restored == trace and banks(m) == before, "scalar restore")
    return {
        "static_writes": len(trace),
        "different_words": len(changed),
        "pza_table_changes": 0,
        "unchanged_control": hex(scalar(m, CTRL)),
        "changed": [[hex(p), a, b] for p, a, b in changed],
        "restored": True,
    }


if __name__ == "__main__":
    print(json.dumps({"host": host(), "dcp": dcp()}, indent=2))
