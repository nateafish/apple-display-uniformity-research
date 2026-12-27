"""Replay statically located AArch64 LEC control stores in private Unicorn RAM.

This covers constant-address candidates before the first embedded BLM, not
arbitrary indirect writes. Each trial runs instruction windows, not a boot.
"""

import argparse
import re
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path

import capstone as cs
from bcal_isolation import OBJ, OUTPUT, STACK, STREAM, X, get, put, run, uc
from j604_lec_m3_control import REFERENCE, STAGED, apple, check, dcp_file
from j604_lec_reader_family import blms, decode, inputs

MD = cs.Cs(cs.CS_ARCH_ARM64, cs.CS_MODE_ARM)
MASK, BASE = 0x3C, 0x11000


def scan(name, ctrl, raw):
    # One member has a short container before its bundle header.
    if raw[:1] == b"0" and raw[33:37] == b"DNUB":
        raw = raw[25:]
    stop = min(i for i, _, _ in blms(raw))
    hits = list(decode(raw, "arm", 0, 0, stop, region=(ctrl, ctrl+4)))
    calls = [(p, o, arg) for p, o, _, arg in hits if not o.startswith(("ld", "st"))]
    sites = [h for h in hits if h[1].startswith(("ld", "st"))]
    return name, ctrl, raw, sites, calls


def instructions(raw, a, b):
    parts = [(p, op, args) for p, _, op, args in MD.disasm_lite(raw[a:b], a)]
    assert len(parts)*4 == b-a
    return parts


