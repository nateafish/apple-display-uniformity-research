"""Static, same-build comparison of J604 ADCL record selection.

Pin the two installed loader slices, iBoot and DCP. Only disassemble and
look at control-flow edges. Read archived counts, never the panel's data.
"""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

from bcal_boot_order_static import (DCP_PARTS, IBOOT_DIGEST, calls, cfg,
                                    mandatory, reachable, slot)
from bcal_direction import dcp_file
from bcal_loader_sources_static import slices
from pza_timing_override import code, verify, word
from pza_write_window_static import DIGEST

LOCAL = Path(__file__).resolve().parents[1] / "evidence/local"
TABLE = LOCAL / "2026-12-26-bcal/adcl-dispatch.csv"
PANEL = {"BCAL": 1, " PRC": 72, "PSFA": 1, "PSFM": 1}
HOST_GATES = {"BLAH", "BLSP", "BLTS", "RXTK", "BCAL", "PSFA", "PSFM", "QETC"}


def signed(n, bits):
    sign = 1 << (bits-1)
    return ((n & (sign*2-1)) ^ sign) - sign


def targets(d, start, end, early_return, tail_step):
    """Extract equality branches for literal FourCCs, not comparison pivots."""
    out = {}
    for pc in range(start, end, 4):
        if word(d, pc) & 0xffe0ffff != 0x6b00013f:  # cmp w9, Wm
            continue
        b = word(d, pc+4)
        assert b & 0xff000010 == 0x54000000
        if b & 15 not in (0, 1):
            continue
        entry = pc+8 if b & 1 else pc+4+4*signed(b >> 5, 19)
        # DCP shares this one equality test across three loaded immediates.
        highs = [pc-4] if pc != 0x1B6AEC else [pc-4, 0x1B6ABC, 0x1B69D8]
        for high in highs:
            low = high-4
            reg = word(d, pc) >> 16 & 31
            assert word(d, low) & 0xffe0001f == 0x52800000 | reg
            assert word(d, high) & 0xffe0001f == 0x72a00000 | reg
            tag = ((word(d, high) >> 5 & 65535) << 16) | (word(d, low) >> 5 & 65535)
            tag = tag.to_bytes(4, "big").decode("ascii")
            dst = 0
            if entry != early_return:
                tail = entry + tail_step
                if word(d, tail) & 0xfc000000 != 0x14000000:
                    # A few host handlers forward two more arguments.
                    assert (word(d, entry+4), word(d, entry+8)) == (0xaa0403e2, 0xaa0503e3)
                    tail += 8
                assert word(d, tail) & 0xfc000000 == 0x14000000
                dst = tail + 4*signed(word(d, tail), 26)
                assert dst > 0 and not start <= dst < end
            assert tag not in out
            out[tag] = (pc, entry, dst)
    return out


def sites(d, start, end):
    return [pc for pc in range(start, end, 4)
            if word(d, pc) & 0x7fffffe0 == (0x52800000 | (0x1c7b << 5))]


def checks(d, entries, start, end):
    """Verify the actual parser-relative byte load and branch after each literal."""
    out = {}
    for pc in sites(d, start, end):
        (tag,) = [k for k, (_, _, dst) in entries.items() if 0 < dst <= pc < dst+0x60]
        assert tag not in out
        reg = word(d, pc) & 31
        add = pc+16 if tag == "  CA" else pc+4
        load = add+12 if tag in {"LCOD", "PDCc"} else add+4
        dest = 8 if tag == "  CA" else reg
        assert word(d, add) == 0x8b000000 | reg << 16 | dest  # add Xd, x0, Xm
        assert word(d, load) == 0x39400008 | dest << 5  # ldrb w8, [Xd]
        branch = load+4
        if word(d, branch) & 0xfff8001f == 0x36000008:  # tbz w8,#0
            width = 14
        else:
            if word(d, branch) in (0x52800034, 0x52800035):  # default true in w20/w21
                branch += 4
            assert word(d, branch) == 0x7100051f  # cmp w8, #1
            branch += 4
            assert word(d, branch) & 0xff00001f == 0x54000001
            width = 19
        skip = branch + 4*signed(word(d, branch) >> 5, width)
        assert branch < skip
        out[tag] = (pc, branch, skip)
    return out


