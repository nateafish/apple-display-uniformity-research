"""J604, 26D5036l. Identify the guard after ADCL parsing by independent uses.

Read-only structure and control-flow checks on a staged image. No invocation
of firmware, properties, diagnostic requests or calibrated hardware.
"""
import hashlib
import json

from bcal_boot_order_static import MAIN, SECONDARY, cfg, mandatory, reachable, slot
from bcal_direction import dcp_file
from lec_axis_consumer_static import display_targets, reload_routes, target_defaults
from pza_timing_override import code, verify, word
from pza_write_window_static import DIGEST


def target_predicate(d):
    # Use the target-name enumeration, not order in DisplayTargets.
    target_defaults(d)
    targets = display_targets(d)
    reload_routes(d)
    slot(d, SECONDARY, 0x128, 0x301A34, 0x400F)
    slot(d, MAIN, 0x1190, 0x303538, 0x9AE0)
    slot(d, MAIN, 0x550, 0x315FE0, 0xEDD0)
    verify(d, {
        0x301A34: "sub x0, x0, #0x10", 0x301A38: "b #0x301a3c",
        0x301A6C: "movk x16, #0x9ae0, lsl #48", 0x301A84: "adrp x9, #0xb33000",
        0x301AA0: "movk x16, #0xedd0, lsl #48", 0x301AB4: "cmp w8, #0xc", 0x301AB8: "b.hi #0x301aec",
        0x301AC0: "lsr w9, w9, w8", 0x301AD8: "cmp w20, #0", 0x303560: "mov x17, #0x130",
        0x30356C: "movk x16, #0xf03f, lsl #48", 0x303574: "and w8, w0, #0xfffffffe",
        0x30357C: "cmp w8, #2", 0x303580: "cset w0, ne", 0x316004: "mov x17, #0x1190",
        0x316018: "cbz w0, #0x316048", 0x316030: "mov x17, #0x518",
        0x316044: "ldr w0, [x19, #0x370]", 0x24CA08: "ldr x9, [x16, #0x158]",
        0x24CA14: "movk x17, #0x4d19, lsl #48", 0x24CA18: "blraa x9, x17",
        0x24CA1C: "and w8, w0, #0xfffffffe", 0x24CA24: "cmp w8, #0x10", 0x24CA28: "cset w8, eq",
        0x24CA2C: "adrp x21, #0xb33000", 0x24CA30: "str w8, [x21, #0x5a8]",
        0x33E834: "add w1, w20, #0xbb8", 0x33E838: "mov w2, #1", 0x33E840: "blraa x8, x16",
        0x35A4E8: "add w1, w20, #0xbb8", 0x35A4EC: "mov w2, #1", 0x35A4F4: "blraa x8, x16",
    })
    slot(d, 0x86B490, 0x158, 0x1803D8, 0x4D19)
    verify(d, {
        0x1803D8: "ldr w0, [x0, #0xac]", 0x184BA0: "ldp w8, w9, [x19, #0xa8]",
        0x184BA4: "ubfx w10, w9, #4, #4", 0x184BA8: "add w10, w10, #0x41",
        0x184BAC: "and w9, w9, #0xf", 0x184BC8: "stur w10, [sp, #0x4a]",
        0x184BD0: "str w9, [sp, #0x50]", 0x184BDC: "adrp x0, #0xb98000",
        0x184BE0: "add x0, x0, #0xe4e",
    })
    assert d.startswith(b"[AFK]ChipID %x ChipRev %c%d ChipVariant", 0xB98E4E)
    labels = []
    for i in range(12):
        addr = word(d, 0x87F0C0 + 8*i)
        label = d[addr:d.index(b"\0", addr)].decode()
        assert label.startswith("DispTarget")
        labels.append(label.removeprefix("DispTarget"))
    assert labels[4] == "604"
    tables = {}
    for rev, table, at_604 in (("other", 0x8A2008, 0xB337A4),
                               ("0x10_or_0x11", 0x8A2070, 0xB33878)):
        cells = [word(d, table + i*8) for i in range(13)]
        assert sum((p != 0) << i for i, p in enumerate(cells)) == 0x171F
        assert cells[4] == at_604
        # Index 12 is reachable by the predicate's mask, but not assigned
        # a name by the 12-name loop used during normal initialization.
        bits = [d[p] & 1 if p else None for p in cells]
        assert bits == [1, 1, 0, 0, 0, None, None, None, 0, 0, 0, None, 1]
        tables[rev] = {label: bit for label, bit in zip(labels, bits) if bit is not None}
    return targets, tables


