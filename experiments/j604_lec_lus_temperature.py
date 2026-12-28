"""Conditional 18 x 18 temperature path, then the LCD's own row selection.

Only synthetic temperatures, private memory, pinned DCP and public presets.
The optional provider is a model. No device access, sensor reads or copies
to a display port. Includes a provider absent and a 260-row failure control.
"""
import argparse
from bisect import bisect_left
from hashlib import sha256, sha384
from pathlib import Path
from struct import pack, unpack

from unicorn.arm64_const import UC_ARM64_REG_SP as SP

from bcal_isolation import OBJ, OUTPUT, STREAM, X, get, put
from j604_lec_lcd_step import LCD, PRESET, RAM, TABLE, register
from j604_lec_lus_pages import (
    OFFSETS, PC, REFERENCE, SHIFT, START, VENDOR, Pages, apple,
)

PROVIDER = OBJ+0x3c000
GRID, FLAG, ROW = OUTPUT+SHIFT+0x6b4cc0, OUTPUT+SHIFT+0x6b5538, START+632
AXIS = tuple(t << 16 for t in (10, 14, 19, 23, 28, 32, 37, 41, 46, 50))
COUNT = 18*18
UNIT = OUTPUT+SHIFT+0x6b4bb0
AXES = tuple(tuple((j+1)*(k+j) for j in range(17)) for k in (35, 59))


