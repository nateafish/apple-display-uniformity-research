"""Replay the first direct uses of LEC in 21 distinct Apple BLM programs.

All instruction windows run against synthetic RAM. No display, controller,
host service, system configuration or live firmware access.
"""

import argparse
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import product
from pathlib import Path
from struct import pack

from j604_lec_early_mac import SOURCE
from pza_access import decode
from pza_external import CASES as OTHER, TH, apple_member, blms, normalized
from pza_generations import CASES, fetch
from pza_m3 import reg, uc
from pza_switch_paths import control_bit

J604 = "71046c74ba613a15861abedee5ae271c81df0efdcb46375d18b9ba5dd9c84697"
CODE, CTRL, AUX = 0x100000, 0x20000, 0x21000
ALL = 0xFFFFFFFF


def inputs(root, extract=None):
    folder = Path(__file__).parent
    mac = json.loads((folder / "pza_sources.json").read_text())
    extra = json.loads((folder / "pza_external_sources.json").read_text())
    sources = [("20B29.dcp", SOURCE, 0x290010)]
    sources += [(k, v, sum(CASES[k][1:3])) for k, v in mac.items()]
    sources += [(k, extra[k], v[0]) for k, v in OTHER.items() if k != "local"]
    assert len(sources) == 20

    def load(item):
        name, spec, ctrl = item
        if root:
            raw = (root / name).read_bytes()
        elif name in extra:
            raw = apple_member(spec)
        else:
            raw = fetch(spec)
        if sha256(raw).hexdigest() != spec["sha256"]:
            assert sha256(raw).hexdigest() == spec.get("raw_sha256"), name
            raw = normalized(raw)
        assert sha256(raw).hexdigest() == spec["sha256"], name
        if extract is not None:
            return [extract(name, ctrl, raw)]
        programs = [(x, ctrl, b) for _, x, b in blms(raw)]
        assert programs, name
        return programs

    with ThreadPoolExecutor(2) as pool:
        return [p for group in pool.map(load, sources) for p in group]


def register(name):
    return getattr(reg, "UC_ARM_REG_" + name.upper())


def overwritten(ins, start, name):
    # Neither leg of the sign test should consume the shifted low bits.
    for _, _, op, args in ins[start:start+9]:
        assert op in {"movw", "movt", "movs", "nop", "ldr", "ldr.w", "ldrb.w"}, op
        if re.search(r"\b" + name + r"\b", args):
            assert args.startswith(name + ", ") and op != "movt"
            assert name not in args.split(", ", 1)[1]
            return
    raise AssertionError("shifted register still live")


