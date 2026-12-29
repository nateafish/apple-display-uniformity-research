"""J604 26D5036l, local simulation only. Separate missing from rejected rows.

Replay native DCP vendor/ADCL parser segments and pass each request to an
independent instance of the native receiver. Feed real callback success or
failure back into the parser. Simulate a stopped backlight during receipt,
successful prerequisites, and an active display for the readback only. No
connection to the screen, power operations, live service or device storage.
"""
from collections import Counter

from bcal_boot_order_static import calls
from bcal_isolation import OBJ, META, STACK, DATA, X, get, put, run
from j604_lus_replay import END, PC, Sandbox
from j604_macos_lus_source import arguments, cases, dual, read, record, verify
from pza_timing_override import verify as check_code

D = dual.sources.D
VENDOR, AFTER_VENDOR, NORMAL = 0x2ff308, 0x2ff6a4, 0x1c4484
CONFIG, ROW = 0x1b7134, 0x1b725c
FEATURES = (0x1c5448, 0x1c56d4, 0x1c6224)
HANDLERS = {CONFIG: 55, ROW: 54, 0x1b7610: 47, 0x1b7d5c: 48, 0x1bb3ec: 70}
REJECT = 0x80000001


def verify_dcp(d):
    # The compiler shifts the relevant functions by different amounts.
    # Check the actual call sites in this build, not a single global delta.
    edges = {
        0x1b675c: [0x1c4680, 0x2ff4c4, 0x2ff5a4],
        0x1b6ef4: [0x1c5088, 0x2ff680],
        0x1b70a8: [0x1c7460, 0x2ff694],
        0x1b71b0: [0x1c746c, 0x2ff6a0],
        NORMAL: [0x2fcb4c, 0x2ff98c],
        0x1c6c40: [0x1c62c4],
    }
    assert calls(d, [(0x170000, 0x360000)], edges)[0] == edges
    assert d.startswith(b'ALSSSupported\0ACSSSupported\0', 0x843061)
    assert d.startswith(b'display-data-adcl\0IOMFB: reloading ADCl FDR data', 0x846962)
    check_code(d, {
        0x3239bc: "bl #0x1b5cd4", 0x3239c0: "str x0, [x19, #0x158]",
        0x3239f8: "str x0, [x19, #0x1c0]",
        0x2ff2b0: "ldr x20, [x19, #0x158]", 0x2ff2bc: "strb w0, [x8]",
        0x2ff680: "bl #0x1b6ef4", 0x2ff694: "bl #0x1b70a8", 0x2ff6a0: "bl #0x1b71b0",
        0x2fca2c: "adrp x22, #0x846000", 0x2fca30: "add x22, x22, #0x962",
        0x2fcb30: "ldr x8, [x19, #0x158]", 0x2fcb34: "mov w9, #0x1c7b",
        0x2fcb44: "strb w0, [x9]", 0x2fcb4c: "bl #0x1c4484",
        0x2ff970: "ldr x8, [x19, #0x158]", 0x2ff98c: "bl #0x1c4484",
        0x1c63a4: "mov w8, #0x1768", 0x1c63bc: "bl #0x2b144",
        **{pc: 'blraaz x9' if pc == CONFIG else 'blraaz x8'
           for pc in (*FEATURES, *HANDLERS)},
    })


def write_row(t, item):
    number, key, body, attachment = item
    assert number == 54 and len(key) == 4 and len(body) == 68 and not attachment
    assert get(t.m, dual.ACTIVE, "B") == (0,)
    put(t.m, DATA+4096, '4Q', *key)
    t.m.mem_write(DATA, body)
    return t.call(dual.SLOTS[54]+D, OBJ, DATA, DATA+4096, 4)


class Current(Sandbox):
    def __init__(self, d, group):
        super().__init__(d)
        self.target = dual.Display(d, D, group)
        self.events = []
        put(self.m, META, 'Q', END)
        for pc in (0x2ae54, 0x2b144, 0x30938):
            self.at(pc, self.current_service)
        for pc in FEATURES:
            self.at(pc, self.feature)
        for pc in HANDLERS:
            self.at(pc, self.dispatch)

    def external(self, *_):
        raise AssertionError("unexpected older-build service")

    def current_service(self, m, pc, n, context):
        super().external(m, pc-0xe0, n, context)

    def feature(self, m, pc, *_):
        m.reg_write(X, {0x843061: 1, 0x84306f: 0}[m.reg_read(X)])
        m.reg_write(PC, pc+4)

    def dispatch(self, m, pc, *_):
        item = record(m, *(m.reg_read(X+i) for i in range(5)))
        assert HANDLERS[pc] == item[0]
        if item[0] == 54:
            status = write_row(self.target, item)
        else:
            self.target.set_block(item)  # also checks the original return value
            status = 0
        self.events.append((item, status))
        m.reg_write(X, int(status == 0))
        m.reg_write(PC, pc+4)

    def board(self, vendor, good, flag):
        # DCP already has the outer file and a selected parser. Do not assume
        # that the running machine dispatched these two entries in this order.
        self.events.clear()
        self.m.mem_write(DATA, vendor[23:])
        put(self.m, META+0x1c7b, 'B', flag)
        put(self.m, STACK-1024+0x24, 'I', 0)
        run(self.m, VENDOR, AFTER_VENDOR, sp=STACK-1024, x20=META, x22=DATA, x0=len(vendor)-23)
        assert self.events == [(x, 0) for x in good] and len(self.live) == 260

    def parse(self, mini, bad, flag):
        self.events.clear()
        self.m.mem_write(DATA, mini)
        put(self.m, META+0x1c7b, 'B', flag)
        assert self.call(NORMAL, META, DATA, len(mini)) == 1
        assert not self.live and get(self.m, META+0x1768, "3Q") == (0, 0, 0)
        (item, status), *later = self.events
        assert (item[0], item[3], status) == (47, mini[255:24447], 0)
        assert later == [(r, 0 if r[0] == 55 else REJECT) for r in bad]

