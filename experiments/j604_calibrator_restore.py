"""Trace saved preset and user adjustment at calibration end on J604, offline.

Begin, user save, normal mode and End are separate server calls. Join only
under the explicit assumption of the same display, a live session, and no
other UI changes. No live IPC, display commands or user records.
"""
from itertools import product
import json
import re

from j604_calibrator_toolbox import BUF, LUMA, MODE, OB, READ, SAVE, SP, TMP, Fragment, save
from j604_preset_restore import PD, SKY, Images

INDEX, ORIGINAL, OLD, SESSION, CURRENT = 0xE28, 0xF28, 0xF50, 0xF58, 0xF60


def check_state(v):
    for addr, name in [
        (0x1E2288130, 'CAWSManager'), (0x182B0C9E4, 'mig_display_calibration_begin'),
        (0x182B0D7A0, 'mig_display_calibration_end'), (0x182B0D954, 'mig_display_calibration_toolbox_command'),
        (0x182B0D6E0, 'calibration_display_connection_death'),
        (0x182B11054, 'is_builtin'), (0x182AD7154, 'is_calibration_in_progress'),
        (0x182AD6BF0, 'calibration_end'), (0x182908578, 'set_active_preset'),
        (0x18290B994, 'set_user_adjustment_for_preset'), (0x18290B574, 'set_user_adjustmentE'),
        (0x182755284, 'UserAdjustmentShim'), (0x18290BA78, 'remove_all_user_adjustments'),
        (0x182ACAF50, 'user_adjustment_update')]:
        v.label(SKY, addr, name)
    v.table(0x1E2288140, {0x690: 0x182B0C9E4, 0x698: 0x182B0D7A0, 0x6A0: 0x182B0D954})
    v.table(0x1E2286EE8, {0x1A8: 0x182B11054, 0x378: 0x182AD7154})
    assert v.read(v.ptr(0x1E22AF030), 17) == b'calibrationBegin\0'
    # Index can be cached. On recomputation check the ID search and its
    # zero fallback instead of assuming the saved value is always valid.
    v.check({
        0x182B0CBC8: 'adrp x0, #0x1e22af000', 0x182B0CBCC: 'add x0, x0, #0x20',
        0x182B0CBD4: 'mov x23, x0', 0x182B0CBF0: 'bl #0x182bd4958',
        0x182BD4958: 'adrp x16, #0x182bd2000', 0x182BD495C: 'add x16, x16, #0xa90',
        0x182BD496C: 'b #0x182bd4988', 0x182BD49D8: 'mov x0, #0',
        0x182BD4A08: 'braa x0, x16', 0x182BD2AC0: 'bl #0x182bd2ae0',
        0x182BD2AC4: 'str x0, [x19]', 0x182BD2AD0: 'ldr x0, [x19]',
        0x182BD2C34: 'mov x25, #0', 0x182BD2DB0: 'tbnz w20, #0, #0x182bd2e18',
        0x182BD2DB4: 'add x25, x25, #1', 0x182BD2DC0: 'b.ne #0x182bd2c38',
        0x182BD2E10: 'mov x25, #0', 0x182BD2E38: 'mov x0, x25',
        0x182B0CBF4: 'mov x20, x0', 0x182B0CC28: 'ldr s13, [x19, #0xf60]',
        0x182B0CCD0: 'str x20, [sp, #0x108]', 0x182B0CCE8: 'str s13, [sp, #0x208]',
        0x182B0CD08: 'ldr q0, [sp, #0x100]', 0x182B0CD0C: 'str q0, [x19, #0xe20]',
        0x182B0CD10: 'add x26, x19, #0xf28', 0x182B0CDA4: 'mov w8, #1',
        0x182B0CDA8: 'strb w8, [x19, #0xf58]', 0x182B0CF38: 'bl #0x182755284',
        0x182B0CFCC: 'add x0, x19, #0xf50', 0x182B0D18C: 'mov x1, x23',
        0x182B0D190: 'bl #0x18806aa50', 0x182B0D194: 'tbz w0, #0, #0x182b0ce58',
        0x182B0CE5C: 'bl #0x182ad6bf0', 0x182B0CE60: 'mov w0, #0x3e8',
        0x182B0D1CC: 'adrp x16, #0x182b0d000', 0x182B0D1D0: 'add x16, x16, #0x6e0',
        0x182B0D738: 'mov x17, #0x698', 0x182B0D74C: 'blraa x8, x16',
        0x182B0D7FC: 'mov x17, #0x1a8', 0x182B0D814: 'cbz w0, #0x182b0d880',
        0x182B0D828: 'mov x17, #0x378', 0x182B0D840: 'tbz w0, #0, #0x182b0d880',
        0x182AD7154: 'ldrb w0, [x0, #0xf58]', 0x182AD7158: 'ret',
        0x182B0D848: 'bl #0x182ad6bf0', 0x182B0D84C: 'tbz w0, #0, #0x182b0d8d4',
        0x182B0D990: 'mov x21, x3', 0x182B0D9F4: 'str w21, [sp, #0x24]',
        0x182B0DD98: 'ldr w20, [sp, #0x24]', 0x182B0DDB4: 'mov x17, #0x378',
        0x182B0DDCC: 'tbz w0, #0, #0x182b0dfa4', 0x182B0DFEC: 'bl #0x182ad71bc',
        0x182B0E010: 'tbz w8, #0, #0x182b0e4f0', 0x182B0E024: 'bl #0x182755284',
        0x182755298: 'str x1, [x0]', 0x182B0E02C: 'bl #0x18290ba78',
        0x182B0E030: 'b #0x182b0e2e0', 0x182B0E2E0: 'mov w23, #1',
        0x182AD6C3C: 'bl #0x182acaf50', 0x182AD6C78: 'bl #0x18290b994',
        0x182AD6CD0: 'bl #0x18290b574', 0x182AD6F34: 'bl #0x182908578',
        0x182AD6F38: 'tbz w0, #0, #0x182ad6f44', 0x182AD6F60: 'mov w20, #0',
        0x182AD6FCC: 'strb wzr, [x19, #0xf58]', 0x182AD6FD4: 'bl #0x182acaf50',
    })
    for pc, name in [(0x182BD2C20, 'presetList'), (0x182BD2D2C, 'InfoV2id'),
                     (0x182BD2D5C, 'activePresetID'), (0x182BD2D74, 'IdentifierV2ee')]:
        op = v.instructions(pc, pc+4)[pc]
        assert op.startswith('bl #')
        v.label(PD, v.stub(int(op.split('#')[-1], 16)), name)
    # Other restored display options call out here. Across returning
    # calls w20 is preserved by the ABI. Recheck session before restore.
    gap = v.instructions(0x182AD6D00, 0x182AD6F20)
    assert all(not re.search(r'\b[wx]20\b', op) for op in gap.values())
    assert all(0x182AD6D00 < int(op.split('#')[-1], 16) < 0x182AD6F20
               for op in list(gap.values())[2:] if op.startswith('b.'))
    assert not any(op.startswith(('ret', 'b ', 'braa ', 'cb', 'tb')) for op in list(gap.values())[2:])


