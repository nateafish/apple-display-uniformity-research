"""Check the LEC completion, output buffers, and PCC threshold on J604."""

import argparse
import json
import struct

from lac_read import check, validate
from pza_m3 import image
from pza_switch_paths import TH
from pza_timing_override import verify

NAMES = ("PCCStabilityThreshold", "PCCStabilityThresholdAOT")


def thumb_sites(blob, sites):
    for pc, expected in sites.items():
        ins = next(TH.disasm_lite(blob[pc : pc + 4], pc), None)
        check(ins is not None and " ".join(ins[2:]).strip() == expected, hex(pc))
    return {hex(pc): ins for pc, ins in sites.items()}


def completion(blob, d):
    (vector,) = struct.unpack_from("<I", blob, 84 * 4)
    check(vector == 0x105AFD, "LEC vector 84")
    check(struct.unpack_from("<II", d, 0x3E8AB6) == (4, 0x1034A1), "LTS callback pair")
    return {
        "vector_84": hex(vector),
        "thumb_sites": thumb_sites(
            blob,
            {
                0x6A6: "movw r1, #0x806c",
                0x6AA: "movt r1, #0x4029",
                0x6C0: "str r3, [r2, r1]",
                0x6D6: "str r3, [r2, r1]",
                0x6F0: "movw r0, #0x4030",
                0x6F8: "ldr r0, [r0]",
                0x6FA: "lsls r0, r0, #0x13",
                0x6FC: "bmi #0x724",
                0xC3E: "ldr.w r2, [r8]",
                0xC46: "bfi r2, r3, #0x10, #1",
                0xC4E: "cbz r3, #0xc62",
                0xC50: "ldr r3, [r1, #4]",
                0xC58: "str r3, [r6]",
                0xE3A: "str.w r1, [r8, #0x58]",
                0xF6E: "movw r1, #0x6880",
                0xF7A: "str r0, [r1]",
                0xF7E: "str r2, [r1, #4]",
                0xFA6: "ldr r0, [r0]",
                0xFAA: "movw r0, #0x6890",
                0xFB2: "ldr r0, [r0]",
                0xFB6: "bx r0",
                0x1D80: "movw r0, #0x2e2f",
                0x1D8C: "str r4, [sp, #0x254]",
                0x1D8E: "bl #0xf3e",
                0x2190: "movs r3, #1",
                0x219A: "bl #0xb36",
                0x2E06: "bl #0xf9e",
                0x2E48: "str.w r0, [r4, #0x1e0]",
                0x2E86: "str.w r0, [r4, #0x1e8]",
                0x349E: "movw r0, #0x6c80",
                0x34A6: "movs r1, #2",
                0x34A8: "str r1, [r0]",
                0x376E: "bl #0xf3e",
                0x37AA: "movs r3, #1",
                0x37B8: "bl #0xb36",
                0x5AD4: "movs r0, #0x1a",
                0x5AD6: "bl #0x6a6",
                0x5ADA: "bl #0xfaa",
                0x5ADE: "movw r0, #0x4018",
                0x5AE2: "movt r0, #0x406b",
                0x5AE6: "mov.w r1, #0x1000",
                0x5AEA: "str r1, [r0]",
                0x5AEC: "pop {r7, pc}",
            },
        ),
    }


