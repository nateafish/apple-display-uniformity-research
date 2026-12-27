"""Evaluate SFM selection and replay the two-word timing cache in private RAM.

Only synthetic integer inputs and original CPU instruction windows. This
does not identify an active mode, change timings or run an actual controller.
"""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path
from struct import unpack_from

from bcal_isolation import OBJ, META, X, arm, get, put, run, uc
from j604_lec_m4_pair import SITES, source
from j604_lec_register_sources import LEC, sources
from j604_lec_t604x_presets import member, route
from j604_lec_named_writers import OFFSETS
from j604_lec_timing_modes import extract
from pza_timing_override import code

# ASR instruction in the timing choice. The three oldest images are used
# for the integer decision only. In the 21F84 bundle remove its outer
# 25-byte wrapper and use the same 4096-byte convention before alignment.
COMPARE = {
    "24B2083-t8132.dcp": 0x2bb958, "MBP-24B2083-t604xdcp.im4p": 0x2821a8,
    "iPad16-21F84-t8132dcp.im4p": 0x2bd7bc, "26B123": 0x2f8de4,
    "MacBoo-26C62-t604xdcp.im4p": 0x2ab908, "MacBoo-26C62-t8132dcp.im4p": 0x2fcee4,
    "t8132dcp.im4p": 0x2fd27c, "t604xdcp.im4p": 0x2abb90,
    "t8132dcp_restore.im4p": 0x2f9cd4, "t604xdcp_restore.im4p": 0x2a8dc4,
}
# Secondary selector entry, main table and cached store, in that order.
SLOTS = {
    "26B123": (0x87b860, 0x879c30, 0x2951f0),
    "MacBoo-26C62-t604xdcp.im4p": (0x730b60, 0x72ef90, 0x25b8bc),
    "MacBoo-26C62-t8132dcp.im4p": (0x880dd8, 0x87f198, 0x298644),
    "t8132dcp.im4p": (0x880df8, 0x87f1b0, 0x2989d0),
    "t604xdcp.im4p": (0x730b88, 0x72efb0, 0x25bb44),
    "t8132dcp_restore.im4p": (0x87cdf8, 0x87b1b0, 0x29668c),
    "t604xdcp_restore.im4p": (0x72db88, 0x72bfb0, 0x259c5c),
}


