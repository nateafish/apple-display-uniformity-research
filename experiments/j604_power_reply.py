"""J604. Compare the host power reply with the internal BCAL read order.

Private emulation only. No kernel calls, messages, physical timing or display I/O.
Use selected instruction ranges, two synthetic threads and one display object.
Unmodelled services and normal returns are inputs. A wait is a separate case.
"""
import argparse
from pathlib import Path
from struct import iter_unpack

from bcal_boot_order_static import DCP_PARTS, cfg, mandatory, reachable, slot
from bcal_isolation import DATA, OBJ, SIZE, STACK, STREAM, WORK, X, arm, get, put, run
import j604_dual_reload as dual
from j604_linux_output_reload import assume
from j604_lus_replay import END, PC
import j604_split_updates as split

# Synthetic RAM for one display, its pipeline, command gate and two callers.
DISPLAY = OBJ+0x200000
PIPE, GATE = DISPLAY+0x10000, DISPLAY+0x30000
LOOP, LOCK = GATE+0x2000, GATE+0x2100
POWER, BLOCK = GATE+0xc000, GATE+0xd000
IN, OUT, MSG, PORT = (GATE+x for x in (0x4000, 0x4100, 0x5000, 0x5400))
ENTRY, SLOTS = GATE+0x6400, GATE+0x8900
SP_POWER, SP_BLOCK, SP_PIPE = STACK-0x4000, STACK-0x8000, STACK-0xa000
FILL = 0xaaaaaaaaaaaaaaaa


def paths(code, shift):
    """Check the outer order, allowing skipped callbacks and absent modules."""
    later = bool(shift)
    disp = 0x3830 if later else 0
    pipe = 0x4740 if later else 0
    start = 0x28f218 if later else 0x28b9e8
    stop = 0x291af4 if later else 0x28e2c0
    slot(code, 0x8a21e0 if later else 0x89cc20, 0x818, start, 0x2a95)
    slot(code, 0x87f1b0 if later else 0x879c30, 0x30, 0x32e60c+pipe, 0xc1aa)
    table = 0x87b408 if later else 0x875ea8
    for offset, target, label in ((0x48, 0x2cab2c, 0x1151), (0x40, split.CONFIG, 0x4e2c),
                                  (0x108, 0x2c6214, 0x79aa)):
        slot(code, table, offset, target+shift, label)
    outer = cfg(code, start, stop)
    # The power-up DART callback, if taken, precedes this module loop.
    mandatory(outer, start, 0x28cb20+disp, 0x28cac4+disp, 0x28cae4+disp, 0x28cb10+disp)
    mandatory(outer, 0x28c9b8+disp, 0x28cb20+disp, 0x28cac4+disp)
    assert reachable(outer, start, 0x28cb20+disp, omit=0x28c9b8+disp)
    loop = cfg(code, 0x32e60c+pipe, 0x32ef00+pipe)
    mandatory(loop, 0x32e60c+pipe, 0x32eb28+pipe, 0x32e7bc+pipe, 0x32e7c0+pipe)
    mandatory(loop, 0x32eb28+pipe, 0x32eeec+pipe, 0x32eb38+pipe, 0x32ecd0+pipe)
    # Exact unsigned-offset byte stores only. Wider writes and other address
    # calculations are outside this check. The nonzero store is in the wrapper.
    off = 0xf61 if later else 0xd99
    delta = 0x44d8 if later else 0
    parts = DCP_PARTS if later else ((0, 0x38820c),)
    stores = [lo+4*i for lo, hi in parts for i, (word,) in enumerate(iter_unpack("<I", code[lo:hi]))
              if word & 0xfffffc00 == 0x39000000 | (off << 10)]
    assert stores == [x+delta for x in (0x307354, 0x30746c, 0x307604)]
    # Following a successful loader and a statistics call, this path writes
    # the activity byte before returning to the enable caller.
    on = cfg(code, 0x2c6cc0+shift, 0x2c6eb4+shift)
    mandatory(on, 0x2c6dfc+shift, 0x2c6eb0+shift, 0x2c6e90+shift, 0x2c6e98+shift)
    return split.dispatch(code, shift)


