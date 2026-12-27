"""Pair 127 embedded vector tables with loader descriptors and check LEC references.

The two scans are for constant terms, not all computed addresses. No IO.
"""

from collections import Counter
from hashlib import sha256
import re
from struct import unpack_from

from j604_lec_register_sources import LEC, TH, run, vectors
from pza_access import decode

BASE = 0x40000000
BLM = 0x10012000


def descriptors(raw):
    # Two supported forms: adjacent vector and text descriptors, or an
    # intervening zero-source descriptor giving the runtime padding length.
    for g in re.finditer(rb"[\x02-\x04]\0{6}", raw):
        p = g.start()-9
        if not 0 <= p <= len(raw)-48:
            continue
        src, tag, n, y, off, t, size, zero, nxt, _, tail, _ = unpack_from("<12I", raw, p)
        if not (0x100000 <= src < len(raw) and tag in (0, 0x200000, 0x400000)
                and 0x200 <= n < 0x480 and not y and not zero):
            continue
        if off == src+n and 0x2000 < size < 0x16000:
            yield src, n, 0, size
        elif not off and not t and size <= 0x100 and nxt == src+n and 0x2000 < tail < 0x16000:
            yield src, n, size, tail


def programs(name, ctrl, raw):
    va, meta = vectors(raw), sorted(descriptors(raw))
    assert len(va) == len(meta) and va
    bases = {addr-src for (addr, _, _), (src, *_) in zip(va, meta, strict=True)}
    assert len(bases) == 1 and bases <= {4096, 8192, 0x23019, 0x33000}
    for i, ((addr, sp, reset), (src, n, gap, size)) in enumerate(zip(va, meta, strict=True)):
        assert addr+n+size <= (va[i+1][0] if i+1 < len(va) else len(raw))
        pc = (reset & 0xFFFE)-gap
        assert n <= pc < n+size and gap % 4 == n % 4 == 0
        yield name, ctrl, sp, n, gap, raw[addr:addr+n+size]


def constants(ctrl, n, text):
    # Check every Thumb halfword boundary, including after literal islands.
    # For MOVT look back at most 32 bytes for a matching lower half.
    bottom = (BASE+ctrl) & ~4095
    top = bottom+0x42000
    for p in range(n, len(text)-3, 2):
        a, b = unpack_from("<HH", text, p)
        if a & 0xFBF0 == 0xF2C0 and not b & 0x8000:
            hi = ((a & 15) << 12) | ((a & 0x400) << 1) | ((b & 0x7000) >> 4) | (b & 255)
            if not bottom >> 16 <= hi <= (top-1) >> 16:
                continue
            reg = next(TH.disasm_lite(text[p:p+4], p))[3].split(",")[0]
            for j in range(p-2, max(n-2, p-34), -2):
                _, _, op, x = next(TH.disasm_lite(text[j:j+4], j))
                if op in ("movw", "mov.w", "movs") and x.startswith(reg+", #"):
                    yield p, "split", (hi << 16) | int(x.split("#")[1], 0)
                    break
            else:
                raise AssertionError("unpaired high half")
        if a & 0xF800 == 0x4800 or a in (0xF85F, 0xF8DF):
            delta = ((a & 255)*4 if a & 0xF800 == 0x4800
                     else (b & 4095)*(-1 if a == 0xF85F else 1))
            q = ((p+4) & ~3) + delta
            if 0 <= q <= len(text)-4:
                val, = unpack_from("<I", text, q)
                if bottom <= val < top:
                    yield p, "literal", val


def calibration(val):
    return 0x6B8800 <= val < 0x6BE680 or 0x6C0B40 <= val < 0x6D4640


def audit(items):
    rows = [row for item in items for row in programs(*item)]
    grouped = Counter()
    for name, ctrl, sp, n, gap, code in rows:
        bottom = ctrl & ~4095
        direct = list(decode(code, "thumb", 0, n, len(code), region=(bottom, bottom+0x42000)))
        candidates = list(constants(ctrl, n, code))
        uses = [(pc, op) for pc, op, addr, _ in direct if addr == ctrl]
        loads = [(pc, op) for pc, op, addr in candidates if addr == BASE+ctrl]
        assert bool(uses) == bool(loads)
        if sp == BLM:
            assert uses and {op for _, op in uses} == {"ldr", "str"}
            kind = "BLM"
        elif uses:
            assert sp in (0x1000C000, 0x10009800) and len(uses) == 1 and uses[0][1] == "ldr"
            assert len(loads) == 1
            kind = "LCD"
        else:
            assert not direct and not candidates
            kind = "other"
        if ctrl == LEC:
            assert not any(calibration(a) for _, _, a, _ in direct)
            assert not any(calibration(a-BASE) for _, _, a in candidates)
            if kind == "LCD":
                assert sorted(a-BASE for _, _, a in candidates) == [LEC, 0x6B553C]
            if kind == "BLM":
                assert [op for _, op, a, _ in direct if a == 0x6F5000] == ["ldr", "str", "ldr"]
        for key in ("all", "J604" if ctrl == LEC else "other layout"):
            grouped[key, kind] += 1
            grouped[key, "stores"] += sum(op == "str" for _, op in uses)
            grouped[key, "reads"] += sum(op == "ldr" for _, op in uses)
            grouped[key, "split"] += sum(op == "split" for _, op in loads)
            grouped[key, "literal"] += sum(op == "literal" for _, op in loads)
    fields = ("BLM", "LCD", "other", "reads", "stores", "split", "literal")
    for key, both in [("all", (28, 22, 77, 313, 226, 168, 7)), ("J604", (7, 7, 26, 101, 72, 45, 4))]:
        one = (1, 1, 4, 15, 11, 6, 1)
        public = tuple(x-y for x, y in zip(both, one))
        data = tuple(grouped[key, k] for k in fields)
        assert data == {1: one, 21: public, 22: both}[len(items)], data
        distinct = {sha256(b).digest() for _, ctrl, _, _, _, b in rows if key == "all" or ctrl == LEC}
        assert len(distinct) == ({1: 6, 21: 102, 22: 105} if key == "all" else
                                 {1: 6, 21: 27, 22: 30})[len(items)]
        print(key, len(distinct), "distinct vector/text segments.", dict(zip(fields, data)))


if __name__ == "__main__":
    run(audit, __doc__)
