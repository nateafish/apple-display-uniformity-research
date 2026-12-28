"""Trace actual BLM state handlers through both software notifications in RAM.

No hardware, IO, physical interrupts or LEC model. Packet contents and
completion indicators are injected independently in the emulator.
"""
from collections import Counter
from itertools import product
from struct import pack, unpack_from

from bcal_isolation import get
from j604_lec_embedded_maps import BLM, LEC, descriptors, programs, run
from j604_lec_m3_control import CODE, CTRL, PORT, RAM, STACK, reg, uc
from j604_lec_shared_parameter import DEFAULTS, FIELDS

GAP = 0x2C
DATA = 0x406E9000
PACKETS = DATA+0xC000
LTS = PACKETS+0x5000
SPI = 0x42204000
END = CODE+0x8F00
N = 36*56
READ, WRITE = uc.UC_MEM_READ, uc.UC_MEM_WRITE
# Compact text labels. Cache, Mapper opening and stop, phase 0/1 workers,
# LTS opening, LTS row worker, RAM displacement relative to the 26 series.
LAYOUT = {
    32818: (0x9E0, 0x26DE, 0x2802, 0x25F2, 0x2668, 0x34EA, 0x388A, 0),
    32822: (0x9D8, 0x2702, 0x2824, 0x261E, 0x2690, 0x351E, 0x38C4, 0),
    30830: (0x990, 0x25C2, 0x26EA, 0x24DE, 0x2550, 0x33E6, 0x378C, -4),
}


def unpack(raw, b):
    (src, n, gap, size), = [t for t in descriptors(raw) if t[1]+t[3] == len(b)]
    assert n == 0x3D4 and gap == GAP
    delta = raw.index(b)-src
    assert delta in (4096, 0x23019)
    ptr = raw.index(pack("<III", src, 0x400000, n))
    assert unpack_from("<III", raw, ptr+32) == (src+n, 0x200000, size)
    tail = 0x60 if len(b) == 32822 else 0x70
    start, = unpack_from("<I", raw, ptr+tail-8)
    p, kind, count = unpack_from("<3I", raw, ptr+tail)
    assert (start, kind, count) == (0x66A0+LAYOUT[len(b)][-1], 0x500000, 0x190)
    text = bytearray(b[:n]+bytes(gap)+b[n:])
    for q in range(ptr+48, ptr+tail-16, 16):
        off, tag, size = unpack_from("<3I", raw, q)
        assert tag in (0, 0x200000, 0x400000)
        assert off or size < 4
        text.extend(raw[delta+off:delta+off+size] if off else bytes(size))
    return text, start, raw[delta+p:delta+p+count]