def without_lus(writes):
    # Differences for this event, with the independent LUS option selected.
    missing = set(range(dual.LUS, dual.LUS+800, 4))
    for lo, hi in ((0x153c, 0x1548), (0x1554, 0x157c), (0x15cc, 0x15f0), (0x1648, 0x164c)):
        missing.update(range(dual.BANK+lo, dual.BANK+hi, 4))
    assert len(missing) == 223
    assert Counter(a for a, _ in writes if a in missing) == Counter(missing)
    return tuple((a, value ^ (1 << 20) if a == dual.CONTROL else value)
                 for a, value in writes if a not in missing)


def observe(t, host, reference, sample, holes, baseline=None):
    assert get(t.m, dual.VALID, "B") == (1,)
    writes = t.static()
    t.zone_bytes(sample[3])
    statistics = t.prepare()
    missing = {k[-1] for k in holes}
    selected, = get(t.m, OBJ+0xb0, "I")
    lost = selected in missing
    for group in (0, 2):
        assert get(t.m, OBJ+0x348+72*group+0x46, "B") == (int(group not in missing),)
    assert [v for a, v in writes if a == dual.CONTROL] == [0x1103c if lost else 0x11103c]*2
    assert len(writes) == (46104 if lost else 46327)
    assert read.sweep(t, host, reference, selected == 2, holes) == len(holes)
    if baseline is not None:
        expected, stats = baseline
        assert writes == (without_lus(expected) if lost else expected)
        assert stats == statistics
    return writes, statistics


def series(d, host, reference, newer, good, bad, mini, sample, group, flag):
    q = Current(d, group)
    t = q.target
    q.board(newer, good, flag)
    t.set_block(sample)
    t.writes.clear()
    t.call(0x2c3d40+D, OBJ, dual.STREAM)
    assert len(t.writes) == 35127
    t.static()
    t.zone_bytes(sample[3])
    t.prepare()
    holes = {k for k in reference if len(k) == 4}
    assert len(holes) == 260
    assert read.sweep(t, host, reference, False) == 0

    # Single block, then the same block and only duplicate valid rows.
    t.power_off()
    t.set_block(sample)
    baseline = observe(t, host, reference, sample, set())
    t.power_off()
    t.set_block(sample)
    assert [write_row(t, row) for row in good[4:]] == [REJECT]*260
    observe(t, host, reference, sample, set(), baseline)

    # Same parser as the previous board entry, then another ordinary ADCL.
    t.power_off()
    q.parse(mini, bad, flag)
    observe(t, host, reference, sample, holes, baseline)
    t.power_off()
    q.parse(mini, [], flag)
    observe(t, host, reference, sample, holes, baseline)

    # The full vendor entry has all the fields required to rebuild both tables.
    t.power_off()
    q.board(newer, good, flag)
    observe(t, host, reference, sample, set(), baseline)

    # Both choices of active group, same single absent row. No direct mutation.
    t.power_off()
    t.set_block(good[3])
    assert good[3][:2] == (55, (2,))
    group2 = [row for row in good[4:] if row[1][3] == 2]
    assert len(group2) == 130 and group2[0][1] == (3, 9, 1, 2)
    for row in group2[1:]:
        t.set_block(row)
    t.set_block(sample)
    last = read.capture.pair.keys(reference[2,], 2)[-1]
    observe(t, host, reference, sample, {last}, baseline)
    t.power_off()
    t.set_block(group2[0])
    t.set_block(sample)
    observe(t, host, reference, sample, set(), baseline)
    return baseline


def audit(v, k, d, primary, vendor, newer):
    verify(v)
    verify_dcp(d)
    good, bad = cases(v, primary, vendor, newer)
    host = read.Host(v, k)
    _, reference = read.capture.pair.parse(read.reference.reference(newer))
    mini = dual.balanced()
    for group in (0, 2):
        controls = []
        for index, raw in enumerate((mini, dual.subset(mini, 15))):
            sample = dual.isolated(primary[4096:], raw)
            for flag in (0, 1):
                result = series(d, host, reference, newer, good, bad, raw, sample, group, flag)
                if flag:
                    assert controls[index] == result
                else:
                    controls.append(result)
        before, after = controls
        assert [p for (p, x), (q, y) in zip(before[1], after[1], strict=True)
                if p != q or x != y] == [dual.STATS, dual.STATS+4]
        assert [(p, x) for p, x in before[0] if not dual.OFFSET <= p < dual.OFFSET+12*dual.N] == [
            (p, x) for p, x in after[0] if not dual.OFFSET <= p < dual.OFFSET+12*dual.N]
        print(f"PASS. Group {group}, A/B, both input flags. 32 table sweeps, 262 requests each.")
    print("Same 260 row errors, zero or 260 holes. Block 47 alone preserved both states.")
    print("A single hole in group 2 suppressed 223 stores only when group 2 was selected.")


if __name__ == '__main__':
    folder = arguments()
    v, k, d = read.route.Images(), read.route.host.boot_image(), read.route.gate.image()
    read.route.check(v, k, d)
    audit(v, k, d, *read.inputs(folder))
