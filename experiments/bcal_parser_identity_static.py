"""Trace the two J604 ADCL objects and the incoming edges to block 47.

No firmware execution. Scan A64 code and pin all measurements to one DCP.
"""
import hashlib
import json
import struct

from bcal_boot_order_static import (
    DCP_PARTS, DISPLAY, MAIN, SECONDARY, SERVICE, calls, slot,
)
from bcal_direction import dcp_file
from bcal_registration_static import code_refs
from bcal_validity_writers_static import Base, Sources
from bcal_vendor_replay_static import parser_pair
from pza_timing_override import verify, word
from pza_write_window_static import DIGEST

BODIES = ((0x1B675C, 0x1B6EF4), (0x1B7304, 0x1B7670), (0x1C4484, 0x1C6BE4))
SENDERS = ((0x2FC9DC, 0x2FCB80), (0x2FF144, 0x2FF888), (0x2FF888, 0x2FFB08))


def external_edges(d, bodies):
    # Include conditional branches to an interior instruction, not only BL
    # to the prologue. ADR and ADRP/ADD pairs are checked separately.
    edges = {}
    for start, end in DCP_PARTS:
        for n, (v,) in enumerate(struct.iter_unpack("<I", d[start:end])):
            pc = start + 4*n
            if v & 0x7C000000 == 0x14000000:
                bits, field = 26, v
            elif v & 0xFF000000 == 0x54000000 or v & 0x7E000000 == 0x34000000:
                bits, field = 19, v >> 5
            elif v & 0x7E000000 == 0x36000000:
                bits, field = 14, v >> 5
            else:
                continue
            sign = 1 << (bits-1)
            dest = pc + 4*(((field & (2*sign-1)) ^ sign) - sign)
            if any(a <= dest < b and not a <= pc < b for a, b in bodies):
                edges[pc] = dest
    return edges


def incoming(d):
    edges = external_edges(d, BODIES)
    assert edges == {
        0x2FCB4C: 0x1C4484, 0x2FF98C: 0x1C4484,
        0x1C4680: 0x1B675C, 0x2FF4C4: 0x1B675C, 0x2FF5A4: 0x1B675C,
        0x1B69A0: 0x1B7304,
    }
    addresses = {p for a, b in BODIES for p in range(a, b, 4)}
    refs = {k: v for k, v in code_refs(d, addresses).items() if v}
    assert refs == {p: [(p, p)] for p in (0x1C5478, 0x1C64E8)}
    # The two low-word matches in the non-A64 area sit in numeric sequences,
    # with neither the 0x8011 method-pointer prefix nor a zero high word.
    candidates = {p: word(d, p) for p in range(DCP_PARTS[-1][1], len(d)-7, 4)
                  if word(d, p) in addresses}
    assert candidates == {0x3FD148: 0x1B6E00, 0x3FD42C: 0x1C5800}
    assert all(word(d, p+4) != 0 and word(d, p+4) >> 16 != 0x8011 for p in candidates)
    verify(d, {
        0x1C5474: "ldrsw x16, [x17, x16, lsl #2]", 0x1C5478: "adr x17, #0x1c5478",
        0x1C547C: "add x16, x17, x16", 0x1C64E4: "ldrsw x16, [x17, x16, lsl #2]",
        0x1C64E8: "adr x17, #0x1c64e8", 0x1C64EC: "add x16, x17, x16", 0x1B6980: "mov w8, #0x414c",
        0x1B6984: "movk w8, #0x4243, lsl #16", 0x1B6988: "cmp w9, w8", 0x1B698C: "b.ne #0x1b6ea8",
        0x1B6994: "mov x1, x3", 0x1B69A0: "b #0x1b7304",
    })
    return len(edges)


