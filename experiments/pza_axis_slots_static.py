"""J604 26D5036l: static control flow and layout of the PZA axis and zone slots.

Read only the pinned staged DCP and published aggregate records. Do not run
firmware, emulate a display, inspect the live registry or request calibration.
"""

import hashlib
import json
import struct
from pathlib import Path

from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs

from bcal_direction import dcp_file
from pza_access import decode
from pza_m3 import image
from pza_sample_source_static import register_accesses
from pza_switch_paths import TEXT
from pza_timing_override import code, spans, verify
from pza_write_window_static import DIGEST, GENERATED_CONFIG

ARCHIVE = Path(__file__).resolve().parents[1] / "evidence" / "local"
PACK, END = 0x2C8DA0, 0x2C99E0
BASE, COUNT, NEXT = 0x6B42C4, 0x6B44C8, 0x6B454C
ROW, ACTIVE, FILL, ROW_END = 0x2C9820, 0x2C98B0, 0x2C9958, 0x2C9998
ZERO_EDGE = (0x2C9834, 0x2C991C)


def graph(rows):
    """Ordinary in-function edges. Calls return to the next instruction."""
    edges = {}
    for pc, (op, args) in rows.items():
        if op in {"retab", "brk"}:
            out = set()
        elif op == "b" or op.startswith("b.") or op in {"cbz", "cbnz", "tbz", "tbnz"}:
            out = {int(args.split("#")[-1], 0)}
            if op != "b":
                out.add(pc + 4)
        else:
            assert not op.startswith(("br", "ret", "eret")), (hex(pc), op)
            out = {pc + 4}
        assert out <= rows.keys()
        edges[pc] = out
    return edges


def reachable(edges, start, stop, *, omit=None, skip=None):
    pending, seen = [start], set()
    while pending:
        pc = pending.pop()
        if pc in seen or pc == omit:
            continue
        if pc == stop:
            return True
        seen.add(pc)
        pending.extend(dst for dst in edges[pc] if (pc, dst) != skip)
    return False


def check_path(edges):
    # Removing a mandatory instruction must disconnect the relevant endpoints.
    assert reachable(edges, PACK, ACTIVE) and reachable(edges, PACK, FILL)
    incoming = {pc for pc, ds in edges.items() if ZERO_EDGE[1] in ds}
    assert incoming == {ZERO_EDGE[0], 0x2C9918}
    for sink in (ACTIVE, FILL):
        for pc in (0x2C8F20, 0x2C92F4, 0x2C935C, 0x2C9400, 0x2C9828, 0x2C9834):
            assert not reachable(edges, PACK, sink, omit=pc), (hex(pc), hex(sink))
    # The A==0 edge admits a first fill without any data store. With A>0
    # it is not taken. Bounds failures terminate at BRK, never at ROW_END.
    for sink in (FILL, ROW_END):
        assert reachable(edges, ROW, sink, omit=ACTIVE)
        assert reachable(edges, ROW, sink, skip=ZERO_EDGE)
        for required in (0x2C9860, 0x2C9868, ACTIVE):
            assert not reachable(edges, ROW, sink, omit=required, skip=ZERO_EDGE)
    assert not reachable(edges, ROW, ACTIVE, omit=0x2C9860)
    assert not reachable(edges, ROW, ACTIVE, omit=0x2C9868)
    print("A > 0: every path from the current group to padding or row completion")
    print("passes through the first sample load, low field insert and active store.")


