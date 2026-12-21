"""Trace pinned J604 BLM power calls to their actual register destinations.

Static disassembly and descriptor reads only. No emulator or display requests.
"""

import json
import struct

from lac_read import check, validate
from pza_controls import controls
from pza_m3 import image
from pza_switch_paths import TH, sites


def verified(d, expected):
    observed = sites(d, expected)
    for address, instruction in expected.items():
        check(observed[hex(address)] == instruction, f"review {address:#x}")
    return observed


def mcu(d):
    table = 0x879EF8
    slots = (0x20, 0x28, 0x30, 0x40, 0xB8)
    targets = [struct.unpack_from("<I", d, table + slot)[0] for slot in slots]
    check(
        targets == [0x2B2E50, 0x2B1ED4, 0x2B1E80, 0x2B1BD0, 0x2B1838],
        "BLM M3 resource methods",
    )
    base, version, imem, _ = struct.unpack_from("<4I", d, 0x39A510)
    shared, _ = struct.unpack_from("<2I", d, 0x3999B0)
    check(
        (base, version, imem, shared) == (0x824000, 0x102, 0x724000, 0x7A4000),
        "BLM M3 descriptor",
    )
    configuration = 0x879EB8
    ranges = []
    for i, address in enumerate((imem, shared)):
        size, terms, count = struct.unpack_from("<3Q", d, configuration + 24 * i)
        start = terms & 0xFFFFFFFF
        check(0 < count <= 8, "BLM load segment count")
        check(
            size
            == sum(
                struct.unpack_from("<Q", d, start + 16 * j + 8)[0] for j in range(count)
            ),
            "BLM load segment size",
        )
        ranges.append((address, address + ((size + 3) & ~3)))
    check(ranges == [(0x724000, 0x72C550), (0x7A4000, 0x7AD088)], "BLM load range")
    arm_control = [base + offset for offset in (0x28, 0x40)]
    status_words = [
        base + struct.unpack_from("<I", d, table_address + 8 * i)[0]
        for table_address in (0x3E0478, 0x3E04F0)
        for i in range(15)
    ]
    watched = (
        (0x6B4010, 0x6B4014),
        (0x6B42C4, 0x6B42C8),
        (0x6B8800, 0x6BE680),
        (0x6C0B40, 0x6D4640),
    )
    for low, high in watched:
        check(all(end <= low or high <= start for start, end in ranges), "load overlap")
        check(
            all(not low <= p < high for p in arm_control + status_words),
            "control overlap",
        )
    instructions = verified(
        d,
        {
            0x31FD6C: "add x16, x16, #0xee8",
            0x324F78: "str x22, [x8, #0x68]",
            0x2B2E74: "ldr q0, [x8, #0x510]",
            0x2B2E84: "ldr d0, [x9, #0x9b0]",
            0x2B2EBC: "bl #0x2b2024",
            0x2B2024: "pacibsp",
            0x2B2060: "stur q0, [x0, #0x18]",
            0x2CB190: "ldr x0, [x20, #0x68]",
            0x2CB1A0: "mov w2, #1",
            0x2CB1B0: "ldr x8, [x16, #0x28]!",
            0x2CB1C4: "mov w2, wzr",
            0x2CB1D8: "ldr x8, [x16, #0x40]!",
            0x2CB28C: "bl #0x2cb678",
            0x2CB308: "mov w2, #2",
            0x2CB318: "ldr x8, [x16, #0x28]!",
            0x2CB328: "strb w19, [x20, #0xc0]",
            0x2B1F88: "add w1, w8, #0x28",
            0x2B1F9C: "add w1, w8, #0x40",
            0x2B188C: "ldr w9, [x24, x27]",
            0x2B1918: "ldr w11, [x25, x27]",
            0x2B1958: "subs x26, x26, #1",
            0x2B1C24: "ldr w9, [x10, w8, uxtw]",
            0x2B1C28: "ldr w8, [x19, #0x1c]",
            0x2B1C34: "ldr w9, [x19, #0x20]",
            0x2B1C38: "ldr w10, [x19, #0x28]",
            0x2B1D60: "bl #0x1a3ca8",
            0x1A3D0C: "str w10, [x22], #4",
        },
    )
    return {
        "resource_table": hex(table),
        "slots": {hex(slot): hex(target) for slot, target in zip(slots, targets)},
        "load_ranges_right_open": [[hex(a), hex(b)] for a, b in ranges],
        "mcu_version_register_and_expected_value": [hex(base), hex(version)],
        "control_words": list(map(hex, arm_control)),
        "status_writes": list(map(hex, status_words)),
        "sites": instructions,
    }


