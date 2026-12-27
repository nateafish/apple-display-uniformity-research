"""Distinguish PC-relative constants from stream offsets in four M4 DCP files.

Static address arithmetic and four synthetic BCAL geometries. No changes
to firmware, hardware calls, measured outputs or private records.
"""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from struct import pack, unpack_from

from j604_lec_embedded_maps import calibration
from j604_lec_m4_pair import (MANIFEST, SITES, apple_member, contrast, images, replay,
                             source, verify_grid)
from j604_lec_named_writers import argument
from pza_access import decode
from pza_timing_override import code

BIAS = 0x10000000
LED = (0x298038, 0x448028, 0x479904, 0x479928, 0x14f810)
CTRL, ARRAY = 0x6b4010, 0x6b4014
EXAMPLE = 0x6b9bf8


def sections(raw):
    first = 32
    assert unpack_from("<I", raw, first)[0] == 25
    assert raw[first+8:first+15] == b"__TEXT\0"
    for i in range(unpack_from("<I", raw, first+64)[0]):
        off = first+72+80*i
        name = raw[off:off+16].rstrip(b"\0").decode()
        pos, length, file_at = unpack_from("<QQI", raw, off+32)
        yield name, pos, pos+length, file_at


def selected(addr):
    return 0x6b4000 <= addr < 0x6e1840 or addr in LED


def scan(raw, bias):
    (name, low, end, start), *_ = sections(raw)
    assert (name, low, start) == ("__text", 0, 4096)
    # Change only the base of the instruction decoder. The input bytes,
    # register-stream offsets and geometry are identical on both passes.
    for pc, op, addr, arg in decode(raw, "arm", bias-start, start, start+end,
                                     region=(min(LED), bias+0x6e1840)):
        if selected(addr) or selected(addr-bias):
            yield pc-bias, op, addr, arg


def classify(raw, large):
    original = Counter(scan(raw, 0))
    shifted = list(scan(raw, BIAS))
    assert original == Counter((pc, op, addr % BIAS, arg) for pc, op, addr, arg in shifted)
    moved = Counter()
    fixed = []
    for pc, op, addr, arg in shifted:
        if addr < BIAS:
            fixed.append((pc, op, addr, arg))
        elif calibration(addr-BIAS):
            label, = (name for name, lo, hi, _ in sections(raw) if lo <= addr-BIAS < hi)
            moved[label] += 1
    assert Counter(op for _, op, addr, _ in fixed if addr == CTRL) == {
        "str": 3, "ldr": 2, "blraa": 2, "braa": 1}
    grid = [(op, addr) for _, op, addr, _ in fixed if calibration(addr)]
    assert grid == [(op, addr) for addr in (0x6c0b40, 0x6c0b40, 0x6b8800, 0x6b8800)
                    for op in ("str", "blraa")]
    assert not [a for _, _, a, _ in fixed if 0x6be680 <= a < 0x6c0000 or 0x6d4640 <= a < 0x6d9b40]
    assert sum(addr == ARRAY and op == "blraa" for _, op, addr, _ in fixed) == (13 if large else 7)
    return fixed, moved


def profiles(d, fixed, large):
    grouped = Counter()
    locations = set()
    for pc, op, addr, arg in fixed:
        if addr != ARRAY or op != "blraa":
            continue
        assert arg == "arg1" and argument(d, pc) == 2 << 24
        block = code(d, pc+4, pc+32)
        (op1, reg), (op2, inc), (op3, load) = (block[pc+i] for i in (8, 16, 28))
        name = reg.split(",")[0]
        assert op1 == "adrp" and op2 == "add" and inc.startswith(f"{name}, {name}, #")
        assert op3 == "ldr" and load.startswith(f"w2, [{name}, x") and load.endswith("lsl #2]")
        loc = int(reg.split("#")[1], 0)+int(inc.split("#")[1], 0)
        a, b, *unused = unpack_from("<8I", d, loc)
        assert not a & 65535 and (a >> 16)+1 == b & 65535 and unused == [0x450000]*6
        shape = ((b >> 16)+1, b & 65535)
        grouped[shape] += 1
        if shape == (40, 22):
            locations.add(loc)
    expected = Counter({(36, 20): 4, (36, 24): 2, (44, 25): 1})
    if large:
        expected.update({(40, 22): 4, (40, 27): 2})
    assert grouped == expected
    for addr, expected_values in [
        (0x448028, {0x2438: 2, 0x2840: 2} if large else {0x2438: 2}),
        (0x479904, {0x8000: 4 if large else 2}),
        (0x479928, {1: 4 if large else 2}),
        (0x14f810, {0x301: 8 if large else 24}),
    ]:
        matches = [(pc, op, r) for pc, op, a, r in fixed if a == addr]
        assert all((op, r) == ("blraa", "arg1") for _, op, r in matches)
        assert Counter(argument(d, p) for p, _, _ in matches) == expected_values
    return locations