def loader_map(d, arch):
    x = arch == "arm64e.x1"
    bounds = (0xB410, 0xBD64, 0xB4F4, 24) if x else (0xB57C, 0xC0B0, 0xB660, 36)
    table = targets(d, *bounds)
    assert len(table) == 47
    assert {k for k, (_, _, t) in table.items() if not t} == {
        "3EDG", "SPEC", "CLUT", "DNIT", "3LUT", "3SLO"}
    assert len({t for _, _, t in table.values() if t}) == 40
    gates = checks(d, table, 0x8800, 0x34000)
    assert gates.keys() == HOST_GATES
    assert sites(d, 0x1000, 0x8800) == [0x1D20 if x else 0x1DE8]
    prc = table[" PRC"][2]
    assert prc == (0xEAC4 if x else 0xEE40)
    # PRC still checks version and count. ADCLLoadAll is absent at this entry.
    verify(d, {prc+0x20: "ldr w8, [x1, #4]", prc+0x24: "lsr w9, w8, #0x10",
               prc+0x28: "cmp w9, #4"})
    for tag in ["BCAL", "PSFA"]:
        _, _, skip = gates[tag]
        assert word(d, skip) == 0x52800033  # mov w19, #1
        ret = skip+4+4*signed(word(d, skip+4), 26)
        assert word(d, skip+4) & 0xfc000000 == 0x14000000
        verify(d, {ret + (24 if tag == "PSFA" else 0): "mov x0, x19"})
    _, branch, skip = gates["PSFM"]
    verify(d, {branch-8: "mov w21, #1", skip+24: "mov x0, x21"})
    return table, gates


def dcp_map(d):
    table = targets(d, 0x1B675C, 0x1B6EF4, 0x1B6850, 16)
    assert len(table) == 44
    # Two extra predecessors for the shared literal test. The three Als*
    # labels use an immediate mask instead of a CMP W9 with equality edge.
    verify(d, {
        0x1B6788: "mov w8, #1", 0x1B6850: "ldp x29, x30, [sp, #0x10]", 0x1B6854: "mov w0, w8",
        0x1B685C: "retab", 0x1B69DC: "b #0x1b6aec", 0x1B6AC0: "b #0x1b6aec", 0x1B6AEC: "cmp w9, w10",
        0x1B6AF0: "b.eq #0x1b6850", 0x1B6958: "mov w10, #0x8cbc",
        0x1B695C: "movk w10, #0xbe93, lsl #16", 0x1B6960: "add w10, w9, w10",
        0x1B6964: "cmp w10, #0xe", 0x1B6968: "b.hi #0x1b6980", 0x1B696C: "mov w11, #1",
        0x1B6970: "lsl w10, w11, w10", 0x1B6974: "mov w11, #0x4011", 0x1B6978: "tst w10, w11",
        0x1B697C: "b.ne #0x1b6850", 0x1B6980: "mov w8, #0x414c",
        0x1B6984: "movk w8, #0x4243, lsl #16", 0x1B6988: "cmp w9, w8", 0x1B698C: "b.ne #0x1b6ea8",
        0x1B69A0: "b #0x1b7304",
    })
    for i in range(15):
        if (0x4011 >> i) & 1:
            tag = (i + 2**32 - 0xBE938CBC).to_bytes(4, "big").decode("ascii")
            assert tag in {"AlsD", "AlsH", "AlsR"} and tag not in table
            table[tag] = (0x1B6978, 0x1B6850, 0)
    assert len(table) == 47 and len({c for _, _, c in table.values() if c}) == 38
    gates = checks(d, table, 0x1B6EF4, 0x1C6B24)
    assert len(gates) == 25 and not HOST_GATES.intersection(gates)
    assert gates[" PRC"] == (0x1B9C90, 0x1B9CA0, 0x1B9E04)
    assert not [(pc, args) for pc, (op, args) in code(d, 0x1B7304, 0x1B7670).items()
                if "#0x1c7b" in args]
    # Match descriptor arguments for this panel. PRC leaves at the prologue
    # when the parser flag is clear, before the v2 version/length path.
    verify(d, {
        0x1B731C: "ldr w8, [x1, #8]", 0x1B732C: "ldr w9, [x1, #4]",
        0x1B7330: "cmp w9, #0x10, lsl #12", 0x1B7334: "b.ne #0x1b7530", 0x1B7604: "mov w0, #0x2f",
        0x1B7608: "mov w2, #0x120", 0x1B7610: "blraaz x8", 0x1B761C: "cbz w0, #0x1b7640",
        0x1B7638: "mov w19, #1", 0x1B7658: "mov w19, wzr", 0x1B7538: "mov w0, w19",
        0x1B8D48: "mov w0, #0x35", 0x1B8D4C: "mov w2, #0x38", 0x1B8D50: "blraaz x8",
        0x1B9288: "mov w0, #0x35", 0x1B928C: "mov w2, #0x38", 0x1B9290: "blraaz x8",
        0x1B9C90: "mov w8, #0x1c7b", 0x1B9C94: "add x8, x0, x8", 0x1B9C98: "ldrb w8, [x8]",
        0x1B9C9C: "cmp w8, #1", 0x1B9CA0: "b.ne #0x1b9e04", 0x1B9CA4: "ldp w9, w8, [x1, #4]",
        0x1B9CB4: "cmp w9, #4", 0x1B9CB8: "b.ne #0x1b9d4c", 0x1B9D80: "cmp w9, #2",
        0x1B9E04: "mov w0, #1", 0x1B9E08: "b #0x1b9e30", 0x1B9E4C: "retab",
    })
    return table, gates


