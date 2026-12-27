"""Static checks for the 26B123 BLM group gates, LUS receipts and M3 consumer.

No execution or device queries. Use the public assets and version pins of
j604_linux_lus_check. Offsets exclude the DCP header, M3 includes vectors.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from j604_linux_lus_check import REFERENCE, apple, check, static_checks, verify
from pza_m3 import image
from pza_switch_paths import TH


def audit(raw):
    check(sha256(raw).hexdigest() == REFERENCE, "expected the public 26B123 T8132 DCP")
    d = raw[4096:]
    static_checks(d)
    check(d.startswith(b"Parser i: set LUS LUTs succeeded", 0x823F0F), "aggregate receipt")
    check(d.startswith(b"build_sloper_luts", 0x839E90), "buffer builder")
    verify(d, {
        # The parser starts optimistic. A single failed row suppresses its final message.
        0x1B6178: "mov w26, #1", 0x1B618C: "cbz x27, #0x1b620c",
        0x1B61D4: "tbnz w0, #0, #0x1b6204", 0x1B6200: "mov w26, wzr",
        0x1B6210: "cmp x22, #3", 0x1B6214: "b.ne #0x1b6188",
        0x1B6218: "tbz w26, #0, #0x1b623c", 0x1B6220: "adrp x3, #0x823000",
        0x1B622C: "add x3, x3, #0xf0f", 0x1B6238: "bl #0x30858",
        # Group storage is distinct from the array of prepared buffers.
        0x2D25A8: "cbz x0, #0x2d25dc", 0x2D25CC: "mov w1, #0x48",
        0x2D25D8: "b #0x57c0", 0x2D2EEC: "ldrb w13, [x13, #0x40]",
        0x2D2EF8: "tbz w13, #0, #0x2d2f10", 0x2D2F14: "tbnz w13, #0, #0x2d2f20",
        0x2D2F18: "b #0x2d2f84", 0x2D2F28: "mov w9, #0xc4",
        0x2D2F30: "orr w8, w8, w9", 0x2D2F34: "str w8, [x19, #0x20]",
        # A full BLM update selects its control word, packs BCAL and processes Sloper.
        0x2C3D58: "bl #0x2c3d84", 0x2C3D64: "bl #0x2c4910",
        0x2C3D74: "mov w2, #1", 0x2C3D80: "b #0x2c5550",
        0x2C3DBC: "ldr w9, [x0, #0xb0]", 0x2C3DC8: "mov w11, #0x48",
        0x2C3DCC: "umull x9, w9, w11", 0x2C3DD4: "mov w28, #0x4010",
        0x2C3DD8: "movk w28, #0x6b, lsl #16", 0x2C3DDC: "add x10, x0, #0x348",
        0x2C3DE0: "add x9, x9, #0x46", 0x2C3DE8: "ldrb w9, [x10, x9]",
        0x2C3DFC: "ldrb w11, [x0, #0xa0]", 0x2C3E04: "ldrb w8, [x0, #0x1d0]",
        0x2C3E24: "lsl w10, w11, #0xf", 0x2C3E28: "mov w11, #0x34",
        0x2C3E2C: "mul w11, w8, w11", 0x2C3E30: "and w10, w10, #0x100000",
        0x2C3E34: "cmp w9, #0", 0x2C3E38: "csel w9, w10, wzr, ne",
        0x2C3E3C: "add w10, w11, w8, lsl #3", 0x2C3E48: "orr w10, w10, w11",
        0x2C3E4C: "orr w21, w10, w9", 0x2C40A4: "tbz w0, #0, #0x2c40c0",
        0x2C40AC: "mov w9, #0x17bc", 0x2C40B0: "movk w9, #0x11, lsl #16",
        0x2C40B4: "and w21, w21, w9", 0x2C40BC: "bfi w21, w8, #6, #1",
        0x2C40C8: "add w1, w8, w28", 0x2C40D0: "str w21, [x9, w8, uxtw]",
        0x2C5404: "mov w11, #0x8800", 0x2C540C: "movk w11, #0x6b, lsl #16",
        0x2C5420: "str w22, [x11, w9, uxtw]",
        # With w2=1 an incomplete group exits before the 10 x 20 table and strobes.
        0x2C5584: "mov w21, w2", 0x2C55A0: "tbz w21, #0, #0x2c5604",
        0x2C55A4: "ldr w8, [x20, #0xb0]", 0x2C55BC: "ldrb w8, [x11, #0x46]",
        0x2C55C0: "cmp w8, #1", 0x2C55C4: "b.ne #0x2c5fb4",
        0x2C5BBC: "mov w25, #0x8000", 0x2C5BC4: "movk w25, #0x6e, lsl #16",
        0x2C5C88: "str w2, [x9, w8, uxtw]", 0x2C5CB8: "cmp x28, #0x14",
        0x2C5CC8: "cmp x21, #0xa", 0x2C5CD4: "mov w22, #0x553c",
        0x2C5CD8: "movk w22, #0x6b, lsl #16", 0x2C5CEC: "str w10, [x8, w9, uxtw]",
        0x2C5D94: "add w1, w9, #8", 0x2C5D9C: "str w10, [x8, w9, uxtw]",
        0x2C5FF0: "retab",
        # With w2=0, bypassing rebuild also bypasses release. Check buffer state separately.
        0x2CAA18: "mov w2, wzr", 0x2CAA1C: "bl #0x2c5550",
        0x2C5608: "tbz w8, #2, #0x2c5924", 0x2C5628: "ldrb w9, [x25, x9]",
        0x2C562C: "cmp w9, #1", 0x2C5630: "b.ne #0x2c591c",
        0x2C5638: "bl #0x2c60ec", 0x2C6150: "strb wzr, [x19, #0x4e8]",
        0x2C58D0: "cmp x26, #0xd", 0x2C58D8: "mov w8, #1",
        0x2C58DC: "strb w8, [x20, #0x4e8]", 0x2C591C: "and w8, w8, #0xfffffffb",
        0x2C5920: "str w8, [x20, #0x20]", 0x2C5940: "ldrb w9, [x8, #0x46]",
        0x2C5948: "b.ne #0x2c5968", 0x2C5968: "mov w2, #0xa49",
        0x2C5984: "str w2, [x9, w8, uxtw]", 0x2C59AC: "ldrb w8, [x20, #0x4e8]",
        0x2C59B0: "cmp w8, #1", 0x2C59B4: "b.ne #0x2c5fb4",
        0x2C59B8: "ldr x0, [x20, #0x480]", 0x2C5A24: "mov w27, #0xd",
        0x2C5A28: "ldr x21, [x25, x24, lsl #3]", 0x2C5AF4: "b.ne #0x2c5a28",
        # A second conditional update checks the same group before the 18 x 18 data.
        0x2CB070: "ldr w8, [x20, #0xb0]", 0x2CB084: "add x22, x20, #0x348",
        0x2CB088: "add x8, x8, #0x46", 0x2CB08C: "ldrb w8, [x22, x8]",
        0x2CB090: "cmp w8, #1", 0x2CB094: "b.ne #0x2cb47c",
        0x2CB36C: "cmp x23, #0x12", 0x2CB378: "cmp x22, #0x12",
        0x2CB39C: "add w2, w8, #0x110", 0x2CB3A0: "mov w4, #0x144",
        0x2CB3AC: "bl #0x1a2c28", 0x2CB4B8: "retab",
        # Software row presence and configuration metadata are separate.
        0x2CB734: "adrp x16, #0x2d2000", 0x2CB738: "add x16, x16, #0xf8c",
        0x2CB748: "str x16, [x21, #0x40]", 0x2D30D4: "bl #0x2c6050",
        0x2D3108: "ldrb w8, [x20, #0x40]", 0x2D310C: "cmp w8, #1",
        0x2D3110: "b.ne #0x2d3144", 0x2D3130: "bl #0x224030",
        0x2D313C: "str w8, [x19, #4]", 0x2D3144: "mov w0, #-0x7ffffff9",
        0x2CB7FC: "adrp x16, #0x2d2000", 0x2CB800: "add x16, x16, #0x640",
        0x2D2690: "strh w8, [x1, #0x46]", 0x2D2698: "strh w8, [x1, #0x48]",
    })
    b = image(raw)
    # The vector area (0x3d4 bytes) precedes code at runtime offset 0x400.
    vector = int.from_bytes(b[84*4:85*4], "little")
    check((vector & ~1) - 0x100000 - (0x400 - 0x3D4) == 0x5AD0, "LEC vector")
    # Check only instruction text. No M3 execution.
    for pc, expected in {
        0x9B0: "movw r5, #0x4010", 0x9B8: "movt r5, #0x406b",
        0x9C0: "movw r4, #0x6840", 0x9C4: "movt r4, #0x1000",
        0xA0C: "ldr r0, [r5]", 0xA0E: "ubfx r0, r0, #0x14, #1",
        0xA12: "strb.w r0, [r4, #0x31]", 0xF38: "ldrb.w r0, [r0, #0x31]",
        0x2886: "bl #0xf30", 0x288A: "cbz r0, #0x28c4",
        0x28A4: "ldr r0, [r5, #8]", 0x28B8: "b #0x28a4", 0x28C2: "bne #0x28a0",
        0x2158: "cmp r3, #8", 0x2180: "bl #0xf30", 0x2184: "mov r6, r0",
        0x2186: "movs r0, #2", 0x2198: "str r6, [sp]", 0x219A: "bl #0xb36",
        0xB48: "ldr.w sb, [r7, #8]", 0xB4C: "movw r8, #0x4010",
        0xB52: "movt r8, #0x406b", 0xBAE: "cmp.w sb, #0",
        0xBB2: "str.w r0, [r8, #0x5c]", 0xBB6: "beq #0xbe6",
        0xBE4: "b #0xbe8", 0xBE6: "movs r0, #0", 0xBE8: "movw sb, #0x54e8",
        0xBEE: "movt sb, #0x406b", 0xBF2: "str.w r0, [sb, #0x15c]",
        0xE36: "movs r1, #1", 0xE3A: "str.w r1, [r8, #0x58]",
        # The normal LEC completion path records time, dispatches a callback and
        # acknowledges the interrupt. The mapper callback advances software state.
        0x5AD4: "movs r0, #0x1a", 0x5AD6: "bl #0x6a6", 0x5ADA: "bl #0xfaa",
        0x5ADE: "movw r0, #0x4018", 0x5AE2: "movt r0, #0x406b",
        0x5AE6: "mov.w r1, #0x1000", 0x5AEA: "str r1, [r0]", 0x5AEC: "pop {r7, pc}",
        0x6A6: "movw r1, #0x806c", 0x6AA: "movt r1, #0x4029",
        0x6B2: "ldr r3, [r1]", 0x6BC: "movw r1, #0x1498", 0x6C0: "str r3, [r2, r1]",
        0xFAA: "movw r0, #0x6890", 0xFAE: "movt r0, #0x1000",
        0xFB2: "ldr r0, [r0]", 0xFB4: "cbz r0, #0xfb8", 0xFB6: "bx r0",
        0x1D80: "movw r0, #0x2e2f", 0x1D84: "movt r0, #0x10",
        0x1D8E: "bl #0xf3e", 0xF6E: "movw r1, #0x6880", 0xF7E: "str r2, [r1, #4]",
        0x2190: "movs r3, #1", 0xC50: "ldr r3, [r1, #4]", 0xC58: "str r3, [r6]",
        0x2E06: "bl #0xf9e", 0x2E46: "movs r0, #4", 0x2E48: "str.w r0, [r4, #0x1e0]",
        0x2E84: "movs r0, #4", 0x2E86: "str.w r0, [r4, #0x1e8]", 0x2EA8: "b.w #0xf82",
    }.items():
        _, _, op, args = next(TH.disasm_lite(b[pc:pc+4], pc, count=1))
        check(f"{op} {args}" == expected, f"M3 offset {pc:#x}")
    print("PASS: parser result, per-group completeness, buffer state, BLM and M3 gates")
    print("No runtime group, register, job completion or optical state measured.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--apple", action="store_true", help="read public Apple ranges in memory")
    src.add_argument("--file", type=Path, help="decoded public 26B123 DCP with 4 KiB header")
    args = parser.parse_args()
    audit(apple()[0] if args.apple else args.file.read_bytes())
