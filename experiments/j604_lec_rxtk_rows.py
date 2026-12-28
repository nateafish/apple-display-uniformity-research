"""Exercise decoded RXTK gates as controls for the J604 four-bit comparison.

BCAL, RXTK, external power inputs and row measurements are synthetic.
DCP and BLM use separate Unicorn instances. No optical or bus simulation.
"""
import argparse
from collections import Counter
from hashlib import sha256, sha384
from itertools import product
from pathlib import Path

import j604_lec_lac_replay as lac
import j604_lec_rejected_reload as reloads
import j604_lec_row_feedback as rows
import j604_lec_rxtk_payload as rxtk
from j604_lec_packet_lanes import PORT, get, uc

INPUTS = (PORT+0x1744, PORT+0x1974)
FACTORS = ((1, 1), (2, 1), (1, 2))
POSITIONS = tuple(range(0x1ba4, 0x1cc4, 4))


class Probe(rows.Feedback):
    def __init__(self, raw):
        super().__init__(raw)
        self.supply = self.put
        self.put = self.inputs
        self.touched = []
        self.m.mem_map(PORT+0x4000, 0x1d000, uc.UC_PROT_READ)
        self.m.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, self.touch,
                        begin=PORT+0x4000, end=PORT+0x20fff)

    def touch(self, m, k, p, n, *_):
        self.touched.append((p, n))

    def inputs(self, p, *values):
        if p in INPUTS:
            self.sources.append(p)
            values = tuple(v*self.factors[INPUTS.index(p)] for v in values)
            assert len(values) == 72 and max(values) < (1 << 21)
        self.supply(p, *values)

    def check(self, cfg, table, words, split, bits, params, factors):
        self.factors, self.sources = factors, []
        self.touched.clear()
        for (at, n), content in zip(reloads.TABLES, table, strict=True):
            assert len(content) == n
            self.m.mem_write(0x40000000+at, content)
        shared, control = params
        # The positive row-enable fixture adds the two row bits. Keep
        # LAC and Sloper enabled as in the DCP reference preparation.
        result = self.trial(cfg, words, split, bits, shared, control | 0x100040)
        assert self.sources == list(INPUTS) and not self.touched
        assert get(self.m, INPUTS[0], "72I") == tuple(
            100000*(1+i % 5)*factors[0] for i in range(72))
        assert get(self.m, INPUTS[1], "72I") == tuple(
            200000*(1+i % 3)*factors[1] for i in range(72))
        for (at, n), content in zip(reloads.TABLES, table, strict=True):
            assert self.m.mem_read(0x40000000+at, n) == content
        assert [a for a, _ in result[-1] if a in POSITIONS] == list(POSITIONS)
        return result


def delta(a, b):
    result = []
    for x, y in zip(a, b, strict=True):
        for (u, v), (s, t) in zip(x, y, strict=True):
            assert u == s
            if v != t:
                result.append(u)
    return result


def audit(raw, vendor):
    assert sha256(raw).hexdigest() == lac.REFERENCE and sha384(vendor).hexdigest() == lac.VENDOR
    pl, _ = rows.config(raw, 0)
    dcp, fb = rows.Defaults(raw, 0), Probe(raw)
    enabled = [dcp.enable(bits, 1) for bits in range(16)]
    counts = Counter()
    for group in (0, 2):
        t = lac.Reload(raw[4096:], vendor, reloads.fixture(False, True), group, 1)
        lac.configure(t, tuple((i*73 % lac.N) << 37 for i in range(lac.N)))
        parser = rxtk.Rows(raw[4096:], t)
        ref = {}
        for gates in range(8):
            parser.receive(16384, gates, 0)
            words = rxtk.shared(t, gates)
            a, _ = lac.full(t)
            before = reloads.tables(t)
            z, _ = lac.full(t, zero=True)
            after = reloads.tables(t)
            assert a == z and before[0] != after[0] and before[1] == after[1]
            assert after[0] == bytes(len(after[0]))
            assert [v for p, v in a if p == lac.BASE+16] == [0x11107c]*2
            for split, factors, table, bits in product((20, 24), FACTORS, (before, after), range(16)):
                result = fb.check(pl, table, words, split, bits, enabled[bits], factors)
                key = (gates & 3, split, factors)
                assert result == ref.setdefault(key, result)
                counts["jobs"] += 1
                counts["feedback"] += len(POSITIONS)
        for gates, split, j in product(range(4), (20, 24), range(2)):
            d = delta(ref[gates, split, FACTORS[0]], ref[gates, split, FACTORS[j+1]])
            assert d == (list(POSITIONS) if gates & (2 >> j) else [])
            counts["responsive" if d else "fixed"] += 1
    assert counts == {"jobs": 3072, "feedback": 221184, "responsive": 16, "fixed": 16}
    print("Three stages per job. Compared all writes after masking only CTRL[5:2].", dict(counts))
    print("Each positive input control changes exactly 72 feedback words. No silicon output inferred.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--apple", action="store_true")
    mode.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN"))
    args = parser.parse_args()
    audit(*(lac.apple() if args.apple else (p.read_bytes() for p in args.files)))
