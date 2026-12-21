"""Trace BLM bulk writer arguments without invoking the display or running firmware.

Only the BLM text range and two DCP helpers pinned below. Report logical
stream offsets. Do not infer a runtime map or invent lengths for dynamic data.
"""

import json
import struct
from collections import Counter

from factory_bcal import check, local_record, payload, split_adcl
from lac_read import validate
from pza_indirect_inputs import release_profiles
from pza_timing_override import code, verify, word

BULK = 0x1A3A7C
DIRECT = 0x1A3CA8
START, END = 0x2C587C, 0x2D8F50


def callers(d):
    """Scan aligned B/BL encodings even across disassembler gaps."""
    hits = {}
    for p in range(START, END, 4):
        instr = word(d, p)
        if instr & 0x7C000000 != 0x14000000:
            continue
        dest = p + 4 * (((instr & 0x3FFFFFF) ^ 0x2000000) - 0x2000000)
        if dest in (BULK, DIRECT):
            hits[p] = dest
    return hits


def frame_properties(d):
    """Connect the three single-word BLM frame updates to registered inputs."""
    check(word(d, 0x87B428) == 0x2D82E4, "frame slot")
    labels = {}
    for index, method, site, target, name in [
        (245, 0x2D04C0, 0x2D04DC, 0x2D0DA8, "BLMAHOutputLogEnable"),
        (199, 0x2D04E8, 0x2D0504, 0x2D0D28, "BLMAHOutputFreq"),
        (246, 0x2D0530, 0x2D0550, 0x2D0CB4, "BLMAHStatsLogEnable"),
    ]:
        ptr = word(d, 0x870E78 + 8 * (index - 301))
        check(d.startswith(name.encode() + b"\0", ptr), name)
        verify(
            d,
            {
                method: "adrp x16, #0x2d0000",
                method + 4: f"add x16, x16, #{target & 4095:#x}",
                site: f"mov w1, #{index:#x}",
            },
        )
        labels[index] = [name, hex(target)]
    verify(
        d,
        {
            0x2D0DC8: "ldrb w9, [x1, #0x40]",
            0x2D0DD4: "orr w8, w8, w9, lsl #3",
            0x2D0DE0: "strb w8, [x0, #0xa0]",
            0x2D0DE8: "mov w9, #0x10",
            0x2D0DF8: "str w8, [x0, #0x20]",
            0x2D0D48: "tbnz w8, #3, #0x2d0d58",
            0x2D0D50: "strb w8, [x0, #0xa1]",
            0x2D0CD4: "ldrb w9, [x1, #0x40]",
            0x2D0CE0: "and w8, w8, #0xfe",
            0x2D0CE4: "orr w8, w8, w9",
            0x2D0CEC: "mov w9, #0x20",
            0x2D0CF0: "strb w8, [x0, #0xa0]",
            0x2D0D00: "str w8, [x0, #0x20]",
            0x2D8344: "tbz w8, #4, #0x2d83c4",
            0x2D8378: "ldrb w9, [x19, #0xa0]",
            0x2D837C: "bfxil w8, w9, #3, #1",
            0x2D838C: "tbz w8, #3, #0x2d83b8",
            0x2D8394: "ldrb w9, [x19, #0xa1]",
            0x2D83C4: "tbz w8, #5, #0x2d8410",
            0x2D83F4: "ldrb w9, [x19, #0xa0]",
            0x2D83F8: "bfi w8, w9, #5, #1",
        },
    )
    return labels