def axis_trace():
    writes = []
    for i, coords in enumerate(AXES):
        base = UNIT+i*68
        for j, (a, b) in enumerate(zip((0, *coords[:-1]), coords, strict=True)):
            writes.append((base+136+4*j, (1048576//(b-a)) & 0xfffff))
        writes.extend((base+4*j, value) for j, value in enumerate(coords))
    return writes


def f32(v):
    return unpack("<f", pack("<f", v))[0]


def clamp(v):
    return min(max(v, AXIS[0]), AXIS[-1])


def normalized(v):
    fraction = f32((clamp(v)-AXIS[0])/(AXIS[-1]-AXIS[0]))
    return min(1023, int(f32(1023*fraction)+0.5))


class Temperatures(Pages):
    def __init__(self, raw, vendor, group, zero):
        super().__init__(raw, vendor, group, zero=zero)
        assert get(self.m, OBJ+0x348+group*72, "10i") == AXIS
        self.ctrl = self.full()
        assert self.ctrl == PRESET
        self.writes = self.checked()
        self.values = []
        self.calls = []
        self.t.r.at(0x2cb2f8, self.provide)
        put(self.m, PROVIDER+16, "I", 1)
        self.t.r.at(0x2cb0cc, self.coordinates)
        self.t.r.at(0x2cb1b8, self.coordinates)
        self.dims = []

    def coordinates(self, m, pc, *_):
        i = m.reg_read(X+1)
        assert m.reg_read(X) == PROVIDER and i == len(self.dims)
        sp = m.reg_read(SP)
        at = PROVIDER+0x100+i*0x100
        self.dims.append(i)
        assert m.reg_read(X+2) == sp+0x18-i*8
        put(m, at, "17I", *AXES[i])
        put(m, m.reg_read(X+2), "Q", at)
        put(m, sp+12, "I", 17)
        m.reg_write(PC, {0x2cb0cc: 0x2cb0e4, 0x2cb1b8: 0x2cb1cc}[pc])

    def provide(self, m, *_):
        assert m.reg_read(X) == PROVIDER
        x, y = m.reg_read(X+1), m.reg_read(X+2)
        i = 18*y+x
        assert 0 <= x < 18 and 0 <= y < 18 and i == len(self.calls)
        self.calls.append(i)
        m.reg_write(X, self.values[i] & 0xffffffff)
        m.reg_write(PC, 0x2cb314)

    def grid(self, samples, *, enabled=True, complete=True, axes=False, direct=1):
        assert len(samples) == COUNT
        self.values = samples
        self.calls.clear()
        self.dims.clear()
        self.t.outputs.clear()
        m = self.m
        put(m, OBJ+0x60, "Q", PROVIDER if enabled else 0)
        # This object bit controls axis updates. It is unrelated to LEC bit 6.
        put(m, OBJ+0x20, "I", get(m, OBJ+0x20, "I")[0] & ~64 | (int(axes) << 6))
        self.t.r.call(0x2cb020, OBJ, STREAM, direct)
        put(m, OBJ+0x60, "Q", 0)
        if not enabled or not complete:
            assert not self.calls and not self.t.outputs and not self.dims
            return None
        assert self.calls == list(range(COUNT))
        values = tuple(map(normalized, samples))
        row = bisect_left(AXIS, clamp(min(samples)))
        assert self.dims == ([0, 1] if axes else [])
        expected = axis_trace() if axes else []
        expected.extend((GRID+4*i, v) for i, v in enumerate(values))
        expected.extend([(FLAG, 1), (ROW, row)])
        assert self.t.outputs == expected
        assert get(m, OBJ+0x2be90, "324I") == values
        assert get(m, ROW, "I") == (row,)
        return row, values


class RowLCD(LCD):
    def choose(self, word):
        # The two builds load the same context pointer in the row routine
        # and in the function that schedules the LUS page.
        self.cpu.context_restore(self.init)
        self.put(TABLE+632, word)
        self.call(0xc3c, 0xc44)
        assert self.cpu.reg_read(register("r4")) == self.ctx
        assert self.cpu.reg_read(register("r5")) == RAM
        self.call(0xd2c, 0xd3c)
        row = self.cpu.mem_read(self.ctx+0x14, 1)[0]
        assert row == word & 15
        return row

    def limits(self, row, ctrl):
        assert self.choose(row) == row
        result = []
        for axis, odd in OFFSETS:
            page, limit, _ = self.step(ctrl, axis+2, row=None, flag=odd)
            assert page == len(result)
            result.append(limit)
        return tuple(result)


def cases():
    # One Q16 unit to either side of each knee. Move the minimum without
    # changing it or the multiset. The last two cases change the mean only.
    for i, knee in enumerate(AXIS):
        for delta in (-1, 0, 1):
            values = [AXIS[-1]+(1 << 16)]*COUNT
            values[19*i] = knee+delta
            yield values
    for i in range(COUNT):
        values = [AXIS[-1]]*COUNT
        values[i] = AXIS[4]
        yield values
    for other in (AXIS[6], AXIS[9]):
        yield [AXIS[4]]+[other]*(COUNT-1)

def run_one(test, lcds):
    for lcd in lcds:
        lcd.copy(test.writes)
    results = []
    for samples in cases():
        row, values = test.grid(samples)
        expected = test.ref[row*13:row*13+13]
        for lcd in lcds:
            assert lcd.limits(row, test.ctrl) == expected
        results.append((row, values, expected))
    assert len(results) == 356
    for j in range(10):
        lo, on, hi = results[3*j:3*j+3]
        assert (lo[0], on[0], hi[0]) == (j, j, min(j+1, 9))
        # The grid output words agree even when the temperature
        # category changes. The unquantized minimum supplies the row.
        assert lo[1] == on[1] == hi[1]
    for i, (row, values, _) in enumerate(results[30:354]):
        assert row == 4 and values.index(min(values)) == i
    assert results[-1][0] == results[-2][0] == 4 and results[-1][1] != results[-2][1]
    before, after = results[13:15]
    assert before[0] == 4 and after[0] == 5 and before[1] == after[1]
    changes = sum(x != y for x, y in zip(before[2], after[2], strict=True))
    assert changes == 11
    for lcd in lcds:
        assert lcd.choose(after[0]) == 5
        # Hold the page labels constant. Only the per-row length changes.
        for i, (axis, second) in enumerate(OFFSETS):
            label = lcd.words[8+4*i] | lcd.words[60+4*i] << 32
            got = lcd.step(test.ctrl, axis+2, None, second, last=label, previous=before[2][i])
            assert got == (i, after[2][i], label) and not lcd.queued

    control = [AXIS[5]]*COUNT
    for direct in (0, 1):
        assert test.grid(control, enabled=False, axes=True, direct=direct) is None
        assert test.grid(control, axes=True, direct=direct)[0] == 5
    original = list(test.t.outputs)
    test.fail()
    lost = test.full(False)
    assert lost == PRESET ^ 1 << 20
    assert test.checked() == test.writes
    assert get(test.m, ROW, "I") == (5,)
    for direct in (0, 1):
        assert test.grid([AXIS[2]]*COUNT, complete=False, axes=True, direct=direct) is None
        assert get(test.m, ROW, "I") == (5,)
        for lcd in lcds:
            assert lcd.choose(5) == 5
            assert lcd.step(lost, 2, row=None) == "off"
    test.restore()
    assert test.full() == PRESET
    assert test.checked() != test.writes
    for direct in (0, 1):
        assert test.grid(control, axes=True, direct=direct)[0] == 5
        assert test.t.outputs == original
    return results


def audit(raw, vendor, staged=None):
    assert sha256(raw).hexdigest() == REFERENCE and sha384(vendor).hexdigest() == VENDOR
    lcds = [RowLCD(raw)]
    if staged is not None:
        from j604_lec_lcd_step import STAGED
        assert sha256(staged).hexdigest() == STAGED
        lcds.append(RowLCD(staged))
    for group in (0, 2):
        a, z = [run_one(Temperatures(raw, vendor, group, zero), lcds) for zero in (False, True)]
        assert a == z
        print("group", group, "A and Z agree. The Q16 boundary at 28 changes 11 of 13 limits.")
    for lcd in lcds:
        assert lcd.calls == 4*(356*13+13+2)
        print(lcd.name, lcd.calls, "LCD page decisions")
    print("1440 grids, 16 skipped. 260 failed rows suppress 394 conditional writes including axes.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN_IM4P"))
    parser.add_argument("--staged", action="store_true")
    args = parser.parse_args()
    if args.staged:
        from j604_lec_register_sources import sources
        staged = sources(argparse.Namespace(staged=True, file=None))[0][-1]
    else:
        staged = None
    audit(*(apple() if args.apple else (p.read_bytes() for p in args.files)), staged)
