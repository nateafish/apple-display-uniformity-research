"""Check the J604 PZA count, the two write paths, and M3 launch ordering."""

import json
from struct import unpack_from

from lac_read import check, validate
from pza_timing_override import verify

SITES = {
    "whole_asset_to_block47": {
        0x3239C0: "str x0, [x19, #0x158]",
        0x3239C4: "adrp x16, #0x332000",
        0x3239C8: "add x16, x16, #0x864",
        0x3239D0: "str x16, [x0]",
        0x3239F8: "str x0, [x19, #0x1c0]",
        0x3239FC: "adrp x16, #0x332000",
        0x323A00: "add x16, x16, #0x680",
        0x323A08: "str x16, [x0]",
        0x1B75CC: "str w8, [sp, #0x10c]",
        0x1B75E8: "bl #0x1c2478",
        0x1B75F8: "mov x3, xzr",
        0x1B75FC: "mov w4, wzr",
        0x1B760C: "str x20, [sp, #0x110]",
        0x1B7610: "blraaz x8",
        0x33272C: "blraa x10, x16",
        0x332888: "mov w5, w4",
        0x332894: "mov x6, x1",
        0x3328D8: "mov w7, w2",
        0x3328EC: "mov x17, #0x650",
        0x332908: "strb w11, [sp, #-0x10]!",
        0x332910: "blraa x10, x16",
        0x2624A0: "ldrb w11, [x29, #0x10]",
        0x262508: "strb w11, [sp, #5]",
        0x262514: "bl #0x1dca04",
        0x1DCB78: "ldrb w9, [x29, #0x15]",
        0x1DCBB8: "ldr x0, [x27, x14]",
        0x1DCBC4: "ldr w1, [x27, x13]",
        0x1DCBD0: "cbnz w9, #0x1dcd20",
        0x1DCD20: "mov x25, x1",
        0x1DCD24: "mov x26, x0",
        0x1DCE00: "mov x7, x3",
        0x2D78B0: "str x7, [sp, #0x38]",
        0x2D7900: "add x1, sp, #8",
        0x2D7960: "ldp x4, x5, [x1, #0x28]",
        0x2D7C7C: "cbz x5, #0x2d7cbc",
        0x2D809C: "cmp w8, w5",
        0x2D80FC: "mov x1, x4",
        0x2D8104: "bl #0x59fc",
    },
    "count_from_factory_record": {
        0x1B74C8: "ldrb w2, [x9]",
        0x1B74CC: "strb w2, [sp, #0xe2]",
        0x1B7504: "cmp w12, #5",
        0x1B7508: "b.hi #0x1b7530",
        0x2D7E60: "ldrb w8, [x1, #0xe2]",
        0x2D7E64: "strb w8, [x0, #0x19e]",
        0x2D7F40: "cmp w10, #6",
        0x2D7F44: "b.hs #0x2d7e80",
        0x2D8118: "str w10, [x9, #0x20]",
        0x2D8120: "strb w10, [x9, #0x1d0]",
    },
    "shared_counts_and_write_paths": {
        0x2C8DC8: "ldrb w8, [x0, #0x1d0]",
        0x2C8DD0: "b.ne #0x2c99b8",
        0x2C92C0: "ldrb w24, [x27, #0x19e]",
        0x2C92F4: "str w2, [x9, w8, uxtw]",
        0x2C969C: "ldrb w9, [x27, #0x1ac]",
        0x2C96A0: "ldrb w10, [x27, #0x1b8]",
        0x2C96AC: "mul w25, w10, w9",
        0x2C96B0: "ldrb w9, [x27, #0x19e]",
        0x2C96BC: "add w28, w25, w9",
        0x2C96E0: "cbz w25, #0x2c97a8",
        0x2C9714: "ldrh w9, [x23, x8, lsl #1]",
        0x2C9738: "ldrh w8, [x23, x8]",
        0x2C9768: "str w21, [x10, w8, uxtw]",
        0x2C9798: "cmp x26, x25",
        0x2C979C: "b.lo #0x2c96f8",
        0x2C9828: "ldrb w8, [x27, #0x19e]",
        0x2C9834: "cbz w8, #0x2c991c",
        0x2C9860: "ldrh w10, [x23, x9, lsl #1]",
        0x2C98B0: "str w22, [x11, w9, uxtw]",
        0x2C98B8: "cbz x0, #0x2c98ec",
        0x2C98E0: "ldrb w9, [x8, #0x19e]",
        0x2C9958: "str w22, [x10, w8, uxtw]",
        0x2CCD38: "ldrb w16, [x20, #0x19e]",
        0x2CCD64: "mul w1, w0, w17",
        0x2CCD7C: "add w1, w16, w1, uxtb",
        0x2CCD8C: "add x14, x20, #0xf9c",
    },
    "reload_and_launch": {
        0x2C81F4: "bl #0x2c8da0",
        0x2CF468: "tbz w8, #1, #0x2cf3c8",
        0x2CF474: "bl #0x2c8da0",
        0x2CF478: "ldr w8, [x19, #0x20]",
        0x2CF47C: "and w8, w8, #0xfffffffd",
        0x2CF480: "str w8, [x19, #0x20]",
        0x2CB28C: "bl #0x2cb678",
        0x2CB2B0: "str w10, [x8, w9, uxtw]",
        0x2CB320: "blraa x8, x16",
        0x2CB324: "mov w22, wzr",
        0x2CB328: "strb w19, [x20, #0xc0]",
        0x2D7C5C: "ldrb w9, [x0, #0xc0]",
        0x2D7C6C: "tbnz w9, #0, #0x2d7f28",
    },
}


def inspect(dcp):
    table = 0x86EDA8 + 47 * 16
    schema_ptr, entries = unpack_from("<QQ", dcp, table)
    schema = unpack_from("<IHH", dcp, schema_ptr & 0xFFFFFFFF)
    check(entries == 1 and schema == (1, 0x110, 0x10C), "block 47 buffer schema")
    callback_slots = (0x8770F0, 0x87F800, 0x89C6C8)
    for slot in callback_slots:
        target, tag = unpack_from("<II", dcp, slot)
        check(target == 0x262464 and tag & 0xFFFF == 0xBE43, f"parser slot {slot:#x}")
    result = {
        "block47_buffer_schema": {
            "table": hex(table),
            "entries": entries,
            "version": schema[0],
            "pointer_field": hex(schema[1]),
            "length_field": hex(schema[2]),
        },
        "parser_callback_slots": [hex(slot) for slot in callback_slots],
    }
    for group, sites in SITES.items():
        verify(dcp, sites)
        result[group] = {hex(pc): instruction for pc, instruction in sites.items()}
    return result


if __name__ == "__main__":
    print(json.dumps({"build": "26D5036g", **inspect(validate()[4096:])}, indent=2))