class PowerReply:
    def __init__(self, t, getters):
        m, d = t.m, t.d
        self.t, self.m, self.d = t, m, d
        self.thread = 0x8a8088 if d else 0x8a2ac8
        self.enter = 0x1f26a8 if d else 0x1f101c
        self.service = 0x1ecf24 if d else 0x1eb9c0
        self.pipeline, self.mode = (0x4740, 0x44d8) if d else (0, 0)
        self.busy = PIPE+(0x3f61 if d else 0x3d99)
        self.seen = []
        split.fixtures(t, getters)
        for addr, pointer in (
            (DISPLAY, GATE+0x800), (DISPLAY+0x2768, GATE), (LOOP+0x10, LOCK),
            (0xb33050 if d else 0xb2d050, DISPLAY+0x10), (self.thread, POWER),
            (0x8a7dd0 if d else 0x8a2810, GATE+0x1800), (ENTRY+0x48, 0x2d37bc+d),
            (ENTRY+0x60, OBJ), (PIPE, GATE+0x9000), (PIPE+0x10, GATE+0xa000),
            (PIPE+0x90, DISPLAY), (PIPE+(0x3d98 if d else 0x3bd0), OBJ),
            (OBJ, SLOTS), (OBJ+8, PIPE+0x10), (OBJ+0xb8, GATE+0x7500),
        ):
            put(m, addr, "Q", pointer)
        put(m, SLOTS+0x40, "QQ", split.CONFIG+d, 0x2cab2c+d)
        put(m, GATE+0x10, "QQ", LOOP, DISPLAY)
        put(m, MSG+0x28, "QII", MSG+0x100, 32, 0)
        put(m, ENTRY+0x38, "I", 288)
        put(m, IN, "Q5B3B", 1, 0, 0, 0, 0, 0, 170, 170, 170)
        put(m, OUT, "Q", FILL)
        # Timer, trace, display availability, target and missing peripherals.
        assume(t, 0x1edd5c if d else 0x1ec844, 0)
        for site, value in ((0x2cab68, 0), (0x2cab74, 1), (0x2caca4, 0), (0x2cad4c, 5),
                            (0x2c6258, 1), (0x2c632c, 0), (0x2c6368, 0), (0x2c6398, 0),
                            (0x2c645c, 0), (0x2c648c, 0), (0x2c6d28, 0),
                            (0x2c6dec, 1), (0x2c6e90, 0)):
            assume(t, site+d, value)
        self.install_program()
        t.at(0x2cac98+d, lambda cpu, *_: cpu.reg_write(X+8, GATE+0xb000))
        # Panel initial-stage check. A reused pipe has +0x268 clear.
        assume(t, 0x32eaf0+self.pipeline, 1)
        # Trace and clock services, wakeup.
        for site, value in ((0x3072bc, 0), (0x3072e8, 1), (0x3072fc, 1),
                            (0x307478, 0), (0x307490, 0)):
            assume(t, site+self.mode, value)
        for site in (0x32ea68, 0x32eb28):
            t.at(site+self.pipeline, self.module)
        t.at(0x2d34e0+d, self.setter)
        m.ctl_flush_tb()

    def install_program(self):
        assume(self.t, 0x2c6d50+self.d, 0)

    def lock(self):
        return get(self.m, LOCK+8, "QI")

    def module(self, m, pc, width, _):
        target = m.reg_read(X+8)
        expected = 0x2cab2c if pc-self.pipeline == 0x32ea68 else split.CONFIG
        assert target == expected+self.d and m.reg_read(X) == OBJ
        assert self.lock() == (POWER, 1)
        self.seen.append(expected)
        m.reg_write(arm.UC_ARM64_REG_LR, pc+width)
        m.reg_write(PC, target)

    def setter(self, m, pc, width, _):
        target = m.reg_read(X+6)
        assert self.lock() == (BLOCK, 1) and target == 0x2d37bc+self.d
        assert m.reg_read(X) == OBJ
        m.reg_write(PC, target)

    def offer(self, request, *, waiting):
        """A waiting probe ends at the contention branch before the receiver."""
        m, d = self.m, self.d
        ctx = m.context_save()
        put(m, self.thread, "Q", BLOCK)
        m.mem_write(DATA, request[2])
        m.mem_write(DATA+4096, request[3]+bytes(32768-SIZE))
        stop = 0x2d34bc+d if waiting else END
        run(m, 0x2d3364+d, stop, sp=SP_BLOCK, lr=END, x0=ENTRY, x1=DATA, x2=288,
            x3=0, x4=0, x5=GATE, x6=DATA+4096, x7=32768)
        status = m.reg_read(X)
        assert self.lock() == ((POWER, 1) if waiting else (0, 0))
        put(m, self.thread, "Q", POWER)
        m.context_restore(ctx)
        if waiting:
            assert get(m, OUT, "Q") == (FILL,)
            assert get(m, dual.VALID, "B") == (1,)
            return None
        return status

    def open(self):
        m, d = self.m, self.d
        # Enter the 16-byte request, take the display lock and reach +0x818.
        run(m, self.enter, self.service, sp=SP_POWER, lr=END, x0=PORT, x1=MSG,
            x2=IN, x3=16, x4=OUT, x5=8)
        assert self.lock() == (POWER, 1) and m.reg_read(X) == DISPLAY
        args = get(m, m.reg_read(X+1), "5I")
        assert args == (1, 0, 0, 1, 257)
        self.ctx = m.context_save()
        # Software state update, with the selected request field as input.
        store = 0x28f918 if d else 0x28c0e8
        run(m, store, store+4, x24=args[3], x27=DISPLAY+(0x430c if d else 0x42bc))
        assert get(m, OUT, "Q") == (FILL,)

    def configure(self):
        m, p = self.m, self.pipeline
        assert get(m, PIPE+0x268, "B") == (0,)
        self.t.writes.clear()
        # Both module loops, selecting just the BLM in slot 22 of 41.
        run(m, 0x32ea34+p, 0x32eb3c+p, x19=PIPE, x20=STREAM, sp=SP_PIPE)
        assert self.seen == [0x2cab2c, split.CONFIG]
        assert len(self.t.writes) == 46681 and not dual.pending(m)
        assert get(m, dual.ACTIVE, "B") == (0,)
        return tuple(self.t.writes)

    def mode_request(self, target, busy=False):
        m, p, s = self.m, self.pipeline, self.mode
        state = PIPE+(0x3eb0 if s else 0x3ce8)
        assert (target, get(m, state, "I")[0]) in ((1, 0), (2, 1))
        assert get(m, self.busy, "B") == (0,)
        site = (0x32e7b0 if target == 1 else 0x32ecc4)+p
        if busy:
            # Counterfactual extra switch. Stop at the wait, without scheduling it.
            assert target == 2
            put(m, self.busy, "B", 1)
            run(m, site, 0x30730c+s, x19=PIPE, x20=STREAM, sp=SP_PIPE)
            assert (m.reg_read(X), m.reg_read(X+1)) == (GATE, self.busy)
            assert self.lock() == (POWER, 1)
            return
        run(m, site, 0x3073a8+s, x19=PIPE, x20=STREAM, sp=SP_PIPE)
        assert tuple(m.reg_read(X+i) for i in range(3)) == (PIPE, STREAM, target)
        assert get(m, self.busy, "B") == (1,)
        # Model a successful inner switch with its state store. No simulation of
        # the physical stream transition or the other devices it controls.
        ctx = m.context_save()
        self.commit_mode(target)
        m.context_restore(ctx)
        run(m, 0x3073ac+s, site+0x10, x0=0)
        assert get(m, state, "I") == (target,) and m.reg_read(X) == 0
        assert get(m, self.busy, "B") == (0,) and self.lock() == (POWER, 1)

    def commit_mode(self, target):
        store = 0x308244+self.mode
        run(self.m, store, store+4, x22=PIPE, x26=target)

    def enable(self, probe):
        m, d = self.m, self.d
        run(m, 0x2c6214+d, 0x2c6dfc+d, x0=OBJ, x1=STREAM, x2=1, sp=SP_PIPE, lr=END)
        assert (m.reg_read(X), m.reg_read(X+1)) == (OBJ, STREAM)
        assert get(m, dual.ACTIVE, "B") == (0,)
        self.offer(probe, waiting=True)
        ctx = m.context_save()
        # As in the dual reload test, replay the statistics subroutine's
        # selected 2D preparation range on its own stack, then finish enabling.
        prep = self.t.prepare()
        m.context_restore(ctx)
        assert get(m, dual.ACTIVE, "B") == (0,)
        self.offer(probe, waiting=True)
        run(m, 0x2c6e00+d, END)
        assert get(m, dual.ACTIVE, "B") == (1,)
        return prep

    def reply(self):
        m = self.m
        assert self.lock() == (POWER, 1) and get(m, OUT, "Q") == (FILL,)
        m.context_restore(self.ctx)
        # Supply normal completion of the outer display method. Both reply
        # words, unwinding the lock and the transport result are executed.
        run(m, self.service+4, END, x0=0)
        assert self.lock() == (0, 0) and m.reg_read(X) == 0
        assert get(m, OUT, "II") == (1, 0)


