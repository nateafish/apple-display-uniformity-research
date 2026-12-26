"""J604 26D5036l. Check BCAL defaults, LEC job inputs and wake state.

Read a staged file and an archived comparison only. No live registers,
emulation, calibration reads, display requests or firmware execution.
"""

import hashlib
import json
import re
import struct
from pathlib import Path

from capstone import CS_ARCH_ARM, CS_MODE_MCLASS, CS_MODE_THUMB, Cs

from bcal_direction import dcp_file
from dcp_config import tree
from pza_access import decode
from pza_axis_slots_static import graph, reachable
from pza_m3 import image
from pza_switch_paths import TEXT
from pza_timing_override import MAIN, SECONDARY, code, spans, verify, word
from pza_write_window_static import DIGEST

LOCAL = Path(__file__).resolve().parents[1] / "evidence" / "local"
ARCHIVE = LOCAL / "2026-12-20-bcal" / "direction.json"
TIMING = 0x6B4014
ZERO = 0x707000
END = ZERO + 4 * 0x20D0
PARAMS = (0x6B42C4, 0x6B454C)
TABLES = (0x6B8800, 0x6DC0C0)
ZERO_SPAN = (ZERO, END)
# This study starts with existing tables. Exclude the zone producer.
DCP_PARTS = ((0, 0x2C8DA0), (0x2C99E0, TEXT))
M3_START = 0x3D4
M3_DIGEST = "71046c74ba613a15861abedee5ae271c81df0efdcb46375d18b9ba5dd9c84697"


def in_span(value, span):
    return span[0] <= value < span[1]


def slot(dcp, table, offset, target, tag):
    assert struct.unpack_from("<IH", dcp, table + offset) == (target, tag)


def display_targets(dcp):
    """Follow the DisplayTargets constructor, including noncontiguous blobs."""
    def keys(value):
        if isinstance(value, dict):
            for key, item in value.items():
                yield key.casefold()
                yield from keys(item)
        elif isinstance(value, list):
            for item in value:
                yield from keys(item)

    def address(pc, reg, step=4):
        # Two literal instructions at known sites, with no runtime memory reads.
        pair = code(dcp, pc, pc + step + 4)
        page = int(pair[pc][1].split("#")[1], 0)
        delta = int(pair[pc + step][1].split("#")[1], 0)
        assert pair[pc] == ("adrp", f"{reg}, #{page:#x}")
        assert pair[pc + step] == ("add", f"{reg}, {reg}, #{delta:#x}")
        return page + delta

    assert address(0x386FF8, "x1", 8) == address(0x1844C8, "x1") == 0x3AE04F
    assert dcp.startswith(b"DisplayTargets\0", 0x3AE04F)
    rows = code(dcp, 0x38700C, 0x387204)
    calls = [(pc, int(args[1:], 0)) for pc, (op, args) in rows.items() if op == "bl"]
    assert len(calls) == 27 and calls[-1] == (0x387200, 0x18BAF0)
    verify(dcp, {
        0x387018: "mov x1, x22", 0x3870F8: "add x1, x22, #0x7ac",
        0x387090: "add x1, x21, #0x4ac", 0x3871DC: "mov x1, x21",
        0x387168: "add x1, x8, #0x668", 0x3871A0: "mov x1, x24",
        0x3871C4: "add x1, x24, #0xa90", 0x3871F4: "add x0, sp, #0x2e0",
        0x3871F8: "mov w1, #0xd", 0x387204: "str x20, [sp, #0x240]",
        0x38720C: "str x0, [sp, #0x248]",
    })
    first, last = address(0x387010, "x22"), address(0x387080, "x21")
    ext, ext5k = address(0x387158, "x8"), address(0x387198, "x24")
    shared = {0: first, 3: last + 0x4AC, 6: first + 0x7AC, 9: ext + 0x668,
              10: ext5k, 11: ext5k + 0xA90, 12: last}
    names = "401 604 624 707 713 715 717 720 737 EXT EXT5K QB QBJ7xxPOC".split()
    geometry, twod = {}, []
    for i, name in enumerate(names):
        (pc, getter), (call, loader) = calls[2*i:2*i+2]
        if i == 10:
            assert (pc, getter) == (0x387194, 0x1973D8)
            label = address(pc - 12, "x1", 8)
        else:
            label = address(getter + 4, "x1", 8)
            verify(dcp, {getter + 16: "b #0x1973d8"})
        assert dcp.startswith(b"DispTarget" + name.encode() + b"\0", label)
        key_reg = "x21" if i < 3 else "x23" if i < 7 else "x22"
        assert ("str", f"{key_reg}, [sp, #{0x2E0 + i*16:#x}]") in rows.values()
        assert ("str", f"x0, [sp, #{0x2E8 + i*16:#x}]") in rows.values()
        start = shared[i] if i in shared else address(pc + 4, "x1", 8)
        end, obj = tree(dcp, start)
        assert loader == 0x18B0F4 and rows[call - 4] == ("mov", f"w2, #{end-start:#x}")
        assert not set(keys(obj)) & {"bcal", "adcl", "pza", "panel-overrides", "board-overrides"}
        if "twod-backlight" in obj:
            twod.append(name)
        timing = obj["vid-link-data"]["timing"]
        modes = timing if isinstance(timing, list) else [timing]
        geometry[name] = [tuple(t.get(k, {}).get("active") for k in ("axis-0", "axis-1"))
                          for t in modes]
    native = [name for name, sizes in geometry.items() if (3024, 1964) in sizes]
    assert native == twod == ["604"]
    assert geometry["604"] == [(3024, 1964)] * 6 and geometry["720"] == [(2752, 2064)]
    return {"checked": len(geometry), "with_twod_backlight": twod, "with_j604_geometry": native}


def target_defaults(dcp):
    """Distinguish an empty target, a null name and the BCAL default."""
    slot(dcp, MAIN, 0xB18, 0x26043C, 0x8B70)
    slot(dcp, MAIN, 0x550, 0x315FE0, 0xEDD0)
    slot(dcp, MAIN, 0x518, 0x262900, 0x83CD)
    slot(dcp, SECONDARY, 0x440, 0x300998, 0x844C)
    slot(dcp, SECONDARY, 0x578, 0x3004E8, 0xBB9C)
    slot(dcp, 0x86B490, 0x1E8, 0x17FD58, 0xA5C4)
    assert dcp[0x9FFDE9:0x9FFDED][::-1] == b"dspT" and word(dcp, 0x9FFDED) == 32
    assert dcp.startswith(b"DispTargetNone\0", 0x3AE05E)
    assert dcp.startswith(b"DispTarget720\0", 0x734BAA)
    verify(dcp, {
        0x18415C: "adrp x1, #0x9ff000", 0x184160: "add x1, x1, #0xded",
        0x184164: "ldr w2, [x1], #4", 0x184168: "add x0, sp, #0x60",
        0x18416C: "bl #0x59fc", 0x18450C: "str x8, [x19, #0x1f0]",
        0x184510: "ldrb w8, [sp, #0x60]", 0x184514: "cbz w8, #0x184528",
        0x184530: "adrp x1, #0x3ae000", 0x184534: "add x1, x1, #0x5e",
        0x184548: "bl #0x1807cc", 0x1807F0: "mov x20, x1",
        0x180820: "ldr x0, [x19, #0x200]", 0x180834: "cbz x0, #0x180878",
        0x180838: "str x20, [x19, #0xd0]", 0x18083C: "str x21, [x19, #0x1f8]",
        0x180890: "mov x17, #0x1e8", 0x1808A8: "blraa x8, x16",
        0x17FD6C: "ldr x0, [x0, #0x1f0]", 0x17FD70: "bl #0x18b4d8",
        0x260448: "b #0x186064", 0x186064: "ldr x0, [x0, #0xd0]",
        0x186068: "b #0x1970c8", 0x31EF14: "str wzr, [x19, #0x370]",
        0x31EF34: "cbz w0, #0x31f084", 0x31EF48: "mov x17, #0xb18",
        0x31EF58: "blraa x8, x16", 0x31EF5C: "cbnz x0, #0x31ef94",
        0x31EF8C: "adrp x0, #0x734000", 0x31EF90: "add x0, x0, #0xbaa",
        0x31EFB0: "adrp x9, #0x87f000", 0x31EFB8: "add x9, x9, #0xc0",
        0x31EFBC: "ldr x11, [x9, x8, lsl #3]", 0x31F008: "cmp x8, #0xc",
        0x31F038: "b #0x324d64", 0x324D6C: "mov w0, wzr",
        0x31F03C: "add w9, w8, #1", 0x31F048: "str w9, [x19, #0x370]",
        0x316018: "cbz w0, #0x316048", 0x3009D8: "cbz w0, #0x300a08",
        0x262900: "ldr w8, [x0, #0x3a8]", 0x26290C: "ret",
        0x316044: "ldr w0, [x19, #0x370]", 0x300A04: "ldr w0, [x19, #0x360]",
        0x3004E8: "ldr x8, [x0, #0x80]", 0x3004EC: "add x8, x8, #6, lsl #12",
        0x3004FC: "ldr w9, [x8, #0x8c]", 0x300504: "str w9, [x2]",
        0x2CF1CC: "mov x17, #0x440", 0x2CF1EC: "mov w21, w0",
        0x2CF230: "cmp w21, #5", 0x2CF338: "cmp w21, #5",
        0x2CF354: "add x2, sp, #0xc", 0x2CF364: "mov x17, #0x578",
        0x2CF378: "ldr w8, [sp, #0xc]", 0x2CF380: "cmp w8, #7",
        0x31F110: "add x0, x25, #4", 0x31F114: "mov w1, #0x70",
        0x31F11C: "bl #0x57c0", 0x31F120: "bl #0x18628c",
        0x31F124: "bl #0x18606c", 0x186074: "ldr x0, [x0, #0x1f8]",
        0x301AAC: "mov w0, wzr", 0x301AC0: "lsr w9, w9, w8",
        0x2EA1DC: "mov x17, #0x440", 0x2EA1F0: "sub w8, w0, #1",
        0x2EA204: "mov w9, #0x71f", 0x2EA208: "lsr w9, w9, w8",
        0x2EA20C: "tbz w9, #0, #0x2ea260", 0x2EA21C: "add x9, x9, #0x978",
        0x2EA220: "add x10, x10, #0x920", 0x2EA22C: "ldr x8, [x9, w8, uxtw #3]",
        0x2EA238: "ubfx w9, w9, #8, #7", 0x2EA248: "and w8, w8, #0x7f",
    })
    names = [word(dcp, 0x87F0C0 + 8*i) for i in range(12)]
    assert all(not dcp.startswith(b"DispTargetNone\0", addr) for addr in names)
    for i, suffix in ((2, "720"), (5, "604"), (6, "604SFM2"), (7, "604SFM3")):
        assert dcp.startswith(b"DispTarget" + suffix.encode() + b"\0", names[i-1])
    for mask in (0x171F, 0x71F):
        assert [i for i in (2, 5, 6, 7) if mask & (1 << (i-1))] == [2, 5]
    for addr in (0x8A2008, 0x8A2070, 0x87D920, 0x87D978):
        assert not any(word(dcp, addr + 8*i) for i in (5, 6))
    for addr in (0x8A2008, 0x8A2070):
        assert word(dcp, word(dcp, addr + 8)) == 1
    for addr in (0x87D920, 0x87D978):
        size = word(dcp, word(dcp, addr + 4*8))
        assert (size & 127, (size >> 8) & 127) == (56, 36)


