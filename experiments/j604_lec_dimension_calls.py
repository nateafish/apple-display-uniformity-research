"""Classify M4 calls whose second register may still hold the LEC address.

Use cached synthetic dimensions in a separate CPU. Follow only the cached
return paths of the size queries. Inject their answers in the existing
26B123 full configuration fixture in place of its fixed dimension replies.
No live display queries or hardware configuration.
"""

import argparse
from collections import Counter
from hashlib import sha256, sha384
from pathlib import Path
import re
from struct import pack, unpack_from
from unittest.mock import patch

from bcal_isolation import OBJ, STACK, X, arm, put, run, uc
from j604_lec_ah_windows import EARLY, LATE, image
import j604_lec_lac_replay as replay
import j604_lec_stream_flow as flow
import j604_linux_output_reload as reload_model


def row(code, pc):
    return next(flow.instructions(code, pc, pc+4))


def call(code, pc):
    _, name, fields, _ = row(code, pc)
    assert name == "bl"
    return flow.num(fields[0])


def address(code, pc, gap):
    _, op, fields, _ = row(code, pc)
    _, second, params, _ = row(code, pc+gap)
    assert (op, second) == ("adrp", "add")
    assert params[:2] == [fields[0]]*2
    return flow.num(fields[-1])+flow.num(params[-1])


def candidates(raw, hits):
    offset, code = flow.span(raw)
    if hits is None:
        hits = [(p-offset, op, v, tag, k) for p, op, v, tag, k in flow.scan(raw)[0]]
    calls = {p for p, op, v, tag, k in hits
             if k == "r1" and v == flow.CTRL and tag == flow.PLUS12}
    writes = {p for p, op, v, tag, k in hits if v == flow.CTRL and op == "str"}
    assert len(writes) == 3
    for pc in writes:
        reg = int(row(code, pc)[2][0][1:])
        target, _, _ = flow.family.observer(code, pc, reg)
        calls.remove(target)
    return sorted(calls)


def records(body, label):
    # Index public metadata by its 16-bit method label. Confirm adjacent
    # slots and decoded loads independently; never call a live interface.
    return {p-4: unpack_from("<I", body, p-4)[0]
            for match in re.finditer(re.escape(pack("<H", label)), body)
            if (p := match.start()) >= 4 and p % 8 == 4 and p+4 <= len(body) and body[p+3] == 128}


def getters(raw, sites):
    offset, code = flow.span(raw)
    body = raw[offset:]
    start, *middle, trap, diag = sites
    assert diag == trap+24
    helper = call(code, trap)
    assert call(code, helper+20) == call(code, diag)
    assert body.startswith(b"stk_fail\0", address(code, helper+12, 4))
    assert body.startswith(b"write_row_x_talk_reg_config\0", address(code, diag-20, 8))
    assert b"Rxt config data version" in body[address(code, diag-16, 8):][:80]
    assert len(middle) == (2 if offset == 25 else 0)
    for site in middle:
        entry = call(code, site)
        assert [(op, text) for _, op, _, text in flow.instructions(code, entry, entry+12)] == [
            ("pacibsp", ""), ("frintm", "d0, d0"), ("retab", "")]
    if row(code, start)[1] == "bl":
        return call(code, start), call(code, start+20)

    assert row(code, start)[1] == row(code, start+44)[1] == "blraa"
    assert "#0x80fd" in row(code, start-4)[3] and "#0xfb60" in row(code, start+40)[3]
    primary = sha256(raw).hexdigest() == replay.REFERENCE
    slot = 0x458 if primary else 0x460
    assert row(code, start-16)[3] == f"x17, #{slot:#x}"
    assert row(code, start+28)[3] == f"x8, [x16, #{slot+8:#x}]"
    widths, heights = (records(body, lab) for lab in (0x80fd, 0xfb60))
    if primary:
        assert 0x87afb0+slot in widths
    assert len(widths) == 3 and {p+8 for p in widths} == set(heights)
    assert len(set(widths.values())) == len(set(heights.values())) == 1
    inner = []
    for wrapper, label in ((next(iter(widths.values())), 0x661c),
                           (next(iter(heights.values())), 0xa243)):
        code_rows = list(flow.instructions(code, wrapper, wrapper+40))
        assert code_rows[0][3] == "x0, [x0, #0x80]"
        uses = [(op, text) for _, op, fields, text in code_rows if "r1" in fields]
        assert uses == [("ldr", "x1, [x16]"), ("braa", "x1, x16")]
        assert hex(label) in code_rows[-2][3]
        slot = 0x8d8 if label == 0x661c else 0x8d0
        assert code_rows[5][3] == f"x17, #{slot:#x}"
        ((location, function),) = records(body, label).items()
        inner.append((location, function))
    assert inner[0][0] == inner[1][0]+8
    if primary:
        assert inner[0][0] == 0x89d4f8
    return inner[0][1], inner[1][1]


