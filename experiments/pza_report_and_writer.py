"""Check J604's telemetry and BCAL input, with an optional public DCP comparison."""

import argparse
import json
import struct
from pathlib import Path

from factory_bcal import registry
from lac_read import check, validate
from pza_external import apple_member, normalized, sha
from pza_lec_completion import thumb_sites
from pza_m3 import image
from pza_timing_override import verify

IPAD_SOURCE = {
    "url": (
        "https://updates.cdn-apple.com/2026SummerFCS/"
        "e24d21fc-b70e-4d7b-8d89-1341ef80bd93/"
        "iPad16,10,iPad16,11,iPad16,8,iPad16,9_26.6.2_23G90_Restore.ipsw"
    ),
    "member": "Firmware/dcp/t8132dcp.im4p",
    "compression": 8,
    "range_start": 10523358712,
    "length": 4372750,
    "size": 4377916,
    "crc32": "0x395c6ce2",
    "raw_sha256": "a0ea8b64130a1ea484d73ea458f27b493c63b7fb87f8e81deda92b43c6e9b352",
    "sha256": "5dbe3f67ee80e4e27814a46aa9aba72869ab263d216cf8ff1eef91969126b655",
}


def pinned(dcp, instructions):
    verify(dcp, instructions)
    return {hex(pc): ins for pc, ins in instructions.items()}


def legend(dcp):
    keys = struct.unpack_from("<14Q", dcp, 0x3C2080)
    matches = {}
    board_meter = []
    services = registry("-d", "1", "-r", "-k", "IOReportLegend", "-p", "IOService")
    for service in services:
        for entry in service.get("IOReportLegend", ()):
            if not isinstance(entry, dict):
                continue
            group = entry.get("IOReportGroupName")
            for row in entry.get("IOReportChannels", ()):
                if not row or not isinstance(row[0], int):
                    continue
                key, name = row[0], row[-1]
                if group == "DCP" and key in keys:
                    check(isinstance(name, str), "DCP channel label")
                    matches[key] = name
                if group == "backlight report" and name == "MicroAmps value":
                    board_meter.append(
                        {
                            "id": hex(key),
                            "service_class": service.get("IOObjectClass"),
                            "in_dcp_record": key in keys,
                        }
                    )
    check(len(matches) == len(keys), "match the fourteen DCP channels")
    published = (7, 9, 10, 11, 12)
    return {
        "dcp_channels": [
            {
                "name": matches[key],
                "id": key.to_bytes(8, "big").decode("ascii"),
                "updated_by_this_blm_collector": i in published,
            }
            for i, key in enumerate(keys)
        ],
        "host_microamps": board_meter,
    }


def report_path(firmware, dcp):
    callback = struct.unpack_from("<II", dcp, 0x880DF0)
    check((callback[0], callback[1] & 0xFFFF) == (0x2FD2DC, 0x4577), "report callback")
    return {
        "dcp": pinned(
            dcp,
            {
                0x2CA74C: "mov w2, #1",
                0x2CA750: "bl #0x2cb344",
                0x2CA760: "bl #0x2cb150",
                0x2CE6BC: "cmp w8, #0x19",
                0x2CE6F8: "bl #0x2cb344",
                0x2CB370: "mov w10, #0x36b0",
                0x2CB4D0: "add w9, w9, w10",
                0x2CB4DC: "str wzr, [x11, w9, uxtw]",
                0x2CB5B4: "blraa x12, x16",
                0x2CB5BC: "cbz w8, #0x2cb5d8",
                0x2FD2E4: "str x1, [x8, #0x290]",
                0x2FD2E8: "str x2, [x8, #0x2a0]",
                0x2FD2EC: "str x3, [x8, #0x2a8]",
                0x2FD2F0: "str x4, [x8, #0x2b0]",
                0x2FD2F4: "str x5, [x8, #0x2b8]",
                0x2FD300: "add x1, x9, #0x250",
                0x2FD308: "b #0x29e424",
                0x29E454: "adrp x11, #0x3c2000",
                0x29E458: "add x9, x1, #8",
                0x29E460: "add x11, x11, #0x80",
                0x29E494: "bl #0x27a0f4",
            },
        ),
        "m3": thumb_sites(
            image(firmware),
            {
                0x32A2: "it mi",
                0x32A4: "bl #0x780c",
                0x780C: "movw r3, #0x8578",
                0x7826: "movw r2, #0x36fc",
                0x7834: "movw ip, #0x36f8",
                0x783E: "bne #0x792e",
                0x7880: "movw r4, #0x36b0",
                0x7904: "movw r5, #0x36f4",
                0x7912: "str.w r5, [r0, ip]",
                0x791E: "movs r0, #0x19",
                0x7920: "movs r1, #0xb",
                0x792A: "b.w #0x7010",
            },
        ),
        "report_legend": legend(dcp),
    }