def validity_stores(dcp):
    """Look for a normal reset of BCAL that leaves the BLM object alive."""
    # Count overlapping stores even if the displacement precedes the flag.
    # Only literal offsets from an X register. Dynamic aliases are not resolved.
    rows = {p: ins for lo, hi in ((0x2C587C, 0x2C8DA0), (0x2C99E0, 0x2D8F50))
            for p, ins in code(dcp, lo, hi).items()}
    stores = []
    for pc, (op, args) in rows.items():
        if not op.startswith("st"):
            continue
        match = re.search(r"\[x\d+, #(0x[0-9a-f]+|\d+)\]", args)
        if not match:
            continue
        start = int(match[1], 0)
        width = {"w": 4, "x": 8, "q": 16, "d": 8, "s": 4}[args[0]]
        if op.endswith(("b", "h")):
            width = 1 if op.endswith("b") else 2
        if op == "stp":
            width *= 2
        if start <= 0x1D0 < start + width:
            stores.append(pc)
    assert stores == [0x2D7C68, 0x2D8120]
    zeros = {pc for pc, (op, a) in rows.items() if op in {"bl", "b"} and a == "#0x57c0"}
    copies = {pc for pc, (op, a) in rows.items() if op in {"bl", "b"} and a == "#0x59fc"}
    assert copies == {0x2CADB8, 0x2D1510, 0x2D15C0, 0x2D1C88, 0x2D41A4, 0x2D8104}
    # Destination and length arguments of the clear calls. Low displacement
    # is a conservative lower bound on object addresses for the page adds.
    scratch = {0x2C9B20, 0x2D876C, 0x2D8778}
    stack = {pc for pc in zeros if any(rows[p][1].startswith("x0, sp, #")
                                       for p in range(pc-28, pc, 4))} | {0x2CAA00}
    assert len(stack) == 11 and not stack & scratch
    special = {0x2C79BC: 0x2C3B0, 0x2C8054: 0x2BE38, 0x2C9AF4: 0x4EC,
               0x2CA5D8: 0x480, 0x2D6A68: 0x348}
    hits = []
    for pc in sorted(zeros - stack - scratch):
        args = [rows[p][1] for p in range(pc-48, pc, 4)
                if rows[p][0] in ("add", "mov") and rows[p][1].startswith(("x0,", "w1,"))]
        dest, length = args[-2:]
        assert dest.startswith("x0,") and length.startswith("w1, #")
        lower = special[pc] if pc in special else int(dest.split("#")[1], 0)
        if lower <= 0x1D0 < lower + int(length.split("#")[1], 0):
            hits.append(pc)
    assert len(zeros) == 33 and hits == [0x2D8574]
    verify(dcp, {
        0x57CC: "mov x2, x1", 0x57D0: "eor x1, x1, x1",
        0x2C7964: "mov w20, #0xc3b0", 0x2C7968: "movk w20, #2, lsl #16",
        0x2C7FFC: "mov w20, #0xbe38", 0x2C8000: "movk w20, #2, lsl #16",
        0x2C9ADC: "bl #0x2ae54", 0x2C9AE4: "add x24, x20, #0x4ec",
        0x2C9AE8: "mov x21, x0", 0x2C9B18: "mov x0, x21",
        0x2CA598: "add x20, x0, #0x480", 0x2CA9F4: "add x8, sp, #0x860",
        0x2D6A1C: "cmp w1, #2", 0x2D6A20: "b.hi #0x2d6a6c",
        0x2D6A48: "add x9, x19, #0x348", 0x2D6A50: "add x0, x9, x8, lsl #3",
        0x2D872C: "bl #0x2ae54", 0x2D8738: "mov x22, x0",
        0x2D875C: "add x0, x0, #0x3c", 0x2D8770: "add x0, x22, #0x360",
        0x2CADA4: "add x8, sp, #0x860", 0x2CADA8: "add x0, x8, #8",
        0x2D14A4: "add x0, x19, #0x79a", 0x2D15AC: "add x0, x1, #0xa6",
        0x2D1C7C: "add x8, x0, #0x2c, lsl #12", 0x2D1C80: "add x0, x8, #0x554",
        0x2D3FFC: "mov x19, x4", 0x2D419C: "add x0, x19, x27",
        0x2D8100: "add x0, x8, #0xf9c", 0x2D569C: "add x0, x0, #0x1d4",
        0x2D856C: "add x0, x19, #0xc4", 0x2D8570: "mov w1, #0x110",
        0x2D85A0: "add x0, x19, #0x1d4", 0x2CF00C: "add x8, x19, #0x14",
        0x2CF014: "stlr wzr, [x8]", 0x2CF020: "strb wzr, [x19, #0xc0]",
        0x2D7C60: "mov w8, #0xb", 0x2D7C64: "movk w8, #0x8000, lsl #16",
        0x2D7C68: "strb wzr, [x0, #0x1d0]", 0x2D7C6C: "tbnz w9, #0, #0x2d7f28",
        0x2D7C78: "b.ne #0x2d7f28", 0x2D7F24: "mov w8, #-0x7fffffff",
        0x2D7F2C: "mov w0, w8", 0x2D7F34: "retab", 0x2D7F48: "stur x0, [x29, #-8]",
        0x2D80D4: "cbz w8, #0x2d8108", 0x2D8108: "ldur x9, [x29, #-8]",
        0x2D810C: "mov w8, wzr", 0x2D8114: "orr w10, w10, #2",
        0x2D8118: "str w10, [x9, #0x20]", 0x2D811C: "mov w10, #1",
        0x2D8120: "strb w10, [x9, #0x1d0]", 0x2D8124: "b #0x2d7f28",
    })
    receiver = code(dcp, 0x2D7C4C, 0x2D812C)
    flow = graph(receiver)
    assert [p for p, (op, _) in receiver.items() if op.startswith("ret")] == [0x2D7F34]
    assert {p for p, out in flow.items() if 0x2D7F28 in out} == {
        0x2D7C6C, 0x2D7C78, 0x2D7F24, 0x2D8124}
    assert reachable(flow, 0x2D7C4C, 0x2D8124)
    for pc in (0x2D7C68, 0x2D7F48, 0x2D810C, 0x2D8118, 0x2D8120):
        assert not reachable(flow, 0x2D7C4C, 0x2D8124, omit=pc)
    return {"overlapping_immediate_stores": list(map(hex, stores)),
            "direct_clear_sites": len(zeros), "direct_copy_sites": len(copies),
            "clear_overlapping_header_flag": list(map(hex, hits))}


