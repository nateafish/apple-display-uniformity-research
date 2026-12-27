"""Which backlight file does the signed J604 calibration app use?

Read only installed resources, static call sites and the same local
reference used by factory_bcal. No XPC, HID, EAN or display commands.
Report counts, not resource values or panel samples.
"""
import json
import plistlib
import re
import subprocess

import numpy as np

from bcal_camera import mirror, NEAR
from factory_bcal import bcal, geometry, local_record, payload, split_adcl
from j604_bcal_pair import make_pair
from j604_calibrator_records import APP, PROGRAM, read
from j604_ean_date import application_images

MODEL = 'J604614'


def helper():
    bundle, = (APP/'Contents/XPCServices').glob('*.xpc')
    subprocess.run(['/usr/bin/codesign', '--verify', '--strict', '-R=anchor apple', bundle],
                   check=True)
    program, = (bundle/'Contents/MacOS').glob('*')
    for root in (APP, bundle):
        info = plistlib.loads((root/'Contents/Info.plist').read_bytes())
        assert not info.get('CFBundleDocumentTypes')
    a, b = read('/usr/bin/dyld_info', '-disassemble', program).split(' [arm64e.x1]:')
    for listing in (a, b):
        owner, packs, commits = None, [], {}
        for row in listing.splitlines():
            if row and row.endswith(':') and not row[0].isspace():
                owner = row[:-1]
            if not row.startswith('0x') or not owner:
                continue
            op = ' '.join(row.split()[1:])
            if op == 'bl _ProDisplayLibrary_PackBLU':
                packs.append(owner)
            if owner.startswith('_ProDisplay_CommitUserCalibration') and 'Report' in op:
                assert owner not in commits
                commits[owner] = op
        assert packs == ['_J427_PackBLU', '_J427_PackBLUCompact', '_J427_StageAndApplyBLU']
        assert commits == {'_ProDisplay_CommitUserCalibration': 'bl _ProDisplay_SetHIDReport',
                           '_ProDisplay_CommitUserCalibrationStudioDisplay':
                           'bl _IOHIDDeviceSetReportWithCallback',
                           '_ProDisplay_CommitUserCalibrationJ427': 'bl _DisplayHID_SetReport'}
        assert not any(s in listing for s in ('_UserCalibration_WriteEAN', 'AppleNVMeEAN',
                                              '_SLSDisplayCalibrationToolboxCommand'))
    return dict(helper_slices=2, packBLU_callers='J427', direct_commits='HID')


def suffix(arch, listing, d):
    rebases = {int(p, 16): int(q, 16)
               for p, q in re.findall(r'__\w+\s+(0x\w+)\s+rebase\s+(0x\w+)', listing)}
    text = read('/usr/bin/otool', '-arch', arch, '-v', '-s', '__TEXT', '__cstring', PROGRAM)
    names = {int(p, 16): s for p, s in re.findall(r'^([0-9a-fA-F]{16}) +(\S+)$', text, re.M)}
    assert re.search(fr'__objc_dictobj\s+{d:#X}\s+auth-bind\s+.*NSConstantDictionary', listing, re.I)

    def value(base, index):
        return names[rebases[rebases[base+8*index]+16]]

    keys, values = rebases[d+24], rebases[d+32]
    assert values-keys == 5*8
    index, = [i for i in range(5) if value(keys, i) == MODEL]
    return value(values, index)