def check_callback(v):
    # +0xb8 and +0x98 are the second and first callbacks respectively.
    # For Internal, the former is supplied in x5. SDP and fallback just return.
    v.check({
        0x18290BA94: 'bl #0x182bdda88', 0x18290BA98: 'tbz w0, #0, #0x18290bad8',
        0x18290BA9C: 'ldr x0, [x19, #0xb8]', 0x18290BAB4: 'ldr x1, [x16, #0x30]!',
        0x18290BAD4: 'braa x1, x16', 0x1829085BC: 'ldr x0, [x19, #0x98]',
        0x182AC780C: 'adrp x16, #0x1e2288000', 0x182AC7810: 'add x16, x16, #0xbc8',
        0x182AC7814: 'add x16, x16, #0x10', 0x182AC7824: 'stp x16, x21, [sp, #0x90]',
        0x182AC78C8: 'add x5, sp, #0x90', 0x182AC78DC: 'bl #0x1829068c8',
        0x182906900: 'mov x21, x5', 0x182906958: 'str xzr, [x27, #0xc0]!',
        0x182906964: 'sub x8, x27, #0x20', 0x182906968: 'stp x8, x9, [sp, #0x18]',
        0x182907040: 'add x0, sp, #0x180', 0x182907044: 'mov x1, x21',
        0x182907048: 'bl #0x1826fcaf4', 0x18290704C: 'b #0x182907150',
        0x182907130: 'adrp x16, #0x1e227f000', 0x182907134: 'add x16, x16, #0x908',
        0x182906F48: 'adrp x16, #0x1e227f000', 0x182906F4C: 'add x16, x16, #0x998',
        0x182906F60: 'b #0x182907148', 0x182907154: 'ldr x1, [sp, #0x18]',
        0x182907158: 'bl #0x18290e8bc', 0x182907FF8: 'add x0, x20, #0xa0',
        0x182907FFC: 'add x1, x19, #0xa0', 0x182908000: 'bl #0x18290eee4',
        0x182B143F8: 'ldr x0, [x0, #8]', 0x182B143FC: 'b #0x182acaf50',
        0x18290ECE4: 'ret', 0x18290EE1C: 'ret',
    })
    v.table(0x1E2288BD8, {0x30: 0x182B143F8})
    v.table(0x1E227F918, {0x30: 0x18290ECE4})
    v.table(0x1E227F9A8, {0x30: 0x18290EE1C})
    direct = set(v.instructions(0x182ACAF50, 0x182ACBA10).values())
    for dst in [0x182908578, 0x182AC9838, 0x182AD6BF0]:
        assert not direct.intersection({f'b #{dst:#x}', f'bl #{dst:#x}'})


