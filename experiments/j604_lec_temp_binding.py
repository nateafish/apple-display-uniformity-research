"""J604 temperature subscription, notification, and conditional BLM updates.

Use the original 26B123 routines with synthetic version-3 temperature records,
a single simulated subscriber and no optional global correction provider.
There is no driver call or device I/O. Each virtual method is modeled by a
fixed link to a separately checked method body in the same pinned image.
"""
import argparse
from bisect import bisect_left
from hashlib import sha256, sha384
from pathlib import Path
from struct import unpack_from

from unicorn.arm64_const import UC_ARM64_REG_LR as LR, UC_ARM64_REG_SP as SP

from bcal_isolation import OBJ, STACK, STREAM, X, get, put, run
from j604_lec_dcp_family import instructions
from j604_lec_lus_pages import PC, REFERENCE, VENDOR, Pages, apple
from j604_lec_lus_temperature import (
    AXES, AXIS, COUNT, FLAG, GRID, PROVIDER, ROW, axis_trace, clamp, normalized,
)

MAIN, RECORD = OBJ+0x74000, OBJ+0x70000
SUB = OBJ+0x30
V_SUB, V_TEMP = 0x876058, 0x86c530


def methods(d):
    def entries(pos, values):
        for offset, target in values.items():
            assert unpack_from("<I", d, pos+offset)[0] == target
    entries(V_SUB, {0: 0x2c12a0, 8: 0x2c1290, 16: 0x2c1280, 24: 0x2c11f4})
    entries(V_TEMP, {0x68: 0x205778, 0x80: 0x205258, 0x98: 0x204cd4,
                     0xa0: 0x204c98, 0xb0: 0x204b18})
    entries(0x879c30, {0x1248: 0x2fe8f8})
    # Constructor paths and method slots. Branches and calls outside the
    # relevant fragments, including display boot, are not executed.
    for p, expected in {
        0x31ca10: "mov x17, #0x1248", 0x31ca38: "mov x17, #0x1248",
        0x31ca70: "mov w0, #0xc8c8", 0x31ca74: "movk w0, #2, lsl #16",
        0x31cab0: "adrp x16, #0x875000", 0x31cab4: "add x16, x16, #0xe98",
        0x31cab8: "add x16, x16, #0x1c0", 0x31cad8: "str x16, [x0, #0x30]",
        0x31cb50: "str x0, [x19, #0x3bd0]", 0x31dc30: "mov w0, #0x630",
        0x31dc48: "bl #0x2069ac", 0x31dc54: "adrp x16, #0x86c000",
        0x31dc58: "add x16, x16, #0x520", 0x31dc5c: "add x16, x16, #0x10",
        0x31dc6c: "str x16, [x0]", 0x31dce0: "str x23, [x19, #0xf0]",
        0x31df50: "ldr x8, [x19, #0x3bd0]", 0x31df60: "add x0, x8, #0x30",
        0x31df84: "ldr x16, [x8, #0x30]", 0x31df9c: "ldr x8, [x16]",
        0x2052f4: "ldr x2, [x16, #0x98]!", 0x204ed4: "ldr x8, [x16, #0x68]!",
        0x20596c: "ldr x8, [x16, #0x10]!", 0x205990: "ldr x8, [x16, #8]!",
        0x2cb0d4: "ldr x8, [x16, #0xa0]!", 0x2cb1c0: "ldr x8, [x16, #0xa0]!",
        0x2cb308: "ldr x8, [x16, #0xb0]!",
    }.items():
        (_, op, args), = instructions(d, p, p+4)
        assert op+" "+args == expected
    assert (0x875000+0xe98+0x1c0, 0x86c000+0x520+16) == (V_SUB, V_TEMP)


def selection(m):
    # Simulate the two getter comparisons independently of target detection.
    for mode in range(4):
        put(m, MAIN+0x16ddc, "I", mode)
        run(m, 0x2fe8f8, 0x2fe904, x0=MAIN)
        assert m.reg_read(X) == mode
        run(m, 0x31ca24, 0x31ca54 if mode == 1 else 0x31ca2c)
        if mode != 1:
            run(m, 0x31ca4c, 0x31ca54 if mode == 2 else 0x31ddf8, x0=mode)


