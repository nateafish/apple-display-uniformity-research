"""Pro Display Calibrator on 26D5036l. Inspect both installed slices, never launch it.

Local method offsets below are the arm64e reference offsets. Check the
corresponding arm64e.x1 instructions independently, including branch targets.
Only ordinary paths returning from external calls are considered.
"""
import json
import re
import subprocess

from bcal_boot_order_static import mandatory, reachable
from j604_calibrator_records import APP, PROGRAM, read


def graph(ops):
    out = {}
    for pc, op in ops.items():
        kind = op.split()[0]
        if kind in ('cbz', 'cbnz', 'tbz', 'tbnz', 'b') or kind.startswith('b.'):
            target = int(op.split()[-1], 16)
            edges = {target} if kind == 'b' else {pc+4, target}
        elif kind.startswith(('ret', 'brk')):
            edges = set()
        else:
            assert not kind.startswith(('br', 'udf')), (hex(pc), op)
            edges = {pc+4}
        out[pc] = {q for q in edges if q in ops}
    return out


def fixed(edges, selections):
    result = edges.copy()
    for p, target in selections.items():
        assert target in edges[p], (hex(p), hex(target))
        result[p] = {target}
    return result


def inspect(arch, assembly):
    code, owner = {}, {}
    name = None
    for line in assembly.splitlines():
        if line.startswith(('-[', '+[')) and line.endswith(']:'):
            name = line[2:-2]
        if re.match(r'^0x[0-9A-F]+ +[^ ]', line):
            addr, op = line.split(maxsplit=1)
            pc = int(addr, 16) - 0x100000000
            if '_objc_msgSend$' in op:
                op = op.replace('"', '')
            code[pc] = ' '.join(op.split())
            owner[pc] = name
    x1 = arch == 'arm64e.x1'
    lib = 0xF18 if x1 else 0

    def part(method, start, end, delta):
        d = delta if x1 else 0
        def normalize(op):
            if op.startswith(('b ', 'b.', 'tb', 'cb')):
                return re.sub(r'0x1000[0-9a-f]{5}$',
                              lambda m: hex(int(m[0], 16)-0x100000000+d), op)
            return op
        assert {owner[p-d] for p in range(start, end+4, 4)} == {method}
        return {p: normalize(code[p-d]) for p in range(start, end+4, 4)}

    def expect(ops, items):
        for p, match in items.items():
            assert ops[p] == match, (arch, hex(p), ops[p], match)

    def msg(sel):
        return 'bl _objc_msgSend$'+sel

    commit = part('Calibrator commitInternal', 0x35BD0, 0x35C00, 0x6CC)
    expect(commit, {0x35BD4: 'mov w9, #0x1d', 0x35BDC: 'b.ne 0x35c08',
                    0x35BE4: 'cbz w0, 0x35c78', 0x35BF4: 'mov w2, #0x3',
                    0x35BF8: 'movk w2, #0x101, lsl #16', 0x35BFC: msg('setCommand:fileName:'),
                    0x35C00: 'mov x20, x0'})
    setup = part('Calibrator setupCalibrationState:', 0x3734C, 0x37398, 0x768)
    expect(setup, {0x3734C: msg('noDisplay'), 0x3735C: 'cbz w22, 0x37394',
                   0x37398: msg('calibrationBegin')})
    begin = part('Calibrator calibrationBegin', 0x36DC8, 0x36DD8, 0x744)
    finish = part('Calibrator calibrationEnd', 0x36E1C, 0x36FB0, 0x750)
    command = part('Calibrator setCommand:uint8_t:', 0x35140, 0x3516C, 0x6C0)
    # The same application byte at all three sites, distinct from DCP state.
    for ops, p in [(begin, 0x36DC8), (finish, 0x36E48), (command, 0x35140)]:
        assert ops[p].startswith('adrp x8, ') and ops[p].endswith('; 0x100128000')
        assert ops[p+4] == 'add x8, x8, #0x1c8'
    expect(begin, {0x36DD0: 'mov w9, #0x1', 0x36DD4: 'swpalb w9, w8, [x8]',
                   0x36DD8: msg('displayID')})
    assert code[0x366A0 if x1 else 0x36DF0] == f'b {0x10006e64c-lib:#x}'
    assert code[0x6E65C-lib] == 'bl _SLSDisplayCalibrationBegin'
    # The two sends have different ObjC signatures and share one write
    # helper. It sleeps after each call. There is no BLM test in that wait.
    save = part('Calibrator setCommand:fileName:', 0x352E0, 0x35498, 0x6CC)
    assert save[0x353CC].endswith('; @"COMMIT"')
    expect(save, {0x352E0: 'mov x20, x2', 0x353D0: 'mov w10, #0x3',
                  0x353D4: 'movk w10, #0x101, lsl #16', 0x353D8: 'cmp w20, w10',
                  0x353DC: 'csel x0, x9, x8, eq', 0x35450: msg('noDisplay'),
                  0x35460: 'cbz w24, 0x3546c', 0x3546C: 'ldr x8, [x21, #0xe0]',
                  0x35470: 'ldr x3, [x8]', 0x35474: 'ldr w4, [x8, #0x8]',
                  0x3547C: 'mov x2, x20', 0x35480: msg('setCommand:inBuffer:inBufferSize:'),
                  0x35484: 'mov x20, x0', 0x35498: 'mov x0, x20'})
    payload = part('Calibrator setCommand:inBuffer:inBufferSize:', 0x3522C, 0x35284, 0x6C0)
    assert payload[0x35264].endswith('; 0x100128000')
    expect(payload, {0x3522C: 'mov x19, x4', 0x35230: 'mov x20, x3', 0x35234: 'mov x21, x2',
                     0x35248: msg('noDisplay'), 0x35258: 'cbz w24, 0x35264',
                     0x35268: 'add x8, x8, #0x1c8', 0x3526C: 'ldarb w8, [x8]',
                     0x3527C: 'mov x1, x21', 0x35280: 'mov x2, x20', 0x35284: 'mov x3, x19'})
    assert code[0x34BDC if x1 else 0x352A8] == f'b {0x10006e938-lib:#x}'
    write = {p: code[p-lib].replace(f'{0x10006e9c8-lib:#x}', '0x6e9c8')
             for p in range(0x6E998, 0x6E9D4, 4)}
    expect(write, {0x6E998: 'bl _SLSDisplayCalibrationToolboxCommand', 0x6E99C: 'mov x19, x0',
                   0x6E9C8: 'mov w0, #0x1', 0x6E9CC: 'bl _sleep', 0x6E9D0: 'mov x0, x19'})
    mandatory(graph(write), 0x6E998, 0x6E9D0, 0x6E9C8, 0x6E9CC)
    # The app also uses a bundled text file. Keep its per-test luma map
    # distinct from the user save record and the factory block.
    luma = part('Calibrator setLumaMap:', 0x355AC, 0x35A6C, 0x6CC)
    assert luma[0x355AC].endswith('; @"%u_%@.txt"')
    expect(luma, {0x355E4: msg('pathForResource:ofType:'),
                  0x35638: msg('stringWithContentsOfFile:encoding:error:'),
                  0x35A60: 'mov w2, #0x6', 0x35A64: 'movk w2, #0x100, lsl #16',
                  0x35A68: 'mov w4, #0x2bc0', 0x35A6C: msg('setCommand:inBuffer:inBufferSize:')})
    assert len([p for p, op in code.items() if op == msg('setLumaMap:')]) == 7
    assert code[0x37738-(0x768 if x1 else 0)] == msg('setLumaMap:')
    expect(command, {0x35148: 'ldarb w8, [x8]', 0x3514C: 'tbz w8, #0x0, 0x3516c',
                     0x35164: f'bl {0x10006e938-lib:#x}', 0x3516C: 'mov w0, #0x0'})
    assert code[0x6E998-lib] == 'bl _SLSDisplayCalibrationToolboxCommand'
    expect(finish, {0x36E1C: msg('noDisplay'), 0x36E20: 'cbz w0, 0x36e30',
                    0x36E2C: 'b 0x36fac', 0x36E34: msg('deviceWasRemoved'),
                    0x36E44: 'tbnz w21, #0x0, 0x36fac', 0x36E50: 'ldarb w9, [x8]',
                    0x36E54: 'tbz w9, #0x0, 0x36fac', 0x36E58: 'stlrb wzr, [x8]',
                    0x36E64: f'bl {0x10006e67c-lib:#x}', 0x36E68: 'mov x20, x0',
                    0x36E80: 'mov w1, #0x2', 0x36E84: 'movk w1, #0x102, lsl #16',
                    0x36E88: f'bl {0x10006e694-lib:#x}', 0x36EB0: msg('enablePresetSwitch'),
                    0x36EC0: 'cbz w21, 0x36eec', 0x36EC4: 'ldr w8, [x19, #0x44]',
                    0x36EC8: 'cmn w8, #0x1', 0x36ECC: 'b.eq 0x36eec',
                    0x36EDC: 'bl _SLSDisplaySetActivePresetIndex',
                    0x36FAC: 'mov w20, #0x1', 0x36FB0: 'mov x0, x20'})
    assert code[0x6E688-lib] == 'bl _SLSDisplayCalibrationEnd'
    assert code[0x6E6BC-lib] == 'bl _SLSDisplayCalibrationToolboxCommand'
    live = {0x36E20: 0x36E30, 0x36E44: 0x36E48, 0x36E54: 0x36E58}
    end = graph(finish)
    mandatory(fixed(end, live), 0x36E1C, 0x36FB0, 0x36E58, 0x36E64, 0x36E88)
    for p in live:
        other, = end[p]-{live[p]}
        skipped = fixed(end, {**live, p: other})
        mandatory(skipped, 0x36E1C, 0x36FB0, 0x36FAC)
        assert not reachable(skipped, 0x36E1C, 0x36E64)

    main = part('Calibrator calibrateInternal', 0x37C94, 0x3895C, 0x768)
    expect(main, {0x37C94: msg('validateBacklightFile'), 0x37C98: 'cbz w0, 0x37e9c',
                  0x37DB0: msg('setupCalibrationState:'), 0x37EB8: msg('quickLuminanceCal'),
                  0x37EC8: 'cbz w24, 0x38228', 0x382CC: msg('gammaCalibrationTwo'),
                  0x38448: msg('gammaCalibrationAPT::'), 0x38620: msg('primaryCalibrationInternal:'),
                  0x38708: msg('validationInternal'), 0x3877C: 'b.gt 0x37ed0',
                  0x38780: 'tbnz w22, #0x0, 0x37ed0', 0x38078: msg('autoFineTuneInternalInside:::'),
                  0x3816C: msg('commitInternal'), 0x38170: 'mov x22, x0', 0x38224: 'b 0x38788',
                  0x38784: 'mov w22, #0x0', 0x38798: msg('noDisplay'), 0x3879C: 'cbz w0, 0x387ac',
                  0x387B0: msg('deviceWasRemoved'), 0x387C0: 'tbnz w24, #0x0, 0x3891c',
                  0x387C4: 'cbz w22, 0x38890', 0x387CC: 'mov w2, #0x3',
                  0x387D0: 'movk w2, #0x102, lsl #16', 0x387D4: 'mov w3, #0x1',
                  0x387D8: msg('setCommand:uint8_t:'), 0x387DC: 'mov x22, x0',
                  0x38894: msg('calibrationEnd'), 0x38898: 'mov x23, x0',
                  0x3893C: 'mov x2, x22', 0x38940: msg('numberWithBool:')})
    for p, key in [(0x3818C, 'commitUC'), (0x387F8, 'disable2DU'), (0x38950, 'success')]:
        assert main[p].endswith('; @"'+key+'"')
    edges = graph(main)
    full = fixed(edges, {0x37EC8: 0x38228})
    # Reachability, not a claim that all optional tests run together.
    for section in (0x382CC, 0x38448, 0x38620, 0x38708):
        assert reachable(full, 0x37DB0, section) and reachable(full, section, 0x3816C)
    mandatory(full, 0x37DB0, 0x3816C, 0x37EC8, 0x37ED0)
    present = {0x3879C: 0x387AC, 0x387C0: 0x387C4}
    for success in (True, False):
        route = fixed(edges, {**present, 0x387C4: 0x387C8 if success else 0x38890})
        mandatory(route, 0x3816C, 0x3891C, 0x38170, 0x38224, 0x387C4, 0x38894)
        if success:
            mandatory(route, 0x3816C, 0x38894, 0x387D8, 0x387DC)
        else:
            assert not reachable(route, 0x3816C, 0x387D8)
            mandatory(route, 0x38784, 0x3891C, 0x38894)
    for p in present:
        other, = edges[p]-{present[p]}
        route = fixed(edges, {**present, p: other})
        assert reachable(route, 0x3816C, 0x3891C) and not reachable(route, 0x3816C, 0x38894)
    interrupts = {owner[pc].split()[1] for pc, op in code.items()
                  if op.endswith('_objc_msgSend$interruptCalibrationIfRunning')}
    assert interrupts == {'cleanUpAndQuit', 'workspaceWillPowerOff', 'workspaceWillSleep',
                          'workspaceScreensDidSleep', 'workspaceSessionDidResignActive', 'configChange:flags:'}
    interrupt = part('AppDelegate interruptCalibrationIfRunning', 0x951A8, 0x95240, 0x134C)
    assert interrupt[0x951A8].endswith('; @"J604614"')
    expect(interrupt, {0x951AC: msg('isEqualToString:'), 0x951B0: 'tbnz w0, #0x0, 0x951f0',
                       0x95240: msg('calibrationEnd')})
    assert reachable(graph(interrupt), 0x951F0, 0x95240)
    return dict(slice=arch, save_command='0x1010003', on_success_before_end='0x1020003',
                app_end_on_present_display=['save_success', 'save_failure'],
                skips_system_end=['no_display', 'removed', 'local_session_flag_clear'],
                interrupt_callers=len(interrupts), sleep_request_after_each_send_s=1,
                luma_map_command='0x1000006', luma_map_bytes=0x2BC0, actual_session=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    assert read('/usr/bin/sw_vers', '-buildVersion').strip() == '26D5036l'
    subprocess.run(['/usr/bin/codesign', '--verify', '--strict', '-R=anchor apple', APP], check=True)
    arm, x1 = read('/usr/bin/dyld_info', '-disassemble', PROGRAM).split(' [arm64e.x1]:')
    print(json.dumps([inspect('arm64e', arm), inspect('arm64e.x1', x1)]))
