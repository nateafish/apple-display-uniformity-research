"""J604 EAN status in Pro Display Calibrator. Inspect installed code only.

Use an offline framework fragment with a date sentinel. No Apple app is
started and no storage, display or reset function is invoked. Keep UI date
presence separate from EAN body verification and any actual block result.
"""
import json
import re
import subprocess

from j604_calibration_blocks import functions
from j604_calibrator_records import APP, PROGRAM, read, verify_panel
from j604_calibrator_toolbox import B, BUF, OB, SP, TMP, Images, Fragment

STAMP = 0x1020005
BASE = 0x100000000


def application_images():
    assert read('/usr/bin/sw_vers', '-buildVersion').strip() == '26D5036l'
    subprocess.run(['/usr/bin/codesign', '--verify', '--strict', '-R=anchor apple', APP], check=True)
    verify_panel()
    a, b = read('/usr/bin/dyld_info', '-disassemble', PROGRAM).split(' [arm64e.x1]:')
    for name, text in [('arm64e', a), ('arm64e.x1', b)]:
        code, owners, method = {}, {}, None
        for line in text.splitlines():
            if line.startswith(('-[', '+[')) and line.endswith(']:'):
                method = line[2:-2]
            if re.match(r'^0x[0-9A-F]+ +\S', line):
                addr, op = line.split(maxsplit=1)
                p = int(addr, 16)-BASE
                code[p], owners[p] = ' '.join(op.split()), method
        yield name, code, owners


def application(arch, code, owners):
    x1 = arch.endswith('.x1')
    chooser = [p for p, s in code.items() if '$retrieveSPDoc' in s]
    assert [owners[p] for p in chooser] == ['AppDelegate showChooserInterface:']
    helper, = [p for p, s in code.items() if '$checkCalibratedInfoDict' in s]
    assert owners[helper] == 'AppDelegate retrieveSPDoc'
    assert '$checkCalibratorDisplaySupportsUCAL' in code[helper-8]
    prompt = helper + 0x384
    assert owners[prompt] == 'AppDelegate checkCalibratedInfoDict'
    assert '@"J604614"' in code[prompt] and '$isEqualToString:' in code[prompt+4]
    assert code[prompt+8] == f'cbz w0, {BASE+prompt+0x20:#x}'
    assert code[prompt+28] == f'b {BASE+prompt+0x70:#x}'
    assert '$dictFromEAN' in code[prompt+0x80] and '$setCalibratedInfoDict:' in code[prompt+0x94]

    def method(name):
        return min(p for p, n in owners.items() if n == 'Calibrator '+name)

    date = method('dictFromEAN')
    for off, s in {
        0x38: 'mov w2, #0x5', 0x3C: 'movk w2, #0x102, lsl #16', 0x40: '$getCommand:uint64_t:',
        0x44: f'cbz w0, {BASE+date+0xc0:#x}', 0x48: 'ldr x8, [sp, #0x8]',
        0x4C: f'cbz x8, {BASE+date+0xc0:#x}', 0x58: 'mov w2, #0x1', 0x6C: '@"isValid"',
        0x8C: 'ldr d0, [sp, #0x8]', 0x94: '$dateWithTimeIntervalSince1970:', 0xA4: '@"calDate"',
        0xBC: f'b {BASE+date+0xd4:#x}', 0xC0: f'tbnz w0, #0x0, {BASE+date+0xd4:#x}',
        0xD0: '$setCommand:',
    }.items():
        assert s in code[date+off], (arch, s, code[date+off])
    # The failure cleanup is classified statically, never executed or emulated.
    cleanup = method('setCommand:')
    assert [code[date+i].replace('w2,', 'w8,') for i in [0xC8, 0xCC]] == [
        code[cleanup+i] for i in [0x50, 0x54]] == ['mov w8, #0x6', 'movk w8, #0x101, lsl #16']
    assert code[cleanup+0x5C] == f'b.eq {BASE+cleanup+0x84:#x}'
    assert code[cleanup+(0xA8 if x1 else 0xB4)] == f'b {BASE+(0x6DA20 if x1 else 0x6E938):#x}'
    get = method('getCommand:uint64_t:')
    assert [code[get+i] for i in (0x64, 0x68, 0x6C)] == [
        'mov w1, #0x5', 'movk w1, #0x102, lsl #16', 'mov x2, x19']
    func = 0x6D804 if x1 else 0x6E71C
    assert code[get+(0x84 if x1 else 0x90)] == f'b {BASE+func:#x}'
    for off, op in {0x28: 'bl _SLSDisplayCalibrationToolboxCommand', 0x3C: 'bl _CFDataGetLength',
                    0x40: 'cmp x0, #0x7', 0x44: 'cset w20, hi', 0x58: 'mov w2, #0x8',
                    0x60: 'bl _CFDataGetBytes', 0x74: 'mov x0, x20'}.items():
        assert code[func+off] == op, (arch, op, code[func+off])
    return dict(date_lookup=True, response_bytes=8, uses_nonzero_date=True,
                separate_cleanup_on_failure=True)


