"""Trace the two-bit LEC job input in the installed DCP and pinned Apple images."""

import argparse
import json
import struct
from pathlib import Path

from lac_read import check, validate
from pza_access import decode
from pza_external import CASES, TH, apple_member, blms, normalized, sha
from pza_reload_compare import mapper
from pza_timing_override import verify

LOCAL = (0xA6A, 0x216A, 0x3530, 0x4492)
SITES = {
    "local": LOCAL,
    "MacBoo-26C62-t8132dcp.im4p": LOCAL,
    "MBP-24B2083-t604xdcp.im4p": (0xA62, 0x2158, 0x3564, 0x449E),
    "iPad16-21F84-t8132dcp.im4p": (0xA1A, 0x2018, 0x342C, 0x4262),
    "MacBoo-26C62-t8152dcp.im4p": (0x1926, 0x302E, 0x43F0, 0x5356),
}


def instruction_rows(blob, first):
    return [(pc, op, args) for pc, _, op, args in TH.disasm_lite(blob[first:], first)]


def terms(blob, first, address):
    return list(
        decode(blob, "thumb", 0, first, len(blob), region=(address, address + 4))
    )


def inspect(name, d):
    ((start, first, blob),) = blms(d)
    rows = instruction_rows(blob, first)
    index = {pc: i for i, (pc, _, _) in enumerate(rows)}
    entry, mapper_zero, lts_zero, ah_one = SITES[name]
    destination = CASES[name][0] + 0x210
    ((site, op, _, args),) = terms(blob, first, destination)
    check((op, args) == ("str", "r1, [r0, #0x64]"), "LEC field store")
    body = [r[1:] for r in rows[index[entry] : index[site]]]
    check(("and", "r1, r1, #3") in body, "LEC field mask")
    if ("ldr", "r1, [sp, #0x124]") in body:
        check(
            body[:3]
            == [
                ("sub", "sp, #0x10"),
                ("push", "{r4, r5, r6, lr}"),
                ("push.w", "{r8, sb, sl, fp}"),
            ],
            "stack offset for argument",
        )
    else:
        check(
            body[:3]
            == [
                ("sub", "sp, #0x10"),
                ("push", "{r4, r5, r6, r7, lr}"),
                ("add", "r7, sp, #0xc"),
            ]
            and ("ldr.w", "r1, [r7, #0x10c]") in body,
            "frame pointer offset for argument",
        )
    # Both prologues take the field from the caller's SP+0xf4.
    callers = [
        pc
        for pc, op, args in rows
        if op in ("bl", "b", "b.w") and args == f"#{entry:#x}"
    ]
    regular, lts, las, ah = callers
    state = mapper(d, first, blob)
    check(int(state["lec"], 16) <= regular < int(state["spi"], 16), "Mapper job")
    zero_window = [r[1:] for r in rows[index[mapper_zero] - 5 : index[regular]]]
    frame_offset = 0x11C if name.startswith("MBP-") else 0x124
    zero_store = ("str", f"r4, [sp, #{frame_offset + 16 + 0xF4:#x}]")
    check(
        ("movs", "r4, #0") in zero_window
        and rows[index[mapper_zero]][1:] == zero_store
        and ("add", f"r3, sp, #{frame_offset:#x}") in zero_window
        and ("ldm", "r3, {r0, r1, r2, r3}") in zero_window,
        "Mapper mode field",
    )
    check(
        ("movs", "r2, #0xf8") in zero_window and ("subs", "r2, #4") in zero_window,
        "Mapper parameter copy",
    )
    for call, offset in [(lts, 0x48), (las, 0x20), (ah, 0x5C)]:
        stage = [r[1:] for r in rows[index[call] - 11 : index[call]]]
        check(
            ("movs", "r2, #0xf8") in stage and ("subs", "r2, #4") in stage,
            "statistics parameter copy",
        )
        check(
            any(
                op == "add.w"
                and args in [f"r1, {base}, #{offset:#x}" for base in ("sl", "r8")]
                for op, args in stage
            ),
            "statistics input source",
        )

    for pc, dest, value, stored in [
        (lts_zero, "r8", 0, "r8, [sb, #0x13c]"),
        (ah_one, "sb", 1, "sb, [sl, #0x150]"),
    ]:
        i = index[pc]
        check(rows[i][1:] == ("str.w", stored), hex(pc))
        window = [r[1:] for r in rows[i - 6 : i]]
        check(("mov.w", f"{dest}, #{value}") in window, "job input value")
    return {
        "program": sha(blob),
        "image_offset": hex(start),
        "register": hex(destination),
        "store": hex(site),
        "calls": dict(zip(("Mapper", "LTS", "LAS", "AH"), map(hex, callers))),
        "source_stores": {
            "Mapper": hex(mapper_zero),
            "LTS": hex(lts_zero),
            "AH": hex(ah_one),
        },
    }


def local_las(d):
    ((_, first, blob),) = blms(d)
    # Confirm the three addresses used as the field's source in M3 local RAM.
    for address, expected in [(0x6DC0, [0x3530]), (0x6F0C, []), (0x7098, [0x4492])]:
        writes = [
            pc
            for pc, op, _, _ in terms(blob, first, address - 0x30000000)
            if op.startswith("st")
        ]
        check(writes == expected, "tracked M3 stores")
    _, ref, count = struct.unpack_from("<3Q", d, 0x879ED0)
    size = 0
    for i in range(count):
        data, length = struct.unpack_from("<2Q", d, (ref & 0xFFFFFFFF) + 16 * i)
        if size <= 0x6F0C and 0x6F10 <= size + length:
            check(data == 0, "LAS initial data segment")
            verify(d, {0x2B1D00: "cbz x1, #0x2b1d0c", 0x2B1D10: "bl #0x57c0"})
            return {
                "ram_offset": "0x6f0c",
                "zeroed_range": [hex(size), hex(size + length)],
            }
        size += length
    raise ValueError("LAS field not covered by the load descriptor")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group()
    source.add_argument("--images", type=Path)
    source.add_argument("--apple", action="store_true")
    args = p.parse_args()
    local = validate()[4096:]
    reports = {"local": inspect("local", local)}
    if args.images or args.apple:
        sources = json.loads(
            Path(__file__).with_name("pza_external_sources.json").read_text()
        )
        for name in sorted(SITES.keys() - {"local"}):
            s = sources[name]
            raw = (args.images / name).read_bytes() if args.images else apple_member(s)
            check(sha(raw) == s["raw_sha256"], name)
            d = normalized(raw)
            check(sha(d) == s["sha256"], name)
            reports[name] = inspect(name, d)
    print(
        json.dumps(
            {"jobs": reports, "local_LAS_initial_state": local_las(local)},
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
