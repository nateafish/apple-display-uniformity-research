"""26B123 full configuration with computed LAS and history-derived LAC data.

No live interfaces, firmware patching, panel samples or real mapping. The
output-only arm is the existing fictional destination, not a Linux feature.
"""
import argparse
from collections import Counter
from hashlib import sha256, sha384
from pathlib import Path
from struct import unpack_from

from bcal_isolation import ALLOC, BANK, LENGTH, META, N, OBJ, OUTPUT, SIZE, STACK, STREAM, WORK
from bcal_isolation import get, put, run
from j604_lec_lac_feedback import GAIN, HIS, MAP, SCALE, buffers, compute
from j604_lec_las_luts import POWER, RECIP, TEMP, PRESET, expected
from j604_lec_las_queue import TEST_VALUE
from j604_linux_lus_check import REFERENCE, VENDOR, apple
from j604_linux_output_only import DATA, MASK, PAD, isolated
from j604_linux_output_reload import LUS, Reload, SHIFT, STATS, assume, readback
from j604_lus_replay import fixture

LS = META+0x3000
BASE, BIAS = BANK+SHIFT, OUTPUT+SHIFT
ATTACHED = (0x191, 0xabcdef00, 128, 4608)
LUS_AUX = {0x153c, 0x1540, 0x1544, 0x1648, *range(0x1554, 0x157c, 4),
           *range(0x15cc, 0x15f0, 4)}
LAS_WORDS = set(range(TEMP, POWER+129*4, 4))


def configure(t, history):
    m, r = t.m, t.r
    # Reload first installed a board batch and an isolated 47. Attach the
    # optional processor and repeat the ORIGINAL successful 55/54 batch
    # with its original keys, leaving the other parser's list intact.
    put(m, OBJ+0xa8, "Q", LS)
    run(m, 0x2cc47c, 0x2cc500, x19=OBJ, x0=5, sp=STACK)
    assert get(m, LS+0x358, "B") == get(m, LS+0x5e0, "B") == (3,)
    t.recalcs = []
    r.at(0x2ad650, lambda m, p, n, _: t.recalcs.append(get(m, LS+0x34, "II")))
    m.ctl_flush_tb()
    assert [k for k, *_ in t.p.requests] == [48, 70, 55, 55]+[54]*260
    assert all(r.accept(*req) for req in t.p.requests[2:])
    assert t.recalcs == [(10 << 16, 50 << 16)]
    assert get(m, LS+0x3c, "fffI") == PRESET
    r.filled(True)
    # For every arm use the same ordinary history calculation before
    # configuring the arithmetic tables. No test gain-map submission.
    buffers(m, LS, N)
    put(m, HIS, f"{N}Q", *history)
    t.gains = compute(m, LS, 0x4490, history)
    assert get(m, MAP, f"{N}H") == t.gains
    put(m, OBJ+0xa0, "B", 0x30)
    # Allocator result, opaque stream and equal external rate queries.
    run(m, 0x2c3a1c, 0x2c3a54, x0=OBJ)
    run(m, 0x2c3a64, 0x2c3a6c)
    run(m, 0x2c3aa0, 0x2c3b38, x0=0, sp=STACK)
    put(m, OBJ+0x2be58, "Q", TEST_VALUE)
    for pc, value in ((0x2c3c18, STREAM), (0x2c2858, ALLOC),
                      (0x2c2864, 10000000), (0x2c2894, 10000000)):
        assume(r, pc, value)
    assert get(m, OBJ+0x2be68, "IIB") == (4608, 128, 1)
    m.ctl_flush_tb()
    t.recalcs.clear()