def trace_arguments(d):
    src = Sources(d, regions=BODIES + SENDERS)
    # No alternative definition of the parser pointer reaches any call.
    for entry, site, load, reg in (
        (0x2FC9DC, 0x2FCB4C, 0x2FCB30, "x8"),
        (0x2FF144, 0x2FF4C4, 0x2FF2B0, "x20"),
        (0x2FF144, 0x2FF5A4, 0x2FF2B0, "x20"),
        (0x2FF888, 0x2FF98C, 0x2FF970, "x8"),
    ):
        assert src.values(site, "x0") == {Base("load", load, reg)}
        assert src.destination(src.ins[load]) == {Base("in", entry, "x0", 0x158)}
    assert src.values(0x1C4680, "x0") == {Base("in", 0x1C4484, "x0")}
    assert src.values(0x1B69A0, "x0") == {Base("in", 0x1B675C, "x0")}
    for reg, pc, off in (("x8", 0x1B75F0, 0), ("x5", 0x1B75F4, 16)):
        assert src.values(0x1B7610, reg) == {Base("load", pc, reg)}
        assert src.destination(src.ins[pc]) == {Base("in", 0x1B7304, "x0", off)}
    verify(d, {
        0x2FCB30: "ldr x8, [x19, #0x158]", 0x2FCB44: "strb w0, [x9]", 0x2FCB48: "mov x0, x8",
        0x2FCB4C: "bl #0x1c4484", 0x2FF2B0: "ldr x20, [x19, #0x158]", 0x2FF2BC: "strb w0, [x8]",
        0x2FF4B4: "mov x0, x20", 0x2FF4C4: "bl #0x1b675c", 0x2FF594: "mov x0, x20",
        0x2FF5A4: "bl #0x1b675c", 0x2FF970: "ldr x8, [x19, #0x158]", 0x2FF984: "strb w0, [x9]",
        0x2FF988: "mov x0, x8", 0x2FF98C: "bl #0x1c4484", 0x1C44E0: "mov x19, x0",
        0x1C4670: "mov x0, x19", 0x1C4680: "bl #0x1b675c", 0x1B75F0: "ldr x8, [x19]",
        0x1B75F4: "ldr x5, [x19, #0x10]", 0x1B7604: "mov w0, #0x2f", 0x1B7610: "blraaz x8",
    })
    return 0x158