def row_layouts(dcp, paths):
    # Compare the AFK role bits used by the BLM timing selector and the
    # pipeline's ADCL post-parse gate. The bytes in the file are defaults.
    slot(dcp, 0x86B490, 0x130, 0x180404, 0xF03F)
    slot(dcp, SECONDARY, 0x558, 0x3005A8, 0xE2A0)
    slot(dcp, MAIN, 0x1190, 0x303538, 0x9AE0)
    assert dcp[0x9FFD10:0x9FFD14][::-1] == b"role" and word(dcp, 0x9FFD14) == 4
    verify(dcp, {
        0x17FCC8: "adrp x1, #0x9ff000", 0x17FCCC: "add x1, x1, #0xd14",
        0x17FCD0: "ldr w2, [x1], #4", 0x17FCD4: "add x0, x19, #0x98",
        0x17FCF0: "b #0x59fc", 0x180404: "ldrb w8, [x0, #0x9b]",
        0x180408: "and w0, w8, #3", 0x2D84D4: "mov x17, #0x558",
        0x2D8504: "movk x16, #0xe2a0, lsl #48", 0x2D8508: "blraa x9, x16",
        0x2D8514: "strb w0, [x22]", 0x2D851C: "str x22, [x19, #0xb8]",
        0x2CF1B0: "tbz w8, #0, #0x2cf3b0", 0x2CF1B8: "ldr x22, [x19, #0xb8]",
        0x2CF1E0: "ldrb w8, [x22]", 0x2CF1E4: "cmp w8, #1",
        0x2CF1E8: "b.ne #0x2cf240", 0x2CF238: "bl #0x359f70",
        0x2CF340: "bl #0x33e2bc", 0x2CF390: "bl #0x35879c",
        0x2CF3A0: "bl #0x33cb58", 0x2CF3B8: "bl #0x2c8214",
        0x2CF28C: "adrp x23, #0x3fe000", 0x2CF290: "add w22, w22, #0x20",
        0x2CF294: "add x23, x23, #0x7f8", 0x2CF298: "mov w24, #8",
        0x2CF2A0: "ldr w2, [x23, x21, lsl #2]", 0x2CF2B0: "str w2, [x9, w8, uxtw]",
    })
    for p in (0x3005A8, 0x303538):
        verify(dcp, {
            p + 0x10: "ldr x8, [x8, #0x6b0]", p + 0x14: "ldr x0, [x8, #0x58]",
            p + 0x28: "mov x17, #0x130", p + 0x34: "movk x16, #0xf03f, lsl #48",
            p + 0x38: "blraa x8, x16", p + 0x3C: "and w8, w0, #0xfffffffe",
            p + 0x44: "cmp w8, #2", p + 0x48: "cset w0, ne",
        })
    for p in paths:
        base = p in (0x33E310, 0x359FC4)
        addr = 0x78F4F8 if p in (0x3587EC, 0x33CBA8) else 0x79741C
        tab, idx, count = ("x24", "x23", "w25") if base else ("x23", "x22", "w24")
        verify(dcp, {
            p + 4: f"mov {idx}, xzr", p + 8: f"adrp {tab}, #{addr & ~4095:#x}",
            p + 12: "orr w20, " + ("w22" if base else "w20") + ", #0x20",
            p + 16: f"add {tab}, {tab}, #{addr & 4095:#x}", p + 20: f"mov {count}, #8",
            p + 28: f"ldr w2, [{tab}, {idx}, lsl #2]", p + 44: "mov w1, w20",
            p + 56: f"add {idx}, {idx}, #1", p + 60: "add w20, w20, #4",
        })
    layouts = {}
    for name, p in (("base_SFM2", 0x79741C), ("SFM3", 0x78F4F8), ("other_role", 0x3FE7F8)):
        ranges = [(v & 127, (v >> 16) & 127) for v in struct.unpack_from("<2I", dcp, p)]
        assert ranges[0][0] == 0 and ranges[0][1] + 1 == ranges[1][0]
        layouts[name] = [last - first + 1 for first, last in ranges]
    assert layouts == {"base_SFM2": [20, 16], "SFM3": [24, 12], "other_role": [25, 19]}
    assert (TIMING | 0x20) == 0x6B4034
    return layouts


def timing_and_default(dcp):
    # The two full configurations reuse the same base functions. Addresses
    # here identify the actual six writes, not counts of distinct callers.
    paths = {
        0x33E310: 0x33E2FC, 0x359FC4: 0x359FB0,
        0x24A790: 0x24A780, 0x24B1E8: 0x24B1D8,
        0x3587EC: 0x3587D4, 0x33CBA8: 0x33CB90,
    }
    hits = []
    for start, stop in DCP_PARTS:
        for pc, op, addr, arg in decode(dcp, "arm", 0, start, stop,
                                        region=(0x6B4000, END)):
            if addr == TIMING or any(in_span(addr, s) for s in (PARAMS, TABLES, ZERO_SPAN)):
                hits.append((pc, op, addr))
    assert sorted(hits) == sorted([
        *((site, "blraa", TIMING) for site in paths),
        (0x2CF25C, "str", TIMING), (0x2CF284, "blraa", TIMING),
        (0x2C832C, "str", PARAMS[0]), (0x2C8354, "blraa", PARAMS[0]),
        (0x2C8374, "str", ZERO), (0x2C839C, "blraa", ZERO),
    ]), hits
    for call, literal in paths.items():
        block = code(dcp, literal, call + 4)
        assert block[literal] == ("mov", "w2, #0x2000000")
        assert all(not args.startswith(("w2,", "x2,")) for pc, (_, args)
                   in block.items() if pc > literal)
    verify(dcp, {
        0x2CF258: "mov w10, #0x2000000", 0x2CF25C: "str w10, [x8, w9, uxtw]",
        0x2C8294: "ldrb w8, [x0, #0x1d0]", 0x2C82B8: "mov w11, #0x34",
        0x2C82BC: "mul w11, w8, w11", 0x2C82CC: "add w10, w11, w8, lsl #3",
        0x2C82D0: "mov w11, #0x1000", 0x2C82D4: "movk w11, #1, lsl #16",
        0x2C82DC: "orr w21, w10, w9", 0x2C82E0: "cbz x0, #0x2c8310",
        0x2C8304: "ldrb w8, [x20, #0x1d0]", 0x2C8308: "tbz w8, #0, #0x2c8314",
        0x2C830C: "b #0x2c8358", 0x2C8310: "cbnz w8, #0x2c8358",
        0x2C8318: "mov w10, #0x3624", 0x2C8320: "add w1, w8, #0x2b4",
        0x2C832C: "str w10, [x8, w9, uxtw]", 0x2C8334: "cbz x0, #0x2c8358",
        0x2C8358: "mov w23, #0x7000", 0x2C835C: "mov w22, #0x20d0",
        0x2C8360: "movk w23, #0x70, lsl #16", 0x2C836C: "add w1, w23, w8",
        0x2C8374: "str wzr, [x9, w8, uxtw]", 0x2C83A0: "add w23, w23, #4",
        0x2C83A4: "subs w22, w22, #1", 0x2C83A8: "b.ne #0x2c8364",
        0x2C8544: "and w21, w21, w9", 0x2C854C: "bfi w21, w8, #6, #1",
        0x2C8560: "str w21, [x9, w8, uxtw]",
    })
    assert END == 0x70F340 and ZERO - 0x6F5000 == 0x12000
    assert END - ZERO == 0x6C0B40 - TABLES[0] == 8400 * 4
    return row_layouts(dcp, paths)


def normal_flow(dcp, first, last):
    """Intraprocedural graph. The terminal error call cannot return in scope."""
    rows = code(dcp, first, last + 4)
    assert rows[last] == ("bl", "#0x2a6ac")
    rows[last] = ("brk", "")  # Graph sink only. Never modify the image.
    return graph(rows)


def module_enable(dcp):
    """Can a global BLM gate suppress calibration while preserving startup?"""
    slot(dcp, 0x87B408, 0x108, 0x2CA6A4, 0x79AA)
    slot(dcp, SECONDARY, 0x168, 0x3019B8, 0x336E)
    slot(dcp, SECONDARY, 0x638, 0x2FF040, 0x6ED5)
    slot(dcp, MAIN, 0x11A0, 0x3034D8, 0x6FD4)
    for p, key in ((0x75ADE6, b"twod-backlight"), (0x83E54A, b"iomfb_blm_enable"),
                   (0x83F744, b"iomfb_pcc2d_disable")):
        assert dcp.startswith(key + b"\0", p)
    verify(dcp, {
        0x31F0A4: "mov w9, #0x3c68", 0x31F0A8: "add x25, x19, x9",
        0x31F19C: "adrp x1, #0x75a000", 0x31F1A4: "add x1, x1, #0xde6",
        0x31F1B8: "bl #0x18b4d8", 0x31F1BC: "cbz x0, #0x31fa20",
        0x31F1D8: "mov w8, #1", 0x31F1E0: "sturb w8, [x25, #4]",
        0x2C68D8: "ldr x0, [x0, #8]", 0x2C68EC: "mov x17, #0x168",
        0x2C68F8: "movk x16, #0x336e, lsl #48", 0x2C6900: "cbz w0, #0x2c6938",
        0x2C6910: "adrp x0, #0x83e000", 0x2C6914: "add x0, x0, #0x54a",
        0x2C6920: "bl #0x19fc0", 0x2C6938: "mov w8, wzr", 0x2C693C: "b #0x2c6988",
        0x2C6944: "strb w8, [x19, #0x70]", 0x2C6954: "adrp x0, #0x83f000",
        0x2C6958: "add x0, x0, #0x744", 0x2C6964: "bl #0x19fc0",
        0x2C6980: "ldrb w9, [x19, #0x70]", 0x2C6984: "and w8, w9, w8",
        0x2C6990: "and w0, w8, #1", 0x2CA6E8: "bl #0x2c68c0",
        0x2CA6EC: "cbz w0, #0x2ca944", 0x2CA978: "mov w0, #1", 0x2CA980: "retab",
        0x2CB278: "mov x0, x20", 0x2CB284: "mov x0, x20", 0x2CB6AC: "mov x20, x0",
        0x2CCAE0: "ldr x0, [x20, #8]", 0x2CCAF4: "mov x17, #0x638",
        0x2CCB00: "movk x16, #0x6ed5, lsl #48", 0x2CCB10: "cbz w0, #0x2cd114",
        0x2CD2A8: "ldr x0, [x20, #8]", 0x2CD2BC: "mov x17, #0x638",
        0x2CD2C8: "movk x16, #0x6ed5, lsl #48", 0x2CD2D0: "tbnz w0, #0, #0x2cd3fc",
        0x2FF040: "ldr x16, [x0, #-0x10]!", 0x2FF050: "mov x17, #0x11a0",
        0x2FF05C: "movk x16, #0x6fd4, lsl #48", 0x2FF060: "braa x1, x16",
        0x304D90: "cbz w0, #0x304d9c", 0x304D9C: "mov x0, xzr",
        0x324F64: "bl #0x2c68c0", 0x324F68: "cbz w0, #0x325100",
        0x324F6C: "ldr x8, [x19, #0x3d98]", 0x324F70: "ldr x22, [x19, #0x3f30]",
        0x324F78: "str x22, [x8, #0x68]", 0x2FFA58: "cbz x20, #0x2ffac4",
    })
    for pc, delta in ((0x3019B8, 0x10), (0x3034D8, 0)):
        verify(dcp, {
            pc: f"ldrb w8, [x0, #{0x3F0 - delta:#x}]",
            pc + 4: f"tbnz w8, #0, #{pc + 0x28:#x}",
            pc + 8: f"ldr x8, [x0, #{0x90 - delta:#x}]", pc + 12: "mov w9, #0x6b80",
            pc + 16: "add x8, x8, x9", pc + 20: "ldr w8, [x8]", pc + 24: "cmp w8, #2",
            pc + 28: f"b.ne #{pc + 0x28:#x}", pc + 32: "mov w8, wzr",
            pc + 36: f"b #{pc + 0x34:#x}", pc + 40: f"mov w8, #{0x3C6C - delta:#x}",
            pc + 44: "add x8, x0, x8", pc + 48: "ldrb w8, [x8]",
            pc + 52: "and w0, w8, #1", pc + 56: "ret",
        })
    direct = {0x2CB150: [], 0x2CB678: []}
    for lo, hi in DCP_PARTS:
        for i, (v,) in enumerate(struct.iter_unpack("<I", dcp[lo:hi])):
            if (v & 0x7C000000) != 0x14000000:  # A64 B or BL
                continue
            pc = lo + i * 4
            target = pc + 4 * (((v & 0x3FFFFFF) ^ 0x2000000) - 0x2000000)
            if target in direct:
                direct[target].append(pc)
    assert direct == {0x2CB150: [0x2CA760, 0x2CA884], 0x2CB678: [0x2CB28C]}
    outer = normal_flow(dcp, 0x2CA6A4, 0x2CB14C)
    for site in direct[0x2CB150]:
        assert reachable(outer, 0x2CA6A4, site)
        assert not reachable(outer, 0x2CA6A4, site, skip=(0x2CA6EC, 0x2CA6F0))
    assert reachable(outer, 0x2CA944, 0x2CA980)
    inner = graph(code(dcp, 0x2CB150, 0x2CB344))
    assert reachable(inner, 0x2CB2DC, 0x2CB320)
    assert not reachable(inner, 0x2CB2DC, 0x2CB28C)
    assert not reachable(inner, 0x2CB150, 0x2CB28C, skip=(0x2CB280, 0x2CB284))
    assert reachable(inner, 0x2CB28C, 0x2CB340)
    assert not reachable(inner, 0x2CB28C, 0x2CB340, omit=0x2CB320)