def machine(raw, ctrl):
    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    m.mem_map(0, OBJ, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(0, raw[:OBJ])
    m.mem_map(OBJ, 0x100000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    target = OUTPUT + ctrl
    m.mem_map(target & ~4095, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    put(m, STREAM, "QIIQQ", OUTPUT, 0, 0, 0, 0)
    events = []

    def observe(cpu, kind, addr, n, value, _):
        assert addr == target and n == 4
        events.append((kind, value & 0xFFFFFFFF if kind == uc.UC_MEM_WRITE else None))

    m.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, observe, begin=target, end=target+3)

    def confirm(expected, read=False):
        wanted = [(uc.UC_MEM_READ, None)] if read else []
        assert events == wanted + [(uc.UC_MEM_WRITE, expected)], events
        assert get(m, target, "I") == (expected,)
        events.clear()

    return m, confirm


def config(raw, p, reg):
    # Locate the common valid byte and the first formed control value.
    rows = instructions(raw, p-0x500, p+4)
    j = next(i for i, (_, op, x) in enumerate(rows)
             if op == "ldrb" and re.fullmatch(r"w8, \[x\d+, #0x1(88|c0|c8|d0)\]", x))
    flag = int(rows[j][2].split("#")[1][:-1], 0)
    a = rows[j][0]
    prologues = [q for q, op, x in instructions(raw, a-0x98, a)
                 if (op == "sub" and x.startswith("sp,")) or (op == "stp" and "sp, #-" in x)]
    first = a if flag == 0x1C0 else prologues[-1]
    end = max(q for q, op, x in rows[j:j+40] if op == "orr" and x.startswith(f"w{reg},"))+4
    # The skipped middle must leave the formed value alone or spill it
    # at precisely this stack slot while reusing the register.
    middle = instructions(raw, end, p-36)
    uses = [(q, op, x) for q, op, x in middle if re.search(rf"\b[wx]{reg}\b", x)]
    if reg == 26:
        assert uses[0][1:] == ("str", "w26, [sp, #0xc]")
        assert uses[-1][1:] == ("ldr", "w26, [sp, #0xc]")
        assert sum("[sp, #0xc]" in x for _, _, x in middle) == 2
    else:
        assert reg == 21 and not uses
    base = re.fullmatch(r"w1, w8, w(26|27|28)", rows[-3][2]).group(1)
    assert int(base) != reg
    return flag, first, end, "x"+base, uses


def initial(m, confirm, raw, ctrl, p, reg):
    if reg in (21, 26):
        flag, first, end, base, spill = config(raw, p, reg)
        op = instructions(raw, p-36, p-32)[0][1]
        assert op in ("mov", "cmp", "bl")
    for prefill, valid, option in product((0, 0xFFFFFFFF), (0, 1), (0, 1)):
        put(m, OUTPUT+ctrl, "I", prefill)
        expected = BASE
        if reg == 10:
            # Older unconditional default ahead of the separate post-pack OR.
            put(m, OUTPUT+ctrl, "I", prefill ^ (valid << 2) ^ (option << 5))
            run(m, p-32, p+4, x20=STREAM)
        elif reg == 2:
            put(m, OBJ+0x188, "B", valid)
            put(m, OBJ+0x346, "B", option)
            run(m, p-60, p+4, x27=OBJ, x20=STREAM, x23=ctrl+0x2C4)
            expected |= valid*MASK | (option << 20)
        else:
            put(m, OBJ+flag, "B", valid)
            run(m, first, end, x0=0 if flag == 0x1C0 else OBJ, x1=STREAM,
                x19=STREAM, x20=OBJ, x28=ctrl, x11=0x48, sp=STACK)
            expected |= valid*MASK
            assert m.reg_read(X+reg) == expected
            if spill:
                for q in (spill[0][0], spill[-1][0]):
                    run(m, q, q+4)
                    if q == spill[0][0]:
                        m.reg_write(X+reg, 0xDEAD)
                assert m.reg_read(X+reg) == expected
            run(m, p-(24 if op == "bl" else 36), p+4,
                x0=option, x8=option << 4, x19=STREAM, **{base: ctrl})
            expected |= option << 6
        confirm(expected)
    return {10: "default", 2: "early", 21: "config", 26: "spill"}[reg]


def update(m, confirm, raw, ctrl, a, b):
    width = b-a
    tag = {16: "all", 44: "lac", 96: "row96", 136: "row136"}[width]
    # Check that skipped instructions do not mention the saved input register.
    if width > 44:
        assert not any(re.search(r"\b[wx]20\b", x)
                       for _, _, x in instructions(raw, a+4, b-28))
    if width == 44:
        move, call = instructions(raw, a+4, a+12)
        assert move[1:] == ("mov", "x21, x0") and call[1] == "bl"
    n = 0
    for nibble, bg in product(range(16), (0, 0xFFFFFFFF, 1 << 21, 1 << 22)):
        word = (bg & ~MASK) | (nibble << 2)
        for option in range({16: 1, 44: 4}.get(width, 2)):
            put(m, OUTPUT+ctrl, "I", word)
            run(m, a, a+4, x9=OUTPUT, x8=ctrl)
            if width == 16:
                run(m, a+4, b+4, x10=0, x11=ctrl, x28=ctrl)
                expected = word | MASK
            elif width == 44:
                gate, value = divmod(option, 2)
                for f in (0x98, 0xA0):
                    put(m, OBJ+f, "B", value << 4)
                run(m, a+12, b+4, x0=gate, x20=STREAM, x21=OBJ, x22=ctrl)
                expected = ((word & ~64) | (value << 6)) if gate else word
            else:
                run(m, b-28, b+4, x19=STREAM, x8=option, x28=ctrl)
                expected = (word & ~0x600000) | (0x600000 * option)
            confirm(expected, read=True)
            n += 1
    return tag, n


def observer(raw, p, reg):
    # Only inspect argument construction. Do not invoke the optional callback.
    q, branch = next((q, o) for q, _, o, _ in MD.disasm_lite(raw[p+4:p+128], p+4)
                     if o in ("br", "blr", "braa", "blraa", "bl", "b"))
    rows = instructions(raw, p+4, q)
    assert rows[0][1] == "ldr" and rows[0][2] in ("x0, [x19, #0x18]", "x0, [x20, #0x18]")
    assert rows[1][1] == "cbz" and rows[1][2].startswith("x0, ")
    moves = [(i, o, x) for i, o, x in rows if re.search(r"\b[wx][12]\b", x)]
    if reg == 2:
        assert not moves
    elif reg == 10:
        assert [(o, x) for i, o, x in moves] == [("mov", "w2, #0x1000"), ("movk", "w2, #1, lsl #16")]
    else:
        (i, o, x), = moves
        assert o == "mov" and x in (f"x2, x{reg}", f"w2, w{reg}")
        assert not any(re.search(rf"\b[wx]{reg}\b", y) for a, _, y in rows if a < i)
    return q, branch, [i for i, _, _ in moves]


def verify(raw, ctrl, sites, calls):
    m, checked = machine(raw, ctrl)
    counts = Counter()
    pending = None
    observed = []
    for p, op, addr, dst in sites:
        assert addr == ctrl
        if op == "ldr":
            assert pending is None
            pending = p
            continue
        assert op == "str"
        reg = int(dst[1:].split(",")[0])
        q, branch, moves = observer(raw, p, reg)
        if branch != "br":  # The linear address scan omits plain indirect tail branches.
            observed.append((q, branch, "arg1"))
        else:
            counts["tail"] += 1

        def confirm(expected, read=False):
            checked(expected, read)
            assert m.reg_read(X+1) == ctrl
            for i in moves:
                run(m, i, i+4)
            assert m.reg_read(X+2) & 0xFFFFFFFF == expected

        if pending is None:
            tag = initial(m, confirm, raw, ctrl, p, reg)
            n = 8
        else:
            tag, n = update(m, confirm, raw, ctrl, pending, p)
            pending = None
        counts[tag] += 1
        counts["trials"] += n
    assert pending is None and counts["trials"] and observed == calls
    return counts


def audit(items, full):
    total = Counter()
    for name, ctrl, raw, sites, calls in items:
        stats = verify(raw, ctrl, sites, calls)
        print(name, len(sites), dict(stats))
        total.update(stats)
    staged = Counter(config=1, lac=1, row136=1, trials=392)
    both = Counter(config=20, spill=1, early=1, default=6, all=6,
                   lac=20, row96=4, row136=9, tail=8, trials=7392)
    assert total == (both-staged if full else staged), total
    print("AArch64 LEC stores and outgoing value arguments verified:", dict(total))


def j604(raw, staged=False):
    check(sha256(raw).hexdigest() == (STAGED if staged else REFERENCE), "pinned J604 DCP")
    return scan("26D5036l" if staged else "26B123", 0x6B4010, raw)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--apple", action="store_true", help="20 public Apple DCP inputs plus 26B123")
    group.add_argument("--files", type=Path, help="same 20 named inputs as BLM plus 26B123.dcp")
    group.add_argument("--staged", action="store_true", help="26D5036l only")
    group.add_argument("--file", type=Path, help="decompressed 26D5036l only")
    args = parser.parse_args()
    check(__debug__, "run with assertions enabled")
    if args.staged or args.file:
        raw = args.file.read_bytes() if args.file else dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
        audit([j604(raw, True)], False)
    else:
        family = inputs(args.files, lambda k, c, z: (k, c, z))
        raw = (args.files / "26B123.dcp").read_bytes() if args.files else apple()[0]
        audit([scan(*r) for r in family] + [j604(raw)], True)