class Lane:
    def __init__(self, raw, b):
        cache, init, stop, first, second, stats, row, displacement = LAYOUT[len(b)]
        self.cache, self.init, self.stop = cache, init, stop
        self.phase, self.stats, self.row = (first, second), stats, row
        self.base = RAM+displacement
        self.mapper = self.base+0x6A74
        self.state = self.base+0x6C84
        text, start, table = unpack(raw, b)
        self.cpu = m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
        m.mem_map(CODE, 0x9000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.mem_write(CODE, bytes(text))
        self.regions = ((RAM, 0x12000), (0x40298000, 4096), (PORT, 0x4000),
                        (0x406E8000, 0x24000), (SPI, 4096))
        for a, n in self.regions:
            m.mem_map(a, n, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        self.start, self.table = RAM+start, table
        self.events = []
        for a, n, hooks in self.trace_ranges():
            m.hook_add(hooks, self.record, begin=a, end=a+n-1)
        self.history = []
        m.hook_add(uc.UC_HOOK_MEM_WRITE, self.record_history,
                   begin=RAM+0x3000, end=RAM+0x632F)
        self.ctx = m.context_save()

    def trace_ranges(self):
        for a, n in self.regions[2:]:
            yield a, n, uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE

    def record_history(self, cpu, kind, addr, n, v, _):
        self.history.append((addr, n, v))

    def record(self, cpu, kind, addr, n, v, _):
        self.events.append((kind, addr, n, v if kind == WRITE else None))

    def put(self, a, *vals):
        self.cpu.mem_write(a, pack(f"<{len(vals)}I", *vals))

    def go(self, offset, stop=None, **kw):
        m = self.cpu
        end = CODE+GAP+stop if stop else END
        for r, v in dict(sp=STACK, lr=END | 1, **kw).items():
            m.reg_write(getattr(reg, "UC_ARM_REG_"+r.upper()), v)
        m.emu_start((CODE+GAP+offset) | 1, end, count=25000)
        assert m.reg_read(reg.UC_ARM_REG_PC) == end, hex(m.reg_read(reg.UC_ARM_REG_PC))

    def interrupt(self, vector):
        pc, = get(self.cpu, CODE+4*vector, "I")
        assert pc & 1 and CODE+0x400 < pc < END
        self.go(pc-CODE-GAP-1)

    def prepare(self, bits, single, split, word=1, *, geometry=(36, 56), tail=(0,)*6):
        self.height, self.width = geometry
        assert self.height in (36, 40) and self.width in (56, 64)
        assert 0 < split < self.height and len(tail) == 6
        m, w, a, base = self.cpu, self.put, self.mapper, self.base
        m.context_restore(self.ctx)
        for addr, size in self.regions:
            m.mem_write(addr, bytes(size))
        m.mem_write(self.start, self.table)
        self.events.clear()
        w(0x40298038, self.height << 8 | self.width)
        w(0x40298040, 0x123 << 12)
        w(CTRL, 0x11000 | (bits << 2), 2 << 24)
        w(PORT+0x34, (split-1) << 16, (self.height-1) << 16 | split, *tail)
        w(RAM+0xC34, (single << 19) | (1 << 9) | (1 << 15))
        w(RAM+0x104C, 2097151, 28, 1311)
        w(base+0x16A8, word)
        for o, v in zip(FIELDS, DEFAULTS, strict=True):
            w(RAM+o, v)
        self.go(self.cache, self.cache+0x84, r4=base+0x6840, r5=CTRL, r6=0)
        self.go(self.stats, self.stats+0xDA, r0=0)
        self.go(self.init, self.stop, r0=RAM+0x8404)
        assert get(m, a+0x1D8, "B") == (single,)
        assert get(m, a+0x24, "I") == (2,)
        assert get(m, self.state+0xFC, "2I") == (0x5000, 0x5000+2*self.width*split)

    def submit(self, bits, single, split, phase, word, flag, payload, *, pending=None):
        m, w, a = self.cpu, self.put, self.mapper
        entry = a+0x1DC+phase*8
        # Reset initializes a one-shot flag. Later frames use the split
        # mode and the event latch in the Mapper object.
        flags = 0xC0 if phase else 0x40
        if pending is not None and phase and get(m, self.base+0x672C, "B") == (0,):
            assert get(m, a+0x48, "I") == (1,)
            flags = 0x80 | (single << 6)
        # The original fixture starts at state 3. The complete frame fixture
        # has already used a vector to deliver event 1 to the idle state.
        if pending is None:
            w(entry, 3, 3)
        else:
            assert get(m, entry, "II") == (1, 1)
        self.events.clear()
        self.go(self.phase[phase])
        assert get(m, entry, "II") == (4, 3 if pending is None else 1)
        if pending is not None:
            pending()
        assert get(m, PORT+0x68, "I") == (1,)
        assert get(m, PORT+0x6C, "I") == (0x11 if single else 1 << (4*(1-phase)),)
        assert get(m, PORT+0x200, "II") == ((3, 3+2*self.width*split) if single else (4099, 3))
        assert get(m, self.base+0x6890, "I") == get(m, self.base+0x66BC+3*16+12, "I")
        offset = 4096*phase*(1-single)
        length = 3+2*self.width*(self.height if single else split if phase else self.height-split)
        target = PACKETS+offset
        assert len(payload) == length-3
        m.mem_write(target, b"\x9a\xa5\x5a"+payload)
        before = bytes(m.mem_read(PACKETS, 0x6000))
        w(PORT+0x30, 1 << 12)
        self.interrupt(84)
        assert get(m, entry, "II") == (4, 4)
        assert get(m, PORT+0x18, "I") == (1 << 12,)
        self.go(self.phase[phase])
        assert get(m, entry, "II") == (5, 4)
        assert get(m, self.base+0x68A8, "I") == get(m, self.base+0x66BC+4*16+12, "I")
        assert get(m, PORT+0x6F4, "II") == (length << 16, offset)
        assert get(m, SPI+0x210, "II") == ((length+1, 0) if word else (1, length))
        header = bytes((0x3C if word else 0xB4, flags, 0x80 if phase else split))
        assert m.mem_read(target, length) == header+payload
        w(SPI+0x130, flag, flag)
        self.interrupt(90)
        assert get(m, PORT+0x18, "I") == (1 << 18,)
        assert get(m, entry, "II") == (5, 6 if flag else 4)
        assert get(m, self.base+0x68A0, "B") == (int(not flag),)
        self.go(self.phase[phase])
        assert get(m, entry, "II") == ((1, 6) if flag else (5, 4))
        assert m.mem_read(PACKETS, 0x6000) == before[:offset]+header+before[offset+3:]
        assert [(k, p, n) for k, p, n, _ in self.events if DATA <= p < SPI] == [
            (READ, target, 4), (WRITE, target, 4)]
        controls = [v for k, p, _, v in self.events if k == WRITE and p == CTRL]
        assert controls and all(v & 60 == bits << 2 for v in controls)
        assert get(m, CTRL, "I")[0] & 60 == bits << 2
        return tuple((k, p, n, v & ~60 if p == CTRL and k == WRITE else v)
                     for k, p, n, v in self.events)

    def rows(self, labels, *, tick=None):
        m, s, w = self.cpu, self.state, self.put
        # Use the actual callback state when available. Otherwise the
        # original fixture provides an independently completed LTS task.
        if tick is None:
            w(s-4, 2)
            w(s+0x34, self.mapper)
            w(s+0x14, 4)
            w(s+0x58, 1331 << 16 | 1331)
        else:
            assert get(m, s-4, "4I") == (2, self.height, self.width, 0)
            assert get(m, s+0x34, "I") == (self.mapper,)
            assert get(m, s+0x14, "I") == (4,)
            assert get(m, s+0x58, "2H") == (1331, 1331)
        # Synthetic linear statistics conversion and independent 21-bit inputs.
        w(self.base+0x6334, 32768, 1, 524288, *(i*1500 for i in range(11)),
          *([1 << 22]*11), *([0]*10))
        size = self.height*self.width
        assert len(labels) == size
        levels = tuple(791*i for i in range(size))
        w(DATA, *levels)
        m.mem_write(LTS, pack(f">{size}H", *labels))
        self.events.clear()
        self.history.clear()
        for i in range(self.height):
            if tick is None:
                self.go(self.row)
            else:
                tick(i)
            assert get(m, s+8, "I") == (i+1,)
        assert len(self.events) == 2*size
        assert self.events[::2] == [(READ, DATA+4*i, 4, None) for i in range(size)]
        assert self.events[1::2] == [(READ, LTS+4*(i//2), 4, None) for i in range(size)]
        assert get(m, s+0x28, "Q") == (sum(levels),)
        assert get(m, s+0x168, "Q") == (sum(labels),)
        assert get(m, s-4, "I") == (0,)
        if self.row == 0x378C:
            assert not self.history  # 21F84. No writes to this RAM window.
        else:
            assert self.history == [(RAM+0x3778+4*i, 4, 4*v) for i, v in enumerate(labels)]
            assert get(m, RAM+0x3778, f"{size}I") == tuple(v*4 for v in labels)


def exercise(o, counts):
    for single, split, word, flag in product(range(2), (20, 24), range(2), (0, 1, 2)):
        # Compare all 16 control values under each positive and negative control.
        # For missing events stop after the first submission, still waiting.
        for marker in (0, 1):
            packet = pack(f">{N}H", *(0x8100+i+marker*0x1000 for i in range(N)))
            traces = set()
            for bits in range(16):
                o.prepare(bits, single, split, word)
                fragments = [packet] if single else [packet[:112*split], packet[112*split:]]
                if not flag:
                    fragments = fragments[:1]
                traces.add(tuple(o.submit(bits, single, split, 1-i, word, flag, payload)
                                 for i, payload in enumerate(fragments)))
                counts["submitted"] += len(fragments)
                counts["completed" if flag else "waiting"] += len(fragments)
                if flag == 1 and word == 1:
                    labels = tuple(range(1024, 1024+N))
                    o.rows(labels)
                    counts["row sets"] += 1
            assert len(traces) == 1
    # Same packet, different LTS labels. Check the sum and, where available, the ordering.
    o.prepare(15, 1, 20)
    o.submit(15, 1, 20, 1, 1, 1, pack(f">{N}H", *(0x8100+i for i in range(N))))
    o.rows(tuple(range(5000+N-1, 4999, -1)))
    counts["changed LTS controls"] += 1


def audit(items):
    counts, versions = Counter(), set()
    for item in items:
        if item[1] != LEC:
            continue
        b, = [b for _, _, sp, n, gap, b in programs(*item) if sp == BLM]
        versions.add(b)
        exercise(Lane(item[2], b), counts)
    expected = {1: (1, 1), 21: (6, 3), 22: (7, 3)}[len(items)]
    n = counts["changed LTS controls"]
    assert (n, len(versions)) == expected
    assert counts == {"submitted": n*1024, "completed": n*768,
                      "waiting": n*256, "row sets": n*128, "changed LTS controls": n}
    print(n, "BLM inputs,", len(versions), "distinct programs. Synthetic events only.")
    print("Main matrix excluding one extra LTS control per input:", dict(counts))


if __name__ == "__main__":
    run(audit, __doc__)
