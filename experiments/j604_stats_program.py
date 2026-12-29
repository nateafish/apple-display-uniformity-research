"""J604. Trace program_mems through the two statistics address ranges.

No firmware files, payloads or panel readings are written. All descriptor
material and all emulator output remain private to this process. The M3
consumer comparisons supply candidate RAM views, never a hardware selection.
"""
import argparse
from itertools import product
from pathlib import Path
from struct import unpack_from

from bcal_boot_order_static import slot
from bcal_isolation import META, N, OBJ, OUTPUT, STREAM, X, arm, get, put
import j604_dual_reload as dual
from j604_lec_zone_history import Rows
from j604_linux_output_reload import SHIFT, SHARED, STATS
from j604_lus_replay import PC
from j604_power_reply import paths
from j604_stats_windows import Mode, Windows, reference_words

DESC = META+0xb000
IMEM = OUTPUT+0x724000
SIZES = (0x8550, 0x9088)
ZERO = (0,)*35


def images(code, shift, m):
    """Resolve the two pinned segment lists into a private descriptor copy."""
    source = 0x879eb8 if shift else 0x874ad8
    output = []
    for index, size in enumerate(SIZES):
        length, table, count = unpack_from("<3Q", code, source+index*24)
        assert length == size and count == (6, 3)[index]
        array = DESC+0x100+0x100*index
        put(m, DESC+24*index, "QQQ", length, array, count)
        buf = bytearray()
        for i in range(count):
            ptr, n = unpack_from("<QQ", code, (table & 0xffffffff)+16*i)
            offset = ptr & 0xffffffff
            assert 0 < n <= size and offset+n <= len(code)
            assert bool(offset) == bool(ptr)
            if index == 1 and i == 0:
                assert ptr == 0 and n == 0x66a0
            put(m, array+16*i, "QQ", offset, n)
            buf.extend(code[offset:offset+n] if ptr else bytes(n))
        assert len(buf) == size
        output.append(bytes(buf))
    assert output[1][0x6334:0x63c0] == bytes(140)
    return output


class Load(Mode):
    def install_program(self):
        self.start_pc = 0x2b1bd0 if self.d else 0x2ae3dc
        self.t.at(0x2c6d50+self.d, self.start_program)
        self.t.at(0x2c6d54+self.d, self.loaded)

    def inputs(self, code, shared):
        m = self.m
        self.shared = shared
        slot(code, 0x879ef8 if self.d else 0x874b18, 0x40, self.start_pc, 0xbdba)
        assert get(m, OBJ+0x68, "Q") == (META,)
        table, = get(m, META, "Q")
        put(m, table+0x40, "Q", self.start_pc)
        put(m, META+0x10, "Q", DESC)
        put(m, META+0x20, "I", IMEM-OUTPUT)
        put(m, META+0x3c, "I", 2)
        assert get(m, META+0x28, "I") == (SHARED-OUTPUT,)
        self.expected = images(code, self.d, m)
        self.prior = get(m, STATS, "35I")
        self.loads = 0

    def start_program(self, m, pc, width, _):
        assert tuple(m.reg_read(X+i) for i in range(3)) == (META, STREAM, 0)
        assert m.reg_read(X+8) == self.start_pc
        assert get(m, STREAM+8, "II") == (0, SHIFT)
        assert get(m, STATS, "35I") == self.prior and self.prior != ZERO
        self.t.writes.clear()
        m.reg_write(arm.UC_ARM64_REG_LR, pc+width)
        m.reg_write(PC, self.start_pc)

    def loaded(self, m, pc, width, _):
        assert m.reg_read(X) == 0
        assert get(m, dual.ACTIVE, "B") == (0,)
        assert len(self.t.writes) == sum(SIZES)//4 == 17782
        expected = []
        for base, buf in zip((IMEM, SHARED), self.expected, strict=True):
            assert m.mem_read(base+SHIFT, len(buf)) == buf
            expected.extend(range(base+SHIFT, base+SHIFT+len(buf), 4))
        assert [a for a, _ in self.t.writes] == expected
        assert get(m, STATS+SHIFT, "35I") == ZERO
        assert get(m, STATS, "35I") == (ZERO if self.shared else self.prior)
        self.loads += 1


def trial(code, shift, getters, board, ref, group, old, new, shared):
    t = dual.new_display(code, shift, group, board, ref, old, Windows)
    m = t.m
    power = Load(t, getters)
    power.getter(code)
    t.second_window(shared)
    power.inputs(code, shared)
    t.power_off()
    assert power.offer(new, waiting=False) == 0
    power.open()
    power.mode_request(1)
    config = power.configure()
    t.zone_bytes(new[3], dual.BANK+SHIFT)
    power.mode_request(2)
    stores = power.enable(old)
    power.reply()
    assert power.loads == 1
    t.zone_bytes(new[3], dual.BANK+SHIFT)
    t.zone_bytes(old[3])
    assert t.lus(ref, 0x33) == {38: 260}
    lo, hi = (get(m, STATS+k, "35I") for k in (0, SHIFT))
    latest = reference_words(stores)
    assert latest == hi[:3]+lo[3:]
    assert lo == (latest if shared else power.prior)
    assert hi == (latest if shared else latest[:3]+ZERO[3:])
    assert [i for i in range(35) if latest[i] != power.prior[i]] == (
        [] if old is new else [0, 1])
    return config, stores, latest, lo, hi


def frame(rows, coeff, split):
    rows.init(15, coeff, 1, 1, split)
    return rows.frame(tuple((7919*i) & 0xffff for i in range(N)),
                      tuple(523*i for i in range(N)), 4)


def consume(rows, latest, low, high):
    # All inputs except coefficients match. These are separate hypotheses
    # about M3-visible RAM, not a way of selecting a window on hardware.
    for split in (20, 24):
        a, b, c = (frame(rows, view, split) for view in (latest, low, high))
        assert a[0] == b[0] == c[0] and a[1] == c[1]
        assert any(a[2]) and any(b[2]) and not any(c[2])
        if latest == low:
            assert a == b
        else:
            assert a[1] != b[1] and a[2] != b[2]


def compare(primary, other, board, ref, mini):
    a, b = (dual.isolated(primary[4096:], block) for block in (mini, dual.subset(mini, 15)))
    assert a[:3] == b[:3] and a[3] != b[3]
    results = {}
    for raw, shift in ((primary, 0), (other, dual.sources.D)):
        code, rows = raw[4096:], Rows(raw)
        getters = paths(code, shift)
        for group, previous, current in product((0, 2), (a, b), (a, b)):
            args = code, shift, getters, board, ref, group, previous, current
            combined = trial(*args, True)
            separate = trial(*args, False)
            assert combined[:3] == separate[:3]
            key = group, current is b
            assert results.setdefault(key, combined[:3]) == combined[:3]
            consume(rows, *separate[2:])


def audit(primary, vendor, other, saved=None):
    board, ref = dual.inputs(primary, vendor, other)
    compare(primary, other, board, ref, dual.balanced())
    print("PASS. 32 BLM loads, 17782 words per load, two firmware builds.")
    print("16 split views: a scalar-only view retains the aggregate but zeroes the history.")
    print("96 synthetic M3 frame replays. Hardware view not inferred.")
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