def control_word(dcp):
    """Separate the first write from the source of the last write."""
    start, done = 0x2C8214, 0x2C8D7C
    edges = normal_flow(dcp, start, 0x2C8D9C)
    assert reachable(edges, start, done)
    required = (0x2C8294, 0x2C8374, 0x2C8560, 0x2C8C94, 0x2C8D1C)
    for pc in required:
        assert not reachable(edges, start, done, omit=pc)
    for pc, after in zip(required, required[1:]):
        assert not reachable(edges, after, pc)
    assert reachable(edges, start, done, omit=0x2C832C)
    assert reachable(edges, start, 0x2C832C) and reachable(edges, 0x2C832C, done)
    assert dcp.startswith(b"iomfb_blm_row_x_talk_enable\0", 0x83F14C)
    assert dcp.startswith(b"iomfb_blm_single_phase_mode_disable\0", 0x83F074)
    assert struct.unpack_from("<f", dcp, 0x39A8EC) == (13860.0,)
    for pc in (0x2C8304, 0x2C8820):
        assert reachable(edges, start, pc) and reachable(edges, pc, done)
        assert reachable(edges, start, done, omit=pc)
    verify(dcp, {
        0x2C8274: "mov x19, x1", 0x2C82C0: "and w10, w10, #0x100000",
        0x2C82C8: "csel w9, w10, wzr, ne", 0x2C82D8: "orr w10, w10, w11",
        0x2C8534: "tbz w0, #0, #0x2c8550", 0x2C853C: "mov w9, #0x17bc",
        0x2C8540: "movk w9, #0x11, lsl #16",
        0x2C8820: "ldrb w11, [x20, #0x1d0]", 0x2C882C: "cmp w11, #0",
        0x2C8850: "ldrh w10, [x20, #0xc4]", 0x2C886C: "and w12, w10, #0x7fff",
        0x2C8874: "ucvtf s20, w12", 0x2C887C: "adrp x10, #0x39a000",
        0x2C8888: "ldr s19, [x10, #0x8ec]", 0x2C889C: "fcsel s19, s20, s19, ne",
        0x2C8CA4: "adrp x0, #0x83f000", 0x2C8CA8: "add x0, x0, #0x14c",
        0x2C8CCC: "adrp x0, #0x83f000", 0x2C8CD0: "add x0, x0, #0x74",
        0x2C8550: "ldr w8, [x19, #0xc]", 0x2C8554: "ldr x9, [x19]",
        0x2C8558: "add w1, w8, w28", 0x2C855C: "and w8, w1, #0xfffffffc",
        0x2C8C84: "ldr w8, [x19, #8]", 0x2C8C88: "ldr x9, [x19]",
        0x2C8C8C: "add w8, w8, w28", 0x2C8C90: "and w8, w8, #0xfffffffc",
        0x2C8C94: "ldr w20, [x9, w8, uxtw]", 0x2C8D00: "and w9, w20, #0xff9fffff",
        0x2C8D04: "ldr w10, [x19, #0xc]", 0x2C8D08: "orr w9, w9, w8, lsl #21",
        0x2C8D0C: "orr w2, w9, w8, lsl #22", 0x2C8D10: "ldr x8, [x19]",
        0x2C8D14: "add w1, w10, w28", 0x2C8D18: "and w9, w1, #0xfffffffc",
        0x2C8D1C: "str w2, [x8, w9, uxtw]", done: "retab",
    })
    assert 0x1117BC & 0x3C == 0xFF9FFFFF & 0x3C == 0x3C
    assert {p for p, (op, args) in code(dcp, 0x2C82DC, 0x2C8560).items()
            if args.startswith(("w21,", "x21,"))} == {0x2C82DC, 0x2C8544, 0x2C854C}
    assert not any(args.startswith(("w20,", "x20,"))
                   for op, args in code(dcp, 0x2C8C98, 0x2C8D1C).values())
    # W28 is also used as a loop counter. Check the last defining
    # instructions reaching each address addition, including skipped loops.
    block = code(dcp, start, done)
    parents = {p: set() for p in edges}
    for p, dsts in edges.items():
        for q in dsts:
            parents[q].add(p)
    defs = {p for p, (op, arg) in block.items()
            if arg.startswith(("w28,", "x28,")) and op not in ("stp", "cmp")}
    assert defs == {0x2C8264, 0x2C8268, 0x2C8414, 0x2C8460, 0x2C847C, 0x2C84C8,
                    0x2C8518, 0x2C8520, 0x2C8614, 0x2C867C, 0x2C8694, 0x2C8698, 0x2C8D70}
    for p, lo in ((0x2C8268, 0x2C8264), (0x2C8520, 0x2C8518), (0x2C8698, 0x2C8694)):
        verify(dcp, {lo: "mov w28, #0x4010", p: "movk w28, #0x6b, lsl #16"})
        assert all(parents[i] == {i - 4} for i in range(lo + 4, p + 4, 4))
    for sink in (0x2C8558, 0x2C8C8C, 0x2C8D14):
        seen, last, queue = set(), set(), [sink]
        while queue:
            p = queue.pop()
            if p in seen:
                continue
            seen.add(p)
            if p in defs:
                last.add(p)
            else:
                queue.extend(parents[p])
        assert start not in seen
        assert last == {0x2C8268, 0x2C8520} | ({0x2C8698} if sink > 0x2C8698 else set())
    refs = [(p, op) for p, op, addr, _ in decode(dcp, "arm", 0, start, done)
            if addr == 0x6B4010 and op in ("str", "ldr")]
    assert refs == [(0x2C8560, "str"), (0x2C8C94, "ldr"), (0x2C8D1C, "str")]
    return [f"{op}@{p:#x}" for p, op in refs]


