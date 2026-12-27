"""J604 offline factory BCAL selection. Never start the loader or call a display API.

Only the named arithmetic / parsing fragments run in isolated Unicorn memory.
Registry results, the source loop, and allocation are inputs, not emulated OS calls.
The normal success path stops *before* the callback, whose pointer remains null.
"""
import argparse
import collections
import json
import struct
import subprocess

from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_PROT_READ, UC_PROT_EXEC, UC_PROT_WRITE
from unicorn.arm64_const import (UC_ARM64_REG_PC as PC, UC_ARM64_REG_SP as SP,
                                UC_ARM64_REG_X0 as X0, UC_ARM64_REG_X1 as X1,
                                UC_ARM64_REG_X2 as X2, UC_ARM64_REG_X19 as X19)
from bcal_loader_sources_static import slices, table
from factory_bcal import local_record, payload, split_adcl, bcal
from j604_native_loader import installed, summarize, current_panel
from j604_calibrator_records import PROGRAM


def replay(code, source, record, samples, user, load_all):
    ctx, header, stack, buf = 0x100000, 0x110000, 0x120000, 0x140000
    u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
    rw = UC_PROT_READ | UC_PROT_WRITE
    u.mem_map(0x1000, 0x15000, UC_PROT_READ | UC_PROT_EXEC)
    for start, end in ((0x1b7c, 0x1b94), (0x1db8, 0x1df4), (0xd06c, 0xd440),
                       (0xd444, 0xd480), (0x14c9c, 0x14cf4)):
        u.mem_write(start, code[start:end])
    u.mem_map(0x48000, 0x1000, rw)
    u.mem_map(ctx, 0x50000, rw)
    u.mem_write(0x48050, struct.pack('<I', source))
    u.mem_write(0x48074, bytes([7]))  # launchd_boot, before the UserCal check
    u.mem_write(header, record)
    u.mem_write(ctx + 0x18, struct.pack('<QQ', header + 12, len(record) - 12))

    def run(start, end, limit):
        u.emu_start(start, end, count=limit)
        assert u.reg_read(PC) == end, hex(u.reg_read(PC))

    u.reg_write(X0, user)
    run(0x1b7c, 0x1b94, 10)
    assert u.mem_read(0x48074, 1)[0] == 7 + 8 * user
    u.reg_write(X19, ctx)
    u.reg_write(X0, load_all)
    run(0x1db8, 0x1df4, 20)
    selected = u.mem_read(ctx + 0x1c7b, 1)[0]
    assert selected == (user | load_all)
    u.reg_write(SP, stack)
    u.reg_write(X0, ctx)
    u.reg_write(X1, header)
    if not selected:
        run(0xd06c, 0xd4d0, 10)
        return 'skip'
    run(0xd06c, 0xd440, 20000)
    assert (u.reg_read(X0), u.reg_read(X1)) == (16384, 32768)
    u.reg_write(X0, buf)  # local scratch space in place of an allocator
    run(0xd444, 0xd480, 300000)
    assert (u.reg_read(X0), u.reg_read(X1), u.reg_read(X2)) == (47, stack, 288)
    assert struct.unpack('<IQI', u.mem_read(stack + 0x10c, 16)) == (32768, buf, 2016)
    assert struct.unpack('<QQ', u.mem_read(ctx + 0x18, 16)) == (header + len(record) - 1, 1)
    assert u.mem_read(buf, len(samples)) == samples
    return 'before_callback_47_samples_identical'


