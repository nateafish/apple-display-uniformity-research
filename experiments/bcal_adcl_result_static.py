"""J604 / 26D5036l. Check ADCL's aggregate result and the two continuations.

Read a pinned image and the archived tag counts. Inspect branches, addresses,
and register definitions only. No test package or display request is created.
"""
import hashlib
import json
import struct

from bcal_adcl_dispatch_static import LOCAL, PANEL, dcp_map, iteration
from bcal_boot_order_static import (
    BLM, DIGEST, DISPLAY, MAIN, SECONDARY, cfg, code, dcp_file, mandatory, slot, verify,
)


def direct_handlers(d):
    summary = json.loads((LOCAL / "2026-12-20-bcal/summary.json").read_text())
    assert summary["panel_match"] and summary["child_counts"] == PANEL
    labels, gates = dcp_map(d)
    iteration(d)
    assert set(PANEL).intersection(gates) == {" PRC"}
    # Constructor, new cursor for every record, PRC early return, and
    # block-47 status conversion. The parser reset has a separate range.
    verify(d, {
        0x3239B0: "mov w0, #0x1d18", 0x3239BC: "bl #0x1b5cd4", 0x3239C0: "str x0, [x19, #0x158]",
        0x3239D0: "str x16, [x0]", 0x3239E0: "stp x16, x19, [x0, #8]",
        0x1B5CEC: "stp xzr, xzr, [x0, #0x18]", 0x1B5CF4: "add x0, x19, #0x28",
        0x1B5CF8: "mov w1, #0x1c58", 0x1B5CFC: "bl #0x57c0", 0x1B5D00: "mov w8, #0x1c80",
        0x1B5D08: "mov w1, #0x98", 0x1B5D0C: "bl #0x57c0", 0x1B6784: "stp x1, x8, [x0, #0x18]",
        0x1B9C9C: "cmp w8, #1", 0x1B9CA0: "b.ne #0x1b9e04", 0x1B9E04: "mov w0, #1",
        0x1B9E08: "b #0x1b9e30", 0x1B9E4C: "retab", 0x1B75F0: "ldr x8, [x19]",
        0x1B75F4: "ldr x5, [x19, #0x10]", 0x1B7604: "mov w0, #0x2f", 0x1B7610: "blraaz x8",
        0x1B761C: "cbz w0, #0x1b7640", 0x1B7638: "mov w19, #1", 0x1B7658: "mov w19, wzr",
        0x1B7538: "mov w0, w19", 0x332910: "blraa x10, x16", 0x332914: "mov w19, w0",
        0x332954: "cmp w19, #0", 0x332958: "cset w0, eq", 0x332974: "retab",
    })
    slot(d, MAIN, 0x650, 0x262464, 0xBE43)
    # Distinguish the cursor at [0x18,0x28) from post-processing state.
    counts = {}
    for tag, end, save, helper in (
        ("BCAL", 0x1B7670, 0x1B7340, 0x1C2478),
        ("PSFA", 0x1B8DB8, 0x1B8B28, 0x1C4358),
        ("PSFM", 0x1B92F8, 0x1B903C, 0x1C4358),
    ):
        start = labels[tag][2]
        block = code(d, start, end)
        assert block[save] == ("mov", "x19, x0")
        stores = [(op, a) for op, a in block.values() if op.startswith("st")
                  and "[sp" not in a and "[x29" not in a]
        assert stores
        for op, a in stores:
            assert ((op == "str" and a.startswith("x") and a.endswith("[x19, #0x20]")) or
                    (op == "stp" and a.startswith("x") and a.endswith("[x19, #0x18]")))
        reads = [pc for pc, ins in block.items() if ins == ("bl", f"#{helper:#x}")]
        assert len(reads) == (9 if tag == "BCAL" else 1)
        for pc in reads:
            assert any(block[pc-i] == ("add", "x0, x19, #0x18") for i in range(4, 24, 4))
        counts[tag] = len(stores)
    verify(d, {
        0x1C24B4: "stp x9, x10, [x0]", 0x1C24BC: "strh w11, [x1, x8, lsl #1]",
        0x1C4384: "stp x11, x9, [x0]", 0x1C4388: "strb w12, [x1, x8]",
        0x1B8D24: "add x0, x19, #0x18", 0x1B8D28: "mov w2, #0x10", 0x1B9264: "add x0, x19, #0x18",
        0x1B9268: "mov w2, #0x10",
    })
    return counts


