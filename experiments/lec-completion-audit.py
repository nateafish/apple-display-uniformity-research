"""Static audit of J604 LEC completion ISRs, BLM register reads, IPC events, and block getters.

Read-only verification against the staged DCP image (does not query Power Trace,
blocks 47/64, live display state, or factory calibration data).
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


def verify_m3_vectors_and_reads(blob):
    rt = blob[:0x3D4] + b"\x00" * 0x2C + blob[0x3D4:]
    # Vector 84 (LEC completion) and adjacent job/peripheral completion vectors.
    expected_vecs = {
        83: (0x105B1B, 0x19, 0x800, 0x100FE6),
        84: (0x105AFD, 0x1A, 0x1000, 0x100FD6),
        85: (0x105D8D, 0x1B, 0x2000, None),
        86: (0x105D27, 0x1C, 0x4000, 0x101006),
        90: (0x105B57, 0x1E, 0x40000, 0x101652),
        94: (0x105CCB, 0x27, 0x20000000, 0x1018C2),
        97: (0x105D4D, 0x1F, 0x80000, 0x101016),
        147: (0x105B39, 0x20, 0x100000, 0x100FF6),
        148: (0x105CEB, 0x22, 0x400000, 0x101AB0),
        150: (0x105D09, 0x23, 0x800000, 0x101B02),
    }
    vec_summary = {}
    for vi, (addr, evt, ack_mask, target) in expected_vecs.items():
        actual = struct.unpack_from("<I", blob, vi * 4)[0]
        check(actual == addr, f"vec {vi}: {hex(actual)} != {hex(addr)}")
        off = addr & ~1
        insns = list(TH.disasm_lite(rt[off - 0x100000 : off - 0x100000 + 0x30], off))
        text = " ; ".join(f"{o} {a}" for _, _, o, a in insns)
        check(f"movs r0, #{hex(evt)}" in text, f"vec {vi} event {hex(evt)}")
        check(hex(ack_mask) in text and "0x4018" in text, f"vec {vi} ack {hex(ack_mask)}")
        if target is not None:
            check(f"bl #{hex(target)}" in text, f"vec {vi} target {hex(target)}")
        vec_summary[str(vi)] = {
            "entry": hex(addr),
            "event": hex(evt),
            "w1c_406b4018": hex(ack_mask),
            "callback_target": hex(target) if target is not None else None,
        }

    # Verify M3 event logger 0x1006d2 reads only timer 0x4029806c and gate 0x406b4030.
    logger_ins = list(TH.disasm_lite(rt[0x6D2:0x750], 0x1006D2))
    logger_txt = " ; ".join(f"{o} {a}" for _, _, o, a in logger_ins)
    check("movw r1, #0x806c" in logger_txt and "movt r1, #0x4029" in logger_txt, "M3 timer")
    check("movw r0, #0x4030" in logger_txt and "movt r0, #0x406b" in logger_txt, "M3 gate")
    check("0x1498" in logger_txt and "0x1298" in logger_txt, "M3 timestamp/count arrays")

    # Verify zero literal pool entries in 0x406b0000..0x406effff and zero movw/movt to 0x406b8000..0x406dffff.
    lit_hits = [
        hex(0x100000 + off)
        for off in range(0, len(rt) - 4, 4)
        if 0x406B0000 <= struct.unpack_from("<I", rt, off)[0] <= 0x406EFFFF
    ]
    check(not lit_hits, f"unexpected literal pool hits: {lit_hits}")

    code_ins = list(TH.disasm_lite(rt[0x400:], 0x100400))
    regs = {}
    pza_hits = []
    ipc_callers = []
    ctrl_reads = set()
    for i, (a, _, op, args) in enumerate(code_ins):
        if op == "bl" and args == "#0x10703c":
            ipc_callers.append(hex(a))
        if op == "movw":
            r, imm = args.split(", ")
            regs[r] = int(imm[1:], 0)
        elif op == "movt":
            r, imm = args.split(", ")
            hi = int(imm[1:], 0)
            if r in regs and 0x406B <= hi <= 0x406F:
                val = (hi << 16) | regs[r]
                if 0x406B8000 <= val <= 0x406DFFFF:
                    pza_hits.append((hex(a), hex(val)))
                if 0x406B4010 <= val <= 0x406B4080 and not (0x105B00 <= a <= 0x106390):
                    for _, _, o2, ar2 in code_ins[i + 1 : i + 10]:
                        if o2.startswith("ldr") and f"[{r}" in ar2:
                            ctrl_reads.add((hex(val), hex(a)))
                            break
        elif op.startswith("bl") or op == "pop":
            regs.clear()

    check(not pza_hits, f"unexpected M3 PZA hits: {pza_hits}")
    check(
        ipc_callers
        == [
            "0x103c9a",
            "0x104080",
            "0x104ebc",
            "0x10500c",
            "0x1051c4",
            "0x105aee",
            "0x1064b4",
        ],
        f"IPC callers mismatch: {ipc_callers}",
    )

    return {
        "vectors": vec_summary,
        "literal_pool_406b_406e_hits": len(lit_hits),
        "pza_406b8000_406dffff_refs": len(pza_hits),
        "ipc_0x10703c_callers": ipc_callers,
        "ctrl_window_read_bases": sorted({addr for addr, _ in ctrl_reads}),
    }


def verify_dcp_blocks_and_pza(d):
    # Check 0x6b8800 mov/movk constructions in DCP A64 code.
    regs = {}
    hits_6b8800 = []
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
                if val == 0x6B8800:
                    hits_6b8800.append(hex(pc))
        elif (w & 0x9F000000) in (0x90000000, 0x10000000) or (w >> 26) in (5, 37):
            regs.clear()

    check(
        hits_6b8800 == ["0x2c989c", "0x2c9944", "0x2cc8c8"],
        f"0x6b8800 hits changed: {hits_6b8800}",
    )

    # Confirm 0x2cc8c8 is only the end bound of the 0x6b8000..0x6b8800 write loop.
    loop_ins = list(A64.disasm_lite(d[0x2CC8B8:0x2CC934], 0x2CC8B8))
    loop_txt = " ; ".join(f"{o} {a}" for _, _, o, a in loop_ins)
    check(
        "mov w25, #0x8000" in loop_txt
        and "mov w26, #0x8800" in loop_txt
        and "cmp w25, w26" in loop_txt
        and "str w23, [x8, w9, uxtw]" in loop_txt,
        "0x2cc8c8 loop mismatch",
    )

    # Confirm all 15 BLM block registrations (no extra calls to 0x1dc618 in 0x2c6000..0x2d8000).
    reg_calls = []
    for i in range(0x2C6000 // 4, 0x2D8000 // 4):
        w = struct.unpack_from("<I", d, i * 4)[0]
        if (w >> 26) in (5, 37):
            delta = w & 0x3FFFFFF
            if delta & 0x2000000:
                delta -= 0x4000000
            pc = i * 4
            if pc + 4 * delta == 0x1DC618:
                reg_calls.append(hex(pc))
    check(len(reg_calls) == 15, f"expected 15 BLM reg calls, got {len(reg_calls)}")

    # Verify DCP M3 event 0x12 reads 0x6b5680..0x6b569c into software ring x19+0x24870 (max 0x8c).
    ev_ins = list(A64.disasm_lite(d[0x2CE798:0x2CE874], 0x2CE798))
    ev_txt = " ; ".join(f"{o} {a}" for _, _, o, a in ev_ins)
    check(
        "cmp w10, #0x8c" in ev_txt
        and "add x11, x19, #0x24, lsl #12" in ev_txt
        and "add w11, w12, #0x6b5, lsl #12" in ev_txt
        and "add w11, w11, #0x680" in ev_txt,
        "DCP event 0x12 mismatch",
    )

    # Check BLM event switch covers 0x0d, 0x0f (type 0) and 0x12, 0x13, 0x19, 0x1a, 0x1b, 0x1c.
    sw0_txt = " ; ".join(f"{o} {a}" for _, _, o, a in A64.disasm_lite(d[0x2CE50C:0x2CE520], 0x2CE50C))
    for case in ("#0xf", "#0xd"):
        check(f"cmp w8, {case}" in sw0_txt, f"missing type-0 event case {case}")
    sw_ins = list(A64.disasm_lite(d[0x2CE6A0:0x2CE718], 0x2CE6A0))
    sw_txt = " ; ".join(f"{o} {a}" for _, _, o, a in sw_ins)
    for case in ("#0x12", "#0x13", "#0x19", "#0x1a", "#0x1b", "#0x1c"):
        check(f"cmp w8, {case}" in sw_txt, f"missing event switch case {case}")

    # Verify block 49 reads x0+0x259f0 (count of ring written by event 0x12) and block 71 returns 0x36 bytes.
    b49_txt = " ; ".join(f"{o} {a}" for _, _, o, a in A64.disasm_lite(d[0x2D5F68:0x2D5F80], 0x2D5F68))
    check("add x8, x0, #0x25, lsl #12" in b49_txt and "add x8, x8, #0x9f0" in b49_txt, "blk 49 ring")
    b71_txt = " ; ".join(f"{o} {a}" for _, _, o, a in A64.disasm_lite(d[0x2D2B10:0x2D2B24], 0x2D2B10))
    check("mov w9, #0x36" in b71_txt and "str w9, [x20]" in b71_txt, "blk 71 size")

    return {
        "a64_0x6b8800_sites": hits_6b8800,
        "blm_block_registration_count": len(reg_calls),
        "dcp_m3_event_cases": ["0x0d", "0x0f", "0x12", "0x13", "0x19", "0x1a", "0x1b", "0x1c"],
        "event_0x12_ring": {"source": "0x6b5680..0x6b569c", "max_entries": 0x8C, "reader_block": 49},
        "block_71_size_bytes": 0x36,
    }


def main():
    model = subprocess.check_output(["sysctl", "-n", "hw.model"], text=True).strip()
    build = subprocess.check_output(["sw_vers", "-buildVersion"], text=True).strip()
    fw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    digest = hashlib.sha256(fw).hexdigest()
    check(digest == EXPECTED_DCP_SHA256, f"DCP SHA-256 mismatch: {digest}")
    d = fw[4096:]
    blob = image(fw)

    report = {
        "model": model,
        "build": build,
        "dcp_sha256": digest,
        "blm_m3": verify_m3_vectors_and_reads(blob),
        "dcp": verify_dcp_blocks_and_pza(d),
        "conclusion": "no_table_select_or_latch_receipt_found_in_lec_completion_or_blm_getters",
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
