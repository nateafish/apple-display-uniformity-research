"""J604 26B123 DCP and BLM M3. Static checks of software ordering only.

No display access, per-panel input, firmware execution or file output.
CFG edges assume calls may return. Reachable paths do not prove runtime use.
"""
import argparse
from hashlib import sha256
from pathlib import Path
from struct import unpack_from

from bcal_boot_order_static import calls, cfg, mandatory, reachable
from j604_linux_lus_check import REFERENCE, apple, check
from pza_lec_completion import thumb_sites
from pza_m3 import image
from pza_timing_override import verify, word


def mode_order(d, outer):
    """Resolve the two branches that would allow a pre-enable mode request."""
    assert unpack_from("<II", d, 0x87AFB0+0x4A8) == (0x259ED0, 0x801128AF)
    assert unpack_from("<II", d, 0x879C30+0x7C0) == (0x30719C, 0x80111397)
    assert unpack_from("<II", d, 0x89CC20+0xA30) == (0x27BD64, 0x8011B415)
    slots = {i: word(d, i) for i in range(0x388210, len(d)-7, 8)
             if word(d, i+4) == 0x801128AF}
    assert slots == dict.fromkeys((0x872A48, 0x87B458, 0x897E18), 0x259ED0)
    verify(d, {
        0x259ED0: "mov w0, wzr", 0x259ED4: "ret",
        0x28CAEC: "ldr x0, [x19, #0x5ee8]", 0x28CAF0: "ldr x16, [x0, #0x10]!",
        0x28CB00: "mov x17, #0x4a8", 0x28CB0C: "movk x16, #0x28af, lsl #48",
        0x28CB10: "blraa x8, x16", 0x28CB14: "tbnz w0, #0, #0x28cb4c",
        0x28CCBC: "ldr x0, [x19, #0x5ee8]", 0x28CCC0: "ldr x16, [x0, #0x10]!",
        0x28CCD0: "mov x17, #0x4a8", 0x28CCDC: "movk x16, #0x28af, lsl #48",
        0x28CCE0: "blraa x8, x16", 0x28CCE4: "cbz w0, #0x28d53c",
        0x28D544: "mov w1, wzr", 0x28D554: "mov x17, #0xa30",
        0x28D564: "blraa x8, x16", 0x28D568: "b #0x28d7ac",
        0x27BE70: "mov w1, #1", 0x27BE74: "bl #0x27c198",
        0x28D750: "ldr x1, [x19, #0x5f38]", 0x28D778: "cbz w0, #0x28de4c",
        0x3071AC: "ldr w2, [x0, #0x3cec]", 0x3071EC: "ldr w2, [x19, #0x3cec]",
        0x307204: "b #0x30723c",
    })
    branches, tags = calls(d, [(0, 0x38820C)], [0x27C198], [0x1397])
    assert branches[0x27C198] == [0x27BE74, 0x28CB20, 0x28D360, 0x28DE7C]
    sites = [0x27C5EC, 0x27C75C, 0x28D774, 0x2FF46C, 0x3316E4]
    assert [pc+4 for pc in tags[0x1397]] == sites
    for pc in sites:
        verify(d, {pc-16: "mov x17, #0x7c0", pc-4: "movk x16, #0x1397, lsl #48",
                   pc: "blraa x8, x16"})
    # Only restrict successors in our local Python control-flow graph.
    resolved = dict(outer)
    resolved[0x28CB14] = {0x28CB18}
    resolved[0x28CCE4] = {0x28D53C}
    for pc in (0x28D774, 0x28DE7C):
        mandatory(outer, 0x28B9E8, pc, 0x28CCE0, 0x28CCE4, 0x28CCE8)
        assert not reachable(resolved, 0x28B9E8, pc)
    for pc in (0x28CB20, 0x28D564):
        assert reachable(resolved, 0x28CAC4, pc)
    assert reachable(cfg(d, 0x27BD64, 0x27C004), 0x27BD64, 0x27BE74)
    enable = cfg(d, 0x27C198, 0x27C7D4)
    for pc in sites[:2]:
        mandatory(enable, 0x27C198, pc, 0x27C3A8)
    print("26B123: the apparent pre-enable mode branch requires a nonzero "
          "result from a constant-zero method.")