def wrappers(d):
    parser_pair(d)
    # The per-display service is an interior view of the display, and the
    # pipeline also exposes a secondary interface at +16.
    assert struct.unpack_from("<q", d, SERVICE-16)[0] == -0x5A68
    assert struct.unpack_from("<q", d, SECONDARY-16)[0] == -16
    assert 0x5A68 + 0x8C8 == 0x6330
    for args in (
        (DISPLAY, 0xAE0, 0x28C898, 0x83F1), (DISPLAY, 0xAE8, 0x28C870, 0xDB75),
        (SERVICE, 0x50, 0x28A194, 0x1274), (SERVICE, 0x58, 0x28A16C, 0x2467),
        (SECONDARY, 0x608, 0x2FF880, 0x7ED1), (SECONDARY, 0x610, 0x2FF13C, 0x75DE),
        (SECONDARY, 0x9A8, 0x2FC9D4, 0xC83C), (MAIN, 0x10A0, 0x2FF888, 0x066F),
        (MAIN, 0x10A8, 0x2FF144, 0xB1F3), (MAIN, 0x1120, 0x2FC9DC, 0xCA94),
    ):
        slot(d, *args)
    entries = [0x2FC9DC, 0x2FF144, 0x2FF888, 0x2FC9D4, 0x2FF13C, 0x2FF880, 0x28C898, 0x28C870]
    branch, refs = calls(d, DCP_PARTS, entries + [0x1B5CD4],
                         [0x7ED1, 0x75DE, 0xC83C, 0x066F, 0xB1F3, 0xCA94, 0x83F1, 0xDB75])
    assert {k: v for k, v in branch.items() if v} == {
        0x2FC9DC: [0x2FC9D8], 0x2FF144: [0x2FF140], 0x2FF888: [0x2FF884],
        0x1B5CD4: [0x3239BC, 0x3239F4],
    }
    assert {k: v for k, v in refs.items() if v} == {
        0x7ED1: [0x28A1B4, 0x28C8B8], 0x75DE: [0x28A18C, 0x28C890],
        0xC83C: [0x29D008], 0xB1F3: [0x2FC7D0], 0xDB75: [0x70EBC],
    }
    assert not any(code_refs(d, entries).values())
    verify(d, {
        0x336F48: "mov w11, #0x5a68", 0x336F54: "str x17, [x22]",
        0x336F9C: "str x16, [x22, #0x5a68]", 0x28ECE4: "str x0, [x19, #0x6330]",
        0x28A16C: "ldr x0, [x0, #0x8c8]", 0x28A170: "ldr x16, [x0, #0x10]!",
        0x28A180: "mov x17, #0x610", 0x28A18C: "movk x16, #0x75de, lsl #48",
        0x28A190: "braa x2, x16", 0x28A194: "ldr x0, [x0, #0x8c8]",
        0x28A198: "ldr x16, [x0, #0x10]!", 0x28A1A8: "mov x17, #0x608",
        0x28A1B4: "movk x16, #0x7ed1, lsl #48", 0x28A1B8: "braa x4, x16",
        0x28C870: "ldr x0, [x0, #0x6330]", 0x28C874: "ldr x16, [x0, #0x10]!",
        0x28C884: "mov x17, #0x610", 0x28C890: "movk x16, #0x75de, lsl #48",
        0x28C894: "braa x2, x16", 0x28C898: "ldr x0, [x0, #0x6330]",
        0x28C89C: "ldr x16, [x0, #0x10]!", 0x28C8AC: "mov x17, #0x608",
        0x28C8B8: "movk x16, #0x7ed1, lsl #48", 0x28C8BC: "braa x4, x16",
    })
    verify(d, {
        0x2FF880: "sub x0, x0, #0x10", 0x2FF884: "b #0x2ff888", 0x2FF13C: "sub x0, x0, #0x10",
        0x2FF140: "b #0x2ff144", 0x2FC9D4: "sub x0, x0, #0x10", 0x2FC9D8: "b #0x2fc9dc",
        0x29CFE8: "ldr x0, [x0, #0x6330]", 0x29CFEC: "ldr x16, [x0, #0x10]!",
        0x29CFFC: "mov x17, #0x9a8", 0x29D008: "movk x16, #0xc83c, lsl #48",
        0x29D00C: "blraa x8, x16", 0x2FC7B0: "mov x0, x19", 0x2FC7B4: "mov x1, xzr",
        0x2FC7C4: "mov x17, #0x10a8", 0x2FC7D0: "movk x16, #0xb1f3, lsl #48",
        0x2FC7D4: "blraa x8, x16", 0x70E98: "movk x8, #0x4a9f, lsl #48", 0x70EA4: "mov x17, #0x770",
        0x70EBC: "movk x16, #0xdb75, lsl #48", 0x70EC0: "blraa x8, x16",
    })
    # Do not attribute the unrelated +0x770 site to display slot +0xae8.
    # Check literal 64-bit member accesses in the pipeline region too.
    found = []
    for p in range(0x2F0000, 0x335000, 4):
        v = word(d, p)
        if v & 0xFF000000 == 0xF9000000 and (v >> 10 & 4095)*8 == 0x1C0:
            found.append(p)
    assert found == [0x3239F8, 0x334A10, 0x334A24]
    verify(d, {
        0x3239B0: "mov w0, #0x1d18", 0x3239B4: "bl #0x2ae54", 0x3239C0: "str x0, [x19, #0x158]",
        0x3239E4: "mov w0, #0x1d18", 0x3239E8: "bl #0x2ae54", 0x3239F8: "str x0, [x19, #0x1c0]",
        0x334A10: "ldr x0, [x19, #0x1c0]", 0x334A18: "cbz x0, #0x334a20", 0x334A1C: "bl #0x2b144",
        0x334A24: "str xzr, [x19, #0x1c0]",
    })
    return len(found)


def main():
    if not __debug__:
        raise RuntimeError("Run without -O so the assertions are active.")
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    d = raw[4096:]
    print(json.dumps({"check": "PASS", "static_only": True, "dcp_sha256": DIGEST,
                      "direct_incoming_edges": incoming(d),
                      "parser_member_at_four_call_sites": hex(trace_arguments(d)),
                      "literal_1c0_member_accesses_in_pipeline": wrappers(d)}, indent=2))


if __name__ == "__main__":
    main()