def check_layout(rows, edges):
    # PC of payload store, start relative to 20646, words, loop back-edge.
    # First 8 arrays count down. The next 5 use increasing indices. The
    # last one counts up from -10 by 2. This is a static loop-bound check.
    arrays = [
        (0x2C8F70, 0x034, 12, 0x2C8FA4),
        (0x2C8FF8, 0x064, 11, 0x2C9028),
        (0x2C9054, 0x180, 12, 0x2C9088),
        (0x2C90DC, 0x1C4, 11, 0x2C910C),
        (0x2C9138, 0x1B0, 5, 0x2C916C),
        (0x2C91CC, 0x1F0, 5, 0x2C91FC),
        (0x2C9228, 0x004, 12, 0x2C925C),
        (0x2C9288, 0x090, 60, 0x2C92BC),
        (0x2C935C, 0x208, 6, 0x2C9390),
        (0x2C9400, 0x220, 5, 0x2C9434),
        (0x2C9474, 0x234, 6, 0x2C94A8),
        (0x2C9518, 0x260, 5, 0x2C954C),
        (0x2C9584, 0x24C, 5, 0x2C95B8),
        (0x2C9634, 0x274, 5, 0x2C966C),
    ]
    stores = {0x2C8F20: BASE, 0x2C92F4: COUNT}
    covered = [BASE, COUNT]
    for n, (pc, offset, words, latch) in enumerate(arrays):
        start = min(edges[latch])
        assert start < pc < latch
        assert not reachable(edges, start, latch, omit=pc)
        assert not reachable(edges, PACK, ACTIVE, omit=pc)
        assert rows[pc][0] == "str" and rows[pc][1].startswith("w2, [")
        if n < 8:
            count = f"{words:#x}" if words >= 10 else str(words)
            assert rows[start - 4] == ("mov", f"w25, #{count}")
            assert rows[latch - 4] == ("subs", "x25, x25, #1")
            addr_reg, init_pc, inc_pc = "w24", start - 8, latch - 8
        elif n < 13:
            addr_reg = ("w27", "w27", "w26", "w26", "w25")[n - 8]
            counter = "x25" if n < 10 else "x24"
            assert rows[latch - 4] == ("cmp", f"{counter}, #{words}")
            assert rows[latch - 12] == ("add", f"{counter}, {counter}, #1")
            zero_pc = (0x2C931C, 0x2C93A0, 0x2C943C, 0x2C94B8, 0x2C9550)[n - 8]
            assert rows[zero_pc] == ("mov", f"{counter}, xzr")
            init_pc, inc_pc = start - 4, latch - 8
        else:
            assert rows[start - 4] == ("mov", "x25, #-0xa")
            assert rows[latch - 4] == ("add", "x25, x25, #2")
            assert rows[latch] == ("cbnz", "x25, #0x2c95d8") and words == 5
            addr_reg, init_pc, inc_pc = "w22", start - 8, latch - 12
        if n < 13:
            assert rows[latch][0] == "b.ne"
        imm = f"{offset:#x}" if offset >= 10 else str(offset)
        assert rows[init_pc] == ("add", f"{addr_reg}, w22, #{imm}"), hex(init_pc)
        assert rows[inc_pc] == ("add", f"{addr_reg}, {addr_reg}, #4")
        stores[pc] = BASE + offset
        covered.extend(range(BASE + offset, BASE + offset + 4 * words, 4))
    assert sorted(covered) == list(range(BASE, NEXT, 4))
    assert len(covered) == 162 and (NEXT - COUNT) // 4 == 33
    scalar_and_axis_stores = {
        pc
        for pc, (op, args) in rows.items()
        if 0x2C8F04 <= pc < 0x2C9670 and op.startswith("st") and "[sp" not in args
    }
    assert scalar_and_axis_stores == stores.keys()
    print("162 consecutive words: scalar + 128 fixed words + 33 PZA axis words.")
    return stores


