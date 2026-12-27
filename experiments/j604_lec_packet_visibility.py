"""Test which changes to supplied Mapper bytes reach BLM software observations.

Uses two actual J604 CPU programs and synthetic BCAL. No panel access,
SPI transfer, DMAs, LEC output prediction or writes outside the emulator.
"""
import argparse
from hashlib import sha256, sha384
from itertools import product
from pathlib import Path
from struct import iter_unpack, pack

from bcal_isolation import get
from j604_lec_done_rows import (COEFF, HISTORY, LEVELS, WINDOWS, WORDS, columns,
                                contribution, inputs)
from j604_lec_m3_control import REFERENCE, STAGED, VERSIONS, apple, dcp_file
from j604_lec_packet_lanes import (BLM, CTRL, DATA, LEC, LTS, N, PACKETS, PORT,
                                   RAM, READ, WRITE, Lane, programs, uc)

# Independent byte tags, not purported LED encodings.
PAYLOAD = bytes((29*i+17) & 255 for i in range(2*N))


class Witness(Lane):
    def __init__(self, raw):
        b, = [b for _, _, sp, _, _, b in programs("J604", LEC, raw) if sp == BLM]
        super().__init__(raw, b)
        m = self.cpu
        m.mem_map(PORT+0x4000, 0x1d000, uc.UC_PROT_READ)
        self.touch = []
        for lo, hi in WINDOWS:
            m.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, self.table_access,
                       begin=lo, end=hi-1)
        m.ctl_flush_tb()

    def table_access(self, m, kind, addr, n, value, _):
        self.touch.append((kind, addr, n))

    def go(self, offset, stop=None, **kw):
        # The base fixture resets its RAM before this first call.
        if offset == self.cache:
            self.put(COEFF, *self.coeff)
            for (lo, hi), buf in zip(WINDOWS, self.arrays, strict=True):
                assert hi-lo == len(buf)
                self.cpu.mem_write(lo, buf)
        super().go(offset, stop, **kw)

    def statistics(self, labels):
        # Independent LTS completed state, 36 actual row calls. The incoming
        # LTS words are not derived from the transmitted byte markers.
        m, s = self.cpu, self.state
        assert get(m, s+0x1d, "BB") == (1, 1)
        assert get(m, s+0x30, "B") == (1,)
        self.put(s-4, 2)
        self.put(s+0x34, self.mapper)
        self.put(s+0x14, 4)
        self.put(s+0x58, 1331 << 16 | 1331)
        self.put(DATA, *LEVELS)
        m.mem_write(LTS, pack(f">{N}H", *labels))
        self.history.clear()
        self.events.clear()
        for i in range(36):
            self.go(self.row)
            assert get(m, s+8, "I") == (i+1,)
        assert get(m, s-4, "I") == (0,)
        assert self.events[::2] == [(READ, DATA+4*i, 4, None) for i in range(N)]
        assert self.events[1::2] == [(READ, LTS+4*(i//2), 4, None) for i in range(N)]
        terms = [contribution(v, 1331, self.coeff) for v in labels]
        sums = get(m, s+0x28, "Q")[0], get(m, s+0x168, "Q")[0]
        history = get(m, HISTORY, f"{N}I")
        assert sums == (sum(LEVELS), sum(t for t, _ in terms))
        assert history == tuple(4*v & 0xffffffff for _, v in terms)
        assert self.history == [(HISTORY+4*i, 4, v) for i, v in enumerate(history)]
        return sums, history

    def capture(self, arrays, coeff, bits, split, single, payload=PAYLOAD, labels=WORDS):
        self.arrays, self.coeff = arrays, coeff
        self.touch.clear()
        self.prepare(bits, single, split)
        fragments = [payload] if single else [payload[:112*split], payload[112*split:]]
        traces = tuple(self.submit(bits, single, split, 1-i, 1, 2, frag)
                       for i, frag in enumerate(fragments))
        sums, history = self.statistics(labels)
        assert not self.touch
        m = self.cpu
        assert get(m, CTRL, "I")[0] & 0x3c == bits << 2
        assert get(m, COEFF, "35I") == coeff
        for (lo, hi), buf in zip(WINDOWS, arrays, strict=True):
            assert m.mem_read(lo, hi-lo) == buf
        for i, frag in enumerate(fragments):
            target = PACKETS+(4096 if not single and not i else 0)
            assert m.mem_read(target+3, len(frag)) == frag
        return traces, sums, history, bytes(m.mem_read(RAM, 0x12000))


def delta(ref, trial, changes):
    assert ref[1:] == trial[1:]  # both sums, per-zone history, entire 72 KiB of BLM RAM
    found = []
    for old, new in zip(ref[0], trial[0], strict=True):
        for x, y in zip(old, new, strict=True):
            if x != y:
                assert x[:3] == y[:3] and x[0] == WRITE and x[2] == 4
                found.append((x[1], x[3] ^ y[3]))
    assert found == [(address, 0xff000000) for address in changes]


def vary_packet(o, arrays, coeff, split, single, exhaustive):
    source = PAYLOAD
    first = {0: PACKETS} if single else {0: PACKETS+4096, split*112: PACKETS}

    def run(data, words=WORDS):
        return o.capture(arrays, coeff, 15, split, single, bytes(data), words)

    ref = run(source)
    # Change every non-leading byte together. This changes every 2-byte pair.
    shifted = bytes(v if i in first else v ^ 255 for i, v in enumerate(source))
    assert sum(x != y for x, y in zip(shifted, source)) == 2*N-len(first)
    assert run(shifted) == ref
    delta(ref, run(bytes(b ^ 255 for b in source)), list(first.values()))
    if exhaustive:
        for i in range(len(source)):
            work = bytearray(source)
            work[i] ^= 255
            delta(ref, run(work), [first[i]] if i in first else [])
    # LTS can itself give identical outputs for distinct synthetic inputs.
    altered = tuple(x if x & 0x8000 else x ^ 0x4000 for x in WORDS)
    assert sum(x != y for x, y in zip(WORDS, altered)) == 1010
    assert run(source, altered) == ref
    reverse = run(source, WORDS[::-1])
    assert reverse[:2] == ref[:2] and ref[2] != reverse[2] == ref[2][::-1]
    assert run(source) == ref
    return ref


def audit(raw, vendor=None, exhaustive=False):
    key = sha256(raw).hexdigest()
    assert key in VERSIONS
    if key == REFERENCE:
        assert vendor is not None and sha384(vendor).hexdigest() == columns.VENDOR
    else:
        assert key == STAGED and vendor is None
    a, b, coeff, recalculated = inputs(raw, vendor, columns.fixture()[0])
    # Both arrays were packed separately, verify every 13-bit field and padding.
    assert a[0] == b[0] and len(a[0]) == N*40
    for x, y in zip(iter_unpack("<6H", a[1]), iter_unpack("<6H", b[1]), strict=True):
        assert all(v & 8191 for v in x[:4])
        assert y == tuple(v & ~8191 for v in x[:4])+x[4:]
    assert len(a[1]) == len(b[1]) == N*12
    o = Witness(raw)
    # Positive control for tracing both window boundaries. These isolated
    # reads are not included in the Mapper or statistics runs.
    for lo, hi in WINDOWS:
        for addr in (lo, hi-4):
            o.touch.clear()
            o.go(0xA0C, 0xA0E, r5=addr)
            assert o.touch == [(READ, addr, 4)]
    for split, single in product((20, 24), range(2)):
        ref = vary_packet(o, a, coeff, split, single, exhaustive)
        for arrays, bits in product((a, b), range(16)):
            t = o.capture(arrays, coeff, bits, split, single)
            assert ref[:3] == t[:3]
            ram = bytearray(ref[3])
            ram[0x687c] ^= (15 ^ bits) << 2  # saved copy of the control word
            assert t[3] == ram
        changed = o.capture(b, recalculated, 15, split, single)
        assert changed[0] == ref[0] and changed[1][0] == ref[1][0]
        assert changed[1][1] != ref[1][1] and changed[2] != ref[2]
        print(VERSIONS[key][0], split, "rows before split,", 2-single, "packet(s):",
              2-single, "payload bytes in CPU header writes,",
              2*N if exhaustive else 0, "single-byte contrasts.")
    print("128 table/control pairs verified, LTS and transmitted inputs supplied independently.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("use assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--apple", action="store_true", help="public 26B123 DCP and board data")
    group.add_argument("--file", type=Path, help="decoded 26D5036l")
    group.add_argument("--files", nargs=2, type=Path, metavar=("DCP_26B123", "J604_DVEN"))
    parser.add_argument("--exhaustive", action="store_true", help="also change every byte separately")
    args = parser.parse_args()
    if args.staged or args.file:
        image = args.file.read_bytes() if args.file else dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
        audit(image, exhaustive=args.exhaustive)
    else:
        pair = apple() if args.apple else tuple(p.read_bytes() for p in args.files)
        audit(*pair, exhaustive=args.exhaustive)