def selection(arch, code, owners, fixups):
    def start(name):
        return min(p for p, s in owners.items() if s == 'Calibrator '+name)

    check = start('validateBacklightFile')
    caller, = [p for p, s in code.items() if '$validateBacklightFile' in s]
    assert owners[caller] == 'Calibrator calibrateInternal'
    assert code[check+0x60] == 'mov w8, #0x1f4'
    assert '@"%u_%@.txt"' in code[check+0x6C]
    assert [code[check+i] for i in (0x98, 0x9C)] == ['cmp x19, #0x0', 'cset w20, ne']
    methods = [s.split('$')[-1].strip('"') for p, s in code.items()
               if owners[p] == 'Calibrator validateBacklightFile' and '_objc_msgSend$' in s]
    assert methods == ['project', 'objectForKey:', 'stringWithFormat:', 'stringWithFormat:']
    sel = start('setLumaMap:')
    for off, token in {0x84: '$mainBundle', 0xA8: '$project', 0xC0: '$objectForKey:',
                       0xF0: '@"%u_%@.txt"', 0x128: '$pathForResource:ofType:',
                       0x14C: '$fileExistsAtPath:', 0x17C: '$stringWithContentsOfFile:',
                       0x2D0: '$scanHexInt:', 0x5AC: 'mov w4, #0x2bc0',
                       0x5B0: '$setCommand:inBuffer:inBufferSize:'}.items():
        assert token in code[sel+off], (arch, hex(off), code[sel+off])
    assert not any('$openPanel' in op for op in code.values())
    for off, text in {
        0x3C: 'mov x21, x2', 0x90: 'add x0, sp, #0x150', 0x94: 'mov w1, #0x2bc0',
        0x98: 'bl _bzero', 0xE8: 'stp x21, x0, [sp]', 0x20C: 'mov w20, #0x0',
        0x224: 'add x24, sp, #0x150', 0x2D8: 'str w8, [x24, x20, lsl #2]',
        0x2DC: 'add x20, x20, #0x1', 0x2F0: 'add w20, w20, w19',
        0x59C: 'add x3, sp, #0x150',
    }.items():
        assert code[sel+off] == text, (arch, hex(off), code[sel+off])
    assert all('$removeObjectAtIndex:' in code[sel+i] and code[sel+i-4] == 'mov x2, #0x0'
               for i in (0x1B8, 0x1C4, 0x1D0))
    assert '$removeLastObject' in code[sel+0x1D8]
    for pc, offset in [(check+0x2C, 0x48), (sel+0xB4, 0x20)]:
        assert code[pc].startswith('adrp x0,') and code[pc].endswith('0x100114000')
        assert code[pc+4] == f'add x0, x0, #{offset:#x}'
        assert suffix(arch, fixups, 0x100114000+offset) == 'v2b'
    calls = [p for p, s in code.items() if '$setLumaMap:' in s]
    assert len(calls) == 7 and all(code[p-4] == 'mov w2, #0x1f4' for p in calls)
    golden = start('stageAndApplyGoldenBLUData')
    assert '$deviceExternalDisplay' in code[golden+0xAC]
    return dict(direct_luma_sites=len(calls), resource='500_v2b.txt')


def resources():
    paths = sorted((APP/'Contents/Resources').glob('*_v2b.txt'))
    assert {p.stem.split('_')[0] for p in paths} == {'1', '33', '129', '130', '500', '1000'}
    inactive = np.zeros((36, 56), dtype=bool)
    inactive[0, 25:31] = True
    for p in paths:
        lines = p.read_text().split('\n')
        assert not lines[-1]
        cells = np.array([[int(s, 16) for s in row.split(' ')] for row in lines[3:-1]])
        assert cells.shape == inactive.shape and np.array_equal(cells == 0, inactive)
        assert len(np.unique(cells[~inactive])) == 1
        assert not mirror(cells).any()
    parts = split_adcl(payload(local_record()[0]))
    grid, _ = bcal(parts[b'BCAL'][0])
    spatial = geometry(parts, grid)
    assert spatial['psfa_zero_masks_equal_notch'] == [True]*3
    assert spatial['bcal_repeated_vector_exact_notch']
    assert np.all(grid[inactive] != 0)
    a, b = make_pair()
    first, second = [bcal(control[24:])[0] for control in (a, b)]
    assert np.array_equal(grid, first)
    assert (first[:, :, :2] == second[:, :, :2]).all() and not second[:, :, 2:].any()
    pairs = [np.count_nonzero(mirror(t)[NEAR], axis=(0, 1)).tolist() for t in (first, second)]
    assert pairs == [[78, 80, 80, 80, 80, 80], [78, 80, 0, 0, 0, 0]]
    return dict(resource_count=len(paths), cells=2016, zeros=6, nonzero_levels_per_map=1,
                selected_map_mirror_differences=0, near_pairs=80,
                differing_pairs_per_column_before_after=pairs, optical_test=None)


def audit():
    fixups = read('/usr/bin/dyld_info', '-fixups', PROGRAM).split(' [arm64e.x1]:')
    assert len(fixups) == 2
    choices = {a: selection(a, c, o, f)
               for (a, c, o), f in zip(application_images(), fixups, strict=True)}
    return dict(slices=choices, service=helper(), geometry=resources())


if __name__ == '__main__':
    print(json.dumps(audit(), indent=2))