def trial(code, shift, getters, group, board, ref, a, b, order, busy=False):
    t = dual.new_display(code, shift, group, board, ref, a)
    power = PowerReply(t, getters)
    m = t.m
    t.power_off()
    for key in order:
        latest = a if key == "A" else b
        assert power.offer(latest, waiting=False) == 0
        assert m.mem_read(WORK, SIZE) == latest[3]
    probe = b if latest is a else a
    power.open()
    power.mode_request(1)
    power.offer(probe, waiting=True)
    image = power.configure()
    t.zone_bytes(latest[3])
    power.offer(probe, waiting=True)
    power.mode_request(2, busy)
    if busy:
        return
    power.offer(probe, waiting=True)
    preparation = power.enable(probe)
    power.offer(probe, waiting=True)
    power.reply()
    assert t.lus(ref, 0x55) == {38: 260}
    assert get(m, dual.VALID, "B") == (1,)
    assert m.mem_read(WORK, SIZE) == latest[3]
    t.zone_bytes(latest[3])
    # The post-reply call is independent of every earlier contention probe.
    assert power.offer(probe, waiting=False) == 0x8000000b
    assert get(m, dual.VALID, "B") == (0,)
    assert m.mem_read(WORK, SIZE) == latest[3] and not dual.pending(m)
    assert t.lus(ref, 0xaa) == {38: 260}
    t.zone_bytes(latest[3])
    return image, preparation