def full(t, *, zero=False, complete=True):
    m, port = t.m, t.port
    # Match the initial port contents, including read-modify-write words.
    port.buffer[:] = bytes([0xa5])*LENGTH
    m.mem_write(LUS+SHIFT, bytes([0x5a])*800)
    port.zero = zero
    for a in (t.calls, t.outputs, port.trace, port.reads, t.source_writes):
        a.clear()
    t.r.call(0x2c3d40, OBJ, STREAM)
    assert t.calls == [0x2c3d84, 0x2c4910, 0x2c5550]
    assert len(t.outputs) == (36472 if complete else 36249)
    assert port.reads == [(k, 4) for k in (0x1654, 0x1548, 0x1548, 0x10)]
    assert get(m, OBJ+0x2be78, "B") == (1,)
    assert get(m, LS+0x5e0, "B") == (7,)
    assert not t.recalcs
    words = dict(t.outputs)
    assert [v for a, v in t.outputs if a == BASE+16] == [0x1107c | (complete << 20)]*2
    assert tuple(words[BASE+0x960+4*i] for i in range(4)) == ATTACHED
    assert (words[BASE+0x2c4], words[BASE+0x4c8]) == (20646, 0x20104)
    assert [words[BIAS+GAIN+4*i] for i in range(N//2)] == [
        a | b << 16 for a, b in zip(t.gains[::2], t.gains[1::2])]
    a, k, b = expected(10, 50, PRESET)
    assert [words[BIAS+p] for p in sorted(LAS_WORDS)] == [*a, k, *b]
    assert words[BIAS+RECIP] == k and BIAS+SCALE in words
    assert all(words[BASE+p] == 0 for p in PAD)
    assert all(not words[BASE+p] & ~MASK for p in DATA)
    assert all(unpack_from("<I", port.buffer, p)[0] == (0 if zero else words[BASE+p])
               for p in DATA)
    assert m.mem_read(LUS+SHIFT, 800) == (t.pages[0] if complete else bytes([0x5a])*800)
    readback(t.r, t.vendor, t.p.requests, full=complete)
    n = len(t.outputs)
    t.stat_reads.clear()
    run(m, 0x2c86ac, 0x2c8c84, x20=OBJ, x24=OBJ+0x2be70, x0=STREAM, sp=STACK)
    assert sorted(a for a, _ in t.outputs[n:]) == list(range(STATS+SHIFT, STATS+SHIFT+140, 4))
    assert sorted(t.stat_reads) == [(12*i+j, 2) for i in range(N) for j in (4, 6, 8, 10)]
    assert not t.source_writes and m.mem_read(WORK, SIZE) == t.samples
    assert get(m, MAP, f"{N}H") == t.gains
    return tuple(t.outputs), bytes(port.buffer)


def trial(d, vendor, group, history):
    original, cleared = fixture()
    t = Reload(d, vendor, original, group, 1)
    configure(t, history)
    a = full(t)
    z = full(t, zero=True)
    assert a[0] == z[0]
    expected_bank = bytearray(a[1])
    for off in DATA:
        expected_bank[off:off+4] = bytes(4)
    assert expected_bank == z[1] and z[1] != a[1]
    assert full(t) == a
    # Isolate receiver 47 with complete data in RAM. No host service.
    for mini in (original, cleared, original):
        req = isolated(d, mini)
        assert t.r.accept(*req)
        t.samples = req[3]
        b = full(t)
        if mini == original:
            assert b == a
        else:
            assert b[1] == z[1]
            assert all(p == q for (p, _), (q, _) in zip(b[0], a[0], strict=True))
            changes = [p for (p, v), (_, w) in zip(b[0], a[0])
                       if v != w and p-BASE not in DATA]
            assert changes == [STATS+SHIFT, STATS+SHIFT+4]
    # Retain the board list and re-parse the original A.
    requests = list(t.p.requests)
    t.p.requests.clear()
    assert t.p.parse(original) == 1
    assert [k for k, *_ in t.p.requests] == [47, 55, 55]+[54]*260
    assert len(t.p.failures) == 260 and t.r.reject == Counter({1: 80, 2: 180})
    t.p.requests[:] = requests  # restore only the in-test lookup keys for readback
    lost = full(t, complete=False)
    skipped = {LUS+SHIFT+i for i in range(0, 800, 4)} | {BASE+p for p in LUS_AUX}
    assert len(skipped) == 223
    assert set(dict(a[0]))-set(dict(lost[0])) == skipped
    assert tuple((p, v ^ ((1 << 20) if p == BASE+16 else 0))
                 for p, v in a[0] if p not in skipped) == lost[0]
    assert all(t.r.accept(*req) for req in requests[2:])
    assert full(t) == a
    print("Group", group, "8 configurations. 195 LAS words, 1,008 LAC words and shared scale checked.")
    return a[0]


def audit(raw, vendor):
    assert sha256(raw).hexdigest() == REFERENCE and sha384(vendor).hexdigest() == VENDOR
    history = tuple((i*73 % N) << 37 for i in range(N))
    for group in (0, 2):
        a, b = (trial(raw[4096:], vendor, group, h) for h in (history, history[::-1]))
        assert all(p == q for (p, _), (q, _) in zip(a, b, strict=True))
        assert {p for (p, v), (_, w) in zip(a, b) if v != w} == set(range(
            BIAS+GAIN, BIAS+GAIN+N*2, 4))
    print("32 full passes. Re-indexing skipped 223 writes despite identical LAS and LAC.")
    print("Zeroing the source changed 2/35 statistics. Hypothetical output-only left 35/35.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true", help="public Apple inputs in memory")
    source.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN_IM4P"))
    args = p.parse_args()
    audit(*(apple() if args.apple else (p.read_bytes() for p in args.files)))