def reload_routes(dcp):
    """Check the two full configuration gates, and the mode-1 wake interval."""
    slot(dcp, MAIN, 0xF00, 0x301A3C, 0xF2F7)
    slot(dcp, MAIN, 0x1018, 0x304D70, 0x7A16)
    slot(dcp, MAIN, 0x10A0, 0x2FF888, 0x66F)
    slot(dcp, MAIN, 0x10A8, 0x2FF144, 0xB1F3)
    slot(dcp, SECONDARY, 0xA28, 0x2FC71C, 0xC951)
    slot(dcp, 0x87B408, 0x120, 0x2C81D0, 0x714C)
    assert dcp.startswith(b"color-accuracy-index\0", 0x75B15D)
    verify(dcp, {
        0x338774: "adrp x22, #0x75b000", 0x338778: "add x22, x22, #0x15d",
        0x338784: "bl #0x197048", 0x338788: "cbz w0, #0x3387c4",
        0x33879C: "bl #0x29d2ec", 0x29D360: "bl #0x29d3c4",
        0x29D3EC: "mov x17, #0xa28", 0x29D3F8: "movk x16, #0xc951, lsl #48",
        0x29D3FC: "blraa x8, x16", 0x2FC72C: "bl #0x2fc73c",
        0x2FC7B4: "mov x1, xzr", 0x2FC7C4: "mov x17, #0x10a8",
        0x2FC7D0: "movk x16, #0xb1f3, lsl #48", 0x2FC7D4: "blraa x8, x16",
        0x2FF1C0: "cbz x20, #0x2ff214", 0x2FF218: "add x22, x8, #0xf48",
        0x2FF21C: "ldr x8, [x22]", 0x2FF220: "cbz x8, #0x2ff400",
        0x2FF4C4: "bl #0x1b675c", 0x2FF4CC: "mov w27, #1",
        0x2FF5A4: "bl #0x1b675c", 0x2FF678: "mov w21, #1",
        0x2FF70C: "orr w8, w21, w27", 0x2FF710: "tbz w8, #0, #0x2ff3d4",
        0x2FF7E8: "mov x17, #0x1018", 0x2FF7FC: "cbz x0, #0x2ff400",
        0x304D84: "ldr x0, [x0, #0x3d98]", 0x304D8C: "bl #0x2c68c0",
        0x2FF860: "ldr x9, [x16, #0x120]", 0x2FF874: "blraa x9, x17",
        0x2FF8A4: "add x22, x8, #0xfac", 0x2FF8B0: "b.ne #0x2ff8e8",
        0x2FF98C: "bl #0x1c4484", 0x2FF9D0: "strb w20, [x22]",
        0x2FF9E8: "mov x17, #0xf00", 0x2FF9FC: "tbnz w0, #0, #0x2ffac4",
        0x2FFA00: "ldr x20, [x19, #0x3da8]", 0x2FFA54: "ldr x20, [x19, #0x3d98]",
        0x2FFA98: "ldr x3, [x16, #0x120]", 0x2FFAC0: "braa x3, x16",
        0x2C81E8: "bl #0x2c8214", 0x301A60: "mov x17, #0x1190",
        0x301A74: "cbz w0, #0x301aec", 0x301A88: "ldr w20, [x9, #0x5a8]",
        0x301A90: "mov x17, #0x550", 0x301AB0: "sub w8, w8, #1",
        0x301ABC: "mov w9, #0x171f", 0x301AC4: "tbz w9, #0, #0x301aec",
        0x301AD0: "add x9, x9, #0x70", 0x301AD4: "add x10, x10, #8",
        0x301ADC: "csel x9, x10, x9, eq", 0x301AE0: "ldr x8, [x9, w8, uxtw #3]",
        0x301AE4: "ldrb w8, [x8]", 0x301AE8: "and w0, w8, #1",
        0x301AC8: "adrp x9, #0x8a2000", 0x301ACC: "adrp x10, #0x8a2000",
        0x2FF680: "bl #0x1b6ef4", 0x2FF694: "bl #0x1b70a8", 0x2FF6A0: "bl #0x1b71b0",
    })
    for p, label in ((0x828567, b"LUS LUTs"), (0x828B8F, b"LUS table config"),
                     (0x828BE5, b"LUS LUTs")):
        assert label in dcp[p:dcp.index(b"\0", p)]
    assert dcp.startswith(b"DispTarget604\0", word(dcp, 0x87F0C0 + 4 * 8))
    for table, pc, extra, start, end in (
        (0x8A2008, 0x33E7FC, 0x7A4, 0x33E5A0, 0x341EE0),
        (0x8A2070, 0x35A4B0, 0x878, 0x35A254, 0x35DBD8),
    ):
        assert word(dcp, table + 4 * 8) == 0xB33000 + extra
        assert word(dcp, 0xB33000 + extra) == 0
        assert (pc + 28, 0x14DC00, 1) in spans(dcp, start, end)
        verify(dcp, {
            pc - 0xF0: "mov w20, #0xd050", pc - 0xEC: "movk w20, #0x14, lsl #16",
            pc - 4: "adrp x8, #0xb33000", pc: f"ldr w2, [x8, #{extra:#x}]",
            pc + 20: "add w1, w20, #0xbb0", pc + 28: "blraa x8, x16",
        })
    assert 0x14D050 + 0xBB0 == 0x14DC00
    wake = normal_flow(dcp, 0x332D4C, 0x33363C)
    assert reachable(wake, 0x332D4C, 0x333268)
    assert not reachable(wake, 0x332D4C, 0x333268, omit=0x332EFC)
    assert reachable(wake, 0x333268, 0x33362C)
    assert not reachable(wake, 0x333268, 0x33362C, omit=0x333410)
    assert not reachable(wake, 0x333410, 0x333268)
    verify(dcp, {
        0x332D74: "mov x20, x1", 0x332EF4: "mov x1, x20", 0x332EF8: "mov w2, #1",
        0x332EFC: "bl #0x30b714", 0x33324C: "mov x1, x20", 0x333268: "blraa x8, x16",
        0x333408: "mov x1, x20", 0x33340C: "mov w2, #2", 0x333410: "bl #0x30b714",
        0x30B73C: "ldr w26, [x0, #0x3eb0]", 0x30B748: "mov x22, x1",
        0x30B878: "mov x1, x22", 0x30B880: "bl #0x30bb4c", 0x30BB84: "mov x20, x1",
        0x30BCB4: "movi v8.2s, #1, lsl #24", 0x30BD90: "orr w8, w26, w8, lsl #4",
        0x30BDA4: "cmp w8, #1", 0x30BDA8: "b.eq #0x30c400",
        0x30BDC0: "cmp w8, #0x21", 0x30BDC4: "b.eq #0x30c408",
        0x30BDF4: "cmp w8, #0x12", 0x30BDF8: "b.eq #0x30c414",
        0x30C400: "str d8, [x20, #8]", 0x30C408: "mov w8, #0x1000000",
        0x30C40C: "str w8, [x20, #8]", 0x30C414: "str wzr, [x20, #8]",
        0x30C71C: "str w26, [x22, #0x3eb0]",
        0x310048: "mov w1, #0x7c", 0x31005C: "mov w8, #2", 0x310060: "mov w9, #4",
        0x310064: "csel w25, w9, w8, ne", 0x310188: "str w25, [x19, #0x3eb4]",
        0x310204: "ldr w2, [x19, #0x3eb4]", 0x310210: "bl #0x30b714",
        0x30BDFC: "cmp w8, #0x14", 0x30BE00: "b.ne #0x30c744",
        0x30BE88: "str wzr, [x20, #8]", 0x30BE8C: "bl #0x1a3a28",
        0x30BF5C: "cmp w8, #0x41", 0x30BF60: "b.ne #0x30c744",
        0x30C238: "mov w8, #0x1000000", 0x30C240: "str w8, [x20, #8]",
        0x30C6A4: "cbnz w27, #0x30c78c", 0x30C794: "str w8, [x20, #8]",
        0x1A3A70: "str x20, [x19, #0x10]",
    })
    # Within a transition, check all ordinary paths to the state commit.
    # Do not infer anything about a particular physical mapping or boot.
    modes = normal_flow(dcp, 0x30BB4C, 0x30C960)
    for start, change in ((0x30BE04, 0x30BE88), (0x30BF64, 0x30C240),
                          (0x30C408, 0x30C40C), (0x30C414, 0x30C414)):
        assert reachable(modes, start, 0x30C71C)
        assert not reachable(modes, start, 0x30C71C, omit=change)
    assert not reachable(modes, 0x30C78C, 0x30C71C)
    assert {p for p, (op, arg) in code(dcp, 0x30BB4C, 0x30C900).items()
            if op.startswith("st") and "[x20" in arg and ("#8]" in arg or "#0xc]" in arg)
            } == {0x30BE88, 0x30C240, 0x30C400, 0x30C40C, 0x30C414, 0x30C794}