def outer_paths(d):
    # The pipeline +0x30 call precedes the conditional enable at 0x28cb20.
    outer = cfg(d, 0x28B9E8, 0x28E2C0)
    mandatory(outer, 0x28B9E8, 0x28CB20, 0x28CAC4, 0x28CAE8, 0x28CB14)
    mandatory(outer, 0x28B9E8, 0x28D360, 0x28CE28)
    # This is the unconstrained graph only. The +0x4a8 return value
    # rules out this apparent alternative in the matched tables below.
    assert reachable(outer, 0x28B9E8, 0x28DE7C, omit=0x28CAC4)
    mode_order(d, outer)
    # Non-null modules get +30, then stream mode 0. BLM disable is conditional.
    off = cfg(d, 0x31A2E8, 0x31A7D8)
    mandatory(off, 0x31A2E8, 0x31A794, 0x31A374, 0x31A470, 0x31A4D8, 0x31A650, 0x31A748)
    assert reachable(off, 0x31A4D8, 0x31A7BC, omit=0x31A794)
    verify(d, {
        0x28CABC: "ldr x8, [x16, #0x30]!", 0x28CAC4: "blraa x8, x16",
        0x28CAE8: "cbz w0, #0x28cb4c", 0x28CB14: "tbnz w0, #0, #0x28cb4c",
        0x28CB1C: "mov w1, #1", 0x28CB20: "bl #0x27c198",
        0x28CE20: "ldr x8, [x16, #0x40]!", 0x28CE28: "blraa x8, x16",
        0x28D35C: "mov w1, wzr", 0x28D360: "bl #0x27c198",
        0x28DE78: "mov w1, #1", 0x28DE7C: "bl #0x27c198",
        0x27C1B8: "mov w20, w1", 0x27C384: "mov w2, w20",
        0x27C398: "mov x17, #0x4c8", 0x27C3A8: "blraa x8, x16",
        0x311DA0: "mov w21, w2", 0x311F88: "mov w2, w21", 0x311F8C: "bl #0x25f204",
        # BLM off before another module's +f0, BLM on after. +f0 supplies w0.
        0x25F228: "mov w21, w2", 0x25F254: "cbz w21, #0x25f4d4",
        0x25F534: "mov w2, wzr", 0x25F544: "mov x17, #0x108", 0x25F554: "blraa x8, x16",
        0x25F558: "ldr x16, [x20, #0x10]!", 0x25F564: "mov x17, #0x3b0",
        0x25F590: "ldr x8, [x16, #0xf0]!", 0x25F598: "blraa x8, x16",
        0x25F5A4: "mov w22, w0", 0x25F5C8: "cbz w21, #0x25f618",
        0x25F5D8: "mov x17, #0x3c0", 0x2FC5C4: "ldr x0, [x0, #0x3bc0]",
        0x25F5F4: "mov w2, #1", 0x25F604: "mov x17, #0x108",
        0x25F614: "blraa x8, x16", 0x25F61C: "mov w0, w22",
        0x31A46C: "mov w23, #0x29", 0x31A474: "cbz x0, #0x31a498",
        0x31A48C: "ldr x8, [x16, #0x30]!", 0x31A494: "blraa x8, x16",
        0x31A4A0: "b.ne #0x31a470", 0x31A4D4: "mov w2, wzr",
        0x31A4D8: "bl #0x30723c", 0x31A650: "cbz w0, #0x31a798",
        0x31A734: "mov x17, #0x1008", 0x3008C0: "ldr x0, [x0, #0x3bd0]",
        0x31A774: "mov w2, wzr", 0x31A784: "mov x17, #0x108", 0x31A794: "blraa x8, x16",
    })


