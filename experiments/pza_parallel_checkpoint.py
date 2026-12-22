"""Verify the J604 target-mode branch, wake timing writer and Mapper inputs."""

import json
import struct

from lac_read import check, validate
from pza_lec_completion import thumb_sites
from pza_m3 import image
from pza_timing_override import verify


def main():
    firmware = validate()
    dcp = firmware[4096:]
    methods = {
        0x87F1E0: (0x332D4C, 0xC1AA),
        0x87F680: (0x316294, 0x280F),
        0x87F978: (0x30B674, 0x1397),
        0x8808F8: (0x300AB8, 0x3DB9),
        0x8A0248: (0x24E258, 0xCA85),
    }
    for slot, (target, tag) in methods.items():
        low, high = struct.unpack_from("<II", dcp, slot)
        check((low, high & 0xFFFF) == (target, tag), f"method at {slot:#x}")
    check(dcp.startswith(b"UPBlock_VFTG_v1.cpp\0", 0x8355BB), "VFTG class")
    check(dcp.startswith(b"vmaod_timings_ok_gated\0", 0x8396E7), "VMAOD handler")
    sites = {
        0x2902D8: "ldr x1, [x19, #0x6380]",
        0x2902F4: "blraa x8, x16",
        0x290318: "cbz w0, #0x29037c",
        0x290344: "tbnz w0, #0, #0x29037c",
        0x290350: "bl #0x27f8e8",
        0x2903BC: "mov w2, wzr",
        0x2903C8: "movk x17, #0xca85, lsl #48",
        0x2903CC: "blraa x9, x17",
        0x300AB8: "ldr x0, [x0, #0x3d50]",
        0x321A24: "add x16, x16, #0x138",
        0x321A28: "add x16, x16, #0x10",
        0x321A40: "str x0, [x19, #0x3d60]",
        0x24E264: "add w1, w9, #0x194, lsl #12",
        0x24E26C: "str w2, [x10, w9, uxtw]",
        0x290FA0: "movk x16, #0x1397, lsl #48",
        0x290FA8: "cbz w0, #0x291680",
        0x30B684: "ldr w2, [x0, #0x3eb4]",
        0x30B6DC: "b #0x30b714",
        0x30B814: "cmp w24, w19",
        0x30B81C: "mov w22, wzr",
        0x2916AC: "mov w1, #1",
        0x2916B0: "bl #0x27f8e8",
        0x27FAF8: "blraa x8, x16",
        0x27FAFC: "cbz w0, #0x27fb18",
        0x27FB14: "bl #0x1ec0c4",
        0x1EC1B8: "str w22, [x21, #0x58]",
        0x1EC238: "str x21, [x24]",
        0x2CA7CC: "tbnz w8, #0, #0x2ca944",
        0x2CF468: "tbz w8, #1, #0x2cf3c8",
        0x2CF474: "bl #0x2c8da0",
        0x2CC740: "ldr w9, [x20, #0x700]",
        0x2CC74C: "mov w9, #0x1054",
        0x2C9328: "str x27, [sp, #0x20]",
        0x2C9820: "ldr x27, [sp, #0x20]",
        0x2C9828: "ldrb w8, [x27, #0x19e]",
        0x2C9834: "cbz w8, #0x2c991c",
        0x2C98B0: "str w22, [x11, w9, uxtw]",
        0x2C98D8: "blraa x8, x16",
        0x2C98DC: "ldr x8, [sp, #0x20]",
        0x2C98E0: "ldrb w9, [x8, #0x19e]",
    }
    verify(dcp, sites)
    mapper = thumb_sites(
        image(firmware),
        {
            0x2186: "movs r0, #2",
            0x2188: "str r0, [sp, #4]",
            0x219A: "bl #0xb36",
            0xB4C: "movw r8, #0x4010",
            0xB52: "movt r8, #0x406b",
            0xD58: "cmp r4, #2",
            0xD5E: "bne #0xd78",
            0xD60: "movw r0, #0x1054",
            0xD64: "ldr r0, [r2, r0]",
            0xD66: "movs r3, #1",
            0xD68: "bfi r3, r0, #8, #0x15",
            0xD6C: "movs r0, #0",
            0xD6E: "str.w r3, [r8, #0x1cc]",
            0xD72: "str.w r0, [r8, #0x88]",
            0xE3A: "str.w r1, [r8, #0x58]",
        },
    )
    print(
        json.dumps(
            {
                "build": "26D5036g",
                "method_targets": {hex(k): hex(v[0]) for k, v in methods.items()},
                "dcp_sites": {hex(k): v for k, v in sites.items()},
                "mapper_sites": mapper,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
