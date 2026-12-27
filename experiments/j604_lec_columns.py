"""26B123 private-RAM test of all S3..S6 subsets and two adjacent properties.

Use new emulated instances, not a second upload to an active object. Output
only aggregate assertions, never firmware, calibration values or modified data.
"""
import argparse
from collections import Counter
from hashlib import sha256, sha384
from itertools import product
from pathlib import Path
from struct import unpack_from

from bcal_isolation import BANK, META, N, OBJ, SIZE, STACK, STREAM, WORK, X, get, put, run
from j604_adcl_audit import read_blob
from j604_linux_lus_check import REFERENCE, VENDOR, apple, check, verify
from j604_linux_output_only import DATA, PAD, OFFSET
from j604_linux_output_reload import LUS, Reload, SHIFT, STATS
from j604_linux_statistics import isolated
from j604_lus_isolation import readback
from j604_lus_replay import PC, fixture

BASE = BANK+SHIFT
CTRL = BASE+16
LAC = BASE+0x2D840
SAMPLES = 255


def sources(d):
    for prop, name in ((201, b"enableBLMSloper"), (202, b"enableLAC")):
        addr, = unpack_from("<I", d, 0x86B460+8*prop)
        check(d.startswith(name+b"\0", addr), "property name")
    verify(d, {
        0x2CC0EC: "adrp x16, #0x2cc000", 0x2CC0F0: "add x16, x16, #0x7e0",
        0x2CC0F8: "mov x3, x16", 0x2CC108: "mov w1, #0xc9", 0x2CC110: "bl #0x1a2130",
        0x2CC114: "adrp x16, #0x2cc000", 0x2CC118: "add x16, x16, #0x7b8",
        0x2CC120: "mov x3, x16", 0x2CC130: "mov w1, #0xca", 0x2CC138: "bl #0x1a2130",
        0x2C8998: "ldrh w5, [x15]", 0x2C899C: "cmp w13, w5",
        0x2C89A0: "b.ls #0x2c89f0", 0x2C89F0: "ldrsh w5, [sp, #0x40]",
    })


def subset(mini, mask):
    copy = bytearray(mini)
    for column in range(4):
        if mask & (1 << column):
            start = SAMPLES+4+2*column
            for i in range(start, start+SIZE, 12):
                copy[i:i+2] = bytes(2)
    return bytes(copy)


def profile(t, lac, sloper, marker):
    m = t.m
    obj, grid = META+0x6000, META+0x7000
    put(m, OBJ+0xA8, "Q", obj)
    put(m, obj+0x358, "B", 2)
    put(m, obj+0x5E0, "B", 6)
    put(m, obj+0x5C8, "QQII", grid, N, 0, 12)
    m.mem_write(grid, bytes(2*N))
    put(m, grid, "HH", marker, 2)
    put(m, OBJ+0xA0, "B", 0)
    for pc, v in ((0x2CC7B8, lac), (0x2CC7E0, sloper)):
        put(m, META+0x3000, "I", 1)
        put(m, META+0x3140, "B", v)
        check(t.r.call(pc, OBJ, META+0x3100, META+0x3000) == 0, "property callback")
    check(get(m, OBJ+0xA0, "B") == ((sloper << 5) | lac << 4,), "feature bits")

    def rate(cpu, pc, *_):
        # Same nominal rate on both external clock queries, as in bcal_postpack.
        cpu.reg_write(X, 10_000_000)
        cpu.reg_write(PC, 0x2C2868 if pc == 0x2C2834 else 0x2C2898)

    for pc in (0x2C2834, 0x2C286C):
        t.r.at(pc, rate)