def begin(v, index):
    m = Fragment(v, 0x182B0C000, 0x182B0D000, 0x182B0E000, 0x182755000,
                 0x182AD6000, 0x182AD7000)
    # New session. Use the index getter result and a finite test gain.
    m.put(OB+CURRENT, 0.875, 'f')
    m.run(0x182B0CC28, 0x182B0CC2C, x19=OB)
    m.run(0x182B0CCD0, 0x182B0CCD8, x20=index)
    m.run(0x182B0CCE4, 0x182B0CD78)
    m.run(0x182B0CD7C, 0x182B0CDAC)
    assert (m.get(OB+INDEX), m.get(OB+SESSION, 'B'), m.get(OB+ORIGINAL, 'f'),
            m.get(OB+OLD)) == (index, 1, 0.875, 0)
    return m


def server_command(m, cmd, success):
    # After the display/session checks and input conversion, if any.
    m.run(0x182B0DF1C if cmd == READ else 0x182B0DDF0, 0x182B0DFEC,
          x20=cmd, x21=0 if cmd == READ else BUF, x22=OB)
    assert (m.x(0), m.x(1)) == (OB, cmd)
    if cmd == SAVE and success:
        m.run(0x182B0DFF0, 0x182B0E024, x0=1)
        assert (m.x(0), m.x(1)) == (OB+OLD, 0)
        # Just the pointer reset. Do not simulate free or the callback body.
        m.run(0x182755294, 0x18275529C)
        m.run(0x182B0E028, 0x182B0E02C)
        assert m.x(0) == OB+0xC50
        m.run(0x182B0E030, 0x182B0E2E4)
    else:
        m.run(0x182B0DFF0, 0x182B0E2E4, x0=int(success))
    assert m.x(23) == int(success)


