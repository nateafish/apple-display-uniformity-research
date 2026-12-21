"""Compare PZA pack returns and Mapper handoffs across pinned DCP images.

Only local files and optional reads of the Apple ZIP ranges in the project
manifest are used. No device transactions, CPU emulation or firmware execution.
"""

import argparse
import json
import re
import struct
from pathlib import Path

import numpy as np
from pza_access import decode
from pza_external import CASES, blms, read_inputs, sha
from pza_reload import imm, lec_exits
from pza_switch_paths import A64, TH, check, control_bit, op, sites, validate


def callers(d, entry):
    # Scan all aligned file words for B or BL with a matching signed imm26.
    w = np.frombuffer(d, dtype="<u4", count=len(d) // 4)
    i = np.flatnonzero((w >> 26 == 0x25) | (w >> 26 == 5))
    return [4 * int(j) for j in i[((i + w[i]) & 0x3FFFFFF) == entry // 4]]


def inspect_pack(name, d):
    anchor = CASES[name][-1]
    ins = list(A64.disasm_lite(d[anchor : anchor + 0x1B00], anchor))
    first, end = [p for p, _, m, _ in ins if m.startswith("ret")][:2]
    (div,) = [
        p
        for j, (p, _, m, _) in enumerate(ins)
        if first < p < end and m == "udiv" and ins[j + 2][2] == "udiv"
    ]
    start = next(
        (p for p, _, m, _ in ins if first < p < div and m == "pacibsp"), first + 4
    )
    if op(d, start - 12).startswith("ldrb w8, [x0,") and op(d, start - 4).startswith(
        "b.ne"
    ):
        start -= 12
    body = [i for i in ins if start <= i[0] <= end]
    check(len(body) * 4 == end - start + 4, "packer gaps")
    calls = []
    for j, (p, _, m, a) in enumerate(body):
        check(
            "[x20, #0x10]" not in a and m not in ("br", "braa", "brab"),
            "review stream or jump",
        )
        if not m.startswith("bl"):
            continue
        check(m in ("blraa", "blr"), "new call form")
        prev = body[max(j - 14, 0) : j]
        load = max(
            i for i, x in enumerate(prev) if x[2:] == ("ldr", "x0, [x20, #0x18]")
        )
        store = max(i for i, x in enumerate(prev) if x[2] == "str" and "uxtw" in x[3])
        check(
            any(
                m == "cbz" and a.startswith("x0, ") and imm(a) > p
                for _, _, m, a in prev[max(load, store) + 1 :]
            ),
            "callback not guarded",
        )
        if m == "blraa":
            check("#0xf4c9" in prev[-1][3], "observer tag")
        calls.append(p)
    check(len(calls) == 24, "packer call count")
    full = []
    reload = []
    for p in callers(d, start):
        check(op(d, p).startswith("bl "), "tail call")
        after = sites(d, [p + 4, p + 8, p + 12])
        seq = list(after.values())
        if (
            seq[1] == "and w8, w8, #0xfffffffd"
            and seq[0].startswith("ld")
            and seq[2].startswith("st")
            and seq[0].split("[")[-1] == seq[2].split("[")[-1]
        ):
            reload.append((p, after))
        elif "mov x0, x20" in seq and "mov x1, x19" in seq:
            full.append((p, after))
        else:
            raise ValueError(name + " alternate return")
    ((f, fa),) = full
    ((r, ra),) = reload
    return {
        "packer": hex(start),
        "stride_div": hex(div),
        "return": hex(end),
        "post_store_calls": len(calls),
        "full": {hex(f): fa},
        "reload": {hex(r): ra},
    }


def control_reads(b, x, ctrl):
    """Classify load sites, not executions. A cached word is kept separate.
    Do not infer what a circuit does with the bits just because software
    reads a whole word for a masked update.
    """
    ins = list(TH.disasm_lite(b[x:], x))
    ix = {p: i for i, (p, *_) in enumerate(ins)}
    accesses = [
        (ix[p], o)
        for p, o, t, _ in decode(b, "thumb", 0, x, len(b), region=(ctrl, ctrl + 4))
        if t == ctrl
    ]
    stores = {i: control_bit(ins, i) for i, o in accesses if o.startswith("st")}
    seen = set()
    out = {}
    for j, opname in accesses:
        if not opname.startswith("ld"):
            continue
        p, _, _, a = ins[j]
        reg = a.split(",")[0]
        m, v = ins[j + 1][2:]
        k, w = ins[j + 2][2:]
        if m == "ubfx" and v == f"{reg}, {reg}, #0x14, #1" and k.startswith("strb"):
            kind = "cache_bit20"
        elif m == "lsls" and v.startswith(f"{reg}, {reg}, ") and k in ("bmi", "bpl"):
            kind = f"test_bit{31 - imm(v)}"
        elif m == "movs" and k == "str" and w == f"{reg}, [r4, #0x3c]":
            kind = "save_word"
        else:
            # First control store in this basic sequence. One load feeds
            # two alternatives for bit 21 in the newer M3 programs.
            indices = [i for i in stores if 0 < i - j <= 10]
            i = min(indices)
            check(
                not any(j < t < i and o.startswith("ld") for t, o in accesses),
                "intervening control load",
            )
            targets = [i]
            if k == "beq":
                alt = ix[imm(w)]
                check(
                    alt + 1 in stores and stores[alt + 1] == stores[i] == 21,
                    "alternate store",
                )
                targets.append(alt + 1)
            seen.update(targets)
            kind = f"rmw_bit{stores[i]}"
        out[hex(p)] = kind
    check(seen == set(stores), "unclassified stores")
    return out


def spi_irq(b, x, base, dest):
    """Link the adjacent handler to its vector and both callback loads."""
    handler = next(
        pc + n
        for pc, n, m, a in TH.disasm_lite(b[dest : dest + 0x180], dest)
        if m == "pop" and "pc" in a
    )
    code = {
        p - handler: (m, a)
        for p, _, m, a in TH.disasm_lite(b[handler : handler + 0x70], handler)
    }
    check(
        code[0x14][0] == "movw"
        and code[0x14][1].startswith("r8, ")
        and code[0x1E] == ("movt", "r8, #0x1000"),
        "slot base",
    )
    for off, target in [(0x28, 0x58), (0x32, 0x64)]:
        check(
            imm(code[off][1]) == target + handler
            and code[target] == ("ldr.w", "r0, [r8]")
            and code[target + 8] == ("blx", "r0"),
            "SPI callback",
        )
    (call,) = [
        p
        for p, _, m, a in TH.disasm_lite(b[x:], x)
        if m == "bl" and a == f"#{hex(handler)}"
    ]
    (vector,) = [
        i
        for i in range(1, x // 4)
        if struct.unpack_from("<I", b, i * 4)[0] - base == call - 10
    ]
    return {
        "vector": vector,
        "handler": hex(handler),
        "callback_slot_offset": hex(imm(code[0x14][1])),
        "calls": [hex(handler + i) for i in (0x60, 0x6C)],
    }


def mapper(d, x, b):
    # Match by worker addresses. Some iPad13 images keep the initial data
    # BEFORE the code, others keep it after. Do not use the nearest strings.
    pat = b"".join(re.escape(struct.pack("<I", i)) + b".{12}" for i in range(6))
    matches = []
    for hit in re.finditer(pat, d, re.DOTALL):
        t = hit.start()
        n = 7 if struct.unpack_from("<I", d, t + 96)[0] == 6 else 6
        rows = [struct.unpack_from("<4I", d, t + i * 16) for i in range(n)]
        base = 0x10002D if x == 0x3D4 else 1
        workers = [w - base for _, _, w, _ in rows]
        if not all(x <= p < len(b) for p in workers):
            continue
        lec, spi, tail = workers[-4:-1]
        if not all(
            next(TH.disasm_lite(b[p : p + 4], p))[2].startswith("push")
            for p in [lec, spi]
        ):
            continue
        matches.append((t, n, lec, spi, tail, rows, base))
    ((t, n, lec, spi, tail, rows, base),) = matches
    check([r[1] for r in rows] == [1, *range(1, n - 2), n - 1, 1], "mapper gates")
    paths = lec_exits(b, lec, spi, n - 3)
    send, dest = [
        (pc, imm(a)) for pc, _, m, a in TH.disasm_lite(b[spi:tail], spi) if m == "bl"
    ][-1]
    # Only direct calls or unconditional branches in the linear Thumb scan.
    direct = [
        pc
        for pc, _, m, a in TH.disasm_lite(b[x:], x)
        if m in ("bl", "b", "b.w") and a in (f"#{hex(spi)}", f"#{hex(dest)}")
    ]
    check(direct == [send], "other SPI path")
    return {
        "descriptor": hex(t),
        "row_count": n,
        "lec": hex(lec),
        "lec_callback": hex(rows[-4][3] - base),
        "exit_landmarks": paths,
        "spi": hex(spi),
        "spi_callback": hex(rows[-3][3] - base),
        "send": hex(send),
        "send_target": hex(dest),
        "direct_spi_or_send": list(map(hex, direct)),
        "spi_irq": spi_irq(b, x, base, dest),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--images", type=Path)
    source.add_argument("--apple", action="store_true")
    parser.add_argument(
        "--portable", action="store_true", help="skip locally installed image"
    )
    args = parser.parse_args()
    items = read_inputs(args.images)
    if not args.portable:
        items["local"] = validate()[4096:]
    out = {}
    mc = {}
    for name in CASES:
        if name not in items:
            continue
        d = items[name]
        out[name] = inspect_pack(name, d)
        for a, x, b in blms(d):
            key = sha(b)
            if key not in mc:
                mc[key] = {
                    "examined_in": name,
                    "start": hex(a),
                    "matches": [],
                    "control_reads": control_reads(b, x, CASES[name][0]),
                    **mapper(d, x, b),
                }
            mc[key]["matches"].append(name)
    print(json.dumps({"dcp": out, "blm_by_program_sha256": mc}, indent=2))


if __name__ == "__main__":
    main()
