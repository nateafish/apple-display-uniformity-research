"""J604, block 47. Classify every load and two-way decision in the receiver.

Input: the staged DCP image and three previously archived summaries only.
No acquisition, firmware execution, emulation, or hardware requests.
"""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from bcal_boot_order_static import DCP_PARTS, calls, cfg, mandatory, reachable
from bcal_direction import dcp_file
from bcal_validity_writers_static import (
    Base, Sources, empty_attachment, intersect, receiver, verify_spills,
)
from pza_axis_slots_static import check_capacity
from pza_timing_override import verify
from pza_write_window_static import DIGEST

ENTRY, END, SUCCESS = 0x2D7C4C, 0x2D812C, 0x2D8120
ARCHIVE = Path(__file__).resolve().parents[1] / "evidence/local"


def inspect_reads(d, src):
    graph = cfg(d, ENTRY, END)
    reads = {}
    for pc in graph:
        ins = src.ins[pc]
        if ins.mnemonic.startswith("ld"):
            base, = src.destination(ins)
            reads[pc] = base
    by_root = Counter(b.reg if b.kind == "in" else b.kind for b in reads.values())
    assert by_root == {"x1": 48, "stack": 4, "x0": 4}
    assert all(b.pc == ENTRY for b in reads.values() if b.kind == "in")
    assert {pc: b.off for pc, b in reads.items() if b.kind == "stack"} == {
        0x2D7F28: 32, 0x2D7FF0: 24, 0x2D80F8: 24, 0x2D8108: 24,
    }
    assert {pc: b.off for pc, b in reads.items() if b.reg == "x0"} == {
        0x2D7C5C: 0xC0, 0x2D7CE8: 0x2485C, 0x2D7CEC: 0x24860, 0x2D8110: 0x20,
    }
    assert {pc: b.off for pc, b in reads.items() if b.indexed} == {
        0x2D7D68: 0x18, 0x2D7D90: 0x30, 0x2D7F68: 0xE4, 0x2D7F9C: 0xF2, 0x2D7FD0: 0xFE,
    }
    # The only mention of the attachment pointer passes it to the copy.
    # There are no registers x6/x7 used for an additional mode argument.
    refs = {pc for pc in graph if re.search(r"\b[wx][467]\b", src.ins[pc].op_str)}
    assert refs == {0x2D80FC}
    assert src.values(0x2D8104, "x1") == {Base("in", ENTRY, "x4")}
    assert src.values(0x2D8104, "x0") == {Base("in", ENTRY, "x0", 0xF9C)}
    assert {pc for pc in graph if src.ins[pc].mnemonic.startswith("bl")} == {0x2D7F20, 0x2D8104}
    assert not reachable(graph, 0x2D7F20, SUCCESS)
    mandatory(graph, 0x2D8104, SUCCESS, 0x2D810C, 0x2D8110, 0x2D8114, 0x2D8118)
    assert all(len(graph[p]) == 1 for p in range(0x2D8104, SUCCESS, 4))
    assert {p for p in graph if re.search(r"\b[wx]5\b", src.ins[p].op_str)} == {
        0x2D7C7C, 0x2D7C84, 0x2D7CA4, 0x2D809C, 0x2D80BC, 0x2D80D8,
    }
    verify(d, {
        0x2D80FC: "mov x1, x4", 0x2D80D8: "cmp x5, x8", 0x2D80DC: "b.lo #0x2d8128",
        0x2D7CA4: "str x5, [sp, #8]", 0x2D80BC: "str x5, [sp, #8]",
    })
    return dict(by_root)


