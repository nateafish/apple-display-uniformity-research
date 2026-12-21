"""Check J604 startup RTP selectors against the normal runtime-property registry.

Run from the repository root with the pinned iBoot and DCP payloads in Preboot.
The probe reads staged files and disassembles instructions. It does not read or
set boot variables, call display methods, or execute the payloads.
"""

import argparse
import json
import re
import struct

from blm_zone_status import staged_kernel
from pza_boot_resource import payloads
from pza_switch_paths import op

LOOP_START = 0x281B08
LOOP_RESUME = 0x281C48
RTP_NAMES = 0x870510
BRANCH_TABLE = 0x282C34
BRANCH_BASE = 0x281BCC
DIRECT_NAMES = 0x870FB0
IOMFB_PREFIX = "iomfb_RuntimeProperty_"

# Existing calibrations and whole-block options with names that could suggest
# a PZA control. Include unrelated positive controls in the table check.
RELATED = {
    29,
    36,
    43,
    81,
    119,
    162,
    173,
    174,
    175,
    176,
    196,
    198,
    199,
    200,
    201,
    202,
    204,
    206,
    207,
    245,
    246,
    247,
    301,
    315,
}
TARGET_NAMES = re.compile(
    r"bcal|pza|s3[\W_]*s6|spatial.?current|current.?offset|zone.?adjust|zone.?offset",
    re.IGNORECASE,
)


def check(value, description):
    if not value:
        raise ValueError(description)


def cstring(data, offset):
    stop = data.index(b"\0", offset, offset + 144)
    return data[offset:stop].decode("ascii")


def word(data, offset, kind="I"):
    return struct.unpack_from("<" + kind, data, offset)[0]


def require(data, entries):
    for address, instruction in entries.items():
        check(op(data, address) == instruction, f"instruction at {address:#x}")


def name_rows(data):
    require(
        data,
        {
            LOOP_START: "sub w8, w20, #0x144",
            0x281B10: "cmp w8, #0xb",
            0x281B14: "b.hi #0x281b5c",
            0x281B1C: "bl #0x1ef724",
            0x281B28: "bl #0x1ef5a4",
            0x281B5C: "sub w8, w20, #0x13f",
            0x281B64: "cmp w9, #2",
            0x281B70: "ldr x23, [x26, x8, lsl #3]",
            0x281BA8: "cmp w8, #0x143",
            BRANCH_BASE - 4: "ldrsw x16, [x17, x16, lsl #2]",
            BRANCH_BASE: "adr x17, #0x281bcc",
            0x281CC0: "cmp w20, #0x150",
        },
    )
    check(
        cstring(data, 0x82ADE7).endswith("::parse_RTP_boot_args()"), "parser identity"
    )
    result = []
    for number in range(324):
        property_name = cstring(data, word(data, RTP_NAMES + number * 8))
        if 319 <= number <= 321:
            key_address = word(data, DIRECT_NAMES + (number - 319) * 8)
        else:
            entry = BRANCH_BASE + word(data, BRANCH_TABLE + 4 * number, "i")
            if entry == LOOP_RESUME:
                key_address = 0x82B7F9  # x27 copied to x23 before the switch
            else:
                page = re.fullmatch(r"adrp x23, #(0x[\da-f]+)", op(data, entry))
                offset = re.fullmatch(
                    r"add x23, x23, #(0x[\da-f]+|0)", op(data, entry + 4)
                )
                check(page and offset, f"boot name for property {number}")
                check(
                    op(data, entry + 8) == "b #0x281c48", f"boot name branch {number}"
                )
                key_address = int(page[1], 16) + int(offset[1], 0)
        boot_name = cstring(data, key_address)
        prefix = (
            "iomfb_GamutConversionLocation_" if 319 <= number <= 321 else IOMFB_PREFIX
        )
        check(boot_name.startswith(prefix), f"boot name namespace {number}")
        result.append(
            {
                "id": number,
                "property": property_name,
                "boot_name_suffix": boot_name[len(prefix) :],
            }
        )
    check(len({r["boot_name_suffix"] for r in result}) == 324, "boot name duplicates")
    check(result[173]["property"] == "BypassPCC2DLed", "LED positive control")
    check(result[202]["property"] == "enableBLMSloper", "Sloper positive control")
    check(result[206]["property"] == "DisableBConBoot", "BCon positive control")
    check(result[301]["property"] == "ADCLLoadAll", "ADCL positive control")
    return result


def parser_flow(data):
    instructions = {
        0x281A3C: "bl #0x283144",
        0x281A74: "cbz w21, #0x281ab8",
        0x283918: "blraa x8, x16",
        0x283940: "blraa x8, x16",
        LOOP_RESUME: "bl #0x33b420",
        0x281C4C: "cbz w0, #0x281cbc",
        0x281C58: "mov w2, #4",
        0x281C5C: "bl #0x19fc0",
        0x281C7C: "mov x17, #0x6b8",
        0x281C94: "blraa x8, x16",
        0x289A9C: "ldr x8, [x0, #0x6560]",
        0x289ABC: "bl #0x1dd918",
        0x1DD95C: "ldrh w8, [x19, #0x18]",
        0x1DD960: "cmp w1, w8",
        0x1DD968: "ldr x19, [x19, #0x38]",
        0x1A3A0: "add x1, x1, #0x6e0",
        0x1A3AC: "ldr w2, [x1], #4",
        0x1A3B4: "bl #0x59fc",
    }
    require(data, instructions)
    check(word(data, 0x8A21E0 + 0x6B8) == 0x289A80, "main pipeline applyProperty slot")
    check(data[0x9FF6DC:0x9FF6E0] == b"grAb", "RTKit patchbay bArg tag")
    size = word(data, 0x9FF6E0)
    check(size == 1024, "boot argument slot size")
    return {
        "instructions": {
            hex(address): instruction for address, instruction in instructions.items()
        },
        "display_runtime_apply_slot": "0x6b8",
        "display_runtime_apply_function": "0x289a80",
        "arg_source_uses_rtkit_patchbay": "bArg",
        "arg_slot_bytes": size,
        "arg_slot_nonzero_bytes_in_staged_image": sum(
            bool(byte) for byte in data[0x9FF6E4 : 0x9FF6E4 + size]
        ),
    }


