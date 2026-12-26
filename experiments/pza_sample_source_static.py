"""Verify the J604 PZA sample base, store inputs and statistics reads."""

import hashlib
import struct

from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs

from bcal_direction import dcp_file
from pza_switch_paths import TEXT
from pza_timing_override import verify
from pza_write_window_static import DIGEST


def register_accesses(decoder, dcp, start, end, registers):
    instructions = list(decoder.disasm(dcp[start:end], start))
    assert len(instructions) * 4 == end - start
    definitions = []
    reads = []
    for insn in instructions:
        read_ids, write_ids = insn.regs_access()
        if registers & {insn.reg_name(reg) for reg in write_ids}:
            definitions.append(insn.address)
        if insn.mnemonic.startswith("ld") and registers & {
            insn.reg_name(reg) for reg in read_ids
        }:
            reads.append(insn.address)
    return definitions, reads


def verify_sample_slice(decoder, dcp):
    verify(
        dcp,
        {
            0x2C8DE4: "mov x27, x0",
            0x2C8DE8: "mov x20, x1",
            0x2C9328: "str x27, [sp, #0x20]",
            0x2C9438: "ldr x27, [sp, #0x20]",
            0x2C96AC: "mul w25, w10, w9",
            0x2C96B0: "ldrb w9, [x27, #0x19e]",
            0x2C96B8: "add x23, x27, #0xf9c",
            0x2C96BC: "add w28, w25, w9",
            0x2C96CC: "mul w24, w28, w19",
            0x2C9710: "add x8, x26, x24",
            0x2C9714: "ldrh w9, [x23, x8, lsl #1]",
            0x2C9738: "ldrh w8, [x23, x8]",
            0x2C9828: "ldrb w8, [x27, #0x19e]",
            0x2C9834: "cbz w8, #0x2c991c",
            0x2C9838: "add w24, w24, w25",
            0x2C9858: "add x9, x27, x24",
            0x2C985C: "add x11, x27, #1",
            0x2C9860: "ldrh w10, [x23, x9, lsl #1]",
            0x2C9864: "cmp x11, w8, uxtb",
            0x2C9868: "bfxil w22, w10, #0, #0xd",
            0x2C986C: "b.hs #0x2c988c",
            0x2C987C: "add x9, x9, #2",
            0x2C9880: "ldrh w9, [x23, x9]",
            0x2C9884: "bfi w22, w9, #0x10, #0xd",
            0x2C988C: "and w22, w22, #0xe000ffff",
            0x2C9898: "ldr w10, [x20, #0xc]",
            0x2C98B0: "str w22, [x11, w9, uxtw]",
            0x2C98F0: "add x27, x27, #2",
            0x2C9938: "and w22, w22, #0xe000e000",
            0x2C9958: "str w22, [x10, w8, uxtw]",
            0x2C99B4: "b.lo #0x2c96c8",
        },
    )
    defs, _ = register_accesses(decoder, dcp, 0x2C8DA0, 0x2C96B8, {"w27", "x27"})
    assert defs == [0x2C8DE4, 0x2C9330, 0x2C9388, 0x2C93A8, 0x2C942C, 0x2C9438]
    assert register_accesses(decoder, dcp, 0x2C96B4, 0x2C99B8, {"w23", "x23"}) == (
        [0x2C96B8],
        [0x2C9714, 0x2C9738, 0x2C9860, 0x2C9880],
    )
    assert register_accesses(decoder, dcp, 0x2C96B4, 0x2C99B8, {"w22", "x22"}) == (
        [0x2C96B4, 0x2C9868, 0x2C9884, 0x2C988C, 0x2C9938],
        [],
    )


def verify_statistics_slice(decoder, dcp):
    verify(
        dcp,
        {
            0x2CB28C: "bl #0x2cb678",
            0x2CB6AC: "mov x20, x0",
            0x2CCB4C: "b.ne #0x2ccbc8",
            0x2CCBC4: "b #0x2ccc80",
            0x2CCC80: "ldrb w8, [x20, #0x1d0]",
            0x2CCD38: "ldrb w16, [x20, #0x19e]",
            0x2CCD64: "mul w1, w0, w17",
            0x2CCD7C: "add w1, w16, w1, uxtb",
            0x2CCD8C: "add x14, x20, #0xf9c",
            0x2CCDB4: "madd w6, w1, w11, w0",
            0x2CCDDC: "ldrh w26, [x14, x25, lsl #1]",
            0x2CCE04: "ldrh w25, [x14, x25]",
            0x2CCFF4: "str w2, [x9, w10, uxtw]",
            0x2CD040: "str w2, [x9, w10, uxtw]",
        },
    )
    assert register_accesses(decoder, dcp, 0x2CCD8C, 0x2CCF64, {"w14", "x14"}) == (
        [0x2CCD8C],
        [0x2CCDDC, 0x2CCE04],
    )
    defs, _ = register_accesses(decoder, dcp, 0x2CB678, 0x2CCD90, {"w20", "x20"})
    assert defs == [0x2CB6AC]
    # Direct B/BL references only. The result does not enumerate computed calls.
    for target, expected in {
        0x2C8DA0: [0x2C81F4, 0x2CF474],
        0x2CB678: [0x2CB28C],
    }.items():
        refs = []
        for pc in range(0, TEXT, 4):
            (word,) = struct.unpack_from("<I", dcp, pc)
            if (
                word & 0x7C000000 == 0x14000000
                and (pc + (word << 2) - target) & 0xFFFFFFF == 0
            ):
                refs.append(pc)
        assert refs == expected, (hex(target), refs)


