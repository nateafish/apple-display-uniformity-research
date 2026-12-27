"""Trace the standard J604614 user-calibration producer, 26D5036l only.

Inspect Apple's installed executable. Never invoke the Calibrator, construct
a storage record, compute a digest, or contact a storage service. Use only
the ordinary layout fixture at the framework's existing offline boundary.
"""
import json
import re

import unicorn.arm64_const as reg

from factory_bcal import local_record, payload, split_adcl
from j604_calibrator_records import PROGRAM, read
from j604_calibrator_toolbox import B, BUF, FB, Fragment, Images
from j604_ean_date import BASE, application_images
from j604_loader_cycle import user_layout
from j604_loader_save import Save

SIZE = 113284
ROUNDED = 114688


def producer(arch, code, owners):
    def method(name):
        return min(p for p, n in owners.items() if n == 'Calibrator '+name)

    def check(start, expected):
        for delta, s in expected.items():
            assert s in code[start+delta], (arch, hex(start+delta), code[start+delta], s)

    alloc = method('allocateEncoderBuffer')
    enc = 0x6C0F4 if arch.endswith('.x1') else 0x6D00C
    check(alloc, {0x44: '$isOLEDDisplay', 0x4C: f'bl {BASE+enc:#x}', 0x50: 'mov x21, x0',
                  0x58: 'mov x1, x21', 0x64: '_malloc_type_calloc', 0x6C: 'str x0, [x8]',
                  0x74: 'stp x21, x21, [x8, #0x8]', 0x78: 'str xzr, [x8, #0x18]'})
    check(enc, {0: 'cmp w0, #0x0', 4: 'mov w8, #0xba84', 8: 'movk w8, #0x1, lsl #16',
                16: 'csel x0, x9, x8, ne', 0x190: 'str d0, [x0, #0x60]',
                0x210: 'ldr w8, [x19, #0x60]', 0x214: 'cmp w8, #0x60, lsl #12',
                0x218: f'b.lo {BASE+enc+0x2B0:#x}', 0x234: '_CC_SHA256_Init',
                0x2C8: '_CC_MD5_Init', 0x2D8: '_CC_MD5_Update', 0x2E4: '_CC_MD5_Final',
                0x304: 'bl _time'})
    # Read both copies of the version constant (header and encoder state).
    raw = read('/usr/bin/otool', '-arch', arch, '-s', '__TEXT', '__const', PROGRAM)
    constants = {}
    for line in raw.splitlines():
        cols = line.split()
        if cols and re.fullmatch('[a-fA-F0-9]{16}', cols[0]):
            for i, x in enumerate(cols[1:]):
                constants[int(cols[0], 16)+4*i] = int(x, 16)

    def pair(p):
        page = int(code[p-4].split('; ')[1], 16)
        match = re.fullmatch(r'ldr d0, \[x8, #(0x[0-9a-f]+)\]', code[p])
        assert match and code[p-4].startswith('adrp x8,')
        addr = page+int(match[1], 16)
        return constants[addr], constants[addr+4]

    tag, version = pair(enc+0x16C)
    assert tag.to_bytes(4, 'big') == b'ADCL' and version == 5 << 16
    assert pair(enc+0x18C) == (version, 9) and version < 6 << 16

    commit = method('commitInternal')
    check(commit, {0x44: 'ldr x0, [x19, #0xe0]', 0x4C: 'ldurh w8, [x0, #0x69]',
                   0x50: 'mov w9, #0x1d', 0x54: 'bics wzr, w9, w8', 0x58: 'b.ne ',
                   0x5C: f'bl {BASE+enc+0x1C4:#x}', 0x60: 'cbz w0,', 0x68: '@""',
                   0x70: 'mov w2, #0x3', 0x74: 'movk w2, #0x101, lsl #16',
                   0x78: '$setCommand:fileName:'})
    submit = method('setCommand:fileName:')
    check(submit, {0x108: '@"COMMIT"', 0x10C: 'mov w10, #0x3',
                   0x110: 'movk w10, #0x101, lsl #16', 0x114: 'cmp w20, w10',
                   0x144: f'b.ne {BASE+submit+0x17C:#x}', 0x158: '@"Encoded_%@_%@_Data.bin"',
                   0x170: '$dumpCalibrationBuffer:', 0x18C: '$noDisplay',
                   0x19C: f'cbz w24, {BASE+submit+0x1A8:#x}', 0x1A8: 'ldr x8, [x21, #0xe0]',
                   0x1AC: 'ldr x3, [x8]', 0x1B0: 'ldr w4, [x8, #0x8]',
                   0x1BC: '$setCommand:inBuffer:inBufferSize:'})
    check(method('dumpCalibrationBuffer:'),
          {0x24: 'ldr x8, [x20, #0xe0]', 0x2C: 'ldr x2, [x8]', 0x3C: 'ldr x3, [x8, #0x18]',
           0x40: '$dataWithBytes:length:', 0x58: '$writeToBinFile:intoFile:'})
    other, = [p for p, s in code.items() if '$setCommand:inBuffer:inBufferSize:' in s
              and p != submit+0x1BC]
    assert owners[other] == 'Calibrator setLumaMap:'
    check(other, {-12: 'mov w2, #0x6', -8: 'movk w2, #0x100, lsl #16', -4: 'mov w4, #0x2bc0'})
    return dict(version=version >> 16, ordinary_integrity='MD5', sets_date=True,
                commit_input='encoder buffer', optional_file='output', capacity=SIZE)


