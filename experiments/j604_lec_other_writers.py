"""J604 26B123. Static checks for LEC writers outside BCAL construction.
Use --apple for the public image or --file for an offline copy.
Only public Apple files in memory. No devices, boot, dynamic execution, or local panel data.
Offsets follow the 4 KiB public image header. Stream addresses precede either bias.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from j604_linux_lus_check import REFERENCE, apple
from pza_timing_override import MD, code, spans, offsets, verify, word
from pza_access import decode
from factory_bcal import check
from bcal_boot_order_static import calls

CTRL = 0x6b4010
TEXT = 0x38820c
BULK, DIRECT = 0x1a29fc, 0x1a2c28


def controls(d):
    for table, slot, target in [
        (0x879c30, 0x1080, 0x2fb648), (0x87afb0, 0x5e0, 0x2fb640),
        (0x875ea8, 0x130, 0x2c37cc), (0x875ea8, 0x160, 0x2c2adc),
        (0x89cc20, 0x8c8, 0x28ae10), (0x875ea8, 0x20, 0x2d3e54),
    ]:
        check(word(d, table + slot) == target, hex(target))
    for index, method, site, target, name in [
        (202, 0x2cc114, 0x2cc130, 0x2cc7b8, 'enableLAC'),
        (201, 0x2cc0ec, 0x2cc108, 0x2cc7e0, 'enableBLMSloper'),
        (244, 0x2cc030, 0x2cc04c, 0x2cc918, 'BLMAHOutputLogEnable'),
        (198, 0x2cc058, 0x2cc074, 0x2cc898, 'BLMAHOutputFreq'),
        (245, 0x2cc0a0, 0x2cc0c0, 0x2cc824, 'BLMAHStatsLogEnable'),
    ]:
        check(d.startswith(name.encode() + b'\0', word(d, 0x86b460 + 8*index)), name)
        verify(d, {method: 'adrp x16, #0x2cc000',
                   method+4: f'add x16, x16, #{target & 4095:#x}',
                   site: f'mov w1, #{index:#x}'})
    for p, label in [
        (0x838266, b'LACSProcessor.cpp\0'), (0x839faf, b'write_lac_cfgs\0'),
        (0x83a289, b'iomfb_blm_row_x_talk_enable\0'),
        (0x83a1b1, b'iomfb_blm_single_phase_mode_disable\0'),
        (0x83a2c9, b'write_row_x_talk_reg_config'), (0x822ef8, b'Parser i: set RXTK data succeeded')
    ]:
        check(d.startswith(label, p), label.decode())
    verify(d, {
        0x2cc7bc: 'cmp w8, #1', 0x2cc7c0: 'b.ne #0x2cc7d8',
        0x2cc7c4: 'ldrb w8, [x0, #0xa0]', 0x2cc7c8: 'ldrb w9, [x1, #0x40]',
        0x2cc7cc: 'and w8, w8, #0xffffffef', 0x2cc7d0: 'orr w8, w8, w9, lsl #4',
        0x2cc7d4: 'strb w8, [x0, #0xa0]', 0x2cc7f4: 'and w8, w8, #0xffffffdf',
        0x2cc7f8: 'orr w8, w8, w9, lsl #5', 0x2cc7fc: 'strb w8, [x0, #0xa0]',
        # Two guarded calls of the secondary slot.
        0x28689c: 'ldrb w8, [x0, #0xb86]', 0x2868a0: 'tbnz w8, #0, #0x2868f4',
        0x2868cc: 'mov x17, #0x5e0', 0x2868dc: 'blraa x8, x16',
        0x2868e0: 'mov w8, #1', 0x2868e4: 'strb w8, [x19, #0xb86]',
        0x289254: 'mov w8, #0x61a6', 0x289260: 'tbnz w8, #0, #0x289294',
        0x289278: 'mov x17, #0x5e0', 0x289288: 'blraa x8, x16',
        0x28928c: 'mov w8, #1', 0x289290: 'strb w8, [x19]',
        0x2fb3e0: 'add x8, x0, #0x16, lsl #12', 0x2fb3e4: 'add x22, x8, #0xde4',
        0x2fb4cc: 'bl #0x1c33dc', 0x2fb4d8: 'mov w20, w0', 0x2fb510: 'strb w20, [x22]',
        0x2fb640: 'sub x0, x0, #0x10', 0x2fb644: 'b #0x2fb648',
        0x2fb6d8: 'mov x17, #0x130', 0x2fb6ec: 'blraa x8, x16',
        0x2c38f0: 'adrp x1, #0x838000', 0x2c3904: 'add x1, x1, #0x266',
        0x2fb6f0: 'add x8, x19, #0x16, lsl #12', 0x2fb6f4: 'add x8, x8, #0xde4',
        0x2fb6f8: 'ldrb w8, [x8]', 0x2fb6fc: 'cmp w8, #1', 0x2fb700: 'b.ne #0x2fb790',
        0x2fb728: 'ldr x0, [x19, #0x90]', 0x2fb73c: 'ldr x8, [x16, #0x8c8]',
        0x2fb74c: 'blraa x8, x17', 0x28ae10: 'ldr x0, [x0, #0x5f38]',
        0x2fb758: 'mov x1, x0', 0x2fb764: 'ldr x3, [x16, #0x160]', 0x2fb78c: 'braa x3, x16',
        # LAC optional bit replacement, including write on failure.
        0x2c2af0: 'ldr w8, [x1, #8]', 0x2c2af4: 'mov w22, #0x4010',
        0x2c2af8: 'movk w22, #0x6b, lsl #16', 0x2c2b00: 'add w8, w8, w22',
        0x2c2b04: 'mov x20, x1', 0x2c2b08: 'and w8, w8, #0xfffffffc',
        0x2c2b0c: 'ldr w19, [x9, w8, uxtw]', 0x2c2b10: 'mov x21, x0',
        0x2c2b14: 'bl #0x2c2b84', 0x2c2b18: 'cbz w0, #0x2c2b28',
        0x2c2b1c: 'ldrb w8, [x21, #0xa0]', 0x2c2b20: 'lsr w8, w8, #4',
        0x2c2b24: 'bfi w19, w8, #6, #1', 0x2c2b28: 'ldr w8, [x20, #0xc]',
        0x2c2b30: 'add w1, w8, w22', 0x2c2b34: 'and w8, w1, #0xfffffffc',
        0x2c2b38: 'str w19, [x9, w8, uxtw]', 0x2c2b3c: 'ldr x0, [x20, #0x18]',
        0x2c2ba0: 'ldr x21, [x0, #0xa8]', 0x2c2ba4: 'cbz x21, #0x2c2d48',
        0x2c2ba8: 'ldrb w8, [x21, #0x5e0]', 0x2c2bac: 'tbnz w8, #1, #0x2c2bd8',
        0x2c2bb0: 'adrp x8, #0x839000', 0x2c2bc0: 'add x8, x8, #0xfaf',
        0x2c2d14: 'ldrb w9, [x8, #0x5e0]', 0x2c2d18: 'tbnz w9, #2, #0x2c2d64',
        0x2c2d48: 'mov w0, wzr', 0x2c2ddc: 'mov w0, #1',
        # Same logical offset after normal construction, on the row-curve path.
        0x2c40a0: 'bl #0x2c2b84', 0x2c40d0: 'str w21, [x9, w8, uxtw]',
        0x2c4204: 'mov w28, #0x4010', 0x2c4208: 'movk w28, #0x6b, lsl #16',
        0x2c4794: 'adrp x8, #0x83a000', 0x2c479c: 'add x8, x8, #0x2c9',
        0x2c47f4: 'ldr w8, [x19, #8]', 0x2c47fc: 'add w8, w8, w28',
        0x2c4800: 'and w8, w8, #0xfffffffc', 0x2c4804: 'ldr w20, [x9, w8, uxtw]',
        0x2c4814: 'adrp x0, #0x83a000', 0x2c4818: 'add x0, x0, #0x289',
        0x2c483c: 'adrp x0, #0x83a000', 0x2c4840: 'add x0, x0, #0x1b1',
        0x2c4870: 'and w9, w20, #0xff9fffff', 0x2c4874: 'ldr w10, [x19, #0xc]',
        0x2c4878: 'orr w9, w9, w8, lsl #21', 0x2c487c: 'orr w2, w9, w8, lsl #22',
        0x2c4884: 'add w1, w10, w28', 0x2c4888: 'and w9, w1, #0xfffffffc',
        0x2c488c: 'str w2, [x8, w9, uxtw]',
    })


WINDOWS = [(CTRL, CTRL+4), (0x6b8800, 0x6be680), (0x6c0b40, 0x6d4640)]


def outside(start, end):
    # Common location and the two known differences between stream modes.
    return all(end <= a+delta or start >= b+delta
               for a, b in WINDOWS for delta in (0, -0x1000000, 0x1000000))


def fixed(d):
    # Split known generated code at the 26B123 direct calls and common tails.
    # Never apply the 26D5 target table embedded in spans().
    verify(d, {
        0x3585f8: 'bl #0x3540f8', 0x358600: 'bl #0x354750',
        0x358608: 'bl #0x3551e8', 0x358658: 'bl #0x355820',
        0x33c944: 'bl #0x3384b4', 0x33c94c: 'bl #0x338b0c',
        0x33c954: 'bl #0x3395a4', 0x33c95c: 'bl #0x339b6c',
        0x247028: 'cmp w20, #7', 0x24702c: 'b.eq #0x2484f4', 0x247030: 'cmp w20, #6',
        0x247a7c: 'b #0x2498a0', 0x247a80: 'cmp w20, #7',
        0x247a84: 'b.eq #0x248ecc', 0x247a88: 'cmp w20, #6', 0x2484d4: 'b #0x2498a0',
        0x248ec4: 'bl #0x35404c', 0x248ec8: 'b #0x2498a0', 0x24989c: 'bl #0x338408',
        0x2cada0: 'cmp w21, #5', 0x2cada8: 'bl #0x355820', 0x2caea8: 'cmp w21, #5',
        0x2caeb0: 'bl #0x339b6c', 0x2caef0: 'cmp w8, #7',
        0x2caf00: 'bl #0x35404c', 0x2caf10: 'bl #0x338408',
        0x2cadb4: 'mov w22, #0x4014', 0x2cadb8: 'movk w22, #0x6b, lsl #16',
        0x2cadbc: 'add w1, w8, w22', 0x2cadcc: 'str w10, [x8, w9, uxtw]',
        0x2cae00: 'add w22, w22, #0x20', 0x2cae08: 'mov w24, #8',
        0x2cae18: 'add w1, w22, w8', 0x2cae20: 'str w2, [x9, w8, uxtw]',
        0x2cae4c: 'add w22, w22, #4', 0x2cae54: 'b.ne #0x2cae0c',
        0x2cae60: 'mov w9, #0x4010', 0x2cae64: 'add w8, w8, #0x6b5, lsl #12',
        0x2cae68: 'add w1, w8, #0x4e0', 0x2cae6c: 'movk w9, #0x120, lsl #16',
        0x2cae74: 'str w9, [x10, w8, uxtw]',
    })
    small = [0x6b4014, *range(0x6b4034, 0x6b4054, 4)]
    base = small + [0x6b4940, 0x6b4958, 0x6b495c, 0x6b54e0, 0x6b7f04, 0x6b7f08]
    tail = (0x2498a0, 0x249908)
    sets = [
        [(0x355b04, 0x3585f8), (0x3540f8, 0x354750), (0x354750, 0x3551e8),
         (0x3551e8, 0x355820), (0x35860c, 0x358658), (0x355820, 0x3559c4), (0x35865c, 0x359488)],
        [(0x339e50, 0x33c944), (0x3384b4, 0x338b0c), (0x338b0c, 0x3395a4),
         (0x3395a4, 0x339b6c), (0x339b6c, 0x339d10), (0x33c960, 0x33d790)],
        [(0x355820, 0x3559c4)], [(0x339b6c, 0x339d10)],
        [(0x247038, 0x247a7c), tail], [(0x247a90, 0x2484d4), tail],
        [(0x2484f4, 0x248ec4), (0x35404c, 0x3540f8), tail],
        [(0x248ecc, 0x24989c), (0x338408, 0x3384b4), tail],
    ]
    counts = []
    for n, chunks in enumerate(sets):
        rows = []
        for a, b in chunks:
            check(all(op not in ('b', 'bl') for op, _ in code(d, a, b).values()), hex(a))
            rows += spans(d, a, b)
        dest = offsets(rows)
        check([i for i in dest if 0x6b4000 <= i < 0x6e1840] == (base if n < 4 else small), hex(chunks[0][0]))
        if n >= 4:
            check(len(dest) == 304, 'timing branch')
        check(all(outside(a, a+4) for a in dest), 'fixed range')
        counts.append(len(dest))
    check(counts == [23798, 23024, 15, 15, 304, 304, 304, 304], 'expanded sets')
    return counts


def legacy(d):
    verify(d, {
        0x1ba428: 'mov w8, #2', 0x1ba430: 'str w8, [sp, #0x1c]',
        0x1ba654: 'add x11, x9, #0x30', 0x1ba664: 'ldrb w11, [x11]',
        0x1ba668: 'str w11, [sp, #0x50]', 0x1ba670: 'add x11, x9, #0x31',
        0x1ba680: 'ldrb w11, [x11]', 0x1ba684: 'str w11, [sp, #0x54]',
        0x1ba724: 'add x20, sp, #0x1c', 0x1ba734: 'add x1, x20, #0x4c',
        0x1ba738: 'mov w2, #6', 0x1ba740: 'bl #0x1b5474',
        0x1ba9c8: 'add x1, sp, #0x1c', 0x1ba9cc: 'mov w0, #0x60',
        0x1ba9d0: 'mov w2, #0x374', 0x1ba9d4: 'blraaz x8',
        0x2cbebc: 'mov w8, #0x374', 0x2cd7f4: 'mov w2, #0x374',
        0x304f30: 'mov w0, #0x374', 0x304f34: 'movk w0, #0x3180, lsl #16',
        0x2c42a8: 'ldr w8, [x26, #0x6dc]', 0x2c42ac: 'cmp w8, #2',
        0x2c42b0: 'b.eq #0x2c460c', 0x2c42b4: 'cmp w8, #1', 0x2c42b8: 'b.ne #0x2c48f8',
        0x2c4360: 'ldr w9, [x26, #0x714]', 0x2c436c: 'ldr w8, [x26, #0x710]',
        0x2c4370: 'bfi w2, w9, #8, #3', 0x2c4378: 'bfi w2, w8, #0xc, #3',
        0x2c437c: 'b #0x2c45ec', 0x2c45f8: 'str w2, [x8, w9, uxtw]',
        0x1a2a44: 'add x19, x22, x3, lsl #2', 0x1a2a50: 'cmp x19, x0',
    })
    v = code(d, 0x1ba3c0, 0x1ba9d8)
    check([p for p, (op, a) in v.items() if op.startswith('st') and a.endswith('[sp, #0x1c]')] == [0x1ba430], 'version direct stores')
    slots = [
        (0x2c4324, 0x590, 0x18, 0x714), (0x2c433c, 0x5a8, 0x30, 0x714), (0x2c4358, 0x5c0, 0x48, 0x714),
        (0x2c42d8, 0x5d4, 0x5c, 0x710), (0x2c42f0, 0x5ec, 0x74, 0x710), (0x2c430c, 0x604, 0x8c, 0x710),
    ]
    for i, (p, src, dst, k) in enumerate(slots):
        minus = i%3 == 2
        verify(d, {p: 'bl #0x1a29fc', p-4:f'add x2, x8, #{src:#x}',
                   p-(16 if minus else 8):f'add w1, w21, #{dst:#x}',
                   (0x2c42bc if p == 0x2c42d8 else p-(24 if minus else 20)):f'ldr w{8 if minus else 3}, [x26, #{k:#x}]'})
        if minus:
            verify(d, {p-12: 'sub w3, w8, #1'})
        if i < 5:
            check(slots[i+1][1]-src == slots[i+1][2]-dst == (20 if minus else 24), 'slot widths')
    check(0x6b56a0+slots[-1][2]+5*4 == 0x6b5740, 'nominal exclusive end')
    old = MD.skipdata
    try:
        MD.skipdata = True
        sites = [p for p, _, op, arg in MD.disasm_lite(d[:0x38820c], 0) if op == 'mov' and arg.endswith(', #0x374')]
    finally:
        MD.skipdata = old
    check(sites == [0x1ba9d0, 0x2cbebc, 0x2cd7f4, 0x304f30], 'immediate length candidates')
    print('Identified RXTK producer: internal v2. Legacy slots allow 6,6,5 per group by layout only.')
    print('Three-bit packing follows six calls. No inferred runtime count bound for v1.')


def temperature(d):
    # The same two count slots feed all eight calls. Only bound the verified
    # normal producers below. Coordinates and reciprocal tables use word counts.
    check((word(d, 0x86c5d0), word(d, 0x86c5d4)) == (0x204c98, 0x801198fb), 'axis getter')
    verify(d, {
        0x204c98: 'cbz w1, #0x204cb0', 0x204c9c: 'cmp w1, #1',
        0x204ca8: 'mov w9, #0x624', 0x204cb4: 'mov w9, #0x620',
        0x204cb8: 'ldr w9, [x0, x9]', 0x204cbc: 'str w9, [x3]',
        0x204d98: 'ldr w8, [x20, #0x704]', 0x204d9c: 'ldr w9, [x20, #0x708]',
        0x204da0: 'cmp w8, #0x12', 0x204da4: 'b.hi #0x204e54',
        0x204da8: 'cmp w9, #0x13', 0x204dac: 'b.hs #0x204e54',
        0x204de0: 'ldr w8, [x20, #0x704]', 0x204de4: 'str w8, [x19, #0x620]',
        0x204de8: 'ldr w8, [x20, #0x708]', 0x204df0: 'str w8, [x19, #0x624]',
        0x2cafe4: 'bl #0x2c4910', 0x2caff4: 'tbz w8, #7, #0x2caf3c',
        0x2cb004: 'bl #0x2cb020', 0x2cb0c0: 'mov w1, wzr', 0x2cb1b0: 'mov w1, #1',
        0x2cb0d8: 'add x3, sp, #0xc', 0x2cb1a8: 'add x3, sp, #0xc',
    })
    for start, slot in ((0x2051c0, 0x620), (0x2051f8, 0x624)):
        verify(d, {
            start: 'mov w8, #1', start+4: f'str w8, [x19, #{slot:#x}]',
            start+8: 'mov x9, #-0x11', start+32: f'b.ls #{start+56:#x}',
            start+40: 'add w10, w9, #0x13', start+44: f'str w10, [x19, #{slot:#x}]',
            start+48: 'adds x9, x9, #1', start+52: f'b.lo #{start+12:#x}',
        })
    for getter, call, bulk in ((0x2cb0d4, 0x2cb0e0, 0x2cb178), (0x2cb1c0, 0x2cb1c8, 0x2cb264)):
        verify(d, {
            getter: 'ldr x8, [x16, #0xa0]!', call-4: 'movk x16, #0x98fb, lsl #48',
            call: 'blraa x8, x16', call+4: 'ldr w4, [sp, #0xc]',
            call+120: 'ldr w4, [sp, #0xc]', bulk: 'mov x3, x4',
            bulk+20: 'ldr w3, [sp, #0xc]',
        })
    return 18


def blocks(d):
    verify(d, {
        0x1a2a20: 'ldr w8, [x21, #8]', 0x1a2a2c: 'add w22, w8, w1',
        0x1a2a44: 'add x19, x22, x3, lsl #2', 0x1a2af8: 'b #0x1a2c28',
        0x1a2c48: 'and w8, w2, #0xfffffffc', 0x1a2c8c: 'str w10, [x22], #4',
        0x1a2c90: 'subs w8, w8, #1', 0x1a2c94: 'b.ne #0x1a2c78',
        # RXTK: distinguish the parser's internal payload from outer file version.
        0x1ba428: 'mov w8, #2', 0x1ba430: 'str w8, [sp, #0x1c]',
        0x1ba9c8: 'add x1, sp, #0x1c', 0x1ba9cc: 'mov w0, #0x60',
        0x1ba9d0: 'mov w2, #0x374', 0x1ba9d4: 'blraaz x8',
        0x1ba9e4: 'adrp x3, #0x822000', 0x1ba9ec: 'add x3, x3, #0xef8',
        0x2cbe98: 'mov w8, #0x60', 0x2cbeb8: 'str w8, [x0, #0x1c]',
        0x2cbebc: 'mov w8, #0x374', 0x2cbed0: 'str w8, [x0, #0x38]',
        0x2cbf08: 'adrp x16, #0x2cd000', 0x2cbf0c: 'add x16, x16, #0x7bc',
        0x2cd7cc: 'ldr w8, [x1]', 0x2cd7d0: 'sub w8, w8, #1',
        0x2cd7d4: 'cmp w8, #1', 0x2cd7d8: 'b.hi #0x2cd800',
        0x2cd7dc: 'add x8, x0, #0x2c, lsl #12', 0x2cd7e0: 'add x8, x8, #0x550',
        0x2cd7e8: 'strb w9, [x8]', 0x2cd7f0: 'add x0, x8, #0x554',
        0x2cd7f4: 'mov w2, #0x374', 0x2cd7f8: 'bl #0x59fc',
        0x2c3df0: 'add x8, x0, #0x2b, lsl #12', 0x2c3e00: 'add x26, x8, #0xe78',
        0x2c429c: 'ldrb w8, [x26, #0x6d8]', 0x2c42a4: 'b.ne #0x2c4380',
        0x2c42a8: 'ldr w8, [x26, #0x6dc]', 0x2c42ac: 'cmp w8, #2',
        0x2c42b0: 'b.eq #0x2c460c', 0x2c42b4: 'cmp w8, #1', 0x2c42b8: 'b.ne #0x2c48f8',
        # BLM shared descriptor + per-frame requests.
        0x320840: 'str x22, [x8, #0x68]', 0x2af678: 'adrp x9, #0x395000',
        0x2af684: 'ldr d0, [x9, #0x1c0]', 0x2af69c: 'str d0, [sp, #0x20]',
        0x2af6bc: 'bl #0x2ae830', 0x2ae850: 'ldp q2, q3, [x1, #0x20]',
        0x2ae868: 'stur q2, [x0, #0x28]',
        0x2cc944: 'orr w8, w8, w9, lsl #3', 0x2cc950: 'strb w8, [x0, #0xa0]',
        0x2cc958: 'mov w9, #0x10', 0x2cc968: 'str w8, [x0, #0x20]',
        0x2cc8b8: 'tbnz w8, #3, #0x2cc8c8', 0x2cc8c0: 'strb w8, [x0, #0xa1]',
        0x2cc850: 'and w8, w8, #0xfe', 0x2cc854: 'orr w8, w8, w9',
        0x2cc85c: 'mov w9, #0x20', 0x2cc860: 'strb w8, [x0, #0xa0]',
        0x2cc870: 'str w8, [x0, #0x20]', 0x2d3eb4: 'tbz w8, #4, #0x2d3f34',
        0x2d3ee8: 'ldrb w9, [x19, #0xa0]', 0x2d3eec: 'bfxil w8, w9, #3, #1',
        0x2d3efc: 'tbz w8, #3, #0x2d3f28', 0x2d3f04: 'ldrb w9, [x19, #0xa1]',
        0x2d3f34: 'tbz w8, #5, #0x2d3f80', 0x2d3f64: 'ldrb w9, [x19, #0xa0]',
        0x2d3f68: 'bfi w8, w9, #5, #1',
        # Non-row blocks. The temperature count checks are separate.
        0x2c5814: 'mov w1, #0x8000', 0x2c581c: 'movk w1, #0x6e, lsl #16',
        0x2c5820: 'mov w3, #0xc8', 0x2c5bbc: 'mov w25, #0x8000',
        0x2c5bc4: 'movk w25, #0x6e, lsl #16', 0x2c5c88: 'str w2, [x9, w8, uxtw]',
        0x2c5cb8: 'cmp x28, #0x14', 0x2c5cc8: 'cmp x21, #0xa',
        0x2cb0ac: 'mov w23, #0x4bb0', 0x2cb0b0: 'movk w23, #0x6b, lsl #16',
        0x2cb13c: 'add w8, w23, w8', 0x2cb144: 'add w2, w8, #0x88',
        0x2cb164: 'add w2, w8, w23', 0x2cb17c: 'add w1, w23, #0x88',
        0x2cb194: 'mov w1, #0x4bb0', 0x2cb198: 'movk w1, #0x6b, lsl #16',
        0x2cb224: 'add w8, w23, w8', 0x2cb22c: 'add w2, w8, #0xcc',
        0x2cb244: 'add w8, w23, w8', 0x2cb250: 'add w2, w8, #0x44',
        0x2cb268: 'add w1, w23, #0xcc', 0x2cb280: 'add w1, w23, #0x44',
        0x2cb384: 'mov w22, #0x4bb0', 0x2cb388: 'movk w22, #0x6b, lsl #16',
        0x2cb39c: 'add w2, w8, #0x110', 0x2cb3a0: 'mov w4, #0x144',
    })
    found = calls(d, [(0x2c13ec, 0x2d4ac0)], (BULK, DIRECT))[0]
    check((len(found[BULK]), len(found[DIRECT])) == (39, 5), 'direct callers in selected range')
    table = {}
    for start, end, reg in [(0x2c42bc, 0x2c435c, 21), (0x2c4548, 0x2c45d8, 21), (0x2c46fc, 0x2c477c, 22)]:
        points = [p for p in found[BULK] if start <= p < end]
        c = list(code(d, start, end).values())
        check(len(points) == 6 and ('mov', f'w{reg}, #0x56a0') in c
              and ('movk', f'w{reg}, #0x6b, lsl #16') in c, hex(start))
        for i, (pc, delta) in enumerate(zip(points, [92, 116, 140, 24, 48, 72])):
            ins = list(code(d, points[i-1]+4 if i else start, pc).values())
            check(('add', f'w1, w{reg}, #{delta:#x}') in ins, hex(pc))
            if start == 0x2c42bc:
                minus = i%3 == 2
                key = 0x710 if i < 3 else 0x714
                check(('ldr', f'w{8 if minus else 3}, [x26, #{key:#x}]') in ins, hex(pc))
                check(not minus or ('sub', 'w3, w8, #1') in ins, hex(pc))
                n = None
            else:
                n = (6, 6, 5)[i%3]
                check(('mov', f'w3, #{n}') in ins, hex(pc))
            table[pc] = (0x6b56a0+delta, n)
    shared = word(d, 0x3951c0)
    check(shared == 0x7a4000 and d.startswith(b'BLM\0', 0x8388bc), 'BLM descriptor')
    for pc in found[BULK]:
        if not (0x2c8c00 <= pc < 0x2c9ea0 or 0x2d3e54 <= pc < 0x2d3fc0):
            continue
        args = list(code(d, pc-80, pc).values())
        load = ('ldr', f'x8, [x{20 if pc < 0x2d0000 else 19}, #0x68]')
        args = args[len(args)-1-args[::-1].index(load):]
        check(('ldr', 'w8, [x8, #0x28]') in args, hex(pc))
        term, = [r.split(', ')[-1] for op, r in args if op == 'add' and r.startswith('w1, w8, ')]
        if not term.startswith('#'):
            term = next(r.split(', ')[-1] for op, r in reversed(args) if op == 'mov' and r.startswith(term+', #'))
        n, = [int(r.split('#')[1], 0) for op, r in args if op == 'mov' and r.startswith('w3, #')]
        table[pc] = (shared+int(term[1:], 0), n)
    check([table[p] for p in (0x2d3ef4, 0x2d3f24, 0x2d3f70)] == [(0x7a56ac, 1), (0x7a5044, 1), (0x7a4c34, 1)], 'frame words')
    table[0x2c5824] = (0x6e8000, 200)
    axis_bound = temperature(d)
    for a, b, rel in [(0x2cb14c, 0x2cb184, 136), (0x2cb16c, 0x2cb19c, 0),
                    (0x2cb234, 0x2cb270, 204), (0x2cb258, 0x2cb284, 68)]:
        check(a in found[DIRECT] and b in found[BULK], hex(a))
        table[a] = table[b] = (0x6b4bb0+rel, axis_bound)
    table[0x2cb3ac] = (0x6b4cc0, 324)
    check(set(table) == set(found[BULK]+found[DIRECT]), 'unclassified helper')
    for pc, (first, n) in table.items():
        end = first+4*(n or 1)  # unknown lengths: start word only
        check(outside(first, end), hex(pc))
    check(sum(n is None for _, n in table.values()) == 6, 'legacy counts')
    return table


def audit(raw):
    check(sha256(raw).hexdigest() == REFERENCE and word(raw, 0x90) == TEXT, 'public 26B123 DCP')
    d = raw[4096:]
    controls(d)
    print('LAC 0x2c2b38, RXTK 0x2c488c: source bits 2-5 carried forward. Read/write biases may differ.')
    print('Base, short base, modes 6 and 7, words per branch:', fixed(d))
    legacy(d)
    table = blocks(d)
    print('BLM helper sites:', len(table), 'legacy RXTK lengths (starts checked only):', sum(n is None for _, n in table.values()))
    check(calls(d, [(0, TEXT)], [], [0x8716])[1][0x8716] == [0x2fb788], 'LAC dispatch reference')
    # Linear constant candidates, not proof about arbitrary computed offsets or runtime use.
    hits = decode(d, 'arm', 0, 0, TEXT, region=(0x6b3c00, 0x16e0000))
    terms = [(p, op, a) for p, op, a, _ in hits if (a & 0xffffff) == CTRL or
           0x6b8800 <= (a & 0xffffff) < 0x6be680 or 0x6c0b40 <= (a & 0xffffff) < 0x6d4640]
    check([p for p, _, _ in terms] == [0x2c2b0c, 0x2c2b38, 0x2c2b70, 0x2c40d0, 0x2c40f8,
        0x2c4804, 0x2c488c, 0x2c48b0, 0x2c52d8, 0x2c5300, 0x2c5358, 0x2c5380,
        0x2c5420, 0x2c5448, 0x2c54c8, 0x2c54f0], 'constant candidates')
    print('A64 control and table store candidates:', [(hex(p), hex(a)) for p, op, a in terms if op == 'str'])


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--apple", action="store_true", help="public 26B123 in memory")
    src.add_argument("--file", type=Path, help="decoded DCP with 4096-byte header")
    args = p.parse_args()
    audit(apple()[0] if args.apple else args.file.read_bytes())