def aggregate(d):
    # Both outcomes join at the length check. On the logger edge the only
    # explicit stores are to the stack and no callee-saved register changes.
    body = code(d, 0x1C4688, 0x1C46C8)
    assert [pc for pc, (op, _) in body.items() if op.startswith("b")] == [0x1C46C4]
    assert all("[sp" in arg for op, arg in body.values() if op.startswith("st"))
    assert all(arg.split(",")[0] not in {f"{p}{n}" for p in "xw" for n in range(19, 30)}
               for op, arg in body.values() if not op.startswith("st"))
    verify(d, {
        0x1C4680: "bl #0x1b675c", 0x1C4684: "tbnz w0, #0, #0x1c46c8", 0x1C46C4: "bl #0x30938",
        0x1C46C8: "subs x8, x20, #3", 0x1C46CC: "b.lo #0x1c4594", 0x1C46D0: "mov w20, wzr",
        0x1C46DC: "subs x24, x9, x10", 0x1C46E4: "add x23, x23, x8, lsl #2",
        0x1C46EC: "cbz x8, #0x1c4628", 0x1C4628: "cmp w24, #0xd", 0x1C462C: "b.lo #0x1c4754",
    })
    # Empty deferred groups following a clean start, letting ACSS and ALSS
    # queries take either result. The first switch maps version 0 to success.
    verify(d, {
        0x1C4754: "ldr x8, [x19, #0x1650]", 0x1C4760: "cbz x8, #0x1c4978",
        0x1C4978: "ldr x8, [x19, #0x1638]", 0x1C497C: "cbz x8, #0x1c49c0", 0x1C49C0: "mov w26, #1",
        0x1C49C4: "b #0x1c5084", 0x1C5088: "bl #0x1b6ef4", 0x1C508C: "ldr x21, [x19, #0x18b8]",
        0x1C5098: "str w0, [sp, #0x44]", 0x1C50A4: "cbz x21, #0x1c52d0", 0x1C52D0: "mov w21, #1",
        0x1C52D4: "b #0x1c543c", 0x1C5444: "add x0, x0, #0x6f", 0x1C5448: "blraaz x8",
        0x1C544C: "cbz w0, #0x1c54c8", 0x1C5450: "ldr w8, [x19, #0x18c0]", 0x1C5460: "mov w22, #1",
        0x1C5470: "add x17, x17, #0xbe4", 0x1C5478: "adr x17, #0x1c5478", 0x1C5480: "br x16",
        0x1C54C8: "mov w22, #1", 0x1C54CC: "b #0x1c56c4", 0x1C56CC: "ldr x20, [x19, #0x18d0]",
        0x1C56D0: "add x0, x0, #0x61", 0x1C56D4: "blraaz x8", 0x1C56D8: "mov w28, #1",
        0x1C56DC: "cbz w0, #0x1c5724", 0x1C56E0: "cbz x20, #0x1c5724",
        0x1C5724: "ldr x8, [x19, #0x1a70]", 0x1C5730: "cbz x8, #0x1c5934", 0x1C5934: "mov w27, #1",
        0x1C5938: "b #0x1c59b4", 0x1C59B4: "ldr w8, [x19, #0x1a90]", 0x1C59B8: "cbz w8, #0x1c5a84",
        0x1C5A84: "mov w20, #1", 0x1C5A88: "b #0x1c5af0", 0x1C5AF4: "ldr x8, [x19, #0x1be8]",
        0x1C5B00: "cbz x8, #0x1c5c04", 0x1C5C04: "ldr x17, [x19, #0x1be0]",
        0x1C5C08: "cbz x17, #0x1c6138", 0x1C6138: "mov w25, #1", 0x1C613C: "b #0x1c61e8",
        0x1C61E8: "ldr x8, [x19, #0x1c10]", 0x1C61EC: "cbz x8, #0x1c61fc",
        0x1C61FC: "ldr x8, [x19, #0x1c18]", 0x1C6200: "cbnz x8, #0x1c620c",
        0x1C6204: "ldr x8, [x19, #0x1c20]", 0x1C6208: "cbz x8, #0x1c6218",
        0x1C6220: "add x0, x0, #0x6f", 0x1C6224: "blraaz x8", 0x1C6228: "cbz w0, #0x1c6268",
        0x1C622C: "ldr w8, [x19, #0x18e0]", 0x1C6230: "cbz w8, #0x1c6268", 0x1C6268: "mov w24, #1",
        0x1C626C: "b #0x1c62b4",
    })
    assert 0x1C5478 + struct.unpack_from("<i", d, 0x1C6BE4)[0] == 0x1C56C4
    assert d.startswith(b"ACSSSupported\0", 0x84306F)
    assert d.startswith(b"ALSSSupported\0", 0x843061)
    # Three empty LUS entries also produce a successful check.
    verify(d, {
        0x1B6F00: "mov w9, #0x1768", 0x1B6F0C: "mov w12, wzr", 0x1B6F1C: "ldr x13, [x9, x8, lsl #3]",
        0x1B6F20: "cbz x13, #0x1b702c", 0x1B702C: "add x8, x8, #1", 0x1B7030: "cmp x8, #3",
        0x1B7034: "b.ne #0x1b6f1c", 0x1B7050: "strh w8, [x0, #0x28]", 0x1B7054: "mov w0, #1",
        0x1B7058: "b #0x1b70a0",
    })
    verify(d, {
        0x1C6C88: "ldrh w8, [x0, #0x28]", 0x1C7454: "ldrh w8, [x19, #0x28]",
        0x1C7470: "ldrh w8, [x19, #0x28]", 0x1C75A0: "ldrh w8, [x19, #0x28]",
        0x1C8C6C: "ldrh w8, [x19, #0x28]", 0x1C8E00: "ldrh w8, [x19, #0x28]",
        0x1C8F34: "ldrh w8, [x19, #0x28]", 0x1C9060: "ldrh w8, [x19, #0x28]",
        0x1C951C: "ldrh w8, [x19, #0x28]",
    })
    # 9 terms joined by 8 ANDs. Follow all branch targets at the two
    # switch tables rather than treating an indirect jump as a return.
    verify(d, {
        0x1C62B4: "ldr w8, [sp, #0x44]", 0x1C62BC: "and w22, w22, w28", 0x1C62C0: "and w26, w26, w8",
        0x1C62C4: "bl #0x1c6c40", 0x1C62F4: "and w21, w26, w21", 0x1C62F8: "and w22, w22, w27",
        0x1C6328: "and w21, w21, w22", 0x1C632C: "and w20, w20, w25", 0x1C635C: "and w20, w21, w20",
        0x1C6388: "and w20, w20, w24", 0x1C64E0: "add x17, x17, #0xc14",
        0x1C64E8: "adr x17, #0x1c64e8", 0x1C64F0: "br x16", 0x1C68AC: "add x0, x19, #0x28",
        0x1C68B0: "mov w1, #0x1c58", 0x1C68B4: "bl #0x57c0", 0x1C68D4: "bl #0x30938",
        0x1C68D8: "b #0x1c4598", 0x1C45B4: "mov w0, w20", 0x1C45D8: "retab",
    })
    flow = cfg(d, 0x1C4484, 0x1C6BE4)
    for site, tab, count in ((0x1C5480, 0x1C6BE4, 12), (0x1C64F0, 0x1C6C14, 11)):
        assert not flow[site]
        flow[site] = {site-8+x for x in struct.unpack_from(f"<{count}i", d, tab)}
        assert flow[site].issubset(flow)
    mandatory(flow, 0x1C4754, 0x1C45D8, 0x1C5088, 0x1C62BC, 0x1C62C0, 0x1C62C4,
              0x1C62F4, 0x1C62F8, 0x1C6328, 0x1C632C, 0x1C635C, 0x1C6388, 0x1C68D8)
    # No new definition of the result through cleanup, regardless of case.
    assert not [(pc, arg) for pc, (op, arg) in code(d, 0x1C638C, 0x1C68DC).items()
                if arg.startswith(("w20,", "x20,")) or
                op == "ldp" and (", x20," in arg or ", w20," in arg)]
    assert d.startswith(b"Parser i: all done", 0x826598)
    # Inspect the zero-mask path of the separate delayed-submission helper.
    # All 13 gates use parser+0x28, none carries the immediate BCAL status.
    gates = (0x1C6C8C, 0x1C7458, 0x1C7478, 0x1C75A4, 0x1C84E0, 0x1C8760,
             0x1C8C70, 0x1C8CD8, 0x1C8E04, 0x1C8F38, 0x1C9064, 0x1C91E8, 0x1C9520)
    block = code(d, 0x1C6C40, 0x1C9624)
    start = 0x1C6C40
    seen = set()
    for pc in gates:
        assert start <= pc
        op, operands = block[pc]
        assert op == "tbz" and operands.startswith("w8, ")
        assert all(not block[j][0].startswith(("b", "cb", "tb"))
                   for j in range(start, pc, 4))
        _, bit, dest = operands.split(", ")
        seen.add(int(bit[1:], 0))
        start = int(dest[1:], 0)
    assert seen == set(range(13)) and start == 0x1C95E4
    return len(seen)


