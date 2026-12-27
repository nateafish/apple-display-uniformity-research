"""Compare t604x base, timing and BLM reload arguments with J604.

Read-only analysis of pinned, public DCP members. No display or driver calls.
Offsets refer to each separate inner program, not machine addresses.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import unpack_from

from j604_lec_m4_pair import apple_member, normalized, source
from j604_lec_named_writers import OFFSETS, PATHS
from j604_lec_timing_modes import BASE, code, emitted, extract

J604 = "t8132dcp.im4p"
C62 = "MacBoo-26C62-t604xdcp.im4p"
# Changes in code layout relative to 26D5036g t604x release.
# (switch dispatch, writers, BLM reload, name lookup, name table).
LAYOUTS = {
    "t604xdcp.im4p": (0, 0, 0, 0, 0x72eee8),
    "t604xdcp_restore.im4p": (-0x1214, -0x3858, -0x250c, -0x2ed4, 0x72bee8),
    C62: (-0x280, -0x2c0, -0x288, -0x288, 0x72eec8),
}
BASES = (0x2e72d8, 0x2ec53c, 0x2f3f3c, 0x2f91a0)
ENDS = (0x2eabc4, 0x2efe2c, 0x2f7828, 0x2fca90)
MODES = (0x20bd44, 0x20c714, 0x20d11c, 0x20dae4, 0x20e4f8, 0x20ef18, 0x20f93c, 0x2103a0)
SFM = (3, 3, 6, 6, 2, 5, 2, 5)
JOINS = {0x20c6f8: 0x20d0c8, 0x20d108: 0x210390, 0x20dad0: 0x20e498,
         0x20e4d8: 0x210df8, 0x20ef14: 0x210358, 0x20f938: 0x210dc0, 0x21039c: 0x210e04}
GROUPS = ((20, 16), (22, 18), (24, 12), (27, 13))


def spec(name):
    if name == C62:
        return json.loads(Path(__file__).with_name("pza_external_sources.json").read_text())[name]
    return source(name)


def member(name, root):
    pin = spec(name)
    data = apple_member(pin) if root is None else (root / (name if name == C62 else pin["member"])).read_bytes()
    if sha256(data).hexdigest() != pin["sha256"]:
        assert sha256(data).hexdigest() == pin["raw_sha256"]
        data = normalized(data)
    assert sha256(data).hexdigest() == pin["sha256"]
    return data


def labels(d, delta, table):
    ops = code(d, 0x2ca988+delta, 0x2caa20+delta)
    for pos, op, text in (
        (0x2ca988, "mov", "x8, xzr"),
        (0x2ca98c, "adrp", f"x9, #{table & ~4095:#x}"),
        (0x2ca994, "add", f"x9, x9, #{table & 4095:#x}"),
        (0x2ca998, "ldr", "x11, [x9, x8, lsl #3]"),
        (0x2ca9dc, "b.eq", f"#{0x2caa18+delta:#x}"),
        (0x2ca9e0, "add", "x8, x8, #1"),
        (0x2ca9e4, "cmp", "x8, #7"),
        (0x2caa18, "add", "w8, w8, #1"),
        (0x2caa1c, "str", "w8, [x19, #0x370]"),
    ):
        assert ops[pos+delta] == (op, text)
    names = [base+ext for base in ("614c", "616c") for ext in ("", "SFM2", "SFM3")]+["TV"]
    for i, text in enumerate(names):
        a, = unpack_from("<I", d, table+8*i)
        assert d.startswith(("DispTarget"+text).encode()+b"\0", a)


def subset(t):
    return {a: v for a, v in t.items() if 0x6b4000 <= a < 0x6e1840}


def unpack(rows, length):
    items = {a: v for pc, a, v in rows}
    assert len(rows) == len(items) == length
    assert tuple(subset(items)) == (OFFSETS if length in (23795, 15) else OFFSETS[:9])
    return items


def changed(left, right):
    return {a for a in left.keys() & right.keys() if left[a] != right[a]}


def route(ops, pc, end, values, stops=()):
    # Evaluate only the selector tests. Stop before any writer or load
    # from a display object can execute.
    diff = None
    for _ in range(16):
        if pc == end:
            return None
        if pc in stops:
            return pc
        op, args = ops[pc]
        r, _, val = args.partition(", #")
        if op == "cbz":
            if values[r] == 0:
                pc = int(val, 0)
                continue
        elif op == "cmp":
            diff = values[r]-int(val, 0)
        elif op.startswith("b."):
            assert diff is not None
            if {"b.eq": diff == 0, "b.ne": diff != 0, "b.gt": diff > 0}[op]:
                pc = int(args[1:], 0)
                continue
        elif op == "bl":
            return int(args[1:], 0)
        else:
            assert op == "ldr" and args in ("x0, [x19, #0x30]", "x0, [x22, #8]")
        pc += 4
    raise AssertionError("unexpected selector layout")


def targets(d, jump, shift, wake):
    main = code(d, 0x20bbd4+jump, 0x20bc38+jump)
    blm = code(d, 0x283120+wake, 0x2832e0+wake)
    sfm = code(d, 0x20bd28+jump, 0x20e4dc+jump)
    stops = {p+jump for p in MODES}
    for flag in range(2):
        for index in range(8):
            dest = route(main, 0x20bbd4+jump, 0x20bc38+jump, {"w8": flag, "w21": index})
            reload = route(blm, 0x283120+wake, 0x283258+wake, {"w8": flag, "w21": index})
            timing = route(sfm, 0x20bd28+jump, 0x20e4dc+jump, {"w8": flag, "w20": index}, stops)
            extra = route(blm, 0x283294+wake, 0x2832e0+wake, {"w9": flag, "w8": index})
            base = BASES[2*flag+int(index >= 4)]+shift
            assert dest == (base if index in (1, 4) else None)
            assert reload == (base-0x1a4 if index in (1, 4) else None)
            assert extra == (base-0x1978 if index in (3, 6) else None)
            paths = [v+jump for v, n in zip(MODES, SFM, strict=True) if n == index]
            assert timing == (paths[1-flag] if paths else None)
    assert blm[0x283278+wake] == ("mov", "x17, #0x578")
    assert blm[0x28328c+wake] == ("ldr", "w8, [sp, #0xc]")
    assert blm[0x283268+wake] == ("add", "x2, sp, #0xc")
    follow = code(d, 0x2832e0+wake, 0x2833b4+wake)
    op, spec = follow[0x2832f4+wake]
    assert op == "bl"
    conf = int(spec[1:], 0)
    assert follow[0x283300+wake] == ("tbnz", f"w8, #1, #{0x2833a8+wake:#x}")
    assert follow[0x2833b0+wake] == ("bl", f"#{conf+0xb8c:#x}")
    assert code(d, conf+0x80, conf+0x84)[conf+0x80] == ("ldrb", "w8, [x0, #0x1d0]")
    assert code(d, conf+0xb8, conf+0xbc)[conf+0xb8] == ("add", "w10, w11, w8, lsl #3")


def paths(image, name, ref):
    assert sha256(image).hexdigest() == spec(name)["sha256"]
    d = image[4096:]
    jump, shift, wake, lookup, table = LAYOUTS[name]
    labels(d, lookup, table)
    targets(d, jump, shift, wake)
    bases, modes, lanes = [], [], []
    children = {}
    for i, (a, b) in enumerate(zip(BASES, ENDS, strict=True)):
        lo, hi = a+shift, b+shift
        points = [lo-k for k in (0x1978, 0x18cc, 0x1274, 0x7dc, 0x1a4, 0)]
        children.update(zip(points[:-1], points[1:], strict=True))
        base = unpack(extract(d, lo, hi, children=children), 23795)
        assert base[0x298038] == base[0x448028] == (0x2438, 0x2840)[i % 2]
        assert base[0x479904] == 0x8000 and base[0x479928] == 1
        bases.append(base)
        lane = unpack(extract(d, points[-2], lo), 15)
        assert lane == subset(base)
        lanes.append(unpack(extract(d, points[0], points[1]), 9))
    assert all(tuple(t.items()) == tuple(bases[i % 2].items()) for i, t in enumerate(bases))
    assert list(bases[0]) == list(bases[1])
    assert len(changed(*bases[:2])) == 4451
    assert len(changed(ref[0], bases[0])) == 582
    assert (len(ref[0].keys()-bases[0]), len(bases[0].keys()-ref[0])) == (9, 6)
    joins = {k+jump: v+jump for k, v in JOINS.items()}
    for at, target in zip(MODES, SFM, strict=True):
        pairs = extract(d, at+jump, 0x210e28+jump, children=children, joins=joins)
        patch = unpack(pairs, 303)
        r = int(target >= 5)
        base = bases[r]
        assert patch.keys() <= base.keys()
        if target in (3, 6):
            assert subset(patch) == lanes[r] == lanes[r+2]
        else:
            assert subset(patch) == {a: base[a] for a in OFFSETS[:9]}
        if not r:
            other = ref[target-1]
            assert other.keys()-patch.keys() == {0x14fc78} and patch.keys() <= other.keys()
            assert changed(other, patch) == {0x14f850, 0x14fc18, 0x14fc34, 0x14fc50, 0x14fc54}
        modes.append(patch)
    groups = {v: t for v, t in zip(SFM, modes, strict=True)}
    assert all(list(groups[v].items()) == list(t.items()) for v, t in zip(SFM, modes, strict=True))
    expect = {2: (185, 20), 3: (617, 55), 5: (211, 25), 6: (701, 56)}
    for tag, patch in groups.items():
        marker, count = expect[tag]
        assert all(patch[a] == marker for a in (0x2a0038, 0x434020, 0x448120))
        assert len(changed(bases[int(tag >= 5)], patch)) == count
    for t, n in ((2, 55), (5, 59)):
        diffs = changed(groups[t], groups[t+1])
        assert len(diffs) == n
        assert sum(a >> 16 == 0x19 for a in diffs) == 47
        assert {a for a in diffs if a >= 0x200000} == {
            0x2a0038, 0x434020, 0x448120, 0x5d012c, 0x6b4034, 0x6b4038}
    original = subset(ref[0])
    for i, t in enumerate((bases[0], bases[1], groups[3], groups[6])):
        left, right = GROUPS[i]
        compare = {a: original[a] for a in subset(t)}
        compare[0x6b4034] = (left-1) << 16
        compare[0x6b4038] = (left+right-1) << 16 | left
        assert subset(t) == compare
    print(name, "4 x 23795 base, 8 x 303 timing and 4 x (15+9) reload arguments.")
    return [tuple(t.items()) for t in bases+modes]


def audit(images):
    root = images[J604]
    assert sha256(root).hexdigest() == spec(J604)["sha256"]
    d = root[4096:]
    ref = [emitted(d, *BASE[0], False)]+[emitted(d, *PATHS[t][0], True) for t in ("SFM2", "SFM3")]
    found = [paths(images[name], name, ref) for name in LAYOUTS]
    assert found[0] == found[1] == found[2]
    print("Same argument sequences across three t604x members. No main control or zone-table writes.")


def main():
    if not __debug__:
        raise ValueError("use assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    opt = parser.add_mutually_exclusive_group(required=True)
    opt.add_argument("--files", type=Path, help="26D5036g tree and the 26C62 t604x member")
    opt.add_argument("--apple", action="store_true", help="public members in memory")
    args = parser.parse_args()
    audit({name: member(name, args.files) for name in (J604, *LAYOUTS)})


if __name__ == "__main__":
    main()