def framework(v):
    f, starts = functions()
    tool = '_IOMobileFramebufferCalibrationToolboxCommand'
    calls = [starts[tool]+i*4-B for i, op in enumerate(f[tool]) if op == 'bl _UserCalibration_ReadEAN']
    assert calls == [0xC0C4, 0xC24C]
    assert f[tool][(0xC034-0xBEE0)//4] == 'bl _UserCalibration_EraseEAN'
    assert f[tool][(0xC0C4-0xBEE0)//4] == 'bl _UserCalibration_ReadEAN'
    v.check({B+k: op for k, op in {
        0xBF04: 'add x25, sp, #0x20', 0xBF10: 'str xzr, [x25, #0xd0]',
        0xC024: 'mov w9, #6', 0xC028: 'movk w9, #0x101, lsl #16',
        0xC02C: 'cmp w26, w9', 0xC030: 'b.ne #0x1b6ccc3b0',
        0xC0CC: 'movk w8, #0xe000, lsl #16', 0xC0F0: 'ldur x8, [x8, #0xc]',
        0xC4B8: 'str x8, [x21]', 0xCA68: 'mov w22, #0x414c',
        0xCA6C: 'movk w22, #0x5543, lsl #16', 0xCB50: 'mov x20, x23',
        0xCB6C: 'mov x0, x20', 0xCB90: 'mov w23, #0', 0xCB94: 'b #0x1b6cccb50',
    }.items()})
    assert v.read(0x1B6CE0A9D, 13) == b'AppleNVMeEAN\0'


def date_case(v, reported_size, value):
    # Only a length and date sentinel are used, never a calibration body.
    m = Fragment(v, B+0xB000, B+0xC000, B+0xD000)
    m.run(B+0xCEF4, B+0xD044, x0=STAMP, x1=TMP)
    assert m.x(0) == 0 and m.get(TMP) == 8
    m.run(B+0xBFF0, B+0xC0C4, x19=0xE00002C2, x20=OB, x21=TMP, x22=8, x23=0, x24=0,
          x25=SP+0x20, x26=STAMP, x29=SP+0x160)
    assert (m.x(0), m.x(1)) == (SP+0xF0, SP+0xEC)
    m.put(SP+0x18, reported_size)
    m.run(B+0xCAAC, B+(0xCAD4 if reported_size else 0xCB28), x0=0, x20=0xE00002C2,
          x21=SP+0xEC)
    if reported_size:
        assert m.get(SP+0xEC, 'I') == reported_size//4
        m.put(SP+0xF0, BUF)
        m.put(BUF+12, value)
        result = 0  # simulated successful retrieval
    else:
        result = m.x(23)
        assert result == 0xE00002F0 and not value
    m.run(B+0xC0C8, B+0xC4BC, x0=result, x21=TMP, x25=SP+0x20, x29=SP+0x160)
    assert m.x(19) == 0 and m.get(TMP) == value
    return 'date_present' if m.get(TMP) else 'no_date'


def audit():
    app = {arch: application(arch, code, owners) for arch, code, owners in application_images()}
    v = Images()
    framework(v)
    cases = [date_case(v, 0, 0)]
    for size in (113284, 114688):
        cases += [date_case(v, size, 0), date_case(v, size, 1700000000)]
    assert cases == ['no_date', 'no_date', 'date_present', 'no_date', 'date_present']
    return dict(slices=app, simulated=cases, live_calibration=False, storage_calls=0, block47_result=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
