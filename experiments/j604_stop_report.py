"""Reproduce the J604 stop, report and block-47 ordering on both DCP builds.

All mailbox arguments, delayed replies, output fields and power endpoints are
private test values. The original DCP code updates activity, accumulators and
the report ring. No actual IOReport calls, power changes or display access.
"""
import argparse
from itertools import product

from bcal_isolation import DATA, META, OBJ, SIZE, STACK, STREAM, WORK, X, arm, get, put, run
import j604_dual_reload as dual
from j604_lec_dimension_calls import records
from j604_linux_output_reload import SHARED, assume
from j604_lus_replay import PC

ACTIVE, VALID = dual.ACTIVE, dual.VALID
MODE, RING, POS, TOTAL = (OBJ+v for v in (0x27f7e, 0x27f80, 0x2be00, 0x2be08))
PAYLOAD = SHARED+0x36b0
COUNTERS = (b"IOMFBENG", b"IOMFBAZL", b"IOMFBNIT", b"IOMFBBLU", b"IOMFBBLF")
SHIFT = dual.sources.D
MASK = (1 << 64)-1
LR = arm.UC_ARM64_REG_LR


def page(number):
    # Six ordinary record words, five high/low pairs, report number and flag.
    return tuple(number*100+i for i in range(16))+(0, number, 1)


def totals(values):
    return tuple(values[i+1] | values[i] << 32 for i in (6, 10, 8, 12, 14))


def add(a, b):
    return tuple((x+y) & MASK for x, y in zip(a, b, strict=True))


class Report:
    def __init__(self, t, code):
        self.t, self.m = t, t.m
        self.events = []
        self.snapshots = []
        self.delay_count = 0
        m, d = self.m, t.d
        # BLM virtual-table label and the target selected by this pipeline.
        address, target = (0x880df0, 0x2fd2dc) if d else (0x87b858, 0x2f8e44)
        self.target = target
        assert records(code, 0x4577)[address] == target
        put(m, META+0x80, "Q", OBJ+0x40000)
        put(m, OBJ+0x40000+(0x6580 if d else 0x6138), "Q", OBJ+0x38000)
        # Missing capability, power hardware, service and timer replies.
        assume(t, 0x2c6258+d, 1)
        assume(t, 0x2c632c+d, 0)
        t.at(0x2c7124+d, self.service)
        t.at(0x29e494 if d else 0x29acb4, self.published)
        t.at(0x2c6dc4+d, self.disable)
        t.at(0x2c6288+d, self.delay)
        t.at(0x2c6e98+d, self.clear)
        m.ctl_flush_tb()

    def service(self, m, pc, *_):
        assert m.reg_read(X) == META
        m.reg_write(LR, pc+4)
        m.reg_write(PC, self.target)

    def mark(self, label):
        self.snapshots.append(bytes(self.m.mem_read(OBJ, 0x30000)))
        self.events.append((label, *get(self.m, ACTIVE, "2B"), get(self.m, POS, "2I"),
                            get(self.m, TOTAL, "5Q")))

    def published(self, m, pc, *_):
        assert m.reg_read(X+1) == 14
        buf = m.reg_read(X+2)
        result = {}
        for i in range(14):
            name, value = get(m, buf+16*i, "2Q")
            result[name.to_bytes(8, "big")] = value
        self.report = tuple(result[k] for k in COUNTERS)
        self.mark("report")
        m.reg_write(PC, pc+4)

    def disable(self, m, pc, *_):
        assert m.reg_read(X+2) == 0
        self.mark("disable")
        m.reg_write(X, 0)
        m.reg_write(PC, pc+4)

    def delay(self, m, pc, *_):
        self.delay_count += 1
        m.reg_write(PC, pc+4)

    def clear(self, m, pc, *_):
        self.mark("before_store")

    def report_once(self, values):
        put(self.m, PAYLOAD, "19I", *values)
        self.t.call(0x2c6eb4+self.t.d, OBJ, STREAM, 0)
        assert get(self.m, PAYLOAD+72, "I") == (0,)

    def quiesce(self):
        put(self.m, DATA+8, "2I", 0x11, 0xf)
        assert self.t.call(0x2c6160+self.t.d, OBJ, DATA) == 0
        self.mark("quiesce")

    def stop(self, values):
        put(self.m, PAYLOAD, "19I", *values)
        assert self.t.call(0x2c6214+self.t.d, OBJ, STREAM, 0) == 1
        self.mark("return")


def receive(t, request):
    """Use the activity byte already in private RAM. Never replace it here."""
    block, _, payload, samples = request
    assert block == 47
    m = t.m
    m.mem_write(DATA, payload)
    m.mem_write(DATA+4096, samples+bytes(32768-SIZE))
    return t.call(dual.SLOTS[47]+t.d, OBJ, DATA, 0, 0, DATA+4096, 32768)


def fresh(t):
    # The module initializer sets up x23, then clears these separate regions.
    # Only the activity, BCAL and history clears are in this counterexample.
    m, d = t.m, t.d
    run(m, 0x2d4004+d, 0x2d4008+d, x0=OBJ, sp=STACK)
    run(m, 0x2d402c+d, 0x2d4034+d, x19=OBJ, sp=STACK)
    assert m.reg_read(X+23) == POS
    run(m, 0x2d40dc+d, 0x2d4110+d, x19=OBJ, sp=STACK)
    run(m, 0x2d4264+d, 0x2d428c+d, x19=OBJ, sp=STACK)
    assert get(m, ACTIVE, "B") == get(m, VALID, "B") == (0,)
    assert m.mem_read(WORK, SIZE) == bytes(SIZE)
    assert m.mem_read(RING, TOTAL+40-RING) == bytes(TOTAL+40-RING)