def upstream_switches(dcp, iboot):
    # These calls enter the argument parser directly, independently of the late
    # property loop. Anchor each literal load and the first resulting state change.
    origins = {
        0x2C6920: (0x2C6914, "iomfb_blm_enable"),
        0x2C8CB4: (0x2C8CA8, "iomfb_blm_row_x_talk_enable"),
        0x2C8CDC: (0x2C8CD0, "iomfb_blm_single_phase_mode_disable"),
        0x2CB994: (0x2CB988, "iomfb_blm_single_phase_mode_disable"),
        0x2CD850: (0x2CD844, "iomfb_blm_row_x_talk_config"),
        0x2CE340: (0x2CE334, "iomfb_blm_row_x_talk_enable"),
        0x2CF9F8: (0x2CF9EC, "iomfb_blm_mode"),
        0x30CB1C: (0x30CB10, "iomfb_no_m3_offset"),
    }
    for call, (name_address_add, name) in origins.items():
        high = op(dcp, name_address_add - 4)
        low = op(dcp, name_address_add)
        check(high.startswith("adrp x0, #") and low.startswith("add x0, x0, #"), name)
        address = int(high.split("#")[1], 0) + int(low.split("#")[1], 0)
        check(cstring(dcp, address) == name and op(dcp, call) == "bl #0x19fc0", name)
    effects = {
        0x2C6944: "strb w8, [x19, #0x70]",
        0x2C8264: "mov w28, #0x4010",
        0x2C8268: "movk w28, #0x6b, lsl #16",
        0x2C8C94: "ldr w20, [x9, w8, uxtw]",
        0x2C8D00: "and w9, w20, #0xff9fffff",
        0x2C8D08: "orr w9, w9, w8, lsl #21",
        0x2C8D0C: "orr w2, w9, w8, lsl #22",
        0x2C8D1C: "str w2, [x8, w9, uxtw]",
        0x2CDDE0: "ubfx w9, w22, #1, #4",
        0x2CDDEC: "eor w2, w9, w10",
        0x2CDDF8: "mov w11, #0x63c0",
        0x2CDE10: "str w2, [x9, w10, uxtw]",
        0x2CE34C: "mov w8, #0x100000",
        0x2CE36C: "add w9, w9, #0xc34",
        0x2CE37C: "and w10, w10, #0xffefffff",
        0x2CE38C: "str w2, [x11, w8, uxtw]",
        0x2CFA14: "strb w8, [x21]",
        0x2CFA54: "mov w1, #0xc4",
        0x2CFA58: "bl #0x21dbfc",
    }
    require(dcp, effects)
    check(
        cstring(dcp, 0x837CE6) == "IOMFB: skipping M3 TimeBase offset detection\n",
        "M3 offset diagnostics",
    )
    require(
        iboot,
        {
            0x3384C: "add x0, x0, #0x5c",
            0x33860: "bl #0x119bf0",
            0x38CCC: "bl #0x3383c",
            0x38CD0: "cbz w0, #0x38d80",
        },
    )
    check(cstring(iboot, 0x27A05C) == "dcp-auto-boot", "iBoot auto-start switch")
    caller_count = sum(
        (value & 0x7C000000) == 0x14000000
        and (value & 0x03FFFFFF) == ((0x19FC0 // 4 - word_index) & 0x03FFFFFF)
        for word_index, (value,) in enumerate(struct.iter_unpack("<I", dcp[:0x38C9FC]))
    )
    return {
        "direct_boot_arg_parser_branch_count": caller_count,
        "blm_arg_calls": {hex(call): name for call, (_, name) in origins.items()},
        "anchored_instructions": {
            hex(address): value for address, value in effects.items()
        },
        "iboot_auto_start_gate": ["0x3384c", "0x33860", "0x38ccc", "0x38cd0"],
    }


def main():
    options = argparse.ArgumentParser()
    options.add_argument(
        "--host", action="store_true", help="read matching staged restore kernel"
    )
    args = options.parse_args()
    iboot, dcp = payloads()
    rows = name_rows(dcp)
    flow = parser_flow(dcp)
    tokens = (b"bArg", b"grAb", b"iomfb_RuntimeProperty_", b"dcp-auto-boot")
    images = {"iBoot": iboot}
    if args.host:
        images["restore_kernel"] = staged_kernel()
    print(
        json.dumps(
            {
                "flow": flow,
                "standalone": upstream_switches(dcp, iboot),
                "normal_property_names_examined": len(rows),
                "separate_idle_detector_ids": list(range(324, 336)),
                "target_name_matches": [
                    row for row in rows if TARGET_NAMES.search(str(row))
                ],
                "existing_controls": [row for row in rows if row["id"] in RELATED],
                "exact_literal_counts": {
                    name: {key.decode(): data.count(key) for key in tokens}
                    for name, data in images.items()
                },
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
