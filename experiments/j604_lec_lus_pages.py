"""Private 26B123 LUS descriptor handoff. All service replies are synthetic.

No display or real service, panel data, device mappings or command submission.
"""
import argparse
from collections import Counter
from hashlib import sha256, sha384
from pathlib import Path
from struct import unpack_from

from j604_linux_output_reload import (
    OBJ, OUTPUT, PC, REFERENCE, SHIFT, STREAM, VENDOR, X, Reload,
    apple, fixture, get,
)

HEADER = 0x829a4
START = OUTPUT + SHIFT + HEADER
TOKEN = OBJ + 0x32000
DESC = 0x40400
N = 13
LIMITS = 0x4ec
OFFSETS = tuple((i // 2, i % 2) if i < 8 else (i - 4, 0) for i in range(N))


def labels(epoch):
    # Distinct high AND low halves for each page. They are numeric labels only.
    return tuple(((0x110 + 0x20*epoch + i) << 32) | (0x400000 + epoch*0x10000 + 0x400*i)
                 for i in range(N))


def caps(rows, group):
    """Decode reference lengths without using the output of the firmware."""
    payloads = {key: body for block, key, body, _ in rows if block == 54 and key[-1] == group}
    assert len(payloads) == 130
    limits = []
    for i, k in OFFSETS:
        col = []
        for j in range(10):
            body = payloads[i, j, k, group]
            n, = unpack_from("<I", body, 4)
            assert 0 < n <= 20
            col.append(next((z for z in range(n) if body[9+3*z] == 0x80), n-1))
        limits.append([max(col[j:]) for j in range(10)])
    return tuple(v for line in zip(*limits, strict=True) for v in line)


class Pages:
    def __init__(self, raw, vendor, group, *, zero=False):
        self.mini = fixture()[0]
        self.t = t = Reload(raw[4096:], vendor, self.mini, group, 1)
        self.group = group
        self.zero = zero
        self.first = list(t.p.requests)
        self.ref = caps(self.first, group)
        self.m = m = t.m
        m.mem_map(START & ~4095, 4096, 3)
        self.epoch = self.frees = 0
        self.built = []
        self.fetches = []

        def create(cpu, pc, *_):
            i = len(self.built) % N
            if not i:
                self.epoch += 1
            page = bytes(cpu.mem_read(cpu.reg_read(X+21), 800))
            assert page == t.pages[i]
            self.built.append(page)
            # Model the 13 separate page services at the external handoff.
            cpu.reg_write(X, TOKEN+32*i)
            cpu.reg_write(PC, 0x2c5834)

        def reply(cpu, pc, *_):
            i, rem = divmod(cpu.reg_read(X+21 if pc in (0x2c5a2c, 0x2c5a8c) else X)-TOKEN, 32)
            assert not rem and 0 <= i < N and self.epoch
            if pc == 0x2c6118:
                assert i == self.frees % N
                self.frees += 1
                cpu.reg_write(PC, 0x2c6134)
            else:
                self.fetches.append(i)
                if pc == 0x2c59bc:
                    assert not i
                    value, resume = DESC, 0x2c59d8
                else:
                    value = labels(self.epoch)[i]
                    resume = {0x2c5a2c: 0x2c5a4c, 0x2c5a8c: 0x2c5aac}[pc]
                cpu.reg_write(X, value)
                cpu.reg_write(PC, resume)

        t.r.at(0x2c57d0, create)
        for p in (0x2c59bc, 0x2c5a2c, 0x2c5a8c, 0x2c6118):
            t.r.at(p, reply)

    def send(self):
        t = self.t
        t.outputs.clear()
        self.fetches.clear()
        t.r.call(0x2c5550, OBJ, STREAM, 0)
        return tuple((a-START, v) for a, v in t.outputs)

    def fail(self):
        t = self.t
        t.p.requests.clear()
        assert t.p.parse(self.mini) == 1
        assert [b for b, *_ in t.p.requests] == [47, 55, 55]+[54]*260
        assert len(t.p.failures) == 260 and t.r.reject == Counter({1: 80, 2: 180})
        t.p.requests[:] = self.first
        # The deliberate reparse wrote the original source. Track subsequent writes separately.
        t.source_writes.clear()

    def restore(self):
        assert all(self.t.r.accept(*req) for req in self.first[2:])

    def state(self):
        m = self.m
        return (get(m, OBJ+0x20, "I")[0] >> 2 & 1,
                get(m, OBJ+0x348+72*self.group+0x46, "B")[0],
                get(m, OBJ+0x4e8, "B")[0], self.epoch, self.frees)

    def expected(self):
        writes = [(0, 0xa49)]
        if self.epoch:
            writes.append((4, DESC))
            for i, label in enumerate(labels(self.epoch)):
                writes += [(8+4*i, label & 0xffffffff), (60+4*i, label >> 32)]
            writes += [(112+4*i, v) for i, v in enumerate(self.ref)]
        return tuple(writes)

    def checked(self):
        result = self.send()
        assert result == self.expected()
        fetches = [0]+[i for i in range(N) for _ in range(2)]
        assert self.fetches == (fetches if self.epoch else [])
        assert len(self.built) == self.epoch*N
        if self.epoch:
            assert get(self.m, OBJ+LIMITS, "130I") == self.ref
            assert self.built == self.t.pages*self.epoch
        assert get(self.m, START, f"{len(result)}I") == tuple(v for _, v in sorted(result))
        return result

    def full(self, good=True):
        port, writes, *_ = self.t.event("full", self.zero, complete=good)
        ctrl = dict(writes)[OUTPUT+SHIFT+0x6b4010]
        assert bool(ctrl & 0x100000) == good
        assert int.from_bytes(port[16:20], "little") == ctrl
        return ctrl

    def sequence(self, warm):
        assert self.state() == (1, 1, 0, 0, 0)
        before = self.full()
        if warm:
            built = self.checked()
            assert self.state() == (0, 1, 1, 1, 0)
            assert self.checked() == built
        self.fail()
        assert self.state() == (int(not warm), 0, int(warm), int(warm), 0)
        lost = self.full(False)
        assert before ^ lost == 1 << 20
        failed = self.checked()
        assert self.state() == (0, 0, int(warm), int(warm), 0)
        assert failed == (built if warm else ((0, 0xa49),))
        assert self.checked() == failed
        self.restore()
        assert self.state() == (1, 1, int(warm), int(warm), 0)
        assert self.full() == before
        restored = self.checked()
        assert self.state() == (0, 1, 1, 1+int(warm), N*int(warm))
        if warm:
            assert [p for (p, v), (_, w) in zip(restored, built, strict=True) if v != w] == [
                p for i in range(13) for p in (8+4*i, 60+4*i)]
        assert self.checked() == restored
        return failed, restored


def audit(raw, vendor):
    assert sha256(raw).hexdigest() == REFERENCE and sha384(vendor).hexdigest() == VENDOR
    for group in (0, 2):
        for warm in (False, True):
            a, z = [Pages(raw, vendor, group, zero=v).sequence(warm) for v in (False, True)]
            assert a == z
            print("group", group, "warm", warm, "A and Z match. Failed and restored word counts:",
                  *(len(trace) for trace in a))
    print("24 full configurations, 40 descriptor calls. Service labels and allocation are simulated.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN_IM4P"))
    args = parser.parse_args()
    audit(*(apple() if args.apple else (p.read_bytes() for p in args.files)))