def program(x, ctrl, b):
    ins = list(TH.disasm_lite(b[x:], x))
    pos = {p: i for i, (p, *_) in enumerate(ins)}
    hits = list(decode(b, "thumb", 0, x, len(b), region=(ctrl, ctrl+4)))
    assert all(op in ("ldr", "str") and addr == ctrl for _, op, addr, _ in hits)
    stores = {pc: control_bit(ins, pos[pc]) for pc, op, *_ in hits if op == "str"}
    seen, reads = set(), Counter()
    m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    m.mem_map(CODE, 0x10000, uc.UC_PROT_EXEC | uc.UC_PROT_READ)
    m.mem_write(CODE, b)
    m.mem_map(CTRL, 0x2000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    events = []

    def write(cpu, kind, addr, width, value, _):
        pc = cpu.reg_read(reg.UC_ARM_REG_PC) - CODE
        events.append((pc, addr, width, value))
        cpu.emu_stop()

    m.hook_add(uc.UC_HOOK_MEM_WRITE, write)
    ctx = m.context_save()

    for pc, op, _, args in hits:
        if op != "ldr":
            continue
        i = pos[pc]
        target, base = args.split(", [")
        base = base.removesuffix("]")
        first = ins[i+1][2]
        kind = {"lsls": "branch", "ubfx": "extract", "movs": "copy"}.get(first, "update")
        if kind == "copy" and ins[i+2][2] != "str":
            kind = "update"
        if kind == "branch":
            shift = int(ins[i+1][3].split("#")[1], 0)
            bit = 31 - shift
            assert ins[i+1][3].startswith(f"{target}, {target}, ")
            branch, operand = ins[i+2][2:]
            assert (bit, branch) in ((6, "bpl"), (20, "bmi"))
            taken, fall = int(operand[1:], 0), ins[i+3][0]
            overwritten(ins, pos[taken], target)
            overwritten(ins, i+3, target)
        if kind == "extract":
            assert ins[i+1][3] == "r0, r0, #0x14, #1"
        field = None
        for flag, bg, nibble in product(range(2), (0, ALL, 1 << 6, 1 << 20), range(16)):
            value = (bg & ~0x3C) | (nibble << 2)
            m.context_restore(ctx)
            for n in range(13):
                m.reg_write(register("r" + str(n)), flag)
            for r in ("r1", "r4", "r7", "sp"):
                m.reg_write(register(r), AUX)
            # Some older slices use R4 as a one-bit input.
            if kind == "update" and any(", r4, #" in a for _, _, op2, a in ins[i+1:i+4]
                                         if op2 == "bfi"):
                m.reg_write(register("r4"), flag)
            m.reg_write(register(base), CTRL)
            m.mem_write(CTRL, pack("<I", value))
            m.mem_write(AUX, pack("<I", flag) * 15 + pack("<I", flag << 22))
            events.clear()
            if kind == "branch":
                m.emu_start((CODE + pc) | 1, CODE + 0xF000, count=3)
                assert not events
                expect = taken if (value >> bit) & 1 == (branch == "bmi") else fall
                assert m.reg_read(reg.UC_ARM_REG_PC) == CODE + expect
                field = f"test {bit}"
                continue
            m.emu_start((CODE + pc) | 1, CODE + 0xF000, count=15)
            assert len(events) == 1, (hex(pc), events)
            out, addr, size, written = events[0]
            if kind == "extract":
                assert (addr, size, written) == (AUX+0x31, 1, (value >> 20) & 1)
                field = "extract 20"
            elif kind == "copy":
                assert (addr, size, written) == (AUX+0x3C, 4, value)
                field = "copy 32"
            else:
                assert (addr, size) == (CTRL, 4)
                seen.add(out)
                bit = stores[out]
                assert bit in (7, 10, 12, 16, 21, 22)
                assert (value ^ written) & ~(1 << bit) == 0, (hex(pc), bit)
                expected = (ins[pos[out]-1][2].startswith("orr") if bit == 12 else flag)
                assert (written >> bit) & 1 == expected, (hex(pc), hex(out), bit, flag)
                result = (out, written & ~0x3C)
                if nibble == 0:
                    reference = result
                assert reference == result
                assert field in (None, f"update {bit}")
                field = f"update {bit}"
        reads[field] += 1
    assert set(stores) == seen
    return reads, Counter(stores.values())


def saved_program(x, ctrl, b):
    """Trace the mode-2 submission from before the cache base is formed."""
    ins = list(TH.disasm_lite(b[x:], x))
    setters = [i for i, (_, _, op, a) in enumerate(ins) if i >= 2 and
               (op, a) == ("str", "r1, [r4, #0x3c]") and ins[i-2][2:] == ("ldr", "r1, [r5]")]
    if not setters:
        return None
    setter, = setters
    init = next(i for i in range(setter, -1, -1) if ins[i][2] == "movw" and ins[i][3].startswith("r4, "))
    low = int(ins[init][3].split("#")[1], 0)
    sites = [i for i, (_, _, op, a) in enumerate(ins)
             if op == "movw" and low <= int(a.split("#")[1], 0) < low + 64]
    assert len(sites) == 14 and sites[0] == init
    assert all(ins[i][3].endswith(hex(low)) for i in sites)
    middle = sites[1]
    start, = [pc for pc, _, op, a in ins[middle-5:middle]
              if op == "ldr.w" and a.endswith("#0xc34]")]
    last, = [pc + n for pc, n, op, a in ins[middle:sites[2]]
             if op == "str.w" and a in ("r1, [r8, #0x58]", "r1, [r8, #0x68]")]
    copies = [pc for pc, _, op, a in ins[middle:sites[2]] if (op, a) == ("ldr", "r1, [r1, #0x3c]")]
    assert len(copies) in (0, 2)
    if copies:
        override, = [int(a.split("#")[1], 0) for _, _, op, a in ins[middle:sites[2]]
                     if op == "movw" and a.startswith("r0, #0x63")]

    ram = 0x10000000
    cache = ram + low
    m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    m.mem_map(CODE, 0x10000, uc.UC_PROT_EXEC | uc.UC_PROT_READ)
    m.mem_write(CODE, b)
    m.mem_map(CTRL, 0x2000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m.mem_map(ram, 0x12000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    events, seen = [], set()

    def access(cpu, kind, addr, n, v, _):
        pc = cpu.reg_read(reg.UC_ARM_REG_PC) - CODE
        if cache <= addr < cache+64:
            if addr >= cache+60:
                assert (kind, addr, n) == (uc.UC_MEM_READ, cache+60, 4)
                seen.add(pc)
            else:
                assert addr+n <= cache+60
        if addr == CTRL and kind == uc.UC_MEM_WRITE and pc in final:
            assert (v >> 22) & 1 == expected
            v &= ~(1 << 22)
        events.append((pc, kind, addr, n, v if kind == uc.UC_MEM_WRITE else None))

    final = {pc for pc, op, a, _ in decode(b, "thumb", 0, x, len(b), region=(ctrl, ctrl+4))
             if a == ctrl and op == "str" and start < pc < last
             and control_bit(ins, next(i for i, t in enumerate(ins) if t[0] == pc)) == 22}
    assert len(final) == len(copies)
    m.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, access)

    def put(addr, v):
        m.mem_write(addr, pack("<I", v))

    ctx = m.context_save()
    cases = 0
    settings = range(2) if copies else [0]
    for flag, request, clear, bg in product(range(2), settings, settings, (0, ALL)):
        baseline = None
        for bit in [None, *range(32)]:
            m.context_restore(ctx)
            for r, v in dict(r0=ram, r2=ram, r4=2, r7=ram + 0x11000, r8=CTRL, r9=AUX, ip=request).items():
                m.reg_write(register(r), v)
            m.mem_write(CTRL, bytes(8192))
            m.mem_write(cache, bytes(64))
            put(ram+0x1100C, 2)  # early M4 fetches the mode from a stack argument
            put(CTRL, 0x11028)
            put(cache+0x34, 17)
            put(cache+0x38, 29)
            put(ram+0xC34, flag << 14)
            if copies:
                put(ram+override, clear << 3)
            stored = bg ^ (0 if bit is None else 1 << bit)
            put(cache+0x3C, stored)
            expected = ((stored >> 22) & 1) if copies and not (request and clear) else 0
            events.clear()
            m.emu_start((CODE+start) | 1, CODE+last, count=180)
            assert m.reg_read(reg.UC_ARM_REG_PC) == CODE+last
            assert events[-1][0] == last-4 and events[-1][-1] == 1
            assert [a-cache for _, k, a, _, _ in events
                    if k == uc.UC_MEM_READ and cache <= a < cache+64] == (
                        ([0x34, 0x38] if flag else []) + ([0x3C] if copies else []))
            assert int.from_bytes(m.mem_read(CTRL, 4), "little") == (
                0x11028 | (request << 21 if copies else 0) | (expected << 22))
            if baseline is None:
                baseline = events.copy()
            assert baseline == events
            cases += 1
    assert seen == set(copies)
    return len(copies), cases


def audit(programs):
    assert len(programs) == 26
    unique = {}
    for x, ctrl, b in programs:
        digest = sha256(b).hexdigest()
        assert unique.setdefault(digest, (x, ctrl, b)) == (x, ctrl, b)
    assert len(unique) == 21 and J604 in unique
    reads, writes, saved = Counter(), Counter(), Counter()
    for digest, (x, ctrl, b) in unique.items():
        r, w = program(x, ctrl, b)
        snap = saved_program(x, ctrl, b)
        if snap:
            assert r["copy 32"] == 1
            saved[snap] += 1
        reads.update(r)
        writes.update(w)
        print(digest[:12], "J604 match" if digest == J604 else "-", dict(r))
    assert reads == Counter({
        "test 6": 15, "test 20": 15, "extract 20": 16, "copy 32": 7,
        "update 7": 21, "update 10": 21, "update 12": 61, "update 16": 21,
        "update 21": 12, "update 22": 12,
    })
    assert writes == Counter({7: 21, 10: 21, 12: 61, 16: 21, 21: 18, 22: 12})
    assert saved == Counter({(2, 528): 6, (0, 132): 1})
    print("20 images, 26 BLM programs, 21 unique. 201 direct loads, 154 stores.")
    print("25,728 local windows. Seven whole copies. No isolated bit 2..5 test in these windows.")
    print("3,300 mode-2 submissions: six programs use only cached bit 22 and one skips the copy.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--apple", action="store_true", help="in-memory public Apple ZIP members")
    group.add_argument("--files", type=Path, help="20B29.dcp and the two manifests' file names")
    if not __debug__:
        raise SystemExit("run with assertions enabled")
    args = parser.parse_args()
    audit(inputs(args.files))