def power_paths(d):
    # Separate M3 power modes from stream modes. The loader error path skips mode 2.
    power = cfg(d, 0x2C6CC0, 0x2C6EB4)
    mandatory(power, 0x2C6CC0, 0x2C6E90, 0x2C6D28, 0x2C6D50, 0x2C6D54, 0x2C6DF0)
    mandatory(power, 0x2C6E90, 0x2C6EB0, 0x2C6E98)
    assert reachable(power, 0x2C6D50, 0x2C6E90, omit=0x2C6DFC)
    assert reachable(power, 0x2C6D58, 0x2C6EB0, omit=0x2C6E98)
    enable = cfg(d, 0x2C6214, 0x2C6CC0)
    mandatory(enable, 0x2C6214, 0x2C65F8, 0x2C63F4, 0x2C64B0, 0x2C64FC)
    assert reachable(enable, 0x2C63F4, 0x2C64F0, omit=0x2C64FC)
    mandatory(enable, 0x2C62B0, 0x2C64F0, 0x2C62D0)
    verify(d, {
        0x31B7C8: "adrp x16, #0x874000", 0x31B7CC: "add x16, x16, #0xb08",
        0x31B7D0: "add x16, x16, #0x10", 0x31B7E8: "str x0, [x19, #0x3d68]",
        0x320834: "ldr x8, [x19, #0x3bd0]", 0x320838: "ldr x22, [x19, #0x3d68]",
        0x320840: "str x22, [x8, #0x68]", 0x2AF674: "ldr q0, [x8, #0xd10]",
        0x2AF684: "ldr d0, [x9, #0x1c0]", 0x2AF690: "add x9, x9, #0xad8",
        0x2AE56C: "bl #0x1a2c28",
        0x2C6D10: "mov w2, #1", 0x2C6D20: "ldr x8, [x16, #0x28]!",
        0x2C6D28: "blraa x8, x16", 0x2C6D48: "ldr x8, [x16, #0x40]!",
        0x2C6D50: "blraa x8, x16", 0x2C6D54: "cbz w0, #0x2c6de8",
        0x2C6D88: "b #0x2c6e9c", 0x2C6DB8: "mov w2, wzr", 0x2C6DC4: "blraa x8, x16",
        0x2C6DF0: "cbz w0, #0x2c6e4c", 0x2C6DFC: "bl #0x2c71e8",
        0x2C6E14: "add w1, w8, #0x418", 0x2C6E64: "bl #0x1fbda0",
        0x2C6E78: "mov w2, #2", 0x2C6E88: "ldr x8, [x16, #0x28]!",
        0x2C6E90: "blraa x8, x16", 0x2C6E98: "strb w19, [x20, #0xc0]",
        0x2AE714: "mov w23, #0x10", 0x2AE71C: "mov w23, #0x12",
        0x2AE794: "add w1, w8, #0x28", 0x2AE7A8: "add w1, w8, #0x40",
        0x2AE7B4: "str w19, [x20, #0x48]",
        # Init and quiesce callbacks update local flags. The BCON poll is separate.
        0x2C6178: "cbz w8, #0x2c61e0", 0x2C6184: "cmp w8, #0x11",
        0x2C6194: "cmp w8, #0xf", 0x2C61BC: "strb w19, [x20, #0xc1]",
        0x2C61E8: "cmp w8, #0xd", 0x2C61F4: "add x8, x8, #0xe80", 0x2C61F8: "strb w19, [x8]",
        0x2C6278: "mov w20, #0x28", 0x2C627C: "ldrb w8, [x19, #0xc1]",
        0x2C6280: "tbnz w8, #0, #0x2c62b4", 0x2C6290: "b.ne #0x2c627c",
        0x2C62B0: "bl #0x30858", 0x2C62CC: "mov w2, wzr", 0x2C62D0: "bl #0x2c6cc0",
        0x2C6338: "ldrb w8, [x19, #0xc0]", 0x2C633C: "tbnz w8, #0, #0x2c64b4",
        0x2C6370: "strb wzr, [x23]", 0x2C63F0: "mov w2, #1", 0x2C63F4: "bl #0x2c6cc0",
        0x2C64B0: "tbz w8, #0, #0x2c64f4", 0x2C64F8: "mov w20, #0x28",
        0x2C64FC: "ldrb w8, [x23]", 0x2C6500: "tbnz w8, #0, #0x2c6560",
        0x2C6510: "b.ne #0x2c64fc", 0x2C65F8: "bl #0x325240", 0x2C6660: "bl #0x317954",
        0x2C6678: "and w8, w8, #0x1f", 0x2C667C: "cmp w8, #4",
    })


