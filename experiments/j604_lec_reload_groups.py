"""Trace a change of Sloper state across synthetic M3 scheduler transitions.

The receiver actually rejects the 260 reindexed rows. Only its resulting
control word, two tables and coefficients enter a second private emulator.
The scheduler inputs, chosen M3 transition, packet, port data and vectors
are independent controlled inputs. No device, suspend or hardware model.
"""
import argparse
from collections import Counter
from hashlib import sha256, sha384
from itertools import product
from pathlib import Path

import unicorn as uc

import j604_lec_lac_replay as replay
from j604_lec_bank_events import (
    BANKS, CACHE, COEFF, CTRL, DATA, MARKS, N, PACKETS, PORT, RAM, STRIDE,
    WINDOWS, Series, expected, get,
)
from j604_lec_geometry_packets import SAVED
from j604_lec_packet_lanes import CODE, GAP, READ, SPI, WRITE
from j604_lec_lus_poll import FIRST, REQUEST, SECOND
from j604_lec_pending_las import CMD, MODE


ENABLED = (1 << 19) | (1 << 9) | (1 << 15)
SAVED_BIT = CACHE+0x31
POLLS = (0x50004110, 0x50020110)
ROUTES = ((2,), (1, 2), (0, 2))
CASES = (("A", "A"), ("A", "Z"), ("A", "F"), ("F", "R"), ("A", "R"))


def selections(raw, vendor, group):
    """A success, Z hypothetical output filter, F failed reload, R restored keys."""
    mini = replay.fixture()[0]
    trial = replay.Reload(raw[4096:], vendor, mini, group, 1)
    replay.configure(trial, tuple((i*73 % N) << 37 for i in range(N)))
    a = replay.full(trial)
    z = replay.full(trial, zero=True)
    assert z[0] == a[0] and z[1] != a[1]
    saved = list(trial.p.requests)
    trial.p.requests.clear()
    assert trial.p.parse(mini) == 1
    assert [k for k, *_ in trial.p.requests] == [47, 55, 55]+[54]*260
    assert len(trial.p.failures) == 260 and trial.r.reject == Counter({1: 80, 2: 180})
    trial.p.requests[:] = saved
    failed = replay.full(trial, complete=False)
    assert len(a[0])-len(failed[0]) == 223
    assert all(trial.r.accept(*item) for item in saved[2:])
    restored = replay.full(trial)
    assert restored == a
    result = {}
    for name, (writes, data) in zip("AZFR", (a, z, failed, restored), strict=True):
        by_address = dict(writes)
        ctrl = by_address[replay.BASE+16]
        assert ctrl == (0x1107c if name == "F" else 0x11107c)
        coeff = tuple(by_address[replay.STATS+replay.SHIFT+4*i] for i in range(35))
        tables = tuple(data[lo-PORT:hi-PORT] for lo, hi in WINDOWS)
        result[name] = ctrl, coeff, tables
    assert all(p[1] == result["A"][1] for p in result.values())
    assert result["A"][2] == result["F"][2] == result["R"][2]
    assert result["A"][2][0] == result["Z"][2][0]
    assert result["A"][2][1] != result["Z"][2][1]
    return result