def end_calls():
    """Match the app and host restore paths separately, without assuming a DCP reply."""
    assert subprocess.check_output(['sw_vers', '-buildVersion'], text=True).strip() == '26D5036l'
    sky = '/System/Library/PrivateFrameworks/SkyLight.framework/Versions/A/SkyLight'
    checks = {
        PROGRAM: {
            0x100036e64: 'bl 0x10006e67c',
            0x10006e688: 'bl _SLSDisplayCalibrationEnd',
            0x100036eb0: 'bl _objc_msgSend$enablePresetSwitch',
            0x100036ec0: 'cbz w21, 0x100036eec',
            0x100036ec8: 'cmn w8, #0x1',
            0x100036ecc: 'b.eq 0x100036eec',
            0x100036edc: 'bl _SLSDisplaySetActivePresetIndex',
        },
        sky: {
            0x182b0d848: 'bl __ZN2WS8Displays11SLCADisplay15calibration_endEv',
            0x182b0ccd0: 'str x20, [sp, #0x108]',
            0x182b0cd08: 'ldr q0, [sp, #0x100]',
            0x182b0cd0c: 'str q0, [x19, #0xe20]',
            0x182ad6f20: 'cbz w20, 0x182ad6f64',
            0x182ad6f24: 'ldrb w8, [x19, #0xf58]',
            0x182ad6f28: 'tbz w8, #0x0, 0x182ad7114',
            0x182ad6f2c: 'ldr w1, [x19, #0xe28]',
            0x182ad6f34: 'bl __ZN2WS8Displays20ProDisplayController17set_active_presetEm',
            0x182ad6fcc: 'strb wzr, [x19, #0xf58]',
        },
    }
    for path, wanted in checks.items():
        lines = subprocess.check_output(['/usr/bin/dyld_info', '-arch', 'arm64e', '-disassemble', path],
                                        text=True).splitlines()
        found = {}
        for line in lines:
            if line.startswith('0x'):
                pc, *parts = line.split()
                if int(pc, 16) in wanted:
                    found[int(pc, 16)] = ' '.join(parts)
        assert found == wanted, (path, set(wanted.items()) - set(found.items()))


def history(image):
    pred = ('process == "IOMFB_FDR_Loader" OR process == "Pro Display Calibrator" OR '
            'process == "com.apple.xpc.displaycalibratorXPCService" OR (process == "kernel" AND '
            '(eventMessage CONTAINS[c] "UserCal:" OR eventMessage CONTAINS[c] "IOMFBLaunchFDRUserCal" '
            'OR eventMessage CONTAINS[c] "set BCAL data" OR eventMessage CONTAINS[c] "trigger_user_cal_loader"))')
    data = subprocess.check_output(['/usr/bin/log', 'show', '--last', '30d', '--style', 'ndjson',
                                    '--info', '--debug', '--predicate', pred], timeout=360)
    summary = summarize(data, image)
    counts = collections.Counter(calibrator_messages=0)
    for row in summary['loader_processes']:
        counts.update(row['counts'])
    for line in data.splitlines():
        row = json.loads(line)
        if not row.get('bootUUID'):
            continue
        name = row.get('processImagePath', '').split('/')[-1]
        if name == 'kernel':
            msg = row.get('eventMessage', '').lower()
            for marker in ('usercal:', 'usercal: calling get_aft_gain', 'iomfblaunchfdrusercal',
                           'trigger_user_cal_loader', 'set bcal data'):
                counts['kernel ' + marker] += int(marker in msg)
        elif name in ('Pro Display Calibrator', 'com.apple.xpc.displaycalibratorXPCService'):
            counts['calibrator_messages'] += 1
    return dict(boots=summary['distinct_boots'], processes=len(summary['loader_processes']),
                counts=dict(counts), panel_now=current_panel())


def main():
    if not __debug__:
        raise SystemExit('Assertions required')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--history', action='store_true', help='also summarize retained system logs')
    args = parser.parse_args()
    end_calls()
    image = installed()
    code = dict(slices())['arm64e']
    source, mask = table(code)[b'J604'][0]
    assert (source, mask) == (2, 1)
    full = payload(local_record()[0])
    body, = split_adcl(full)[b'BCAL']
    grid, pos = bcal(body)
    assert (len(body), pos, grid.size) == (24424, 231, 12096)
    assert full[24:24+len(body)] == body
    offsets = grid[:, :, 2:]
    print('S3-S6 nonzero / total:', int((offsets != 0).sum()), '/', offsets.size)
    for user in (0, 1):
        for load_all in (0, 1):
            print('UserCal', user, 'LoadAll', load_all,
                  replay(code, source, full[12:24+len(body)], body[pos:-1], user, load_all))
    if args.history:
        print(json.dumps(history(image), indent=2))


if __name__ == '__main__':
    main()