def scale_and_thermal(d):
    # PCC0DBLC stores the secondary interface at +8, not MAIN itself.
    pcc = 0x87ABD8
    slot(d, pcc, 0x10, 0x2C4E34, 0x5B9F)
    slot(d, pcc, 0x170, 0x2C3024, 0x9C6D)
    slot(d, SECONDARY, 0x210, 0x25DEA4, 0x8BD6)
    slot(d, SECONDARY, 0x168, 0x3019B8, 0x336E)
    assert 0x3CE8 + 21 * 8 == 0x3D90
    assert 0x83 - 0x7B == 8 and 0x10 + 0x3D0 == 0x3E0
    verify(d, {
        0x3201B8: "mov w8, #0x3ce8", 0x3201BC: "add x8, x19, x8", 0x320F30: "adrp x16, #0x87a000",
        0x320F34: "add x16, x16, #0xbc8", 0x320F38: "add x16, x16, #0x10",
        0x320F4C: "stp x16, xzr, [x0]", 0x320F84: "mov x23, x0", 0x320F9C: "str x23, [x19, #0x3d90]",
        0x323088: "mov x23, x19", 0x323090: "ldr x16, [x23, #0x10]!",
        0x3238B4: "ldr x0, [x26, x20, lsl #3]", 0x3238C0: "mov x1, x23",
        0x3238D0: "ldr x8, [x16, #0x10]!", 0x3238D4: "movk x16, #0x5b9f, lsl #48",
        0x3238D8: "blraa x8, x16", 0x2C4E50: "bl #0x2c3c90", 0x2C3CA4: "mov x20, x0",
        0x2C3CAC: "strh w21, [x20, #0x83]!", 0x2C3CDC: "stur x1, [x20, #-0x7b]",
        0x2C303C: "mov x20, x0", 0x2C3050: "ldr x0, [x20, #8]", 0x2C3080: "ldr x8, [x16, #0x210]",
        0x2C308C: "movk x17, #0x8bd6, lsl #48", 0x2C3090: "blraa x8, x17",
        0x2C3094: "cbz w0, #0x2c30d4", 0x2C3098: "ldr x0, [x20, #8]", 0x2C30AC: "mov x17, #0x128",
        0x2C30B8: "movk x16, #0x400f, lsl #48", 0x2C30BC: "blraa x8, x16",
        0x2C30C0: "cbz w0, #0x2c30d4", 0x2C30C4: "ldr s0, [x19, #8]",
        0x2C30C8: "fmov s1, #1.00000000", 0x2C30CC: "fcmp s0, s1", 0x2C30D0: "b.ne #0x2c30e0",
        0x2C30E0: "adrp x0, #0x83e000", 0x2C30E4: "add x0, x0, #0x44e", 0x2C30E8: "bl #0x2a6ac",
        0x25DEA4: "ldr w8, [x0, #0x3d0]", 0x25DEA8: "cmp w8, #0", 0x25DEAC: "cset w0, ne",
        0x33367C: "bl #0x273510", 0x273528: "mov x19, x0", 0x273854: "adrp x0, #0x840000",
        0x273858: "add x0, x0, #0x569", 0x273864: "bl #0x19fc0", 0x273868: "tbz w0, #0, #0x273874",
        0x27386C: "ldr w8, [sp, #8]", 0x273874: "mov w8, wzr", 0x273878: "str w8, [x19, #0x3e0]",
    })
    assert d.startswith(b"iomfb_rack_debug\0", 0x840569)
    assert d.startswith(b"PCC0DBLC Scale factor is not unity on OLED device!\0", 0x83E44E)
    scale = cfg(d, 0x2C3024, 0x2C30EC)
    mandatory(scale, 0x2C3024, 0x2C30E8, 0x2C3090, 0x2C3094, 0x2C30BC, 0x2C30C0, 0x2C30CC)
    assert not reachable(scale, 0x2C30D4, 0x2C30E8)

    # Another ordinary use: separate the two predicates in the monitor
    # context selector. The target comparisons can log, not veto, a choice.
    verify(d, {
        0x32088C: "mov x17, #0xf00", 0x320898: "movk x16, #0xf2f7, lsl #48",
        0x32089C: "blraa x8, x16", 0x3208A0: "cbz w0, #0x3208d8", 0x3208A8: "bl #0x2ae54",
        0x3208D4: "str x0, [x19, #0x3d28]", 0x323A90: "ldr x8, [x16, #0x168]",
        0x323A9C: "movk x17, #0x336e, lsl #48", 0x323AA0: "blraa x8, x17", 0x323AA4: "mov w25, w0",
        0x323ABC: "ldr x8, [x16, #0x128]", 0x323AC8: "movk x17, #0x400f, lsl #48",
        0x323ACC: "blraa x8, x17", 0x323AD0: "mov w21, w0", 0x323AD4: "cbz w25, #0x323bd4",
        0x323B48: "cmp w0, #5", 0x323B4C: "b.eq #0x323b7c", 0x323B50: "adrp x8, #0x829000",
        0x323B60: "add x8, x8, #0xd18", 0x323BD4: "cbz w21, #0x323cb4",
        0x323C48: "adrp x20, #0x83c000", 0x323C58: "add x20, x20, #0xf01", 0x323C9C: "cmp w0, #1",
        0x323CA0: "b.ne #0x323cdc", 0x323D04: "cmp w0, #2", 0x323D08: "b.ne #0x323d24",
    })
    for addr, name in ((0x829D18, b"v2"), (0x83CF01, b"v3")):
        assert d.startswith(b"IOMFBTemperatureMonitorContext_" + name + b"\0", addr)


