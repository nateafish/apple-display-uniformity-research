"""Check the J604 LEC submit/IRQ path and the separate M3-to-VFTG event."""

import json
import struct

from lac_read import check, validate
from pza_external import blms
from pza_lec_completion import thumb_sites
from pza_timing_override import verify


def interrupt_sites(code):
    vectors = {84: 0x105AFD, 102: 0x105EC9}
    for index, handler in vectors.items():
        check(struct.unpack_from("<I", code, 4 * index)[0] == handler, "IRQ vector")
    return {
        "vectors": {str(index): hex(handler) for index, handler in vectors.items()},
        "sites": thumb_sites(
            code,
            {
                0xE36: "movs r1, #1",
                0xE3A: "str.w r1, [r8, #0x58]",
                0xE3E: "add sp, #4",
                0xE44: "pop {r4, r5, r6, r7, pc}",
                0x546E: "movs r0, #0x44",
                0x5472: "bl #0x7fba",
                0x5478: "bl #0x7fa0",
                0x547E: "bl #0x7f1a",
                0x55B0: "ldr r0, [r6, #4]",
                0x55B2: "movw r1, #0x7ffa",
                0x55B6: "movt r1, #0x601c",
                0x55BC: "str r0, [r6, #4]",
                0x5ADA: "bl #0xfaa",
                0x5AEA: "str r1, [r0]",
                0x5EA6: "bl #0x5816",
                0x5EB4: "str r1, [r0]",
                0x7F22: "movw r1, #0xe100",
                0x7F32: "str.w r2, [r1, r3, lsl #2]",
                0x7F3A: "subs r0, #0x38",
                0x7F3C: "movw r2, #0x108",
                0x7F46: "movt r2, #0x5000",
                0x7F54: "str.w r1, [r2, r0, lsl #2]",
                0x528E: "ldr r2, [r0]",
                0x529A: "ldr r2, [r0, #8]",
                0x52A6: "ldr r2, [r0, #0x10]",
                0x5214: "str r2, [r0]",
                0x5220: "str r2, [r0, #8]",
                0x522C: "str r2, [r0, #0x10]",
            },
        ),
    }


def timing_event(code, dcp):
    for slot, target, tag in (
        (0x880A00, 0x3006C8, 0xBE3E),
        (0x880190, 0x304DE4, 0x87BF),
        (0x8A02B8, 0x24DD7C, 0xEB27),
        (0x8A02C0, 0x24DBD8, 0x7D44),
    ):
        pointer, flags = struct.unpack_from("<II", dcp, slot)
        check(pointer == target and flags & 0xFFFF == tag, f"method {slot:#x}")
    check(dcp.startswith(b"UPBlock_VFTG_v1.cpp\0", 0x8355BB), "VFTG name")
    a64 = {
        0x2CE510: "cmp w8, #0xf",
        0x2CE514: "b.eq #0x2ce60c",
        0x2CE634: "ldrb w8, [x19, #0xc0]",
        0x2CE648: "mov w2, #2",
        0x2CE65C: "mov x17, #0x4c0",
        0x2CE668: "movk x16, #0xbe3e, lsl #48",
        0x3006D8: "bl #0x3006e8",
        0x300700: "cmp w2, #2",
        0x300704: "b.eq #0x30072c",
        0x300760: "ldr x8, [x16, #0xfe0]",
        0x300788: "ldr x9, [x16, #0x170]",
        0x300794: "movk x17, #0xeb27, lsl #48",
        0x304DE4: "ldr x0, [x0, #0x3d60]",
        0x321A40: "str x0, [x19, #0x3d60]",
        0x24DDD8: "mov x17, #0x178",
        0x24DDE4: "mov w2, #1",
        0x24DDE8: "movk x16, #0x7d44, lsl #48",
        0x24DCDC: "mov w22, #0x4024",
        0x24DCE0: "movk w22, #0x19, lsl #16",
        0x24DCE4: "and w8, w8, #0xfffffffe",
        0x24DCEC: "orr w2, w8, w21",
        0x24DCF4: "add w1, w9, #0x970",
        0x24DCFC: "str w2, [x8, w9, uxtw]",
        0x24DD30: "and w21, w9, #0xffff3fff",
        0x24DD34: "orr w2, w21, #0x8000",
        0x24DD40: "str w2, [x8, w9, uxtw]",
        0x24D30C: "add x1, x1, #0x5bb",
    }
    verify(dcp, a64)
    return {
        "m3": thumb_sites(
            code,
            {
                0x5B5C: "strb r1, [r0]",
                0x5B60: "bl #0x3358",
                0x6464: "ldr.w r0, [fp]",
                0x6474: "ldrb r1, [r1, r0]",
                0x647A: "str.w r0, [fp]",
                0x647E: "cmp r0, sl",
                0x6482: "movs r0, #0",
                0x6484: "movs r1, #0xf",
                0x6486: "movs r2, #0",
                0x6488: "bl #0x7010",
            },
        ),
        "dcp": {hex(pc): ins for pc, ins in a64.items()},
        "vftg_stream_offsets": ["0x194994", "0x194024"],
    }


def sample_encoding(dcp):
    sites = {
        0x2C9828: "ldrb w8, [x27, #0x19e]",
        0x2C9834: "cbz w8, #0x2c991c",
        0x2C9868: "bfxil w22, w10, #0, #0xd",
        0x2C9884: "bfi w22, w9, #0x10, #0xd",
        0x2C98B0: "str w22, [x11, w9, uxtw]",
        0x2CCD38: "ldrb w16, [x20, #0x19e]",
        0x2CCE8C: "lsr w6, w5, #0xc",
        0x2CCE90: "and w5, w5, #0xfff",
        0x2CCE94: "bfi w5, w6, #0xe, #1",
        0x2CCE98: "sbfx w5, w5, #0, #0xf",
        0x2CCE9C: "scvtf d5, w5, #0xe",
        0x2CCED8: "lsr w22, w7, #0xc",
        0x2CCEDC: "and w7, w7, #0xfff",
        0x2CCEE0: "bfi w7, w22, #0xe, #1",
        0x2CCF04: "lsr w7, w5, #0xc",
        0x2CCF08: "and w5, w5, #0xfff",
        0x2CCF0C: "bfi w5, w7, #0xe, #1",
    }
    verify(dcp, sites)
    return {hex(pc): ins for pc, ins in sites.items()}


def main():
    dcp = validate()[4096:]
    ((_, _, code),) = blms(dcp)
    print(
        json.dumps(
            {
                "build": "26D5036g",
                "submit_and_irq": interrupt_sites(code),
                "m3_frame_notification": timing_event(code, dcp),
                "sample_encoding": sample_encoding(dcp),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
