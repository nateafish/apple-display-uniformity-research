"""Separate row-crosstalk controls from the BCAL nibble on two J604 builds.

Emulate the DCP default row-parameter branch and three BLM jobs. All inputs
and IO windows are in private RAM. No calls to boot services or the display.
"""
import argparse
from hashlib import sha256
from itertools import product
from pathlib import Path

import j604_lec_staged as a64
from bcal_isolation import get, put, run
from j604_lec_m3_control import (
    CACHE, CTRL, MAPPER, PORT, RAM, STACK, VERSIONS, apple, check, dcp_file, uc,
)
from j604_lec_mapper_lts import ACTIVE, SLOT
from j604_lec_power_history import Power, UPPER, config

RX = RAM+0x8630
CFG = RAM+0x63C0
COPIES = ((0x63E4, 70), (0x64FC, 70), (0x6614, 11), (0x6654, 11))
KEY = b"iomfb_blm_row_x_talk_"


class Defaults:
    def __init__(self, raw, shift):
        z = raw[4096:]
        self.m = m = a64.Sandbox(z).m
        self.shift = shift
        m.mem_map(a64.SHARED, 0x8000, 3)
        m.mem_map(a64.BANK, 4096, 3)
        put(m, a64.OBJ+0x68, "Q", a64.META)
        put(m, a64.META+0x28, "I", 0x7A4000)
        put(m, a64.STREAM, "QIIQQ", a64.OUTPUT, 0, 0, 0, 0)
        put(m, a64.OBJ+0x2485C, "II", 36, 56)
        put(m, a64.STACK+0x10, "Q", a64.OBJ+0x2485C)
        # Check the two query names, but never call the external service.
        for pc, name in ((0x2C93B0, b"config"), (0x2C9EA0, b"enable")):
            run(m, pc+shift, pc+shift+16, sp=a64.STACK)
            assert z.startswith(KEY+name+bytes(1), m.reg_read(a64.X))
            assert m.reg_read(a64.X+1) == a64.STACK+0x3C and m.reg_read(a64.X+2) == 4
        for site in (0x2CE170, 0x2CE190, 0x2CE2DC, 0x2CE320):
            pc = site-0x4490+shift
            m.hook_add(uc.UC_HOOK_CODE, self.bulk, begin=pc, end=pc)
        m.ctl_flush_tb()

    def bulk(self, m, pc, n, _):
        # Model only the four array copies in the isolated parameter writer.
        dest, src, count = [m.reg_read(a64.X+i) for i in (1, 2, 3)]
        assert (dest-0x7A4000, count) == COPIES[self.n]
        m.mem_write(a64.OUTPUT+dest, bytes(m.mem_read(src, 4*count)))
        self.n += 1
        m.reg_write(a64.PC, pc+4)

    def make(self, value):
        m, s = self.m, self.shift
        self.n = 0
        m.mem_write(a64.SHARED+0x63C0, bytes(0x2E0))
        put(m, a64.STACK+0x3C, "I", value)
        run(m, 0x2C93C4+s, 0x2C9E94+s, x0=1, x19=a64.STREAM, x20=a64.OBJ, sp=a64.STACK)
        vals = get(m, a64.SHARED+0x63C0, "184I")
        assert self.n == 4
        assert vals[:3] == (0x20F ^ ((value >> 1) & 15), 0x9001B,
                            0x4000400 | ((value & 1) << 31))
        return vals

    def attachment_headers(self):
        """Compare three emitted words only, not whole RXTK attachments."""
        m, s = self.m, self.shift
        base = a64.OBJ+0x2BE70
        put(m, base+0x6E0, "B", 0)
        run(m, 0x2C8F6C+s, 0x2C93A8+s, x24=base, sp=a64.STACK)
        put(m, base+0x6E0, "B", 1)
        for version, n in ((1, 16), (2, 8)):
            for flags in range(n):
                put(m, base+0x6E4, "I", version)
                put(m, base+0x6E8, "III", 0x200+flags, 0x9001B, 0x4000400)
                put(m, base+0x720, "I", 27)
                put(m, base+0x7DC, "I", 2)
                put(m, base+0x7F8, "III", *(flags >> i & 1 for i in range(3)))
                put(m, a64.SHARED+0x63C0, "III", 0, 0, 0)
                end = 0x2C9050 if version == 1 else 0x2C94C0
                run(m, 0x2C8F6C+s, end+s, x24=base, x19=a64.STREAM,
                    x20=a64.OBJ, sp=a64.STACK)
                expected = 0x200+flags if version == 1 else 0x208+flags
                assert get(m, a64.SHARED+0x63C0, "III") == (expected, 0x9001B, 0x4000400)

    def enable(self, bits, on):
        m, s = self.m, self.shift
        # Positive row-enable and single-phase fixture. No RXTK attachment.
        base = (1 << 19) | (1 << 9) | (1 << 15) | 2
        put(m, a64.SHARED+0xC34, "I", base)
        put(m, a64.STACK+0x3C, "I", on)
        run(m, 0x2C9EB4+s, 0x2C9F00+s, x19=a64.STREAM, x20=a64.OBJ, sp=a64.STACK)
        shared, = get(m, a64.SHARED+0xC34, "I")
        assert shared == base | on << 20
        start = 0x11000 | bits << 2
        run(m, 0x2C4870+s, 0x2C4890+s, x8=on, x19=a64.STREAM, x20=start, x28=0x6B4010)
        control, = get(m, a64.BANK+16, "I")
        assert control == start | on*0x600000
        return shared, control


