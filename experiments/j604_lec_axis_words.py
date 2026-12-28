"""Recover the 33 PZA axis words from synthetic, nonuniform BCAL grids.

Two pinned J604 DCPs. Model only the allocation result and private stream
memory. Unused-slot markers below are independent negative controls and
are never sent to any display, device service or operating system.
"""
from hashlib import sha256, sha384
from itertools import chain
from struct import pack, pack_into, unpack_from

import j604_lec_lac_replay as full
from bcal_isolation import (
    ALLOC, BANK, DATA, META, N, OBJ, OUTPUT, STACK, STREAM, WORK, X,
    get, put, run, uc,
)
from j604_lec_ah_report import main
from j604_lec_point_counts import Sandbox, SEED, SHAPES, VERSIONS, specimen
from j604_linux_prc_check import block

START = 0x4c8
LIMIT = 20646
# Descriptor offsets, object offsets, halfwords copied.
SLOTS = ((0xe4, 0x1a0, 6), (0xf2, 0x1ae, 5), (0xfe, 0x1ba, 6))
PARSERS = ((0x1b6278, 0x1b6544, 0x1b6584), (0x1b7304, 0x1b75d0, 0x1b7610))
TEST_AXES = ((1000, 3000, 6000, 10000, 12400, 15000),
             (2100, 4600, 7800, 11000, 12700),
             (400, 6700, 9000, 13200, 16800))


def reciprocal(a, b):
    if b <= a:
        return 0
    single, = unpack_from("<f", pack("<f", (1 << 26)/(b-a)))
    return int(single+0.5) & 0x3ffffff


def layout(axes, slots):
    a, b, c = axes
    def nodes(axis, n, pad):
        return tuple(axis)+(pad,)*(n-len(axis))

    def gaps(axis):
        return tuple(reciprocal(x, y) for x, y in zip(axis, axis[1:])) + (0,)*(6-len(axis))

    z = slots[2]
    # At exactly the last declared C knot the upper endpoint is LIMIT.
    # Other positions below the fifth read adjacent slots, even past count.
    last = tuple(reciprocal(z[i], LIMIT if i == len(c)-1 else z[i+1])
                 if i < 4 or i == len(c)-1 else 0 for i in range(5))
    return (len(a) | len(b) << 8 | len(c) << 16,
            *nodes(a, 6, 0x3fff), *gaps(a), *nodes(b, 6, 0x3fff),
            *nodes(c, 5, 0x7fff), *gaps(b), *last)


def request(axes, samples):
    prefix = full.fixture()[0][24:238]  # fixed synthetic v1 fields, no device source
    knot_count = sum(map(len, axes))
    header = pack(f"<3B{knot_count}H", *map(len, axes), *chain(*axes))
    return block(b"BCAL", 1, prefix+header+samples+bytes((-len(prefix)-len(header)) % 4))


