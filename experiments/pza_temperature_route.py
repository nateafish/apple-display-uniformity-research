"""Trace J604's BLM temperature grid and exercise its write paths in RAM only."""

import argparse
import json
import struct

from bcal_isolation import (
    DATA,
    OBJ,
    OUTPUT,
    STACK,
    STREAM,
    arm,
    get,
    machine,
    put,
    run,
    uc,
)
from lac_read import check, validate
from pza_controls import live
from pza_switch_paths import sites

TEMP = DATA + 0x1000
PIPE = DATA + 0x2000
ARGUMENT = DATA + 0x3000
METHODS = DATA + 0x4000
MAPPING = DATA + 0x5000
PENDING = OBJ + 0x20
SCRATCH_BASE = 0x6B4000
SCRATCH_SIZE = 0x30000
SELECTOR_PAGE = 0x82000


def route(image):
    tables = (
        (0x871658, 0x20703C, 0x166D),
        (0x871690, 0x20655C, 0x98FB),
        (0x8716A0, 0x2063DC, 0xC811),
        (0x87B5B8, 0x2C5730, 0x999B),
        (0x87B5C0, 0x2C5720, 0xFF87),
        (0x87B5C8, 0x2C5710, 0xA029),
    )
    for address, pointer, tag in tables:
        check(
            struct.unpack_from("<II", image, address) == (pointer, 0x80110000 | tag),
            "vtable entry",
        )
    check(image[0x82ED97:].startswith(b"enable2DTemperatureCorrection\0"), "property")
    return {
        "property": sites(
            image,
            [
                0x266CA0,
                0x266CBC,
                0x266CC0,
                0x2691D8,
                0x269218,
                0x269224,
                0x26923C,
                0x269240,
            ],
        ),
        "provider_registration": sites(
            image,
            [
                0x322660,
                0x322664,
                0x322674,
                0x322694,
                0x3226A0,
                0x3226B4,
                0x3226B8,
                0x2C5730,
            ],
        ),
        "subscriber": sites(
            image,
            [
                0x207204,
                0x207210,
                0x207234,
                0x20725C,
                0x2C5710,
                0x2C5714,
                0x2C5718,
                0x2C5720,
                0x2C5724,
                0x2C5728,
            ],
        ),
        "update": sites(
            image,
            [0x2D8410, 0x2D8424, 0x2D842C, 0x2CF484, 0x2CF494, 0x2CF49C, 0x2CF4A4],
        ),
        "axes_and_grid": sites(
            image,
            [
                0x206568,
                0x20656C,
                0x206574,
                0x206578,
                0x206580,
                0x206590,
                0x2063EC,
                0x2063F4,
                0x2063FC,
                0x206664,
                0x20666C,
                0x2066A8,
                0x2066B4,
                0x206A88,
                0x206AB0,
                0x206AC0,
                0x206AE8,
                0x2CF570,
                0x2CF658,
                0x2CF7A0,
                0x2CF7F8,
                0x2CF808,
                0x2CF82C,
                0x2CF830,
                0x2CF83C,
                0x2CF854,
                0x2CF8E4,
            ],
        ),
        "method_entries": [[hex(x) for x in row] for row in tables],
    }


