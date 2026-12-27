"""J604 post-preset AFT gain and the framework's separate EAN read, 26D5036l.

Only offline instruction fragments, standard parser fixture and synthetic
gain responses. No app, display, calibration, storage or firmware service
is invoked. No transport between emulators is presumed.
"""
from itertools import product
import json

import unicorn.arm64_const as reg

from factory_bcal import local_record, payload, split_adcl
from j604_calibrator_toolbox import B, BUF, OB, SP, TMP, Fragment, verify as toolbox
from j604_ean_date import application_images
from j604_ean_producer import SIZE, ROUNDED
from j604_loader_cycle import user_layout
from j604_loader_save import Save
from j604_loader_session import P, SP as DSP, USER, Session, checks, image
from j604_preset_restore import PD, SKY, Images, callback

GAIN = 0x1010005
NO_RECORD = 0xE00002F0


def app_calls(code, owners):
    # The selector accepts this command but the two visible direct
    # message-send sites request different values.
    vt, other = [p for p, s in code.items() if '$getCommand:float:' in s]
    assert [owners[p] for p in (vt, other)] == [
        'Calibrator captureVTInternal', 'Calibrator setupCalibrationStateK11p:']
    assert [code[vt+i] for i in (-8, -4)] == ['mov w2, #0x2', 'movk w2, #0x102, lsl #16']
    assert code[other-12] == 'sub w2, w26, #0x7'
    assert [s for p, s in code.items() if owners[p] == owners[other] and p < other
            and ('w26,' in s or 'x26,' in s)] == [
        'stp x26, x25, [sp, #0x40]', 'mov w26, #0x8', 'movk w26, #0x104, lsl #16',
        'sub w2, w26, #0x7']
    return ['0x1020002', '0x1040001']


def preset(v):
    callback(v)
    toolbox(v)
    v.label(SKY, 0x182AD71BC, 'set_toolbox_command')
    v.label(PD, v.ptr(0x1E0221410), 'FeatureO20UserAdjustmentGlobal')
    v.label(PD, v.ptr(0x1E0221418), 'FeatureO23UserAdjustmentPerPreset')
    v.label(PD, v.stub(0x1880783C0), 'featuresShy')
    v.check({
        0x182B142CC: 'mov x1, x20', 0x182ADB4B0: 'and w1, w8, #1',
        0x182AC9868: 'mov x23, x1', 0x182AC9B5C: 'mov x25, x23',
        0x182AC9BB0: 'mov x23, x25', 0x182ACAA1C: 'cbz w23, #0x182acaba4',
        0x182ACAA28: 'bl #0x182bdaa60', 0x182ACAA2C: 'tbnz w0, #0, #0x182acaa40',
        0x182ACAA38: 'bl #0x182bdb638', 0x182ACAA3C: 'tbz w0, #0, #0x182acaba4',
        0x182BDAA60: 'adrp x0, #0x1e0221000', 0x182BDAA64: 'ldr x0, [x0, #0x410]',
        0x182BDAA68: 'b #0x182bdb644', 0x182BDB638: 'adrp x0, #0x1e0221000',
        0x182BDB63C: 'ldr x0, [x0, #0x418]', 0x182BDB640: 'b #0x182bdb644',
        0x182BDB6A4: 'bl #0x1880783c0', 0x182BDB728: 'ldr w1, [x19]',
        0x182BDB750: 'bl #0x182bd23c8', 0x182ACAA60: 'bl #0x182ad71bc',
        0x182ACAA8C: 'cmp x0, #4', 0x182ACAA90: 'b.ne #0x182acab18',
    })
    # Stop at the call. Under the populated, non-BaseSystem preset
    # conditions there is no ordinary path to it avoiding commitPreset.
    def endpoints(omit):
        return v.returns(0x182AC9838, 0x182ACAF50, avoid=omit,
                         fallthrough=(0x182AC98BC, 0x182ACA4B4),
                         tails=(0x182ACABA0, 0x182ACAA60),
                         noreturn=(0x182ACADF8, 0x182ACAF4C))
    assert endpoints(()) == {0x182ACAA60, 0x182ACABE4}
    assert not endpoints((0x182ACA4BC,)) and not endpoints((0x182ACAA1C,))
    results = []
    for flag, global_adj, per in product((0, 1), repeat=3):
        t = Fragment(v, 0x182ACAA1C)
        t.put(OB+0xD10, BUF)
        t.run(0x182ACAA1C, 0x182ACAA28 if flag else 0x182ACABA4, x23=flag, x19=OB)
        if not flag:
            continue
        t.run(0x182ACAA2C, 0x182ACAA40 if global_adj else 0x182ACAA38, x0=global_adj)
        if not global_adj:
            t.run(0x182ACAA3C, 0x182ACAA40 if per else 0x182ACABA4, x0=per)
            if not per:
                continue
        t.run(0x182ACAA44, 0x182ACAA60, x0=0)
        assert [t.x(i) for i in range(4)] == [OB, GAIN, 0, SP+0x40]
        results.append([flag, global_adj, per])
    assert results == [[1, 0, 1], [1, 1, 0], [1, 1, 1]]
    return results