def boot_and_power(dcp):
    """Distinguish initial takeover, power cycling and the register stream."""
    for tab, off, dest, tag in (
        (0x86B490, 0x188, 0x1803A0, 0x9FDF), (MAIN, 0x150, 0x265068, 0xBD17),
        (MAIN, 0x158, 0x265000, 0xA185), (SECONDARY, 0x820, 0x25BFD4, 0x9282),
        (MAIN, 0x38, 0x31ED78, 0x24BF), (0x87B408, 0x38, 0x2CF954, 0xE074),
        (0x87B408, 0x40, 0x2CF178, 0x4E2C),
    ):
        slot(dcp, tab, off, dest, tag)
    assert dcp.startswith(b"[AFK]_loadedInBootStage", 0xB98E03)
    assert dcp.startswith(b"power-gates\0power-node-split\0", 0x75B1F0)
    assert dcp.startswith(b"virtual bool IOMFB::UPPipeDCP_H16GSC::did_boot", 0x841EA7)
    verify(dcp, {
        0x1803A0: "ldr w0, [x0, #0x9c]", 0x184B1C: "ldr w8, [x19, #0x9c]",
        0x184B30: "str w8, [sp, #0x44]", 0x184B34: "adrp x0, #0xb98000",
        0x184B38: "add x0, x0, #0xe03", 0x184B40: "bl #0x18b390",
        0x265084: "mov x17, #0x188", 0x265090: "movk x16, #0x9fdf, lsl #48",
        0x265024: "mov x17, #0x150", 0x265038: "cmp w0, #2",
        0x26503C: "b.ne #0x265054", 0x265040: "ldr x8, [x19, #0x90]",
        0x265044: "mov w9, #0x613a", 0x26504C: "ldrb w8, [x8]",
        0x265054: "mov w8, wzr", 0x26505C: "and w0, w8, #1",
        0x283184: "mov w8, #0x59f6", 0x283188: "add x25, x0, x8",
        0x283444: "add x0, x0, #0x1fc", 0x283458: "cbz w0, #0x283508",
        0x283594: "add x0, x0, #0x1f0", 0x2835A4: "tbz w0, #0, #0x2835e4",
        0x2835CC: "blraa x8, x16", 0x2835D0: "cbnz w0, #0x283634",
        0x2835D8: "cmp w8, #0xf", 0x2835DC: "cset w8, eq",
        0x283638: "cmp w8, #0", 0x28363C: "cset w8, ne",
        0x283650: "strb w8, [x25, #0x744]",
        0x273550: "mov w20, #1", 0x27356C: "strb w20, [x19, #0x268]",
        0x333220: "mov x17, #0x158", 0x333234: "ldrb w8, [x19, #0x268]",
        0x33323C: "and w25, w8, w0", 0x333250: "and w2, w25, #1",
        0x333260: "ldr x8, [x16, #0x40]!", 0x33362C: "strb wzr, [x19, #0x268]",
        0x2CF194: "mov w21, w2", 0x2CF1A0: "bl #0x2c68c0",
        0x2CF1A4: "cbz w0, #0x2cf3ec", 0x2CF1A8: "tbnz w21, #0, #0x2cf3ec",
        0x2CF3FC: "mov w0, #1", 0x2CF404: "retab",
        0x32534C: "ldr x8, [x16, #0x38]!", 0x325354: "movk x16, #0xe074, lsl #48",
        0x325358: "blraa x8, x16", 0x325364: "cmp x20, #0x29",
        0x2CF970: "add x8, x0, #0x2c, lsl #12", 0x2CF974: "add x20, x8, #0x3a0",
        0x2CFA60: "strb wzr, [x20]", 0x2CA75C: "mov w2, wzr", 0x2CA760: "bl #0x2cb150",
        0x2CB18C: "cbz w2, #0x2cb21c", 0x2CB220: "add x8, x20, #0x2c, lsl #12",
        0x2CB224: "add x8, x8, #0x3a0", 0x2CB22C: "mov w9, #1", 0x2CB230: "strb w9, [x8]",
        0x2CA880: "mov w2, #1", 0x2CA884: "bl #0x2cb150", 0x2CB27C: "bl #0x2c68c0",
        0x2CB280: "cbz w0, #0x2cb2dc", 0x2CB320: "blraa x8, x16",
        0x2CB880: "add x8, x20, #0x2b, lsl #12", 0x2CB884: "add x24, x8, #0xe70",
        0x2CB930: "ldrb w8, [x24, #0x530]", 0x2CB934: "tbnz w8, #0, #0x2cb96c",
        0x2CB94C: "mov x17, #0x820", 0x2CB958: "movk x16, #0x9282, lsl #48",
        0x25BFF8: "mov x17, #0x150", 0x25C00C: "cmp w0, #2",
        0x25C014: "ldr x8, [x19, #0x80]", 0x25C018: "mov w9, #0x613a",
        0x2CB960: "orr w8, w22, #0x40000", 0x2CB968: "csel w22, w8, w22, ne",
        0x2CBBF8: "add w1, w10, #0xc34", 0x2CBC00: "str w23, [x9, w10, uxtw]",
    })
    assert 0x59F6 + 0x744 == 0x613A and 0x2B000 + 0xE70 + 0x530 == 0x2C3A0
    assert 0x10 + 0x80 == 0x90  # Secondary interface versus main object.


def shared_parameters(dcp):
    # Count immediate byte loads from these offsets in BLM outside the zone
    # producer. The base register is checked separately at the actual uses.
    refs = {0x1D0: [], 0x19E: []}
    for lo, hi in ((0x2C587C, 0x2C8DA0), (0x2C99E0, 0x2D8F50)):
        for p, (op, args) in code(dcp, lo, hi).items():
            if op == "ldrb":
                for off in refs:
                    if args.endswith(f", #{off:#x}]"):
                        refs[off].append(p)
    assert refs[0x1D0] == [0x2C6D28, 0x2C8294, 0x2C8304, 0x2C8820, 0x2CB6BC, 0x2CCC80]
    assert refs[0x19E] == [0x2CCD38]
    verify(dcp, {
        0x2C6CC0: "mov x19, x0", 0x2C6D28: "ldrb w8, [x19, #0x1d0]",
        0x2C6D2C: "cmp w8, #1", 0x2C6D30: "b.ne #0x2c6d3c",
        0x2C6D34: "ldr w8, [x19, #0xc8]", 0x2C6D38: "b #0x2c6d40",
        0x2C6D3C: "mov w8, #0x1fffff", 0x2C6D70: "csel w0, w8, w9, lo",
        0x2CB28C: "bl #0x2cb678", 0x2CB6BC: "ldrb w8, [x0, #0x1d0]",
        0x2CB6C0: "cmp w8, #1", 0x2CB6C4: "b.ne #0x2cb6d8",
        0x2CB6C8: "ldp w23, w24, [x20, #0xc8]", 0x2CB6CC: "ldrh w21, [x20, #0xd0]",
        0x2CB6D0: "ldrh w28, [x20, #0xd2]", 0x2CB6D4: "b #0x2cb6ec",
        0x2CB6D8: "mov w24, #0x999a", 0x2CB6DC: "mov w23, #0x1fffff",
        0x2CB6E0: "movk w24, #2, lsl #16", 0x2CB6E4: "mov w21, #0x3fff",
        0x2CB6E8: "mov w28, #0x533", 0x2CB6EC: "ldr x8, [x20, #0x68]",
        0x2CB740: "ldr w10, [x8, #0x28]", 0x2CB754: "str w21, [x9, w10, uxtw]",
        0x2CB79C: "str w24, [x9, w10, uxtw]", 0x2CB7E4: "str w28, [x9, w10, uxtw]",
        0x2CB82C: "str w23, [x9, w10, uxtw]", 0x2CB870: "add w1, w8, #0xc54",
        0x2CB878: "str wzr, [x9, w8, uxtw]", 0x2CCC80: "ldrb w8, [x20, #0x1d0]",
        0x2CCC84: "tbz w8, #0, #0x2ccd0c", 0x2CCD0C: "ldr w2, [sp, #0x3c]",
        0x2CCD10: "b #0x2ccfd4", 0x2CCD30: "ldr w10, [x20, #0x1cc]",
        0x2CCD34: "cbz w10, #0x2ccf5c", 0x2CCD38: "ldrb w16, [x20, #0x19e]",
        0x2CCD8C: "add x14, x20, #0xf9c", 0x2CCFDC: "mov w11, #0x6334",
        0x2CCFF4: "str w2, [x9, w10, uxtw]", 0x2CE3F0: "retab",
    })
    start, end = 0x2CB678, 0x2CE498  # include blocks after the normal return
    edges = normal_flow(dcp, start, end - 4)
    for branch in (0x2CB6C8, 0x2CB6D8):
        assert reachable(edges, start, branch) and reachable(edges, branch, 0x2CE3F0)
    for pc in (0x2CB6BC, 0x2CB6EC, 0x2CB754, 0x2CB79C, 0x2CB7E4, 0x2CB82C,
               0x2CB878, 0x2CBC00, 0x2CCB10, 0x2CD2D0):
        assert not reachable(edges, start, 0x2CE3F0, omit=pc)
    skip_2d = (0x2CCB10, 0x2CD114)
    assert reachable(edges, start, 0x2CE3F0, skip=skip_2d)
    assert not reachable(edges, start, 0x2CE3F0, skip=skip_2d, omit=0x2CCC80)
    assert not reachable(edges, 0x2CD114, 0x2CCC80)
    assert reachable(edges, 0x2CCD0C, 0x2CCFF4)
    assert reachable(edges, 0x2CCD0C, 0x2CE3F0)
    assert not reachable(edges, 0x2CCD0C, 0x2CE3F0, omit=0x2CCFF4)
    for pc in (0x2CCD38, 0x2CCD8C):
        assert reachable(edges, start, pc) and not reachable(edges, 0x2CCD0C, pc)
        assert not reachable(edges, start, pc, omit=0x2CCC88)
    # Cover all stream-style indexed stores in the enable routine. decode()
    # gives static terms only. It is not a bound on arbitrary pointer aliases.
    indexed = {pc for pc, (op, args) in code(dcp, start, end).items()
               if op.startswith("st") and "uxtw" in args}
    terms = {pc: addr for pc, op, addr, args in
             decode(dcp, "arm", 0, start, end, region=(0, 0x1000000))
             if op.startswith("st") and "uxtw" in args}
    assert len(indexed) == 98 and terms.keys() == indexed
    assert {p: a for p, a in terms.items() if 0xC54 <= a < 0xD64} == {
        0x2CB754: 0xD24, 0x2CB79C: 0xC58, 0x2CB7E4: 0xC9C,
        0x2CB82C: 0xCE0, 0x2CB878: 0xC54,
    }
    writes = {pc for lo, hi in ((0x2C587C, 0x2C8DA0), (0x2C99E0, 0x2D8F50))
              for pc, op, _, args in decode(dcp, "arm", 0, lo, hi, region=(0xC54, 0xD64))
              if op.startswith("st") and "uxtw" in args}
    assert writes == {0x2CB754, 0x2CB79C, 0x2CB7E4, 0x2CB82C, 0x2CB878}
    # Reuse only the equality flags from the previously recorded screen.
    knee = json.loads(ARCHIVE.read_text())["knee"]
    assert knee["scalar_match_fallback"] == [True] * 4 and knee["calculated_equals_stored"]
    return 0x2999A, 0x1FFFFF, 0x533, 0x3FFF


