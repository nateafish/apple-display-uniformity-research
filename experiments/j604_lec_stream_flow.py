"""Follow address terms through direct branches of M4 display configuration code.

Static, bounded cross-check of the older instruction-order scan. Only known
release members from j604_lec_ah_windows. No access to a display or live data.
"""

import argparse
import re
from collections import Counter
from pathlib import Path
from struct import iter_unpack

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

import j604_lec_dcp_family as family
from j604_lec_address_spaces import sections
from j604_lec_ah_windows import EARLY, LATE, blms, image


CTRL = 0x6b4010
BIAS = 0x1000000
OFFSET = (0x6b8800, 0x6be680)
GAIN = (0x6c0b40, 0x6d4640)
AH = 0x6b5680
AXIS = 0x6b4524
U32 = 0xffffffff
# Keep the constant part of an address, plus coarse origin tags.
PTR, PLUS8, PLUS12, VARIABLE, PC, WIDE = 1, 2, 4, 8, 16, 32
ANY = frozenset([(0, VARIABLE)])
ZERO = frozenset([(0, 0)])
REG = re.compile(r"\b[wx](\d+|zr)\b")
ENDS = {"b", "ret", "retab", "retaa", "br", "braa", "brab", "brk", ".byte"}
CALLS = {"bl", "blr", "blraa", "blrab", "br", "braa", "brab"}
COND = {"cbz", "cbnz", "tbz", "tbnz"}


def span(data):
    if data[33:37] == b"DNUB":
        # The iPad has a container prefix and no leading __text section.
        end = min(i for i, *_ in blms(data))
        return 25, data[25:end]
    name, va, size, start = next(sections(data))
    assert (name, va, start) == ("__text", 0, 4096)
    return start, data[start:start+size]