def firmware():
    d = image()
    assert d.startswith(b'UserCal: calling set_aft_gain\n\0', 0x84626C)
    s = Session(d, checks(d))
    assert s.get(USER+0x1C, 'f') == 0 and s.state_value() == 1
    buf = DSP+0x800

    def get_gain():
        s.put(buf, -1.0, 'f')
        s.go(0x32CAC8, 0x32CB0C, x0=P, x1=buf, sp=DSP)
        assert s.reg(2) == 11109
        s.go(0x32CB10, 0x32CB60)
        return s.get(buf, 'f')

    assert get_gain() == 0
    for value in (0.0, 0.5, 1.0):
        assert s.request(1)
        s.put(buf, value, 'f')
        s.go(0x32CA18, 0x32CA60, x0=P, x1=buf, sp=DSP)
        assert (s.reg(2), s.reg(3)) == (11123, 0x84626C)
        s.go(0x32CA64, 0x32CAAC)
        assert get_gain() == value and s.request(2)
        assert s.state_value() == 3 and get_gain() == value
        assert s.restore() and s.state_value() == 1 and get_gain() == value
    return dict(new_object_gain_zero=True, sentinels=3, retained_in_tested_fragments=True)


def gain_case(v, raw, first, size, second=None):
    return replay_gain(Save(v, raw), first, size, second)


def replay_gain(m, first, size, second=None):
    """Use the same framework replay with an optional recording Save subclass."""
    out = TMP+0x100
    m.put(OB+0xF60, 1)  # provide a simulated GetBlock callback
    m.run(B+0xCEF4, B+0xD044, x0=GAIN, x1=out)
    assert m.x(0) == 0 and m.get(out) == 4
    m.run(B+0xBFF0, B+0xC234, x19=0xE00002C2, x20=OB, x21=out, x22=4, x23=0, x24=0,
          x25=SP+0x20, x26=GAIN, x29=SP+0x160)
    get_args = [OB, 100, SP+0x20, 4, 0, 0]
    assert [m.x(i) for i in range(6)] == get_args
    m.put(SP+0x20, first, 'f')
    m.run(B+0xC238, B+(0xBF44 if first else 0xC24C), x0=0)
    if first:
        assert m.get(out, 'f') == first and m.x(19) == 0 and not m.events
        return ['get100']
    assert [m.x(i) for i in range(2)] == [SP+0xF0, SP+0xEC]
    if not size:
        m.run(B+0xC250, B+0xBF44, x0=NO_RECORD)
        assert m.x(19) == NO_RECORD and not m.events
        return ['get100', 'no_record']
    # The EAN read is **not** run. Inject only the ordinary parser
    # fixture as a surrogate for the returned user record.
    assert size in (SIZE, ROUNDED)
    m.put(SP+0xF0, BUF)
    m.put(SP+0xEC, size//4, 'I')
    m.run(B+0xC250, B+0xC674, x0=0)
    assert [m.x(i) for i in range(4)] == [OB, BUF, SIZE, 0]
    m.u.emu_start(B+0xC674, B+0xC710, timeout=5_000_000, count=5_000_000)
    assert m.u.reg_read(reg.UC_ARM64_REG_PC) == B+0xC710
    assert m.events == [('block', k) for k in [99, 100, 5]+[3]*72]
    assert m.aggregate == [1] and not m.frames
    assert [m.x(i) for i in range(6)] == get_args
    m.put(SP+0x20, second, 'f')  # independent simulated driver response
    m.run(B+0xC714, B+0xC688, x0=0)
    assert m.get(out, 'f') == second and m.x(19) == 0
    return ['get100', 'ordinary_record', 'set75', 'get100']


def audit():
    v = Images()
    app = {a: app_calls(c, o) for a, c, o in application_images()}
    triggered = preset(v)
    v.check({B+k: s for k, s in {
        0xC23C: 'fcmp s0, #0.0', 0xC240: 'b.ne #0x1b6ccc544',
        0xC24C: 'bl #0x1b6ccc9d4', 0xC674: 'bl #0x1b6cccb9c',
        0xCBDC: 'cbz w3, #0x1b6cccbfc', 0xCCA0: 'cbz w21, #0x1b6ccccdc',
    }.items()})
    raw = user_layout(split_adcl(payload(local_record()[0])))
    direct = [gain_case(v, raw, g, 0) for g in (0.5, 1.0)]
    empty = gain_case(v, raw, 0, 0)
    restored = [gain_case(v, raw, 0, n, g) for n, g in product((SIZE, ROUNDED), (0.0, 0.75))]
    assert direct[0] == direct[1] and restored == [restored[0]]*4
    return dict(visible_calibrator_calls=app, preset_triggers=triggered, dcp=firmware(),
                simulated_framework_cases=7, nonzero=direct[0], zero_no_data=empty,
                zero_with_ordinary_record=restored[0], successful_restore_block47=0,
                successful_restore_power_calls=0, live_storage_access=False)


if __name__ == '__main__':
    print(json.dumps(audit(), indent=2))
