"""Verify the J604 output word, receiver boundary, and board BLTS source."""

import argparse
import hashlib
import json
import runpy
import struct
from pathlib import Path

from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs
from lac_read import check, validate
from pza_timing_override import verify


def current_word(dcp):
    start, end = 0x2C96B4, 0x2C99B8
    decoder = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    decoder.detail = True
    instructions = list(decoder.disasm(dcp[start:end], start))
    check(len(instructions) * 4 == end - start, "decode complete zone loop")
    definitions = {}
    for ins in instructions:
        _, writes = ins.regs_access()
        if any(ins.reg_name(reg) in {"w22", "x22"} for reg in writes):
            definitions[ins.address] = f"{ins.mnemonic} {ins.op_str}"
    check(
        definitions
        == {
            0x2C96B4: "mov w22, wzr",
            0x2C9868: "bfxil w22, w10, #0, #0xd",
            0x2C9884: "bfi w22, w9, #0x10, #0xd",
            0x2C988C: "and w22, w22, #0xe000ffff",
            0x2C9938: "and w22, w22, #0xe000e000",
        },
        "check all definitions of the packed word register",
    )
    return {hex(pc): text for pc, text in definitions.items()}


def pinned(dcp):
    sites = {
        0x2C9834: "cbz w8, #0x2c991c",
        0x2C98B0: "str w22, [x11, w9, uxtw]",
        0x2C9958: "str w22, [x10, w8, uxtw]",
        0x2D78CC: "casa x11, x10, [x19]",
        0x2D7908: "bl #0x2d7958",
        0x2D7934: "casl x10, x8, [x19]",
        0x2D7964: "ldr x6, [x9, #0x48]",
        0x2D7968: "ldr x0, [x9, #0x60]",
        0x2D7F4C: "add x11, x1, #0xe4",
        0x2D7F80: "add x12, x1, #0xf2",
        0x2D7FB4: "add x13, x1, #0xfe",
        0x2D8000: "str x11, [x15, #0x1a0]",
        0x2C932C: "add x24, x27, #0x1a0",
        0x2C9444: "add x19, x27, #0x1ae",
        0x2C9554: "add x19, x27, #0x1ba",
        0x2CF474: "bl #0x2c8da0",
        0x2CF480: "str w8, [x19, #0x20]",
        0x320FE8: "cmp w0, #2",
        0x3210EC: "str x0, [x19, #0x3d98]",
        0x32252C: "cmp w0, #3",
        0x32257C: "str x0, [x19, #0x3da0]",
        0x2CFB28: "bl #0x1dc618",
        0x2E6AAC: "mov w8, #0x18",
        0x2E6ACC: "mov w8, #0x20",
        0x2E6B3C: "bl #0x1dc618",
        0x2E398C: "add w8, w8, #0x448, lsl #12",
        0x2E3990: "add w1, w8, #0x104",
        0x1B68C0: "ldr w1, [x3, #4]",
        0x1B68D0: "b #0x1bb254",
        0x1BB26C: "cmp w1, #0x30, lsl #12",
        0x1BB2A4: "mov w9, #1",
        0x1BB2EC: "ldrh w11, [x10], #2",
        0x1BB3E4: "mov w0, #0x46",
        0x2D0270: "mov w8, #0x46",
        0x2D02EC: "stp xzr, x16, [x21, #0x40]",
        0x2D02F0: "stp xzr, xzr, [x21, #0x50]",
        0x2D2364: "cbz w0, #0x2d23f4",
        0x2D236C: "cmp w8, #1",
        0x2D23EC: "strb w8, [x22, #0x4d0]",
        0x2D8604: "add x0, x8, #0x3b0",
        0x2D8608: "mov w1, #0x1a0",
        0x2D860C: "bl #0x57c0",
        0x2CCB3C: "ldrb w8, [x24, #0x660]",
        0x2CCB4C: "b.ne #0x2ccbc8",
        0x2D8B68: "cmp w0, #5",
        0x2D8B70: "movk w9, #0x1e, lsl #16",
        0x2D8B80: "add w10, w9, #0x81",
        0x2D8B94: "movk w11, #0x189, lsl #16",
        0x2D8CF4: "add x8, x8, #0x5b8",
        0x2D8CA0: "add x8, x8, #0x5e4",
        0x2D8C0C: "add x8, x8, #0x610",
    }
    verify(dcp, sites)
    return {hex(pc): ins for pc, ins in sites.items()}


def compare_board_blts(dcp):
    script = Path(__file__).resolve().parents[1] / "scripts/compare-public-j604-dven.py"
    tool = runpy.run_path(str(script))
    build = "26D5036g"
    asset, _ = tool["identify"](build)
    data = asset[23:]
    offset = 12
    blocks = []
    while offset < len(data):
        tag, version, words = struct.unpack_from("<4sII", data, offset)
        end = offset + words * 4
        if tag[::-1] == b"BLTS":
            blocks.append((version, data[offset + 12 : end]))
        offset = end
    ((version, body),) = blocks
    check(version == 0x20000 and len(body) == 100 and body[-1] == 0, "board BLTS size")
    version_data, *scalars = struct.unpack_from("<HIII", body)
    check(version_data == 5, "board BLTS data version")

    reference = (0x1E445D, 0x1B85F + 0x81, 0x189B694)
    route = ((11, 3, 0x4005B8), (11, 2, 0x4005E4), (10, 3, 0x400610))
    offset = 14
    array_changes = []
    for count, width, base in route:
        built_in = struct.unpack_from(f"<{count}I", dcp, base)
        board = [
            int.from_bytes(body[p : p + width], "little")
            for p in range(offset, offset + count * width, width)
        ]
        offset += count * width
        array_changes.append(sum(a != b for a, b in zip(board, built_in)))
    check(offset == 99, "BLTS data length before padding")
    return {
        "archive": "https://updates.cdn-apple.com/" + tool["BUILDS"][build][0],
        "manifest_member": "Firmware/displaycalibration/J604-dven.im4p",
        "manifest_sha384": hashlib.sha384(asset).hexdigest(),
        "section_version": hex(version),
        "data_version": version_data,
        "scalar_deltas_from_target_5_defaults": [
            a - b for a, b in zip(scalars, reference)
        ],
        "array_differing_items": array_changes,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apple", action="store_true", help="Compare the public J604 dven asset."
    )
    options = parser.parse_args()
    dcp = validate()[4096:]
    result = {
        "build": "26D5036g",
        "current_word_definitions": current_word(dcp),
        "dcp_sites": pinned(dcp),
    }
    if options.apple:
        result["board_blts"] = compare_board_blts(dcp)
    print(json.dumps(result, indent=2))