def compare(primary, other, board, reference, mini):
    a, b = (dual.isolated(primary[4096:], block) for block in (mini, dual.subset(mini, 15)))
    assert a[:3] == b[:3] and a[3] != b[3]
    by_group = {}
    for code, shift in ((primary[4096:], 0), (other[4096:], dual.sources.D)):
        getters = paths(code, shift)
        for group in (0, 2):
            args = code, shift, getters, group, board, reference, a, b
            first, second = (trial(*args, label) for label in ("A", "B"))
            assert trial(*args, "BA") == first
            assert trial(*args, "AB") == second
            trial(*args, "B", busy=True)
            assert first[0] != second[0] == split.zeroed(first[0])
            delta = [p for (p, v), (q, w) in zip(first[1], second[1], strict=True)
                     if (p, v) != (q, w)]
            assert sorted(delta) == [dual.STATS, dual.STATS+4]
            assert by_group.setdefault(group, (first, second)) == (first, second)


def audit(primary, vendor, other, saved=None):
    board, ref = dual.inputs(primary, vendor, other)
    compare(primary, other, board, ref, dual.balanced())
    print("PASS. 16 normal power replies after activation, 96 blocked probes.")
    print("Last pre-power block wins. Post-reply receiver rejects, clears valid.")
    print("4 separate busy cases stopped at the conditional wait before activation.")
    if saved is not None:
        compare(primary, other, board, ref, dual.read_blob(saved/"A-original.adcl"))
        print("Local comparison passed. No device or panel values emitted.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true", help="Pinned public files in memory")
    source.add_argument("--files", type=Path, help="Use saved inputs with no network access")
    parser.add_argument("--pair", type=Path, help="Optional local comparison directory")
    args = parser.parse_args()
    audit(*dual.files(args.files), args.pair)