def start(d, blm):
    prop = controls(d)[207]
    check(prop["name"] == "BLMPowergateEnable", "power gate property")
    check(
        struct.unpack_from("<I", d, 0x87B408 + 0x110)[0] == 0x2CA5F0,
        "BLM message recipient",
    )
    dcp = verified(
        d,
        {
            0x2CA834: "mov w10, #0x1000",
            0x2CA838: "add w8, w8, #0x6b4, lsl #12",
            0x2CA83C: "add w1, w8, #0x30",
            0x2CA848: "str w10, [x8, w9, uxtw]",
            0x2CA884: "bl #0x2cb150",
            0x2CBA28: "mov w1, #0xcf",
            0x2CBA34: "mov w8, #0x200000",
            0x2CBBF8: "add w1, w10, #0xc34",
            0x2CBC00: "str w23, [x9, w10, uxtw]",
            0x2CA800: "strb wzr, [x23]",
            0x2CA600: "ldr w8, [x1, #8]",
            0x2CA608: "cbz w8, #0x2ca670",
            0x2CA670: "ldr w8, [x1, #0xc]",
            0x2CA678: "cmp w8, #0xd",
            0x2CA684: "add x8, x8, #0xe80",
            0x2CA688: "strb w19, [x8]",
            0x2CA98C: "ldrb w8, [x23]",
            0x2CA990: "tbnz w8, #0, #0x2ca9f0",
        },
    )
    thumb = {
        0x938: "movw r4, #0x4030",
        0x940: "movt r4, #0x406b",
        0x948: "bl #0x59d0",
        0x970: "ldr.w r0, [r5, #0xc34]",
        0x974: "lsls r0, r0, #0xa",
        0x97A: "bic r0, r0, #0x1000",
        0x97E: "str r0, [r4]",
        0x980: "wfi",
        0x982: "ldr.w r0, [r5, #0xc34]",
        0x98C: "orr r0, r0, #0x1000",
        0x990: "str r0, [r4]",
        0x5ABC: "movs r0, #0",
        0x5ABE: "movs r1, #0xd",
        0x5AC0: "movs r2, #0",
        0x5AC2: "bl #0x7010",
    }
    for address, instruction in thumb.items():
        actual = " ".join(
            next(TH.disasm_lite(blm[address : address + 4], address))[2:]
        ).strip()
        check(actual == instruction, f"review Thumb {address:#x}")
    return {"DCP_sites": dcp, "M3_sites": {hex(a): asm for a, asm in thumb.items()}}


def tails(d):
    return verified(
        d,
        {
            0x2C81F4: "bl #0x2c8da0",
            0x2C8210: "b #0x2c99e0",
            0x2C9CAC: "movk w1, #0x6e, lsl #16",
            0x2C9CB4: "bl #0x1a3a7c",
            0x2CF474: "bl #0x2c8da0",
            0x2CF494: "bl #0x2cf4b0",
            0x2CF3DC: "bl #0x2c99e0",
            0x2D834C: "mov w9, #0x16ac",
            0x2D8384: "bl #0x1a3a7c",
            0x2D8398: "mov w10, #0x1044",
            0x2D83B4: "bl #0x1a3a7c",
            0x2D83E0: "add w1, w8, #0xc34",
            0x2D8400: "bl #0x1a3a7c",
            0x2D8424: "bl #0x2cf4b0",
        },
    )


def main():
    packed = validate()
    d = packed[4096:]
    print(
        json.dumps(
            {
                "mcu": mcu(d),
                "startup": start(d, image(packed)),
                "configuration_tails": tails(d),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