def storage_boundary(v):
    # The fixture stands for the application's record types and sizes. It
    # has no real date, integrity value, meter readings or EAN envelope.
    record, _ = local_record()
    raw = user_layout(split_adcl(payload(record)))
    assert len(raw) == SIZE == 36+48+72*1572+16
    m = Save(v, raw)
    assert m.play() == 0 and not m.frames
    assert m.events == ([('power', 0)] + [('block', k) for k in [99, 100, 5]+[3]*72] +
                        [('power', 1), ('storage_boundary', SIZE), ('request21', 2)])
    assert m.u.mem_read(BUF, SIZE) == raw
    # Check the wrapper statically. Run only its two rounding instructions,
    # then separately test the local copy primitive using a neutral pattern.
    v.label(FB, B+0xCD68, '_UserCalibration_WriteEAN')
    v.label('/usr/lib/system/libsystem_malloc.dylib', v.stub(0x1B8135900),
            '_malloc_type_aligned_alloc')
    v.check({B+p: s for p, s in {
        0xC7DC: 'bl #0x1b6cccd68', 0xCD84: 'mov x20, x1', 0xCD88: 'mov x21, x0',
        0xCE08: 'add x8, x20, #0xfff', 0xCE0C: 'and x22, x8, #0xfffffffffffff000',
        0xCE20: 'mov w0, #0x1000', 0xCE24: 'mov x1, x22', 0xCE28: 'bl #0x1b8135900',
        0xCE2C: 'mov x23, x0', 0xCE30: 'mov x1, x21', 0xCE34: 'mov x2, x20',
        0xCE38: 'bl #0x1b80f93d0', 0xCE3C: 'mov w8, #0x414c',
        0xCE40: 'movk w8, #0x5543, lsl #16', 0xCE48: 'str x22, [sp, #0x40]',
    }.items()})
    copy = v.stub(0x1B80F93D0)
    test = Fragment(v, B+0xC000, copy, copy+0x1000)
    test.run(B+0xCE08, B+0xCE10, x20=SIZE)
    assert test.x(22) == ROUNDED
    dst, stop = 0x200000, B+0x1234
    test.u.mem_map(dst, ROUNDED)
    pattern = (bytes(range(256)) * (ROUNDED//256))[:SIZE]
    sentinel = b'\x55' * (ROUNDED-SIZE)
    test.u.mem_write(BUF, pattern)
    test.u.mem_write(dst+SIZE, sentinel)
    for i, val in enumerate((dst, BUF, SIZE)):
        test.u.reg_write(reg.UC_ARM64_REG_X0+i, val)
    test.u.reg_write(reg.UC_ARM64_REG_LR, stop)
    test.u.emu_start(copy, stop, count=1_000_000)
    assert test.u.reg_read(reg.UC_ARM64_REG_PC) == stop
    assert test.u.mem_read(dst, ROUNDED) == pattern+sentinel
    return dict(ordinary_block_count=75, block47=0, same_input_at_save=True,
                copy_length=SIZE, aligned_request=ROUNDED, storage_io=False)


def audit():
    app = {a: producer(a, c, o) for a, c, o in application_images()}
    return dict(slices=app, framework=storage_boundary(Images()))


if __name__ == '__main__':
    print(json.dumps(audit(), indent=2))
