"""AFTG in the standard J604 display branch, using finite synthetic readings.

Simulate SkyLight scale arithmetic, calibrator clipping and the installed
four-word AFTG writer. Carry the result into the private UCAL v5 model only.
No calibration process, physical reading, storage service or panel I/O.
"""
import json
import struct
import sys

import unicorn as uc
import unicorn.arm64_const as reg

from j604_calibrator_toolbox import Fragment, OB
from j604_ean_date import BASE, application_images
from j604_preset_restore import PD, SKY
from j604_ucal_cycle import State, Apply, Reload
from j604_ucal_panel import Lab, expected_blocks
from j604_ucal_restore import checks
from j604_ucal_v5 import OBJ, DATA, HEAD, entries, verify_app


def f32(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]


def bits(x, kind='f'):
    return int.from_bytes(struct.pack('<'+kind, x), 'little')


def application():
    for arch, code, names in application_images():
        base = 0x6D00C if arch == 'arm64e' else 0x6C0F4
        p, = [i for i, op in code.items() if op == f'bl {BASE+base+0x95C:#x}']
        assert names[p] == 'Calibrator autoFineTuneInternalInside:::'
        parts = {0x1D4: 'mov w24, #0x1', 0x1D0: 'movk w24, #0x101, lsl #16',
                 0x150: 'mov w8, #-0x3d380000', 0x148: 'fcmp s9, s0',
                 0x118: 'bl _SLSDisplayCopyCalibrationInfo', 0xD4: '@"UserAdjustment"',
                 0xBC: '@"LuminanceLimits"', 0xA4: '@"MinScaleFactor"', 0x80: '@"MaxScaleFactor"',
                 0x90: 'fcvt s10, d0', 0x64: 'fcvt s9, d0',
                 0x58: 'fcmp s8, s9', 0x50: 'fcmp s8, s10',
                 0x28: 'fcmp s8, s9', 0x24: 'fcsel s8, s9, s10, gt',
                 0x20: 'add w2, w24, #0x20, lsl #12', 0x18: 'mov.16b v0, v8',
                 0x14: '$setCommand:float:', 0x10: 'tbz w0, #0x0,', 4: 'mov.16b v0, v8'}
        for off, op in parts.items():
            assert op in code[p-off], (arch, off, code[p-off])
        assert code[base+0xA34] == code[base+0xA5C] == 'str s8, [x10, #0xc]'
        cmd = min(i for i, name in names.items() if name == 'Calibrator setCommand:float:')
        assert code[cmd+0x20] == 'str s0, [sp, #0xc]' and '$noDisplay' in code[cmd+0x30]
        assert code[cmd+0x6C] == 'mov w3, #0x4'
        helper = int(code[cmd+0x70].split()[1], 16)-BASE
        assert code[helper+0x48] == 'bl _CFDataCreateWithBytesNoCopy'
        assert code[helper+0x60] == 'bl _SLSDisplayCalibrationToolboxCommand'