def check_axis(dcp):
    verify(
        dcp,
        {
            # Parser clears a whole descriptor, then decodes A halfwords.
            0x1B733C: "movi v0.2d, #0000000000000000",
            0x1B7368: "stp q0, q0, [sp, #0xe0]",
            0x1B74C8: "ldrb w2, [x9]",
            0x1B74CC: "strb w2, [sp, #0xe2]",
            0x1B74E0: "cmp w2, #6",
            0x1B74E4: "b.hi #0x1b7530",
            0x1B754C: "mov x20, sp",
            0x1B7554: "add x1, x20, #0xe4",
            0x1B7558: "bl #0x1c2478",
            0x1C248C: "cbz x2, #0x1c24cc",
            0x1C24BC: "strh w11, [x1, x8, lsl #1]",
            0x1C24C4: "subs x2, x2, #1",
            0x1C24C8: "b.ne #0x1c2494",
            0x1C24CC: "mov w0, #1",
            # BLM receives a fixed six-halfword axis area and one count.
            0x2D7E60: "ldrb w8, [x1, #0xe2]",
            0x2D7E64: "strb w8, [x0, #0x19e]",
            0x2D7E78: "cmp w8, #6",
            0x2D7E7C: "b.ls #0x2d7f38",
            0x2D7F4C: "add x11, x1, #0xe4",
            0x2D7F50: "cbz w8, #0x2d7f80",
            0x2D7F6C: "cmp w14, w15",
            0x2D7F70: "b.hs #0x2d8074",
            0x2D7FE8: "ldr w14, [x11, #8]",
            0x2D7FEC: "ldr x11, [x11]",
            0x2D7FFC: "str w14, [x15, #0x1a8]",
            0x2D8000: "str x11, [x15, #0x1a0]",
            # All three counts are packed together. A is not an offset.
            0x2C8F0C: "mov w22, #0x42c4",
            0x2C8F10: "movk w22, #0x6b, lsl #16",
            0x2C92C0: "ldrb w24, [x27, #0x19e]",
            0x2C92C4: "ldrb w19, [x27, #0x1ac]",
            0x2C92C8: "mov w9, #0x707",
            0x2C92CC: "ldrb w10, [x27, #0x1b8]",
            0x2C92D0: "orr w8, w24, w19, lsl #8",
            0x2C92D4: "and w8, w8, w9",
            0x2C92DC: "and x23, x10, #7",
            0x2C92E0: "orr w2, w8, w23, lsl #16",
            0x2C92EC: "add w1, w8, #0x204",
            0x2C92F4: "str w2, [x9, w8, uxtw]",
            0x2C9324: "and x26, x24, #7",
            0x2C932C: "add x24, x27, #0x1a0",
            0x2C9334: "cmp x25, x26",
            0x2C9338: "b.hs #0x2c9348",
            0x2C933C: "ldrh w8, [x24, x25, lsl #1]",
            0x2C9340: "and w2, w8, #0x3fff",
            0x2C9348: "mov w2, #0x3fff",
            0x2C9394: "mov w8, #0x4c800000",
            0x2C9398: "fmov d8, #0.50000000",
            0x2C939C: "fmov s9, w8",
            0x2C93A4: "sub w26, w26, #1",
            0x2C93AC: "cmp x25, x26",
            0x2C93B0: "b.hs #0x2c93cc",
            0x2C93BC: "ldrh w8, [x24, x25, lsl #1]",
            0x2C93C0: "ldrh w9, [x24, x9]",
            0x2C93C4: "cmp w8, w9",
            0x2C93C8: "b.ne #0x2c93d4",
            0x2C93CC: "mov w2, wzr",
            0x2C93D4: "sub w8, w9, w8",
            0x2C93DC: "fdiv s0, s9, s0",
            0x2C93E4: "fadd d0, d0, d8",
            0x2C93E8: "fcvtzu w8, d0",
            0x2C93EC: "and w2, w8, #0x3ffffff",
        },
    )
    decoder = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    decoder.detail = True
    for lo, hi, reg, writes in (
        (0x2C8DA0, 0x2C99B8, 20, [0x2C8DE8]),
        (0x2C8F0C, 0x2C95D0, 22, [0x2C8F0C, 0x2C8F10]),
        (0x2C92C0, 0x2C943C, 24, [0x2C92C0, 0x2C932C]),
        (0x2C92C0, 0x2C943C, 26, [0x2C9324, 0x2C93A4]),
    ):
        actual, _ = register_accesses(decoder, dcp, lo, hi, {f"w{reg}", f"x{reg}"})
        assert actual == writes, (reg, actual)
    # Some Capstone releases report CMP as writing its source operand.
    # Check every reference to w2/x2 instead of treating CMP as a definition.
    references = [
        pc
        for pc, (_, args) in code(dcp, 0x1B74C8, 0x1B7558).items()
        if {"w2", "x2"} & set(args.replace(",", " ").split())
    ]
    assert references == [0x1B74C8, 0x1B74CC, 0x1B74E0]


