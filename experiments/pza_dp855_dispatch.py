"""Compare the DP855 short-command decoder with the J604-family BLM frame.

Inputs are Apple-published package members. No display, device-register or
firmware execution calls. DP855 offsets are relative to the app vector table.
"""

import argparse
import json
import plistlib
import struct
from pathlib import Path

from lac_read import check
from pza_external import apple_member, normalized, sha
from pza_hw_control import instructions, sites
from pza_m3 import image
from pza_switch_paths import u32

X3090 = "MacBoo-26C62-X3090.bin"
X3091 = "MacBoo-26C62-X3091.bin"
DCP = "MacBoo-26C62-t8132dcp.im4p"
X3091_SOURCE = {
    "url": (
        "https://updates.cdn-apple.com/2026FallFCS/"
        "4686dae0-e307-41d0-91de-505318423d84/UniversalMac_27.3_26C62_Restore.ipsw"
    ),
    "member": "Firmware/DP855/X3091/X3091.bin",
    "range_start": 24283695555,
    "length": 174752,
    "size": 1417226,
    "compression": 8,
    "crc32": "0x711b645",
    "raw_sha256": "8f24ac170c0356740c79234454775546fc04b181baf176decb67931e5031dfcb",
}


def app(raw):
    payload = plistlib.loads(raw)["1"]["firmware"]["Payload"]
    length = int.from_bytes(payload[:4], "big")
    program = payload[0x1000 : 0x1000 + length]
    check(
        struct.unpack_from("<II", program) == (0x42440, 0x6195)
        and instructions(program, 0x194, 0x19C)[0x19A] == "bx r0",
        "app loaded at 0x6000",
    )
    return program


def decoder(program, shift):
    # The receive IRQ is identical across the samples. The later functions
    # relocate by 0x38 in X3091. Pair the caller with the command table.
    dispatch = 0x5310 - shift
    respond = 0x5974 - shift
    table = u32(program, 0x53A8 - shift) - 0x6000
    entries = {
        key: target - 0x6001
        for key, _, _, target in struct.iter_unpack(
            "<BBHI", program[table : table + 31 * 8]
        )
    }
    check(len(entries) == 31, "command count")
    check(entries[6] == entries[7] == 0x53B4 - shift, "bulk-read command cases")
    check(entries[0x10] == 0x5B3A - shift, "register-read command case")

    rx_start, rx_end = 0x2450, 0x25DC
    rx = instructions(program, rx_start, rx_end)
    expected = {
        0x245E: "strb r2, [r1, r0]",
        0x2464: "cmp r0, #0x80",
        0x2466: "bne #0x254e",
        0x25D6: "strb r0, [r2, r1]",
    }
    check(
        u32(program, 0x2680) == u32(program, 0x14D0) == 0x40798
        and sum(text.startswith("strb ") for text in rx.values()) == 22,
        "receive object length",
    )
    receive = sites(rx, expected)
    receive.update(
        sites(
            instructions(program, 0x25F0, 0x2604),
            {
                0x25F4: "cmp r0, #0x88",
                0x25FC: "orr r0, r0, #8",
            },
        )
    )
    calls = sites(
        instructions(program, 0x149E, 0x14AE),
        {
            0x14A0: f"bl #{dispatch:#x}",
            0x14AA: f"bl #{respond:#x}",
        },
    )
    select = sites(
        instructions(program, dispatch, 0x53A8 - shift),
        {
            0x5332 - shift: "ldrb.w r0, [r0, r5, lsl #3]",
            0x5336 - shift: "ldrb r1, [r4, #5]",
            0x5362 - shift: "cmp r5, #0x1f",
            0x5392 - shift: "blx r1",
        },
    )
    response = sites(
        instructions(program, respond, 0x59AC - shift),
        {
            0x597C - shift: "adds r5, r7, #6",
            0x5980 - shift: "ldr r0, [r5]",
            0x5986 - shift: "ldr r0, [r5, #4]",
            0x598C - shift: "ldr r0, [r5, #8]",
            0x5992 - shift: "ldr r0, [r5, #0xc]",
            0x5996 - shift: "ldrb r2, [r7, #0x16]",
        },
    )
    bulk = sites(
        instructions(program, entries[6], 0x5474 - shift),
        {
            0x53EE - shift: "cmp.w r5, #0x1000",
            0x5400 - shift: "mov.w r0, #0x3000",
            0x5406 - shift: "mov.w r0, #0x2000",
            0x5412 - shift: "movs r1, #0x10",
            0x5416 - shift: "bl #0x574",
            0x5426 - shift: f"bl #{0x5934 - shift:#x}",
        },
    )
    bulk.update(
        sites(
            instructions(program, 0x574, 0x594),
            {
                0x58A: "movs r0, #0xb",
                0x58E: "bl #0x5fc",
            },
        )
    )
    bulk.update(
        sites(
            instructions(program, 0x5934 - shift, 0x5964 - shift),
            {
                0x593C - shift: "ldr r0, [r5]",
                0x5942 - shift: "ldr r0, [r5, #4]",
                0x5948 - shift: "ldr r0, [r5, #8]",
                0x594E - shift: "ldr r0, [r5, #0xc]",
                0x5958 - shift: f"bl #{0x60EC - shift:#x}",
            },
        )
    )
    check(
        program[0x5964 - shift : 0x5974 - shift]
        == program[0x59AC - shift : 0x59BC - shift],
        "both return data through the same four hardware words",
    )
    direct = sites(
        instructions(program, entries[0x10], 0x5B84 - shift),
        {
            0x5B4A - shift: "ldrb.w r8, [r4, #3]",
            0x5B4E - shift: "ldrb.w sb, [r4, #2]",
            0x5B54 - shift: "cmp r5, #0x10",
            0x5B6C - shift: "uxtb r1, r0",
            0x5B70 - shift: f"bl #{0x60DC - shift:#x}",
        },
    )
    direct.update(
        sites(
            instructions(program, 0x60DC - shift, 0x60E8 - shift),
            {
                0x60E0 - shift: "add.w r3, r3, r2, lsl #8",
                0x60E4 - shift: "ldrb r0, [r3, r1]",
            },
        )
    )
    check(u32(program, 0x60E8 - shift) == 0x40100000, "local register bank")
    return {
        "app_sha256": sha(program),
        "request_bytes": 22,
        "data_bytes_per_response": 16,
        "dispatcher_rows": len(entries),
        "register_read_range": ["0x40100000", "0x4010ffff"],
        "receive": receive,
        "dispatch_call_and_response": calls,
        "select": select,
        "response": response,
        "bulk_storage_read": bulk,
        "byte_register_read": direct,
    }


