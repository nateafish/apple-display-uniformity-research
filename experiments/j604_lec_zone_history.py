"""J604 LTS row replay with a per-zone accumulator and separate frame sums.

All packets, geometry, timing and completion inputs are synthetic. The program
does not calculate an optical response or assume where LEC obtains any packet.
"""

import argparse
from bisect import bisect_right
from hashlib import sha256, sha384
from itertools import product
from pathlib import Path
from struct import pack, unpack_from

import j604_lec_columns as columns
import j604_lec_staged as staged
from bcal_isolation import META, OBJ, OUTPUT, STREAM, get, put, run
from j604_lec_m3_control import (
    CACHE, CTRL, RAM, REFERENCE, STACK, STAGED, VERSIONS, apple, check, dcp_file,
    fixture, image, uc,
)
from j604_lus_replay import Sandbox
from pza_timing_override import verify

N = 56 * 36
STATE = RAM + 0x6C84
HISTORY = RAM + 0x3778
VALUES = 0x406E9000
PACKET = VALUES + 0x11000
TABLE = RAM + 0xA000
MASK = 0xFFFFFFFF


def config(raw, shift):
    d = raw[4096:]
    key = 185 if shift else 184
    names = 0x870510 if shift else 0x86B460
    assert d.startswith(b"DisableTempComp\0", unpack_from("<I", d, names+8*key)[0])
    verify(d, {p+shift: text for p, text in {
        0x2C75AC: "mov w8, #0x9400",
        0x2C75B4: "orr w21, w21, w8",
        0x2C76D4: "ldrb w8, [x24, #0x578]",
        0x2C7738: f"mov w1, #{hex(key)}",
        0x2C7744: "mov w8, #0x200",
        0x2C7768: "add w1, w10, #0xc34",
        0x2C7770: "str w23, [x9, w10, uxtw]",
    }.items()})
    # Fixed service responses at the end of one conditional property lookup.
    # Preserve the earlier 0x9400 contribution. All other flags held fixed.
    m = Sandbox(d).m
    m.mem_map(OUTPUT, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    put(m, STREAM, "QII", OUTPUT, 0, 0)
    put(m, OBJ+0x68, "Q", META)
    put(m, META+0x28, "I", 0)
    for response, prior in product(range(2), (0, 0x200)):
        run(m, 0x2C7740+shift, 0x2C7774+shift, x0=response, x19=STREAM, x20=OBJ,
            x23=0x9400 | prior)
        assert get(m, OUTPUT+0xC34, "I")[0] == 0x9400 | ((1-response) << 9)


def contribution(v, scale, coeff):
    a, b, c = coeff[:3]
    x, y, slope = coeff[3:14], coeff[14:25], coeff[25:]
    if v & 0x8000:
        term = (((v & 32767)*a >> 15) + b) >> 5
        t = scale & 16383
    else:
        term = (v & 16383)*c >> 19
        t = v & 16383
    if t <= x[0]:
        factor = y[0]
    elif t >= x[-1]:
        factor = y[-1]
    else:
        j = bisect_right(x, t)-1
        factor = y[j] + (((t-x[j])*slope[j]) >> 9)
    return term, (term*factor) >> 22


class Rows:
    def __init__(self, raw):
        self.m, self.put, self.run = fixture(raw, image(raw))
        self.ctx = self.m.context_save()
        self.ram = bytes(self.m.mem_read(RAM, 0x12000))
        self.written = []
        self.m.hook_add(uc.UC_HOOK_MEM_WRITE, self.record, begin=HISTORY, end=HISTORY+4*N-1)
        self.m.ctl_flush_tb()

    def record(self, cpu, kind, addr, size, value, _):
        self.written.append((addr, size))

    def init(self, nibble, coeff, per_zone, total, split):
        m = self.m
        m.context_restore(self.ctx)
        m.mem_write(RAM, self.ram)
        self.put(CTRL, 0x11000 | (nibble << 2), 2 << 24)
        self.put(CTRL + 0x24, (split-1) << 16, 35 << 16 | split)
        self.put(RAM + 0xC34, (1 << 19) | (per_zone << 9) | (total << 15))
        self.put(RAM + 0x6334, *coeff)
        self.run(0x9E0, 0xA16, r4=CACHE, r5=CTRL, r6=0)
        self.run(0xA16, 0xA64)
        self.run(0x34EA, 0x3584, r0=0, sp=STACK)
        self.run(0x3584, 0x35C4, r9=STATE)
        assert get(m, STATE+0x1D, "BB") == (per_zone, total)
        assert get(m, STATE+0xFC, "II") == (0x5000, 0x5000+112*split)
        assert get(m, STATE+0x30, "B")[0] == 1
        self.put(STATE+0x34, TABLE)
        self.put(TABLE+0x68, 315)
        self.put(TABLE+0x68+48, 10502)
        self.put(HISTORY, *([0x1234]*N))
        self.split, self.coeff, self.per_zone, self.total = split, coeff, per_zone, total

    def frame(self, words, values, tick, *, due=False):
        m = self.m
        self.put(0x40298020, tick)
        self.run(0x3672, 0x36CC, sp=STACK)
        assert get(m, STATE+0x14, "I")[0] == tick
        self.run(0x3702, 0x375C, r6=RAM+0x73D8, r10=STATE, r11=1)
        scales = get(m, STATE+0x58, "HH")
        source = get(m, STATE+0x34, "I")[0]
        assert scales == tuple(get(m, source+0x68+48*i, "H")[0] for i in range(2))
        self.put(RAM+0x6760, 2)
        self.run(0x3474, 0x34E6, sp=STACK)
        assert get(m, RAM+0x6C80, "I")[0] == 2
        self.put(VALUES, *values)
        m.mem_write(PACKET, pack(f">{N}H", *words))
        reset = get(m, STATE+0x30, "B")[0]
        old = get(m, HISTORY, f"{N}I")
        self.written.clear()
        for row in range(36):
            self.run(0x388A, 0x3B96 if row == 35 else 0x3C08, sp=STACK)
            assert get(m, STATE+8, "I")[0] == row+1
        sums = get(m, STATE+0x28, "Q")[0], get(m, STATE+0x168, "Q")[0]
        history = get(m, HISTORY, f"{N}I")
        terms = [contribution(v, scales[int(i >= self.split*56)], self.coeff)
                 for i, v in enumerate(words)]
        assert sums == ((sum(v & 0x1FFFFF for v in values), sum(t for t, _ in terms))
                        if self.total else (0, 0))
        if self.per_zone:
            assert self.written == [(HISTORY+4*i, 4) for i in range(N)]
            assert history == tuple(((0 if reset else old[i]) + tick*u) & MASK
                                    for i, (_, u) in enumerate(terms))
        else:
            assert not self.written and history == old
        # Stop after the interval check or the assignment of the pending flag.
        self.run(0x3C1A, 0x3B78, r8=STATE)
        assert get(m, STATE+0x1C, "B")[0] == due
        assert get(m, STATE+0x30, "B")[0] == (1-self.per_zone)
        return (*sums, history)


def replay(raw, original, changed):
    assert [i for i in range(35) if original[i] != changed[i]] == [0, 1]
    assert all(0 <= v < 1 << 31 for v in (*original, *changed))
    assert all(original[j] < original[j+1] for j in range(3, 13))
    rows = Rows(raw)
    words = tuple((i*7919) & 0xFFFF for i in range(N))
    values = tuple(523*i for i in range(N))
    frames = 0
    for split, flags in product((20, 24), ((1, 1), (0, 1), (1, 0))):
        ref = None
        for bits in range(16):
            rows.init(bits, original, *flags, split)
            pair = (rows.frame(words, values, 4), rows.frame(words[::-1], values, 5))
            if ref is None:
                ref = pair
            assert pair == ref
            frames += 2
    assert frames == 192
    print("192 frames, bit combinations 0..15. Two sums and each of 2,016 histories checked.")

    def one(packet, levels=values, stats=original):
        rows.init(15, stats, 1, 1, 20)
        return rows.frame(packet, levels, 4)

    # Exchange left and right without permuting the separate 21-bit inputs.
    half = ((0,)*28 + (0x3FFF,)*28)*36
    before = one(half)
    after = one(half[::-1])
    assert before[:2] == after[:2] and before[2] == after[2][::-1]
    assert all(a != b for a, b in zip(before[2], after[2]))
    assert one(half) == before
    # The other data plane has a separate aggregate.
    altered = one(half, (values[0]+1, *values[1:]))
    assert altered[0] == before[0]+1 and altered[1:] == before[1:]
    # Keep the same 16-bit inputs when isolating a change of coefficients.
    assert one(half, stats=changed) == before
    a, b = one(words), one(words, stats=changed)
    assert a[0] == b[0] and a[1] != b[1] and a[2] != b[2]
    assert all(v & 0x8000 or u == w for v, u, w in zip(words, a[2], b[2]))
    assert one(words) == a
    print("8 control frames. Mirror: both sums equal, all histories differ. Original replay exact.")
    print("Same mixed packets: replacing the first two coefficients changed one sum and zone history.")


def audit(raw, vendor=None, saved=None):
    key = sha256(raw).hexdigest()
    check(__debug__ and key in VERSIONS, "pinned DCP and assertions required")
    name, shift = VERSIONS[key]
    config(raw, shift)
    if key == REFERENCE:
        check(vendor and sha384(vendor).hexdigest() == columns.VENDOR, "J604 public DVEn required")
    samples = [columns.fixture()[0]]
    if saved:
        samples.append(columns.read_blob(saved/"A-original.adcl"))
    for n, mini in enumerate(samples):
        print(name, "synthetic BCAL" if not n else "existing local BCAL, aggregate checks only")
        coeff = []
        for source in (mini, columns.subset(mini, 15)):
            if key == STAGED:
                coeff.append(staged.trial(raw[4096:], source)[1])
            else:
                coeff.append(columns.trial(raw[4096:], vendor, source, 0)[1])
        replay(raw, *coeff)
    print("Synthetic LTS inputs. No modeled LEC computation or panel response.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--apple", action="store_true", help="26B123 public Apple files in memory")
    group.add_argument("--files", nargs=2, type=Path, metavar=("DCP_26B123", "J604_DVEN"))
    group.add_argument("--staged", action="store_true", help="staged J604 26D5036l")
    group.add_argument("--file", type=Path, help="decompressed J604 26D5036l")
    parser.add_argument("--pair", type=Path, help="optional existing directory with A-original.adcl")
    args = parser.parse_args()
    if args.staged or args.file:
        raw = args.file.read_bytes() if args.file else dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
        audit(raw, saved=args.pair)
    else:
        public = apple() if args.apple else tuple(p.read_bytes() for p in args.files)
        audit(*public, saved=args.pair)
