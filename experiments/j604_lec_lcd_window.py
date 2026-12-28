"""Resolve the LCD temperature/LUS names and the second M4 write window.

Only pinned public firmware members. No display, driver or device interface.
"""
import argparse
import re
from collections import Counter
from pathlib import Path
from struct import pack, unpack_from

from j604_lec_ah_windows import EARLY, LATE, image
from j604_lec_embedded_maps import TH, constants, decode, descriptors, programs
from j604_lec_lcd_family import CODE, extract, offset, register, uc
from j604_lec_stream_flow import BIAS, CTRL

STROBE, LENGTH = 0x16b5544, 0x16b5648
SOURCE = b"ctrlm3_pcc2d.c"
LUS = b"pcc2d_luslut_piodma_context"
TEMP = b"pcc2d_blm_get_fully_sloped_temperature_index"
NAMES = b"\0".join([SOURCE, LUS, TEMP, b""])


def target(raw, compact):
    """Locate the diagnostic names after reassembling descriptor order."""
    a = raw.index(compact)
    assert raw.startswith(NAMES, a+len(compact))
    src, n, gap, text = next(
        row for row in descriptors(raw)
        if a-row[0] in (4096, 8192, 0x23019, 0x33000))
    marker = src+len(compact)
    i, = [m.start() for m in re.finditer(re.escape(pack("<I", src)), raw)
          if unpack_from("<I", raw, m.start()+8)[0] == n]
    loaded = 0
    for p in range(i, i+160, 16):
        begin, _, length, reserved = unpack_from("<4I", raw, p)
        assert not reserved
        if begin and begin <= marker < begin+length:
            assert marker+len(NAMES) <= begin+length
            return CODE+loaded+marker-begin, n, n+text, gap
        loaded += length
    raise AssertionError("names not in the expected load descriptors")


def diagnostics(b, n, end, address):
    """Run only argument setup. Stop at the call to the diagnostic routine."""
    candidates = []
    rows = list(TH.disasm_lite(b[n:end], n))
    for i, (p, _, op, arg) in enumerate(rows):
        if op == "ldr" and arg.startswith("r0, [pc, #"):
            at = ((p+4) & ~3)+offset(arg)
            if at+4 > end or unpack_from("<I", b, at)[0] != address:
                continue
        elif op != "movw" or arg != f"r0, #{address-CODE:#x}":
            continue
        stop, _, op, dst = next(row for row in rows[i:i+7] if row[2] == "bl")
        cpu = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_MCLASS | uc.UC_MODE_THUMB)
        cpu.mem_map(CODE, 0x10000, 5)
        cpu.mem_write(CODE, b[:end])
        cpu.emu_start(CODE+p+1, CODE+stop, count=8)
        assert cpu.reg_read(register("pc")) == CODE+stop
        file, func, line = (cpu.reg_read(register(f"r{j}")) for j in range(3))
        assert file == address
        candidates.append((func-address, p, line, dst))
    assert sorted(v[0] for v in candidates) == [15, 43]
    assert len({v[-1] for v in candidates}) == 1
    return {i: (p, line) for i, p, line, _ in candidates}, rows


def fields(rows, pc):
    # The instructions load the row by a 52-byte stride. Derive the RAM
    # offsets from code, independently of the names and descriptor scans.
    values = {p: offset(a) for p, _, op, a in rows if op == "movw"}
    start, = [v-112 for p, v in values.items() if pc-50 <= p < pc and v != 0x5544]
    assert start+4 in values.values()
    temp, = [p for p, v in values.items() if v == start+632]
    assert any(op.startswith("mov") and a.endswith(", #0x34")
               for p, _, op, a in rows if pc-75 <= p < pc)
    assert any(op.startswith("ldrb") and a.endswith(", #0x14]")
               for p, _, op, a in rows if pc-75 <= p < pc)
    assert any(op.startswith("and") and a.endswith(", #0x1f")
               for p, _, op, a in rows if pc-16 <= p < pc)
    assert any(op.startswith("and") and a.endswith(", #0xf")
               for p, _, op, a in rows if temp < p < temp+20)
    return start, temp


def member(name, raw):
    compact = extract(name, CTRL, raw)[-1]
    base, n, stop, gap = target(raw, compact)
    names, rows = diagnostics(compact, n, stop, base)
    hits = []
    num = 0
    block = CTRL+BIAS
    region = (block & ~4095, (block & ~4095)+0x42000)
    for _, _, _, vector, _, b in programs(name, CTRL, raw):
        num += 1
        direct = list(decode(b, "thumb", 0, vector, len(b), region=region))
        terms = list(constants(block, vector, b))
        if b != compact[:stop]:
            assert not terms and not direct
            continue
        assert vector == n and len(terms) == 1
        kind = "split" if name in EARLY else "literal"
        assert terms[0][1:] == (kind, 0x40000000+STROBE)
        assert len(direct) == 2 and all(row[1] == "str" for row in direct)
        pair = tuple(a for _, _, a, _ in direct)
        assert pair == ((LENGTH, STROBE) if name in EARLY else (STROBE, LENGTH))
        pc, = [p for p, _, a, _ in direct if a == LENGTH]
        header, temp = fields(rows, pc)
        hits.append((header, temp, kind))
    (header, temp, kind), = hits
    assert gap == 32
    return num, header, base-CODE-len(compact), tuple(names[j][1] for j in (15, 43)), kind

def audit(modern):
    assert set(modern) == set(EARLY) | set(LATE)
    rows = {k: member(k, raw) for k, raw in modern.items()}
    assert sum(v[0] for v in rows.values()) == 56
    assert Counter(v[1] for v in rows.values()) == {
        0x2780: 1, 0x2900: 1, 0x698c: 1, 0x29a4: 4, 0x6a30: 3}
    assert Counter(v[2] for v in rows.values()) == {32: 4, 42: 2, 234: 4}
    assert Counter(v[3] for v in rows.values()) == {(253, 367): 1, (254, 368): 2, (267, 376): 7}
    for k, (num, header, gap, lines, kind) in rows.items():
        print(k, num, hex(header), hex(header+632), "name shift", hex(gap), lines, kind)
    print("56 programs, 10 LCD pairs. Both names resolved at diagnostic calls. No traffic observed.")
    return {k: row[1] for k, row in rows.items()}


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--files", type=Path)
    args = parser.parse_args()
    audit({n: image(n, args.files) for n in (*EARLY, *LATE)})
