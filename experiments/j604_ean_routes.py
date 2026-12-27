"""Which built-in Calibrator stages can persist a J604 user record?

Enumerate direct call sites in the two installed slices and the display
framework. Stop the offline dispatch test before processing any input. No
storage calls, file creation, calibration API or display operations.
"""
from collections import Counter
import json
import re

from j604_calibration_blocks import functions
from j604_calibrator_toolbox import B, BUF, OB, SAVE, Fragment, Images
from j604_ean_date import application_images
from j604_ean_producer import SIZE

TYPES = {0x1010001: 'UPCL', 0x1010002: 'PRC', SAVE: 'COMMIT',
         0x1010008: 'UFTG', 0x1040003: 'UBCL'}
J604 = {'primaryCalibrationInternal:': ('UPCL', 2),
        'autoFineTuneInternalInside:::': ('UPCL', 1),
        'gammaCalibrationTwo': ('PRC', 2), 'gammaCalibrationAPT::': ('PRC', 1),
        'commitInternal': ('COMMIT', 1)}
K11P = {'wprecalK11p:iteration:': ('UBCL', 2), 'luminanceK11p:': ('UFTG', 2),
        'primaryK11p:': ('UPCL', 2), 'commitK11p': ('COMMIT', 1)}


def app(code, owners):
    calls = Counter()
    stages = set()
    for p, op in code.items():
        if owners[p] == 'Calibrator calibrateInternal' and '_objc_msgSend$' in op:
            stages.add(op.split('$')[-1].strip('"'))
        if '$setCommand:fileName:' not in op:
            continue
        low = re.fullmatch(r'mov w2, #(0x[0-9a-f]+)', code[p-8])
        hi = re.fullmatch(r'movk w2, #(0x[0-9a-f]+), lsl #16', code[p-4])
        assert low and hi
        command = int(hi[1], 16) << 16 | int(low[1], 16)
        calls[owners[p], TYPES[command]] += 1
    assert calls == {('Calibrator '+owner, name): n for owner, (name, n) in (J604 | K11P).items()}
    assert J604.keys() <= stages and not (K11P.keys() & stages)
    entry = min(p for p, name in owners.items() if name == 'Calibrator setCommand:fileName:')
    for delta, name in [(0xD0, 'PRC'), (0xDC, 'UFTG'), (0xE8, 'UBCL'),
                        (0xF4, 'UPCL'), (0x108, 'COMMIT')]:
        assert '@"'+name+'"' in code[entry+delta]
    return {name: sum(n for (owner, key), n in calls.items() if key == name
                      and owner.removeprefix('Calibrator ') in J604) for name in TYPES.values()}


def framework(v):
    f, labels = functions()
    tool = '_IOMobileFramebufferCalibrationToolboxCommand'
    targets = []
    for owner, ops in f.items():
        for i, op in enumerate(ops):
            if '_UserCalibration_' in op:
                assert owner == tool
                targets.append((labels[owner]+4*i-B, op))
    assert targets == [(0xC034, 'bl _UserCalibration_EraseEAN'),
                       (0xC0C4, 'bl _UserCalibration_ReadEAN'),
                       (0xC24C, 'bl _UserCalibration_ReadEAN'),
                       (0xC430, 'b _UserCalibration_SetCalibrationData'),
                       (0xC674, 'bl _UserCalibration_SetCalibrationData'),
                       (0xC7CC, 'bl _UserCalibration_SetCalibrationData'),
                       (0xC7DC, 'bl _UserCalibration_WriteEAN')]
    v.check({B+p: s for p, s in {
        0xC430: 'b #0x1b6cccb9c', 0xC674: 'bl #0x1b6cccb9c',
        0xC7CC: 'bl #0x1b6cccb9c', 0xC7D0: 'cbnz w0, #0x1b6ccbf40',
        0xC7D4: 'mov x0, x23', 0xC7D8: 'mov x1, x24', 0xC7DC: 'bl #0x1b6cccd68',
        0xC7E0: 'cbnz w0, #0x1b6ccbf40',
    }.items()})
    epilogue = v.instructions(B+0xC404, B+0xC430)
    assert all(op.split()[0] in ('ldp', 'add', 'autibsp', 'eor', 'tbz', 'brk')
               for op in epilogue.values())
    assert epilogue[B+0xC428].endswith('#0x1b6ccc430')
    routes = {}
    stages = {label for label, _ in J604.values()}
    for cmd in (k for k, label in TYPES.items() if label in stages):
        sim = Fragment(v, B+0xB000, B+0xC000)
        # A placeholder pointer and the app capacity. No data is submitted.
        sim.run(B+0xBFF0, B+(0xC7CC if cmd == SAVE else 0xC404),
                x26=cmd, x19=0xE00002C2, x20=OB, x23=BUF, x24=SIZE)
        assert [sim.x(i) for i in range(4)] == [OB, BUF, SIZE, 1]
        routes[TYPES[cmd]] = 'apply_then_save_on_success' if cmd == SAVE else 'apply_only'
    return dict(j604=routes, direct_EAN_write_sites=1, direct_EAN_read_sites=2,
                apply_sites=3, device_calls=0)


def audit():
    slices = {a: app(c, o) for a, c, o in application_images()}
    return dict(j604_direct_sites=slices, framework=framework(Images()))


if __name__ == '__main__':
    print(json.dumps(audit(), indent=2))