def replay(v, index, saved, old, same, restore_ok, mode_ok):
    m = begin(v, index)
    # Optional saved adjustment and a possible change while calibrating.
    m.put(OB+OLD, BUF if old else 0)
    m.put(OB+0xD10, TMP)
    m.put(OB+CURRENT, 0.875 if same else 1., 'f')
    server_command(m, SAVE, saved)
    if saved:
        server_command(m, MODE, mode_ok)
    assert m.get(OB+INDEX) == index
    assert m.get(OB+OLD) == (BUF if old and not saved else 0)
    assert m.get(OB+ORIGINAL, 'f') == (1. if saved and not same else 0.875)
    # Real in-progress test in the built-in display branch.
    m.run(0x182AD7154, 0x182AD7158, x0=OB)
    m.run(0x182B0D840, 0x182B0D848, x21=OB)
    if not (saved or same):
        m.run(0x182AD6C18, 0x182AD6C3C)
        m.run(0x182AD6C40, 0x182AD6C48)
    else:
        m.run(0x182AD6C18, 0x182AD6C48)
    prior = bool(old and not saved)
    if prior:
        # Control case: use the per-preset adjustment branch. A failure
        # and disabled optional logging take the w20=0 path.
        m.run(0x182AD6C48, 0x182AD6C5C)
        m.run(0x182AD6C60, 0x182AD6C78, x0=1)
        if restore_ok:
            m.run(0x182AD6C7C, 0x182AD6D00, x0=1)
        else:
            m.run(0x182AD6C7C, 0x182AD6C80, x0=0)
            m.run(0x182AD6C98, 0x182AD6D00, x0=0)
    else:
        m.run(0x182AD6C48, 0x182AD6D00)
    allowed = not prior or restore_ok
    assert m.x(20) == int(allowed)
    # Assume the other restoration calls return with session intact.
    if allowed:
        m.run(0x182AD6F20, 0x182AD6F34)
        assert (m.x(0), m.x(1)) == (OB+0xC50, index)
        m.run(0x182AD6F38, 0x182AD6F64, x0=1)
    else:
        m.run(0x182AD6F20, 0x182AD6F64)
    # Cleanup of an unchanged display mode, ordinary returning destructors.
    m.run(0x182AD6FA0, 0x182AD6FB4)
    assert m.x(0) == OB+OLD
    m.run(0x182AD6FCC, 0x182AD6FD4)
    m.run(0x182AD7154, 0x182AD7158, x0=OB)
    m.run(0x182B0D840, 0x182B0D880)
    assert m.get(OB+SESSION, 'B') == 0
    return allowed


def cases(v):
    outcomes = {}
    # Framework success despite missing / failing parameter 21 is an input
    # to the server branch, not evidence of a live device transition.
    for name, args in [('ok', {}), ('no_callback', {'callback': None}),
                       ('callback_error', {'callback': 1}), ('storage_error', {'storage': 1}),
                       ('record_error', {'parse': 1})]:
        saved = save(v, **args)['framework_return'] == 0
        rows = [replay(v, index, saved, old, same, restore_ok, mode_ok)
                for index, old, same, restore_ok, mode_ok in product(
                    (0, 3), (False, True), (False, True), (False, True),
                    (True, False) if saved else (None,))]
        assert sum(rows) == (32 if saved else 12)
        outcomes[name] = {'paths': len(rows), 'reached_preset_attempt': sum(rows)}
    for cmd, success in product((LUMA, MODE, READ), (False, True)):
        m = begin(v, 3)
        m.put(OB+OLD, BUF)
        m.put(OB+CURRENT, 1., 'f')
        server_command(m, cmd, success)
        assert (m.get(OB+OLD), m.get(OB+ORIGINAL, 'f')) == (BUF, 0.875)
    return dict(model_only=True, cases=outcomes, no_op_controls=6,
                live_calibration=None, loader_invocation=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    views = Images()
    check_state(views)
    check_callback(views)
    print(json.dumps(cases(views)))