def axis_check(trace, geometry):
    rows, columns = geometry
    expected = {}
    for offset, extent, count in ((0x980, 3024, columns), (0xa98, 1964, rows)):
        pitch = int(extent/count+0.5)
        expected.update((offset+4*i, pitch//2+pitch*i) for i in range(count))
    assert [(a, v) for a, v in trace if 0x980 <= a < 0xb38] == list(expected.items())
    # With no RXTK supplied, both column counts take the >27 branch.
    assert [v for a, v in trace if a == 0x16a0] == [0x6600 | ((columns+0x65) & 127)]
    return [(a, v) for a, v in trace if a not in expected and a != 0x16a0
            and not (0x4800 <= a < 0xc000 or 0xcb40 <= a < 0x25b40)]


def geometries(d, sites):
    index, pos = divmod(EXAMPLE-0x6b8800, 12)
    assert (index, pos) == (426, 0)
    common = None
    check_pc = sites[0]+0x2c89e4
    region = code(d, check_pc, check_pc+0xa8)
    assert region[check_pc] == ("cmp", "w9, #0x1b")
    assert region[check_pc+8] == ("mov", "w9, #0x65")
    assert region[check_pc+24] == ("csel", "w20, w9, w8, hi")
    assert region[check_pc+0x90] == ("add", "w8, w8, w20")
    assert region[check_pc+0x94] == ("bfxil", "w2, w8, #0, #7")
    for shape in ((36, 56), (40, 56), (36, 64), (40, 64)):
        size = shape[0]*shape[1]
        rows = [tuple(1+(i*17+q*103) % 3000 for q in range(6)) for i in range(size)]
        samples = b"".join(pack("<6H", *row) for row in rows)
        baseline = replay(d, sites, samples, shape)
        verify_grid(baseline, rows)
        assert len(baseline) == 8604+sum(shape)+13*size
        others = axis_check(baseline, shape)
        if common is None:
            common = others
        assert others == common and len(others) == 8603
        assert [v for a, v in baseline if a == 16] == [0x1103c]*2
        assert [v for a, v in baseline if a == 0x2c4] == [20646]
        assert [v for a, v in baseline if a == 0x4c8] == [0x020104]
        for mask in (0, 3, 4, 8, 16, 32, 60):
            source = bytearray(samples)
            for j in range(6):
                if mask & (1 << j):
                    for off in range(j*2, len(source), 12):
                        source[off:off+2] = bytes(2)
            actual = replay(d, sites, bytes(source), shape) if mask else baseline
            assert actual == contrast(baseline, rows, mask)
            v, = (v for a, v in actual if a+0x6b4000 == EXAMPLE)
            assert v & 65535 == (0 if mask & 4 else rows[index][2])
            assert v >> 16 == (0 if mask & 8 else rows[index][3])


def audit(decoded):
    writes = None
    for name, specs in SITES.items():
        raw = decoded[name]
        assert sha256(raw).hexdigest() == source(name)["sha256"]
        large = name.startswith("t604x")
        restore = "_restore" in name
        fixed, moved = classify(raw, large)
        if large:
            assert moved == ({"__cstring": 1483, "__const": 16} if restore else
                             {"__cstring": 1234, "__const": 105, "__chain_starts": 3})
        else:
            assert not moved
        d = raw[4096:]
        examples = profiles(d, fixed, large)
        assert examples == ({0x6b6400 if restore else EXAMPLE} if large else set())
        dest = Counter(a for p, op, a, r in fixed if op == "str" and 0x6b4000 <= a < 0x6e1840)
        if writes is None:
            writes = dest
        assert sum(dest.values()) == 63 and dest == writes
        assert dest[CTRL] == 3 and dest[0x6c0b40] == dest[0x6b8800] == 2
        geometries(d, specs)
        print(name, sum(moved.values()), "moving PZA-range terms, 8 fixed.",
              "28 BCAL cases. Four geometries, no observed hardware data.")


def main():
    if not __debug__:
        raise ValueError("use assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--apple", action="store_true", help="public 26D5036g members in RAM")
    group.add_argument("--files", type=Path, help="same layout as j604_lec_m4_pair")

    args = parser.parse_args()

    def read(pin):
        return apple_member(pin) if args.apple else (args.files / pin["member"]).read_bytes()

    audit(images(read(MANIFEST), {k: read(source(k)) for k in SITES}))


if __name__ == "__main__":
    main()
