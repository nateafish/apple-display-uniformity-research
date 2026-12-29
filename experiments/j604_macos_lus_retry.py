"""26D5036l J604. What survives an active rejection, then an independent retry?

All parser, backlight and lock objects are synthetic. No service, system
loader, hardware, request to sleep, user data or persistent output. Each
branch is a separate experiment. The retry is supplied, not automatic.
"""
from itertools import product

from bcal_isolation import OBJ, DATA, META, STACK, X, get, put, run
from j604_lus_replay import PC
from j604_macos_lus_state import (
    Current, D, NORMAL, arguments, cases, check_code, dual, observe,
    read, record, verify, verify_dcp, without_lus,
)
import j604_bcal_gate as gate

ACTIVE_REJECTION = 0x8000000b


def property_lock(d):
    """Bind the property path to the same display lock. No scheduler."""
    check_code(d, {
        0x336f38: "adrp x8, #0x8a2000", 0x336f3c: "add x8, x8, #0x1e0",
        0x337004: "str x22, [x19, #0x90]", 0x33869c: "ldr x8, [x19, #0x90]",
        0x3386a0: "ldr x8, [x8, #0x2768]", 0x3386ac: "bl #0x29cefc",
        0x29cf34: "casa x11, x10, [x19]", 0x29cf70: "bl #0x29cfd4",
        0x29cf9c: "casl x10, x8, [x19]", 0x29cfe8: "ldr x0, [x0, #0x6330]",
        0x29cffc: "mov x17, #0x9a8", 0x29d00c: "blraa x8, x16",
        0x2fc9d8: "b #0x2fc9dc",
        0x2d7c68: "strb wzr, [x0, #0x1d0]", 0x2d7c6c: "tbnz w9, #0, #0x2d7f28",
        0x2d6878: "ldrb w8, [x0, #0xc0]", 0x2d6888: "tbnz w8, #0, #0x2d69f4",
        0x1b7138: "tbz w0, #0, #0x1b7170", 0x1c7464: "cbz w0, #0x1c7470",
        0x1c746c: "bl #0x1b71b0", 0x2cb328: "strb w19, [x20, #0xc0]",
    })
    gate.slot(d, 0x880540, 0x9a8, 0x2fc9d4, 0xc83c)
    m = gate.Lab(d, extra=[0x337000, 0x338000, 0x29c000])
    service = gate.D+0x41000
    m.go(0x337004, 0x337008, x22=gate.D, x19=service)
    m.put(gate.THREAD, gate.T1)
    m.go(0x33869c, 0x3386ac, x19=service, sp=gate.D+0x64000)
    assert (m.reg(0), m.reg(1)) == (gate.L, gate.D)
    m.go(0x29cefc, 0x29cf70)
    assert m.state() == (gate.T1, 1) and m.reg(0) == gate.D
    outer = m.cpu.context_save()
    # A same-thread block may recurse. Between two such calls the outer
    # lock is still held, so an independent power worker still waits.
    for _ in range(2):
        inner = m.enter(gate.BLOCK, gate.T1)
        assert m.state() == (gate.T1, 2)
        m.leave(gate.BLOCK, gate.T1, inner)
        m.enter(gate.POWER, gate.T2, blocked=True)
        assert m.state() == (gate.T1, 1)
    m.cpu.context_restore(outer)
    m.put(gate.THREAD, gate.T1)
    m.go(0x29cf74, 0x29cfb8, x0=1)
    assert m.state() == (0, 0) and m.reg(0) == 1
    m.enter(gate.POWER, gate.T2)
    assert m.state() == (gate.T2, 1)
    print("PASS. Two nested gate calls retain the outer property lock between them.")


def stopped(t):
    # Selected stop branch with intervening device services modelled as done.
    assert get(t.m, dual.ACTIVE, "B") == (1,)
    put(t.m, OBJ+0x27f7e, "B", 0)
    run(t.m, 0x2cb168, 0x2cb21c, x0=OBJ, x2=0, sp=STACK)
    run(t.m, 0x2cb324, 0x2cb32c)
    assert get(t.m, dual.ACTIVE, "B") == (0,)


def refused(t, item):
    number, key, payload, samples = item
    assert get(t.m, dual.ACTIVE, 'B') == (1,)
    t.m.mem_write(DATA, payload)
    args = DATA+4096
    if number == 47:
        assert not key and len(payload) == 288 and len(samples) == 24192
        t.m.mem_write(args, samples+bytes(32768-len(samples)))
        extra = 0, 0, args, 32768
    else:
        assert (number, key, len(payload)) == (55, (0,), 76)
        put(t.m, args, 'Q', 0)
        extra = args, 1
    status = t.call(dual.SLOTS[number]+D, OBJ, DATA, *extra)
    assert status == ACTIVE_REJECTION and get(t.m, dual.ACTIVE, 'B') == (1,)
    return status


