"""Statically decode named BLM tunable arguments in the staged J604 restore image."""

import json
import re
import struct

from bcal_postpack import CTRL, LIMIT, SLOTS, configure, fixture
from blm_zone_status import check, staged_kernel
from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs
from pza_split import layout, validate

im = staged_kernel()


def cmds(base, data=im):
    p = base + 32
    for _ in range(struct.unpack_from("<I", data, base + 16)[0]):
        kind, n = struct.unpack_from("<II", data, p)
        yield kind, p, n
        p += n


def segments(data):
    return [
        struct.unpack_from("<4Q", data, p + 24)
        for c, p, n in cmds(0, data)
        if c == 0x19
    ]


segs = segments(im)


def where(addr, n=4, ranges=segs):
    addr |= 0xFFFFFE0000000000
    (off,) = [f + addr - v for v, _, f, l in ranges if v <= addr and addr + n <= v + l]
    return off


def symbols(data=im):
    for c, p, n in cmds(0, data):
        if c != 0x80000035:
            continue
        _, base, i = struct.unpack_from("<QQI", data, p + 8)
        if (
            bytes(data[p + i : p + n]).split(b"\0")[0]
            != b"com.apple.driver.AppleMobileDispH16G-DCP"
        ):
            continue
        for k, q, _ in cmds(base, data):
            if k != 2:
                continue
            s, cnt, b = struct.unpack_from("<III", data, q + 8)
            for i in range(s, s + cnt * 16, 16):
                idx, addr = struct.unpack_from("<I4xQ", data, i)
                name = (
                    bytes(data[b + idx : b + idx + 230])
                    .split(b"\0")[0]
                    .decode("ascii", errors="replace")
                )
                if "DispTarget604" not in name or "pcc_pcc_blm" not in name:
                    continue
                target = name.split("DispTarget")[1].split("die_")[0][:-2]
                end = name.split("_pcc_blm")[1]
                if end.startswith("14write_"):
                    continue
                yield target, end, addr & 0xFFFFFFFF


md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)


def destinations(a, data=im, ranges=segs):
    # Retain only integer address arithmetic that builds the writer arguments.
    # This is a static analysis of the successful path, not execution of a driver.
    start = where(a, 600, ranges)
    code = {p: (op, r) for p, l, op, r in md.disasm_lite(data[start : start + 600], a)}
    values = {1: 0}

    def arg(s):
        if s.startswith("#"):
            return int(s[1:], 0)
        return values.get(int(s[1:]))

    pc = a
    writes = []
    source = None
    count = None
    for _ in range(400):
        op, r = code[pc]
        pc += 4
        if op in ("braa", "blraa"):
            check(source is not None and 1 in values, "missing writer arguments")
            writes.append((values[1], source))
            source = None
            for i in range(19):
                values.pop(i, None)
            if op == "braa":
                break
        elif op in ("ret", "retab"):
            break
        elif op == "cmp" and r.endswith(", #0x20") and code[pc][0] == "b.ne":
            # 24B2083 iterates over a 32-byte array with a byte index.
            index = arg(r.split(", ")[0])
            check(index in range(4, 33, 4), "staggering index")
            count = 32 - index
        elif op == "b.ne":
            check(count is not None, "unknown loop")
            if count:
                pc = arg(r)
        elif op == "ldr" and r.startswith("w2, "):
            operands = r.split("[", 1)[-1].rstrip("]").split(", ")
            source = arg(operands[0]) + (
                arg(operands[1]) << (arg(operands[2][4:]) if len(operands) > 2 else 0)
            )
        elif op in ("mov", "movk", "add", "subs", "adrp", "ldr"):
            f = r.split(", ")
            if not re.fullmatch("[xw][0-9]+", f[0]):
                continue
            dst = int(f[0][1:])
            if op == "ldr":
                values.pop(dst, None)
                continue
            if f[1] == "sp":
                continue
            x = arg(f[1])
            if op in ("add", "subs"):
                y = arg(f[2])
                x = (
                    None
                    if x is None or y is None
                    else x
                    + (-1 if op == "subs" else 1)
                    * (y << (arg(f[3][4:]) if len(f) == 4 else 0))
                )
                if op == "subs":
                    count = x
                    check(0 <= count <= 7, "loop count")
            elif op == "movk":
                shift = arg(f[2][4:])
                x = (
                    None
                    if dst not in values
                    else (values[dst] & ~(65535 << shift)) | (x << shift)
                )
            if x is None:
                values.pop(dst, None)
            else:
                values[dst] = x
    else:
        raise ValueError("unrecognized control flow")
    return writes


def comparison():
    names = {}
    sections = []
    for t, s, a in symbols():
        if "write_tunables" in s:
            sections.append((t, s, a))
        else:
            k = s.split("pcc_blm_blm_")[1].split("_tunable")[0]
            names[(t, a)] = k
    m, state, _ = fixture()
    layout(m, validate()[4096:])
    trace, _ = configure(m, state)
    used = {p for p, _ in trace}
    check(CTRL in used and LIMIT in used and SLOTS.issubset(used), "DCP control")
    results = {}
    for t, s, a in sections:
        out = results.setdefault(t, {})
        for dest, src in destinations(a):
            key = names.get((t, src))
            if key is None:
                candidates = [
                    k
                    for (target, ptr), k in names.items()
                    if target == t
                    and k == "config_staggering_grp_config"
                    and ptr < src < ptr + 32
                ]
                (key,) = candidates
            check(
                dest not in used and dest not in SLOTS and dest != CTRL,
                "overlapping destination",
            )
            value = struct.unpack_from("<I", im, where(src))[0]
            out.setdefault(key, []).append([hex(dest), hex(value)])
    check(
        {t: sum(map(len, records.values())) for t, records in results.items()}
        == {"604": 15, "604SFM2": 9, "604SFM3": 9},
        "tunable count",
    )
    check(
        all(
            out["config_blm_array_config"][0][0] == hex(CTRL + 4)
            for out in results.values()
        ),
        "array offset",
    )
    # Pending bit 0 can schedule the independent generic BLM initialization.
    basic, _ = configure(m, state, pending=0)
    generic, _ = configure(m, state, pending=1)
    both, _ = configure(m, state, pending=3)
    pre = generic[:10]
    check(generic[10:] == basic and both == pre + trace, "generic initialization")
    keys = {
        int(a, 16) for v in results.values() for values in v.values() for a, b in values
    }
    check(
        {a for a, _ in pre} <= keys
        and not any(a in SLOTS or a == CTRL for a, b in pre),
        "pending destinations",
    )
    return {
        "variants": results,
        "intersect_full_fixture": 0,
        "pending_bit0_prefix": [[hex(a), hex(b)] for a, b in pre],
        "intersect_pending_bit0": len(pre),
    }


def main():
    print(json.dumps(comparison(), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
