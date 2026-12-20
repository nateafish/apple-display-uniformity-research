"""Remove left/right PZA differences with a single synthetic sample source in Unicorn.
Only aggregates leave the emulator. No exportable calibration file or display request.
"""

import json

import numpy as np
from bcal_isolation import (
    GROUPS,
    OBJ,
    SIZE,
    STACK,
    WORK,
    N,
    X,
    bcal,
    check,
    expected,
    knee,
    local_record,
    payload,
    receive,
    run,
    split_adcl,
)
from bcal_postpack import CTRL, LIMIT, SLOTS, banks, configure, fixture, scalar
from lac_read import validate
from pza_telemetry import coeffs, constants, setup, target_number


def paired():
    # 252 checkerboard cells plus 20 interleaved extras per quadrant.
    r, c = np.indices((18, 28))
    q = ((r + c) % 2 == 0).astype("<i2")
    j = np.arange(20)
    q[(5 * j + 3) % 18, (9 * j + 2) % 28] = 1
    # Keep the repeated six-zone notch footprint clear, preserving row and column sums.
    q[0, 26] = q[1, 23] = 0
    q[1, 26] = q[0, 23] = 1
    top = np.hstack((q, q[:, ::-1]))
    a = np.vstack((top, top[::-1, :]))
    check(not a[0, 25:31].any() and a.sum() == 1088, "notch and total")
    check(set(a.sum(1)) == {30, 32} and set(a.sum(0)) == {18, 20}, "distribution")
    x = np.zeros((36, 56, 6), "<i2")
    x[:, :, 2] = a
    return x


def report():
    d = validate()[4096:]
    num = target_number(d)
    raw = payload(local_record()[0])
    (body,) = split_adcl(raw)[b"BCAL"]
    _, pos = bcal(body)
    check(raw[24 : 24 + len(body)] == body, "factory layout")
    original = raw[12 : 24 + len(body)]
    start = 12 + pos
    factory = np.frombuffer(original, "<i2", 6 * N, start).reshape(36, 56, 6)
    candidate = paired()
    m, base, _ = fixture()
    setup(m, d)
    inputs = constants(m, num)
    comparison = {}
    reference = None
    original_tables = None
    original_trace = None
    mask = None
    for key, samples in [
        ("original", factory),
        ("zero", np.zeros_like(factory)),
        ("mirror", candidate),
        ("restore", factory),
    ]:
        data = samples.tobytes()
        block = original[:start] + data + original[start + SIZE :]
        # New inactive receiver per trial. The previous emulated tables stay mapped.
        m.mem_write(OBJ, bytes(len(base)))
        state = receive(m, block, data)
        lo = WORK - OBJ
        check(
            state[:lo] == base[:lo] and state[lo + SIZE :] == base[lo + SIZE :],
            "receiver outside samples",
        )
        m.ctl_flush_tb()
        run(m, 0x2CCC80, 0x2CCE30, sp=STACK, x20=OBJ)
        check(m.reg_read(X + 13) == m.reg_read(X + 5) == 833, "first tap operand")
        m.ctl_flush_tb()
        workpoint = knee(m)
        m.ctl_flush_tb()
        stats = coeffs(m, state, inputs, "factory")
        trace, _ = configure(m, state)
        left = [t for t in trace if t[0] not in SLOTS]
        offsets = [t[0] for t in trace]
        check(len(left) == 8696 and len(trace) - len(left) == 26208, "coverage")
        if reference is None:
            reference = left, offsets
        check((left, offsets) == reference, "other writes and order")
        check(
            (scalar(m, CTRL), scalar(m, LIMIT), scalar(m, 0x6B44C8))
            == (0x1103C, 20646, 0x20104),
            "scalar controls",
        )
        tables = banks(m)
        if key == "original":
            original_tables = tables
            original_trace = trace
        if key == "restore":
            check(
                tables == original_tables and trace == original_trace, "restored output"
            )
        summary = []
        for out, (_, stride, start_field, end_field, bits) in zip(tables, GROUPS):
            grid = samples.reshape(N, 6)[:, start_field:end_field]
            words = np.frombuffer(out, "<u4").reshape(36, 56, stride)
            check(
                np.array_equal(words.reshape(N, stride), expected(grid, bits, stride)),
                "packed contents",
            )
            mismatch = int(np.any(words[:, :28] != words[:, 55:27:-1], axis=2).sum())
            summary.append([int(np.count_nonzero(words)), mismatch])
        comparison[key] = {
            "mean_code": workpoint["mean_code"],
            "ABC": stats,
            "banks_nonzero_and_mirror_mismatch": summary,
        }
        if key == "mirror":
            check(summary == [[0, 0], [1088, 0]], "packed symmetry")
            mask = samples[:, :, 2].copy()
            check(
                np.array_equal(samples, samples[::-1])
                and np.array_equal(samples, samples[:, ::-1]),
                "both axes",
            )
            check(
                stats == comparison["original"]["ABC"] != comparison["zero"]["ABC"],
                "integer coefficients",
            )
            check(
                workpoint["mean_code"] != comparison["original"]["mean_code"],
                "internal mean must be reported",
            )
    check(comparison["restore"] == comparison["original"], "restore")
    neighbors = {}
    for count in (1087, 1088, 1089):
        trial = bytearray(base)
        a = np.zeros((N, 6), "<i2")
        i = np.arange(N)
        a[:, 2] = (i + 1) * count // N - i * count // N
        trial[lo : lo + SIZE] = a.tobytes()
        out = coeffs(m, bytes(trial), inputs, "factory")
        check((out == comparison["original"]["ABC"]) == (count == 1088), "neighbor")
        neighbors[str(count)] = out
    return {
        "host": "Mac16,1 / 26D5036g",
        "target_used": num,
        "fixture": "2D, built-in statistics",
        "workpoint_compare": [833, 833],
        "unchanged_nonzone_stores": len(reference[0]),
        "order_identical": True,
        "zone_stores": len(SLOTS),
        "control": "0x1103c",
        "upper": 20646,
        "axes": "0x020104",
        "pair_count_per_bank": N // 2,
        "bank_order": ["S1-S2", "S3-S6"],
        "counts_by_row": sorted(set(mask.sum(1).tolist())),
        "counts_by_col": sorted(set(mask.sum(0).tolist())),
        "one_code_slots": int(mask.sum()),
        "six_notch_slots_zero": True,
        "comparison": comparison,
        "spread_counts_ABC": neighbors,
    }


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