def segments(data, full=False):
    """Intervals between prologue markers. Also inspect code after returns."""
    # Byte and word indices, including the second bank at +0x1000000.
    high, pages = set(), set()
    for b in (0, BIAS):
        for unit in (1, 4):
            lo, hi = ((addr+b)//unit for addr in (CTRL, GAIN[1]))
            high.update(range((lo >> 16)-1, (hi >> 16)+2))
            pages.update(range((lo >> 12)-2, (hi >> 12)+3))
    first, matches = 0, 0
    for j, (x,) in enumerate(iter_unpack("<I", data)):
        if x == 0xd503237f:
            if matches or full and j*4 > first:
                yield first, j*4, matches
            first, matches = j*4, 0
        # Wide immediate with 16-bit shift or add/sub page component.
        if ((x & 0x1fe00000) == 0x12a00000 and (x >> 5 & 65535) in high
                or (x & 0x1fc00000) == 0x11400000 and (x >> 10 & 4095) in pages):
            matches += 1
    if matches or full and len(data) > first:
        yield first, len(data), matches


def instructions(data, a, b):
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    md.skipdata = True
    for pc, size, op, value in md.disasm_lite(data[a:b], a):
        assert size == 4
        fields = REG.sub(r"r\1", value).split(", ")
        yield pc, op, fields, value


def num(s):
    return int(s[1:], 0)


def operand(state, reg):
    if reg == "rzr":
        return ZERO
    if reg.startswith("#"):
        return frozenset([(num(reg) & U32, 0)])
    return state.get(reg, ANY)


def shift(s):
    if s.startswith(("lsl #", "uxtw #", "sxtw #")):
        return num(s.split(" ")[1])
    return 0


def add(left, right, amount=0, sign=1):
    assert len(left)*len(right) < 800000
    return frozenset(((a+sign*(b << amount)) & U32, u | v)
                     for a, u in left for b, v in right)


def address(state, fields):
    inside = ", ".join(fields).split("[", 1)[1].split("]", 1)[0].split(", ")
    value = operand(state, inside[0])
    if len(inside) > 1:
        value = add(value, operand(state, inside[1]), shift(inside[2]) if len(inside) > 2 else 0)
    return inside, value


def save(state, dst, val, count):
    if dst == "rzr":
        return
    if len(val) > 4096:
        count["wide"] += 1
        val = frozenset([(0, WIDE)])
    if val == ANY:
        state.pop(dst, None)
    else:
        state[dst] = val


def merge(left, right, count):
    if left is None:
        return right.copy()
    out = {}
    for r in left.keys() | right.keys():
        save(out, r, left.get(r, ANY) | right.get(r, ANY), count)
    return out


def mark(out, pc, op, value, kind, count, extra):
    for v, flags in value:
        if flags & WIDE:
            count["wide_"+kind] += 1
            continue
        if flags & PC:
            continue
        base = v & ~BIAS
        if base in extra or base == CTRL or base == AXIS or AH <= base < AH+32 or (
                OFFSET[0] <= base < OFFSET[1] or GAIN[0] <= base < GAIN[1]):
            out.add((pc, op, v, flags, kind))


def step(row, state, out, count, extra):
    p, op, f, text = row
    dst = f[0]
    if op in CALLS:
        for j in range(8):
            reg = "r"+str(j)
            if reg in state:
                mark(out, p, op, state[reg], reg, count, extra)
        for j in range(19):
            state.pop("r"+str(j), None)
        return
    if op in COND or op.startswith("b.") or op in ENDS:
        return
    if op.startswith(("ld", "st")) and "[" in text:
        mem, rel = address(state, f)
        mark(out, p, op, rel, "memory", count, extra)
        pair = op.startswith(("ldp", "stp"))
        width = 8 if text.startswith("x") else 4
        if pair:
            mark(out, p, op, add(rel, {(width, 0)}), "pair", count, extra)
        is_stack = mem[0] == "sp" and (len(mem) == 1 or mem[1].startswith("#"))
        adjust = text.endswith("!") or "]," in text
        offset = 0 if len(mem) == 1 or not mem[1].startswith("#") else num(mem[1])
        for i in range(1+int(pair)):
            slot = offset+i*width
            if is_stack and not adjust:
                key = "sp"+str(slot)
                if op.startswith("ld"):
                    save(state, f[i], state.get(key, ANY), count)
                else:
                    save(state, key, operand(state, f[i]), count)
            elif op.startswith("ld"):
                tag = VARIABLE
                if not is_stack and len(mem) <= 2:
                    if width == 4 and op in ("ldr", "ldp", "ldur"):
                        tag = {8: PLUS8, 12: PLUS12}.get(slot, VARIABLE)
                    if width == 8 and slot == 0:
                        tag = PTR
                save(state, f[i], frozenset([(0, tag)]), count)
        if adjust:
            if mem[0] == "sp":
                for key in list(state):
                    if key.startswith("sp"):
                        state.pop(key)
            else:
                state.pop(mem[0], None)
        return
    if not dst.startswith("r") or op in ("cmp", "cmn", "tst", "ccmp", "ccmn"):
        if dst == "sp" and op in ("add", "sub", "mov"):
            for key in list(state):
                if key.startswith("sp"):
                    state.pop(key)
        return
    value = ANY
    if op in ("mov", "movz", "movn") and len(f) > 1:
        value = operand(state, f[1])
    elif op in ("adr", "adrp"):
        value = frozenset([(num(f[1]) & U32, PC)])
    elif op == "movk":
        sh = shift(f[2]) if len(f) > 2 else 0
        mask = 65535 << sh
        value = frozenset((((v & ~mask) | num(f[1]) << sh) & U32, tag)
                          for v, tag in operand(state, dst))
    elif op in ("add", "adds", "sub", "subs"):
        value = add(operand(state, f[1]), operand(state, f[2]),
                    shift(f[3]) if len(f) > 3 else 0, -1 if op.startswith("sub") else 1)
    elif op == "csel":
        value = operand(state, f[1]) | operand(state, f[2])
    elif op in ("sxtw", "uxtw"):
        value = operand(state, f[1])
    elif op in ("and", "orr", "bic", "lsl", "lsr") and f[2].startswith("#"):
        c = num(f[2])
        def adjust(v):
            if op == "and":
                return v & c
            if op == "orr":
                return v | c
            if op == "bic":
                return v & ~c
            if op == "lsl":
                return v << c
            return v >> c
        value = frozenset((adjust(v) & U32, tag) for v, tag in operand(state, f[1]))
    save(state, dst, value, count)


def trace(data, a, b, count, linear=False, extra=(), *, entries=None, branch=None):
    """Follow both conditional arms. Allow one back edge, not an arbitrary loop."""
    code = list(instructions(data, a, b))
    assert len(code) == (b-a)//4
    out, queued = set(), dict(entries or {})
    for iteration in range(1 if linear else 2):
        state, back = None, {}
        for row in code:
            pc, op, fields, _ = row
            if pc in queued:
                state = merge(state, queued.pop(pc), count)
            if state is None:
                if iteration or entries is not None:
                    continue
                # Unknown inputs after a gap. This includes indirect case labels.
                state = {}
            step(row, state, out, count, extra)
            if not linear and (op == "b" or op in COND or op.startswith("b.")):
                target = num(fields[-1])
                if a <= target < b:
                    if not iteration:
                        count["direct"] += 1
                    if target > pc:
                        queued[target] = merge(queued.get(target), state, count)
                    elif not iteration:
                        back[target] = merge(back.get(target), state, count)
                        count["back"] += 1
                else:
                    if not iteration:
                        count["outside"] += 1
                    if branch is not None:
                        branch(pc, op, target, state)
            if (not linear and op in ENDS) or op.startswith("ret"):
                state = None
        if not back:
            break
        queued = back
    return out


def scan(data, linear=False, full=False, extra=()):
    offset, code = span(data)
    count, hits = Counter(), set()
    for a, b, seeds in segments(code, full):
        count["segments"] += 1
        count["instructions"] += (b-a)//4
        count["terms"] += seeds
        for p, op, v, f, k in trace(code, a, b, count, linear, extra):
            hits.add((p+offset, op, v, f, k))
    return sorted(hits), count


def reachable(rows, start, last):
    """Direct local successors only. Treat calls as returning to the next PC."""
    pending, visited = [start], set()
    while pending:
        pc = pending.pop()
        if pc not in rows or pc in visited or pc >= last:
            continue
        visited.add(pc)
        _, op, f, _ = rows[pc]
        if op in COND or op.startswith("b.") or op == "b":
            pending.append(num(f[-1]))
        if op not in ENDS:
            pending.append(pc+4)
    return visited


def negative_control(raw):
    """The apparently extra axis access in the early M4 Mac image."""
    rows = {r[0]: r for r in instructions(raw, 0x27f9d4, 0x27fc34)}
    load, page, number = 0x27fbf8, 0x27fa80, 0x27faf4
    assert rows[load][3] == "w8, [x23, #0x4f0]"
    assert rows[page][1:] == ("adrp", ["r23", "#0xaa1000"], "x23, #0xaa1000")
    assert rows[number][3] == "w23, #0x4034"
    assert rows[0x27fb00][3] == "w23, #0x6b, lsl #16"
    assert 0x6b4034+0x4f0 == AXIS
    paths = reachable(rows, 0x27f9d4, 0x27fc34)
    assert {load, page, number}.issubset(paths)
    assert load not in reachable(rows, number, 0x27fc34)
    assert load not in reachable({i: v for i, v in rows.items() if i != page},
                                 0x27f9d4, 0x27fc34)
    assert load in reachable(rows, page, 0x27fc34)
    assert {pc for pc in reachable(rows, page, load) if "r23" in rows[pc][2]} == {page}
    # Isolate the two address instructions. No intervening call is executed.
    for slide in (0, BIAS):
        m = family.uc.Uc(family.uc.UC_ARCH_ARM64, family.uc.UC_MODE_ARM)
        code = slide+0x27f000
        m.mem_map(code, 4096)
        m.mem_write(code, raw[0x27f000:0x280000])
        dest = slide+0xaa14f0
        for address, label in ((dest, 0x1234), (AXIS, 0x5678)):
            m.mem_map(address & ~4095, 4096)
            family.put(m, address, "I", label)
        for p in (page, load):
            family.run(m, slide+p, slide+p+4)
        assert m.reg_read(family.X+23) == dest-0x4f0
        assert m.reg_read(family.X+8) == 0x1234


def locations(hits):
    """Count instruction sites, not the number of offsets reached by a loop."""
    groups = set()
    for pc, op, v, tag, kind in hits:
        if kind not in ("memory", "pair"):
            continue
        base = v & ~BIAS
        role = ("ctrl" if base == CTRL else "axis" if base == AXIS else
                "ah" if AH <= base < AH+32 else "offset" if base < GAIN[0] else "gain")
        groups.add((pc, op, role))
    return groups


def verify(raw, hits):
    # Reuse the separate instruction replay to check the incoming value
    # as well as the actual store and its following observer arguments.
    prefix = 25 if raw[33:37] == b"DNUB" else 0
    data, sites, calls = raw[prefix:], [], []
    seen_ah = set()
    for pc, op, v, tag, kind in hits:
        if kind != "memory":
            continue
        assert tag == (PTR | PLUS8 if op == "ldr" else
                       PTR | PLUS12 | (VARIABLE if v >= OFFSET[0] else 0))
        if AH <= v < AH+32:
            seen_ah.add(v)
        if v != CTRL:
            continue
        p = pc-prefix
        [(q, opname, args)] = family.instructions(data, p, p+4)
        assert (p, op) == (q, opname)
        sites.append((p, op, v, args))
        if op == "str":
            reg = int(args[1:].split(",")[0])
            target, branch, _ = family.observer(data, p, reg)
            assert (target+prefix, branch, CTRL, PLUS12, "r1") in hits
            calls.append((target, branch, "arg1"))
    assert seen_ah == set(range(AH, AH+32, 4))
    return family.verify(data, CTRL, sites, calls)


def audit(modern, full=True, *, additional=None):
    extra_scans = {}
    if additional is not None:
        assert full and set(additional) == set(modern)
    assert set(modern) == set(EARLY) | set(LATE)
    stats, counts, totals = Counter(), Counter(), Counter()
    wanted = Counter({("ldr", "ctrl"): 2, ("str", "ctrl"): 3,
                      ("str", "offset"): 2, ("str", "gain"): 2,
                      ("ldr", "ah"): 8, ("str", "axis"): 1})
    for name, raw in modern.items():
        hits, scope = scan(raw)
        assert not scope["wide"]
        counts.update(scope)
        selected = locations(hits)
        assert Counter((op, role) for p, op, role in selected) == wanted
        if full:
            extra = additional[name] if additional is not None else ()
            all_hits, entire = scan(raw, full=True, extra=extra)
            assert [hit for hit in all_hits if hit[2] & ~BIAS not in extra] == hits
            if extra:
                extra_scans[name] = all_hits, entire
            assert not any(key.startswith("wide_") for key in entire)
            totals.update(entire)
        ordered, _ = scan(raw, linear=True)
        removed = locations(ordered)-selected
        if name == "24B2083-t8132.dcp":
            assert removed == {(0x27fbf8, "ldr", "axis")}
            negative_control(raw)
        else:
            assert not removed
        assert not selected-locations(ordered)
        stats.update(verify(raw, hits))
        pcs = [f"{op}@{p:x}" for p, op, role in sorted(selected) if role == "ctrl"]
        print(name, *pcs)
    assert stats == Counter(lac=10, config=10, row136=9, row96=1, trials=3920)
    assert counts["instructions"] == 928986 and counts["segments"] == 678
    print("Seeded ranges:", dict(counts))
    if full:
        assert totals["instructions"] == 8579788 and totals["wide"] == 10
        print("All ranges:", dict(totals))
    print("Control replays:", dict(stats))
    print("No additional separate selector at the constant terms tracked here.")
    return extra_scans


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--files", type=Path)
    mode.add_argument("--apple", action="store_true")
    parser.add_argument("--short", action="store_true", help="check only seeded intervals")
    args = parser.parse_args()
    audit({name: image(name, args.files) for name in (*EARLY, *LATE)}, not args.short)