def setup(before, requested, minimum):
    pages = tuple(
        (p, 0x1000)
        for p in (0x1A3000, 0x206000, 0x269000, 0x2C5000, 0x2C6000, 0x2CF000, 0x8A3000)
    )
    sim = machine(extra_code=pages)
    sim.mem_map(OUTPUT + SELECTOR_PAGE, 0x1000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    sim.mem_write(OUTPUT + SCRATCH_BASE, b"\xa5" * SCRATCH_SIZE)
    put(sim, PIPE + 0xF0, "Q", TEMP)
    put(sim, TEMP, "Q", METHODS)
    put(sim, TEMP + 0x10, "B", 1 | (before << 1))
    put(sim, ARGUMENT + 0x40, "B", requested)
    put(sim, METHODS + 0x68, "Q", 0x20703C)
    put(sim, METHODS + 0xA0, "Q", 0x20655C)
    put(sim, METHODS + 0xB0, "Q", 0x2063DC)
    # A preexisting BCAL reload request exposes a change to its pending bit.
    put(sim, PENDING, "I", 2)
    put(sim, OBJ + 0x60, "Q", TEMP)
    put(sim, OBJ + 0x348, "2I", minimum, minimum + 800)
    put(sim, OBJ + 0x386, "H", 2)
    put(sim, OBJ + 0x38E, "B", 1)
    put(sim, STREAM, "Q", OUTPUT)
    put(sim, STREAM + 0x20, "Q", MAPPING)
    put(sim, MAPPING, "Q", METHODS)
    put(sim, TEMP + 0x620, "2I", 4, 5)
    put(sim, TEMP + 0x590, "4I", 0, 4, 8, 17)
    put(sim, TEMP + 0x5D8, "5I", 0, 3, 6, 10, 17)
    put(sim, TEMP + 0x80, "324I", *(minimum + 5 * i for i in range(324)))
    return sim


def test_case(before, requested, *, immediate, minimum):
    sim = setup(before, requested, minimum)
    notifications = []
    writes = []
    getters = {0x2CF570: 0x20655C, 0x2CF658: 0x20655C, 0x2CF7A0: 0x2063DC}

    def external_call(cpu, address, size, _):
        if address == 0x269240:
            # Observe the property callback request. Exercise the BLM listener
            # separately, without running the provider's temperature service.
            notifications.append(get(cpu, TEMP + 0x10, "B")[0])
            cpu.reg_write(arm.UC_ARM64_REG_PC, address + size)
        elif address == 0x2C68C0:
            cpu.reg_write(arm.UC_ARM64_REG_X0, 1)
            cpu.reg_write(arm.UC_ARM64_REG_PC, cpu.reg_read(arm.UC_ARM64_REG_LR))
        elif address == 0x1A3ACC:
            cpu.reg_write(arm.UC_ARM64_REG_X0, 0xC20000)
            cpu.reg_write(arm.UC_ARM64_REG_PC, address + size)
        else:
            # The ordinary method-table targets run with the real arguments.
            # The fixture supplies the object and does not model authentication.
            cpu.reg_write(arm.UC_ARM64_REG_LR, address + size)
            cpu.reg_write(arm.UC_ARM64_REG_PC, getters[address])

    def store(_cpu, _access, address, size, value, _):
        check(size == 4, "output write width")
        writes.append((address - OUTPUT, value))

    for pc in (0x269240, 0x2C68C0, 0x1A3ACC, *getters):
        sim.hook_add(uc.UC_HOOK_CODE, external_call, begin=pc, end=pc)
    sim.hook_add(
        uc.UC_HOOK_MEM_WRITE,
        store,
        begin=OUTPUT + SCRATCH_BASE,
        end=OUTPUT + SCRATCH_BASE + SCRATCH_SIZE - 1,
    )
    sim.hook_add(
        uc.UC_HOOK_MEM_WRITE,
        store,
        begin=OUTPUT + SELECTOR_PAGE,
        end=OUTPUT + SELECTOR_PAGE + 0xFFF,
    )

    run(sim, 0x2691D8, 0x269254, x0=PIPE, x1=ARGUMENT, sp=STACK, lr=0x269254)
    check(get(sim, TEMP + 0x10, "B")[0] == 1 | (requested << 1), "property flag")
    check(len(notifications) == int(before != requested), "notification count")
    if notifications:
        run(sim, 0x2C5720, 0x2C5730, x0=OBJ + 0x30, lr=0x2C5730)
        check(get(sim, PENDING, "I")[0] == 0xC2, "subscriber pending word")
        # End at the writer's normal exit, before its caller clears the bits.
        run(sim, 0x2CF4B0, 0x2CF90C, x0=OBJ, x1=STREAM, w2=immediate, sp=STACK)
        axes = [0x6B4BB0, 0x6B4BF4, 0x6B4C38, 0x6B4C7C]
        expected = {
            p + i * 4 for p, n in zip(axes, (4, 5, 4, 5), strict=True) for i in range(n)
        }
        expected |= set(range(0x6B4CC0, 0x6B4CC0 + 4 * 324, 4))
        expected |= {0x6B5538, 0x82C1C}
        check(
            {addr for addr, _ in writes} == expected and len(writes) == len(expected),
            "temperature table destinations",
        )
        grid = dict(writes)
        check(
            grid[0x6B4CC0] == 0
            and grid[0x6B4CC4] > 0
            and grid[0x6B4CC0 + 323 * 4] == 1023,
            "grid positive control",
        )
    else:
        check(not writes, "unexpected write")
    check(
        not any(
            p in (0x6B4010, 0x6B42C4)
            or 0x6B8800 <= p < 0x6BE680
            or 0x6C0B40 <= p < 0x6D4640
            for p, _ in writes
        ),
        "overlapping PZA",
    )
    return {
        "before": before,
        "requested": requested,
        "immediate_write": bool(immediate),
        "notification_count": len(notifications),
        "writes": len(writes),
        "pending_after_writer": hex(get(sim, PENDING, "I")[0]),
        "first_last_write": [hex(writes[0][0]), hex(writes[-1][0])] if writes else [],
    }, writes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--read", action="store_true", help="also query two display properties"
    )
    args = parser.parse_args()
    full = validate()
    summaries = []
    for before, requested, immediate in ((0, 0, 1), (0, 1, 1), (0, 1, 0), (1, 0, 1)):
        summary, trace = test_case(before, requested, immediate=immediate, minimum=100)
        summaries.append(summary)
        if before == 0 and requested == 1 and immediate:
            direct_trace = trace
        elif before == 0 and requested == 1:
            check(trace == direct_trace, "unpinned writer differs from immediate")
    result = {
        "build": "26D5036g",
        "static": route(full[4096:]),
        "ram_only": summaries,
    }
    if args.read:
        result["live_properties"] = live(
            ["enable2DTemperatureCorrection", "IOMFBSupports2DBL"]
        )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
