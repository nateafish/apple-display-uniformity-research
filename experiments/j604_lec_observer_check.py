"""Pair observed Thumb replays with fresh engines without window read hooks.

Both sides are private RAM. The scheduler needs two ready inputs outside
the display windows. LCD logging is omitted on both sides after enqueue.
"""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path
from struct import pack

import j604_lec_lcd_step as lcd
import j604_lec_pending_las as las
import j604_lec_reload_groups as groups
from j604_lec_lus_poll import REQUEST
from j604_lec_packet_lanes import CODE, GAP, Lane, N, get, reg, uc

REGS = tuple(getattr(reg, "UC_ARM_REG_"+s) for s in (
    *(f"R{i}" for i in range(13)), "SP", "LR", "PC", "XPSR"))


class Pair:
    def __init__(self, owner, counts, kind):
        self.primary = m = owner.cpu
        self.other = o = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_MCLASS | uc.UC_MODE_THUMB)
        self.regions = []
        for lo, hi, perm in m.mem_regions():
            size = hi+1-lo
            o.mem_map(lo, size, perm)
            if perm & uc.UC_PROT_EXEC:
                o.mem_write(lo, bytes(m.mem_read(lo, size)))
            else:
                self.regions.append((lo, size))
        self.writes = ([], [])
        for side, engine in enumerate((m, o)):
            engine.hook_add(uc.UC_HOOK_MEM_WRITE, self.store, side,
                            begin=0x40000000, end=0xffffffff)
        self.counts, self.kind = counts, kind
        if kind == "scheduler":
            for p in groups.POLLS:
                o.hook_add(uc.UC_HOOK_MEM_READ, self.ready, begin=p, end=p+3)
        if kind == "LCD":
            self.resume = lcd.CODE+owner.resume+1
            pc = lcd.CODE+owner.log
            o.hook_add(uc.UC_HOOK_CODE, self.tail, begin=pc, end=pc)
        owner.cpu = self

    def __getattr__(self, attr):
        return getattr(self.primary, attr)

    def ctl_flush_tb(self):
        self.primary.ctl_flush_tb()
        self.other.ctl_flush_tb()

    def store(self, m, kind, a, size, value, side):
        self.writes[side].append((a, size, value))

    def tail(self, m, pc, *_):
        assert m.reg_read(reg.UC_ARM_REG_LR) == self.resume
        m.reg_write(reg.UC_ARM_REG_PC, self.resume)

    def ready(self, m, k, a, n, *_):
        assert n == 4
        m.mem_write(a, pack("<I", get(m, a, "I")[0] | (1 << 17)))

    def emu_start(self, start, end, *args, **kw):
        m, o = self.primary, self.other
        for w in self.writes:
            w.clear()
        o.reg_write_batch(tuple(zip(REGS, m.reg_read_batch(REGS), strict=True)))
        for lo, size in self.regions:
            o.mem_write(lo, bytes(m.mem_read(lo, size)))
        for engine in (m, o):
            engine.emu_start(start, end, *args, **kw)
        left, right = self.writes
        assert left == right, (hex(start), len(left), len(right))
        assert m.reg_read_batch(REGS) == o.reg_read_batch(REGS), (
            hex(start), m.reg_read_batch(REGS), o.reg_read_batch(REGS))
        for lo, size in self.regions:
            assert m.mem_read(lo, size) == o.mem_read(lo, size), (hex(start), hex(lo))
        self.counts[self.kind] += 1
        self.counts["stores"] += len(left)
        for a, n, value in left:
            if a == REQUEST:
                assert n == 4 and value in (0x10100, 0x11111111)
                self.counts[hex(value)] += 1
        self.counts["mode steps"] += int(start == CODE+GAP+0x63ce+1)

def scheduled(raw, vendor):
    counts = Counter()

    def factory(body):
        obj = groups.Session(body)
        Pair(obj, counts, "scheduler")
        return obj

    groups.audit(raw, vendor, factory=factory)
    assert counts["mode steps"] == 1440
    # 108 x 4 enabled starts, 36 x 4 enabled resumes and 36 x 4
    # enabled restarts, with two requests each. Job writes are separate.
    assert counts["0x10100"] == 1440 and counts["0x11111111"] == 1080
    print("BLM", dict(counts))
    return counts


def standby(raw):
    counts = Counter()
    name = "26B123" if sha256(raw).hexdigest() == las.REFERENCE else "26D5036l"
    emit = las.descriptor(name, raw[4096:])
    obj = Lane(raw, las.image(raw))
    log = []
    for base, size in ((0x40710000, 8192), (0x50000000, 4096), (0x50004000, 4096),
                       (0x50020000, 4096), (0xe000e000, 4096)):
        obj.cpu.mem_map(base, size, 3)
    obj.cpu.hook_add(uc.UC_HOOK_MEM_WRITE | uc.UC_HOOK_MEM_READ,
                     lambda m, k, p, n, v, ctx: log.append((k, p, n)),
                     begin=0x40710000, end=0x40711fff)
    Pair(obj, counts, "standby")
    for h, w, split in ((36, 56, 20), (36, 56, 24), (40, 64, 22), (40, 64, 27)):
        desc = emit(h, w, las.TEST_VALUE)
        for bits, phase in product(range(16), las.POINTS):
            las.trial(obj, desc, h, w, split, bits, phase, log)
    assert not counts["0x10100"]
    print(name, "standby", dict(counts))
    return counts


def pages(raw, vendor, source):
    counts = Counter()
    obj = lcd.LCD(source)
    Pair(obj, counts, "LCD")
    for group in (0, 2):
        pair = [lcd.matrix(obj, lcd.Pages(raw, vendor, group, zero=z))
                for z in (False, True)]
        assert pair[0] == pair[1]
    assert obj.calls == 12052 and counts["LCD"] == obj.calls*2
    print(obj.name, dict(counts))
    return counts


def packets(raw):
    counts = Counter()
    obj = Lane(raw, las.image(raw))
    Pair(obj, counts, "packet")
    for bits, single in product(range(16), (0, 1)):
        obj.prepare(bits, single, 20)
        for i, size in enumerate([N] if single else [1120, 896]):
            obj.submit(bits, single, 20, 1-i, 1, 1, bytes([i+1, 37])*size)
        obj.rows(tuple(range(N)))
    print("Packet and LTS", dict(counts))
    return counts


def audit(raw, vendor, staged=None):
    assert sha256(raw).hexdigest() == lcd.REFERENCE
    if staged is not None:
        assert sha256(staged).hexdigest() == lcd.STAGED
    total = scheduled(raw, vendor)
    for source in (raw, staged):
        if source is not None:
            total += packets(source)
            total += standby(source)
            total += pages(raw, vendor, source)
    print("Compared with a second engine.", dict(total))
    return total


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN"))
    other = parser.add_mutually_exclusive_group()
    other.add_argument("--staged", action="store_true")
    other.add_argument("--second", type=Path)
    args = parser.parse_args()
    main, vendor = lcd.apple() if args.apple else (p.read_bytes() for p in args.files)
    second = args.second.read_bytes() if args.second else None
    if args.staged:
        from j604_lec_register_sources import sources
        second = sources(argparse.Namespace(file=None, staged=True))[0][-1]
    audit(main, vendor, second)