class Sequence(Current):
    def dispatch(self, m, pc, *_):
        if not get(self.target.m, dual.ACTIVE, "B")[0]:
            return super().dispatch(m, pc)
        item = record(m, *(m.reg_read(X+i) for i in range(5)))
        self.events.append((item, refused(self.target, item)))
        m.reg_write(X, 0)
        m.reg_write(PC, pc+4)

    def whole_active(self, mini):
        self.events.clear()
        self.m.mem_write(DATA, mini)
        assert self.call(NORMAL, META, DATA, len(mini)) == 1
        assert [(item[0], status) for item, status in self.events] == [
            (47, ACTIVE_REJECTION), (55, ACTIVE_REJECTION)]
        assert self.events[0][0][3] == mini[255:24447]
        assert not self.live and get(self.m, META+0x1768, "3Q") == (0, 0, 0)

def scenario(d, host, ref, group, newer, good, bad, initial, mini, a, first, retry):
    q = Sequence(d, group)
    q.board(newer, good, 1)
    t = q.target
    t.set_block(initial)
    t.writes.clear()
    t.call(0x2c3d40+D, OBJ, dual.STREAM)
    assert len(t.writes) == 35127
    t.static()
    t.zone_bytes(initial[3])
    t.prepare()
    assert not dual.pending(t.m) and len(q.live) == 260
    put(t.m, dual.ACTIVE, 'B', 1)
    if first == 'direct':
        refused(t, a)
        assert len(q.live) == 260
    else:
        q.whole_active(mini)
        assert not q.live
    assert t.m.mem_read(dual.WORK, dual.SIZE) == initial[3]
    assert get(t.m, dual.VALID, 'B') == (0,) and not dual.pending(t.m)
    stopped(t)
    assert get(t.m, dual.VALID, 'B') == (0,)
    assert t.lus(dual.reference_for(newer, good), 0x5a) == {38: 260}
    t.power_off()
    if retry == 'none':
        writes = t.static()
        assert len(writes) == 19954
        assert [v for p, v in writes if p == dual.CONTROL] == [0x111000]*2
        assert [v for p, v in writes if p == dual.BANK+0x2c4] == [13860]
        assert not any(dual.OFFSET <= p < dual.OFFSET+12*dual.N or
                       dual.GAIN <= p < dual.GAIN+40*dual.N for p, _ in writes)
        assert get(t.m, dual.VALID, 'B') == (0,)
        assert t.m.mem_read(dual.WORK, dual.SIZE) == initial[3]
        stats = t.prepare()
        assert read.sweep(t, host, ref, False) == 0
        return writes, stats

    lost = first == 'direct' and retry == 'whole'
    if retry == 'direct':
        t.set_block(a)
    else:
        q.parse(mini, bad if lost else [], 1)
    holes = {key for key in ref if len(key) == 4} if lost else set()
    assert t.m.mem_read(dual.WORK, dual.SIZE) == a[3]
    return observe(t, host, ref, a, holes)


def audit(v, k, d, primary, vendor, newer):
    verify(v)
    verify_dcp(d)
    property_lock(d)
    good, bad = cases(v, primary, vendor, newer)
    _, ref = read.capture.pair.parse(read.reference.reference(newer))
    host = read.Host(v, k)
    mini = dual.balanced()
    a, b = (dual.isolated(primary[4096:], raw) for raw in (mini, dual.subset(mini, 15)))
    for group in (0, 2):
        expected = {}
        for initial, first, retry in product((a, b), ('direct', 'whole'), ('none', 'direct', 'whole')):
            result = scenario(d, host, ref, group, newer, good, bad, initial, mini, a, first, retry)
            if retry == 'none':
                assert result == expected.setdefault('invalid', result)
            elif first == 'direct' and retry == 'whole':
                writes, stats = expected['recovered']
                assert result == (without_lus(writes), stats)
            else:
                assert result == expected.setdefault('recovered', result)
        x, y = expected['invalid'][1], expected['recovered'][1]
        assert [p for (p, u), (q, w) in zip(x, y, strict=True)
                if p != q or u != w] == [dual.STATS, dual.STATS+4]
        print(f"PASS. Group {group}, 12 independent rejection and retry cases.")
    print("After rejection both groups can be complete with invalid BCAL.")
    print("Only a later whole parse with retained nodes loses the 260 rows in this matrix.")


if __name__ == '__main__':
    folder = arguments()
    v, k, d = read.route.Images(), read.route.host.boot_image(), read.route.gate.image()
    read.route.check(v, k, d)
    audit(v, k, d, *read.inputs(folder))