def iteration(d):
    here, next_pc = 0x1C4628, 0x1C46EC
    branches, _ = calls(d, DCP_PARTS, (0x1C4484, 0x1B675C, 0x1B7304))
    assert branches == {0x1C4484: [0x2FCB4C, 0x2FF98C],
                        0x1B675C: [0x1C4680, 0x2FF4C4, 0x2FF5A4], 0x1B7304: [0x1B69A0]}
    verify(d, {
        0x1C44DC: "mov x20, x1", 0x1C44E0: "mov x19, x0", 0x1C44F4: "bl #0x1b5d20",
        0x1C44FC: "mov w9, #0x434c", 0x1C4500: "movk w9, #0x4144, lsl #16",
        0x1C450C: "b.ne #0x1c454c", 0x1C4518: "lsl x9, x8, #2", 0x1C4520: "b.ls #0x1c45dc",
        0x1C45DC: "ldr w10, [sp, #0x74]", 0x1C45E4: "cmp w10, #0x50, lsl #12",
        0x1C45E8: "b.ne #0x1c45fc", 0x1C45F4: "add x23, x20, #0x24", 0x1C4604: "add x23, x20, #0xc",
        0x1C4614: "mov w25, #0xc", 0x1B5D38: "ldr w9, [x10]", 0x1B5D3C: "str w9, [x1]",
        0x1B5D58: "ldr w11, [x11]", 0x1B5D5C: "str w11, [x1, #4]", 0x1B5D7C: "ldr w12, [x12]",
        0x1B5D80: "str w12, [x1, #8]", 0x1C4628: "cmp w24, #0xd", 0x1C462C: "b.lo #0x1c4754",
        0x1C4638: "stp x23, x25, [sp, #0x90]", 0x1C463C: "bl #0x1b5d20",
        0x1C4640: "ldr w20, [sp, #0x78]", 0x1C4644: "ldr w8, [sp, #0x70]",
        0x1C4648: "cbz w20, #0x1c46f4", 0x1C4650: "lsl x27, x20, #2", 0x1C4654: "cmp x27, x9",
        0x1C4658: "b.hi #0x1c46f4", 0x1C465C: "cbz w8, #0x1c46f4", 0x1C4660: "sub x24, x9, #0xc",
        0x1C4668: "cbnz x8, #0x1c4594", 0x1C466C: "add x23, x23, #0xc", 0x1C4670: "mov x0, x19",
        0x1C4674: "mov x1, x23", 0x1C4678: "mov w2, w24", 0x1C467C: "add x3, sp, #0x70",
        0x1C4680: "bl #0x1b675c", 0x1C4684: "tbnz w0, #0, #0x1c46c8", 0x1C46C4: "bl #0x30938",
        0x1C46C8: "subs x8, x20, #3", 0x1C46CC: "b.lo #0x1c4594", 0x1C46D8: "sub x10, x27, #0xc",
        0x1C46DC: "subs x24, x9, x10", 0x1C46E0: "b.lo #0x1c4598",
        0x1C46E4: "add x23, x23, x8, lsl #2", 0x1C46EC: "cbz x8, #0x1c4628", 0x1C4750: "bl #0x30938",
        0x1C4754: "ldr x8, [x19, #0x1650]",
    })
    assert d.startswith(b"Parser e: failed to process block", 0x8264C1)
    assert d.startswith(b"Parser e: block %s not well formed", 0x8264E7)
    graph = cfg(d, here, 0x1C4758)
    mandatory(graph, here, next_pc, 0x1C463C, 0x1C4680, 0x1C46C8, 0x1C46E4)
    assert graph[0x1C4684] == {0x1C4688, 0x1C46C8}
    mandatory(graph, 0x1C4688, next_pc, 0x1C46C4, 0x1C46C8)
    mandatory(graph, 0x1C46F4, 0x1C4754, 0x1C4750)
    assert not reachable(graph, 0x1C46F4, here)
    outer = cfg(d, 0x1C4484, 0x1C6B28)
    assert not reachable(outer, 0x1C4754, here)
    assert outer[0x1C68D8] == {0x1C4598}