def notifications(d, b):
    verify(d, {
        # Group message -> type 2 on the ordinary branch only. On the
        # alternate branch it is the init message that can trigger type 2.
        0x2CA038: "add x21, x9, #0xf78", 0x2CA048: "mov x17, #0x7c0",
        0x2CA05C: "ldr w8, [x20, #8]", 0x2CA068: "cbnz w8, #0x2ca204",
        0x2CA06C: "ldrb w9, [x21, #5]", 0x2CA070: "ldr w8, [x20, #0xc]",
        0x2CA074: "tbnz w9, #0, #0x2ca108", 0x2CA078: "cmp w0, #2",
        0x2CA07C: "b.eq #0x2ca108", 0x2CA088: "cmp w8, #0xd",
        0x2CA0CC: "mov w2, #1", 0x2CA0D0: "b #0x2ca1bc",
        0x2CA108: "cmp w8, #0xd", 0x2CA10C: "b.ne #0x2ca204",
        0x2CA110: "cmp w0, #3", 0x2CA114: "b.ne #0x2ca17c",
        0x2CA154: "mov w2, #1", 0x2CA178: "blraa x8, x16",
        0x2FC248: "cmp w2, #1", 0x2FC25C: "strb w9, [x8]", 0x2FC260: "bl #0x2fc2ec",
        0x2FC324: "add x3, x3, #0x5e0",
        # Standby is distinct from quiesce and start.
        0x2C617C: "cmp w8, #0x18", 0x2C61D0: "cmp w8, #0xe",
        0x2C61D8: "strb w19, [x20, #0xc2]", 0x2C642C: "strb wzr, [x19, #0xc1]",
        0x2CA060: "cmp w8, #0x18", 0x2CA0D8: "cmp w8, #0xe",
        0x2CA0DC: "b.eq #0x2ca1e4", 0x2CA0E0: "cmp w8, #0xf",
        0x2CA0F8: "add x3, x3, #0xaed", 0x2CA1F4: "add x3, x3, #0xb01",
        0x2CA080: "cmp w8, #0xf", 0x2CA084: "b.eq #0x2ca17c",
        0x2CA1A4: "ldrb w8, [x19, #0xc0]", 0x2CA1AC: "b.ne #0x2ca204",
        0x2CA1B8: "mov w2, #2", 0x2CA1CC: "mov x17, #0x4b8", 0x2CA1DC: "blraa x8, x16",
        0x2FC218: "bl #0x2fc228", 0x2FC240: "cmp w2, #2", 0x2FC244: "b.eq #0x2fc268",
        0x2FC29C: "ldr x8, [x16, #0xfd0]", 0x30091C: "ldr x0, [x0, #0x3b98]",
        0x31D484: "adrp x16, #0x89a000", 0x31D488: "add x16, x16, #0xb78",
        0x31D48C: "add x16, x16, #0x10", 0x31D4A4: "str x0, [x19, #0x3b98]",
        0x2FC2C4: "ldr x9, [x16, #0x170]", 0x24B07C: "mov x17, #0x178",
        0x24B088: "mov w2, #1", 0x24AF80: "mov w22, #0x4024",
        0x24AF84: "movk w22, #0x19, lsl #16", 0x24AF98: "add w1, w9, #0x970",
        0x24AFA0: "str w2, [x8, w9, uxtw]", 0x24AFE4: "str w2, [x8, w9, uxtw]",
    })
    for i, pc in ((84, 0x5AD0), (102, 0x5E9C), (103, 0x5ED0), (144, 0x5E7C)):
        assert word(b, 4 * i) == 0x100000 + 0x2C + pc + 1
    assert word(d, 0x874C48) == 0x3E4266 and word(d, 0x874C40) == 0x66A0
    assert unpack_from("<3I", d, 0x3E4266 + 0x1C + 16) == (1, 1, 0x101B47)
    thumb_sites(b, {
        # Init message before scheduler, quiesce, group message conditional on count.
        0x948: "bl #0x59d0", 0x95A: "bl #0x63ce",
        0x5ABC: "movs r0, #0", 0x5ABE: "movs r1, #0xd", 0x5AC0: "movs r2, #0",
        0x5AC2: "bl #0x7010", 0x5AC8: "str r0, [r4, #0x14]", 0x5ACE: "pop {r4, r5, r6, r7, pc}",
        0x56EA: "movs r0, #0x18", 0x56EC: "movs r1, #0xe", 0x56EE: "movs r2, #0",
        0x56F4: "b.w #0x7010", 0x5750: "movs r0, #0x18", 0x5752: "movs r1, #0xf",
        0x5754: "movs r2, #0", 0x575A: "b.w #0x7010",
        0x57BE: "movs r0, #0x11", 0x57C0: "movs r1, #0xf", 0x57C2: "movs r2, #0",
        0x57C8: "b.w #0x7010", 0x6452: "blx r0", 0x6454: "cmp.w r8, #1",
        0x647E: "cmp r0, sl", 0x6480: "bne #0x648e",
        0x6482: "movs r0, #0", 0x6484: "movs r1, #0xf", 0x6486: "movs r2, #0", 0x6488: "bl #0x7010",
        # Two state/event pairs start at (1,0), dispatch needs a matching event.
        0x26EA: "movs r4, #0", 0x272E: "movs r2, #1",
        0x274A: "str.w r2, [r5, #0x1dc]", 0x274E: "str.w r4, [r5, #0x1e0]",
        0x2752: "str.w r2, [r5, #0x1e4]", 0x2756: "str.w r4, [r5, #0x1e8]",
        0x2614: "cmp r3, r1", 0x2616: "bne #0x262a", 0x2620: "blx r2",
        0x268A: "cmp r3, r1", 0x2696: "blx r2", 0x5E88: "bl #0x2f56",
        0x2F8C: "movs r2, #1", 0x2F90: "str.w r2, [r1, #0x1e0]",
        0x2FB0: "movs r0, #1", 0x2FB2: "str.w r0, [r4, #0x1e8]",
        # A shared job submit site. Distinct LEC and SPI software busy flags.
        0x1C7A: "bl #0xb36", 0x1D4A: "bl #0xb36", 0x219A: "bl #0xb36",
        0xB4C: "movw r8, #0x4010", 0xB52: "movt r8, #0x406b",
        0xE36: "movs r1, #1", 0xE3A: "str.w r1, [r8, #0x58]",
        0xE3E: "add sp, #4", 0xE44: "pop {r4, r5, r6, r7, pc}",
        0x5ADA: "bl #0xfaa", 0x2EA8: "b.w #0xf82", 0x2F52: "b.w #0x102e",
        0xF82: "movw r1, #0x689c", 0xF8E: "strb r2, [r1]",
        0x1038: "movw r2, #0x68a0", 0x1044: "strb r1, [r2]",
    })


