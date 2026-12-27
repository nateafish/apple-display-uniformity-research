"""J604 26D5036l UCAL size budget, using read-only device-tree metadata.

Execute only arithmetic/lookup branches in isolated memory. No EAN connection,
no device requests, no image buffers and no actual or serialized header.
The available-space examples use artificial counters, never a real directory.
"""
import json
import struct
import sys

import unicorn as uc
import unicorn.arm64_const as arm

import bcal_hibernate_static as k
from factory_bcal import registry
from j604_calibrator_toolbox import B, FB, Fragment, Images
from j604_ucal_v5 import MIXED, SIZE

PAGE, UCAL = 4096, int.from_bytes(b'UCAL', 'big')
OBJ, DATA = 0x210000, 0x220000


def namespace():
    node, = registry('-p', 'IODeviceTree', '-r', '-n', 'ans', '-d', '1')
    ean, = registry('-r', '-c', 'AppleNVMeEAN', '-d', '1')
    assert ean['EmbeddedDeviceTypeEAN'] is True
    raw = node['namespaces']
    spec = list(struct.iter_unpack('<III', raw))
    entry, = [(i, n) for i, kind, n in spec if kind == 13]
    ident, count = entry
    assert (ident, count) == (3, 32768) and ean['IORegistryEntryName'] == 'NS_03'
    return raw, ident, count


def rounded():
    v = Images()
    v.label(FB, B+0xCD68, '_UserCalibration_WriteEAN')
    v.check({B+off: op for off, op in {
        0xCE08: 'add x8, x20, #0xfff', 0xCE0C: 'and x22, x8, #0xfffffffffffff000',
        0xCE20: 'mov w0, #0x1000', 0xCE24: 'mov x1, x22',
        0xCE34: 'mov x2, x20', 0xCE3C: 'mov w8, #0x414c',
        0xCE40: 'movk w8, #0x5543, lsl #16', 0xCE48: 'str x22, [sp, #0x40]',
    }.items()})
    t = Fragment(v, B+0xC000)
    sizes = []
    for n in (SIZE, MIXED):
        t.run(B+0xCE08, B+0xCE10, x20=n)
        assert t.x(22) == (n+PAGE-1)//PAGE*PAGE
        sizes.append(t.x(22))
    assert sizes == [114688, 139264] and MIXED == 137720
    return sizes


def instructions(d):
    syms, _ = k.inspect(d)
    assert syms[0xc671810] == '_memmove' and syms[0xc4e4de4] == '_IOLog'
    k.stub(d, 0xaf12b20, 0xc671810)
    k.stub(d, 0xaf11f70, 0xc4e4de4)
    assert d.startswith(b'namespaces\0', 0x7b1daac-k.BASE)
    assert b'inImageSize = 0x%x exceeds maxImageSize' in d[0x7b274c3-k.BASE:0x7b27516-k.BASE]
    assert d.startswith(b'void AppleNVMeEAN::imageSizeCheck(', 0x7b27516-k.BASE)
    k.verify(d, {
        # Controller copies 12-byte tuples after their count, then looks up the namespace ID.
        0xaeb4e20: 'adrp x1, #0x7b1d000', 0xaeb4e24: 'add x1, x1, #0xaac',
        0xaeb4e74: 'umull x8, w0, w8', 0xaeb4e78: 'lsr x24, x8, #0x23',
        0xaeb4f2c: 'ldr x26, [x20, #0x7e0]', 0xaeb4f54: 'add x0, x26, #4',
        0xaeb4f5c: 'bl #0xaf12b20', 0xaeb4f64: 'str w24, [x8]',
        0xaeb806c: 'mov w1, #0xd', 0xaeb8070: 'bl #0xaed1a7c',
        0xaebba60: 'ldr w8, [x11]', 0xaebba64: 'lsl w0, w8, #0xc',
        0xaed1ebc: 'bl #0xaebba0c', 0xaed1ee8: 'mov w20, #0x1000',
        0xaed1f04: 'stp wzr, w21, [x8, #8]', 0xaed1f08: 'str w20, [x8, #0x10]',
        0xaed1cf4: 'bl #0xaf04d10', 0xaf04d7c: 'bl #0xaebba0c',
        0xaf04d94: 'b.hs #0xaf04dbc', 0xaf04db4: 'str w20, [x8, #0xc]',
        # The UCAL size comparison only reports through IOLog. Both callers then
        # pass the same aligned length to a separate space check.
        0xaed20a0: 'tst w20, #0xfff', 0xaed20a4: 'b.ne #0xaed220c',
        0xaed212c: 'mov x2, x20', 0xaed2130: 'bl #0xaed22a4',
        0xaed2134: 'mov x0, x19', 0xaed2140: 'mov x3, x20', 0xaed2148: 'bl #0xaed234c',
        0xaed2164: 'mov x2, x20', 0xaed2168: 'bl #0xaed22a4',
        0xaed216c: 'mov x0, x19', 0xaed217c: 'mov x4, x20', 0xaed2180: 'bl #0xaed25b4',
        0xaed22c4: 'adrp x9, #0x7b2d000', 0xaed22c8: 'add x9, x9, #0x870',
        0xaed22cc: 'mov w10, #0x33', 0xaed22f8: 'ldr w8, [x11, #4]',
        0xaed2300: 'b.ls #0xaed2340', 0xaed233c: 'bl #0xaf11f70', 0xaed2348: 'retab',
        # Offset +8 in one entry stores the aligned size. eanGetSize reads it,
        # and eanRead requires an exact match. Directory and data remain private.
        0xaed2428: 'str w19, [x14]', 0xaed2534: 'str w9, [x8, #8]',
        0xaed253c: 'add w9, w9, w19', 0xaed2540: 'str w9, [x8, #0x10]',
        0xaed2648: 'ldr w11, [x10, #8]', 0xaed264c: 'subs w11, w22, w11',
        0xaed2650: 'b.ne #0xaed2704', 0xaed2744: 'bl #0xaed2d08',
        0xaed2760: 'bl #0xaed234c', 0xaf05238: 'mov w20, #0',
        0xaf05240: 'ldr w20, [x11, #8]', 0xaed2a40: 'ldr w8, [x11, #8]',
        0xaed2a44: 'cmp w22, w8', 0xaed2a48: 'b.ne #0xaed2ba0',
    })
    rows = [struct.unpack_from('<III', d, 0x7b2d870-k.BASE+12*i) for i in range(51)]
    nominal, = [limit for key, limit, _ in rows if key == UCAL]
    assert nominal == 524288
    return nominal