def stage(ib, d):
    # STG_ is a four-byte field. The on-disk zero, loader default and
    # conditional stage check are distinct from the live value.
    assert ib.startswith(b"iBootStage2 for j604", 0x280)
    assert ib.startswith(b"boot-stage\0" + b"2\0", 0x276E3A)
    verify(ib, {
        0x52D8: "adrp x0, #0x276000", 0x52DC: "add x0, x0, #0xe3a", 0x52E0: "adrp x4, #0x276000",
        0x52E4: "add x4, x4, #0xe45", 0x52E8: "add x2, x0, #0xb", 0x52EC: "add x6, x4, #2",
        0x52F0: "bl #0x550c", 0x5528: "b #0x11a104", 0x101B60: "mov w4, #0x475f",
        0x101B64: "movk w4, #0x5354, lsl #16", 0x101B68: "bl #0x16381c",
        0x101B6C: "tbz w0, #0, #0x101ba4", 0x101B70: "adrp x0, #0x276000",
        0x101B74: "add x0, x0, #0xe3a", 0x101B88: "mov x4, #0", 0x101B8C: "bl #0x119b64",
        0x101B90: "mov x5, x0", 0x101B98: "mov w4, #0x475f", 0x101B9C: "movk w4, #0x5354, lsl #16",
        0x101BA0: "bl #0x163974", 0x119B7C: "mov x19, x4", 0x119BAC: "cbz x0, #0x119bc0",
        0x119BBC: "ldr x19, [x0, #0x60]", 0x119BD4: "mov x0, x19", 0x16398C: "stur w5, [x29, #-4]",
        0x1639A4: "mov w5, #4", 0x1639A8: "bl #0x163780",
    })
    assert d[0x9FFE1A:0x9FFE1E][::-1] == b"STG_"
    assert (word(d, 0x9FFE1E), word(d, 0x9FFE22)) == (4, 0)
    assert d.startswith(b"[AFK]_loadedInBootStage", 0xB98E03)
    assert d.startswith(b"[AFK]%s iBootStage", 0xB9910A)
    slot(d, 0x86B490, 0x218, 0x183F20, 0x6045)
    slot(d, 0x86B490, 0x188, 0x1803A0, 0x9FDF)
    verify(d, {
        0x183F34: "bl #0x17fbd8", 0x17FBEC: "adrp x1, #0x9ff000", 0x17FBF0: "add x1, x1, #0xe1e",
        0x17FBF4: "ldr w2, [x1], #4", 0x17FBF8: "add x0, x0, #0x9c", 0x17FBFC: "bl #0x59fc",
        0x1803A0: "ldr w0, [x0, #0x9c]", 0x1803A4: "ret", 0x184B1C: "ldr w8, [x19, #0x9c]",
        0x184B34: "adrp x0, #0xb98000", 0x184B38: "add x0, x0, #0xe03",
        0x188264: "adrp x1, #0x9ff000", 0x188268: "add x1, x1, #0xe1e", 0x18826C: "ldr w2, [x1], #4",
        0x188270: "add x0, x19, #0x64", 0x188274: "bl #0x59fc", 0x18827C: "ldur w2, [x19, #0x64]",
        0x188290: "adrp x0, #0xb99000", 0x188294: "add x0, x0, #0x10a",
        0x2FCA70: "ldr x0, [x8, #0x58]", 0x2FCA84: "mov x17, #0x188",
        0x2FCA90: "movk x16, #0x9fdf, lsl #48", 0x2FCA94: "blraa x8, x16", 0x2FCA98: "cmp w0, #4",
        0x2FCA9C: "b.ne #0x2fcafc", 0x2FCAA0: "mov w0, #1", 0x2FCAA4: "b #0x2fcb30",
        0x2FCB28: "mov w1, #0x12d", 0x2FCB2C: "bl #0x1ac064", 0x2FCB30: "ldr x8, [x19, #0x158]",
        0x2FCB34: "mov w9, #0x1c7b", 0x2FCB44: "strb w0, [x9]", 0x2FCB4C: "bl #0x1c4484",
        0x2FF260: "mov x17, #0x188", 0x2FF26C: "movk x16, #0x9fdf, lsl #48", 0x2FF274: "cmp w0, #4",
        0x2FF278: "b.ne #0x2ff284", 0x2FF27C: "mov w0, #1", 0x2FF280: "b #0x2ff2b0",
        0x2FF2A8: "mov w1, #0x12d", 0x2FF2AC: "bl #0x1ac064", 0x2FF2B0: "ldr x20, [x19, #0x158]",
        0x2FF2B4: "mov w8, #0x1c7b", 0x2FF2BC: "strb w0, [x8]", 0x2FF904: "ldr x0, [x8, #0x58]",
        0x2FF918: "mov x17, #0x188", 0x2FF924: "movk x16, #0x9fdf, lsl #48",
        0x2FF928: "blraa x8, x16", 0x2FF92C: "cmp w0, #4", 0x2FF930: "b.ne #0x2ff93c",
        0x2FF934: "mov w0, #1", 0x2FF938: "b #0x2ff970", 0x2FF968: "mov w1, #0x12d",
        0x2FF96C: "bl #0x1ac064", 0x2FF970: "ldr x8, [x19, #0x158]", 0x2FF974: "mov w9, #0x1c7b",
        0x2FF984: "strb w0, [x9]", 0x2FF98C: "bl #0x1c4484",
    })
    # An enumerated name and a conditional parser do not establish that
    # the setting is available on a running machine.
    assert 0x281BCC + signed(word(d, 0x282C34+301*4), 32) == 0x282524
    verify(d, {
        0x281BC0: "adrp x17, #0x282000", 0x281BC4: "add x17, x17, #0xc34",
        0x281BC8: "ldrsw x16, [x17, x16, lsl #2]", 0x281BCC: "adr x17, #0x281bcc",
        0x281BD0: "add x16, x17, x16", 0x281BD4: "br x16", 0x282524: "adrp x23, #0x82e000",
        0x282528: "add x23, x23, #0x703", 0x28252C: "b #0x281c48", 0x281C48: "bl #0x33b420",
        0x281C4C: "cbz w0, #0x281cbc", 0x281C50: "mov x0, x23", 0x281C58: "mov w2, #4",
        0x281C5C: "bl #0x19fc0", 0x281C60: "cbz w0, #0x281cbc", 0x281C7C: "mov x17, #0x6b8",
        0x281C88: "mov w1, w20", 0x281C8C: "mov w2, w24", 0x281C94: "blraa x8, x16",
        0x1AC0A0: "cbz x20, #0x1ac118", 0x1AC0AC: "cmp w19, w8", 0x1AC0B0: "b.eq #0x1ac0c0",
        0x1AC0E0: "cbz w0, #0x1ac130", 0x1AC118: "mov w8, wzr", 0x1AC124: "and w0, w8, #1",
        0x1AC130: "ldrb w8, [x20, #0x40]", 0x1AC134: "b #0x1ac11c",
    })
    assert d.startswith(b"iomfb_RuntimeProperty_ADCLLoadAll\0", 0x82E703)


