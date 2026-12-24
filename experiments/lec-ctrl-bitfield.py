"""Verify the exact J604 0x6b4010 bitfield map in DCP A64, BLM M3, and LCD M3.

Read-only check against the local staged DCP image (26D5036l). Does not touch
live display settings, diagnostic readbacks, or factory calibration data.
"""

import hashlib
import json
import struct
import subprocess
import sys

from bcal_direction import dcp_file
from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs
from pza_m3 import image
from pza_switch_paths import TH

EXPECTED_DCP_SHA256 = "2b9a8266d6d3865d407020b47f3f878a4b2b000bcef7cef462d625691ad2aff8"
A64 = Cs(CS_ARCH_ARM64, CS_MODE_ARM)


def check(cond, msg):
    if not cond:
        raise ValueError(msg)


def verify_dcp_a64(d):
    # Full config construction of 0x6b4010 at 0x2c8264..0x2c82dc.
    c_txt = " ; ".join(f"{o} {a}" for _, _, o, a in A64.disasm_lite(d[0x2C828C:0x2C82E0], 0x2C828C))
    for needle in (
        "ldrb w11, [x0, #0xa0]",
        "ldrb w8, [x0, #0x1d0]",
        "lsl w10, w11, #0xf",
        "mov w11, #0x34",
        "mul w11, w8, w11",
        "and w10, w10, #0x100000",
        "add w10, w11, w8, lsl #3",
        "mov w11, #0x1000",
        "movk w11, #1, lsl #16",
    ):
        check(needle in c_txt, f"missing DCP construction insn: {needle}")

    # Mask 0x1117bc and bit-6 (LAC) insertion before writing 0x6b4010 at 0x2c8560.
    m_txt = " ; ".join(f"{o} {a}" for _, _, o, a in A64.disasm_lite(d[0x2C8538:0x2C8564], 0x2C8538))
    for needle in (
        "mov w9, #0x17bc",
        "movk w9, #0x11, lsl #16",
        "and w21, w21, w9",
        "lsr w8, w8, #4",
        "bfi w21, w8, #6, #1",
        "str w21, [x9, w8, uxtw]",
    ):
        check(needle in m_txt, f"missing DCP mask/write insn: {needle}")

    # LAC-only RMW helper at 0x2c6f6c..0x2c6fc8.
    l_txt = " ; ".join(f"{o} {a}" for _, _, o, a in A64.disasm_lite(d[0x2C6F84:0x2C6FCC], 0x2C6F84))
    check(
        "mov w22, #0x4010" in l_txt
        and "movk w22, #0x6b, lsl #16" in l_txt
        and "bfi w19, w8, #6, #1" in l_txt
        and "str w19, [x9, w8, uxtw]" in l_txt,
        "LAC RMW mismatch",
    )

    # Confirm 0x6b4010 is only constructed at the 5 expected A64 sites.
    regs = {}
    sites = []
    for i, (w,) in enumerate(struct.iter_unpack("<I", d[:0x38C9FC])):
        pc = i * 4
        if (w & 0x7F800000) == 0x52800000:
            hw = (w >> 21) & 3
            regs[w & 0x1F] = ((w >> 5) & 0xFFFF) << (hw * 16)
        elif (w & 0x7F800000) == 0x72800000:
            hw = (w >> 21) & 3
            rd = w & 0x1F
            if rd in regs:
                mask = ~(0xFFFF << (hw * 16))
                val = (regs[rd] & mask) | (((w >> 5) & 0xFFFF) << (hw * 16))
                regs[rd] = val
                if val == 0x6B4010:
                    sites.append(hex(pc))
        elif (w & 0x9F000000) in (0x90000000, 0x10000000) or (w >> 26) in (5, 37):
            regs.clear()
    check(
        sites == ["0x2c6f88", "0x2c8268", "0x2c8520", "0x2c8610", "0x2c8698"],
        f"0x6b4010 A64 sites changed: {sites}",
    )

    mask = 0x1117BC
    return {
        "a64_sites": sites,
        "mask": hex(mask),
        "mask_bits": [b for b in range(32) if (mask >> b) & 1],
        "dcp_base_fixed_bits": [12, 16],
        "dcp_bcal_valid_bits": [2, 3, 4, 5],
        "dcp_lac_bit": 6,
        "dcp_sloper_bit": 20,
        "mask_only_never_set_bits": [8, 9],
    }


def verify_blm_and_lcd_m3(fw, d):
    blob = image(fw)
    rt = blob[:0x3D4] + b"\x00" * 0x2C + blob[0x3D4:]
    checks = {
        0x100C6E: "bic r2, r2, #0x10000",
        0x100C72: "bfi r2, r3, #0x10, #1",
        0x100C96: "bic r2, r2, #0x80",
        0x100C9A: "bfi r2, sl, #7, #1",
        0x100CBE: "bic r2, r2, #0x400",
        0x100CC2: "bfi r2, ip, #0xa, #1",
        0x100CE6: "bic r2, r2, #0x200000",
        0x100CEA: "bfi r2, ip, #0x15, #1",
        0x100E1A: "bic r2, r2, #0x400000",
        0x100E5A: "bfi r0, r1, #0x16, #1",
        0x105700: "bic r0, r2, #0x1000",
        0x105738: "orr r0, r0, #0x1000",
        0x105806: "bic r1, r1, #0x1000",
    }
    for pc, expected in checks.items():
        ins = next(TH.disasm_lite(rt[pc - 0x100000 : pc - 0x100000 + 4], pc), None)
        check(ins is not None and f"{ins[2]} {ins[3]}".strip() == expected, f"M3 {hex(pc)}")

    # Whole-image little-endian scan confirms 0x406b4010 appears only at 0x3c749c (LCD M3 bit 20 read).
    hits = []
    idx = 0
    needle = struct.pack("<I", 0x406B4010)
    while True:
        pos = d.find(needle, idx)
        if pos == -1:
            break
        hits.append(hex(pos))
        idx = pos + 4
    check(hits == ["0x3c749c"], f"whole-DCP 0x406b4010 literal hits: {hits}")
    lcd_txt = " ; ".join(f"{o} {a}" for _, _, o, a in TH.disasm_lite(d[0x3C71AE:0x3C71BE], 0x3C71AE))
    check(
        "ubfx r1, r0, #0x14, #1" in lcd_txt and "tst.w r0, #0x100000" in lcd_txt,
        "LCD M3 bit 20 check mismatch",
    )

    return {
        "blm_m3_modified_bits": [7, 10, 12, 16, 21, 22],
        "lcd_m3_literal_sites": hits,
        "lcd_m3_read_bits": [20],
        "unassigned_bits_in_j604_fw": [0, 1, 8, 9, 11, 13, 14, 15, 17, 18, 19]
        + list(range(23, 32)),
    }


def main():
    model = subprocess.check_output(["sysctl", "-n", "hw.model"], text=True).strip()
    build = subprocess.check_output(["sw_vers", "-buildVersion"], text=True).strip()
    fw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    digest = hashlib.sha256(fw).hexdigest()
    check(digest == EXPECTED_DCP_SHA256, f"DCP SHA-256 mismatch: {digest}")
    d = fw[4096:]

    report = {
        "model": model,
        "build": build,
        "dcp_sha256": digest,
        "dcp": verify_dcp_a64(d),
        "m3": verify_blm_and_lcd_m3(fw, d),
        "conclusion": "bits_5_to_2_coupled_to_bcal_valid_no_independent_bypass_bit_found",
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
