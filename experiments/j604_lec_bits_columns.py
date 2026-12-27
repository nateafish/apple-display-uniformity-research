"""Cross four LEC bits with 16 actual DCP packing results in emulated RAM.

Only the written LEC words are overlaid on the synthetic job fixture. No
hardware execution or inference about the electrical use of a table.
"""

import argparse
from collections import Counter
from hashlib import sha256, sha384
from pathlib import Path
from struct import pack, pack_into, unpack_from

import j604_lec_columns as columns
import j604_lec_staged as staged
from bcal_isolation import GROUPS, N
from j604_lec_cache_reads import observers
from j604_lec_m3_control import (
    CACHE, CTRL, JOBS, PORT, RAM, REFERENCE, SAVED, STACK, STAGED, VERSIONS,
    apple, check, dcp_file, image, job, reg, uc,
)

END = 0x20640
BITS = 0x3C
WINDOWS = [(PORT+o, PORT+o+4*N*n) for o, n, *_ in GROUPS]


def word(data, off):
    return unpack_from("<I", data, off)[0]


def packed(raw, vendor, mini, group, start):
    d = raw[4096:]
    results = []
    for mask in range(16):
        block = columns.subset(mini, mask)
        if vendor is None:
            trace, stats = staged.trial(d, block)
            origin, expected = staged.BANK, 26499
        else:
            trace, stats = columns.trial(d, vendor, block, group)
            origin, expected = columns.BASE, 26854
        buf = bytearray(start)
        counts = Counter()
        for a, v in trace:
            offset = a-origin
            if 0 <= offset < END:
                assert offset % 4 == 0
                pack_into("<I", buf, offset, v)
                counts[offset] += 1
        assert len(counts) == expected and counts[16] == 2
        assert not any(o in counts for o in (0x14, 0x34, 0x38))
        assert word(buf, 0x2C4) == 20646 and word(buf, 0x4C8) == 0x020104
        assert word(buf, 16) & BITS == BITS
        for lo, hi in WINDOWS:
            assert all(counts[o] == 1 for o in range(lo-PORT, hi-PORT, 4))
        if mask == 0:
            original = bytes(buf)
            coefficients = stats
        # Each generated variant must match a direct calculation on the
        # packed original, including padding and the entire gain array.
        want = bytearray(original)
        for i in range(N):
            for j in range(4):
                if mask & (1 << j):
                    off = 0x4800 + 12*i + 2*j
                    lane = unpack_from("<H", original, off)[0]
                    pack_into("<H", want, off, lane & ~0x1FFF)
        assert buf == want
        delta = [i for i in range(35) if coefficients[i] != stats[i]]
        assert delta == ([0, 1] if mask & 1 else [])
        results.append(bytes(buf))
    assert len(set(results)) == 16
    return results, coefficients


def cross(raw, vendor, mini, group):
    m, put, run, events, reset = observers(raw, image(raw))
    # Only the first 16 KiB were present in the original control fixture.
    m.mem_map(PORT+0x4000, 0x1D000, uc.UC_PROT_READ)
    start = m.mem_read(PORT, END)
    arrays, original_stats = packed(raw, vendor, mini, group, start)
    # Use a single guest load as a positive control for tracing both ends of
    # both arrays. This is not a normal job and is excluded from all totals.
    m.mem_write(PORT, arrays[0])
    m.ctl_flush_tb()
    for lo, hi in WINDOWS:
        for addr in (lo, hi-4):
            events.clear()
            run(0xA0C, 0xA0E, r5=addr)
            assert events == [(0xA0C, uc.UC_MEM_READ, addr, 4, None)]
            assert m.reg_read(reg.UC_ARM_REG_R0) == word(arrays[0], addr-PORT)
    refs = {}
    launches = 0
    for buf in arrays:
        for bits in range(16):
            control = (word(buf, 16) & ~BITS) | (bits << 2)
            for name in JOBS:
                reset()
                m.mem_write(PORT, buf)
                put(CTRL, control)
                # Keep the original coefficients even for a different packed
                # offset array. Do not load the cleared BCAL into the M3 model.
                put(RAM+0x6334, *original_stats)
                run(0x9E0, 0xA64, r4=CACHE, r5=CTRL, r6=0)
                run(0x34EA, 0x3584, r0=0, sp=STACK)
                run(0x26DE, 0x2724, r0=RAM+0x100, sp=STACK)
                job(m, put, run, name)
                assert word(m.mem_read(SAVED, 4), 0) == control
                assert m.mem_read(RAM+0x6334, 140) == stats_bytes(original_stats)
                compared = []
                access = Counter()
                for pc, kind, addr, n, val in events:
                    assert all(addr+n <= lo or addr >= hi for lo, hi in WINDOWS)
                    if addr in (CTRL, SAVED):
                        access[addr, kind] += 1
                        assert n == 4
                        if kind == uc.UC_MEM_WRITE:
                            assert val & BITS == bits << 2
                            val &= ~BITS
                    compared.append((pc, kind, addr, n, val))
                assert access == {(CTRL, uc.UC_MEM_READ): 8, (CTRL, uc.UC_MEM_WRITE): 6,
                                  (SAVED, uc.UC_MEM_READ): 1, (SAVED, uc.UC_MEM_WRITE): 1}
                assert compared == refs.setdefault(name, compared), (bits, name)
                launches += 1
    assert launches == 1536
    return launches


def stats_bytes(values):
    return pack("<35I", *values)


def audit(raw, vendor=None, saved=None):
    key = sha256(raw).hexdigest()
    check(__debug__ and key in VERSIONS, "pinned DCP with assertions on")
    if key == REFERENCE:
        check(vendor and sha384(vendor).hexdigest() == columns.VENDOR, "pinned DVEn required")
    else:
        assert key == STAGED and vendor is None
    samples = [columns.fixture()[0]]
    if saved:
        samples.append(columns.read_blob(saved/"A-original.adcl"))
    for i, mini in enumerate(samples):
        for group in ((0, 2) if vendor else (None,)):
            n = cross(raw, vendor, mini, group)
            print(VERSIONS[key][0], "existing copy" if i else "synthetic", "group", group,
                  n, "initializations and launches. Zero software accesses to either zone array.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--apple", action="store_true")
    group.add_argument("--file", type=Path, help="26D5036l")
    group.add_argument("--files", nargs=2, type=Path, metavar=("DCP_26B123", "J604_DVEN"))
    parser.add_argument("--pair", type=Path, help="existing directory with A-original.adcl")
    args = parser.parse_args()
    if args.staged or args.file:
        raw = args.file.read_bytes() if args.file else dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
        audit(raw, None, args.pair)
    else:
        data = apple() if args.apple else tuple(p.read_bytes() for p in args.files)
        audit(*data, saved=args.pair)
