"""J604 26B123 / 26D5036l. Replay a retained or replaced BCAL in private RAM.

These tests start at DCP block callbacks with synthetic lifecycle events.
No driver, power request, hardware readback, live IPC or firmware changes.
The optional local comparison emits only a pass indication.
"""

import argparse
from collections import Counter
from hashlib import sha256, sha384
from itertools import product
from pathlib import Path
from struct import unpack_from

import numpy as np

from bcal_isolation import (
    BANK, DATA, GROUPS, LENGTH, META, N, OBJ, OUTPUT, SIZE, STACK, STREAM, WORK,
    expected, get, put, run, uc,
)
import j604_lec_blts_sources as sources
from j604_lec_columns import read_blob, subset
from j604_lec_statistics_path import balanced
from j604_linux_lus_check import REFERENCE, VENDOR, apple, groups
from j604_linux_output_only import isolated
from j604_linux_output_reload import LUS, SHARED, STATS, assume
from j604_linux_statistics import capacity, pending
from j604_lus_replay import PC, Parser, Sandbox

OFFSET, GAIN = BANK+0x4800, BANK+0xcb40
CONTROL = BANK+0x10
VALID, ACTIVE = OBJ+0x1d0, OBJ+0xc0
SLOTS = {47: 0x2d37bc, 48: 0x2d11e8, 70: 0x2cde88, 55: 0x2d23d0, 54: 0x2d2d3c}
GET = {55: 0x2d2640, 54: 0x2d2f8c}