def audit(raw):
    check(__debug__ and sha256(raw).hexdigest() == REFERENCE, "need unoptimized Python and J604 26B123 DCP")
    assert unpack_from("<QQI", raw, 136) == (0, 0x38820C, 4096)
    d = raw[4096:]
    for base, slots in (
        (0x89CC20, {0x818: 0x28B9E8}),
        (0x879C30, {0x30: 0x32E60C, 0x40: 0x31A2E8, 0x4C8: 0x311D78, 0x1008: 0x3008AC, 0xFD0: 0x30091C}),
        (0x87AFB0, {0x3C0: 0x2FC5B0, 0x4B8: 0x2FC208}),
        (0x875EA8, {0x20: 0x2D3E54, 0x100: 0x2CA008, 0x108: 0x2C6214, 0x110: 0x2C6160, 0x120: 0x2C3D40}),
        (0x874B18, {0x20: 0x2AF650, 0x28: 0x2AE6E0, 0x30: 0x2AE68C, 0x40: 0x2AE3DC}),
        (0x89AB88, {0x170: 0x24B020, 0x178: 0x24AE7C}),
    ):
        for shift, target in slots.items():
            assert word(d, base + shift) == target
    for pc, label in (
        (0x8405E0, b"handle_stage1_enable blm_en %d ltm_en %d"),
        (0x839AED, b"BLM Standby --> On"), (0x839B01, b"BLM On --> Standby"),
        (0x839D43, b"BLM init not done"), (0x839D56, b"Couldnt shut down blm correctly."),
        (0x839D81, b"Quiescing callback"), (0x830714, b"UPBlock_VFTG_v1.cpp"),
        (0x840627, b"write_bcon_register_safe"), (0x8406B4, b"read_bcon_register_safe"),
    ):
        assert d.startswith(label, pc)
    assert tuple(word(d, k) for k in (0x395D10, 0x395D18, 0x3951C0)) == (0x824000, 0x724000, 0x7A4000)
    for i, expected in enumerate(((0x8550, 0x874BD8, 6), (0x9088, 0x874C38, 3))):
        size, ptr, count = unpack_from("<3Q", d, 0x874AD8 + 24 * i)
        ptr &= 0xFFFFFFFF
        assert (size, ptr, count) == expected
        assert sum(word(d, ptr + 16 * j + 8) for j in range(count)) == size
    outer_paths(d)
    power_paths(d)
    notifications(d, image(raw))
    print("26B123 static paths OK: conditional enable/disable, M3 load, notifications, jobs")
    print("No active zone bank, fetch timing or panel result established by these checks.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--apple", action="store_true", help="read public Apple asset in memory")
    group.add_argument("--file", type=Path, help="public decompressed J604 DCP with 4 KiB header")
    args = parser.parse_args()
    audit(apple()[0] if args.apple else args.file.read_bytes())
