"""Inspect the four Calibrator commands in the installed 26D5036l frameworks.

Only local instructions and synthetic objects in Unicorn. No display API is
invoked. All storage, properties, memory copies and I/O are model boundaries.
"""
import json
import struct

import unicorn as uc
import unicorn.arm64_const as arm

from factory_bcal import local_record
from j604_bcal_gate import image
from j604_preset_restore import CA, FB, LIB, SKY, Images, info
from pza_led_gain import paths22
from pza_led_route import destination, links

CF = LIB + '/Frameworks/CoreFoundation.framework/Versions/A/CoreFoundation'
IO = LIB + '/Frameworks/IOKit.framework/Versions/A/IOKit'
OB, BUF, SP, TMP = 0x100000, 0x104000, 0x130000, 0x124000
B = 0x1B6CC0000
LUMA, SAVE, READ, MODE = 0x1000006, 0x1010003, 0x1020002, 0x1020003


class Fragment:
    """Explicitly bounded instruction segments. No guest pointer is a host pointer."""
    def __init__(self, v, *pages):
        self.u = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        self.u.ctl_set_cpu_model(arm.UC_CPU_ARM64_MAX)
        self.u.mem_map(OB, 0x40000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        self.u.reg_write(arm.UC_ARM64_REG_SP, SP)
        for page in {p & ~4095 for p in pages}:
            self.u.mem_map(page, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            self.u.mem_write(page, v.read(page, 4096))

    def run(self, start, stop, **values):
        for reg, value in values.items():
            self.u.reg_write(getattr(arm, 'UC_ARM64_REG_'+reg.upper()), value)
        self.u.emu_start(start, stop, count=180)
        assert self.u.reg_read(arm.UC_ARM64_REG_PC) == stop

    def x(self, i):
        return self.u.reg_read(arm.UC_ARM64_REG_X0+i)

    def put(self, addr, val, fmt='Q'):
        self.u.mem_write(addr, struct.pack('<'+fmt, val))

    def get(self, addr, fmt='Q'):
        return struct.unpack('<'+fmt, self.u.mem_read(addr, struct.calcsize('<'+fmt)))[0]


def verify(v):
    v.label(SKY, 0x182AD71BC, 'set_toolbox_command')
    v.label(CA, 0x18E3B8CD4, 'IOMFBDisplay27calibration_toolbox_command')
    sel = 'calibrationToolboxCommand:input_buffer:output_buffer:'
    assert v.read(v.ptr(0x1E22AF050), len(sel)+1) == sel.encode()+b'\0'
    assert '-[CAWindowServerDisplay '+sel+']:\n0x18E3109E0 ' in info('-disassemble', CA)
    for t in (0x1E2D4B5F8, 0x1E2D5DFD8):
        v.table(t, {0x8A0: 0x18E3B8CD4})
    assert v.stub(0x190115C30) == B+0xBEE0
    v.label(FB, v.stub(0x190115BE0), 'GetSizeOfCalibrationToolboxCommand')
    v.check({
        0x182AD71E0: 'mov x21, x1', 0x182AD71E8: 'adrp x0, #0x1e22af000',
        0x182AD71EC: 'add x0, x0, #0x40', 0x182AD7204: 'tbz w0, #0, #0x182ad7244',
        0x182AD720C: 'mov w2, w21', 0x182AD7240: 'b #0x18806aa50',
        0x18E3109E4: 'cbz x8, #0x18e310a20', 0x18E310A00: 'mov x17, #0x8a0',
        0x18E310A0C: 'mov x1, x2', 0x18E310A1C: 'braa x5, x16',
        0x18E3B8CFC: 'mov x19, x1', 0x18E3B8D48: 'mov x0, x19',
        0x18E3B8D4C: 'bl #0x190115be0', 0x18E3B8D50: 'cbz w0, #0x18e3b8db8',
        0x18E3B8E68: 'ldr x0, [x20, #0x64f8]', 0x18E3B8E70: 'mov x1, x19',
        0x18E3B8E80: 'bl #0x190115c30', 0x18E3B8E84: 'cbz w0, #0x18e3b8efc',
        0x18E3B8EF4: 'mov w0, #0', 0x18E3B8EFC: 'mov w0, #1',
    })
    for off, name in [(0xBEE0, '_IOMobileFramebufferCalibrationToolboxCommand'),
                      (0xCEE0, 'GetSizeOfCalibrationToolboxCommand'),
                      (0xAC18, '_IOMobileFramebufferIsMainDisplay'),
                      (0xCB9C, '_UserCalibration_SetCalibrationData'),
                      (0xCD68, '_UserCalibration_WriteEAN'),
                      (0x3054, '_IOMobileFramebufferSetBlock'),
                      (0x3070, '_IOMobileFramebufferGetBlock'),
                      (0x34B0, '_IOMobileFramebufferSetParameter')]:
        v.label(FB, B+off, name)
    for off, name in [(0xCC8, '_kCFBooleanTrue'), (0xCC0, '_kCFBooleanFalse')]:
        v.label(CF, v.ptr(0x1E01D7000+off), name)
    for address, name in [(0x1E647F088, b'IOMFBIsHiloDevice'), (0x1E647E948, b'NormalModeEnable')]:
        assert v.read(v.ptr(address+16), len(name)+1) == name+b'\0'
    v.label(IO, v.stub(0x1B811DF70), '_IORegistryEntrySetCFProperty')
    v.check({B+p: op for p, op in {
        0x3058: 'ldr x6, [x0, #0xf58]', 0x3074: 'ldr x6, [x0, #0xf60]',
        0x34B4: 'ldr x4, [x0, #0xf70]', 0xBF24: 'mov x24, x3', 0xBF28: 'mov x23, x2',
        0xBF2C: 'mov x26, x1', 0xBF30: 'mov x20, x0', 0xBF38: 'bl #0x1b6ccac18',
        0xBF3C: 'cbz w0, #0x1b6ccbf68', 0xBF6C: 'cbz w8, #0x1b6ccc068',
        0xBF88: 'adrp x2, #0x1e647f000', 0xBF8C: 'add x2, x2, #0x88',
        0xBFB4: 'cbz w28, #0x1b6ccbff0', 0xC7CC: 'bl #0x1b6cccb9c',
        0xC7DC: 'bl #0x1b6cccd68', 0xC044: 'ldr x8, [x20, #0xf70]',
        0xC05C: 'blraaz x8', 0xC278: 'ldr x8, [x20, #0xf60]', 0xC298: 'blraaz x8',
        0xC650: 'ldr x2, [x8]', 0xC658: 'adrp x1, #0x1e647e000',
        0xC65C: 'add x1, x1, #0x948', 0xC660: 'b #0x1b6ccc868', 0xC868: 'bl #0x1b811df70',
        0xC5DC: 'ldr x8, [x20, #0xf58]', 0xC5FC: 'blraaz x8',
    }.items()})
    assert local_record(extra_flags=('IOMFBIsHiloDevice',))[1]['IOMFBIsHiloDevice'] is False


def enter(v, cmd, stop, *, value=1, callback=True):
    m = Fragment(v, B+0xB000, B+0xC000, B+0xD000, 0x1E01D7000, 0x1B6CD7000)
    m.run(B+0xCEF4, B+0xD044, x0=cmd, x1=TMP)
    assert m.x(0) == 0 and m.get(TMP) == (4 if cmd == READ else 0)
    for offset in (0xF58, 0xF60, 0xF70):
        m.put(OB+offset, int(callback))  # presence flag only, never called
    m.put(BUF, value)
    # At the non-HiLo split. Keep the known branch inputs for this display.
    n = {SAVE: 0x1BA84, READ: 0, LUMA: 11200, MODE: 1}[cmd]
    m.run(B+0xBFF0, B+stop, x19=0xE00002C2, x20=OB, x21=TMP if cmd == READ else 0,
          x22=4 if cmd == READ else 0, x23=BUF if n else 0, x24=n, x26=cmd)
    return m


def save(v, parse=0, storage=0, callback=0):
    m = enter(v, SAVE, 0xC7CC, callback=callback is not None)
    assert (m.x(0), m.x(1), m.x(2), m.x(3)) == (OB, BUF, 0x1BA84, 1)
    stages = ['user_records']
    if parse:
        m.run(B+0xC7D0, B+0xBF48, x0=parse)
        assert m.x(0) == parse
    else:
        m.run(B+0xC7D0, B+0xC7DC, x0=0)
        assert (m.x(0), m.x(1)) == (BUF, 0x1BA84)
        stages.append('storage')
        if storage or callback is None:
            m.run(B+0xC7E0, B+0xBF48, x0=storage)
            assert m.x(0) == storage
        else:
            m.run(B+0xC7E0, B+0xC05C, x0=0)
            assert (m.x(0), m.x(1), m.x(2), m.get(m.x(3))) == (OB, 21, 1, 2)
            stages.append('parameter_21_request_2')
            m.run(B+0xC060, B+0xBF48, x0=callback)
            assert m.x(0) == 0
    return {'stages': stages, 'framework_return': m.x(0)}


def commands(v):
    for on in (0, 1):
        m = enter(v, MODE, 0xC650, value=on)
        assert m.x(8) == int.from_bytes(v.read(0x1E01D7CC8 if on else 0x1E01D7CC0, 8), 'little')
    m = enter(v, READ, 0xC298)
    assert (m.x(0), m.x(1), m.x(3)) == (OB, 97, 4)
    m = enter(v, LUMA, 0xC59C)
    assert (m.x(0), m.x(1)) == (0x4000, 0x4000)
    m.run(B+0xC5A0, B+0xC5AC, x0=TMP)
    assert (m.x(0), m.x(1), m.x(2)) == (TMP, BUF, 11200)
    m.run(B+0xC5B0, B+0xC5FC)
    assert (m.x(0), m.x(1), m.x(3)) == (OB, 22, 40)
    assert (m.get(m.x(2)+8), m.get(m.x(2)+16), m.get(m.x(2)+24)) == (1, TMP, 0x4000)
    cases = {'ok': save(v), 'record_error': save(v, parse=1), 'storage_error': save(v, storage=1),
             'callback_missing': save(v, callback=None), 'callback_error': save(v, callback=1)}
    assert cases['callback_error'] == cases['ok']
    assert len(cases['callback_missing']['stages']) == 2
    d = image()
    links(d)
    return dict(commit=cases, mode='NormalModeEnable', read_block=97, luma_map_block=22,
                pcc_modes_1_and_2=paths22(d), pcc_mode_3=[destination(d, k) for k in (0, 1)],
                real_framework_calls=0)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    views = Images()
    verify(views)
    print(json.dumps(commands(views)))
