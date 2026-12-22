"""Read the installed DCP and check the J604 pre-LEC configuration paths."""

import json

from lac_read import check, validate
from pza_lec_completion import thumb_sites
from pza_m3 import image
from pza_timing_override import verify, word

MAILBOX_SLOTS = {
    0x879E98: (0x1FC97C, 0x4F27),
    0x879EA8: (0x2B24D4, 0x3060),
    0x871020: (0x1F9224, 0xB33B),
    0x871028: (0x1F91DC, 0x95EB),
}
DCP = {
    0x1A3CE8: "bl #0x1a3d2c",
    0x1A3D04: "ldr w10, [x21, x9, lsl #2]",
    0x1A3D0C: "str w10, [x22], #4",
    0x1A3D7C: "ldr w2, [x21, x25, lsl #2]",
    0x1A3D98: "blraa x8, x16",
    0x1A3D9C: "add w8, w25, w19",
    0x1F9224: "pacibsp",
    0x1F9248: "strb w11, [x9]",
    0x1F9260: "bl #0x2d668",
    0x1F9268: "cbz x8, #0x1f92a0",
    0x1F9284: "ldr w1, [x9, x8, lsl #2]",
    0x1F9290: "mov w2, #1",
    0x1F929C: "braaz x3",
    0x1F95D8: "pacibsp",
    0x1F9630: "add x16, x16, #0xfc8",
    0x1F9634: "add x16, x16, #0x10",
    0x1F9648: "str x16, [x0]",
    0x1FC9BC: "bl #0x1f95d8",
    0x1FC9C8: "str x0, [x19, #0x50]",
    0x1FD800: "mov w1, #1",
    0x1FD810: "ldr x8, [x16, #0x68]!",
    0x1FD818: "blraa x8, x16",
    0x1FD81C: "b #0x1fdd04",
    0x2B24E8: "ldr x0, [x0, #0x50]",
    0x2B2504: "ldr x8, [x16, #0x48]!",
    0x2B2508: "movk x16, #0xb33b, lsl #48",
    0x2B2520: "ldr x0, [x20, #0xb8]",
    0x2B253C: "ldr x1, [x16, #0x48]!",
    0x2B2DE0: "mov w4, #0xd",
    0x2B2DE8: "bl #0x1f95d8",
    0x2B2DF4: "str x0, [x19, #0xb8]",
    0x2C8E34: "ldr w2, [x27, #0xcc]",
    0x2C8E3C: "add w1, w10, #0xc58",
    0x2C8E44: "str w2, [x8, w10, uxtw]",
    0x2C98B0: "str w22, [x11, w9, uxtw]",
    0x2C98B4: "ldr x0, [x20, #0x18]",
    0x2CB28C: "bl #0x2cb678",
    0x2CB2F4: "bl #0x1fd664",
    0x2CB320: "blraa x8, x16",
    0x2CB6BC: "ldrb w8, [x0, #0x1d0]",
    0x2CB6C8: "ldp w23, w24, [x20, #0xc8]",
    0x2CB794: "add w1, w10, #0xc58",
    0x2CB79C: "str w24, [x9, w10, uxtw]",
    0x2CB960: "orr w8, w22, #0x40000",
    0x2CBBF8: "add w1, w10, #0xc34",
    0x2CBC00: "str w23, [x9, w10, uxtw]",
    0x2D7D14: "ldr w9, [x1, #0x10]",
    0x2D7D18: "and w11, w9, #0xffffff",
    0x2D7D1C: "str w11, [x0, #0xcc]",
}
M3 = {
    0xAD2: "ldr.w r3, [r3, #0xa0]",
    0xAD6: "movw r5, #0x41bc",
    0xADE: "movt r5, #0x406b",
    0xAEA: "add.w r5, r5, r1, lsl #1",
    0xAEE: "bic r3, r3, #0x80000000",
    0xAFA: "str.w r3, [r5, #0xe8]",
    0xE3A: "str.w r1, [r8, #0x58]",
    0x2124: "ldr.w r5, [r4, #0x1f8]",
    0x212C: "str.w r5, [r0, #0xa0]",
    0x217C: "bl #0xa6a",
    0x219A: "bl #0xb36",
    0x2350: "ldr.w r1, [r2, #0xc58]",
    0x238C: "ldr.w r1, [r2, #0xc58]",
    0x23FC: "blo #0x241a",
    0x2406: "bl #0x7522",
    0x241A: "mov.w r1, #-0x80000000",
    0x2420: "str r1, [r6, #0x20]",
    0x25E4: "bl #0x233e",
    0x2742: "movw r0, #0x8040",
    0x275A: "movt r0, #0x4029",
    0x275E: "ldr r0, [r0]",
    0x2762: "ubfx r0, r0, #0xc, #0xd",
    0x2766: "str.w r0, [r5, #0x1d0]",
    0x2BCC: "add.w r1, r6, #0xc",
    0x2BD4: "ldr.w r0, [r8, #0x1d0]",
    0x2BD8: "bl #0x24c0",
    0x570C: "orr r0, r0, #0x1000",
    0x571E: "add.w r0, r1, r0, lsr #16",
    0x5734: "str r0, [r4, #0x4c]",
    0x5740: "str r0, [r4, #0x48]",
    0x574C: "bl #0x6568",
    0x5A2C: "bmi #0x5a7e",
    0x5A90: "add.w r1, r2, r1, lsr #16",
    0x5AA6: "str r1, [r0, #4]",
    0x5AB2: "str r1, [r0]",
    0x5AB8: "bl #0x6568",
    0x64F2: "bl #0x56f8",
    0x6578: "str r0, [r4]",
    0x657A: "str r0, [r4, #8]",
    0x6598: "bl #0x7f1a",
    0x65A2: "str r0, [r4, #4]",
}


def main():
    firmware = validate()
    dcp = firmware[4096:]
    for slot, (target, tag) in MAILBOX_SLOTS.items():
        check(
            word(dcp, slot) == target and word(dcp, slot + 4) & 0xFFFF == tag, hex(slot)
        )
    verify(dcp, DCP)
    instructions = thumb_sites(image(firmware), M3)
    print(
        json.dumps(
            {
                "build": "26D5036g",
                "mailbox_slots": {
                    hex(slot): {"target": hex(target), "tag": hex(tag)}
                    for slot, (target, tag) in MAILBOX_SLOTS.items()
                },
                "dcp": {hex(pc): instruction for pc, instruction in DCP.items()},
                "m3": instructions,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