def buffer_limits(dcp, blob, rows):
    """Bind the three bounds checks to the embedded thread names."""
    base = dcp.index(blob)
    desc = dcp.index(struct.pack("<III", base, 0x400000, M3_START))
    gap = word(dcp, desc + 24)
    const, _, size = struct.unpack_from("<III", dcp, desc + 48)
    assert gap == 0x2C and const == base + len(blob) and size == 0x4B4
    # The file concatenates vectors and text. String addresses include the gap.
    labels = {
        0x8141: b"mapper_thr.c", 0x814E: b"mapper_open", 0x81F3: b"init_group_phase",
        0x822B: b"lts_thr.c", 0x8272: b"lts_open", 0x8333: b"ah_thr.c", 0x8373: b"ah_open",
    }
    for address, label in labels.items():
        offset = base + address - gap
        assert const <= offset < const + size and dcp.startswith(label + b"\0", offset)
    for pc, file, name in ((0x286E, 0x8141, 0x814E), (0x2B74, 0x8141, 0x81F3),
                           (0x356C, 0x822B, 0x8272), (0x44D4, 0x8333, 0x8373)):
        assert rows[pc] == f"movw r0, #{file:#x}" and rows[pc + 4] == f"movw r1, #{name:#x}"
        assert rows[pc + 8] == "movt r0, #0x10" and rows[pc + 12] == "movt r1, #0x10"
        assert rows[pc + 20] == "bl #0x6bc0"
    assert {p for p, s in rows.items() if s.endswith(", #0x12000")} == {0x2864, 0x3566, 0x44CE}
    checks = {
        0x2856: "ldr r1, [r5, #0x24]", 0x2858: "movw r2, #0x7010",
        0x2860: "add.w r1, r2, r1, lsl #3", 0x2864: "cmp.w r1, #0x12000",
        0x286C: "blo #0x2886", 0x34FA: "movw sb, #0x6c84", 0x34FE: "movt sb, #0x1000",
        0x351A: "bl #0xe68", 0x3524: "add.w r6, sb, #0x140", 0x352E: "movs r4, #0",
        0x3538: "add.w r0, r4, #0x5000", 0x353C: "add.w r1, r6, r5, lsl #2",
        0x3540: "str r0, [r1, #-0x44]", 0x354A: "bl #0xedc", 0x354E: "add r4, r0",
        0x3562: "add.w r0, r4, #0x5000", 0x356A: "blo #0x3584",
        0x3672: "movw sl, #0x6c84", 0x367A: "movt sl, #0x1000",
        0x3774: "add.w r1, sl, #0x48", 0x3786: "ldr.w r0, [sl, #0x38]",
        0x3E60: "movw sl, #0x6df8", 0x3E68: "movt sl, #0x1000",
        0x3EF8: "add.w r1, sl, #0x20", 0x3F0A: "ldr.w r0, [sl, #0x10]",
        0x4484: "bl #0xe68", 0x4490: "movs r4, #0", 0x44A8: "add.w r0, r4, #0x1e00",
        0x44AC: "add.w r1, sl, r6, lsl #2", 0x44B0: "str.w r0, [r1, #0x110]",
        0x44B6: "bl #0xf06", 0x44BA: "add r4, r0", 0x44CA: "add.w r0, r4, #0x1e00",
        0x44D2: "blo #0x44ec", 0x4700: "add.w r1, sl, #0x5c", 0x4712: "ldr.w r0, [sl, #0x4c]",
        0xF1E: "lsls r0, r0, #2", 0xA98: "movs r2, #0xc4", 0xADA: "ldr.w ip, [sl, r2]",
        0xB20: "add.w r2, r2, #4", 0x20DE: "add.w r2, ip, #0xc4",
    }
    for pc, expected in checks.items():
        assert rows.get(pc) == expected, (hex(pc), rows.get(pc))
    assert 0x38 + 0xC4 == 0x140 - 0x44 and 0x4C + 0xC4 == 0x110
    assert 0x7010 + 8 * 2 == 0x7020 < 0x12000
    assert 0x5000 + 56 * 36 * 2 == 0x5FC0 < 0x12000
    assert 0x1E00 + 56 * 36 * 4 == 0x3D80 < 0x12000