def check_zone_addresses(dcp):
    verify(
        dcp,
        {
            0x2C9678: "add x9, x27, #0x24, lsl #12",
            0x2C967C: "add x9, x9, #0x86c",
            0x2C9680: "ldr w9, [x9]",
            0x2C9684: "mov w10, #0x6d60",
            0x2C968C: "udiv w11, w10, w9",
            0x2C9690: "mov w10, #0x20d0",
            0x2C9694: "udiv w9, w10, w9",
            0x2C9698: "stp w9, w11, [sp, #0x10]",
            0x2C96A4: "mov x19, xzr",
            0x2C96B4: "mov w22, wzr",
            0x2C97B0: "add x10, x19, #1",
            0x2C97BC: "str x10, [sp, #0x18]",
            0x2C9824: "ldp w9, w10, [sp, #0xc]",
            0x2C9828: "ldrb w8, [x27, #0x19e]",
            0x2C982C: "mul w28, w10, w19",
            0x2C9834: "cbz w8, #0x2c991c",
            0x2C9850: "mov x27, xzr",
            0x2C985C: "add x11, x27, #1",
            0x2C9860: "ldrh w10, [x23, x9, lsl #1]",
            0x2C9864: "cmp x11, w8, uxtb",
            0x2C9868: "bfxil w22, w10, #0, #0xd",
            0x2C986C: "b.hs #0x2c988c",
            0x2C9880: "ldrh w9, [x23, x9]",
            0x2C9884: "bfi w22, w9, #0x10, #0xd",
            0x2C988C: "and w22, w22, #0xe000ffff",
            0x2C9890: "add w9, w28, w27, lsr #1",
            0x2C9894: "mov w11, #0x8800",
            0x2C9898: "ldr w10, [x20, #0xc]",
            0x2C989C: "movk w11, #0x6b, lsl #16",
            0x2C98A0: "add w9, w11, w9, lsl #2",
            0x2C98A4: "ldr x11, [x20]",
            0x2C98A8: "add w1, w10, w9",
            0x2C98B0: "str w22, [x11, w9, uxtw]",
            0x2C98E0: "ldrb w9, [x8, #0x19e]",
            0x2C98EC: "and x9, x8, #0xff",
            0x2C98F0: "add x27, x27, #2",
            0x2C98F4: "cmp x27, x9",
            0x2C98F8: "b.hs #0x2c9914",
            0x2C9910: "b #0x2c9858",
            0x2C9914: "lsr w8, w27, #1",
            0x2C991C: "ldr w9, [sp, #0x10]",
            0x2C9920: "ldr x10, [sp, #0x18]",
            0x2C9924: "add w26, w8, w28",
            0x2C9928: "mul w24, w9, w10",
            0x2C992C: "cmp w26, w24",
            0x2C9930: "b.hs #0x2c9994",
            0x2C9938: "and w22, w22, #0xe000e000",
            0x2C993C: "mov w9, #0x8800",
            0x2C9940: "ldr w8, [x20, #0xc]",
            0x2C9944: "movk w9, #0x6b, lsl #16",
            0x2C9948: "add w9, w9, w26, lsl #2",
            0x2C994C: "ldr x10, [x20]",
            0x2C9950: "add w1, w8, w9",
            0x2C9958: "str w22, [x10, w8, uxtw]",
            0x2C9984: "add w26, w26, #1",
            0x2C9988: "cmp w26, w24",
            0x2C998C: "b.hs #0x2c9998",
            0x2C9990: "b #0x2c993c",
            0x2C99A0: "ldr w9, [x27, #0x1cc]",
            0x2C99B0: "cmp x10, x9",
            0x2C99B4: "b.lo #0x2c96c8",
        },
    )


