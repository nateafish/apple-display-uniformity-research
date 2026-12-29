"""J604. Track which stream offsets receive 35 backlight statistics.

Two private simulated memory layouts and synthetic frame inputs. The two
addresses may or may not share hardware state. No device access or firmware
modification. The selected M3 input layout is explicitly an experiment.
"""
import argparse
from ctypes import addressof, create_string_buffer
from itertools import product
from pathlib import Path

from bcal_boot_order_static import slot
from bcal_isolation import META, N, OBJ, OUTPUT, STACK, STREAM, X, get, put, run, uc
import j604_dual_reload as dual
from j604_lec_zone_history import Rows
from j604_linux_output_reload import SHIFT, SHARED, STATS
from j604_lus_replay import PC
from j604_power_reply import DISPLAY, GATE, PIPE, PowerReply, paths
from j604_split_updates import zeroed

RW = uc.UC_PROT_READ | uc.UC_PROT_WRITE
UNTUCHED = 0xa5a5a5a5
SIZE = 0x12000


class Windows(dual.Display):
    def install_capacity(self):
        # Let the actual bulk writer form its offset and bounds before
        # supplying the capacity of the two simulated address ranges.
        put(self.m, STREAM+0x20, "Q", META+0x3d00)
        put(self.m, META+0x3d00, "Q", META+0x3f00)
        self.at(0x1a3acc if self.d else 0x1a2a4c, self.room)

    def room(self, m, pc, width, _):
        begin, count = m.reg_read(X+22), m.reg_read(X+20)
        assert m.reg_read(X+21) == STREAM
        assert begin == get(m, STREAM+8, "I")[0]+m.reg_read(X+1)
        assert m.reg_read(X+19) == begin+4*count
        m.reg_write(X, SHIFT+0x7b6000)
        m.reg_write(PC, pc+width)

    def second_window(self, shared):
        m = self.m
        # Always separate the simulated output banks. Only the shared-memory
        # region used by the statistics is compared under both alias models.
        for base, n in ((OUTPUT+0x82000, 4096), (dual.BANK, dual.LENGTH),
                        (dual.LUS, 0x80000)):
            m.mem_map(base+SHIFT, n, RW)
        if shared:
            # The two virtual ranges are backed by one private RAM allocation.
            # Keep its owner alive at least as long as the emulator.
            m.stats_ram = create_string_buffer(bytes(m.mem_read(SHARED, SIZE)), SIZE)
            m.mem_unmap(SHARED, SIZE)
            for base in (SHARED, SHARED+SHIFT):
                m.mem_map_ptr(base, SIZE, RW, addressof(m.stats_ram))
        else:
            m.mem_map(SHARED+SHIFT, SIZE, RW)
            put(m, STATS+SHIFT, "35I", *([UNTUCHED]*35))
        m.hook_add(uc.UC_HOOK_MEM_WRITE, self.record, begin=OUTPUT+SHIFT,
                   end=SHARED+SHIFT+SIZE-1)
        m.ctl_flush_tb()

    def prepare(self):
        m = self.m
        offsets = get(m, STREAM+8, "II")
        if offsets == (0, 0):
            return super().prepare()
        assert offsets == (0, SHIFT) and get(m, STREAM+0x10, "QQ") == (0, 0)
        self.prepare_stores()
        # Three scalar stores, then three arrays of 11, 11 and 10. The
        # remaining four preparation words do not belong to the 35 coefficients.
        addresses = [STATS+SHIFT+4*i for i in range(3)]
        for first, length in ((14, 11), (3, 11), (25, 10)):
            addresses.extend(STATS+4*i for i in range(first, first+length))
        addresses.extend(SHARED+SHIFT+off for off in (0x36fc, 0x3704, 0x3700, 0x3708))
        assert [a for a, _ in self.writes] == addresses
        return tuple(self.writes)


class Mode(PowerReply):
    def commit_mode(self, target):
        # Execute the two original mode branches, not just their final current
        # mode store. External activity in the intervening gap is not modelled.
        m, s = self.m, self.mode
        run(m, 0x3077dc+s, 0x3077e0+s)
        run(m, 0x3078b4+s, 0x308248+s, x20=STREAM, x26=target, x22=PIPE)
        assert get(m, STREAM+8, "II") == (SHIFT if target == 1 else 0, SHIFT)

    def getter(self, code):
        # Verify the stream supplied by the shared fixture at the statistics
        # call. The active pipeline's secondary interface starts at +0x10.
        m, d = self.m, self.d
        first = 0x276784 if d else 0x273030
        last = 0x28e634 if d else 0x28ae10
        field = 0x520 if d else 0x518
        slot(code, 0x880540 if d else 0x87afb0, field, first, 0x2556)
        put(m, GATE+0xa000+field, "Q", first)
        run(m, 0x2c8684+d, 0x2c86a8+d, x20=OBJ)
        assert (m.reg_read(X), m.reg_read(X+8)) == (PIPE+0x10, first)
        slot(code, 0x8a21e0 if d else 0x89cc20, 0x8c8, last, 0xb749)
        put(m, GATE+0x800+0x8c8, "Q", last)
        put(m, DISPLAY+(0x6380 if d else 0x5f38), "Q", STREAM)
        run(m, first, first+0x24, x0=get(m, OBJ+8, "Q")[0], sp=STACK)
        assert (m.reg_read(X), m.reg_read(X+1)) == (DISPLAY, last)
        run(m, last, last+4)
        assert m.reg_read(X) == STREAM


