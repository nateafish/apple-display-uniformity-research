"""Resolve the J604 interrupts and messages between PZA reload and M3 start."""

import json
import struct

from lac_read import check, validate
from pza_lec_completion import thumb_sites
from pza_m3 import image
from pza_timing_override import verify


def words(blob, offset, count):
    return struct.unpack_from(f"<{count}I", blob, offset)


def methods(dcp):
    slots = {
        0x879EF8 + 0x20: (0x2B2E50, 0xFBA5),
        0x879EF8 + 0x28: (0x2B1ED4, 0x3884),
        0x879EF8 + 0x30: (0x2B1E80, 0xA8F1),
        0x879EF8 + 0x58: (0x2B19F0, 0x66EB),
        0x879EF8 + 0x78: (0x2B198C, 0x5AB8),
        0x879EF8 + 0x80: (0x2B1984, 0xDC2D),
        0x879EF8 + 0xB0: (0x2AC2E8, 0xC203),
        0x879E40 + 0x48: (0x2B257C, 0xC370),
        0x879E40 + 0x58: (0x1FC97C, 0x4F27),
        0x879E40 + 0x60: (0x1FC8E8, 0xB02F),
        0x879E40 + 0x68: (0x2B24D4, 0x3060),
    }
    for address, (target, tag) in slots.items():
        low, high = words(dcp, address, 2)
        check((low, high & 0xFFFF) == (target, tag), f"method {address:#x}")
    return {hex(address): hex(target) for address, (target, _) in slots.items()}


def interrupt_mask(dcp):
    banks = (0x6B7FC8, 0x6B7FE8)
    maps = [words(dcp, address, 8) for address in (0x3E0568, 0x3E0588)]
    check(maps[0] == (1, 1, 2, 2, 4, 4, 8, 8), "first mailbox mask table")
    check(maps[1] == (16, 1, 32, 2, 64, 4, 128, 8), "second mailbox mask table")
    return [
        {
            "read_clear_status": hex(bank),
            "mask": hex(bank + 4),
            "input_bit_to_mask_bit": {
                hex(source): hex(target) for source, target in zip(row[::2], row[1::2])
            },
        }
        for bank, row in zip(banks, maps)
    ]


