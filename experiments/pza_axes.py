"""Offline-only axis ablation against pinned DCP. Never serializes modified data."""

import argparse
import hashlib
import json
import struct
from pathlib import Path

import numpy as np
from bcal_isolation import (
    ALLOC,
    BANK,
    DATA,
    GROUPS,
    META,
    OBJ,
    OUTPUT,
    STACK,
    STREAM,
    WORK,
    N,
    X,
    bcal,
    check,
    expected,
    get,
    knee,
    local_record,
    machine,
    payload,
    put,
    run,
    split_adcl,
)
from lac_read import validate


def ablate(m, prefix, grid, taps, counts):
    a, b, c = counts
    fields = np.concatenate([grid[:, : b * c], grid[:, 2 : 2 + a]], axis=1)
    body = prefix[12 : 12 + 214] + bytes(counts) + b"".join(t[: 2 * n] for n, t in zip(counts, taps))
    body += fields.astype("<i2").tobytes() + b"\0"
    body += bytes(-len(body) % 4)
    block = prefix[:8] + struct.pack("<I", 3 + len(body) // 4) + body
    check(len(block) % 4 == 0, "length")
    m.mem_write(DATA, block)
    put(m, META + 0x18, "QQ", DATA + 12, len(body))
    run(m, 0x1B7304, 0x1B75D0, sp=STACK, x0=META, x1=DATA)
    n = m.reg_read(X)
    run(m, 0x1B75D4, 0x1B7610, x0=ALLOC)
    header = m.reg_read(X + 1)
    size, ptr, zones = get(m, header + 0x10C, "IQI")
    check(ptr == ALLOC and m.reg_read(X) == 47 and zones == (N if a + b * c else 0), "parse")
    m.mem_write(OBJ, bytes(0x30000))
    put(m, OBJ + 0x2485C, "II", 36, 56)
    put(m, OBJ + 0x2486C, "I", 2800)
    put(m, OBJ + 0x68, "Q", META)
    put(m, STREAM, "Q", OUTPUT)
    item = {"counts": counts, "parsed_zones": zones, "rounded_bytes": size}
    # Stop before the diagnostic logger if the parser emitted a zero length.
    run(
        m,
        0x2D7C4C,
        0x2D7F28 if zones else 0x2D7F20,
        sp=STACK - 4096,
        x0=OBJ,
        x1=header,
        x2=0,
        x3=0,
        x4=ALLOC,
        x5=size,
    )
    item["valid"] = get(m, OBJ + 0x1D0, "B")[0]
    if not zones:
        check(not item["valid"], "geometry check")
        check(size == 0 and m.reg_read(X + 2) == 2912, "zero-size guard")
        # A nonzero allocator minimum is not a replacement for a valid zone count.
        run(m, 0x2D7C4C, 0x2D7F20, sp=STACK - 4096, x0=OBJ, x1=header, x2=0, x3=0, x4=ALLOC, x5=1)
        check(m.reg_read(X + 2) == 2929 and not get(m, OBJ + 0x1D0, "B")[0], "zone mismatch")
        item["guards"] = ["zero_buffer_length", "zero_parsed_zones_with_one_byte"]
        return item
    check(
        n == size
        and item["valid"] == 1
        and m.reg_read(X + 8) == 0
        and bytes(m.mem_read(WORK, fields.size * 2)) == fields.astype("<i2").tobytes(),
        "receive",
    )
    run(m, 0x2C824C, 0x2C82E0, x0=OBJ, x1=STREAM)
    item["field"] = m.reg_read(X + 21) & 60
    m.mem_write(BANK, b"\xa5" * 0x30000)
    run(m, 0x2C8DA0, 0x2C99B8, sp=STACK, x0=OBJ, x1=STREAM)
    item["axis_word"] = hex(get(m, OUTPUT + 0x6B44C8, "I")[0])
    item["upper"] = get(m, OUTPUT + 0x6B42C4, "I")[0]
    check(
        item["field"] == 60
        and item["upper"] == 20646
        and item["axis_word"] == hex(a | (b << 8) | (c << 16)),
        "unexpected control or count",
    )
    item["knee_mean_code"] = knee(m)["mean_code"]
    item["nonzero_words"] = []
    for (off, stride, _, _, bits), part in zip(GROUPS, (grid[:, : b * c], grid[:, 2 : 2 + a])):
        words = np.frombuffer(m.mem_read(BANK + off, N * stride * 4), "<u4").reshape(N, stride)
        check(np.array_equal(words, expected(part, bits, stride)), "packed bank")
        item["nonzero_words"].append(int(np.count_nonzero(words)))
    return item


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--older", type=Path)
    args = parser.parse_args()
    d = validate()[4096:]
    m = machine()
    raw = payload(local_record()[0])
    (body,) = split_adcl(raw)[b"BCAL"]
    grid, pos = bcal(body)
    check(raw[24 : 24 + len(body)] == body and pos == 231, "format")
    taps = (body[217:225], body[225:227], body[227:231])
    variants = []
    for mask in range(8):
        counts = tuple(v if mask >> i & 1 else 0 for i, v in enumerate((4, 1, 2)))
        variants.append(ablate(m, raw[12 : 24 + 214], grid.astype("<i2").reshape(N, 6), taps, counts))
    sources = [d]
    if args.older:
        z = args.older.read_bytes()
        check(
            hashlib.sha256(z).hexdigest()
            == "0b031b9067e119be0ec9aa85b87adb5228d4c9537f85a8c7aea3f69a017c9480",
            "unknown comparator",
        )
        sources.append(z[4096:])
    sections = [
        (0x2C8294, 0x2C82E0),
        (0x2C8534, 0x2C8564),
        (0x2C8D00, 0x2C8D20),
        (0x2C6FA8, 0x2C6FCC),
        (0x2C92C0, 0x2C92F8),
    ]
    coverage = []
    for idx, src in enumerate(sources):
        shift = 0x398 * idx
        for start, end in sections:
            check(d[start:end] == src[start - shift : end - shift], "different field logic")
        # Search for direct MOVZ/MOVK materializations only. This cannot
        # exclude computed addresses, compact offsets or writes by hardware.
        ops = np.frombuffer(src[:0x380000], "<u4")
        hi = np.flatnonzero((ops & 0x7FFFFFE0) == (0x72A00000 | (0x6B << 5)))
        places = []
        for j in hi:
            lo = 0x52800000 | (0x4010 << 5) | int(ops[j] & 31)
            if lo in (ops[max(0, j - 16) : j] & 0x7FFFFFFF):
                places.append(hex(int(j) * 4))
        check(
            places == [hex(pc - shift) for pc in (0x2C6F88, 0x2C8268, 0x2C8520, 0x2C8610, 0x2C8698)],
            "review controls",
        )
        coverage.append(
            {
                "control_materializations": places,
                "full_literal_occurrences": src.count(struct.pack("<I", 0x6B4010)),
            }
        )
    print(
        json.dumps(
            {
                "comparison": coverage,
                "matched_sections": len(sections) if args.older else None,
                "axes": variants,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