class Axis:
    def __init__(self, raw, shift):
        self.shift = shift
        self.r = Sandbox(raw[4096:])
        self.m = m = self.r.m
        m.mem_map(BANK, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        put(m, OBJ+0x2485c, "II", 36, 56)
        put(m, OBJ+0x2486c, "I", 2800)
        put(m, OBJ+0x68, "Q", META)
        put(m, STREAM, "Q", OUTPUT)
        self.written = []
        m.hook_add(uc.UC_HOOK_MEM_WRITE, self.write, begin=BANK, end=BANK+4095)

    def write(self, cpu, kind, address, n, value, _):
        assert n == 4
        self.written.append(address-BANK)

    def parse(self, axes, samples, pattern):
        m = self.m
        child = request(axes, samples)
        a, b, c = PARSERS[bool(self.shift)]
        m.mem_write(STACK-0x1000, bytes([pattern])*0x1000)
        m.mem_write(DATA, child)
        m.mem_write(ALLOC, bytes(32768))
        put(m, META+0x18, "QQ", DATA+12, len(child)-12)
        run(m, a, b, sp=STACK, x0=META, x1=DATA)
        size = ((len(samples)+16383)//16384)*16384
        assert m.reg_read(X) == size
        run(m, b+4, c, x0=ALLOC)
        header = m.reg_read(X+1)
        assert (m.reg_read(X), m.reg_read(X+2)) == (47, 288)
        assert STACK-0x1000 <= header <= STACK-288
        assert get(m, header+0x10c, "IQI") == (size, ALLOC, N)
        assert m.mem_read(ALLOC, len(samples)) == samples
        for (src, _, width), axis in zip(SLOTS, axes, strict=True):
            assert get(m, header+src-2, "B") == (len(axis),)
            assert get(m, header+src, f"{width}H") == axis+(0,)*(width-len(axis))
        return bytes(m.mem_read(header, 288))

    def pack(self, header, axes, samples):
        m, k = self.m, self.shift
        m.mem_write(DATA, bytes(header))
        m.mem_write(ALLOC, samples)
        size, = unpack_from("<I", header, 0x10c)
        assert self.r.call(0x2d37bc+k, OBJ, DATA, 0, 0, ALLOC, size) == 0
        assert get(m, OBJ+0x1c8, "IIB") == (len(samples), N, 1)
        assert get(m, OBJ+0xc4, "H") == (LIMIT,)
        assert m.mem_read(WORK, len(samples)) == samples
        slots = []
        for src, dst, width in SLOTS:
            values = unpack_from(f"<{width}H", header, src)
            assert get(m, OBJ+dst, f"{width}H") == values
            slots.append(values)
        self.written.clear()
        run(m, 0x2c4e30+k, 0x2c51e0+k, x27=OBJ, x20=STREAM,
            x22=0x6b42c4, x21=OBJ+0xc4, sp=STACK)
        assert sorted(self.written) == list(range(START, 0x54c, 4))
        out = get(m, BANK+START, "33I")
        assert out == layout(axes, slots)
        return out


def choices(shape):
    return tuple(v[:n] for v, n in zip(TEST_AXES, shape, strict=True))


def markers(header, axes, selected):
    """Only for the isolated receiver. Leave counts and active knots alone."""
    out = bytearray(header)
    for i in selected:
        off, _, n = SLOTS[i]
        for j in range(len(axes[i]), n):
            pack_into("<H", out, off+2*j, 2000+500*j)
    return bytes(out)


def grid(raw):
    label, shift = VERSIONS[sha256(raw).hexdigest()]
    model = Axis(raw, shift)
    sizes = []
    for shape in SHAPES:
        axes, samples = choices(shape), specimen(shape)
        zero = model.parse(axes, samples, 0)
        dirty = model.parse(axes, samples, 0xa5)
        assert zero == dirty
        sizes.append(unpack_from("<I", zero, 0x10c)[0])
        original = model.pack(zero, axes, samples)
        for i in range(3):
            changed = model.pack(markers(zero, axes, [i]), axes, samples)
            if i in (0, 1):
                assert changed == original
            else:
                assert changed[:28] == original[:28]
        # Reparse after using markers. Check that copied slots are also restored.
        fresh = model.parse(axes, samples, 0x5a)
        assert fresh == zero and model.pack(fresh, axes, samples) == original
    assert (sizes.count(16384), sizes.count(32768)) == (9, 41)
    print(label, "50 geometries. 150 parses and 250 separate axis packs. All 33 words match.")


def complete(raw, vendor):
    assert sha256(raw).hexdigest() == full.REFERENCE and sha384(vendor).hexdigest() == full.VENDOR
    axes = choices(SEED)
    original = full.fixture()[0]
    model = full.Reload(raw[4096:], vendor, original, 0, 1)
    full.configure(model, tuple((j*73 % N) << 37 for j in range(N)))
    baseline = None
    direct = []

    def first_node(m, *args):
        direct.append(m.reg_read(X+13) & 0xffffffff)

    model.r.at(0x2c89f0, first_node)
    model.m.ctl_flush_tb()

    def compare(candidate, changed, unused=()):
        nonlocal baseline
        # Keep exactly the original synthetic grid. Replace only the declared knots.
        data = bytearray(original)
        pack_into("<7H", data, 24+214+3, *chain(*candidate))
        block_id, args, header, samples = full.isolated(raw[4096:], bytes(data))
        assert samples == original[255:-1]
        if unused:
            header = markers(header, candidate, unused)
        assert model.r.accept(block_id, args, header, samples)
        model.samples = samples
        direct.clear()
        trace, _ = full.full(model)
        assert direct == [0]*N
        assert len(trace) == 36507
        if baseline is None:
            baseline = trace
        assert all(p == q for (p, _), (q, _) in zip(baseline, trace, strict=True))
        different = [p-full.BASE for (p, v), (_, w) in zip(baseline, trace, strict=True) if v != w]
        assert sorted(different) == sorted(changed)
        words = dict(trace)
        assert words[full.BASE+16] & 0x3c == 0x3c
        slots = [unpack_from(f"<{n}H", header, p) for p, _, n in SLOTS]
        assert tuple(words[full.BASE+START+4*i] for i in range(33)) == layout(candidate, slots)

    compare(axes, [])
    expected = (
        ((0x4cc, 0x4e4), (0x4d0, 0x4e4, 0x4e8), (0x4d4, 0x4e8, 0x4ec), (0x4d8, 0x4ec)),
        ((0x4f8,),),
        ((0x510, 0x538), (0x514, 0x538, 0x53c)),
    )
    for i, row in enumerate(axes):
        for j in range(len(row)):
            changed = [list(xs) for xs in axes]
            changed[i][j] += 100
            compare(changed, expected[i][j])
    compare(axes, [], (0, 1))
    compare(axes, [0x540, 0x544], (2,))
    compare(axes, [])
    print("11 full passes. Seven single-knot changes, two unused-slot controls, restoration.")


def audit(raw, vendor=None):
    grid(raw)
    if vendor is not None:
        complete(raw, vendor)


if __name__ == "__main__":
    main(audit)