class Session(Series):
    def trace_ranges(self):
        # See j604_lec_lus_poll. In Unicorn 2.1.4 a read callback at the
        # second status alters the loop. Observe that load by PC instead.
        for a, n, hooks in super().trace_ranges():
            if a == PORT:
                yield a, SECOND-a, hooks
                yield SECOND, 4, uc.UC_HOOK_MEM_WRITE
                yield SECOND+4, a+n-SECOND-4, hooks
            else:
                yield a, n, hooks

    def __init__(self, raw):
        super().__init__(raw)
        m = self.cpu
        site = CODE+GAP+0x28aa
        m.hook_add(uc.UC_HOOK_CODE, self.second, begin=site, end=site)
        self.cache_updates = []
        self.ready_reads = set()
        for base, size in ((0x40710000, 8192), (0x50000000, 4096), (0x50004000, 4096),
                           (0x50020000, 4096), (0xe000e000, 4096)):
            m.mem_map(base, size, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        for p in POLLS:
            m.hook_add(uc.UC_HOOK_MEM_READ, self.ready, begin=p, end=p+3)
        m.hook_add(uc.UC_HOOK_MEM_WRITE, self.cached, begin=SAVED_BIT, end=SAVED_BIT)

    def second(self, *_):
        self.events.append((READ, SECOND, 4, None))

    def scheduler(self, enable):
        start = len(self.events)
        self.go(0x63ce)
        polls = [e for e in self.events[start:] if e[1] in (FIRST, SECOND, REQUEST)]
        expected = [(WRITE, REQUEST, 4, 0x10100), (READ, FIRST, 4, None),
                    (READ, SECOND, 4, None)]
        assert polls == expected*(2*enable), polls

    def ready(self, cpu, kind, addr, n, v, _):
        # Both status polls are in private RAM. Give each a ready input.
        self.ready_reads.add(addr)
        self.put(addr, get(cpu, addr, "I")[0] | (1 << 17))

    def cached(self, cpu, kind, addr, n, v, _):
        assert addr == SAVED_BIT and n == 1
        self.cache_updates.append(v)

    def transition(self, before, after, route, limit, split):
        m, w = self.cpu, self.put
        first, self.coeff, self.arrays = before
        self.initial = self.chosen = 0
        m.ctl_flush_tb()
        self.prepare(15, 1, split, geometry=(36, 56), tail=(0x450000,)*6)
        w(CMD, ENABLED | (2 << 11))
        w(MODE, 0)
        w(RAM+0xc40, 0xf000f0, 0, 0, 5)
        w(CTRL, first)
        self.ready_reads.clear()
        self.cache_updates.clear()
        previous = first >> 20 & 1
        self.scheduler(previous)
        assert get(m, MODE, "I") == (2,)
        assert self.cache_updates == [0, previous] and self.ready_reads == set(POLLS)
        self.cache_updates.clear()
        current, coeff, self.arrays = after
        assert self.coeff == coeff
        for requested in route:
            resume = route[0] == 1 and requested == 2
            if requested == 2:
                # Hold CTRL identical on entry to the final transition.
                w(CTRL, current)
                for (lo, hi), table in zip(WINDOWS, self.arrays, strict=True):
                    m.mem_write(lo, table)
                if resume:
                    m.mem_write(RAM+0x8413, bytes([1]))
            w(CMD, ENABLED | (requested << 11) | (int(resume) << 18))
            poll = (current >> 20 & 1) if route == (0, 2) else previous
            self.scheduler(poll if requested == 2 and len(route) > 1 else 0)
            assert get(m, MODE, "I") == (requested,)
        now = current >> 20 & 1
        stored = now if route[0] == 0 else previous
        assert self.cache_updates == ([0, now] if route[0] == 0 else [])
        assert get(m, SAVED_BIT, "B") == (stored,)
        assert get(m, CTRL, "I") == (current,) and get(m, COEFF, "35I") == coeff
        assert get(m, self.mapper+0x1d4, "I") == (1,)
        self.touches.clear()
        w(0x40298020, 4)
        w(0x4029804c, 0x1ff00 << 3)
        w(PORT+0x1650, limit << 4)
        w(PORT+0x165c, 0x2256)
        w(PORT+0x1668, 0x152)
        for k, values in enumerate(BANKS):
            w(DATA+STRIDE*k, *(v | 0xa5a00000 for v in values))
        return limit if stored else 1

    def groups(self, kind, indices):
        words = get(self.cpu, PORT+0x70, "2I")
        assert words == tuple(kind | (index << 4) for index in indices)
        return words

    def paired(self, split, cap, missing, first):
        m = self.cpu
        self.put(PORT+0x1bc, *SAVED)
        self.interrupt(144)
        self.interrupt(104)
        out = self.submit(15, 1, split, 1, 1, 2, MARKS, pending=self.pending)
        assert get(m, self.mapper+0x1d4, "I") == (cap,)
        indices = (min(cap, missing), min(cap, max(0, missing-1)))
        self.groups(2, (indices[0],)*2)
        stats = self.collect(15, first=first)
        self.groups(1, indices)
        assert get(m, self.state+0x148, "2H") == indices
        total, history = expected(self.coeff)
        self.read_rows(total, history if first else tuple((2*v) & 0xffffffff for v in history))
        return out, stats

    def unpaired(self, cap, number):
        # 104 alone, without 144. In this case the packet flag is 0x40.
        m = self.cpu
        phase = self.mapper+0x1e4
        self.interrupt(104)
        assert get(m, self.state-4, "I") == (0,)
        assert get(m, phase, "II") == (1, 1)
        self.events.clear()
        self.go(self.phase[1])
        self.groups(2, (min(cap, number), min(cap, number-1)))
        assert get(m, phase, "II") == (4, 1)
        m.mem_write(PACKETS, bytes(3)+MARKS)
        self.put(PORT+0x30, 1 << 12)
        self.interrupt(84)
        assert get(m, phase, "II") == (4, 4)
        self.go(self.phase[1])
        assert get(m, phase, "II") == (5, 4)
        self.put(SPI+0x130, 2, 2)
        self.interrupt(90)
        assert get(m, phase, "II") == (5, 6)
        self.go(self.phase[1])
        assert get(m, phase, "II") == (1, 6)
        assert m.mem_read(PACKETS, 4035) == bytes((60, 64, 128))+MARKS
        return tuple(self.events)

    def sequence(self, before, after, route, limit, split, gaps):
        cap = self.transition(before, after, route, limit, split)
        result = [self.paired(split, cap, 0, True)]
        for j in range(1, gaps+1):
            result.append(self.unpaired(cap, j))
        result.append(self.paired(split, cap, gaps, False))
        assert not self.touches
        for (lo, hi), buf in zip(WINDOWS, self.arrays, strict=True):
            assert self.cpu.mem_read(lo, hi-lo) == buf
        return result, (get(self.cpu, self.mapper+0x4c, "H")[0],
                        get(self.cpu, self.mapper+0x7c, "H")[0],
                        *get(self.cpu, self.state+0x148, "2H"))


def audit(raw, vendor, *, factory=Session):
    assert sha256(raw).hexdigest() == replay.REFERENCE
    assert sha384(vendor).hexdigest() == replay.VENDOR
    model = factory(raw)
    count = 0
    changed = Counter()
    for group in (0, 2):
        variants = selections(raw, vendor, group)
        for route, limit, split, gaps in product(ROUTES, (0, 1, 3), (20, 24), (0, 1, 2)):
            results = {(a, b): model.sequence(variants[a], variants[b], route, limit, split, gaps)
                       for a, b in CASES}
            assert results["A", "A"] == results["A", "Z"] == results["A", "R"]
            for a, b in (("A", "F"), ("F", "R")):
                if results[a, b][1] != results["A", "A"][1]:
                    changed[a+b, route] += 1
            count += len(CASES)
    assert count == 540
    assert changed == Counter({("AF", (0, 2)): 12, ("FR", (2,)): 12, ("FR", (1, 2)): 12})
    print("540 scheduler sequences, 1620 Mapper jobs, 1080 LTS jobs.")
    print("Bit 20 copy renewed on 0 -> 2, retained in 2 and across 2 -> 1 -> 2.")
    print("A -> F and F -> R differ from A -> A in final group indices 12 and 24 times out of 108.")
    print("A -> Z and A -> R match the A -> A jobs with fixed port inputs.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN_IM4P"))
    args = parser.parse_args()
    audit(*(replay.apple() if args.apple else (p.read_bytes() for p in args.files)))
