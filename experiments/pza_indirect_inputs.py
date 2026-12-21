"""Resolve indexed aliases in three adjacent BLM configuration receivers.

Static check of the staged J604 DCP and matching release kernel. Does not
open a display service or read, export, or change factory calibration data.
"""

import json

from lac_read import check, validate
from pza_inputs import at, registered, segs, string
from pza_switch_paths import op


def verified(d, expected):
    for address, instruction in expected.items():
        check(op(d, address) == instruction, f"review {address:#x}")
    return {hex(address): instruction for address, instruction in expected.items()}


def release_profiles(blocks):
    base = min(seg[0] for seg in segs)
    profiles = {block: [] for block in blocks}
    for i in range(5):
        entry = 0x862E680 + 16 * i
        count = at(entry + 8, "I")[0]
        check(0 < count < 100, "release profile block count")
        ids = at(base + at(entry, "I")[0], f"{count}I")
        label = string(base + at(0x862E648 + 8 * i, "I")[0])
        for block, labels in profiles.items():
            if block in ids:
                labels.append(label)
    return profiles


def report():
    d = validate()[4096:]
    rows = registered(d)
    blocks = {block: rows[block] for block in (47, 54, 55, 57)}
    check(
        [(r["set_handler"], r["fixed_bytes"]) for r in blocks.values()]
        == [("0x2d7c4c", 288), ("0x2d71cc", 68), ("0x2d6860", 76), ("0x2d1470", 2216)],
        "receiver registration",
    )
    pza = verified(
        d,
        {
            0x2D7E64: "strb w8, [x0, #0x19e]",
            0x2C96B0: "ldrb w9, [x27, #0x19e]",
            0x2C96B8: "add x23, x27, #0xf9c",
            0x2C9828: "ldrb w8, [x27, #0x19e]",
            0x2C9834: "cbz w8, #0x2c991c",
            0x2CF468: "tbz w8, #1, #0x2cf3c8",
            0x2CF474: "bl #0x2c8da0",
        },
    )
    block_57 = verified(
        d,
        {
            0x2D14A4: "add x0, x19, #0x79a",
            0x2D14A8: "mov w2, #0x800",
            0x2D14AC: "str w8, [x19, #0x6f8]",
            0x2D1500: "add x1, x1, #0xa6",
            0x2D1510: "bl #0x59fc",
            0x2D151C: "strb w8, [x19, #0xf9a]",
        },
    )
    block_55 = verified(
        d,
        {
            0x2D68D4: "cmp w21, #2",
            0x2D68D8: "b.hi #0x2d69f4",
            0x2D68E8: "and x10, x21, #3",
            0x2D68F0: "lsl x11, x10, #3",
            0x2D68F4: "add x9, x19, #0x348",
            0x2D68F8: "bfi x11, x21, #6, #2",
            0x2D68FC: "add x21, x9, x11",
            0x2D6948: "add x12, x19, #0x420",
            0x2D6954: "add x20, x12, x10, lsl #5",
            0x2D695C: "mov x0, x20",
            0x2D6964: "bl #0x2d6a7c",
            0x2D6A8C: "mov x19, x0",
            0x2D6AA0: "add x8, x20, x20, lsl #4",
            0x2D6AA4: "lsl x8, x8, #2",
            0x2D6AB0: "bl #0x2ae54",
            0x2D6AC0: "stp x0, x20, [x19, #0x10]",
        },
    )
    block_54 = verified(
        d,
        {
            0x2D7248: "cmp w24, #2",
            0x2D724C: "b.hi #0x2d72ac",
            0x2D72CC: "and x9, x24, #3",
            0x2D72D0: "add x8, x19, #0x420",
            0x2D72D4: "add x27, x8, x9, lsl #5",
            0x2D72E0: "cmp x8, x10",
            0x2D72E4: "b.hs #0x2d739c",
            0x2D72E8: "lsl x10, x9, #3",
            0x2D72EC: "orr x9, x10, x9, lsl #6",
            0x2D72F0: "add x10, x19, #0x348",
            0x2D72F4: "add x25, x10, x9",
            0x2D7300: "ldr x9, [x27, #0x10]",
            0x2D7308: "add x8, x8, x8, lsl #4",
            0x2D730C: "add x24, x9, x8, lsl #2",
            0x2D73A0: "strb w13, [x25, #0x46]",
            0x2D73AC: "strb w9, [x25, #0x46]",
            0x2D73B8: "mov w9, #0xc4",
            0x2D73C0: "orr w8, w8, w9",
            0x2D73C4: "str w8, [x19, #0x20]",
        },
    )
    profiles = release_profiles(blocks)
    check(
        profiles
        == {
            47: ["iomfb_fdr_loader"],
            54: ["iomfb_fdr_loader"],
            55: ["iomfb_fdr_loader"],
            57: [],
        },
        "review staged release profiles",
    )
    return {
        "registrations": blocks,
        "staged_release_set_profiles": profiles,
        "pza": {"points_per_zone": "0x19e", "first_sample": "0xf9c", "sites": pza},
        "57": {
            "copy_bounds_half_open": ["0x79a", hex(0x79A + 0x800)],
            "ready_byte": "0xf9a",
            "sites": block_57,
        },
        "54_and_55": {
            "indexes": [0, 1, 2],
            "descriptor_starts": [hex(0x348 + 72 * i) for i in range(3)],
            "allocation_slot_starts": [hex(0x420 + 32 * i) for i in range(3)],
            "heap_row_bytes": 68,
            "54_pending_or": "0xc4",
            "54_changes_pza_pending_bit": bool(0xC4 & (1 << 1)),
            "54_sites": block_54,
            "55_sites": block_55,
        },
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
