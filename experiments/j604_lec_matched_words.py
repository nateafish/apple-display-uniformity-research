"""What if outbound and LTS words were exactly equal?

Feed synthetic big-endian words to two separate buffers. Reconstruct each
contribution from the original CPU's partial sums. No code here models the
LEC, assumes a panel encoding, or reads/writes hardware.
"""
import argparse
from hashlib import sha256, sha384
from itertools import accumulate, product
from pathlib import Path
from struct import pack, pack_into

import j604_lec_packet_visibility as vis
from j604_lec_shared_parameter import DEFAULTS
from j604_lec_staged import OBJ, get, receiver

N = vis.N
SCALE = DEFAULTS[2]
TOP = 1 << 15
CODES = (1, 1024, 4095)
# Distinct terms, distinct history increments, greedy non-overlapping pairs.
HIGH = {
    "26B123": [(48, 9, 16380), (32768, 7936, 15826), (32768, 31734, 1030)],
    "26D5036l": [(48, 9, 16380), (32768, 7936, 15810), (32768, 31733, 1032)],
}


def fixture(code):
    # Keep the original six-column layout and 20646. Enter the four
    # default group parameters through the parser, including the rounded
    # group scale. S3 is uniform, all four current knots are synthetic.
    _, low, scale, high, q = DEFAULTS
    m = bytearray(vis.columns.fixture()[0])
    pack_into("<3s3sH", m, 26, high.to_bytes(3, "little"), low.to_bytes(3, "little"), q)
    pack_into("<4H", m, 241, 2048, 4096, 6144, 8192)
    for i in range(N):
        pack_into("<h", m, vis.columns.SAMPLES+12*i+4, code)
    assert round(low*q/high) == scale == 1331
    return bytes(m)


def checked_inputs(raw, vendor, code):
    mini = fixture(code)
    # Check the receiver fields without editing an emulated object.
    obj = (vis.columns.Reload(raw[4096:], vendor, mini, 0, 1)
           if vendor else receiver(raw[4096:], mini)[0])
    _, low, scale, high, q = DEFAULTS
    assert get(obj.m, OBJ+0xc8, "IIHH") == (high, low, q, scale)
    assert get(obj.m, OBJ+0x1a0, "4H") == (2048, 4096, 6144, 8192)
    a, b, old, new = vis.inputs(raw, vendor, mini)
    assert old[:2] != new[:2] == (0, 0) and old[2:] == new[2:]
    assert a[0] == b[0] and b[1] == bytes(12*N)
    assert a[1] == pack("<6H", code, 8190, 3, 8188, 0, 0)*N
    return a, b, old, new


def both(o, arrays, coeff, words, mask=15, split=20, single=0):
    payload = pack(f">{N}H", *words)
    return o.capture(arrays, coeff, mask, split, single, payload=payload, labels=words)


def sweep(o, arrays, coeff):
    # Capture both halves of the running sum after *each* zone.
    log = []
    base = o.state+0x168

    def record(cpu, kind, addr, n, val, _):
        assert n == 4 and addr == base+4*(len(log) % 2)
        log.append(val & 0xffffffff)

    hook = o.cpu.hook_add(vis.uc.UC_HOOK_MEM_WRITE, record, begin=base, end=base+7)
    o.cpu.ctl_flush_tb()
    terms, history = [], []
    try:
        for start in range(0, 65536, N):
            log.clear()
            words = tuple((start+i) & 65535 for i in range(N))
            _, sums, hist, _ = both(o, arrays, coeff, words)
            assert len(log) == 2*N
            running = [lo+(hi << 32) for lo, hi in zip(log[::2], log[1::2], strict=True)]
            assert running[-1] == sums[1]
            assert running == list(accumulate(vis.contribution(v, SCALE, coeff)[0] for v in words))
            terms.extend(b-a for a, b in zip([0]+running[:-1], running, strict=True))
            history.extend(hist)
    finally:
        o.cpu.hook_del(hook)
        o.cpu.ctl_flush_tb()
    assert len(terms) == len(history) == 33*N
    for output in (terms, history):
        assert output[:16384] == output[16384:TOP]
        assert len(set(output[:16384])) == 16384
        assert output[65536:] == output[:33*N-65536]
    return terms[:65536], history[:65536]