def published(values):
    return tuple(values[k] for k in (3, 1, 0, 4, 2))


def stopped(t, test, code, a, b, reference, ack, skip):
    r = Report(t, code)
    m = t.m
    assert m.mem_read(WORK, SIZE) == a[3] and get(m, VALID, "B") == (1,)
    put(m, ACTIVE, "2B", 1, 0)
    put(m, MODE, "B", int(skip))
    start = tuple((i+1)*19 for i in range(5))
    put(m, TOTAL, "5Q", *start)
    before, final, after = map(page, (1, 2, 3))
    r.report_once(before)
    assert r.report == published(add(start, totals(before)))
    assert get(m, TOTAL, "5Q") == start and get(m, POS, "2I") == (1, 0)
    if ack:
        r.quiesce()
    r.stop(final)
    labels = ["report"]+["quiesce"]*ack+["report"]+["disable", "before_store"]*(1-skip)+["return"]
    assert [e[0] for e in r.events] == labels
    assert r.delay_count == (0 if ack else 40)
    saved = add(start, totals(final))
    assert r.report == published(saved)
    assert get(m, TOTAL, "5Q") == saved and get(m, POS, "2I") == (1, 0)
    samples = []
    # Test a copy of the object at each point in a separate CPU. This
    # neither assumes a scheduler can interrupt here nor moves the gate.
    for event, state in zip(r.events, r.snapshots, strict=True):
        label, live, flag, _, counters = event
        assert live == (int(skip) if label == "return" else 1)
        if label != "report":
            assert flag == ack
        assert counters == (start if label in ("quiesce", "report") else saved)
        test.m.mem_write(OBJ, state)
        assert receive(test, b) == (0x8000000b if live else 0)
        assert get(test.m, VALID, "B") == (1-live,)
        assert test.m.mem_read(WORK, SIZE) == (a[3] if live else b[3])
        samples.append(live)
    # The probes have not touched the main object. Follow the return with a
    # real block callback and a fresh configuration on that same object.
    assert m.mem_read(WORK, SIZE) == a[3] and get(m, VALID, "B") == (1,)
    t.power_off()
    assert receive(t, b) == (0x8000000b if skip else 0)
    writes = t.static()
    stats = t.prepare()
    assert len(writes) == (19954 if skip else 46327) and len(stats) == 39
    assert [v for p, v in writes if p == dual.BANK+0x2c4] == [13860 if skip else 20646]
    if not skip:
        t.zone_bytes(b[3])
    assert t.lus(reference, 0xaa) == {38: 260}
    assert get(m, TOTAL, "5Q") == saved and get(m, POS, "2I") == (1, 0)
    # Supply one new ordinary event after that phase. Test both the
    # cumulative report and the two entries visible in the block-58 packer.
    r.report_once(after)
    assert r.report == published(add(saved, totals(after)))
    assert get(m, POS, "2I") == (2, 0) and get(m, TOTAL, "5Q") == saved
    out = OBJ+0x31000
    run(m, 0x2d092c+t.d, 0x2d0b3c+t.d, x0=OBJ, x4=out, x5=16384, sp=STACK)
    assert get(m, out, "I") == (2,) and get(m, POS, "2I") == (2, 2)
    for j, data in enumerate((before, after)):
        assert get(m, out+4+j*28, "7I") == tuple(data[k] for k in (2, 3, 0, 1, 4, 5, 17))
    fresh(t)
    return len(samples), sum(samples), r.report, writes, stats


def audit(primary, vendor, other):
    board, reference = dual.inputs(primary, vendor, other)
    a = dual.balanced()
    a, b = (dual.isolated(primary[4096:], block) for block in (a, dual.subset(a, 15)))
    results = {}
    for name, raw, d in (("26B123", primary, 0), ("26D5036l", other, SHIFT)):
        code = raw[4096:]
        test = dual.Display(code, d, 0)
        cases = {}
        for ack, skip in product(range(2), repeat=2):
            t = dual.new_display(code, d, 0, board, reference, a)
            cases[ack, skip] = stopped(t, test, code, a, b, reference, ack, skip)
        assert len({v[2] for v in cases.values()}) == 1
        for skip in range(2):
            assert cases[0, skip][3:] == cases[1, skip][3:]
        assert cases[0, 0][3:] != cases[0, 1][3:]
        results[name] = cases
    assert results["26B123"] == results["26D5036l"]
    checks, rejected = (sum(a[k] for table in results.values() for a in table.values())
                        for k in (0, 1))
    print(f"PASS. 8 stop paths. {checks} independent snapshots, {rejected} active.")
    print("Two builds. 4 post-stop acceptances, 4 mode-skip refusals.")
    print("Five counters and both ordinary records agree in the two outcomes.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--apple", action="store_true")
    group.add_argument("--files", type=dual.Path)
    args = parser.parse_args()
    audit(*dual.files(args.files))