def refresh_scope(d):
    # Require the post-parse order on paths that actually call the parser.
    # The null-parser alternative joins below it. Neither branch clears V.
    verify(d, {
        0x2FF8A8: "ldrb w8, [x22]", 0x2FF8AC: "cmp w8, #1", 0x2FF8E4: "b #0x30938",
        0x2FF8E8: "ldr x8, [x0, #0x158]", 0x2FF8F0: "cbz x8, #0x2ff9d4",
        0x2FF970: "ldr x8, [x19, #0x158]", 0x2FF998: "mov w20, w0",
        0x2FF9F4: "movk x16, #0xf2f7, lsl #48", 0x2FF9F8: "blraa x8, x16",
        0x2FFA58: "cbz x20, #0x2ffac4", 0x2FFAD4: "retab", 0x2C68D8: "ldr x0, [x0, #8]",
        0x2C68EC: "mov x17, #0x168", 0x2C68F8: "movk x16, #0x336e, lsl #48",
        0x2C68FC: "blraa x8, x16", 0x2C6900: "cbz w0, #0x2c6938", 0x2C6910: "adrp x0, #0x83e000",
        0x2C6914: "add x0, x0, #0x54a", 0x304D88: "cbz x0, #0x304da0", 0x304D90: "cbz w0, #0x304d9c",
        0x304D94: "ldr x0, [x19, #0x3d98]", 0x304D9C: "mov x0, xzr",
    })
    assert d.startswith(b"iomfb_blm_enable\0", 0x83E54A)
    g = cfg(d, 0x2FF888, 0x2FFAD8)
    mandatory(g, 0x2FF98C, 0x2FFAC0, 0x2FF9D0, 0x2FF9F8, 0x2FF9FC, 0x2FFA00, 0x2FFA54)
    assert not reachable(g, 0x2FFAC4, 0x2FFA00)
    assert not reachable(g, 0x2FFAC4, 0x2FFA54)
    assert not reachable(g, 0x2FF8B4, 0x2FF98C)
    # The separate vendor path checks BLM eligibility and does not make a
    # direct call to either of the two OLED-predicate slots.
    vendor = code(d, 0x2FF144, 0x2FF888)
    assert not any(op == "movk" and args.split(", ")[1] in ("#0x400f", "#0xf2f7")
                   for op, args in vendor.values())
    mandatory(cfg(d, 0x2FF144, 0x2FF888), 0x2FF144, 0x2FF874, 0x2FF710, 0x2FF7E8, 0x2FF7FC)


def main():
    if not __debug__:
        raise RuntimeError("Use ordinary Python with assertions enabled.")
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    d = raw[4096:]
    targets, tables = target_predicate(d)
    scale_and_thermal(d)
    refresh_scope(d)
    print(json.dumps({
        "static_only": True, "dcp_sha256": DIGEST, "targets": targets,
        "named_profile_bits_in_image_only": tables,
        "post_adcl_guard": "MAIN+0xf00 == SECONDARY+0x128",
        "separate_blm_eligibility_query": "SECONDARY+0x168", "check": "PASS",
    }, indent=2))


if __name__ == "__main__":
    main()