def exchange(values):
    return tuple(values[i ^ 1] for i in range(N))


def cases(o, a, b, c, d, high_words):
    # Each pair has the same high byte. This also holds across both splits.
    low_words = tuple(range(N))
    for v in (low_words, high_words):
        assert len(set(v)) == N and all((x ^ y) < 256 for x, y in zip(v, exchange(v), strict=True))
    for split, single in product((20, 24), range(2)):
        for words in (low_words, high_words):
            ref = both(o, a, c, words, 15, split, single)
            alt = both(o, a, c, exchange(words), 15, split, single)
            assert ref[:2] == alt[:2]
            if words == high_words:
                assert ref == alt
            else:
                assert alt[2] == exchange(ref[2])
                assert all(u != v for u, v in zip(alt[2], ref[2], strict=True))
            # Control: real writes into different *emulated* table windows
            # and a saved nibble. Compare the whole final BLM RAM block.
            for mask in range(16):
                t = both(o, b, c, exchange(words), mask, split, single)
                assert t[:3] == alt[:3]
                expected = bytearray(alt[3])
                expected[0x687c] ^= (15 ^ mask) << 2
                assert t[3] == expected
            changed = both(o, b, d, exchange(words), 15, split, single)
            assert changed[0] == alt[0] and changed[1][0] == alt[1][0]
            if words == high_words:
                assert changed[1][1] == 0 < alt[1][1]
                assert changed[2] == (0,)*N != alt[2]
            else:
                assert changed[1:3] == alt[1:3]


def audit(raw, vendor=None):
    key = sha256(raw).hexdigest()
    if key == vis.REFERENCE:
        assert vendor is not None and sha384(vendor).hexdigest() == vis.columns.VENDOR
    else:
        assert key == vis.STAGED and vendor is None
    name = vis.VERSIONS[key][0]
    o = vis.Witness(raw)
    for code, expected in zip(CODES, HIGH[name], strict=True):
        a, b, c, d = checked_inputs(raw, vendor, code)
        t, h = sweep(o, a, c)
        u, g = sweep(o, b, d)
        assert u[:TOP] == t[:TOP] and g[:TOP] == h[:TOP]
        assert set(u[TOP:]) == set(g[TOP:]) == {0}
        pairs = []
        for i in range(TOP, 65535):
            if i & 255 == 255 or h[i] != h[i+1] or (pairs and i == pairs[-1][1]):
                continue
            pairs.append((i, i+1))
        result = len(set(t[TOP:])), len(set(h[TOP:])), len(pairs)
        assert result == expected and len(pairs) >= N//2
        chosen = [pairs[i*len(pairs)//(N//2)] for i in range(N//2)]
        words = tuple(v for pair in chosen for v in pair)
        if code != 1:
            assert all(t[x] != t[y] for x, y in zip(words, exchange(words), strict=True))
        cases(o, a, b, c, d, words)
        print(name, "synthetic S3", code, "high-branch terms, histories, pairs", result)
    print("6 sweeps of 65536 codes and 456 exchange/control frames. Matched inputs are a hypothesis.")


def main():
    if not __debug__:
        raise ValueError("use assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--apple", action="store_true", help="public 26B123 DCP and board data")
    group.add_argument("--file", type=Path, help="decoded 26D5036l")
    group.add_argument("--files", nargs=2, type=Path, metavar=("DCP_26B123", "J604_DVEN"))
    args = parser.parse_args()
    if args.file or args.staged:
        raw = args.file.read_bytes() if args.file else vis.dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
        audit(raw)
    else:
        pair = vis.apple() if args.apple else tuple(p.read_bytes() for p in args.files)
        audit(*pair)


if __name__ == "__main__":
    main()