class Feedback(Power):
    def __init__(self, raw):
        super().__init__(raw)
        self.flag_reads = []
        self.m.hook_add(uc.UC_HOOK_MEM_READ, self.flag, begin=RX, end=RX+4)
        self.m.ctl_flush_tb()

    def flag(self, m, kind, a, n, v, _):
        self.flag_reads.append((a-RX, n))

    def trial(self, pl_cfg, words, split, bits, shared, ctrl):
        m, w, execute = self.m, self.put, self.run
        self.begin(bits, split, 1, pl_cfg, 2)
        w(RAM+0xC34, shared)
        w(CTRL, ctrl)
        execute(0x9E0, 0xA16, r4=CACHE, r5=CTRL, r6=0)
        execute(0xA16, 0xA64)
        w(CFG, *words)
        # Synthetic two-group lookup independent of real board routing.
        w(RAM+0xD7C, 2)
        w(RAM+0xD98, *([0]*split+[1]*(36-split)))
        execute(0x2824, 0x286C, r8=RAM+0x8404, r5=MAPPER, r6=RAM, sp=STACK)
        assert get(m, MAPPER+0x204, "B") == (1,)
        flags = words[0] & 15
        assert get(m, RX, "5B") == (flags >> 1 & 1, flags & 1, flags >> 2 & 1, 2, 2)
        self.writes.clear()
        self.flag_reads.clear()
        execute(0x1B1A, 0xE3E, r0=MAPPER, r1=1, sp=STACK)
        power = self.take(bits)
        assert get(m, RAM+0x688C, "I") == (0x102D1B,)
        w(RAM+0x66D0, 2)
        self.call(0x2CEE)
        assert get(m, ACTIVE, "B") == (0,)
        w(PORT+0xA4, *UPPER)
        execute(0x1C88, 0xE3E, r0=MAPPER, r1=1, sp=STACK)
        rx = self.take(bits)
        assert get(m, RAM+0x6898, "I") == (0x102DC5,)
        w(RAM+0x66D0, 3)
        self.call(0x2D98)
        assert get(m, ACTIVE, "B") == (0,)
        assert get(m, MAPPER+0x1E8, "I") == (3,)
        w(PORT+0x1744, *(100000*(1+i%5) for i in range(72)))
        w(PORT+0x1974, *(200000*(1+i%3) for i in range(72)))
        self.reads.clear()
        execute(0x1D58, 0xE3E, r0=MAPPER, r1=1, sp=STACK)
        out = self.take(bits)
        assert get(m, SLOT, "I") == (0x102E2F,)
        assert not any(a <= 2 < a+n for a, n in self.flag_reads)
        assert (0, 1) in self.flag_reads and (1, 1) in self.flag_reads
        assert get(m, RX+0xA50, "H") == ((words[2] >> (16 if words[2] >> 31 else 0)) & 2047,)
        by_addr = [a for pc, a in self.reads]
        for start, times in ((0x1744, 2 if flags & 2 else 0), (0x1974, int(flags & 1))):
            assert all(by_addr.count(start+4*i) == times for i in range(72))
        feedback = tuple(v for a, v in out if 0x1BA4 <= a < 0x1CC4)
        assert len(feedback) == 72 and any(feedback) == bool(flags & 3)
        assert (len(power), len(rx), len(out)) == (22, 23, 150)
        live = [tuple((v >> 22) & 1 for a, v in job if a == 0x10)
                for job in (power, rx, out)]
        x = int(not (flags & 8))
        assert live == [(1,)*6, (1,)*5+(x,), (x,)*5+(1,)]
        return power, rx, out


def audit(raw):
    key = sha256(raw).hexdigest()
    check(__debug__ and key in VERSIONS, "need pinned J604 image and assertions")
    label, shift = VERSIONS[key]
    pl, _ = config(raw, shift)
    dcp, h = Defaults(raw, shift), Feedback(raw)
    dcp.attachment_headers()
    inputs = [dcp.make(i) for i in range(32)]
    for i, words in enumerate(inputs):
        assert words[3:] == inputs[0][3:]
        assert dcp.make(i | 0xFFFFFFE0) == words
    enabled = [dcp.enable(i, 1) for i in range(16)]
    for bits in range(16):
        a, b = dcp.enable(bits, 0)
        assert enabled[bits] == (a | (1 << 20), b | (3 << 21))
    for split in (20, 24):
        reference = {}
        for i, bits in product(range(32), range(16)):
            result = h.trial(pl, inputs[i], split, bits, *enabled[bits])
            assert result == reference.setdefault(i, result)
        for i in range(32):
            for j in (1, 2, 4, 8, 16):
                other = reference[i ^ j]
                diffs = [[(a, v^x) for (a, v), (b, x) in zip(t, u) if v != x or a != b]
                         for t, u in zip(reference[i], other)]
                if j in (1, 8):
                    assert diffs == [[], [], []]
                elif j == 16:
                    flip = [(0x10, 1 << 22)]
                    assert diffs == [[], flip, flip*5]
                else:
                    assert not diffs[0] and not diffs[1] and diffs[2]
                    assert all(0x1BA4 <= a < 0x1CC4 for a, v in diffs[2])
        # Default halves are equal. Distinct markers test the half selector.
        outputs = []
        for i in (0, 1):
            word = (i << 31) | (1536 << 16) | 768
            sample = inputs[i][:2]+(word,)+inputs[i][3:]
            outputs.append(h.trial(pl, sample, split, 15, *enabled[15])[2])
        assert any(y != z for y, z in zip(*outputs))
    print(label, "1024 PL/RXTC/Mapper triples and 4 positive half-selector controls.")
    print("Rows and bit 22 changed separately. All 18 CTRL writes preserved bits 2..5.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--apple", action="store_true")
    group.add_argument("--file", type=Path)
    args = parser.parse_args()
    if args.apple:
        audit(apple()[0])
    else:
        audit(args.file.read_bytes() if args.file else
              dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4"))
