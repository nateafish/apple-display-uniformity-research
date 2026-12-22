"""Trace the optional row-feedback step in normal Mapper output. Static only."""

import argparse
import json
import struct
from pathlib import Path

from lac_read import check, validate
from pza_external import TH, apple_member, blms, normalized, sha
from pza_reload_compare import mapper
from pza_timing_override import verify

ARCHIVES = (
    "MBP-24B2083-t604xdcp.im4p",
    "MacBoo-26C62-t8132dcp.im4p",
    "MacBoo-26C62-t8152dcp.im4p",
    "iPad16-21F84-t8132dcp.im4p",
)


def locations(d):
    # M3 positions are relative to the packed program; DCP positions omit the header.
    ((_, start, blob),) = blms(d)
    rows = {a: (m, s) for a, _, m, s in TH.disasm_lite(blob[start:], start)}
    expected = {
        0x9E8: "ldr r0, [r0]",
        0x9EA: "ubfx r1, r0, #8, #7",
        0x9F2: "strh r1, [r4, #4]",
        0xA5E: "ldr r1, [r5]",
        0xA62: "str r1, [r4, #0x3c]",
        0xAD6: "movw r5, #0x41bc",
        0xADE: "movt r5, #0x406b",
        0xB06: "str r3, [r5, #0x44]",
        0xBB2: "str.w r0, [r8, #0x5c]",
        0xBF2: "str.w r0, [sb, #0x15c]",
        0xCB6: "ldr.w ip, [r7, #0x18]",
        0xCBE: "bfi r2, ip, #0x15, #1",
        0xDD8: "beq #0xe1e",
        0xDE2: "movw r0, #0x63c0",
        0xDEE: "bic r2, r2, #0x400000",
        0xDF2: "lsls r0, r0, #0x1c",
        0xE1E: "bic r0, r0, #0x200000",
        0xE2E: "bfi r0, r1, #0x16, #1",
        0xE3A: "str.w r1, [r8, #0x58]",
        0xE7C: "ldrh r0, [r0, #4]",
        0x1C94: "ldrb.w r0, [r0, #0x204]",
        0x1C9A: "cbz r0, #0x1cb2",
        0x1CC0: "b.w #0x1d58",
        0x1D26: "movw r0, #0x56a4",
        0x1D36: "str r1, [sp, #0x10]",
        0x1D4A: "bl #0xb36",
        0x1D92: "ldrb.w r0, [sb, #1]",
        0x1DA2: "bne.w #0x20be",
        0x1E02: "movw r0, #0x40a4",
        0x1E16: "movt r0, #0x406b",
        0x1E40: "ldr.w r2, [r0, r4, lsl #2]",
        0x20BE: "ldrb.w r0, [sb, #0x204]",
        0x20C2: "cmp r0, #1",
        0x20C6: "bleq #0x7e10",
        0x20D2: "ldrh.w sl, [sb, r0]",
        0x2110: "str sl, [r2, #-0xc4]",
        0x214A: "ldrh.w r1, [r4, #0x1d4]",
        0x2154: "str r1, [r2], #4",
        0x217C: "bl #0xa6a",
        0x2180: "bl #0xf30",
        0x2192: "str r4, [sp, #0x10]",
        0x219A: "bl #0xb36",
        0x2272: "movw r2, #0x5000",
        0x227A: "movt r2, #0x406f",
        0x228A: "str r0, [r1, r2]",
        0x22C8: "bl #0x155e",
        0x272A: "ldrb.w r1, [r8]",
        0x2730: "strb r1, [r5, #1]",
        0x2828: "lsls r0, r0, #0xb",
        0x2830: "lsls r0, r0, #0xc",
        0x2852: "bl #0x7e74",
        0x2868: "strb.w r0, [r5, #0x204]",
        0x28EC: "str.w r0, [r8, #0x34]",
        0x28F8: "str.w r0, [r8, #0x3c]",
        0x2934: "strh.w r0, [r8, #0x54]",
        0x2E48: "str.w r0, [r4, #0x1e0]",
        0x2E86: "str.w r0, [r4, #0x1e8]",
        0x535E: "ldr.w r0, [r5, #0xc34]",
        0x5366: "ubfx r0, r0, #1, #1",
        0x796E: "movw r3, #0x5748",
        0x797A: "movt r3, #0x406b",
        0x7988: "ldr r4, [r3, #-0x4]",
        0x7994: "ldr r5, [r3]",
        0x79BE: "add.w r3, r3, #8",
        0x79FC: "movw r2, #0x5978",
        0x7A08: "movt r2, #0x406b",
        0x7A14: "ldr r5, [r2, #-0x4]",
        0x7A1C: "ldr r6, [r2]",
        0x7A34: "add.w r2, r2, #8",
        0x7DB4: "ldr.w r4, [r4, #0xd98]",
        0x7DD8: "str.w r0, [r8, r3, lsl #3]",
        0x7DF6: "str r0, [r1, #4]",
        0x7DF8: "ldr.w r0, [ip, #8]",
        0x7E04: "blo #0x7db0",
        0x7E1C: "movw r1, #0x63c8",
        0x7E80: "movw r0, #0x63c0",
        0x7EAA: "bl #0xe74",
        0x7EAE: "str r0, [r5, #8]",
    }
    for pc, mn in expected.items():
        check(" ".join(rows[pc]) == mn, f"M3 {pc:#x}")
    # Pin the shared configuration sources and the separately written power limits.
    verify(
        d,
        {
            0x2CD844: "add x0, x0, #0x130",
            0x2CD850: "bl #0x19fc0",
            0x2CDDF8: "mov w11, #0x63c0",
            0x2CDEBC: "mov w12, #0x63c8",
            0x2CE334: "add x0, x0, #0x14c",
            0x2CE340: "bl #0x19fc0",
            0x2CE36C: "add w9, w9, #0xc34",
            0x2CE37C: "and w10, w10, #0xffefffff",
            0x2CC688: "ldrb w8, [x20, #0xf9a]",
            0x2CC784: "mov w8, #0x1058",
            0x2CC790: "add x22, x20, #0x704",
            0x2CC7E8: "mov w10, #0x1174",
            0x2CC7EC: "ldr w2, [x20, #0x790]",
            0x2CC830: "mov w10, #0x1170",
            0x2CC834: "ldr w2, [x20, #0x794]",
            0x2CC874: "mov w10, #0x1178",
            0x2CC878: "ldrh w2, [x20, #0x798]",
        },
    )
    check(d.startswith(b"iomfb_blm_row_x_talk_config\0", 0x83F130), "config name")
    check(d.startswith(b"iomfb_blm_row_x_talk_enable\0", 0x83F14C), "enable name")
    (base,) = struct.unpack_from("<I", d, 0x3999B0)
    check(base == 0x7A4000, "M3 shared base")
    return {
        "thumb_landmarks": {hex(k): v for k, v in expected.items()},
        "stream_row_arrays_36_rows": {
            name: [hex(a), hex(a + 36 * 8)]
            for name, a in zip(
                ("input_a", "input_b", "output"), (0x6B5744, 0x6B5974, 0x6B5BA4)
            )
        },
    }