def check_capacity(dcp):
    # The pipeline getter addresses a secondary interface, 16 B into the object.
    assert struct.unpack_from("<q", dcp, 0x880540 - 16)[0] == -16
    assert struct.unpack_from("<II", dcp, 0x880540 + 0x3C0) == (0x300AB0, 0x801169D3)
    assert struct.unpack_from("<II", dcp, 0x87D4F0 + 0x140) == (0x2EA190, 0x8011A03E)
    verify(
        dcp,
        {
            0x320DFC: "adrp x16, #0x87d000",
            0x320E00: "add x16, x16, #0x4e0",
            0x320E04: "add x16, x16, #0x10",
            0x320E14: "str x16, [x23]",
            0x320EC0: "str x23, [x19, #0x3d80]",
            0x300AB0: "ldr x0, [x0, #0x3d70]",
            0x2D84F8: "add x8, x19, #0x24, lsl #12",
            0x2D84FC: "add x21, x8, #0x85c",
            0x2D8528: "ldr x8, [x16, #0x3c0]",
            0x2D853C: "blraa x8, x17",
            0x2D8548: "mov x1, x21",
            0x2D8554: "ldr x9, [x16, #0x140]",
            0x2D8568: "blraa x9, x17",
            0x2EA190: "cbz x1, #0x2ea254",
            0x2EA1AC: "mov w9, #0xaf0",
            0x2EA1B4: "str w9, [x1, #0x10]",
            0x2EA1BC: "b.ne #0x2ea25c",
            0x2EA1F0: "sub w8, w0, #1",
            0x2EA204: "mov w9, #0x71f",
            0x2EA21C: "add x9, x9, #0x978",
            0x2EA220: "add x10, x10, #0x920",
            0x2EA228: "csel x9, x10, x9, eq",
            0x2EA22C: "ldr x8, [x9, w8, uxtw #3]",
            0x2EA238: "ubfx w9, w9, #8, #7",
            0x2EA23C: "str w9, [x19]",
            0x2EA244: "str d0, [x19, #8]",
            0x2EA248: "and w8, w8, #0x7f",
            0x2EA24C: "str w8, [x19, #4]",
            0x2D7CE8: "ldr w9, [x8, #0x85c]",
            0x2D7CEC: "ldr w8, [x8, #0x860]",
            0x2D7CF4: "mul w8, w8, w9",
            0x2D8038: "str w11, [x15, #0x1cc]",
        },
    )
    target = struct.unpack_from("<I", dcp, 0x87F0C0 + 8 * 4)[0]
    assert dcp.startswith(b"DispTarget604\0", target)
    for table in (0x87D920, 0x87D978):
        ptr = struct.unpack_from("<I", dcp, table + 8 * 4)[0]
        v = struct.unpack_from("<I", dcp, ptr)[0]
        assert (v >> 8 & 127, v & 127) == (36, 56)
    assert 0x2485C + 0x10 == 0x2486C
    assert (0x20D0 // 0xAF0, 0x6D60 // 0xAF0) == (3, 10)
    print("DispTarget604: both geometry entries are 36 x 56; divisor = 2800.")


def check_wake(dcp):
    """Direct module dispatch during power-on, for the concrete BLM object."""
    verify(
        dcp,
        {
            0x3210EC: "str x0, [x19, #0x3d98]",
            0x332D74: "mov x20, x1",
            0x332EF4: "mov x1, x20",
            0x332EF8: "mov w2, #1",
            0x332EFC: "bl #0x30b714",
            0x333174: "mov w8, #0x3ce8",
            0x33317C: "add x26, x19, x8",
            0x333240: "ldr x0, [x26, x27, lsl #3]",
            0x33324C: "mov x1, x20",
            0x333260: "ldr x8, [x16, #0x40]!",
            0x333268: "blraa x8, x16",
            0x333274: "cmp x27, #0x29",
            0x2CF3C4: "tbnz w8, #1, #0x2cf46c",
            0x2CF468: "tbz w8, #1, #0x2cf3c8",
            0x2CF474: "bl #0x2c8da0",
            0x3333F8: "mov x1, x20",
            0x3333FC: "mov w2, #1",
            0x333400: "bl #0x302840",
            0x302858: "mov w8, #0x3ce8",
            0x30286C: "add x23, x0, x8",
            0x302870: "mov w24, #0x29",
            0x302874: "ldr x0, [x23, x22, lsl #3]",
            0x302894: "ldr x8, [x16, #0x80]!",
            0x302898: "movk x16, #0x4fb1, lsl #48",
            0x30289C: "blraa x8, x16",
            0x20A5A8: "ret",
            0x333408: "mov x1, x20",
            0x33340C: "mov w2, #2",
            0x333410: "bl #0x30b714",
            0x30BCB4: "movi v8.2s, #1, lsl #24",
            0x30C400: "str d8, [x20, #8]",
            0x30C414: "str wzr, [x20, #8]",
        },
    )
    assert 0x3CE8 + 22 * 8 == 0x3D98
    assert struct.unpack_from("<II", dcp, 0x87B408 + 0x40) == (0x2CF178, 0x80114E2C)
    assert struct.unpack_from("<II", dcp, 0x87B408 + 0x80) == (0x20A5A8, 0x80114FB1)
    print("BLM static slot +0x40 can repack; later power-on slot +0x80 returns.")


def check_panel():
    axes = json.loads((ARCHIVE / "2026-12-24-bcal/axis-optical.json").read_text())["axes"]
    a, b, c = axes["sample_counts"]
    assert (a, b, c) == (4, 1, 2)
    assert ((a & 7) | ((b & 7) << 8) | ((c & 7) << 16)) == 0x020104
    points = axes["A"]
    assert points == [833, 3768, 6404, 10635]
    assert len(points) == a

    # Convert the binary32 quotient to double before adding 0.5 as in the packer.
    def reciprocal(delta):
        q = struct.unpack("<f", struct.pack("<f", 2**26 / delta))[0]
        return int(q + 0.5) & 0x3FFFFFF

    inv = [reciprocal(y - x) for x, y in zip(points, points[1:])]
    assert inv == [22865, 25459, 15861]
    print("Derived from archived axes, not a live register read:")
    print("A slots:", points + [0x3FFF] * (6 - a), "reciprocals:", inv + [0] * (6 - a))
    # Closed-form bounds, no generated zone data or drive commands.
    width, zones = 0x20D0 // 0xAF0, 36 * 56
    active = (a + 1) // 2
    assert active == 2 and width - active == 1
    active_end = 0x6B8800 + 4 * width * zones
    assert active_end == 0x6BE680 and 0x6B8800 + 4 * 0x20D0 == 0x6C0B40
    assert (0x6C0B40 - active_end) // 4 == 2352 < zones * active
    print("Per current row: 2 data words + 1 padding. Unvisited suffix: 2352 words.")


def check_alternatives(dcp, firmware, stores):
    # Linear constant terms are leads, not full alias analysis. The +/-
    # comparisons allow a relative mode bias between two prospective writers.
    expected = {0x2C832C: BASE, **stores}
    ranges = [spans(dcp, start, end) for start, end in GENERATED_CONFIG.values()]
    ranges.append(spans(dcp, 0x24C5FC, 0x24C664))
    for shift in (0, 0x1000000, -0x1000000):
        lo, hi = (BASE + shift) & 0xFFFFFFFF, (NEXT + shift) & 0xFFFFFFFF
        hits = [
            (pc, addr)
            for pc, op, addr, _ in decode(dcp, "arm", 0, 0, TEXT, region=(lo, hi))
            if op.startswith(("st", "ld"))
        ]
        assert hits == ([] if shift else sorted(expected.items())), hits
        assert all(
            addr >= hi or addr + 4 * n <= lo
            for group in ranges
            for _, addr, n in group
        )
    blm = image(firmware)
    assert not list(decode(blm, "thumb", 0, 0x3D4, len(blm), region=(BASE, NEXT)))
    assert all(
        struct.pack("<I", addr + bias) not in dcp
        for addr in (COUNT, COUNT + 4, COUNT + 0x1C)
        for bias in (0, 0x1000000, 0x40000000)
    )
    print("Axis range: 16 packer sites + default scalar. No other matching")
    print("constant-term access in this DCP/BLM M3 scan or fixed timing span.")


def main():
    if not __debug__:
        raise RuntimeError("Run without -O to enable static checks")
    firmware = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(firmware).hexdigest() == DIGEST, "unsupported DCP"
    dcp = firmware[4096:]
    rows = code(dcp, PACK, END)
    edges = graph(rows)
    check_axis(dcp)
    check_zone_addresses(dcp)
    check_capacity(dcp)
    check_wake(dcp)
    check_path(edges)
    stores = check_layout(rows, edges)
    check_panel()
    check_alternatives(dcp, firmware, stores)


if __name__ == "__main__":
    main()