def private(d):
    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    m.mem_map(0, (len(d)+4095) & -4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(0, d)
    m.mem_map(OBJ, 0x100000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    return m


def expected(large, target, integer):
    base = ({1: 2, 4: 5} if large else {5: 6}).get(target, 0)
    if base and integer in (47, 59, 119):
        return base
    if base and integer in (50, 100):
        return base+1
    return 0


def decisions(m, d, name, full):
    a = COMPARE[name]
    large = "604x" in name
    stop = a+(0x68 if large else 0x50)
    ops = code(d, a-8, stop+4)
    assert ops[a-8] in (("mov", "x8, x0"), ("mov", "w8, w0"))
    assert ops[a] == ("asr", "w8, w8, #0x10")
    assert ops[stop] == ("ldp", "x29, x30, [sp, #0x20]")
    assert all(n in {"mov", "cmp", "b", "b.ne", "b.le", "b.eq", "asr", "lsl", "csel", "cset"}
               for pc, (n, _) in ops.items() if pc != stop)
    choices = (1, 4, 5)
    # All signed high halves. The extra edge cases vary the low half and
    # cover every small target number, including unsupported values.
    ints = range(-32768, 32768) if full else range(-1, 257)
    seen = Counter()

    def trial(target, integer, fraction):
        value = (integer << 16 | fraction) & 0xffffffff
        m.reg_write(X, value)
        m.reg_write(X+19, target)
        m.emu_start(a-8, stop, count=32)
        assert m.reg_read(arm.UC_ARM64_REG_PC) == stop
        result = m.reg_read(X)
        assert result == expected(large, target, integer)
        return result

    for i, target in product(ints, choices):
        seen[trial(target, i, 0)] += 1
    assert {k: v for k, v in seen.items() if k} == (
        {2: 3, 3: 2, 5: 3, 6: 2} if large else {6: 3, 7: 2})
    edges = (-32768, -1, 0, 46, 47, 48, 49, 50, 51, 58, 59, 60, 99, 100, 101, 118, 119, 120, 32767)
    for target, n, frac in product(range(8), edges, (1, 32768, 65535)):
        trial(target, n, frac)
    return sum(seen.values())+8*len(edges)*3

STARTS = dict(zip(SLOTS, (0x2caef0, 0x28300c, 0x2cefe8, 0x2cf380, 0x283294, 0x2cc8c8, 0x280d88), strict=True))


def reloaded(d, name, method):
    a = STARTS[name]
    large = "604x" in name
    end = a+(0x4c if large else 0x24)
    ops = code(d, a-0x34, end)
    assert ops[a-0x34] == ("mov", "x1, xzr")
    assert ops[a-0x2c] == ("add", "x2, sp, #0xc")
    assert ops[a-0x1c] == ("mov", f"x17, #{method-0x340:#x}")
    assert ops[a-0xc] == ("blraa", "x8, x16")
    assert ops[a-8] == ("ldr", "w8, [sp, #0xc]")
    assert ops[a-4][0] == "ldr" and ops[a-4][1].startswith("w9, [x23,")
    # The compare uses the second output, never the return flag in w0.
    groups = {}
    for flag, i in product(range(2), range(8)):
        pos = route(ops, a, end, {"w8": i, "w9": flag})
        if i not in ((3, 6) if large else (7,)):
            assert pos is None
            groups[flag, i] = ()
            continue
        words = tuple((k, v) for _, k, v in extract(d, pos, pos+0xac))
        assert tuple(k for k, _ in words) == OFFSETS[:9]
        assert tuple(v for _, v in words) == (
            2 << 24, *((0x1a0000, 0x27001b) if i == 6 else (0x170000, 0x230018)), *([0x450000]*6))
        groups[flag, i] = words
    assert all(groups[0, i] == groups[1, i] for i in range(8))
    return groups

def cached(m, d, name):
    slot, main, store = SLOTS[name]
    method = 0x8b0 if name == "26B123" else 0x8b8
    offset = 0x5c44 if name == "26B123" else 0x608c
    target_slot = 0x550 if name in SITES else 0x548
    selector, = unpack_from("<I", d, slot)
    target, = unpack_from("<I", d, main+target_slot)
    read, = unpack_from("<I", d, slot-0x340)
    a = COMPARE[name]
    assert selector == a-0xd8
    seq = code(d, selector, a)
    assert seq[selector] == ("sub", "x0, x0, #0x10")
    assert seq[selector+0x60] == ("mov", f"x17, #{target_slot:#x}")
    assert seq[selector+0x74] == ("mov", "w19, w0")
    assert seq[a-0x24] == ("mov", "w1, #1")
    assert seq[a-0x14] == ("ldr", "x8, [x16, #0xf0]!")
    assert seq[a-0xc] == ("blraa", "x8, x16")
    assert code(d, target+0x64, target+0x68)[target+0x64] == ("ldr", "w0, [x19, #0x370]")
    call = code(d, store-0x288, store+4)
    assert call[store-0x288] == ("mov", f"w9, #{offset:#x}")
    assert call[store-0x26c] == ("add", "x25, x0, x9")
    assert call[store-0x14] == ("mov", f"x17, #{method:#x}")
    assert call[store-4] == ("blraa", "x8, x16")
    assert call[store] == ("str", "w0, [x25]")
    assert code(d, read+44, read+48)[read+44] == ("ret", "")
    groups = reloaded(d, name, method)
    put(m, META+0x80, "Q", OBJ)
    # Old and new values can be different. Request the second output only
    # as in reload, or ask for either/both, and verify the return flag.
    for old, new, outputs in product(range(8), range(8), range(4)):
        put(m, OBJ+offset-4, "II", old, 0xffffffff)
        run(m, store, store+4, x0=new, x25=OBJ+offset)
        put(m, META+256, "II", 100, 101)
        run(m, read, read+44, x0=META, x1=META+256 if outputs & 1 else 0,
            x2=META+260 if outputs & 2 else 0)
        assert m.reg_read(X) == int(old != new)
        assert get(m, META+256, "II") == (old if outputs & 1 else 100, new if outputs & 2 else 101)
        if outputs == 2:
            selected = get(m, META+260, "I")[0]
            assert groups[0, selected] == groups[1, new]
        assert get(m, OBJ+offset-4, "II") == (old, new)
    return 256


def audit(family, decoded, full=False):
    items = {name: raw for name, ctrl, raw in family if ctrl == LEC and name in COMPARE}
    assert set(decoded) == set(SITES)
    assert all(sha256(v).hexdigest() == source(k)["sha256"] for k, v in decoded.items())
    items.update(decoded)
    assert set(items) == set(COMPARE)
    counts = Counter()
    distinct = set()
    for name, raw in items.items():
        if name.startswith("iPad16"):
            assert raw[33:37] == b"DNUB"
            raw = raw[25:]
        d = raw[4096:]
        m = private(d)
        a = COMPARE[name]
        distinct.add(d[a-8:a+(0x68 if "604x" in name else 0x50)])
        counts["decisions"] += decisions(m, d, name, full)
        if name in SLOTS:
            counts["cache"] += cached(m, d, name)
    assert len(distinct) == 4 and counts["cache"] == 1792
    assert counts["decisions"] == 10*(3*(65536 if full else 258)+456)
    print("10 timing selectors, 4 distinct decision sequences,", counts["decisions"], "choices.")
    print("7 modern selector slots, 1792 cached value pairs and output requests.")


def main():
    if not __debug__:
        raise ValueError("use assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    opt = parser.add_mutually_exclusive_group(required=True)
    opt.add_argument("--files", type=Path, help="register suite directory")
    opt.add_argument("--apple", action="store_true", help="public family and M4 members in memory")
    parser.add_argument("--full", action="store_true", help="all signed 16-bit integer parts")
    args = parser.parse_args()
    args.file = args.staged = None
    audit(sources(args), {k: member(k, args.files) for k in SITES}, args.full)


if __name__ == "__main__":
    main()