def inspect(d):
    # Stream base adjustment, optional deferred path, and direct store stride.
    verify(
        d,
        {
            0x1A3AA0: "ldr w8, [x21, #8]",
            0x1A3AAC: "add w22, w8, w1",
            0x1A3AC4: "add x19, x22, x3, lsl #2",
            0x1A3ADC: "tbnz w8, #0, #0x1a3b48",
            0x1A3AE0: "ldr x19, [x21, #0x10]",
            0x1A3AE4: "cbz x19, #0x1a3b48",
            0x1A3B10: "stp w22, w20, [sp, #0x10]",
            0x1A3B54: "mov w2, w22",
            0x1A3B78: "b #0x1a3ca8",
            0x1A3C24: "bl #0x201504",
            0x1A3CC8: "and w8, w2, #0xfffffffc",
            0x1A3CCC: "add x22, x0, x8",
            0x1A3D0C: "str w10, [x22], #4",
            0x1A3D10: "subs w8, w8, #1",
            0x1A3D14: "b.ne #0x1a3cf8",
            0x2C8DC8: "ldrb w8, [x0, #0x1d0]",
            0x2C8DD0: "b.ne #0x2c99b8",
            0x2C8DE4: "mov x27, x0",
            0x2C96B8: "add x23, x27, #0xf9c",
            0x2C9828: "ldrb w8, [x27, #0x19e]",
            0x2C9834: "cbz w8, #0x2c991c",
            0x2C9860: "ldrh w10, [x23, x9, lsl #1]",
            0x2C98B0: "str w22, [x11, w9, uxtw]",
            0x2C98B4: "ldr x0, [x20, #0x18]",
            0x2C9938: "and w22, w22, #0xe000e000",
            0x2C9958: "str w22, [x10, w8, uxtw]",
            0x2CF474: "bl #0x2c8da0",
            0x2CF494: "bl #0x2cf4b0",
            0x2CF3DC: "bl #0x2c99e0",
            0x2C8210: "b #0x2c99e0",
        },
    )
    hits = callers(d)
    check(not any(0x2C8DA0 <= p < 0x2C99E0 for p in hits), "bulk PZA caller")
    calls = {}

    def record(pc, group, start, words, helper=BULK):
        check(pc not in calls and hits[pc] == helper, hex(pc))
        check(start % 4 == 0, "word alignment")
        calls[pc] = [group, hex(start), words]

    # RXTK block 96. Match header version and three distinct axis sources.
    verify(
        d,
        {
            0x1BB4B4: "mov w8, #2",
            0x1BB4BC: "str w8, [sp, #0x1c]",
            0x1BB568: "ldr w11, [x11]",
            0x1BB56C: "str w11, [sp, #0x24]",
            0x1BB7B0: "add x20, sp, #0x1c",
            0x1BB7C0: "add x1, x20, #0x4c",
            0x1BB7C4: "mov w2, #6",
            0x1BB7CC: "bl #0x1b6500",
            0x1B6538: "ldr w11, [x9], #4",
            0x1B6544: "str w11, [x1, x8, lsl #2]",
            0x1BBA54: "add x1, sp, #0x1c",
            0x1BBA58: "mov w0, #0x60",
            0x1BBA5C: "mov w2, #0x374",
            0x1BBA60: "blraaz x8",
            0x1BBA70: "adrp x3, #0x827000",
            0x1BBA78: "add x3, x3, #0xbce",
            0x2D0328: "mov w8, #0x60",
            0x2D034C: "mov w8, #0x374",
            0x2D0398: "adrp x16, #0x2d1000",
            0x2D039C: "add x16, x16, #0xc4c",
            0x2D03A4: "stp xzr, x16, [x21, #0x40]",
            0x2D1C5C: "ldr w8, [x1]",
            0x2D1C60: "sub w8, w8, #1",
            0x2D1C64: "cmp w8, #1",
            0x2D1C68: "b.hi #0x2d1c90",
            0x2D1C6C: "add x8, x0, #0x2c, lsl #12",
            0x2D1C70: "add x8, x8, #0x550",
            0x2D1C78: "strb w9, [x8]",
            0x2D1C80: "add x0, x8, #0x554",
            0x2D1C84: "mov w2, #0x374",
            0x2D1C88: "bl #0x59fc",
            0x2D1C98: "mov w1, #0x378",
            0x2D1C9C: "bl #0x57c0",
            0x2C8280: "add x8, x0, #0x2b, lsl #12",
            0x2C8290: "add x26, x8, #0xe78",
            0x2C8294: "ldrb w8, [x0, #0x1d0]",
            0x2C82B8: "mov w11, #0x34",
            0x2C82BC: "mul w11, w8, w11",
            0x2C82CC: "add w10, w11, w8, lsl #3",
            0x2C8518: "mov w28, #0x4010",
            0x2C8520: "movk w28, #0x6b, lsl #16",
            0x2C8560: "str w21, [x9, w8, uxtw]",
            0x2C8694: "mov w28, #0x4010",
            0x2C8698: "movk w28, #0x6b, lsl #16",
            0x2C872C: "ldrb w8, [x26, #0x6d8]",
            0x2C8734: "b.ne #0x2c8810",
            0x2C8738: "ldr w8, [x26, #0x6dc]",
            0x2C8740: "b.eq #0x2c8a9c",
            0x2C8820: "ldrb w11, [x20, #0x1d0]",
            0x2C882C: "cmp w11, #0",
            0x2C886C: "and w12, w10, #0x7fff",
            0x2C8850: "ldrh w10, [x20, #0xc4]",
            0x2C8888: "ldr s19, [x10, #0x8ec]",
            0x2C889C: "fcsel s19, s20, s19, ne",
            0x2C8978: "fmul s21, s19, s21",
            0x2C8AA0: "movi v0.2s, #0x30, lsl #24",
            0x2C8AA8: "add x9, x20, #0x2c, lsl #12",
            0x2C8AB0: "mov w10, #6",
            0x2C8AAC: "add x9, x9, #0x5a0",
            0x2C8AE8: "ldr s1, [x9, x8, lsl #2]",
            0x2C8AEC: "ucvtf s1, s1",
            0x2C8AF0: "fmul s1, s1, s0",
            0x2C8B04: "ldr w9, [x26, #0x6e4]",
            0x2C8B14: "and w11, w9, #0x7fff",
            0x2C8B34: "fmul s2, s2, s1",
            0x2C8B08: "fmov d0, #0.50000000",
            0x2C8B38: "fcvt d2, s2",
            0x2C8B3C: "fadd d2, d2, d0",
            0x2C8B40: "fcvtzu w15, d2",
            0x2C8B44: "str w15, [x10, x8, lsl #2]",
            0x2C8B48: "str w15, [x11, x8, lsl #2]",
            0x2C8B84: "cmp x8, #6",
            0x2C8BB0: "add x2, sp, #0xa0",
            0x2C8BEC: "add x2, sp, #0x58",
            0x2C8C8C: "add w8, w8, w28",
            0x2C8C94: "ldr w20, [x9, w8, uxtw]",
            0x2C8CA8: "add x0, x0, #0x14c",
            0x2C8CD0: "add x0, x0, #0x74",
            0x2C8D00: "and w9, w20, #0xff9fffff",
            0x2C8D08: "orr w9, w9, w8, lsl #21",
            0x2C8D0C: "orr w2, w9, w8, lsl #22",
            0x2C8D14: "add w1, w10, w28",
            0x2C8D1C: "str w2, [x8, w9, uxtw]",
            0x2C8E94: "add x21, x27, #0xc4",
            0x2C8F14: "and w2, w9, #0x7fff",
            0x2C8F04: "ldrh w9, [x21]",
            0x2C8F0C: "mov w22, #0x42c4",
            0x2C8F10: "movk w22, #0x6b, lsl #16",
            0x2C8F20: "str w2, [x8, w9, uxtw]",
        },
    )
    check(d.startswith(b"Parser i: set RXTK data succeeded", 0x827BCE), "parser")
    check(d.startswith(b"iomfb_blm_row_x_talk_enable\0", 0x83F14C), "row key")
    check(d.startswith(b"iomfb_blm_single_phase_mode_disable\0", 0x83F074), "phase key")
    check(d.startswith(b"write_row_x_talk_reg_config", 0x83F18C), "RXTK label")
    check(struct.unpack_from("<f", d, 0x39A8EC)[0] == 13860, "shared default")
    for label, start, end, base_reg in [
        ("RXTK_v1", 0x2C874C, 0x2C87EC, 21),
        ("RXTK_default", 0x2C89D8, 0x2C8A68, 21),
        ("RXTK_v2", 0x2C8B8C, 0x2C8C0C, 22),
    ]:
        block = code(d, start, end)
        check(
            ("mov", f"w{base_reg}, #0x56a0") in block.values()
            and ("movk", f"w{base_reg}, #0x6b, lsl #16") in block.values(),
            label,
        )
        points = [p for p in hits if start <= p < end]
        check(len(points) == 6, label)
        for i, (delta, pc) in enumerate(zip([92, 116, 140, 24, 48, 72], points)):
            prev = points[i - 1] + 4 if i else start
            src = list(code(d, prev, pc).values())
            check(("add", f"w1, w{base_reg}, #{delta:#x}") in src, hex(pc))
            if label == "RXTK_v1":
                key = 0x710 if i < 3 else 0x714
                minus = i % 3 == 2
                check(
                    ("ldr", f"w{8 if minus else 3}, [x26, #{key:#x}]") in src, hex(pc)
                )
                if minus:
                    check(("sub", "w3, w8, #1") in src, hex(pc))
                length = f"block96+{hex(0x2BE78 + key - 0x2C554)}" + (
                    " - 1" if minus else ""
                )
            else:
                length = (6, 6, 5)[i % 3]
                check(("mov", f"w3, #{length}") in src, hex(pc))
            record(pc, label, 0x6B56A0 + delta, length)

    # Resolve the dynamic shared memory base via the resource descriptor.
    verify(
        d,
        {
            0x324F78: "str x22, [x8, #0x68]",
            0x2B2E78: "adrp x9, #0x399000",
            0x2B2E84: "ldr d0, [x9, #0x9b0]",
            0x2B2E9C: "str d0, [sp, #0x20]",
            0x2B2EBC: "bl #0x2b2024",
            0x2B2044: "ldp q2, q3, [x1, #0x20]",
            0x2B205C: "stur q2, [x0, #0x28]",
        },
    )
    shared = word(d, 0x3999B0)
    check(shared == 0x7A4000, "BLM base")
    for pc in hits:
        if not (0x2CD000 <= pc < 0x2CE400 or 0x2D8300 <= pc < 0x2D8410):
            continue
        args = list(code(d, pc - 80, pc).values())
        load = ("ldr", f"x8, [x{20 if pc < 0x2D0000 else 19}, #0x68]")
        args = args[len(args) - 1 - args[::-1].index(load) :]
        check(("ldr", "w8, [x8, #0x28]") in args, hex(pc))
        (add,) = [r for op, r in args if op == "add" and r.startswith("w1, w8, ")]
        term = add.split(", ")[-1]
        if term.startswith("#"):
            rel = int(term[1:], 0)
        else:
            definition = next(
                r
                for op, r in reversed(args)
                if op == "mov" and r.startswith(term + ", #")
            )
            rel = int(definition.split("#")[1], 0)
        (length,) = [
            int(r.split("#")[1], 0)
            for op, r in args
            if op == "mov" and r.startswith("w3, #")
        ]
        record(pc, "M3_shared", shared + rel, length)

    verify(
        d,
        {
            0x2C9CA4: "mov w1, #0x8000",
            0x2C9CAC: "movk w1, #0x6e, lsl #16",
            0x2C9CB0: "mov w3, #0xc8",
            0x2CF53C: "mov w23, #0x4bb0",
            0x2CF540: "movk w23, #0x6b, lsl #16",
            0x2CF5BC: "tbz w21, #0, #0x2cf604",
            0x2CF5D4: "add w2, w8, #0x88",
            0x2CF5F4: "add w2, w8, w23",
            0x2CF60C: "add w1, w23, #0x88",
            0x2CF624: "mov w1, #0x4bb0",
            0x2CF628: "movk w1, #0x6b, lsl #16",
            0x2CF6BC: "add w2, w8, #0xcc",
            0x2CF6E0: "add w2, w8, #0x44",
            0x2CF6F8: "add w1, w23, #0xcc",
            0x2CF710: "add w1, w23, #0x44",
            0x2CF814: "mov w22, #0x4bb0",
            0x2CF818: "movk w22, #0x6b, lsl #16",
            0x2CF82C: "add w2, w8, #0x110",
            0x2CF830: "mov w4, #0x144",
        },
    )
    record(0x2C9CB4, "LUS", 0x6E8000, 200)
    for pc, twin, delta in [
        (0x2CF614, 0x2CF5DC, 136),
        (0x2CF62C, 0x2CF5FC, 0),
        (0x2CF700, 0x2CF6C4, 204),
        (0x2CF714, 0x2CF6E8, 68),
    ]:
        record(pc, "temperature_axis", 0x6B4BB0 + delta, "axis count")
        record(twin, "temperature_axis", 0x6B4BB0 + delta, "axis count", DIRECT)
    record(0x2CF83C, "temperature_grid", 0x6B4CC0, 324, DIRECT)
    check(hits.keys() == calls.keys(), "unreviewed call")
    # The comparison is of literal offsets before any runtime stream bias.
    protected = [
        (0x6B4010, 0x6B4014),
        (0x6B42C4, 0x6B42C8),
        (0x6B44C8, 0x6B454C),
        (0x6B8800, 0x6BE680),
        (0x6C0B40, 0x6D4640),
    ]
    for pc, (_, address, count) in calls.items():
        first = int(address, 16)
        # Unknown lengths: only check the starting offset.
        last = first + 4 * (count if isinstance(count, int) else 1)
        check(all(last <= lo or first >= hi for lo, hi in protected), hex(pc))
    selected = (
        "BLMAHOutputLogEnable",
        "BLMAHStatsLogEnable",
        "enableLAC",
        "enableBLMSloper",
    )
    record_bytes, flags = local_record(extra_flags=selected)
    parts = split_adcl(payload(record_bytes))
    return {
        "frame_properties": frame_properties(d),
        "panel_registry_flags_observed": {k: flags[k] for k in selected},
        "panel_matched_ADCL_top_level_counts": {
            key.decode(): len(v) for key, v in parts.items()
        },
        "staged_kernel_profiles": release_profiles([47, 96]),
        "RXTK": {
            "payload_version_in_parser_0x1bb44c": word(d, 0x1BB4B4) >> 5 & 0xFFFF,
            "scale_at_payload_relative": "0x8",
            "six_words_at_payload_relative": "0x4c",
            "axis_destinations": ["0x6b5714", "0x6b56d0"],
            "control_bits": [21, 22],
        },
        "protected_half_open_ranges": [[hex(x), hex(y)] for x, y in protected],
        "model": "Mac16,1",
        "build": "26D5036g",
        "text_half_open": [hex(START), hex(END)],
        "helpers": dict(Counter(hex(v) for v in hits.values())),
        "groups": dict(Counter(v[0] for v in calls.values())),
        "dynamic_count_sites": sum(isinstance(row[2], str) for row in calls.values()),
        "site_to_group_stream_offset_word_count": {
            hex(p): calls[p] for p in sorted(calls)
        },
    }


if __name__ == "__main__":
    print(json.dumps(inspect(validate()[4096:]), indent=2))