def trial(d, vendor, mini, group, lac=1, sloper=1, marker=1):
    t = Reload(d, vendor, mini, group, sloper)
    profile(t, lac, sloper, marker)
    m = t.m
    t.r.call(0x2C3D40, OBJ, STREAM)
    check(t.calls == [0x2C3D84, 0x2C4910, 0x2C5550] and len(t.outputs) == 36468,
          "configuration trace")
    check(t.port.reads == [(p, 4) for p in (0x1654, 0x1548, 0x1548, 16)], "control reads")
    check([v for a, v in t.outputs if a == CTRL] ==
          [0x1103C | (lac << 6) | (sloper << 20)]*2, "LEC controls")
    check([v for a, v in t.outputs if LAC <= a < LAC+2*N] ==
          [marker | (2 << 16)] + [0]*(N//2-1), "separate LAC grid")
    check([v for a, v in t.outputs if a == BASE+0x2C4] == [20646] and
          [v for a, v in t.outputs if a == BASE+0x4C8] == [0x020104], "limit, axes")
    check(m.mem_read(LUS+SHIFT, 800) == t.pages[0] and
          sum(LUS+SHIFT <= a < LUS+SHIFT+800 for a, _ in t.outputs) == 200, "LUS page")
    selected = Counter()

    def mark(cpu, pc, *_):
        selected[pc] += 1
        if pc == 0x2C89F0:
            check(cpu.reg_read(X+13) <= get(cpu, OBJ+0x1A0, "H")[0], "first knot")

    for pc in (0x2C89F0, 0x2C89E8, 0x2C89F8, 0x2C8A3C):
        t.r.at(pc, mark)
    t.stat_reads.clear()
    run(m, 0x2C86AC, 0x2C8C84, x20=OBJ, x24=OBJ+0x2BE70, x0=STREAM, sp=STACK)
    check(selected == {0x2C89F0: N} and sorted(t.stat_reads) ==
          [(12*i+k, 2) for i in range(N) for k in (4, 6, 8, 10)], "statistics selection")
    check(sorted(a for a, _ in t.outputs[36468:]) == list(range(STATS+SHIFT, STATS+SHIFT+140, 4)),
          "statistics stores")
    check(not t.source_writes and m.mem_read(WORK, SIZE) == t.samples and
          m.mem_read(OBJ+0xC4, len(t.source)) == t.source, "input preservation")
    readback(t.r, vendor, t.p.requests, full=True)
    return t.outputs[:36468], get(m, STATS+SHIFT, "35I")


def compare(d, vendor, mini, group):
    check(mini[SAMPLES:SAMPLES+SIZE] == isolated(d, mini)[3], "input sample location")
    base, stats = trial(d, vendor, mini, group)
    check(sorted(a-BASE for a, _ in base if BASE+OFFSET <= a < BASE+OFFSET+SIZE)
          == sorted(DATA | PAD), "coverage")
    for lac, sloper, marker in ((1, 0, 1), (0, 1, 1), (0, 0, 1), (1, 1, 3)):
        out, calc = trial(d, vendor, mini, group, lac, sloper, marker)
        delta = ((1-lac) << 6) | ((1-sloper) << 20)
        expected = [(a, v ^ (delta if a == CTRL else (marker ^ 1) if a == LAC else 0))
                    for a, v in base]
        check(out == expected and calc == stats, "property or LAC marker scope")
    changed = set()
    for mask in range(1, 16):
        out, calc = trial(d, vendor, subset(mini, mask), group)
        for (a, v), (addr, word) in zip(base, out, strict=True):
            check(a == addr, "address order")
            if a-BASE in DATA:
                column = ((a-BASE-OFFSET) % 12)//2
                for j in (0, 1):
                    if mask & (1 << (column+j)):
                        v &= ~(0x1FFF << (16*j))
            check(v == word, "unrelated configuration change")
        differing = [i for i in range(35) if calc[i] != stats[i]]
        check(differing == ([0, 1] if mask & 1 else []), "statistics delta")
        if differing:
            changed.add(calc)
    check(len(changed) == 1, "inconsistent statistics within S3 group")
    print(f"Group {group}: all 16 subsets and 4 controls passed. "
          "Same control bits across subsets. Only masks containing S3 changed statistics.")


def audit(raw, vendor, saved=None):
    check(sha256(raw).hexdigest() == REFERENCE and sha384(vendor).hexdigest() == VENDOR,
          "public 26B123 required")
    d = raw[4096:]
    sources(d)
    samples = [fixture()[0]]
    if saved:
        samples.append(read_blob(saved/"A-original.adcl"))
    for mini, group in product(samples, (0, 2)):
        compare(d, vendor, mini, group)
    print("Software paths only. No inference of hardware use from the statistics branch.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN_IM4P"))
    p.add_argument("--pair", type=Path, help="read only A-original.adcl")
    args = p.parse_args()
    public = apple() if args.apple else tuple(p.read_bytes() for p in args.files)
    audit(*public, args.pair)
