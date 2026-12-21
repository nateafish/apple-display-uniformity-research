"""Read the two independent mapper controls in the 2020 Pro Display XDR OTA.

Offsets are in the decoded 8051 or Thumb program. This checks public package
members and never invokes a firmware command or touches display state.
"""

import argparse
import hashlib
import json
import struct
import zipfile
from pathlib import Path

from lac_read import check
from pza_hw_control import instructions, sites

ROOT = "Accessories/"
BL = ROOT + "BaobabFirmware/BL/Customer/BL_DmemImem.bin"
BUNDLE = ROOT + "BaobabFirmware/Customer/X1063_TCON_BUNDLE_6_88_57.bin"
CABAL = ROOT + "CabalFirmware/Customer/cabal_fw.bin"
OTA = "06d97ebbba630a52a0e29bed81b8fcd76583d3dbdc0ff071b22922d0ccda2fc6"


def show_bytes(program, expected):
    result = {}
    for pc, raw in expected.items():
        sequence = bytes.fromhex(raw)
        check(program[pc : pc + len(sequence)] == sequence, f"8051 bytes at {pc:#x}")
        result[hex(pc)] = sequence.hex(" ")
    return result


def backlight(blob, bundle):
    size, data_size = struct.unpack_from(">II", blob)
    start = 8 + data_size
    program = blob[start:]
    check(
        start == 0x1217
        and size == len(program) == 0x10000
        and program[:3] == bytes.fromhex("02 ac4e"),
        "8051 image header and reset",
    )
    check(
        all(bundle[i : i + size] == program for i in (0x180000, 0x780000)),
        "bundled IMEM copies",
    )
    locations = show_bytes(
        program,
        {
            # R7 is either 0 or 1. INC R7 separates the two observed calls.
            0x9C6E: "7f00 12e6ab 0f 12e6ab",
            # MOV DPTR,#0x251b/0x253c, MOVX, ORL A,#8, MOVX.
            0xE6AB: "157e a87e a607 a87e e6 fd 7005",
            0xE6B7: "90251b 8007 edb40107 90253c e0 4408 f0",
            # Selector 0/1 has independent bit masks. The other argument
            # selects the destination register before the MOVX write.
            0x3C01: "12d8a7",
            0x410C: "12d8a7",
            0xD8A7: "157e a87e a605 157e a87e a607",
            0xD8BE: "90251b 8018 ee6401 7024 90251b 801b",
            0xD8D8: "90253c e0 4401 f0 800b",
            0xD8E5: "90253c e0 4402 f0",
            # Reset clears bit 3 on each register before setting other bits.
            0x742B: "90251b e0 54f7 f0 e0 54cf f0 e0 4420 f0",
            0x743A: "90253c e0 54f7 f0 e0 54cf f0 e0 4420 f0",
        },
    )
    return {
        "8051_IMEM_copies_in_bundle": ["0x180000", "0x780000"],
        "8051_IMEM_sha256": hashlib.sha256(program).hexdigest(),
        "selected_hardware_bytes_at_control": ["0x251b", "0x253c"],
        "separate_or_masks": [1, 2, 8],
        "instruction_bytes": locations,
    }


def cabal(blob):
    size, data_size = struct.unpack_from(">II", blob)
    start = 8 + data_size
    program = blob[start:]
    check(
        start == 0xFFEC
        and size == len(program) == 0xBC30
        and struct.unpack_from("<II", program) == (0x1031A8, 0x1D5),
        "Cabal image header and reset",
    )
    reader = instructions(program, 0x4C50, 0x4E2C)
    reader.update(instructions(program, 0x4FB8, 0x4FD2))
    base = sites(
        reader,
        {
            0x4C52: "movw sb, #8",
            0x4C60: "movt sb, #0x4800",
            0x4C88: "and r0, r6, #0xf",
            0x4C90: "tbh [pc, r0, lsl #1]",
            0x4FB8: "ldr.w r6, [r4, #0x128]",
            0x4FCE: "beq.w #0x4c88",
        },
    )
    targets = [0x4C94 + 2 * i for i in struct.unpack_from("<9H", program, 0x4C94)]
    check(targets[1:5] == [0x4CA8, 0x4CF8, 0x4D30, 0x4D74], "command table")
    cases = {}
    for case, string, pc, value in (
        (1, 0xA990, 0x4CBA, 0x34),
        (2, 0xA95A, 0x4D0A, 0x14),
    ):
        label = program[string : program.index(0, string)].decode()
        check("Disable Trinity" in label, "message")
        tag = "and bypass" if case == 1 else "without bypassing"
        check(tag + " 3x3" in label, "3x3 switch")
        cases[case] = {
            "jump_table_target": hex(targets[case]),
            "label": label,
            "written": hex(value),
            "instructions": sites(
                reader,
                {
                    pc: f"movw r0, #{string:#x}",
                    pc + 6: "movt r0, #0",
                    pc + 10: "bl #0x3e8",
                    pc + 18: f"movs r0, #{value:#x}",
                    pc + 20: "str.w r0, [sb]",
                },
            ),
        }
    restore = sites(
        reader,
        {
            0x4D5E: "str r0, [r1, #0x34]",
            0x4D62: "orr r0, r0, #0x20000000",
            0x4D6A: "orr r0, r0, #0x80000000",
            0x4D9A: "movs r0, #4",
            0x4D9C: "str.w r0, [sb]",
            0x4DAE: "bic r0, r0, #0x20000000",
            0x4DB6: "bic r0, r0, #0x80000000",
        },
    )
    return {
        "Trinity_and_3x3_control_word": "0x48000008",
        "dispatch": base,
        "cases": cases,
        "separate_disable_Cabal_and_restore_both": restore,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Apple Pro Display XDR 1D14 OTA ZIP")
    args = parser.parse_args()
    with args.archive.open("rb") as file:
        check(hashlib.file_digest(file, "sha256").hexdigest() == OTA, "1D14 OTA digest")
    with zipfile.ZipFile(args.archive) as archive:
        result = {
            "backlight": backlight(archive.read(BL), archive.read(BUNDLE)),
            "cabal": cabal(archive.read(CABAL)),
        }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