def sample(code, shift, getters, board, ref, group, previous, active, shared):
    t = dual.new_display(code, shift, group, board, ref, previous, Windows)
    power = Mode(t, getters)
    m = t.m
    power.getter(code)
    t.second_window(shared)
    old = get(m, STATS, "35I")
    t.power_off()
    assert power.offer(active, waiting=False) == 0
    power.open()
    power.mode_request(1)
    config = power.configure()
    assert all(a >= OUTPUT+SHIFT for a, _ in config)
    t.zone_bytes(previous[3])
    t.zone_bytes(active[3], dual.BANK+SHIFT)
    power.mode_request(2)
    stores = power.enable(previous)
    power.reply()
    assert t.lus(ref, 0x5a) == {38: 260}
    t.zone_bytes(previous[3])
    t.zone_bytes(active[3], dual.BANK+SHIFT)
    lo, hi = (get(m, STATS+k, "35I") for k in (0, SHIFT))
    current = hi[:3]+lo[3:]
    assert lo == (current if shared else old)
    assert hi == (current if shared else current[:3]+(UNTUCHED,)*32)
    assert current == reference_words(stores)
    return tuple((addr-SHIFT, v) for addr, v in config), stores, old, current


def reference_words(stores):
    pairs = {a-(SHIFT if a >= OUTPUT+SHIFT else 0): v for a, v in stores}
    assert len(pairs) == 39
    return tuple(pairs[STATS+4*i] for i in range(35))

def history(rows, original, cleared, *, synthetic):
    # Give the microcontroller either set explicitly. Neither experiment
    # determines how a display maps the two ranges onto its own SRAM.
    words = tuple((7919*i) & 0xffff for i in range(N))
    levels = tuple(523*i for i in range(N))
    for split, expected in ((20, 408), (24, 402)):
        results = []
        for coeff in (original, cleared, original):
            rows.init(15, coeff, 1, 1, split)
            results.append(rows.frame(words, levels, 4))
        a, b, restored = results
        assert restored == a
        assert a[0] == b[0] and a[1] != b[1]
        changed = sum(x != y for x, y in zip(a[2], b[2], strict=True))
        assert changed > 0
        if synthetic:
            assert changed == expected


def compare(primary, other, board, ref, mini, *, synthetic):
    a, b = (dual.isolated(primary[4096:], block) for block in (mini, dual.subset(mini, 15)))
    assert a[:3] == b[:3] and a[3] != b[3]
    records = {}
    for raw, shift in ((primary, 0), (other, dual.sources.D)):
        code = raw[4096:]
        getters = paths(code, shift)
        rows = Rows(raw)
        for group in (0, 2):
            by_table = {}
            for shared, prior, current in product((False, True), ("A", "B"), ("A", "B")):
                tables = {"A": a, "B": b}
                image, stores, old, written = sample(
                    code, shift, getters, board, ref, group, tables[prior], tables[current], shared)
                # Full prior contents, all 46,681 configuration writes and the
                # 39 preparation writes are compared between layouts and builds.
                result = (image, stores, written)
                assert by_table.setdefault(current, result) == result
                assert records.setdefault((group, current), result) == result
                assert old == by_table[prior][2]
                assert [i for i in range(35) if written[i] != old[i]] == (
                    [] if prior == current else [0, 1])
            original, cleared = by_table["A"], by_table["B"]
            assert original[0] != cleared[0] == zeroed(original[0])
            changed = [(p, q) for (p, v), (q, w) in zip(original[1], cleared[1], strict=True)
                       if (p, v) != (q, w)]
            assert changed == [(STATS+SHIFT+i, STATS+SHIFT+i) for i in (0, 4)]
            history(rows, original[2], cleared[2], synthetic=synthetic)


def audit(primary, vendor, other, saved=None):
    board, ref = dual.inputs(primary, vendor, other)
    compare(primary, other, board, ref, dual.balanced(), synthetic=True)
    print("PASS. Two DCP builds, two group settings, two mappings, four orders = 32 trials.")
    print("Three scalar coefficients at +16 MiB, 32 array words at +0. Only scalars 1 and 2 differ.")
    print("Synthetic history differs at 408 or 402 positions for the two row partitions.")
    if saved is not None:
        compare(primary, other, board, ref, dual.read_blob(saved/"A-original.adcl"), synthetic=False)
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
