"""Compare all-zero and nonzero offsets at many synthetic current references.

Entirely offline. Compare full packing and LUS readback at selected points
with a separate statistics-only pass covering every integer reference.
"""

from struct import pack_into

import j604_macos_lus_statistics as stat
from j604_lec_columns import SAMPLES
from j604_lec_fractional_knots import AXIS, DONE, fixture
from j604_lec_reference_sweep import measured

read, dual = stat.read, stat.dual
CHECKS = (511, 512, 513, 701, 768, 1024, 1280, 1373, 1536, 1792, 2047, 2048, 2049)
NEG, ZERO = (4096,)*4, (0,)*4


def make(point):
    # For a reference r inside the four nodes, alternate 0 and 2r after
    # clipping. The all-clear table contributes r from every zone.
    pair = bytearray(fixture(point, 0, AXIS))
    for j in range(0, dual.N, 2):
        pack_into('<4H', pair, SAMPLES + 4 + 12*j, *NEG)
    return bytes(pair), dual.subset(pair, 15)


def interval(old, d, board, reference):
    base = tuple(map(bytearray, make(512)))
    initial = dual.isolated(old, bytes(base[0]))
    states = [dual.new_display(code, shift, g, board, reference, initial)
              for code, shift in ((old, 0), (d, dual.sources.D)) for g in (0, 2)]
    checked = {}
    # Periodically recreate both parsers to bound the local scratch arrays.
    for point in range(511, 2050):
        if (point - 511) % 16 == 0:
            parsers = dual.Parser(old), dual.Parser(old)
        samples = []
        for parser, mini in zip(parsers, base, strict=True):
            pack_into('<12H', mini, 94, *([point]*12))
            assert parser.parse(bytes(mini)) == 1 and len(parser.requests) == 1
            sample = parser.requests.pop()
            assert sample[0] == 47 and sample[3] == mini[SAMPLES:SAMPLES+dual.SIZE]
            samples.append(sample)
        assert samples[0][:3] == samples[1][:3]
        results = []
        for state in states:
            words = []
            for sample in samples:
                state.set_block(sample)
                words.append(stat.coefficients(state.prepare()))
            results.append(tuple(words))
        assert len(set(results)) == 1
        a, b = results[0]
        assert (a == b) == (512 <= point <= 2048)
        if point in CHECKS:
            checked[point] = (a, b)
        if point % 512 == 0:
            print(f"Statistical comparison through {point}.", flush=True)
    assert tuple(checked) == CHECKS
    print("PASS. 1537 identical points, two different outside controls, both builds and groups.")
    return checked


def variations(old, point):
    pair, clear = make(point)
    reverse = bytearray(pair)
    for i in range(0, dual.N, 2):
        # Swap only the four tested columns. Keep S1/S2 in place.
        pack_into('<4H', reverse, SAMPLES + 4 + 12*i, *AXIS)
        pack_into('<4H', reverse, SAMPLES + 4 + 12*(i+1), *NEG)
    single = bytearray(pair)
    pack_into('<4H', single, SAMPLES + 4, *ZERO)
    samples = [dual.isolated(old, bytes(mini)) for mini in (pair, clear, reverse, single)]
    assert all(s[:3] == samples[0][:3] for s in samples)
    return samples


def zones(stores):
    words = [w for addr, w in stores if dual.OFFSET <= addr < dual.OFFSET + dual.SIZE]
    assert len(words) == 3*dual.N and not any(words[2::3])
    return [(a & 65535, a >> 16, b & 65535, b >> 16)
            for a, b in zip(words[::3], words[1::3], strict=True)]


def full(state, point, samples, reference, host, expected):
    clamped = []
    state.at(DONE + state.d, lambda m, *_: clamped.append(measured(m, 5)))
    state.m.ctl_flush_tb()
    upper = min(4096, point + max(512, min(point, 2048)))
    pair = [NEG, AXIS]*(dual.N//2)
    values = [0, upper]*(dual.N//2)
    patterns = (pair, [ZERO]*dual.N, pair[::-1], [ZERO]+pair[1:])
    predictions = (values, [point]*dual.N, values[::-1], [point]+values[1:])
    answers = []
    for i, sample in enumerate(samples):
        clamped.clear()
        off, writes, stats = state.cycle(reference, sample[3], update=sample, fill=0x55+i)
        assert clamped == predictions[i]
        actual = zones(writes)
        assert actual == patterns[i]
        assert sum(x != 0 for row in actual for x in row) == (8064, 0, 8064, 8060)[i]
        if i == 0:
            common = off, stat.fixed_outputs(writes)
        assert common == (off, stat.fixed_outputs(writes))
        answers.append(stat.coefficients(stats))
        if host is not None:
            assert read.sweep(state, host, expected, bool(i & 1)) == 0
    pair_stats, clear_stats, reversed_stats, single_stats = answers
    assert pair_stats == reversed_stats
    assert (pair_stats == clear_stats) == (512 <= point <= 2048)
    assert [i for i in range(35) if pair_stats[i] != single_stats[i]] == [0, 1]
    return tuple(answers)


def packed(v, k, d, old, board, reference, expected):
    host = read.Host(v, k)
    checks = {}
    for point in CHECKS:
        samples = variations(old, point)
        results = []
        for code, shift, reader in ((old, 0, None), (d, dual.sources.D, host)):
            for group in (0, 2):
                state = dual.new_display(code, shift, group, board, reference, samples[0])
                results.append(full(state, point, samples, reference, reader, expected))
        assert len(set(results)) == 1
        checks[point] = results[0][:2]
    print("PASS. 208 full cycles, 104 additional macOS LUS sweeps, single-zone controls.")
    return checks


def audit(v, k, d, primary, vendor, newer):
    old, board, reference, expected = stat.public_inputs(primary, vendor, newer)
    checks = packed(v, k, d, old, board, reference, expected)
    assert checks == interval(old, d, board, reference)
    print("PASS. The full configuration matches the independent statistics-only pass.")


if __name__ == '__main__':
    folder = stat.arguments(__doc__)
    audit(read.route.Images(), read.route.host.boot_image(), read.route.gate.image(),
          *read.inputs(folder))