def blm_header(full):
    program = image(full)
    digest = sha(program)
    check(
        digest == "71046c74ba613a15861abedee5ae271c81df0efdcb46375d18b9ba5dd9c84697",
        "J604 BLM program",
    )
    code = instructions(program, 0x21F0, 0x22CC)
    header = sites(
        code,
        {
            0x21F0: "movs r0, #0x34",
            0x21F2: "movs r1, #8",
            0x21FA: "moveq r0, #0xb4",
            0x21FC: "and.w r1, r1, r0, lsr #4",
            0x2200: "add r1, r0",
            0x2206: "eor r6, r1, #8",
            0x220E: "orr.w r0, r6, r0, lsl #14",
            0x2252: "orr.w r0, r6, r0, lsl #16",
            0x2284: "and r3, r3, #0xff000000",
            0x228A: "str r0, [r1, r2]",
            0x22C8: "bl #0x155e",
        },
    )
    values = [(value + (8 & (value >> 4))) ^ 8 for value in (0x34, 0xB4)]
    return {
        "program_sha256": digest,
        "low_header_byte": list(map(hex, values)),
        "header_instructions": header,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--images", type=Path, help="directory containing pinned members"
    )
    source.add_argument("--apple", action="store_true", help="fetch pinned ZIP members")
    args = parser.parse_args()
    sources = json.loads(
        Path(__file__).with_name("pza_external_sources.json").read_text()
    )
    sources[X3091] = {**X3091_SOURCE, "sha256": X3091_SOURCE["raw_sha256"]}
    members = {}
    for name in (X3090, X3091, DCP):
        spec = sources[name]
        raw = (args.images / name).read_bytes() if args.images else apple_member(spec)
        if sha(raw) != spec["sha256"]:
            check(sha(raw) == spec["raw_sha256"], "raw " + name)
            raw = normalized(raw)
        check(sha(raw) == spec["sha256"], name)
        members[name] = raw
    x3090, x3091 = app(members[X3090]), app(members[X3091])
    check(x3090[0x23F4:0x25E4] == x3091[0x23F4:0x25E4], "receiver comparator")
    print(
        json.dumps(
            {
                "X3090": decoder(x3090, 0),
                "X3091": decoder(x3091, 0x38),
                "T8132_BLM": blm_header(members[DCP]),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
