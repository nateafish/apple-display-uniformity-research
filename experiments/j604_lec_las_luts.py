"""Trace LAS LUT generation and its two readiness bytes using pinned DCP code.

Only synthetic inputs and built-in presets. No output device, live request,
per-panel data, or emulation of the hardware calculation.
"""
from hashlib import sha256
from itertools import product
from struct import pack, unpack, iter_unpack

from bcal_isolation import ALLOC, DATA, META, OBJ, OUTPUT, STACK, STREAM, X, arm, get, put, run, uc
from j604_lec_writeback_rows import REFERENCE, main

TEMP, RECIP, POWER = 0x6b51d0, 0x6b52d4, 0x6b52d8
BASE, CTRL, READY = 0x6b4000, 0x6b4010, OBJ+0x2be70
PRESET = (35.0, 1.0, 1.0, 12084)


def single(x):
    return unpack("<f", pack("<f", x))[0]


def expected(lo, hi, params):
    ref, base, gamma, scale = params
    a = tuple(int(32*base**((ref-(lo+(hi-lo)*i/64))/10)+0.5) for i in range(65))
    b = tuple(min(127, int(32*(i/64)**gamma+0.5)) for i in range(129))
    return a, int(single(2**45/scale)+0.5), b


def callers(d, target):
    return tuple(pc*4 for pc, (v,) in enumerate(iter_unpack("<I", d[:0x380000]))
                 if v >> 26 == 0x25 and (pc+(v & 0x3ffffff)) % (1 << 26) == target//4)


class Luts:
    def __init__(self, raw):
        old = sha256(raw).hexdigest() == REFERENCE
        self.shift = 0x4490 if old else 0
        self.entry = 0x2ad650 if old else 0x2b0e44
        d = raw[4096:]
        assert callers(d, self.entry) == tuple(
            p-self.shift for p in (0x2d0944, 0x2d3be8, 0x2d69e4))
        assert d.count(b"write_las_luts\0") == 1
        m = self.m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        m.ctl_set_cpu_model(arm.UC_CPU_ARM64_MAX)
        m.mem_map(0, 0x410000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.mem_write(0, d[:0x410000])
        for p, n in ((OBJ, 0xc0000), (OUTPUT, 4096), (OUTPUT+BASE, 0x70000)):
            m.mem_map(p, n, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        put(m, OBJ+0xa8, "Q", META)
        put(m, OBJ+0x68, "Q", ALLOC)
        put(m, STREAM, "Q", OUTPUT)
        put(m, OBJ+0x2485c, "II", 36, 56)
        self.calls = []
        self.writes = []
        m.hook_add(uc.UC_HOOK_CODE, lambda m, p, n, _: self.calls.append(p),
                   begin=self.entry, end=self.entry)
        m.hook_add(uc.UC_HOOK_MEM_WRITE, lambda m, k, p, n, v, _: self.writes.append((p-OUTPUT, n, v)),
                   begin=OUTPUT+BASE, end=OUTPUT+BASE+0x70000-1)
        # The diagnostic builds a string pointer. Stop before any logging.
        self.part(0x2c83cc, 0x2c83f4, sp=STACK)
        assert d.startswith(b"write_las_luts\0", get(m, STACK, "Q")[0])

    def part(self, start, end, **kw):
        run(self.m, start-self.shift, end-self.shift, **kw)

    def read(self):
        return get(self.m, META+0x4c, "65I"), get(self.m, META+0x354, "I")[0], get(
            self.m, META+0x150, "129I")

    def builtin(self, target):
        m = self.m
        m.mem_write(META, bytes(0x800))
        self.calls.clear()
        self.part(0x2d090c, 0x2d0948, x19=OBJ, x0=target, sp=STACK)
        assert self.calls == [self.entry] and get(m, META+0x358, "B") == (3,)
        assert get(m, META+0x3c, "fffI") == PRESET
        assert self.read() == expected(0, 0, PRESET)

    def endpoints(self, slot, knots):
        # Use the original descriptor copy and endpoint check, without the
        # intervening row allocation. The middle knots are distinct markers.
        assert 1 <= len(knots) <= 10 and slot in (0, 1, 2)
        m = self.m
        put(m, DATA+4, "10I", *[k << 16 for k in knots], *([0]*(10-len(knots))))
        put(m, DATA+0x42, "4H", len(knots), 2, 1, 1)
        self.part(0x2d68e8, 0x2d6964, x19=OBJ, x20=DATA, x21=slot)
        assert m.reg_read(X+21) == OBJ+0x348+72*slot
        ends = knots[0] << 16, knots[-1] << 16
        changed = ends != get(m, META+0x34, "II")
        self.calls.clear()
        self.part(0x2d69a8, 0x2d69e8, sp=STACK)
        assert self.calls == [self.entry]*int(changed)
        assert get(m, META+0x34, "II") == ends
        params = get(m, META+0x3c, "fffI")
        assert self.read() == expected(knots[0], knots[-1], params)
        return changed

    def emit(self, valid, allocated, present, lac):
        m = self.m
        put(m, OBJ+0x1d0, "B", valid)
        put(m, OBJ+0xa0, "B", 16)
        put(m, OBJ+0xa8, "Q", META if present else 0)
        put(m, READY, "B", 0)
        if allocated:
            self.part(0x2c7eac, 0x2c7ee4, x0=OBJ)
            self.part(0x2c7ef4, 0x2c7efc)
            # Supply an allocation success result. No external allocation.
            self.part(0x2c7f30, 0x2c7fc8, x0=0, sp=STACK)
            assert get(m, READY-8, "IIB") == (4608, 128, 1)
        self.part(0x2c824c, 0x2c82e0, x0=OBJ, x1=STREAM, sp=STACK)
        assert m.reg_read(X+26) == READY+8
        self.writes.clear()
        self.part(0x2c83bc, 0x2c8530)
        a, scale, b = self.read()
        rows = [(TEMP+4*i, 4, v & 1023) for i, v in enumerate(a)]
        rows += [(POWER+4*i, 4, v & 127) for i, v in enumerate(b)]
        rows += [(RECIP, 4, scale)]
        assert self.writes == (rows if present else [])
        assert get(m, READY+8, "B") == (present,)
        # Separate return from write_lac_cfgs and a common prior shared word.
        self.part(0x2c8534, 0x2c8564, x0=lac)
        assert self.writes[-1] == (CTRL, 4, 0x11000 | valid*60 | lac*64)
        self.part(0x2cb880, 0x2cb888)
        assert m.reg_read(X+24) == READY
        self.part(0x2cbb50, 0x2cbc04, x23=0x89400)
        assert get(m, OUTPUT+0xc34, "I") == (0x89400 | (present & allocated) << 8,)
        put(m, OBJ+0xa8, "Q", META)
        return tuple(self.writes[:-1])


def audit(raw):
    c = Luts(raw)
    for target in range(4, 9):
        c.builtin(target)
    for slot in range(3):
        c.builtin(5)
        assert c.endpoints(slot, (15, 33, 55))
        assert not c.endpoints(slot, (15, 42, 55))
        assert c.endpoints(slot, (10, 42, 50))
        assert c.read() == ((32,)*65, 2911649536, tuple((i+1)//2 for i in range(129)))
    for params in (PRESET, (35, 2, 1, 12084), (35, 1, 2, 12084),
                   (35, 1, 1, 16384), (35, 2, 2, 16384)):
        put(c.m, META+0x3c, "fffI", *params)
        assert c.endpoints(1, (15, 33, 55))
        assert not c.endpoints(1, (15, 30, 55))
        first = c.read()
        assert c.endpoints(2, (10, 42, 50))
        second = c.read()
        assert first[1:] == second[1:]
        assert (first[0] == second[0]) == (params[1] == 1)
        observed = set()
        for args in product(range(2), repeat=4):
            values = c.emit(*args)
            if values:
                observed.add(values)
        assert len(observed) == 1
    assert first[0][::16] == (128, 64, 32, 16, 8)
    assert first[2][::32] == (0, 8, 32, 72, 127)
    print("3 LAS arithmetic callers. 5 preset selectors, 24 LUS endpoint comparisons,",
          "80 stream tests. 65 + 129 + 1 words when present. No hardware results.")


if __name__ == "__main__":
    main(audit)