def mapper(dcp, blob, values):
    assert hashlib.sha256(blob).hexdigest() == M3_DIGEST
    md = Cs(CS_ARCH_ARM, CS_MODE_MCLASS | CS_MODE_THUMB)
    md.skipdata = True
    rows = {p: (op + " " + args).strip() for p, _, op, args
            in md.disasm_lite(blob[M3_START:], M3_START)}
    buffer_limits(dcp, blob, rows)
    for target, sites in {
        0x24C0: [0x2BD8, 0x3110, 0x31F0, 0x3208, 0x3310, 0x3348],
        0xF22: [0x24F2], 0x233E: [0x25E4],
        0xA6A: [0x217C, 0x3796, 0x3F1A, 0x4722],
    }.items():
        assert [p for p, s in rows.items() if s == f"bl #{target:#x}"] == sites
    checks = {
        0x9B0: "movw r5, #0x4010", 0x9B8: "movt r5, #0x406b",
        0x9C0: "movw r4, #0x6840", 0x9C4: "movt r4, #0x1000",
        0x9EE: "and r0, r0, #0x7f", 0x9F4: "strh r0, [r4, #2]",
        0x9F6: "ldr r0, [r5, #4]", 0x9FE: "ubfx r1, r0, #0x14, #1",
        0xA02: "ubfx r0, r0, #0x18, #4", 0xA0A: "strh r0, [r4, #6]",
        0xA2E: "strh r1, [r2, #0xa]", 0xA30: "strh r0, [r2, #0x1a]",
        0xA06: "strb.w r1, [r4, #0x30]", 0xA0C: "ldr r0, [r5]",
        0xA0E: "ubfx r0, r0, #0x14, #1", 0xA12: "strb.w r0, [r4, #0x31]",
        0xA1C: "ldr r0, [r0, #0x24]", 0xA24: "and r1, r0, #0x7f",
        0xA28: "ubfx r0, r0, #0x10, #7", 0xA2C: "cmp r6, #8",
        0x26FE: "ldr r0, [r0]", 0x2704: "ubfx r0, r0, #0x18, #4",
        0x270A: "str r0, [r5, #0x24]", 0x2720: "bl #0x28cc",
        0x26E6: "movw r5, #0x6a74", 0x26EC: "movt r5, #0x1000",
        0x2742: "movw r0, #0x8040", 0x275A: "movt r0, #0x4029",
        0x275E: "ldr r0, [r0]", 0x2762: "ubfx r0, r0, #0xc, #0xd",
        0x2766: "str.w r0, [r5, #0x1d0]", 0x276A: "str.w r0, [r5, #0x1cc]",
        0x28D4: "movw r8, #0x6a74", 0x28D8: "movt r8, #0x1000",
        0x2BD4: "ldr.w r0, [r8, #0x1d0]", 0x2BDE: "bne #0x2bcc",
        0x2FB8: "bl #0x3066", 0x2FC4: "b.w #0x3066",
        0x306E: "movw sb, #0x6a74", 0x3072: "movt sb, #0x1000",
        0x30D2: "add.w r6, sb, #0x1d0", 0x3108: "addeq.w r0, sb, #0x1cc",
        0x310C: "ldr r0, [r0]", 0x3120: "movw r8, #0x8020",
        0x3126: "movt r8, #0x4029", 0x31BA: "ldr.w r0, [sb, #0x1d0]",
        0x31BE: "str.w r0, [sb, #0x1cc]", 0x31C2: "ldr.w r0, [r8, #0x20]",
        0x31CA: "ubfx r0, r0, #0xc, #0xd", 0x31D0: "str.w r0, [sb, #0x1d0]",
        0x31E4: "ldr.w r0, [sb, #0x1cc]", 0x31F8: "ldr.w r0, [sb, #0x1d0]",
        0x32D2: "add.w r5, sb, #0x1d0", 0x3308: "addeq.w r0, sb, #0x1cc",
        0x330C: "ldr r0, [r0]", 0x3336: "add.w r1, sb, #0x1d0",
        0x333E: "addeq.w r1, sb, #0x1cc", 0x3342: "ldr r0, [r1]",
        0x2778: "ldr.w r0, [r6, #0xc34]", 0x277C: "lsls r0, r0, #0xd",
        0x2798: "ldr.w r0, [r6, #0xc34]", 0x279E: "bpl #0x2802",
        0x27A0: "movw r4, #0x1000", 0x27A4: "movt r4, #0x4071",
        0x27B2: "bl #0x28cc", 0x27CE: "strh r4, [r3, #2]", 0x27D6: "strh r4, [r3]",
        0x27F0: "strh r1, [r5, #0x20]", 0x2800: "strh r0, [r5, #0x22]",
        0x28E0: "mov r4, r0", 0x2910: "cmp r4, #8", 0x291E: "cmp r4, #4",
        0x2922: "cmp r4, #2", 0x2924: "bne.w #0x2b74",
        0x2934: "strh.w r0, [r8, #0x54]", 0x2962: "strh.w r0, [r8, #0x84]",
        0x2B84: "movw r2, #0x3d9", 0x2B88: "bl #0x6bc0",
        0x2B8C: "cmp r4, #1", 0x2B90: "b #0x2be0",
        0xE70: "ldrh r0, [r0, #6]", 0xEE8: "ldrh r2, [r0, #0x1a]",
        0xEEA: "ldrh r0, [r0, #0xa]", 0xEEC: "subs r0, r2, r0",
        0xEEE: "ldrh r2, [r1, #2]", 0xEF4: "adds r0, #1", 0xEF6: "muls r0, r2, r0",
        0xEF8: "cmp r1, #0", 0xEFA: "mov.w r1, #1", 0xEFE: "it ne",
        0xEF0: "ldrb.w r1, [r1, #0x30]", 0xF00: "movne r1, #2",
        0xF02: "lsls r0, r1", 0xF2A: "ldrb.w r0, [r0, #0x30]",
        0xF22: "movw r0, #0x6840", 0xF26: "movt r0, #0x1000",
        0x24CA: "movw sb, #0", 0x24CE: "movt sb, #0x1000",
        0x24E0: "mov r5, r0", 0x24E2: "str r1, [sp, #8]",
        0x24E4: "ldr.w r1, [sb, #0xd70]", 0x24E8: "str r1, [sp, #4]",
        0x24EA: "ldr.w sl, [sb, #0xd6c]", 0xF2E: "bx lr",
        0x24EE: "ldr.w fp, [sb, #0xc54]", 0x24F6: "cbz r0, #0x2502",
        0x2502: "and r0, fp, #0x1f", 0x2506: "add.w r1, sb, r0, lsl #2",
        0x250A: "ldr.w r5, [r1, #0xc58]", 0x2512: "str r5, [r4, #0x14]",
        0x2514: "ldr.w r0, [r1, #0xce0]", 0x251C: "str r0, [r4, #0x18]",
        0x251E: "ldr.w r2, [r1, #0xc9c]", 0x2528: "strh r2, [r4, #0x10]",
        0x252A: "ldr.w r1, [r1, #0xd24]", 0x2532: "strh r1, [r4, #0x12]",
        0x2534: "bne #0x257e", 0x257E: "subs r2, r0, r5",
        0x2586: "bl #0x7522", 0x258A: "adds r0, #1", 0x2594: "rrx r0, r0",
        0x2598: "str r0, [r4, #0x1c]", 0x25A0: "mov r2, r5",
        0x25A4: "bl #0x7522", 0x25A8: "adds r0, #1", 0x25B2: "rrx r0, r0",
        0x25BC: "str r0, [r4, #0x20]", 0x25BE: "b #0x25e8",
        0x7530: "bl #0x7348", 0x2BC4: "add.w r6, r8, #0x4c",
        0x2BCC: "add.w r1, r6, #0xc", 0x2BD0: "str r5, [r6], #0x30",
        0x20DA: "movw r6, #0xfe80", 0x20E4: "movt r6, #0xffff",
        0x20F4: "ldrh.w r5, [r4, #0x1e8]", 0x20FE: "ldrh.w r5, [r4, #0x1ea]",
        0x20FC: "strh r5, [r0, #0x20]", 0x2106: "strh r5, [r0, #0x30]",
        0x2108: "ldr.w r5, [r4, #0x1ec]", 0x2102: "ldr.w r1, [r4, #0x1f0]",
        0x2114: "str r5, [r0, #0x40]", 0x211A: "str r1, [r0, #0x60]",
        0x2116: "ldr.w r5, [r4, #0x1f4]", 0x2124: "ldr.w r5, [r4, #0x1f8]",
        0x2120: "str.w r5, [r0, #0x80]", 0x212C: "str.w r5, [r0, #0xa0]",
        0x214A: "ldrh.w r1, [r4, #0x1d4]", 0x2154: "str r1, [r2], #4",
        0x214E: "strh.w r0, [r8, r3, lsl #1]", 0x215A: "add.w r6, r6, #0x30",
        0x2158: "cmp r3, #8", 0x215E: "bne #0x20f0", 0x217C: "bl #0xa6a",
        0x2186: "movs r0, #2", 0x219A: "bl #0xb36", 0xE3A: "str.w r1, [r8, #0x58]",
        0xA80: "movw r8, #0xffff", 0xA88: "movt r8, #0x1f",
        0xA9A: "sub.w sb, r8, #0x1e0000", 0xAA8: "ldrh r4, [r3, #0x20]",
        0xAAA: "ldrh r3, [r3, #0x30]", 0xABE: "orr.w lr, r4, r3, lsl #16",
        0xAE2: "bic r6, r6, #0x80000000", 0xAEE: "bic r3, r3, #0x80000000",
        0xAFE: "and.w r3, ip, sb", 0xB18: "adds r1, #2", 0xB1E: "cmp r1, #0x10",
        0x2272: "movw r2, #0x5000", 0x227A: "movt r2, #0x406f",
        0x227E: "ldr r3, [r1, r2]", 0x228A: "str r0, [r1, r2]",
        0x2BF6: "cmp.w r0, #0x1e00", 0x2C06: "cmp.w r0, #0x1000",
        0x2C2C: "cmp.w r0, #0x1e00", 0x3566: "cmp.w r0, #0x12000",
        0x44CE: "cmp.w r0, #0x12000", 0x27DE: "mov.w r1, #0x1c000",
        0x2CB4: "mov.w r1, #0x1c000",
    }
    for pc, expected in checks.items():
        assert rows.get(pc) == expected, (hex(pc), rows.get(pc))
    assert sum(s.startswith("movt ") and s.endswith("#0x406b") for s in rows.values()) == 107
    assert not any(s.startswith("movt ") and s.endswith(("#0x406c", "#0x406d"))
                   for s in rows.values())
    terms = {pc: addr for pc, op, addr, _ in
             decode(blob, "thumb", 0, M3_START, len(blob), region=(0x6B4000, END))}
    assert {pc for pc, addr in terms.items() if addr == TIMING} == {0x9F6, 0x26FE}
    assert not any(in_span(addr, s) for addr in terms.values()
                   for s in (PARAMS, TABLES, ZERO_SPAN))
    # Closest indexed load above the axis block. The base is 0x4700 - 0x1b4,
    # and the source row count is a 7-bit field. Two rows share each word.
    neighbor = {
        0x9EA: "ubfx r1, r0, #8, #7", 0x9F2: "strh r1, [r4, #4]",
        0xE74: "movw r0, #0x6840", 0xE78: "movt r0, #0x1000",
        0xE7C: "ldrh r0, [r0, #4]", 0x42B4: "movw sl, #0x6f48",
        0x42B8: "movt sl, #0x1000", 0x42CA: "bl #0xe74", 0x42CE: "str.w r0, [sl]",
        0x4580: "movw sl, #0x6f48", 0x4586: "movt sl, #0x1000",
        0x459A: "ldr.w r6, [sl]", 0x459E: "movw sb, #0x4700", 0x45A2: "movt sb, #0x406b",
        0x45AC: "cbz r6, #0x45e8", 0x45AE: "movw r2, #0xfe4c",
        0x45B2: "mvn ip, #2", 0x45B6: "movt r2, #0xffff", 0x45BA: "movs r3, #0",
        0x45C0: "and.w r5, ip, r3, lsl #1", 0x45C4: "add r5, sb",
        0x45C6: "ldr r5, [r5, r2]", 0x45CE: "bfc r5, #0xe, #0x12",
        0x45D4: "add.w r3, r3, #1", 0x45E0: "cmp r6, r3", 0x45E6: "bne #0x45c0",
    }
    for pc, expected in neighbor.items():
        assert rows.get(pc) == expected, (hex(pc), rows.get(pc))
    assert terms[0x45C6] == PARAMS[1] == 0x6B4700 - 0x1B4
    assert PARAMS[1] + 4 * 18 == 0x6B4594 and PARAMS[1] + 4 * 64 < TABLES[0]
    # decode() reports peripheral-relative terms for Thumb, including
    # negative relative offsets for the shared region at 0x10000000.
    shared = [(pc, op, addr + 0x40000000) for pc, op, addr, _ in
              decode(blob, "thumb", 0, M3_START, len(blob),
                     region=(0x10000C54 - 0x40000000, 0x10000D64 - 0x40000000))]
    assert [(p, op) for p, op, a in shared if a == 0x10000C54] == [(0x24EE, "ldr")]
    assert all(op.startswith("ld") for _, op, _ in shared)
    assert 0x1E8 - 0x180 == 0x4C + 0xC + 0x10
    assert 0x1D4 - 0x180 == 0x54 and 0x6B42A4 + 8 * 4 == PARAMS[0]
    # The first two groups are active under the checked 0x02000000 layout.
    # These are arithmetic consequences of the endpoint inputs, not readbacks.
    low, high, a, b = values
    def rounded_inverse(v):
        return ((2**32 // v) + 1) >> 1
    result = {
        terms[0xAF2]: a | (b << 16), terms[0xB10]: low, terms[0xB24]: high,
        terms[0xAF6]: rounded_inverse(high - low), terms[0xAFA]: rounded_inverse(low),
    }
    assert result == {0x6B4244: 0x3FFF0533, 0x6B54F4: 0x2999A, 0x6B5514: 0x1FFFFF,
                      0x6B4284: 0x45B, 0x6B42A4: 0x313B}
    assert terms[0xB06] == 0x6B4200 and 0xFFFF < ZERO - 0x6F5000
    return {hex(k): hex(v) for k, v in sorted(result.items())}


def main():
    if not __debug__:
        raise RuntimeError("Run without -O so all static checks are active")
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    dcp = raw[4096:]
    target_defaults(dcp)
    module_enable(dcp)
    boot_and_power(dcp)
    reload_routes(dcp)
    for address in (0x6B44C8, 0x406B44C8, 0x6B8800, 0x406B8800):
        assert struct.pack("<I", address) not in dcp
    layouts = timing_and_default(dcp)
    loads = {key: [rows * 56 * 2 for rows in layout] for key, layout in layouts.items()
             if sum(layout) == 36}
    assert loads == {"base_SFM2": [2240, 1792], "SFM3": [2688, 1344]}
    assert all(sum(lengths) == 4032 for lengths in loads.values())
    print(json.dumps({
        "dcp_sha256": DIGEST,
        "display_targets": display_targets(dcp),
        "validity": validity_stores(dcp),
        "loaded_stage_and_power_gates": "verified static references",
        "control_word_in_basic_config": control_word(dcp),
        "rows_per_group_by_timing": layouts,
        "payload_bytes_if_56_columns_2_bytes_per_zone": loads,
        "common_zero_window_exclusive": list(map(hex, ZERO_SPAN)),
        "mapper_slot0_derived_words_base_plus_4i": mapper(dcp, image(raw), shared_parameters(dcp)),
    }, indent=2))


if __name__ == "__main__":
    main()