def inspect(d):
    ((image_offset, first, blob),) = blms(d)
    state = mapper(d, first, blob)
    lo, hi = (int(state[k], 16) for k in ("lec", "spi"))
    program = list(TH.disasm_lite(blob[first:], first))
    index = {pc: i for i, (pc, *_) in enumerate(program)}
    (flag,) = [
        pc
        for pc, _, op, args in program
        if lo <= pc < hi and op == "ldrb.w" and "#0x204]" in args
    ]
    ((call, hook),) = [
        (pc, int(s[1:], 0))
        for pc, _, o, s in program[index[flag] + 1 : index[flag] + 6]
        if o in ("bl", "bleq")
    ]
    i = index[hook]
    leaf = program[i][2:] == ("bx", "lr")
    detail = {
        "program": sha(blob),
        "image_offset": hex(image_offset),
        "mapper_lec": hex(lo),
        "check": hex(flag),
        "call": hex(call),
        "target": hex(hook),
    }
    if leaf:
        return {**detail, "target_instruction": "bx lr"}
    end = next(j for j in range(i, i + 40) if program[j][2] == "b.w")
    layer = program[i : end + 1]
    check(
        any(op == "movw" and s == "r1, #0x63c8" for _, _, op, s in layer),
        "row feedback source",
    )
    targets = [int(s[1:], 0) for _, _, op, s in layer if op in ("bl", "bleq", "b.w")]
    check(len(targets) == 5, "row feedback helper chain")
    loop = program[index[targets[-1]] : index[hook]]
    (low,) = [
        int(s.split("#")[-1], 0)
        for _, _, op, s in loop
        if op == "movw" and s.startswith("r8, ")
    ]
    (high,) = [
        int(s.split("#")[-1], 0)
        for _, _, op, s in loop
        if op == "movt" and s.startswith("r8, ")
    ]
    stores = [(pc, op, s) for pc, _, op, s in loop if op.startswith("str")]
    check(
        [t[-1] for t in stores] == ["r0, [r8, r3, lsl #3]", "r0, [r1, #4]"]
        and any((op, s) == ("add.w", "r1, r8, r3, lsl #3") for _, _, op, s in loop),
        "two words per row",
    )
    return {
        **detail,
        "helpers": list(map(hex, targets)),
        "output": hex((high << 16) | low),
        "output_store_sites": [hex(x[0]) for x in stores],
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    inputs = cli.add_mutually_exclusive_group()
    inputs.add_argument("--images", type=Path)
    inputs.add_argument("--apple", action="store_true")
    args = cli.parse_args()
    d = validate()[4096:]
    report = {"local": inspect(d), "local_detail": locations(d)}
    if args.images or args.apple:
        sources = json.loads(
            Path(__file__).with_name("pza_external_sources.json").read_text()
        )
        for name in ARCHIVES:
            source = sources[name]
            raw = (
                (args.images / name).read_bytes()
                if args.images
                else apple_member(source)
            )
            check(sha(raw) == source["raw_sha256"], name)
            image = normalized(raw)
            check(sha(image) == source["sha256"], name)
            report[name] = inspect(image)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
