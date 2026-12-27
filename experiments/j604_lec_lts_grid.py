"""Map a synthetic history into the 54-element LTS summary.

Replay arithmetic and data moves only, using J604 DCP fragments in private
memory. No system requests, physical buffers or observed panel values.
"""
import argparse
from hashlib import sha256
from pathlib import Path
from struct import pack, unpack_from

from bcal_isolation import X, get, put, run, uc
from j604_lec_register_sources import REFERENCE, STAGED, sources
from pza_timing_override import code

OBJ, DESC, STACK = 0x500000, 0x52c000, 0x530000
BUF, OUTPUT, STREAM, PORT, SHARED = 0x540000, 0x550000, 0x551000, 0x800000, 0x553000
SCALE = 4*255*32767
MASK = (1 << 64)-1
CASES = {
    5: ((0, 2, 10, 16, 24, 28, 36), (0, 8, 9, 17, 24, 32, 39, 47, 48, 56), 25, 9),
    4: ((0, 2, 10, 18, 26, 32, 40), (0, 8, 10, 18, 28, 36, 46, 54, 56, 64), 29, 10),
}


def bounds(edges):
    return tuple((a, b-1) for a, b in zip(edges, edges[1:]))


def quantize(value, count, divisor):
    return ((value*SCALE & MASK)//(count*divisor) >> 29) & 0xffffffff


class Grid:
    def __init__(self, raw, target):
        digest = sha256(raw).hexdigest()
        assert digest in (STAGED, REFERENCE)
        self.old = digest == REFERENCE
        self.shift = 0x4490 if self.old else 0
        self.target = target
        rows, cols, self.left, self.divisor = CASES[target]
        self.h, self.w = rows[-1], cols[-1]
        self.groups = []
        for i, (r, end) in enumerate(bounds(rows)):
            for j, (c, last) in enumerate(bounds(cols)):
                self.groups.append(tuple(y*self.w+x for y in range(r, end+1) for x in range(c, last+1)))
        assert sorted(v for g in self.groups for v in g) == list(range(self.w*self.h))
        self.special = tuple(range(self.left, self.left+6))
        assert set(self.special) <= set(self.groups[4])
        self.d = d = raw[4096:]
        m = self.m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        m.mem_map(0, 0x410000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.mem_write(0, d[:0x410000])
        m.mem_map(OBJ, 0x55000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        m.mem_map(PORT, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        put(m, OBJ+0x68, "Q", OBJ+0x100)
        put(m, DESC+0x3c8, "Q", BUF)
        put(m, DESC+0x3d0, "Q", 0x191abcdef00)
        self.stride = (self.w*4+127) & ~127
        self.descriptor = self.descriptors()
        self.prepare(rows, cols)

    def part(self, a, b, **kw):
        run(self.m, a-self.shift, b-self.shift, **kw)

    def descriptors(self):
        m = self.m
        put(m, OBJ+0x2485c, "2I", self.h, self.w)
        self.part(0x2c7828, 0x2c7848, x19=OBJ, x21=DESC+0x3e0)
        size = (self.h+1)*self.stride
        assert get(m, DESC+0x3e0, "II") == (size, self.stride)
        put(m, STREAM, "QII", PORT-0x6b4000, 0, 0)
        self.part(0x2c7a1c, 0x2c7a24)
        assert m.reg_read(X+21) == 0x6b4970
        self.part(0x2c7a94, 0x2c7b70, x19=STREAM, x20=DESC)
        words = get(m, PORT+0x970, "4I")
        assert words == (0x191, 0xabcdef00, self.stride, size)
        return words

    def prepare(self, rows, cols):
        m, d, off = self.m, self.d, self.shift
        vtable = 0x8760f0 if self.old else 0x87b650
        for i, (method, tag) in enumerate(((0x2d8a64, 0xee73), (0x2d89b8, 0x1160),
                                           (0x2d898c, 0x4641), (0x2d8904, 0x22fa))):
            assert unpack_from("<IH", d, vtable+8*i) == (method-off, tag)
        # Provider branch for the given target. End before restoring the stack.
        for a, b, pos in ((0x2d8ab0, 0x2d8b0c, 0x74), (0x2d8a04, 0x2d8a58, 0x62),
                          (0x2d894c, 0x2d8980, 0x58)):
            self.part(a, b, x0=self.target, x19=STACK+pos, sp=STACK+0x200)
        put(m, STACK+0x5c, "I", 1)
        self.part(0x2d898c, 0x2d89a0, x1=STACK+0x5a, x2=STACK+0x5c)
        assert get(m, STACK+0x74, "12B") == sum(bounds(rows), ())
        assert get(m, STACK+0x62, "18B") == sum(bounds(cols), ())
        assert get(m, STACK+0x58, "4B") == (self.left, self.left+5, 0, 0)
        # Read the buffer and stride. Use the target-based divisor branch.
        self.part(0x2c748c, 0x2c74ac, x24=DESC, x22=OBJ, sp=STACK)
        self.part(0x2c74d4, 0x2c74f4, x0=self.target)
        assert get(m, STACK+0x38, "3I") == (self.divisor, 255, 32767)
        assert get(m, STACK+0x48, "QI") == (BUF, self.stride)
        put(m, BUF, "I", 240)
        self.part(0x2c751c, 0x2c7534, x21=216)
        assert (m.reg_read(X+22), m.reg_read(X+24)) == (BUF+4, 240)
        end = code(d, 0x2c7524-off, 0x2c7534-off)
        assert end[0x2c7524-off] == ("cmp", "w21, #0xd8")

    def words(self, values, fill=0, count=240):
        m = self.m
        assert len(values) == self.w*self.h and 0 < count*self.divisor < 2**32
        m.mem_write(BUF, bytes([fill])*self.descriptor[3])
        put(m, BUF, "I", count)
        data = pack(f"<{len(values)}I", *values)
        length = 4*self.w
        for r in range(self.h):
            m.mem_write(BUF+4+r*self.stride, data[r*length:(r+1)*length])
        self.part(0x2c751c, 0x2c7534, x21=216, sp=STACK)
        self.part(0x2c75f4, 0x2c7778, x19=OUTPUT, x20=STACK+0x74, x21=STACK+0x62)
        return get(m, OUTPUT, "54I")

    def reference(self, values, count=240):
        def region(ids):
            return quantize(sum(values[k] for k in ids), count, self.divisor)
        result = [region(g) for g in self.groups]
        result[4] = (result[4]-region(self.special)) & 0xffffffff
        return tuple(result)


    def receipt(self, expected, stamp=0x123456789):
        m, d, off = self.m, self.d, self.shift
        # Match the block ID and the function assigned to the reader entry.
        insn = code(d, 0x2d01b8-off, 0x2d0240-off)
        assert insn[0x2d01b8-off] == ("mov", "w8, #0x47")
        assert insn[0x2d01d8-off] == ("str", "w8, [x0, #0x1c]")
        read = 0x2d2a78-off
        assert insn[0x2d022c-off] == ("adrp", f"x16, #{read & ~4095:#x}")
        assert insn[0x2d0230-off] == ("add", f"x16, x16, #{read & 4095:#x}")
        assert insn[0x2d0238-off] == ("stp", "x16, xzr, [x21, #0x50]")
        methods = 0x875ff8 if self.old else 0x87b558
        for i, (entry, tag) in enumerate(((0x2c73dc, 0x5a28), (0x2c7274, 0x8b07))):
            assert unpack_from("<IH", d, methods+8*i) == (entry-off, tag)
        branch = 0x44d0 if self.old else 0
        handoff = code(d, 0x308df8-branch, 0x308f34-branch)
        for site, op, args in (
            (0x308df8, "mov", "x1, x19"), (0x308e0c, "mov", "x17, #0x150"),
            (0x308e1c, "movk", "x16, #0x5a28, lsl #48"),
            (0x308e24, "cbnz", f"w0, #{0x308ed8-branch:#x}"),
            (0x308e7c, "mov", "x2, x19"), (0x308e88, "add", "x3, sp, #0xc"),
            (0x308e90, "bl", f"#{0x308f00-branch:#x}"),
            (0x308f18, "mov", "x17, #0x158"),
            (0x308f2c, "movk", "x16, #0x8b07, lsl #48"),
        ):
            assert handoff[site-branch] == (op, args)
        assert d.count(b"set_lts_data_read_done\0") == 1
        # Supply timestamp and active flags. This is only the copy, not a
        # call to the timestamp service, a request or a DMA transfer.
        put(m, OBJ+0xc0, "B", 1)
        self.part(0x2c72ac, 0x2c730c, x0=stamp, x19=OBJ, x20=OUTPUT)
        assert get(m, DESC+0x4c8, "Q") == (stamp,)
        assert get(m, DESC+0x3ec, "54I") == expected
        put(m, SHARED+0xc44, "II", 0x55aa0001, 0x11223345)
        put(m, STREAM, "QII", SHARED, 0, 0)
        self.part(0x2c7334, 0x2c7364, x19=OBJ, x0=STREAM)
        assert get(m, SHARED+0xc44, "II") == (0x55aa0001, 0x11223344)
        put(m, STACK+0x400, "I", 1)
        block = OBJ+0x1000
        m.mem_write(block, bytes([0xa5])*0x4000)
        self.part(0x2d2ad4, 0x2d2b8c, x20=block, x21=OBJ, x22=STACK+0x400, x23=0x4000)
        assert get(m, block, "IQ54I") == (54, stamp, *expected)
        assert m.mem_read(block+228, 0x4000-228) == bytes([0xa5])*(0x4000-228)
        # Separate consumer converts a copy of the 54 integers to floats.
        a = 0x1de7a8 if self.old else 0x1df9e0
        run(m, a, a+44, x21=OUTPUT, x22=OUTPUT+512)
        assert m.mem_read(OUTPUT+512, 216) == pack("<54f", *(i/65536 for i in expected))


def audit(raw):
    frames = zones = 0
    for target in CASES:
        g = Grid(raw, target)
        n = g.h*g.w
        sample = [1+((i*3571+17) % 999983) for i in range(n)]
        for count in (239, 240, 245):
            expected = g.reference(sample, count)
            assert g.words(sample, 0, count) == g.words(sample, 255, count) == expected
            g.receipt(expected)
            frames += 2
        # Move every marker to a different place within its own rectangle.
        # Keep the six separately subtracted elements within their own set.
        swapped = sample.copy()
        special = set(g.special)
        for region in g.groups:
            order = [k for k in region if k not in special]
            assert len(order) > 1
            for a, b in zip(order, order[1:]+order[:1]):
                swapped[a] = sample[b]
        for a, b in zip(g.special, g.special[1:]+g.special[:1]):
            swapped[a] = sample[b]
        assert all(a != b for a, b in zip(sample, swapped))
        assert g.words(sample) == g.words(swapped)
        frames += 2
        # First nonzero product at the ordinary divisor. Row 0, cols 25..30
        # (29..34 in the second geometry) contribute to both terms in slot 4.
        threshold = ((240*g.divisor << 29)+SCALE-1)//SCALE
        assert threshold == (34697 if target == 5 else 38552)
        labels = [0]*n
        for slot, region in enumerate(g.groups):
            for i in region:
                labels[i] = threshold
                result = g.words(labels)
                assert result == tuple(int(k == slot and i not in special) for k in range(54))
                labels[i] = 0
                zones += 1
        labels[g.left-1] = threshold-1
        assert not any(g.words(labels))
        labels[g.left] = 1
        assert g.words(labels) == (0,)*4+(1,)+(0,)*49
        frames += 2
        print("Target", target, g.h, "x", g.w, "stride/size", g.descriptor[2:],
              "first nonzero", threshold, "special columns", g.special)
    assert (zones, frames) == (4576, 20)
    print(zones, "single entries and", frames, "comparison arrays. Block 71 copy verified.")
    print("Built-in target bounds, simulated history. No physical mapping assumed.")


def main():
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--files", type=Path, help="directory containing 26B123.dcp")
    args = parser.parse_args()
    args.file = None
    audit(sources(args)[0][2] if args.staged else (args.files / "26B123.dcp").read_bytes())


if __name__ == "__main__":
    main()
