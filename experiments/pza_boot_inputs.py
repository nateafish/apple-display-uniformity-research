"""Check alternate inputs to PZA in the staged J604 DCP, without submitting data."""

import collections
import json
import re
import struct

from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs
from lac_read import check, validate
from pza_switch_paths import sites

TEXT_SIZE = 0x38C9FC
ARG_PARSER = 0x19FC0
BLM_START = 0x2C587C
BLM_END = 0x2D8F50


def branches(d, target):
    for index, (word,) in enumerate(struct.iter_unpack("<I", d[:TEXT_SIZE])):
        if (
            word & 0x7C000000 == 0x14000000
            and word & 0x03FFFFFF == (target // 4 - index) & 0x03FFFFFF
        ):
            yield index * 4


def literal(instructions, pc, register, remaining=40):
    """Bounded local x0 provenance. Return unknown at an unresolved definition."""
    while remaining:
        pc -= 4
        remaining -= 1
        mnemonic, operand_string = instructions.get(pc, ("", ""))
        operands = operand_string.split(", ")
        if mnemonic in ("b", "braa", "braaz", "br", "ret", "retab", "pacibsp"):
            break
        if mnemonic in ("bl", "blr", "blraa", "blraaz") and int(register[1:]) < 19:
            break
        if mnemonic in ("ldp", "ldnp") and register in operands[:2]:
            break
        if (
            operands[0] not in (register, "w" + register[1:])
            or mnemonic.startswith("st")
            or mnemonic in ("cmp", "cmn", "tbz", "tbnz", "cbz", "cbnz", "tst")
        ):
            continue
        if mnemonic in ("adr", "adrp"):
            return {int(operands[1][1:], 0)}
        if (
            mnemonic == "add"
            and len(operands) == 3
            and re.fullmatch(r"x[0-9]+", operands[1])
            and operands[2].startswith("#")
        ):
            origin = literal(instructions, pc, operands[1], remaining)
            return {address + int(operands[2][1:], 0) for address in origin}
        if mnemonic == "mov" and re.fullmatch(r"x[0-9]+", operands[1]):
            return literal(instructions, pc, operands[1], remaining)
        if mnemonic == "csel" and all(
            re.fullmatch(r"x[0-9]+", r) for r in operands[1:3]
        ):
            return literal(instructions, pc, operands[1], remaining) | literal(
                instructions, pc, operands[2], remaining
            )
        break
    return set()


def arg_inputs(d):
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    md.skipdata = True
    decoded = {pc: (m, args) for pc, _, m, args in md.disasm_lite(d[:TEXT_SIZE], 0)}
    calls = list(branches(d, ARG_PARSER))
    unresolved = []
    by_name = collections.defaultdict(list)
    for pc in calls:
        names = set()
        # x23 comes from the property table in this shared late-parser loop.
        if pc != 0x281C5C:
            for address in literal(decoded, pc, "x0"):
                if TEXT_SIZE <= address < len(d):
                    key = d[address : address + 145].split(b"\0", 1)[0]
                    if re.fullmatch(rb"[A-Za-z_0-9.-]{1,144}", key):
                        names.add(key.decode())
        if not names:
            unresolved.append(pc)
        for name in sorted(names):
            by_name[name].append(pc)
    check(len(calls) == 304, "direct calls to parser")
    check(
        not any(BLM_START <= pc < BLM_END for pc in unresolved), "BLM call needs review"
    )
    watched = {
        name: offsets
        for name, offsets in by_name.items()
        if name.startswith("iomfb_blm_")
        or any(BLM_START <= pc < BLM_END for pc in offsets)
        or re.search(
            r"2dira|bcal|pza|lacs|current.?offset|zone.?offset|cal_idx|cal_custom", name
        )
    }
    for name, pc in (
        ("disable-tcon-2dira", 0x118FDC),
        ("iomfb_lacs_test", 0x2D070C),
        ("iomfb_cal_idx", 0x28F03C),
        ("iomfb_cal_custom_location", 0x28F074),
    ):
        check(watched[name] == [pc], name)
    return {
        "direct_calls": len(calls),
        "calls_with_literal_candidates": len(calls) - len(unresolved),
        "literal_names": len(by_name),
        "unresolved_calls": list(map(hex, unresolved)),
        "related": {
            name: list(map(hex, offsets)) for name, offsets in sorted(watched.items())
        },
    }


def verify(d, expected):
    observed = sites(d, expected)
    for address, instruction in expected.items():
        check(observed[hex(address)] == instruction, f"review {address:#x}")
    return observed


def alternatives(d):
    check(struct.unpack_from("<I", d, 0x87A8B8 + 0x120)[0] == 0x2C0AAC, "2DIRA slot")
    check(d[0x75B1C1 : 0x75B1C1 + 18] == b"tcon-2dira-enable\0", "TCON gate property")
    return verify(
        d,
        {
            0x11903C: "tbz w20, #0, #0x1190cc",
            0x119040: "mov w24, #0",
            0x119410: "strb w24, [x23, #0xb4]",
            0x119424: "add x1, x1, #0x1c1",
            0x11948C: "blraa x8, x16",
            0x2FC2DC: "ldr x0, [x19, #0x3e20]",
            0x2FC2F8: "mov x17, #0x120",
            0x322108: "str x23, [x19, #0x3e20]",
            0x2C0AB4: "strb w1, [x8, #0xde]",
            0x2C2290: "ldrb w8, [x19, #0xde]",
            0x2C22A0: "mov w9, #0x3ac0",
            0x2C22A4: "movk w9, #8, lsl #16",
            0x2C22B8: "tbz w10, #1, #0x2c2ec4",
            0x2C22C0: "and w2, w10, #0xfffffffc",
            0x2C2E90: "str w2, [x8, w9, uxtw]",
            0x2D0714: "ldr x8, [x19, #0xa8]",
            0x2D0720: "strb w9, [x8, #0x6c8]",
            0x2D34C0: "ldrb w8, [x0, #0x6c8]",
            0x2D3EAC: "ldrb w8, [x21, #0x6c8]",
            0x2D3EBC: "ldrb w8, [x21, #0x5e0]",
            0x2D3F64: "bl #0x2b138c",
        },
    )


def vendor(d):
    check(d[0x75B15D : 0x75B15D + 21] == b"color-accuracy-index\0", "vendor index key")
    return verify(
        d,
        {
            0x2FF180: "add x1, x1, #0x15d",
            0x2FF2A8: "mov w1, #0x12d",
            0x2FF2BC: "strb w0, [x8]",
            0x2FF45C: "mov w22, #0x4e44",
            0x2FF464: "movk w22, #0x5645, lsl #16",
            0x2FF488: "ldr w9, [x24]",
            0x2FF490: "cmp w9, w26",
            0x2FF494: "b.eq #0x2ff544",
            0x2FF4B4: "mov x0, x20",
            0x2FF4C4: "bl #0x1b675c",
            0x2FF594: "mov x0, x20",
            0x2FF5A4: "bl #0x1b675c",
            0x1B69A0: "b #0x1b7304",
            0x1B759C: "madd w8, w9, w8, w10",
            0x1B75E8: "bl #0x1c2478",
            0x1B7604: "mov w0, #0x2f",
            0x1B7610: "blraaz x8",
        },
    )


if __name__ == "__main__":
    data = validate()[4096:]
    print(
        json.dumps(
            {
                "arguments": arg_inputs(data),
                "alternatives": alternatives(data),
                "vendor": vendor(data),
            },
            indent=2,
        )
    )