class Binding(Pages):
    def __init__(self, raw, vendor, group, zero=False):
        super().__init__(raw, vendor, group, zero=zero)
        self.full()
        self.writes = self.checked()
        self.notified, self.reads, self.dimensions = [], [], []
        self.axes = []
        self.t.r.at(0x204dbc, self.panel)
        self.t.r.at(0x2057bc, self.panel)
        self.t.r.at(0x204ed4, self.notify)
        for pos in (0x205958, 0x20597c):
            self.t.r.at(pos, self.listener)
        for pos in (0x2cb0cc, 0x2cb1b8, 0x2cb2f8):
            self.t.r.at(pos, self.fetch)

        m = self.m
        selection(m)
        m.mem_write(PROVIDER, bytes(0x630))
        run(m, 0x2069bc, 0x2069dc, x0=PROVIDER)
        assert get(m, PROVIDER+16, "B") == (2,)
        assert not self.active()
        assert self.update() == []
        # Run the registration fragment with the BLM as the first subscriber.
        put(m, MAIN+0x3bd0, "Q", OBJ)
        run(m, 0x31df50, 0x31df94, x19=MAIN, x23=PROVIDER, sp=STACK)
        assert m.reg_read(X) == SUB and m.reg_read(X+1) == PROVIDER
        assert get(m, PROVIDER+0x70, "2Q") == (SUB, SUB+8)
        assert get(m, SUB+8, "2Q") == (0, PROVIDER+0x70)
        self.t.r.call(0x2c12a0, SUB, PROVIDER)
        assert get(m, OBJ+0x60, "Q") == (PROVIDER,) and self.pending() == 0

    def active(self):
        return get(self.m, PROVIDER+16, "B")[0] & 1

    def pending(self):
        return get(self.m, OBJ+32, "I")[0] & 0xc0

    def panel(self, m, pc, *_):
        # Display dimensions are an input, not measured by this test.
        assert m.reg_read(X) == SUB
        sp = m.reg_read(SP)
        put(m, sp+0x18, "II", 1964, 3024)
        self.dimensions.append(pc)
        m.reg_write(PC, 0x204de0 if pc == 0x204dbc else 0x2057e0)

    def notify(self, m, *_):
        assert m.reg_read(X+1) in (0, 1)
        self.notified.append(m.reg_read(X+1))
        m.reg_write(X, PROVIDER)
        m.reg_write(LR, 0x204ee4)
        m.reg_write(PC, 0x205778)

    def listener(self, m, pc, *_):
        assert m.reg_read(X+20) == SUB
        m.reg_write(X, SUB)
        m.reg_write(LR, 0x20599c)
        m.reg_write(PC, 0x2c1290 if pc == 0x20597c else 0x2c1280)

    def fetch(self, m, pc, *_):
        assert m.reg_read(X) == PROVIDER
        if pc == 0x2cb2f8:
            self.reads.append((m.reg_read(X+1), m.reg_read(X+2)))
            target, resume = 0x204b18, 0x2cb314
        else:
            self.axes.append(m.reg_read(X+1))
            m.reg_write(X+3, m.reg_read(SP)+12)
            target, resume = 0x204c98, 0x2cb0e4 if pc == 0x2cb0cc else 0x2cb1cc
        m.reg_write(LR, resume)
        m.reg_write(PC, target)

    def deliver(self, flags, grid):
        m = self.m
        assert flags in (2, 4, 6) and len(grid) == COUNT
        m.mem_write(RECORD, bytes(0x710))
        put(m, RECORD, "II", 3, flags)
        put(m, RECORD+0x164, "324i", *grid)
        put(m, RECORD+0x674, "17I", *AXES[0])
        put(m, RECORD+0x6bc, "17I", *AXES[1])
        put(m, RECORD+0x704, "II", 17, 17)
        run(m, 0x205258, 0x2052f4, x0=PROVIDER, x1=RECORD, sp=STACK)
        assert self.t.r.call(0x204cd4, PROVIDER, RECORD) == 0
        if flags & 2:
            assert self.active() and get(m, PROVIDER+0x80, "324i") == tuple(grid)
        if flags & 4:
            assert get(m, PROVIDER+0x590, "17I") == AXES[0]
            assert get(m, PROVIDER+0x5d8, "17I") == AXES[1]
            assert get(m, PROVIDER+0x620, "2I") == (17, 17)
        assert get(m, PROVIDER+0x18, "Q") == (0,)

    def update(self):
        self.axes.clear()
        self.reads.clear()
        self.t.outputs.clear()
        run(self.m, 0x2d3f80, 0x2d3fa4, x19=OBJ, x20=STREAM,
            x8=get(self.m, OBJ+32, "I")[0], sp=STACK)
        assert self.pending() == 0
        return list(self.t.outputs)

    def verify_grid(self, expected, samples):
        normal = self.update()
        if expected:
            assert self.reads == [(x, y) for y in range(18) for x in range(18)]
            assert self.axes == ([0, 1] if expected == 394 else [])
            trace = axis_trace() if self.axes else []
            trace.extend((GRID+4*i, normalized(t)) for i, t in enumerate(samples))
            trace.extend(((FLAG, 1), (ROW, bisect_left(AXIS, clamp(min(samples))))))
        else:
            assert not self.reads and not self.axes
            trace = []
        assert len(normal) == expected and normal == trace
        assert not self.update()
        return normal

    def temperature_sequence(self):
        initial = [AXIS[6]]*COUNT
        t = [AXIS[(i*7 % 6)+4] for i in range(COUNT)]
        self.deliver(4, t)
        assert self.active() == 0 and self.pending() == 0xc0
        assert not self.verify_grid(0, t)
        self.deliver(2, initial)
        assert self.pending() == 0xc0
        self.verify_grid(394, initial)
        self.deliver(2, t)
        assert self.pending() == 0x80
        v = self.verify_grid(326, t)
        self.deliver(6, t)
        assert self.pending() == 0xc0
        result = self.verify_grid(394, t)
        assert result[68:] == v and self.notified == [1, 1, 0, 1]
        assert get(self.m, ROW, "I") == (4,)
        return result

    def recovery(self, order):
        self.fail()
        assert self.full(False) & 0x100000 == 0 and self.writes == self.checked()
        updated = [AXIS[(i*3 % 5)+5] for i in range(COUNT)]
        updated[127] = AXIS[2]
        self.deliver(2, updated)
        assert self.pending() == 0x80 and self.active()
        assert not self.verify_grid(0, updated)
        assert get(self.m, ROW, "I") == (4,)  # retained even though provider now has new data
        assert all(self.t.r.accept(*x) for x in self.first[2:4])
        assert self.state() == (0, 0, 1, 1, 0) and not self.pending()
        results = []
        epoch, complete = 1, False
        for g in order:
            rows = [x for x in self.first[4:] if x[1][-1] == g]
            assert len(rows) == 130 and all(self.t.r.accept(*x) for x in rows[:-1])
            assert self.state()[0] == 0 and not self.pending()
            assert self.t.r.accept(*rows[-1])
            complete |= g == self.group
            assert self.state()[:2] == (1, int(complete)) and self.pending() == 0xc0
            # Insert a cache call and a pending update between the two groups.
            # This schedule is an experimental variable, not a timing claim.
            desc = self.checked()
            epoch += int(complete)
            assert self.state() == (0, int(complete), 1, epoch, (epoch-1)*13)
            assert (desc == self.writes) == (not complete)
            output = self.verify_grid(394 if complete else 0, updated)
            assert get(self.m, ROW, "I") == (2 if complete else 4,)
            results.append((epoch, len(output)))
        assert self.full() & 0x100000 and self.notified == [1, 1, 0, 1, 0]
        return results


def audit(raw, vendor):
    assert sha256(raw).hexdigest() == REFERENCE and sha384(vendor).hexdigest() == VENDOR
    methods(raw[4096:])
    for group in (0, 2):
        for order in ((0, 2), (2, 0)):
            results = []
            for zero in (False, True):
                b = Binding(raw, vendor, group, zero)
                results.append((b.temperature_sequence(), b.recovery(order)))
            assert results[0] == results[1]
            expected = [(2, 394), (3, 394)] if order[0] == group else [(1, 0), (2, 394)]
            assert results[0][1] == expected
            print("active", group, "order", order, "page generation and writes", expected)
    print("8 bindings, 40 input deliveries. Real provider and BLM methods, controlled dispatch.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN_IM4P"))
    args = parser.parse_args()
    audit(*(apple() if args.apple else (p.read_bytes() for p in args.files)))