def two_way_decisions(d):
    graph = cfg(d, ENTRY, END)
    branches = {p: sum(reachable(graph, q, SUCCESS) for q in out)
                for p, out in graph.items() if len(out) == 2}
    assert Counter(branches.values()) == {1: 21, 2: 12}
    # Count branch PCs, not iterations or independent application settings.
    assert {p for p, n in branches.items() if n == 2} == {
        0x2D7D7C, 0x2D7DA4, 0x2D7F50, 0x2D7F58, 0x2D7F7C, 0x2D7F84,
        0x2D7F8C, 0x2D7FB0, 0x2D7FB8, 0x2D7FC0, 0x2D7FE4, 0x2D80D4,
    }
    assert {p for p, n in branches.items() if n == 1} == {
        0x2D7C6C, 0x2D7C78, 0x2D7C7C, 0x2D7C88, 0x2D7CFC, 0x2D7D28, 0x2D7D70,
        0x2D7D98, 0x2D7DB8, 0x2D7DC4, 0x2D7DD0, 0x2D7DDC, 0x2D7E7C, 0x2D7F3C,
        0x2D7F44, 0x2D7F70, 0x2D7FA4, 0x2D7FD8, 0x2D8048, 0x2D80A0, 0x2D80DC,
    }
    verify(d, {
        0x2D7D08: "ldr w8, [x1, #0xc]", 0x2D7D0C: "ands w8, w8, #0xffffff",
        0x2D7D28: "b.eq #0x2d7ef8", 0x2D7D38: "fdiv s0, s0, s1", 0x2D7D40: "mov w10, #0xb",
        0x2D7D60: "ldrh w11, [x8, #0x18]!", 0x2D7D68: "ldrh w12, [x8, x9, lsl #1]",
        0x2D7D6C: "cmp w11, w12", 0x2D7D70: "b.hs #0x2d7ed0", 0x2D7D78: "subs x10, x10, #1",
        0x2D7D7C: "b.ne #0x2d7d64", 0x2D7D84: "mov w11, #0xb", 0x2D7D88: "ldrh w12, [x9, #0x30]!",
        0x2D7D90: "ldrh w13, [x9, x10, lsl #1]", 0x2D7D94: "cmp w12, w13",
        0x2D7D98: "b.hs #0x2d7ed0", 0x2D7DA0: "subs x11, x11, #1", 0x2D7DA4: "b.ne #0x2d7d8c",
        0x2D7DAC: "ldrh w12, [x10, #0x48]!", 0x2D7DB0: "ldrh w11, [x10, #2]",
        0x2D7DB4: "cmp w12, w11", 0x2D7DB8: "b.hs #0x2d7ed0", 0x2D7DBC: "ldrh w12, [x1, #0x4c]",
        0x2D7DC0: "cmp w11, w12", 0x2D7DC4: "b.hs #0x2d7ed0", 0x2D7DC8: "ldrh w11, [x1, #0x4e]",
        0x2D7DCC: "cmp w12, w11", 0x2D7DD0: "b.hs #0x2d7ed0", 0x2D7DD4: "ldrh w12, [x1, #0x50]",
        0x2D7DD8: "cmp w11, w12", 0x2D7DDC: "b.hs #0x2d7ed0",
    })
    verify(d, {
        0x2D7E60: "ldrb w8, [x1, #0xe2]", 0x2D7E68: "ldrb w9, [x1, #0xf0]",
        0x2D7E70: "ldrb w10, [x1, #0xfc]", 0x2D7E78: "cmp w8, #6", 0x2D7E7C: "b.ls #0x2d7f38",
        0x2D7F38: "cmp w9, #6", 0x2D7F3C: "b.hi #0x2d7e80", 0x2D7F40: "cmp w10, #6",
        0x2D7F44: "b.hs #0x2d7e80", 0x2D7F4C: "add x11, x1, #0xe4", 0x2D7F50: "cbz w8, #0x2d7f80",
        0x2D7F54: "subs w12, w8, #1", 0x2D7F58: "b.eq #0x2d7f80",
        0x2D7F68: "ldrh w15, [x11, x13, lsl #1]", 0x2D7F6C: "cmp w14, w15",
        0x2D7F70: "b.hs #0x2d8074", 0x2D7F7C: "b.ne #0x2d7f64", 0x2D7F80: "add x12, x1, #0xf2",
        0x2D7F84: "cbz w9, #0x2d7fb4", 0x2D7F88: "subs w13, w9, #1", 0x2D7F8C: "b.eq #0x2d7fb4",
        0x2D7F9C: "ldrh w16, [x12, x14, lsl #1]", 0x2D7FA0: "cmp w15, w16",
        0x2D7FA4: "b.hs #0x2d8074", 0x2D7FB0: "b.ne #0x2d7f98", 0x2D7FB4: "add x13, x1, #0xfe",
        0x2D7FB8: "cbz w10, #0x2d7fe8", 0x2D7FBC: "subs w14, w10, #1", 0x2D7FC0: "b.eq #0x2d7fe8",
        0x2D7FD0: "ldrh w17, [x13, x15, lsl #1]", 0x2D7FD4: "cmp w16, w17",
        0x2D7FD8: "b.hs #0x2d8074", 0x2D7FE4: "b.ne #0x2d7fcc",
    })
    verify(d, {
        0x2D7FF4: "madd w8, w10, w9, w8", 0x2D7FF8: "mov w9, #0x38c1",
        0x2D802C: "ldr w11, [x1, #0x118]", 0x2D8030: "movk w9, #2, lsl #16",
        0x2D8034: "mul w8, w8, w11", 0x2D803C: "lsl w8, w8, #1", 0x2D8040: "str w8, [x15, #0x1c8]",
        0x2D8044: "cmp w8, w9", 0x2D8048: "b.lo #0x2d809c", 0x2D809C: "cmp w8, w5",
        0x2D80A0: "b.ls #0x2d80d4", 0x2D80D4: "cbz w8, #0x2d8108",
    })
    return len(branches)