def output_buffers(blob):
    return thumb_sites(
        blob,
        {
            0xA7A: "ldr r1, [sp, #0x124]",
            0xB06: "str r3, [r5, #0x44]",
            0x217C: "bl #0xa6a",
            0x2272: "movw r2, #0x5000",
            0x227A: "movt r2, #0x406f",
            0x2284: "and r3, r3, #0xff000000",
            0x228A: "str r0, [r1, r2]",
            0x22C8: "bl #0x155e",
            0x3524: "add.w r6, sb, #0x140",
            0x3538: "add.w r0, r4, #0x5000",
            0x353C: "add.w r1, r6, r5, lsl #2",
            0x3540: "str r0, [r1, #-0x44]",
            0x354A: "bl #0xedc",
            0x354E: "add r4, r0",
            0x3774: "add.w r1, sl, #0x48",
            0x3778: "movs r2, #0xf8",
            0x3796: "bl #0xa6a",
            0x3894: "movw r0, #0x6c80",
            0x38A4: "cmp r0, #2",
            0x38CA: "movw ip, #0x9000",
            0x38D6: "movt ip, #0x406e",
            0x38F0: "mla r1, r3, r1, ip",
            0x3918: "ldr.w r0, [r8, #0xfc]",
            0x391C: "mov.w r2, #0xc000",
            0x3920: "add.w r1, r0, fp, lsl #1",
            0x392A: "ldr r0, [r0, r2]",
            0x3938: "lsls r1, r0, #0x18",
        },
    )


def pcc(d):
    names = (("FrameInfoForRepeats", 128), (NAMES[0], 140), (NAMES[1], 141))
    for name, i in names:
        (p,) = struct.unpack_from("<I", d, 0x870E78 + (i - 301) * 8)
        check(d.startswith(name.encode() + b"\0", p), name)
    check(d.startswith(b"UPBlock_PCC2DLTM_v1.cpp\0", 0x83F38D), "PCC module")
    sites = {
        0x233A28: "add x16, x16, #0x280",
        0x233A3C: "mov w1, #0x8c",
        0x233A40: "mov w2, #9",
        0x233A44: "bl #0x21dbfc",
        0x233A4C: "add x16, x16, #0x21c",
        0x233A60: "mov w1, #0x8d",
        0x233A64: "mov w2, #0xc350",
        0x233A68: "bl #0x21dbfc",
        0x234260: "orr w8, w8, #0x100",
        0x2342C4: "orr w8, w8, #0x80",
        0x2DF630: "mov w21, #0x24",
        0x2DF634: "movk w21, #0x2a, lsl #16",
        0x2DF92C: "mov w1, #0x8d",
        0x2DF940: "mov w1, #0x8c",
        0x2DF948: "bl #0x1dda70",
        0x2DF94C: "and w8, w0, #0x3fffff",
        0x2DF954: "add w1, w21, #0x20",
        0x2DF95C: "mov w3, #1",
        0x2DF964: "bl #0x1a3a7c",
        0x1A3AAC: "add w22, w8, w1",
    }
    verify(d, sites)
    lcd_start, _, lcd_vectors = struct.unpack_from("<III", d, 0x879630)
    lcd_code, _, lcd_code_size = struct.unpack_from("<III", d, 0x879650)
    check(lcd_start + lcd_vectors == lcd_code, "LCD M3 layout")
    lcd = d[lcd_start : lcd_code + lcd_code_size]
    (vector,) = struct.unpack_from("<I", lcd, 133 * 4)
    (label,) = struct.unpack_from("<I", lcd, 0x2FA8)
    check(vector == 0x102FC1 and label == 0x1077E5, "PCC stable vector")
    check(d.startswith(b"isr_pcc_stable\n\0", 0x3DECB5), "PCC stable label")
    return {
        "property_ids": dict(names),
        "pcc_upload_relative_offset": hex(0x2A0024 + 0x20),
        "a64_sites": {hex(pc): ins for pc, ins in sites.items()},
        "lcd_vector_133": hex(vector),
        "lcd_thumb_sites": thumb_sites(
            lcd,
            {
                0x2FA0: "ldr r0, [pc, #4]",
                0x2FA2: "b.w #0x53c0",
                0x53D4: "add.w r3, r7, #8",
                0x53E4: "bl #0x73c8",
                0x53F2: "bl #0x52b0",
            },
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="read two registry values")
    args = parser.parse_args()
    firmware = validate()
    d = firmware[4096:]
    blob = image(firmware)
    report = {
        "build": "26D5036g",
        "lec_completion": completion(blob, d),
        "output_buffers": output_buffers(blob),
        "pcc_threshold": pcc(d),
    }
    if args.live:
        from pza_controls import live

        report["registry_value"] = live(NAMES)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