def bcal_input(dcp):
    return pinned(
        dcp,
        {
            0x1B74C8: "ldrb w2, [x9]",
            0x1B759C: "madd w8, w9, w8, w10",
            0x1B75A8: "udiv w9, w9, w8",
            0x1B75AC: "mul w21, w9, w8",
            0x1B75DC: "mov x2, x21",
            0x1B75E8: "bl #0x1c2478",
            0x1C24B0: "ldrh w11, [x9], #2",
            0x1C24BC: "strh w11, [x1, x8, lsl #1]",
            0x1B75F8: "mov x3, xzr",
            0x1B75FC: "mov w4, wzr",
            0x1B7604: "mov w0, #0x2f",
            0x1B7608: "mov w2, #0x120",
            0x1B7610: "blraaz x8",
            0x2D7E64: "strb w8, [x0, #0x19e]",
            0x2CC8B8: "mov w25, #0x8000",
            0x2CC8BC: "mov w26, #0x8800",
            0x2CC8C0: "add x22, x20, #0x79a",
            0x2CC8C4: "movk w25, #0x6b, lsl #16",
            0x2CC8C8: "movk w26, #0x6b, lsl #16",
            0x2CC8E0: "bfxil w23, w9, #0, #0xa",
            0x2CC8E8: "bfi w23, w8, #0x10, #0xa",
            0x2CC8F8: "str w23, [x8, w9, uxtw]",
            0x2CC924: "add x21, x21, #2",
            0x2CC928: "add w25, w25, #4",
            0x2CC92C: "cmp w25, w26",
        },
    )


def ipad(raw):
    check(sha(raw) == IPAD_SOURCE["raw_sha256"], "iPad IM4P member")
    dcp = normalized(raw)
    check(sha(dcp) == IPAD_SOURCE["sha256"], "iPad decoded DCP")
    check(b"DispTarget737\0" in dcp, "iPad DCP target")
    return {
        "board": "J737AP",
        "build": "23G90",
        "source": IPAD_SOURCE,
        "instructions": pinned(
            dcp,
            {
                0x2C7C58: "mov w28, #0x4010",
                0x2C7C5C: "movk w28, #0x6b, lsl #16",
                0x2C7C84: "ldrb w8, [x0, #0x1d0]",
                0x2C7CAC: "mov w11, #0x34",
                0x2C7CB0: "mul w11, w8, w11",
                0x2C7CC0: "add w10, w11, w8, lsl #3",
                0x2C7D0C: "mov w10, #0x3624",
                0x2C7F04: "mov w9, #0x17bc",
                0x2C7F08: "movk w9, #0x11, lsl #16",
                0x2C7F14: "bfi w21, w8, #6, #1",
                0x2C7F28: "str w21, [x9, w8, uxtw]",
                0x2C92B8: "mov w11, #0x8800",
                0x2C92C0: "movk w11, #0x6b, lsl #16",
                0x2C92C4: "add w9, w11, w9, lsl #2",
                0x2C92D4: "str w22, [x11, w9, uxtw]",
            },
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--apple", action="store_true", help="Read the pinned iPad member."
    )
    source.add_argument(
        "--ipad", type=Path, help="Use a local copy of that IM4P member."
    )
    args = parser.parse_args()
    firmware = validate()
    dcp = firmware[4096:]
    result = {
        "build": "26D5036g",
        "report_path": report_path(firmware, dcp),
        "bcal_parser_and_neighbor": bcal_input(dcp),
    }
    if args.apple or args.ipad is not None:
        raw = apple_member(IPAD_SOURCE) if args.apple else args.ipad.read_bytes()
        result["retail_ipad_dcp"] = ipad(raw)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