def active_sources(d, src, stores):
    hits = [(p, n, b.off) for p, n, bases in stores + list(src.bulk()) for b in bases
            if b.kind == "in" and b.reg == "x0" and intersect(0xC0, 0xC1, b, n)]
    assert hits == [(pc, 1, 0xC0) for pc in (0x2CB328, 0x2CF020, 0x2D8494)]
    assert src.values(0x2CB328, "x19") == {Base("in", 0x2CB150, "x2")}
    branch, _ = calls(d, DCP_PARTS, [0x2CB150])
    assert branch[0x2CB150] == [0x2CA760, 0x2CA884]
    verify(d, {
        0x2CA75C: "mov w2, wzr", 0x2CA760: "bl #0x2cb150", 0x2CA880: "mov w2, #1",
        0x2CA884: "bl #0x2cb150", 0x2CB168: "add x8, x0, #0x27, lsl #12",
        0x2CB16C: "add x8, x8, #0xf7e", 0x2CB170: "ldrb w8, [x8]", 0x2CB174: "tbz w8, #0, #0x2cb180",
        0x2CB17C: "b #0x2cb32c", 0x2CB180: "mov w19, w2", 0x2CB18C: "cbz w2, #0x2cb21c",
        0x2CB320: "blraa x8, x16", 0x2CB328: "strb w19, [x20, #0xc0]",
        0x2CF020: "strb wzr, [x19, #0xc0]", 0x2D8494: "strb wzr, [x0, #0xc0]",
    })
    return [hex(p) for p, _, _ in hits]


def intact_record(d):
    # Upper bounds on actual submitted v1 records, not a synthetic input.
    verify(d, {
        0x1B731C: "ldr w8, [x1, #8]", 0x1B7320: "lsr w9, w8, #2", 0x1B7324: "cmp w9, #0xcbc",
        0x1B7328: "b.hi #0x1b7530", 0x1B7344: "lsl w8, w8, #2", 0x1B7348: "sub w8, w8, #0xc",
        0x1B7388: "str x8, [x19, #0x20]", 0x1B74C8: "ldrb w2, [x9]", 0x1B74E0: "cmp w2, #6",
        0x1B74E4: "b.hi #0x1b7530", 0x1B74EC: "ldrb w12, [x11]", 0x1B7504: "cmp w12, #5",
        0x1B7508: "b.hi #0x1b7530", 0x1B7510: "ldrb w11, [x11]", 0x1B7528: "cmp w11, #6",
        0x1B752C: "b.ls #0x1b754c", 0x1B7554: "add x1, x20, #0xe4", 0x1B7558: "bl #0x1c2478",
        0x1B7568: "add x1, x20, #0xf2", 0x1B756C: "bl #0x1c2478", 0x1B7580: "add x1, x8, #0xfe",
        0x1B7584: "bl #0x1c2478", 0x1C2478: "ldr x9, [x0, #8]", 0x1C247C: "cmp x9, x2, lsl #1",
        0x1C2480: "b.hs #0x1c248c", 0x1C24B0: "ldrh w11, [x9], #2", 0x1C24B4: "stp x9, x10, [x0]",
        0x1C24BC: "strh w11, [x1, x8, lsl #1]", 0x1C24C4: "subs x2, x2, #1",
    })
    check_capacity(d)
    old = ARCHIVE / "2026-12-20-bcal"
    summary = json.loads((old / "summary.json").read_text())
    status = json.loads((old / "status.json").read_text())
    axes = json.loads((ARCHIVE / "2026-12-24-bcal/axis-optical.json").read_text())["axes"]
    assert status["build"] == "26D5036g" and summary["panel_match"]
    assert summary["child_counts"]["BCAL"] == 1
    a, b, c = axes["sample_counts"]
    assert (a, b, c) == (4, 1, 2)
    for key, n in zip("ABC", (a, b, c)):
        points = axes[key]
        assert len(points) == n and all(u < v for u, v in zip(points, points[1:]))
    stride = a + b*c
    assert summary["shape"] == [36, 56, stride]
    assert summary["sample_offset"] == 217 + 2*(a+b+c) == 231
    size = summary["bcal_body_bytes"]
    nbytes = 36*56*2*stride
    assert size == 24424 and size - summary["sample_offset"] == nbytes + 1
    target = status["offline"]["target"]
    assert target["sample_bytes"] == nbytes == 24192
    rounded = ((nbytes + 16383) // 16384) * 16384
    assert rounded == target["rounded_buffer_bytes"] == 32768
    # The record's size field is in 4-byte words. It includes the header.
    max_body = 4*((0xCBC << 2) + 3) - 12
    assert max_body == 52160 and max_body // (36*56*2) == 12
    assert nbytes <= rounded < max_body < 0x238C1
    return {"historical_record_build": status["build"], "sample_bytes": nbytes,
            "attachment_bytes": rounded, "v1_max_body": max_body,
            "max_samples_per_zone_by_record_length": 12}


def main():
    if not __debug__:
        raise RuntimeError("Run without -O so the assertions are active.")
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    d = raw[4096:]
    src = Sources(d)
    stores = list(src.stores())
    verify_spills(d, stores)
    receiver(d, src)
    empty_attachment(d)
    print(json.dumps({"check": "PASS", "static_only": True, "dcp_sha256": DIGEST,
                      "load_sites": inspect_reads(d, src),
                      "branch_sites": two_way_decisions(d),
                      "active_fixed_x0_stores": active_sources(d, src, stores),
                      **intact_record(d)}, indent=2))


if __name__ == "__main__":
    main()