def limits(v):
    def dictionary(p):
        n, = struct.unpack('<Q', v.read(p+16, 8))
        assert n in (1, 2)
        keys, values = v.ptr(p+24), v.ptr(p+32)
        return {v.read(v.ptr(v.ptr(keys+8*i)+16), 32).split(b'\0')[0].decode(): v.ptr(values+8*i)
                for i in range(n)}

    for addr, name in [(0x182B0C9E4, 'mig_display_calibration_begin'),
                       (0x182B090C8, 'mig_display_copy_calibration_info'),
                       (0x1828D6918, 'SLSDisplayGetCalibrationInfoWithLuminanceScale'),
                       (0x182B0D954, 'mig_display_calibration_toolbox_command')]:
        v.label(SKY, addr, name)
    for off, name in [(0x410, 'FeatureO20UserAdjustmentGlobal'), (0x418, 'FeatureO23UserAdjustmentPerPreset'),
                      (0x420, 'FeatureO6Preset')]:
        v.label(PD, v.ptr(0x1E0221000+off), name)
    v.check({
        0x182B0CEC8: 'ldr s0, [x19, #0xf60]', 0x182B0CEDC: 'str w8, [x19, #0xf60]',
        0x182B09170: 'bl #0x182bd44c8', 0x182BD44CC: 'ldr x0, [x0, #0x420]',
        0x182B09178: 'ldr s0, [x22, #0xf60]', 0x182B0917C: 'bl #0x1828d6918',
        0x1828D6944: 'add x8, x8, #0x360', 0x1828D6950: 'add x8, x8, #0x380',
        0x1828D695C: 'add x8, x8, #0x3a0', 0x1828D6984: 'add x8, x8, #0xf20',
        0x182B0DDF4: 'mov w8, #-0x1030001', 0x182B0DE14: 'cmp x0, #4',
        0x182B0DE2C: 'ldr s8, [sp, #0x3c]', 0x182B0DE68: 'bl #0x182bdaa60',
        0x182B0DE78: 'bl #0x182bdb638', 0x182BDAA64: 'ldr x0, [x0, #0x410]',
        0x182BDB63C: 'ldr x0, [x0, #0x418]', 0x182B0DE80: 'adrp x0, #0x1e22cd000',
        0x182B0DE84: 'add x0, x0, #0xb98', 0x182B0DE8C: 'add x2, x2, #0x360',
        0x182B0DE98: 'add x2, x2, #0x380', 0x182B0DEA8: 'add x2, x2, #0xf20',
        0x182B0DEBC: 'add x2, x2, #0x3a0', 0x182B0DEE0: 'str s8, [x22, #0xf60]',
    })
    for p, key in [(0x1E22A3360, 'UserAdjustment'), (0x1E22A3380, 'LuminanceLimits'),
                   (0x1E22A33A0, 'MaxScaleFactor'), (0x1E22A7F20, 'MinScaleFactor')]:
        assert v.read(v.ptr(p+16), len(key)+1) == key.encode()+b'\0'
    tree = dictionary(0x1E22CDB98)
    branch = dictionary(dictionary(tree['UserAdjustment'])['LuminanceLimits'])
    lo, hi = (struct.unpack('<d', v.read(branch[k+'ScaleFactor']+8, 8))[0] for k in ('Min', 'Max'))
    assert (hi, lo) == struct.unpack('<2d', v.read(0x182C94758, 16)) == (1.08, 0.92)
    return f32(lo), f32(hi)


