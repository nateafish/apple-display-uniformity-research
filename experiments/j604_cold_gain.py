"""J604 26D5036l. What can the 4-byte gain-command failure actually mean?

Use only installed read-only framework code, isolated instruction fragments,
opaque synthetic responses and branch tests. No service calls, record
arguments, attached display or captured data required.
"""
import json
import sys

from j604_calibrator_toolbox import B, BUF, Fragment, Images, OB, SP
from j604_ean_gain import GAIN, NO_RECORD, preset
from j604_ucal_v5 import MIXED, SIZE

BAD_ARGUMENT, NO_MEMORY = 0xE00002C2, 0xE00002BD


def semantics(v):
    preset(v)
    v.check({B+k: op for k, op in {
        0xC204: 'str wzr, [sp, #0x20]', 0xC224: 'mov w1, #0x64',
        0xC234: 'blraaz x8', 0xC23C: 'fcmp s0, #0.0',
        0xC24C: 'bl #0x1b6ccc9d4', 0xC254: 'cbnz w0, #0x1b6ccc67c',
        0xC268: 'lsl x2, x8, #2', 0xC674: 'bl #0x1b6cccb9c',
        0xC67C: 'mov x19, x0', 0xBF44: 'mov x0, x19',
        0xCA30: 'cbz w0, #0x1b6cccb54', 0xCA64: 'cbnz w23, #0x1b6cccb54',
        0xCAA8: 'bl #0x1b811c720', 0xCAAC: 'add w23, w20, #0x2e',
        0xCB10: 'bl #0x1b811c720', 0xCB18: 'add w23, w20, #0x2e',
        0xCB4C: 'bl #0x1b8119fe0', 0xCB50: 'mov x20, x23',
        0xCB6C: 'mov x0, x20', 0xCBBC: 'lsr x8, x2, #0x13',
        0xCBC0: 'cbnz x8, #0x1b6ccccdc', 0xCCDC: 'mov w19, #0',
        0xCD48: 'mov x0, x19',
    }.items()})
    v.check({0x18E3B8E84: 'cbz w0, #0x18e3b8efc', 0x18E3B8E88: 'mov x20, x0',
             0x18E3B8ECC: 'stur w20, [sp, #0xa]', 0x18E3B8EF4: 'mov w0, #0',
             0x18E3B8EFC: 'mov w0, #1', 0x182ACAA64: 'mov x21, x0',
             0x182ACAB1C: 'tbnz w21, #0, #0x182acab40'})


def gain_branch(v, sample, result):
    t = Fragment(v, B+0xB000, B+0xC000)
    t.put(OB+0xF60, 1)
    t.run(B+0xC204, B+0xC234, x20=OB, x21=BUF, x22=4, x26=GAIN, x29=SP+0x160)
    assert [t.x(i) for i in range(6)] == [OB, 100, SP+0x20, 4, 0, 0]
    assert t.get(SP+0x20, 'f') == 0
    if sample is not None:
        t.put(SP+0x20, sample, 'f')
    if not sample:
        t.run(B+0xC238, B+0xC24C, x0=result)
        assert t.x(0) == SP+0xF0 and t.x(1) == SP+0xEC
        return 'read'
    t.run(B+0xC238, B+0xBF48, x0=result)
    assert t.x(0) == 0 and t.get(BUF, 'f') == sample
    return 'direct'


def error(v, name):
    """Trace existing return paths after synthetic replies, always outside I/O."""
    t = Fragment(v, B+0xB000, B+0xC000, 0x18E3B8E84, 0x182ACAA64)
    t.run(B+0xCA08, B+0xCA10)
    assert t.x(20) == BAD_ARGUMENT
    if name == 'missing_service':
        t.run(B+0xCA30, B+0xCB54, x0=0)
    elif name == 'open_failure':
        t.run(B+0xCA58, B+0xCA60, x0=1)
        t.run(B+0xCA64, B+0xCB54)
    else:
        if name == 'allocation':
            t.run(B+0xCB20, B+0xCB24)
        elif name == 'body_error':
            t.run(B+0xCB14, B+0xCB24, x0=1)
        else:
            t.put(SP+0x18, 139264 if name == 'size_error' else 0)
            t.run(B+0xCAAC, B+0xCB24, x0=int(name == 'size_error'))
        t.run(B+0xCB38, B+0xCB4C, x19=OB)
        assert t.x(1) == 0x1B6CE0ACE and t.get(SP) == t.x(23)
        t.run(B+0xCB50, B+0xCB54)
    # Return code from UserCalibration_ReadEAN to the parent command.
    t.run(B+0xCB6C, B+0xCB70)
    status = t.x(0)
    t.run(B+0xC250, B+0xBF48, x25=OB)
    assert t.x(0) == status
    # Assume logging is enabled. Skip system diagnostics, pass only results.
    t.run(0x18E3B8E84, 0x18E3B8E8C, x19=GAIN)
    t.run(0x18E3B8EC0, 0x18E3B8EF0)
    assert t.get(SP+4, 'I') == GAIN and t.get(SP+10, 'I') == status
    t.run(0x18E3B8EF4, 0x18E3B8F00)
    assert t.x(0) == 0
    t.put(SP+0x40, BUF)
    t.run(0x182ACAA64, 0x182ACAB20)
    return status


def sizes(v):
    """Test lengths alone, stopping before power or parser calls."""
    cases = {}
    for n in (SIZE, 114688, MIXED, 139264, (1 << 19)-4, 1 << 19):
        t = Fragment(v, B+0xC000)
        if n == 1 << 19:
            t.run(B+0xCBBC, B+0xCD4C, x2=n)
            assert t.x(0) == 0
            cases[n] = 'early_return'
        else:
            t.run(B+0xCBBC, B+0xCBFC, x2=n, x3=0)
            assert t.x(22) == n
            cases[n] = 'continue'
    return cases


def audit():
    v = Images()
    semantics(v)
    outcomes = {(val, status): gain_branch(v, val, status)
                for val in (None, 0, 1) for status in (0, 1)}
    assert all(path == ('direct' if val else 'read') for (val, _), path in outcomes.items())
    expected = dict(missing_service=BAD_ARGUMENT, open_failure=BAD_ARGUMENT, allocation=NO_MEMORY,
                    size_error=NO_RECORD, size_zero=NO_RECORD, body_error=NO_RECORD)
    assert {k: error(v, k) for k in expected} == expected
    return dict(gain_branch_cases=len(outcomes), errors={k: hex(s) for k, s in expected.items()},
                parser_length_decision=sizes(v), first_gain_value=None, actual_ucal_bytes=None)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