def verify_copy_gate(dcp):
    verify(
        dcp,
        {
            0x1B759C: "madd w8, w9, w8, w10",
            0x1B75A8: "udiv w9, w9, w8",
            0x1B75B0: "str w9, [sp, #0x118]",
            0x2D7CF0: "ldr w10, [x1, #0x118]",
            0x2D7CF4: "mul w8, w8, w9",
            0x2D7CF8: "cmp w10, w8",
            0x2D7FF4: "madd w8, w10, w9, w8",
            0x2D802C: "ldr w11, [x1, #0x118]",
            0x2D8034: "mul w8, w8, w11",
            0x2D803C: "lsl w8, w8, #1",
            0x2D80D4: "cbz w8, #0x2d8108",
            0x2D80FC: "mov x1, x4",
            0x2D8100: "add x0, x8, #0xf9c",
            0x2D8104: "bl #0x59fc",
            0x2D8118: "str w10, [x9, #0x20]",
            0x2D8120: "strb w10, [x9, #0x1d0]",
            0x2D856C: "add x0, x19, #0xc4",
            0x2D8570: "mov w1, #0x110",
            0x2D8580: "mov w10, #0x1c60",
            0x2D8584: "add x9, x19, #0xf9c",
            0x2D8588: "movk w10, #1, lsl #16",
            0x2D8594: "str q0, [x9, x11]",
            0x2D8598: "subs x10, x10, #8",
            0x2CBD74: "ldr x8, [x20, #0x68]",
            0x2CBD7C: "ldr w23, [x8, #0x28]",
            0x2CC124: "add x22, x20, #0x2a4",
            0x2CC128: "add w26, w23, #0xf9c",
            0x2CC148: "str w2, [x8, w9, uxtw]",
        },
    )
    assert 2 * (4 + 1 * 2) * (36 * 56) == 24192
    assert 0xF9C + 2 * 0x11C60 == 0x2485C


def verify_explicit_sample_offsets(decoder, dcp):
    start, end = 0x2C587C, 0x2D8F50
    decoder.skipdata = True
    offsets = [
        pc for pc, _, mnemonic, args in decoder.disasm_lite(dcp[start:end], start)
        if mnemonic == "add" and args.endswith(", #0xf9c")
    ]
    assert offsets == [0x2C96B8, 0x2CC128, 0x2CCD8C, 0x2D8100, 0x2D8584]


def verify_reload_order(dcp):
    verify(
        dcp,
        {
            0x2C81E0: "mov x19, x1",
            0x2C81E4: "mov x20, x0",
            0x2C81EC: "mov x0, x20",
            0x2C81F0: "mov x1, x19",
            0x2C81F4: "bl #0x2c8da0",
            0x2CF1A8: "tbnz w21, #0, #0x2cf3ec",
            0x2CF468: "tbz w8, #1, #0x2cf3c8",
            0x2CF46C: "mov x0, x19",
            0x2CF470: "mov x1, x20",
            0x2CF474: "bl #0x2c8da0",
            0x2CF47C: "and w8, w8, #0xfffffffd",
            0x290318: "cbz w0, #0x29037c",
            0x290344: "tbnz w0, #0, #0x29037c",
            0x290350: "bl #0x27f8e8",
            0x2CB308: "mov w2, #2",
            0x2CB320: "blraa x8, x16",
            0x2CB328: "strb w19, [x20, #0xc0]",
        },
    )


def main():
    firmware = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(firmware).hexdigest() == DIGEST
    dcp = firmware[4096:]
    decoder = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    decoder.detail = True
    verify_sample_slice(decoder, dcp)
    verify_statistics_slice(decoder, dcp)
    verify_copy_gate(dcp)
    verify_explicit_sample_offsets(decoder, dcp)
    verify_reload_order(dcp)
    print("J604 PZA and statistics read the same inline BCAL sample bank")


if __name__ == "__main__":
    main()