def render(maps):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    blocks = ["dcp", "host", "host_x1"]
    fields = ["compare_or_test", "handler", "full_flag_literal", "conditional", "flag_false_path"]
    writer.writerow(["fourcc", "cached_count", "direct_flag_check"] +
                    [b+"_"+s for b in blocks for s in fields])
    keys = maps[0][0].keys()
    assert all(t.keys() == keys for t, g in maps)
    assert maps[1][1].keys() == maps[2][1].keys()
    for tag in sorted(keys):
        gate = "DCP" if tag in maps[0][1] else "host" if tag in maps[1][1] else "neither"
        row = [tag, PANEL.get(tag, ""), gate]
        for table, checks_by_tag in maps:
            pc, _, handler = table[tag]
            row.extend([hex(pc), hex(handler) if handler else "early_return"])
            row.extend(map(hex, checks_by_tag[tag]) if tag in checks_by_tag else ["", "", ""])
        writer.writerow(row)
    return out.getvalue()


def audit():
    archived = json.loads((LOCAL / "2026-12-20-bcal/summary.json").read_text())
    assert archived["panel_match"] and archived["child_counts"] == PANEL
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    d = raw[4096:]
    ib = dcp_file("*/boot/*/usr/standalone/firmware/iBoot.img4", expected_size=3108104, macho=False)
    assert hashlib.sha256(ib).hexdigest() == IBOOT_DIGEST
    stage(ib, d)
    iteration(d)
    maps = [dcp_map(d)] + [loader_map(image, name) for name, image in slices()]
    return render(maps)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", action="store_true", help="emit the address table to stdout")
    args = parser.parse_args()
    output = audit()
    if args.csv:
        print(output, end="")
    else:
        assert output == TABLE.read_text(), "archived dispatch table mismatch"
        print("PASS: 47 tags, 25 DCP and 8 host full-flag checks, no overlap")