def checks(d, raw, ident, pages, regular, mixed, nominal):
    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    for p in (0xaeb4000, 0xaebb000, 0xaed2000, 0x7b2d000):
        m.mem_map(p, PAGE, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.mem_write(p, d[p-k.BASE:p-k.BASE+PAGE])
    for p in (OBJ, DATA):
        m.mem_map(p, PAGE, uc.UC_PROT_READ | uc.UC_PROT_WRITE)

    def run(start, end, steps=60, **values):
        for i, v in values.items():
            m.reg_write(getattr(arm, 'UC_ARM64_REG_'+i.upper()), v)
        m.emu_start(start, end, count=steps)
        return m.reg_read(arm.UC_ARM64_REG_PC)

    assert run(0xaeb4e6c, 0xaeb4e88, w0=len(raw)) == 0xaeb4e88
    cnt = m.reg_read(arm.UC_ARM64_REG_X24)
    assert cnt*12 == m.reg_read(arm.UC_ARM64_REG_X22) == len(raw)
    m.mem_write(OBJ+0x7e0, struct.pack('<Q', DATA))
    m.mem_write(DATA, struct.pack('<I', cnt)+raw)
    assert run(0xaebba1c, 0xaebba68, x0=OBJ, w1=ident) == 0xaebba68
    total = m.reg_read(arm.UC_ARM64_REG_W0)
    assert total == pages*PAGE == 134217728
    # Stop as soon as the comparison has branched, before any logging.
    for n in (regular, mixed, nominal):
        assert run(0xaed22c0, 0xaed2340, 500, w1=UCAL, w2=n) == 0xaed2340
        assert m.reg_read(arm.UC_ARM64_REG_W8) == nominal
    # Isolate space and directory-count comparisons. Stop before any
    # allocations, callbacks or other steps of adding/updating an entry.
    m.mem_write(OBJ+0xc8, struct.pack('<Q', DATA))
    trials = 0
    for free in (mixed-PAGE, mixed, mixed+PAGE):
        for entries in (1, 149, 150):
            m.mem_write(DATA+8, struct.pack('<III', entries, total, total-free))
            dest = run(0xaed236c, 0, 5, x0=OBJ, w3=mixed)
            expected = 0xaed2578 if free < mixed else 0xaed2380
            assert dest == expected
            if dest == 0xaed2380:
                dest = run(dest, 0, 4)
                assert dest == (0xaed2390 if entries < 150 else 0xaed2588)
            trials += 1
    extra = mixed-regular
    for free in (extra-PAGE, extra, extra+PAGE):
        m.mem_write(DATA+12, struct.pack('<II', total, total-free))
        dest = run(0xaed264c, 0, 7, w22=mixed, w11=regular, x9=DATA)
        assert dest == (0xaed27cc if free < extra else 0xaed2718)
        trials += 1
    return total, trials


def audit():
    if not __debug__:
        raise RuntimeError('Assertions required')
    d = k.boot_image()
    nominal = instructions(d)
    regular, mixed = rounded()
    raw, ident, pages = namespace()
    total, trials = checks(d, raw, ident, pages, regular, mixed, nominal)
    return dict(build='26D5036l', namespace_bytes=total, ucal_size_reference=nominal,
                ordinary=SIZE, ordinary_aligned=regular, mixed=MIXED, mixed_aligned=mixed,
                mixed_pages=mixed//PAGE, reference_margin=nominal-mixed,
                extra_if_updating_ordinary=mixed-regular, synthetic_space_checks=trials,
                max_entries=150, actual_entry_count=None, actual_free_space=None,
                observed_storage_acceptance=None, storage_io=False)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