def cached(raw, pair, base):
    code = flow.span(raw)[1]
    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    m.ctl_set_cpu_model(arm.UC_CPU_ARM64_MAX)
    m.mem_map(0, (len(code)+4095) & ~4095, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(0, code)
    m.mem_map(OBJ, STACK-OBJ+4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    ends = []
    for p in pair:
        end = next(i for i, op, _, _ in flow.instructions(code, p, p+128) if op == "retab")
        ends.append(end)
        assert end-p in (100, 108)
    assert ends[0]+4 == pair[1]
    reads = []
    m.hook_add(uc.UC_HOOK_MEM_READ, lambda m, kind, a, n, *_: reads.append((a-OBJ, n)),
               begin=OBJ, end=OBJ+0x7fff)

    def query(width, height):
        put(m, OBJ+base, "2I", width, height)
        answers = []
        for j, (p, end) in enumerate(zip(pair, ends, strict=True)):
            for residual in (0, flow.CTRL, flow.CTRL+flow.BIAS, 0xffffffffffffffff):
                reads.clear()
                run(m, p, end, sp=STACK, x0=OBJ, x1=residual)
                assert reads == [(base+4*j, 4)] and m.reg_read(X) == (width, height)[j]
            answers.append(m.reg_read(X))
        return tuple(answers)

    return query

SIZES = ((3024, 1964), (3051, 1964), (3052, 1964), (3024, 1961),
         (3024, 1962), (3456, 2234), (3024, 1964))


def coordinates(sizes):
    points = {}
    for start, count, size in ((0x980, 56, sizes[0]), (0xa98, 36, sizes[1])):
        step = (size+count//2)//count
        for i in range(count):
            points[replay.BASE+start+4*i] = min(size, step//2+i*step)
    return points


def compare(raw, vendor, query, group):
    original = replay.fixture()[0]
    history = tuple((i*73 % replay.N) << 37 for i in range(replay.N))
    control = replay.Reload(raw[4096:], vendor, original, group, 1)
    replay.configure(control, history)
    before = replay.full(control)
    received = []

    def with_sizes(r, pc, value):
        if pc in (0x2c4130, 0x2c415c):
            r.at(pc, lambda m, *_: received.append(m.reg_read(X+1)))
            value = sizes[int(pc == 0x2c415c)]
        replay.assume(r, pc, value)

    for requested, count in zip(SIZES, (0, 0, 55, 35, 0, 92, 0), strict=True):
        sizes = query(*requested)
        received.clear()
        with patch.object(reload_model, "assume", with_sizes):
            t = replay.Reload(raw[4096:], vendor, original, group, 1)
        replay.configure(t, history)
        trace, memory = replay.full(t)
        assert received == [flow.CTRL+flow.BIAS]*2
        coords = coordinates(sizes)
        written = dict(trace)
        assert len(coords) == 92 and all(written[p] == v for p, v in coords.items())
        expected = tuple((p, coords.get(p, v)) for p, v in before[0])
        assert trace == expected and len(trace) == 36507
        assert sum(a != b for a, b in zip(trace, before[0], strict=True)) == count
        assert (memory == before[1]) == (count == 0)


def audit(modern, vendor, hits=None):
    assert set(modern) == set(EARLY) | set(LATE)
    assert sha256(modern["26B123"]).hexdigest() == replay.REFERENCE
    assert sha384(vendor).hexdigest() == replay.VENDOR
    counts = Counter()
    for name, raw in modern.items():
        sites = candidates(raw, None if hits is None else hits[name])
        pair = getters(raw, sites)
        if name == "26B123":
            base = 0x3e94
        elif name in LATE:
            base = 0x4304
        else:
            base = 0x3a7c if name.startswith("iPad") else 0x3a6c
        query = cached(raw, pair, base)
        assert all(query(*dims) == dims for dims in SIZES)
        counts.update(observer=3, size=1, diagnostics=2, rounding=len(sites)-3)
        if name == "26B123":
            for group in (0, 2):
                compare(raw, vendor, query, group)
    assert counts == {"observer": 30, "size": 10, "diagnostics": 20, "rounding": 2}
    print("Register candidates", dict(counts))
    print("560 cached dimension checks plus 16 full 26B123 configurations. No live dimensions.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--files", type=Path)
    args = parser.parse_args()
    if args.files:
        primary = (args.files/"26B123.dcp").read_bytes()
        vendor = (args.files/"26B123.dven").read_bytes()
    else:
        primary, vendor = replay.apple()
    audit({name: primary if name == "26B123" else image(name, args.files)
           for name in (*EARLY, *LATE)}, vendor)