def main():
    firmware = validate()
    dcp = firmware[4096:]
    m3 = image(firmware)
    m3_io, _, _, _ = words(dcp, 0x39A510, 4)
    m3_data, _ = words(dcp, 0x3999B0, 2)
    check((m3_io, m3_data) == (0x824000, 0x7A4000), "BLM resource bases")
    dcp_sites = {
        0x324F28: "mov w9, #0x7fc8",
        0x324F2C: "movk w9, #0x6b, lsl #16",
        0x324F40: "mov w1, #0x7fc8",
        0x324F48: "orr w2, w9, #0x20",
        0x324F4C: "movk w1, #0x6b, lsl #16",
        0x324F54: "blraa x8, x16",
        0x324FD0: "bl #0x2b2ce8",
        0x325048: "str x0, [x8, #0x58]",
        0x2B2D34: "add x16, x16, #0xe30",
        0x2B2D38: "add x16, x16, #0x10",
        0x2B2E9C: "str d0, [sp, #0x20]",
        0x2B2EA4: "stp wzr, w1, [sp, #0x28]",
        0x2B2EB0: "str w2, [sp, #0x30]",
        0x2B2EBC: "bl #0x2b2024",
        0x2B2144: "ldur d0, [x20, #0x2c]",
        0x2B2150: "str d0, [x19, #0x70]",
        0x2AC2E8: "mov w0, #2",
        0x1FD0E0: "str x20, [x19, #0x60]",
        0x1FD180: "str w0, [x19, #0x78]",
        0x1FD1CC: "str w0, [x19, #0x7c]",
        0x2CB28C: "bl #0x2cb678",
        0x2CB298: "mov w10, #-1",
        0x2CB29C: "ldr w8, [x8, #0x28]",
        0x2CB2A4: "add w1, w8, #0x418",
        0x2CB2B0: "str w10, [x8, w9, uxtw]",
        0x2CB2E8: "bl #0x1fd538",
        0x2CB2F4: "bl #0x1fd664",
        0x1FD5BC: "bl #0x1fd62c",
        0x1FD65C: "strb w8, [x1, #0x41]",
        0x1FD6E8: "bl #0x1fd758",
        0x1FD78C: "orr w1, w8, #8",
        0x1FD7A8: "ldr x8, [x16, #0x58]!",
        0x1FD810: "ldr x8, [x16, #0x68]!",
        0x2B2504: "ldr x8, [x16, #0x48]!",
        0x2B1A04: "ldr w8, [x0, #0x70]",
        0x2B1A58: "add w1, w8, #4",
        0x2B1A60: "str w2, [x9, w8, uxtw]",
        0x2B1A88: "ldr w8, [x21, #0x74]",
        0x2B1AD0: "add w1, w8, #4",
        0x2B1AD8: "str w2, [x9, w8, uxtw]",
        0x1FC92C: "bl #0x1fc6ac",
        0x1FC948: "bl #0x1fc6ac",
        0x1FC6D0: "ldr w19, [x9, w10, uxtw]",
        0x1FC6E4: "str w19, [x9, w10, uxtw]",
        0x1FC958: "and w8, w8, w20",
        0x1FCC24: "tbz w21, #3, #0x1fcc30",
        0x1FCC2C: "bl #0x1fcde0",
        0x1FCE20: "ldrb w8, [x19, #0x41]",
        0x1FCE9C: "ldr x8, [x16, #0x48]!",
        0x2B2694: "add w12, w12, #0x82c",
        0x2B269C: "ldr w23, [x8, w12, uxtw]",
        0x2B278C: "ldr w10, [x8, w10, uxtw #2]",
        0x2CB308: "mov w2, #2",
        0x2CB320: "blraa x8, x16",
        0x2CB328: "strb w19, [x20, #0xc0]",
        0x2B1F08: "mov w23, #0x10",
        0x2B1F18: "movk w22, #0xa, lsl #16",
        0x2B1F88: "add w1, w8, #0x28",
        0x2B1F9C: "add w1, w8, #0x40",
        0x2B1EA0: "tbnz w8, #4, #0x2b1eb8",
        0x2B1EB8: "tbnz w8, #1, #0x2b1ec4",
        0x2CA678: "cmp w8, #0xd",
        0x2CA688: "strb w19, [x8]",
        0x2CA990: "tbnz w8, #0, #0x2ca9f0",
    }
    verify(dcp, dcp_sites)
    message = thumb_sites(
        m3,
        {
            0x948: "bl #0x59d0",
            0x954: "cpsie i",
            0x95A: "bl #0x63ce",
            0x5ABC: "movs r0, #0",
            0x5ABE: "movs r1, #0xd",
            0x5AC0: "movs r2, #0",
            0x5AC2: "bl #0x7010",
            0x5AC8: "str r0, [r4, #0x14]",
            0x5ACE: "pop {r4, r5, r6, r7, pc}",
            0x6452: "blx r0",
            0x701C: "movt r5, #0x1000",
            0x704E: "ldr.w r1, [r5, #0x418]",
            0x7052: "lsr.w r0, r1, r0",
            0x7058: "beq #0x7088",
            0x705A: "bl #0x6afe",
            0x7060: "bmi #0x7088",
            0x7084: "b.w #0x6b54",
            0x708C: "pop {r4, r5, r6, r7, pc}",
            0x6B52: "bx lr",
            0x6B96: "str.w r0, [r1, #0x82c]",
            0x6B9A: "movw r0, #0x4108",
            0x6B9E: "movt r0, #0x5000",
            0x6BA2: "mov.w r1, #0x100",
            0x6BA6: "str r1, [r0]",
            0x6BA8: "pop {r4, r6, r7, pc}",
        },
    )
    result = {
        "build": "26D5036g",
        "resources": methods(dcp),
        "dcp_mailbox_interrupt_banks": interrupt_mask(dcp),
        "m3_event_group_mask": {"dcp": hex(m3_data + 0x418), "m3": "0x10000418"},
        "m3_event_ring": {"dcp": hex(m3_data + 0x82C), "m3": "0x1000082c"},
        "m3_outgoing_doorbell": {"m3": "0x50004108", "write": "0x100"},
        "m3_mode_2_writes": {hex(m3_io + 0x28): "0x10", hex(m3_io + 0x40): "0xa0002"},
        "dcp_sites": {
            hex(address): instruction for address, instruction in dcp_sites.items()
        },
        "m3_sites": message,
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
