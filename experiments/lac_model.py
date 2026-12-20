"""Offline DCP history-to-LAC recomputation. Does not request a live update."""

import struct

import numpy as np
from bcal_isolation import ALLOC, DATA, OBJ, STACK, N, get, machine, put, run
from lac_read import check, validate


def model(history, params, lac):
    d = validate()
    versions = []
    for base in (0x3E0308, 0x3E03B8):
        versions.append(
            tuple(
                struct.unpack_from("<" + fmt, d, 4096 + base + p)[0]
                for p, fmt in [(16, "f"), (24, "d"), (68, "f"), (80, "f"), (72, "I"), (76, "I")]
            )
        )
    power, div, cap, factor, b1, b2 = versions[1]
    check(
        versions[0] == versions[1]
        and (power, div, cap, factor)
        == tuple(params[k] for k in ("power", "divisor", "ceiling", "factor"))
        and (b1, b2) == (1, 12),
        "unexpected LACS model",
    )
    m = machine(extra_code=((0x2000, 4096), (0x2B1000, 4096), (0x38D000, 12288)))
    put(m, OBJ + 0x10, "QQ", DATA, N)
    put(m, OBJ + 0x28, "I", N)
    put(m, OBJ + 0x360, "f", power)
    put(m, OBJ + 0x368, "d", div)
    put(m, OBJ + 0x394, "fIIf", cap, b1, b2, factor)

    def execute(h):
        m.mem_write(DATA, np.array(h, dtype="<u8").tobytes())
        m.mem_write(ALLOC, b"\xa5" * (2 * N))
        # After allocation, before notification. No supplied external gain table.
        run(
            m,
            0x2B1468,
            0x2B15B8,
            sp=STACK,
            x19=OBJ,
            x20=0,
            x22=0,
            x23=0,
            x25=0,
            x26=0,
            x27=ALLOC,
            x28=N,
        )
        values = np.frombuffer(m.mem_read(ALLOC, N * 2), "<u2").copy()
        return values, get(m, OBJ + 0x5E8, "f")[0]

    def ref(h):
        return np.minimum(np.expm1((h.astype(float) * factor / div) ** power), cap)

    def codes(h):
        return np.floor(ref(h) * 2 ** (b1 + b2) + 0.5)

    v, peak = execute(history)
    check(np.array_equal(v, codes(history).ravel()), "history recomputation")
    inverse = lambda x: np.log1p(x) ** (1 / power) * div / factor
    threshold = inverse(0.5 / 2 ** (b1 + b2))
    h = np.geomspace(1, inverse(cap) * 1.5, N).astype("<u8")
    h[:4] = np.array(
        [threshold * 0.99, threshold * 1.01, inverse(cap) * 1.1, history.max()], dtype="<u8"
    )
    s, limit = execute(h)
    check(tuple(s[:4]) == (0, 1, 2048, 0) and limit == cap, "sensitivity")
    deviations = abs(s.astype(float) - codes(h))
    check(deviations.max() <= 1 and np.unique(s).size > 100, "model error")
    lo, hi = int(threshold * 0.99), int(threshold * 1.01)
    while hi - lo > 1:
        test = np.linspace(lo, hi, N, dtype="<u8")
        out, _ = execute(test)
        check(out[0] == 0 and out[-1] == 1 and np.all(out[1:] >= out[:-1]), "onset")
        i = int(np.argmax(out))
        lo, hi = int(test[i - 1]), int(test[i])
    return {
        "both_constants_match_active_parameters": True,
        "history_matches_readback": bool(np.array_equal(v, lac.ravel())),
        "emulated_max_code": int(v.max()),
        "emulated_peak": peak,
        "unrounded_reference_peak": float(ref(history).max()),
        "first_nonzero_counter": hi,
        "max_history_over_first_nonzero": int(history.max()) / hi,
        "synthetic_distinct_codes": int(np.unique(s).size),
        "synthetic_max_code": int(s.max()),
        "synthetic_double_formula_different": int(np.count_nonzero(deviations)),
        "synthetic_max_abs_code_error": int(deviations.max()),
    }