def continuations(d):
    # The parser status is cached. Eligibility for reconfiguration is
    # checked separately. Even the missing-parser edge reaches this test.
    verify(d, {
        0x2FF8A0: "add x8, x0, #0x16, lsl #12", 0x2FF8A4: "add x22, x8, #0xfac",
        0x2FF8A8: "ldrb w8, [x22]", 0x2FF8AC: "cmp w8, #1", 0x2FF8B0: "b.ne #0x2ff8e8",
        0x2FF8F0: "cbz x8, #0x2ff9d4", 0x2FF98C: "bl #0x1c4484", 0x2FF998: "mov w20, w0",
        0x2FF9D0: "strb w20, [x22]", 0x2FF9E8: "mov x17, #0xf00", 0x2FF9F8: "blraa x8, x16",
        0x2FF9FC: "tbnz w0, #0, #0x2ffac4", 0x2FFA00: "ldr x20, [x19, #0x3da8]",
        0x2FFA04: "cbz x20, #0x2ffa54", 0x2FFA50: "blraa x8, x16",
        0x2FFA54: "ldr x20, [x19, #0x3d98]", 0x2FFA58: "cbz x20, #0x2ffac4",
        0x2FFA98: "ldr x3, [x16, #0x120]", 0x2FFABC: "movk x16, #0x714c, lsl #48",
        0x2FFAC0: "braa x3, x16", 0x2C81EC: "mov x0, x20", 0x2C8294: "ldrb w8, [x0, #0x1d0]",
    })
    assert d.startswith(b"IOMFB: ADCL blob parsing %s", 0x8451BB)
    assert d.startswith(b"done\0failed\0", 0x8451D8)
    verify(d, {
        0x2FF990: "adrp x8, #0x845000", 0x2FF994: "adrp x9, #0x845000",
        0x2FF99C: "add x8, x8, #0x1dd", 0x2FF9A0: "add x9, x9, #0x1d8", 0x2FF9A4: "cmp w0, #0",
        0x2FF9B4: "csel x8, x9, x8, ne", 0x2FF9BC: "add x3, x3, #0x1bb", 0x2FF9CC: "bl #0x30938",
        0x2C81E8: "bl #0x2c8214", 0x2D7C5C: "ldrb w9, [x0, #0xc0]",
        0x2D7C68: "strb wzr, [x0, #0x1d0]", 0x2D7C6C: "tbnz w9, #0, #0x2d7f28",
        0x2D8104: "bl #0x59fc", 0x2D8114: "orr w10, w10, #2", 0x2D8118: "str w10, [x9, #0x20]",
        0x2D8120: "strb w10, [x9, #0x1d0]", 0x2CF3B8: "bl #0x2c8214",
        0x2CF3C4: "tbnz w8, #1, #0x2cf46c", 0x2CF468: "tbz w8, #1, #0x2cf3c8",
        0x2CF474: "bl #0x2c8da0",
    })
    slot(d, BLM, 0x120, 0x2C81D0, 0x714C)
    reload_flow = cfg(d, 0x2FF888, 0x2FFAD8)
    mandatory(reload_flow, 0x2FF98C, 0x2FFAC0, 0x2FF9D0, 0x2FF9F8, 0x2FFA54)
    assert not [pc for pc, (op, _) in code(d, 0x2FF990, 0x2FF9FC).items()
                if op.startswith(("b.", "cb", "tb"))]
    # The keyed property read returns the parse result. Its caller saves it
    # across a different, unconditional method. No immediate BLM+0x120 call.
    assert d.startswith(b"display-data-adcl\0", 0x846962)
    assert d.startswith(b"IOMFB: reloading ADCl FDR data", 0x846974)
    slot(d, SECONDARY, 0x9A8, 0x2FC9D4, 0xC83C)
    slot(d, MAIN, 0xA58, 0x260674, 0x63FC)
    slot(d, SECONDARY, 0x748, 0x2FE054, 0x614E)
    slot(d, SECONDARY, 0x778, 0x2FDC20, 0x8F6A)
    verify(d, {
        0x337FBC: "mov x21, x2", 0x337FC4: "mov w20, w1", 0x338000: "mov w8, #0x4001",
        0x338004: "movk w8, #0x4000, lsl #16", 0x338008: "cmp w20, w8", 0x33800C: "b.eq #0x338094",
        0x338094: "cbz x21, #0x338b18", 0x33809C: "cbz x8, #0x338b18",
        0x338664: "adrp x22, #0x846000", 0x338668: "add x22, x22, #0x962", 0x338674: "bl #0x197048",
        0x338678: "cbz w0, #0x3386d4", 0x33868C: "add x3, x3, #0x974", 0x3386AC: "bl #0x29cefc",
        0x3386B0: "tbnz w0, #0, #0x338b18", 0x29CF70: "bl #0x29cfd4",
        0x29CFE8: "ldr x0, [x0, #0x6330]", 0x29CFEC: "ldr x16, [x0, #0x10]!",
        0x29CFFC: "mov x17, #0x9a8", 0x29D008: "movk x16, #0xc83c, lsl #48",
        0x29D00C: "blraa x8, x16", 0x2FC9D4: "sub x0, x0, #0x10", 0x2FC9D8: "b #0x2fc9dc",
        0x2FCA2C: "adrp x22, #0x846000", 0x2FCA30: "add x22, x22, #0x962",
        0x2FCA5C: "cbz x20, #0x2fcad0", 0x2FCA64: "cbz x21, #0x2fcad0", 0x2FCB4C: "bl #0x1c4484",
        0x2FCB50: "mov w19, w0", 0x2FCB64: "mov w0, w19", 0x29D010: "mov w20, w0",
        0x29D028: "ldr x8, [x16, #0xa58]", 0x29D034: "movk x17, #0x63fc, lsl #48",
        0x29D038: "blraa x8, x17", 0x29D040: "mov w0, w20", 0x260674: "ldr x0, [x0, #0x90]",
        0x260678: "cbz x0, #0x260680", 0x26067C: "b #0x29b0b8",
    })
    mandatory(cfg(d, 0x29CFD4, 0x29D04C), 0x29D00C, 0x29D048, 0x29D038, 0x29D040)
    # Two suppressors of this refresh are set during dual pipe and wall
    # setup. Secondary interface at +0x10 explains the same-byte aliases.
    verify(d, {
        0x29B0CC: "mov w8, #0x6138", 0x29B0D4: "ldrb w8, [x20]", 0x29B0D8: "tbnz w8, #0, #0x29b13c",
        0x29B0F4: "mov x17, #0x748", 0x29B108: "tbnz w0, #0, #0x29b138", 0x29B120: "mov x17, #0x778",
        0x29B134: "cbz w0, #0x29b14c", 0x29B138: "strb wzr, [x20]", 0x29B148: "retab",
        0x2FE054: "add x8, x0, #0x16, lsl #12", 0x2FE058: "add x8, x8, #0xfa0",
        0x2FE05C: "ldrb w0, [x8]", 0x2FDC20: "add x8, x0, #0x16, lsl #12",
        0x2FDC24: "add x8, x8, #0xff1", 0x2FDC28: "ldrb w0, [x8]",
        0x2FDC6C: "add x9, x0, #0x16, lsl #12", 0x2FDC74: "add x21, x9, #0xfb0",
        0x2FDC84: "strb wzr, [x21]", 0x2FDC88: "strb wzr, [x21, #0x51]", 0x2FDD30: "strb w9, [x21]",
        0x2FDE04: "ldrb w8, [x21]", 0x2FDE2C: "add x3, x3, #0x96f",
        0x2FDED4: "strb w9, [x21, #0x51]", 0x2FDF94: "ldrb w8, [x21, #0x51]",
        0x2FDFBC: "add x3, x3, #0x9c2",
    })
    assert 0x10+0x16FA0 == 0x16FB0 and 0x10+0x16FF1 == 0x16FB0+0x51
    assert d.startswith(b"Dual pipe %sabled", 0x84596F)
    assert d.startswith(b"Display Wall %sabled", 0x8459C2)
    # No assumption about later activity. A scheduled update may be
    # coalesced. For reason 19 the two masks both have a zero at bit 19.
    slot(d, DISPLAY, 0x7B0, 0x2928BC, 0x3204)
    verify(d, {
        0x29B174: "bl #0x28105c", 0x29B178: "tbnz w0, #0, #0x29b13c", 0x29B184: "mov x2, xzr",
        0x29B194: "mov x17, #0x7b0", 0x29B1A0: "mov w1, #0x13", 0x29B1B8: "braa x3, x16",
        0x28105C: "ldr x8, [x0, #0x6588]", 0x281060: "cbz x8, #0x2811d4",
        0x281084: "add x21, x0, #6, lsl #12", 0x281088: "ldrb w8, [x21, #0x101]",
        0x281094: "b.ne #0x2811c8", 0x2811A0: "str w8, [x19, #0x28]", 0x2811A4: "bl #0x256ba8",
        0x2811C8: "mov w0, #1", 0x2811CC: "strb w0, [x21, #0x138]", 0x2811D4: "mov w0, wzr",
        0x281264: "str w8, [x19, #0x28]", 0x281270: "b.eq #0x2811c8", 0x281278: "bl #0x256ba8",
        0x2928F4: "mov w21, w1", 0x292918: "mov w8, #0x37e9", 0x29291C: "movk w8, #0x3e7, lsl #16",
        0x292924: "tbz w8, #0, #0x292964", 0x29296C: "mov w1, w21", 0x292980: "b #0x1e1c60",
        0x1E1CBC: "ldrb w8, [x8]", 0x1E1CC4: "b.ne #0x1e1d3c", 0x1E1CD0: "mov w22, w1",
        0x1E1CE0: "mov w9, #0x37a9", 0x1E1CE4: "lsl w8, w8, w22",
        0x1E1CE8: "movk w9, #0x3e7, lsl #16", 0x1E1CF0: "b.eq #0x1e1e40", 0x1E1E40: "cmp w22, #6",
        0x1E1E44: "b.ne #0x1e1e78", 0x1E1E7C: "bl #0x1e1ee8", 0x1E1E80: "tbz w0, #0, #0x1e1ebc",
        0x1E1E84: "mov w0, wzr", 0x1E1EC4: "ldr x8, [x19, #0x4290]",
        0x1E1ECC: "ldr w9, [x8, #0x48c]", 0x1E1ED0: "cmp w9, w22", 0x1E1ED4: "b.eq #0x1e1e84",
        0x1E1ED8: "ldr x8, [x8, #0xd88]",
    })
    assert not ((0x3E737E9 | 0x3E737A9) & (1 << 19))


def main():
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    d = raw[4096:]
    stores = direct_handlers(d)
    gates = aggregate(d)
    continuations(d)
    print(json.dumps({
        "scope": "26D5036l static control flow, 26D5036g archived tag counts",
        "direct_non_stack_stores_to_parser_cursor": stores,
        "aggregate_terms": 9, "deferred_bits": gates,
        "resource_7": "result stored then panel and BLM presence checked",
        "property": "result preserved across a conditional refresh request",
        "live_BCAL_or_local_dimming_state": "not observed",
    }, indent=2))


if __name__ == "__main__":
    main()