class Scale:
    def __init__(self, lab):
        self.lo, self.hi = limits(lab.v)
        self.m = Fragment(lab.v, 0x182B0C000, 0x1828D6000, 0x182C94000, 0x182B0D000)
        self.ref = lab.cases
        app = verify_app()
        u = self.ref.u
        u.mem_map(0x44000, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        u.mem_write(0x44000, app[0x44000:0x45000])
        for seed in (0.95, 1.0, 1.05):
            self.m.put(OB+0xF60, seed, 'f')
            self.m.run(0x182B0CEC8, 0x182B0CEE8 if seed == 1 else 0x182B0CEE0, x19=OB)
            assert self.m.get(OB+0xF60, 'f') == 1

    def bounds(self, scale):
        m = self.m
        m.run(0x1828D696C, 0x1828D697C, s0=bits(scale))
        hi = m.u.reg_read(reg.UC_ARM64_REG_D0)
        m.run(0x1828D6990, 0x1828D699C)
        lo = m.u.reg_read(reg.UC_ARM64_REG_D0)
        assert hi == bits(1.08/f32(scale), 'd') and lo == bits(0.92/f32(scale), 'd')
        return lo, hi

    def allowed(self, gain):
        m = self.m
        ok = self.lo <= f32(gain) <= self.hi
        m.put(OB+0xF60, -1.0, 'f')
        m.run(0x182B0DED0, 0x182B0DEE4 if ok else 0x182B0E324, x22=OB,
              s8=bits(gain), s9=bits(self.lo), s10=bits(self.hi))
        assert m.get(OB+0xF60, 'f') == (f32(gain) if ok else -1)
        return ok

    def encode(self, candidate):
        ref, u = self.ref, self.ref.u

        def run(a, b):
            u.emu_start(a, b, count=50)
            assert u.reg_read(reg.UC_ARM64_REG_PC) == b

        # A separate 36-byte header and exactly one 16-byte AFTG for this
        # encoding step. No other record is needed to test the float writer.
        u.mem_write(OBJ, bytes(0x100))
        u.mem_write(OBJ, struct.pack('<4Q', DATA, HEAD+16, HEAD+16, 0))
        u.mem_write(DATA, bytes(HEAD+16)+b'end')
        ref.call(0xF8)
        lo, hi = self.bounds(1)
        u.reg_write(reg.UC_ARM64_REG_X19, OBJ+0x400)
        u.reg_write(reg.UC_ARM64_REG_X23, OBJ+0x600)
        u.mem_write(OBJ+0x600+0xE0, struct.pack('<Q', OBJ))
        u.reg_write(reg.UC_ARM64_REG_S8, bits(candidate))
        u.reg_write(reg.UC_ARM64_REG_D0, lo)
        run(0x44564, 0x44568)
        u.reg_write(reg.UC_ARM64_REG_D0, hi)
        run(0x44590, 0x44594)
        run(0x44420, 0x44428)
        adjust = not self.lo <= f32(candidate) <= self.hi
        run(0x4459C, 0x445C4 if adjust else 0x445D4)
        if adjust:
            u.reg_write(reg.UC_ARM64_REG_W0, 0)  # no diagnostics in this model
            run(0x445C8, 0x445D4)
        run(0x445D4, 0x445E0)
        assert u.reg_read(reg.UC_ARM64_REG_W2) == 0x1030001
        value = max(self.lo, min(self.hi, f32(candidate)))
        assert u.reg_read(reg.UC_ARM64_REG_S0) == bits(value) and self.allowed(value)
        # Assume the display supports user adjustments and the command succeeds.
        u.reg_write(reg.UC_ARM64_REG_W0, 1)
        run(0x445E4, 0x445F4)
        assert u.reg_read(reg.UC_ARM64_REG_X0) == OBJ
        assert u.reg_read(reg.UC_ARM64_REG_S0) == bits(value)
        ref.call(0x95C)
        part = bytes(u.mem_read(DATA+HEAD, 16))
        assert part == ref.ordinary[-1][:12]+struct.pack('<f', value)
        assert u.mem_read(DATA+HEAD+16, 3) == b'end'
        return part



def sample(ref, part):
    saved = ref.ordinary[-1]
    try:
        ref.ordinary[-1] = part
        raw = ref.case('B')
    finally:
        ref.ordinary[-1] = saved
    tail = entries(raw)[-2:]
    assert tail[0][0] == b'AFTG' and tail[0][2] == part
    assert tail[1][0] == b'BCAL' and tail[1][2] == ref.pair['B'][12:]
    return raw


def replay(lab, control, part, when):
    raw = sample(lab.cases, part)
    value, = struct.unpack('<f', part[-4:])
    st = State(lab, control, 'A')
    t, g = st.panel, st.gain
    apply = Apply(st, raw)
    apply.play()
    assert st.record == raw and t.active() and t.valid and t.output == 'B' and g.read() == value
    st.user = g.s.restore()
    assert st.user and g.read() == value
    assert st.query() == ('direct', []) and len(t.receipts) == 1
    r = Reload(st, when)
    r.run()
    assert r.verified() == expected_blocks('B', False, True)
    assert [label for label, *_ in t.receipts] == ['B', 'A', 'B']
    assert t.valid and t.output == 'B' and t.active() and g.read() == value
    assert st.query() == ('direct', []) and len(t.receipts) == 3
    t.turn_off()
    st.on()
    assert [tr[0] for tr in st.traces] == ['B']*3 and st.traces[0] == st.traces[1] == st.traces[2]
    assert t.valid and st.query() == ('direct', []) and len(t.receipts) == 3
    return st


def audit():
    application()
    lab = Lab()
    control, model = checks(lab.d), Scale(lab)
    for scale in (0.95, 1, 1.05):
        model.bounds(scale)
    for val in (0, 0.75, 1.25):
        assert not model.allowed(val)
    trials = [0, 0.75, 0.92, 0.98, 1, 1.04, 1.08, 1.25]
    parts = [model.encode(x) for x in trials]
    distinct = list(dict.fromkeys(parts))
    assert len(distinct) == 5
    rows = [round(struct.unpack('<f', p[-4:])[0], 2) for p in parts]
    assert rows == [0.92]*3+[0.98, 1.0, 1.04, 1.08, 1.08]
    runs = 0
    for part in distinct:
        for when in ('before_factory', 'after_factory'):
            st = replay(lab, control, part, when)
            runs += 1
    assert runs == 10
    return dict(input_candidates=trials, encoded_at_unit_scale=rows, distinct=len(distinct),
                normal_sessions=runs, gain_queries=3*runs, repeated_47_in_queries=0,
                stages=['save', 'reload', 'next_power_on'], valid_packed=['B']*3,
                assumption='supported display, finite inputs, successful gain command and retained gain',
                live_gain=None, physical_dimming=None)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
