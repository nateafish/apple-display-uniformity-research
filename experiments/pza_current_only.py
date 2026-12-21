"""J604 local, in-memory only. Compare current-only packing with factory and restore.
Unicorn emulates the DCP stages. No image edits, exported records, or display requests.
"""

import json

import numpy as np
from bcal_isolation import (
    META,
    OBJ,
    OUTPUT,
    SIZE,
    STACK,
    WORK,
    N,
    bcal,
    check,
    get,
    local_record,
    payload,
    put,
    receive,
    run,
    split_adcl,
    uc,
)
from bcal_postpack import CTRL, LIMIT, SLOTS, banks, configure, fixture, scalar
from pza_axes import ablate
from pza_mirror import paired
from pza_staging import SHARED, actors, run_stage, validate

STATIC, FULL, ON, OFF, FRAME = 0x2CF178, 0x2C81D0, 0x2CA6A4, 0x2CB150, 0x2D82E4
CURRENT = set(range(0x6B8800, 0x6B8800 + 12 * N, 4))
STATS = SHARED + 0x6334


class Bench:
    def __init__(self):
        m, base, _ = fixture(stream_capacity=0x900000)
        self.m = m
        actors(m, validate()[4096:])
        raw = payload(local_record()[0])
        (body,) = split_adcl(raw)[b"BCAL"]
        _, pos = bcal(body)
        check(raw[24 : 24 + len(body)] == body, "record order")
        self.block = raw[12 : 24 + len(body)]
        self.start = pos + 12
        self.factory = body[pos : pos + SIZE]
        check(
            self.factory == base[WORK - OBJ : WORK - OBJ + SIZE],
            "inconsistent BCAL source",
        )
        grid = np.frombuffer(self.factory, "<i2").reshape(N, 6).copy()
        grid[:, 2:] = 0
        self.zero = grid.tobytes()
        grid[:, 2:] = paired().reshape(N, 6)[:, 2:]
        self.mirror = grid.tobytes()
        m.mem_write(OBJ, base)
        put(m, OBJ + 0xB8, "Q", META + 0x600)
        put(m, OBJ + 0x78, "II", 10000000, 10000000)
        run(m, 0x2D0724, 0x2D085C, x19=OBJ, x21=OBJ + 0x2485C, sp=STACK)
        blank = bytearray(m.mem_read(OBJ, len(base)))
        blank[0xC4:0x1D1] = bytes(0x1D1 - 0xC4)
        blank[0x20] &= ~2
        blank[WORK - OBJ : WORK - OBJ + SIZE] = bytes(SIZE)
        self.template = bytes(blank)
        self.events = []

        def log(cpu, access, addr, n, val, ctx):
            check(n == 4 and not addr % 4, "alignment")
            self.events.append((addr - OUTPUT, val & 0xFFFFFFFF))

        m.hook_add(uc.UC_HOOK_MEM_WRITE, log, begin=OUTPUT, end=OUTPUT + 0x7B6000)

    def pending(self):
        return get(self.m, OBJ + 0x20, "I")[0]

    def active(self):
        return get(self.m, OBJ + 0xC0, "B")[0]

    def stats(self):
        return get(self.m, OUTPUT + STATS, "35I")

    def record(self, data):
        check(not self.active(), "inactive only")
        s = self.start
        self.events.clear()
        receive(self.m, self.block[:s] + data + self.block[s + SIZE :], data)
        check(not self.events and self.pending() & 2, "unexpected receiver state")

    def step(self, pc, en=0):
        self.events.clear()
        run_stage(self.m, pc, en)
        check(
            scalar(self.m, LIMIT) == 20646 and scalar(self.m, CTRL) == 0x1103C,
            "controls",
        )
        return list(self.events)

    def prepare(self, data, after=None):
        self.m.mem_write(OBJ, self.template)
        self.record(data)
        static = self.step(STATIC)
        check(
            sorted(p for p, v in static if p in SLOTS) == sorted(SLOTS), "PZA coverage"
        )
        if after is not None:
            self.record(after)
        power = self.step(ON, 1)
        check(self.active() and not any(p in SLOTS for p, v in power), "activation")
        check(set(range(STATS, STATS + 140, 4)) <= {p for p, v in power}, "statistics")
        return static, power


def diff(t1, t2):
    check([p for p, v in t1] == [p for p, v in t2], "write order")
    return [p for (p, v), (_, x) in zip(t1, t2) if v != x]


def count(data):
    return int(np.count_nonzero(np.frombuffer(data, "<u4")))


