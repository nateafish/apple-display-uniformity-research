"""Find the selector for the current-only zero-fill branch across DCP generations.
Replays table generation only. No firmware edit, device operation, or table export.
"""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import capstone as cs
from bcal_isolation import (
    OBJ,
    OUTPUT,
    SIZE,
    STACK,
    STREAM,
    N,
    X,
    arm,
    check,
    get,
    put,
    run,
    uc,
)
from bcal_postpack import fixture
from lac_read import validate
from pza_generations import CASES, LOCAL, fetch, packer_fixture


def probe(d, base, control, source, config):
    entry, valid, samples, begin, _, late = config
    m, out, shared, raw = packer_fixture(d, base, source, entry, valid, samples, begin)
    put(m, OBJ + valid, "B", 1)
    md = cs.Cs(cs.CS_ARCH_ARM64, cs.CS_MODE_ARM)
    code = list(md.disasm_lite(d[entry : entry + 0x1800], entry))
    # Compare the dependencies of the per-zone branch with the earlier header
    # and stride reads, without assuming they are the same addresses.
    tests = []
    for i, (pc, n, op, arg) in enumerate(code):
        if op != "ldrb" or not arg.startswith("w8, ["):
            continue
        for j in (2, 3):
            fragment = code[i + 1 : i + j]
            if (
                not fragment
                or fragment[0][2] != "mul"
                or any(
                    k[2] not in ("mul", "mov") or k[3].startswith("w8,")
                    for k in fragment
                )
            ):
                continue
            q, _, ins, args = code[i + j]
            if (
                ins == "cbz"
                and args.startswith("w8, #")
                and q < int(args[5:], 0) < q + 0x150
            ):
                tests.append((pc, q))
    check(len(tests) == 1, f"review count test in {hex(entry)} {tests}")
    load, branch = tests[0]
    reads = Counter()
    samples_seen = Counter()
    trace = []
    offers = Counter()

    def record(cpu, access, p, n, v, ctx):
        if access == uc.UC_MEM_WRITE:
            trace.append((p - out, v & 0xFFFFFFFF))
        elif OBJ + samples <= p < OBJ + samples + SIZE:
            check(n == 2, "sample size")
            samples_seen[(p - OBJ - samples) // 2 % 6] += 1
        elif n == 1:
            reads[(cpu.reg_read(arm.UC_ARM64_REG_PC), p - OBJ)] += 1

    def select(cpu, pc, n, ctx):
        offers[cpu.reg_read(X + 8)] += 1
        if simulated_empty:
            cpu.reg_write(X + 8, 0)

    m.hook_add(uc.UC_HOOK_MEM_WRITE, record, begin=out, end=OUTPUT + shared + 0x4FFF)
    m.hook_add(uc.UC_HOOK_MEM_READ, record, begin=OBJ, end=OBJ + 0x2FFFF)
    m.hook_add(uc.UC_HOOK_CODE, select, begin=branch, end=branch)
    current = 0x4800 if control == 16 else 0x4880
    payload = {current + 12 * i + off for i in range(N) for off in (0, 4)}
    all_current = range(current, current + 12 * N, 4)
    for i, simulated_empty in enumerate([False, True, False]):
        trace.clear()
        offers.clear()
        reads.clear()
        samples_seen.clear()
        put(m, out + control, "I", 0x11000 if late else 0x1103C)
        run(m, entry, 0x600000, sp=STACK, x0=OBJ, x1=STREAM, lr=0x600000)
        check(len(trace) == 26374 + int(late) and offers == {4: N}, "branch visits")
        check(
            samples_seen == {k: N for k in range(2 if simulated_empty else 6)},
            "sample coverage",
        )
        check(
            m.mem_read(OBJ + samples, SIZE) == raw
            and get(m, out + control, "I") == (0x1103C,),
            "source / control",
        )
        check(
            len([p for p, v in trace if p in all_current]) == N * 3, "current coverage"
        )
        if i == 0:
            reference = list(trace)
            (field,) = [o for (pc, o), n in reads.items() if pc == load and n == N]
            sites = sorted((pc, n) for (pc, o), n in reads.items() if o == field)
            check(
                field == valid - 0x32 and [n for pc, n in sites] == [1, 1, N],
                "count sources",
            )
            check(any(v == 0x20104 for p, v in trace[:170]), "axis output")
            check(
                {p for p, v in trace if p in all_current and v} == payload,
                "current payload",
            )
        elif i == 1:
            check(
                trace == [(p, 0 if p in all_current else v) for p, v in reference],
                "unrelated change",
            )
        else:
            check(trace == reference, "restore")
    return {
        "entry": hex(entry),
        "count_offset": hex(field),
        "read_sites": {hex(pc): n for pc, n in sites},
        "conditional": hex(branch),
        "different_words": len(payload),
        "other_differences": 0,
        "restored": True,
    }


def main():
    opts = argparse.ArgumentParser()
    group = opts.add_mutually_exclusive_group()
    group.add_argument("--images", type=Path)
    group.add_argument("--apple", action="store_true")
    args = opts.parse_args()
    sources = json.loads(Path(__file__).with_name("pza_sources.json").read_text())
    _, reference, _ = fixture()
    results = {}
    for name, (offset, base, control, configs) in CASES.items():
        if name == LOCAL:
            d = validate()
        elif args.images or args.apple:
            spec = sources[name]
            d = (args.images / name).read_bytes() if args.images else fetch(spec)
            check(hashlib.sha256(d).hexdigest() == spec["sha256"], "firmware hash")
        else:
            continue
        results[name] = [
            probe(d[offset:], base, control, reference, cfg) for cfg in configs
        ]
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