class Display(Sandbox):
    """Fixed missing display-service replies, original block and pack functions."""

    def __init__(self, code, shift, group):
        super().__init__(code)
        self.d = shift
        m = self.m
        if shift:
            for pc in (0x2ad74, 0x2b064, 0x30858):
                self.at(pc+0xe0, self.new_external)
        self.install_capacity()
        for base, size in ((BANK, LENGTH), (SHARED, 0x12000), (LUS, 0x80000)):
            m.mem_map(base, size, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        put(m, OBJ+0x2485c, "II", 36, 56)
        put(m, OBJ+0x2486c, "I", 2800)
        put(m, OBJ+8, "Q", META)
        put(m, META, "Q", META+0x1000)
        put(m, OBJ+0x68, "Q", META)
        put(m, META+0x28, "I", SHARED-OUTPUT)
        put(m, STREAM, "Q", OUTPUT)
        put(m, OBJ+0xb0, "I", group)
        put(m, OBJ+0xa0, "B", 0x20)
        for pc in (0x2d2f54, 0x2d2f80):
            self.at(pc+shift, lambda m, pc, *_: m.reg_write(PC, pc+4))
        for pc, value in ((0x2cded0, 1), (0x2c3570, 1), (0x2c4130, 3024),
                          (0x2c415c, 1964), (0x2c480c, 0), (0x2c5598, 1),
                          (0x2cb068, 1), (0x2c86a8, STREAM), (0x2c8da8, 5),
                          (0x2c8e3c, 1)):
            assume(self, pc+shift, value)
        self.writes = []
        m.hook_add(uc.UC_HOOK_MEM_WRITE, self.record, begin=OUTPUT, end=SHARED+0x11fff)
        self.calls = []
        for pc in (0x2c3d84, 0x2c4910, 0x2c5550, 0x2cb020):
            self.at(pc+shift, self.enter)

    def install_capacity(self):
        if self.d:
            self.at(0x1a3aa8, sources.staged.capacity)
        else:
            self.at(0x1a2a18, capacity)

    def new_external(self, m, pc, n, context):
        super().external(m, pc-0xe0, n, context)

    def record(self, m, op, addr, width, value, context):
        assert width == 4
        self.writes.append((addr, value & 0xffffffff))

    def enter(self, m, pc, *_):
        self.calls.append(pc-self.d)

    def set_block(self, request, *, active=False):
        block, key, payload, samples = request
        m = self.m
        put(m, ACTIVE, "B", int(active))
        m.mem_write(DATA, payload)
        args = DATA+4096
        if block == 47:
            assert len(samples) == SIZE and len(payload) == 288
            before = bytes(m.mem_read(WORK, SIZE))
            m.mem_write(args, samples+bytes(32768-SIZE))
            status = self.call(SLOTS[block]+self.d, OBJ, DATA, 0, 0, args, 32768)
            assert status == (0x8000000b if active else 0)
            assert get(m, VALID, "B") == (int(not active),)
            assert m.mem_read(WORK, SIZE) == (before if active else samples)
            if not active:
                assert pending(m)
        elif block in GET:
            put(m, args, f"{len(key)}Q", *key)
            assert self.call(SLOTS[block]+self.d, OBJ, DATA, args, len(key)) == 0
        else:
            assert block in (48, 70)
            assert self.call(SLOTS[block]+self.d, OBJ, DATA, 0, 0, 0, 0) == 0
        put(m, ACTIVE, "B", 0)

    def get_block(self, block, key, fill):
        m = self.m
        size = {55: 76, 54: 68}[block]
        m.mem_write(DATA, bytes([fill])*size)
        put(m, DATA+4096, f"{len(key)}Q", *key)
        status = self.call(GET[block]+self.d, OBJ, DATA, DATA+4096, len(key))
        assert status == 0 and get(m, DATA, "I") == (1,)
        n = 74
        if block == 54:
            count, = get(m, DATA+4, "I")
            assert 0 < count <= 20
            n = 8+3*count
        assert m.mem_read(DATA+n, size-n) == bytes([fill])*(size-n)
        return bytes(m.mem_read(DATA, n))

    def lus(self, reference, fill):
        rows = {}
        for g in (0, 2):
            header = self.get_block(55, (g,), fill)
            assert header == reference[g][:74]
            values = unpack_from("<I10I10H2B4H", header)
            assert values[-4:] == (10, 9, 2, 4)
            for z, width in enumerate((9, 4)):
                for i, j in product(range(width), range(10)):
                    key = values[11+i], values[1+j], values[21+z], g
                    assert key not in rows
                    row = self.get_block(54, key, fill)
                    assert row == reference[key][:len(row)]
                    rows[key] = row
        assert len(rows) == 260
        return Counter(map(len, rows.values()))

    def prepare(self):
        # Both 2D decisions are true. Keep the board block 70 unchanged.
        self.m.mem_write(STATS, bytes([0xab])*140)
        self.prepare_stores()
        assert sorted(a for a, _ in self.writes if STATS <= a < STATS+140) == list(
            range(STATS, STATS+140, 4))
        return tuple(self.writes)

    def prepare_stores(self):
        m, d = self.m, self.d
        assert get(m, sources.CACHE, "B") == (1,)
        put(m, STACK+32, "Q", sources.STATE)
        divisor, numerator = get(m, OBJ+0xd0, "2H")
        put(m, STACK+0x1c, "I", divisor)
        self.writes.clear()
        run(m, 0x2c8678+d, 0x2c8f6c+d, x0=1, x19=STREAM, x20=OBJ,
            x24=numerator, sp=STACK)
        assert len(self.writes) == 39

    def power_off(self):
        # Enter just after the positive eligibility reply. This prefix sets
        # the pending flags, not the physical power state or activity input.
        m, d = self.m, self.d
        assert not pending(m)
        self.writes.clear()
        run(m, 0x2d3d64+d, 0x2d3de4+d, x0=1, x19=OBJ, x20=STREAM, sp=STACK)
        assert pending(m) and len(self.writes) == 1
        return self.writes[0]

    def static(self):
        m, d = self.m, self.d
        self.writes.clear()
        self.calls.clear()
        run(m, 0x2caf14+d, 0x2caf5c+d, x19=OBJ, x20=STREAM, sp=STACK)
        assert not pending(m)
        return tuple(self.writes)

    def zone_bytes(self, samples, bank=BANK):
        m = self.m
        grid = np.frombuffer(samples, "<i2").reshape(N, 6)
        for offset, stride, start, stop, bits in GROUPS:
            want = expected(grid[:, start:stop], bits, stride).tobytes()
            assert m.mem_read(bank+offset, len(want)) == want

    def cycle(self, reference, received, *, update=None, fill=None):
        m = self.m
        valid = bool(get(m, VALID, "B")[0])
        off = self.power_off()
        assert get(m, VALID, "B") == (int(valid),)
        if fill is not None:
            # Discard BOTH previous output banks, leaving the source intact.
            for base, size in ((OFFSET, N*12), (GAIN, N*40)):
                m.mem_write(base, bytes([fill])*size)
        if update is not None:
            self.set_block(update)
            valid = True
        assert get(m, VALID, "B") == (int(valid),)
        assert m.mem_read(WORK, SIZE) == received
        writes = self.static()
        assert self.calls == [0x2c3d84, 0x2c4910, 0x2cb020, 0x2c5550]
        assert len(writes) == (46327 if valid else 19954)
        assert [v for a, v in writes if a == CONTROL] == [0x11103c if valid else 0x111000]*2
        assert [v for a, v in writes if a == BANK+0x2c4] == [20646 if valid else 13860]
        for base, size in ((OFFSET, N*12), (GAIN, N*40)):
            where = [a for a, _ in writes if base <= a < base+size]
            assert where == (list(range(base, base+size, 4)) if valid else [])
            if not valid and fill is not None:
                assert m.mem_read(base, size) == bytes([fill])*size
        if valid:
            assert [v for a, v in writes if a == BANK+0x4c8] == [0x020104]
            self.zone_bytes(received)
        stat = self.prepare()
        assert self.lus(reference, 0 if fill is None else fill) == {38: 260}
        assert m.mem_read(WORK, SIZE) == received
        return off, writes, stat


def reference_for(vendor, board):
    by_group = groups(vendor)
    axes = {g: [sorted(set(a)) for a in zip(*rows)] for g, rows in by_group.items()}
    reference = {}
    for block, key, body, _ in board:
        if block == 55:
            reference[key[0]] = body
        elif block == 54:
            i, j, z, g = key
            x, y, u = axes[g]
            reference[x[i], y[j], u[z], g] = body
    assert len(reference) == 262
    for g in (0, 2):
        assert {k[:3] for k in reference if isinstance(k, tuple) and k[3] == g} == set(by_group[g])
    return reference


def new_display(code, d, group, board, reference, a, display_type=Display):
    t = display_type(code, d, group)
    for request in board:
        t.set_block(request)
    t.set_block(a)
    assert t.lus(reference, 0x55) == {38: 260}
    t.writes.clear()
    t.call(0x2c3d40+d, OBJ, STREAM)
    assert len(t.writes) == 35127
    t.static()
    t.zone_bytes(a[3])
    t.prepare()
    return t


def treatment(code, d, group, board, reference, a, b):
    t = new_display(code, d, group, board, reference, a)
    m = t.m
    header = m.mem_read(OBJ+0xc4, 0x1d0-0xc4)
    cache = m.mem_read(sources.CACHE, 124)

    counts = Counter()

    def step(sample, update=None, fill=None):
        out = t.cycle(reference, sample[3], update=update, fill=fill)
        counts[len(out[1])] += 1
        assert m.mem_read(OBJ+0xc4, len(header)) == header
        assert m.mem_read(sources.CACHE, len(cache)) == cache
        return out

    original = step(a)
    assert step(a, a, 0x55) == original
    changed = step(b, b)
    assert original[0] == changed[0]
    assert [p for p, _ in original[1]] == [p for p, _ in changed[1]]
    expected_zone = tuple((p, 0 if OFFSET <= p < OFFSET+SIZE else v)
                          for p, v in original[1])
    assert expected_zone == changed[1] and changed[1] != original[1]
    assert [p for p, _ in original[2]] == [p for p, _ in changed[2]]
    assert sorted(p for (p, v), (_, w) in zip(original[2], changed[2], strict=True)
                  if v != w) == [STATS, STATS+4]

    # One initial B, then ten reconfigurations without any further submission.
    # Reset the two destination banks on alternating passes. This is a test of
    # reconstruction, not an assertion that a real sleep clears those banks.
    for i in range(10):
        assert step(b, fill=(None, 0x5a, 0xc3, 0)[i % 4]) == changed
    for fill in (None, 0x33):
        assert step(b, b, fill) == changed

    assert step(a, a, 0x77) == original
    assert step(a) == original
    # After an independent A and another reload, try a new B on the same object.
    assert step(b, b, 0x33) == changed
    t.set_block(a, active=True)
    rejected = step(b, fill=0x9b)
    assert step(b, fill=0x3c) == rejected
    assert step(a, a, 0x5a) == original
    # Rejecting B over A gives the same new stores despite different old data.
    t.set_block(b, active=True)
    assert step(a, fill=0xf0) == rejected
    assert step(a, a) == original
    assert counts == {46327: 20, 19954: 3}
    return original, changed, rejected


def inputs(primary, vendor, other):
    assert sha256(primary).hexdigest() == REFERENCE
    assert sha384(vendor).hexdigest() == VENDOR
    assert sha256(other).hexdigest() == sources.staged.STAGED
    parser = Parser(primary[4096:])
    parser.entire_vendor(vendor)
    board = parser.requests
    assert [r[0] for r in board] == [48, 70, 55, 55]+[54]*260
    return board, reference_for(vendor, board)


def compare(primary, other, board, reference, mini):
    # Give both builds exactly the same 26B123 parser results. Verify the
    # second build's own BCAL parsing independently before doing so.
    a, b = (isolated(primary[4096:], block) for block in (mini, subset(mini, 15)))
    assert a[:3] == b[:3] and a[3] != b[3]
    for req, block in ((a, mini), (b, subset(mini, 15))):
        second, _, _ = sources.staged.receiver(other[4096:], block)
        assert second.m.mem_read(WORK, SIZE) == req[3]
    for group in (0, 2):
        left = treatment(primary[4096:], 0, group, board, reference, a, b)
        right = treatment(other[4096:], sources.D, group, board, reference, a, b)
        assert left == right


def audit(primary, vendor, other, saved=None):
    board, reference = inputs(primary, vendor, other)
    compare(primary, other, board, reference, balanced())
    print("PASS. Two DCP builds, two group selections, 23 reloads per combination.")
    print("One B + ten unsent cycles match repeated B. A restores all compared writes.")
    print("Each valid reload: 46327 configuration stores, 39 preparation stores, 262 queries.")
    if saved is not None:
        compare(primary, other, board, reference, read_blob(saved/"A-original.adcl"))
        print("Local pair replay passed. No panel-specific values emitted.")


def files(directory):
    from j604_lec_ah_windows import image
    from j604_lec_sampling_suite import read_source

    if directory:
        return ((directory/"26B123.dcp").read_bytes(), (directory/"26B123.dven").read_bytes(),
                image("t8132dcp.im4p", directory))
    primary, vendor = read_source("26B123", apple)
    other = read_source("t8132dcp.im4p", image, "t8132dcp.im4p", None)
    return primary, vendor, other


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true", help="Pinned public files in memory")
    source.add_argument("--files", type=Path, help="Use saved inputs without network access")
    parser.add_argument("--pair", type=Path, help="Optional local first-knot example directory")
    args = parser.parse_args()
    audit(*files(args.files), args.pair)