def frame_controls(b):
    # Synthetic LUS data as in bcal_postpack. Run on a fresh staged object.
    b.prepare(b.zero, b.factory)
    m = b.m
    obj = bytes(m.mem_read(OBJ, 0x30000))
    keep = banks(m), b.stats()
    writes = {}
    for mask in range(16):
        trials = []
        for pending in (0, 2):
            stream, reads = configure(
                m, obj, entry=FRAME, pending=(mask << 4) | pending, profile=1
            )
            check(b.active() and b.pending() == pending, "frame flags")
            check(
                (banks(m), b.stats()) == keep
                and not SLOTS.intersection(reads + [p for p, v in stream]),
                "frame PZA",
            )
            check(
                scalar(m, LIMIT) == 20646 and scalar(m, CTRL) == 0x1103C,
                "frame controls",
            )
            trials.append((stream, reads))
        check(trials[0] == trials[1], "pending bit changed frame output")
        writes[hex(mask << 4)] = len(trials[0][0])
    check(
        [writes[hex(k)] for k in (0, 16, 32, 64, 128, 240)] == [0, 1, 1, 334, 326, 336],
        "LUS controls",
    )
    return {
        "combinations": 32,
        "non_pza_writes_by_flags": writes,
        "pza_reads_and_writes": 0,
        "pending_bit_unchanged": True,
    }


def axis_control():
    """Contrast the existing zero-axis fixture with a loop-local decision.
    Fresh machines keep the different fragment endpoints independent.
    The absent-axis calculation is a fixture outcome, not a supported mode.
    """
    t = []
    out = []
    for a in (4, 0):
        b = Bench()
        m = b.m
        raw = b.block
        body = raw[12:]
        check(b.start == 243, "BCAL layout")
        taps = (body[217:225], body[225:227], body[227:231])
        v = ablate(
            m, raw[:226], np.frombuffer(b.factory, "<i2").reshape(N, 6), taps, (a, 1, 2)
        )
        m.ctl_flush_tb()
        put(m, OBJ + 0xB8, "Q", META + 0x600)
        put(m, OBJ + 0x78, "II", 10000000, 10000000)
        run(m, 0x2D0724, 0x2D085C, x19=OBJ, x21=OBJ + 0x2485C, sp=STACK)
        tr = b.step(STATIC)
        pw = b.step(ON, 1)
        v.update(static=len(tr), on=len(pw), ABC=b.stats()[:3])
        out.append(v)
        t.append((tr, pw))

    static = diff(t[0][0], t[1][0])
    other = [p for p in static if p not in CURRENT]
    active = diff(t[0][1], t[1][1])
    check(
        len(static) == 4040 and len(other) == 8 and set(other).isdisjoint(SLOTS),
        "global axis fields",
    )
    check(active == [STATS, STATS + 4], "absent axis coefficient contrast")
    return {
        "cases": out,
        "changed_outside_current": [hex(p) for p in other],
        "changed_on": len(active),
    }


def result():
    b = Bench()
    m = b.m
    st, on = b.prepare(b.factory)
    dual, current = banks(m)
    stats = b.stats()
    out = {
        "static_writes": len(st),
        "activation_writes": len(on),
        "factory_nonzero": [count(dual), count(current)],
        "limit": scalar(m, LIMIT),
        "control": hex(scalar(m, CTRL)),
        "cases": {},
    }
    for name, first, second in (
        ("factory", b.factory, None),
        ("current_zero", b.zero, None),
        ("mirror_current", b.mirror, None),
        ("factory_then_zero", b.factory, b.zero),
        ("current_zero_then_factory", b.zero, b.factory),
    ):
        new_st, new_on = b.prepare(first, second)
        src = first if second is None else second
        check(m.mem_read(WORK, SIZE) == src, "working source")
        check(b.pending() == (0 if second is None else 2), "pending")
        d, c = banks(m)
        delta = diff(st, new_st)
        check(d == dual and set(delta) <= CURRENT, "outside current table")
        check((count(c) == 0) == (first == b.zero), "current content")
        changed = diff(on, new_on)
        check(
            changed == ([STATS, STATS + 4] if src == b.zero else []), "activation diff"
        )
        check((stats == b.stats()) == (src != b.zero), "statistics diff")
        before = b.pending()
        frame = b.step(FRAME)
        again = b.step(ON, 1)
        check(banks(m) == (d, c) and b.active() and b.pending() == before, "repeat")
        check(not any(p in SLOTS for p, v in frame + again), "PZA rewritten")
        row = out["cases"][name] = {
            "changed_static": len(delta),
            "zones": len({(p - 0x6B8800) // 12 for p in delta}),
            "current_nonzero": count(c),
            "changed_on": len(changed),
            "ABC": b.stats()[:3],
            "pending": before,
            "repeat_on_writes": len(again),
            "frame_writes": len(frame),
        }
        before_stats = b.stats()
        refresh = b.step(FULL)
        check(b.active() and b.pending() == before, "full state")
        check(b.stats() == before_stats, "full changed statistics")
        check({p for p, v in refresh if p in SLOTS} == SLOTS, "missing full writes")
        check(
            banks(m)
            == (
                dual,
                current
                if src == b.factory
                else bytes(len(current))
                if src == b.zero
                else c,
            ),
            "full table",
        )
        row.update(
            active_full_writes=len(refresh),
            after_full_nonzero=count(banks(m)[1]),
            after_full_pending=b.pending(),
        )
        if name == "current_zero_then_factory":
            check(not diff(st, refresh), "restore trace")
            check(b.stats() == stats and not changed, "not restored")
    out["active_update"] = frame_controls(b)
    out["axis_control"] = axis_control()
    return out


if __name__ == "__main__":
    print(json.dumps(result(), indent=2))
