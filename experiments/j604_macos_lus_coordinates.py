"""J604 26D5036l. Distinguish all row keys using only synthetic LUS inputs.

The two groups deliberately share axes. No public board or panel data, live
service, diagnostics, display operations, device writes or network requests.
"""
from struct import pack

from bcal_isolation import put
import j604_macos_lus_replay as read

pair = read.capture.pair
X = tuple(1000+37*i for i in range(9))
Y = tuple(0x10200+256*j*j for j in range(10))
Z = (2, 7)
CONFIG = pair.HEADER.pack(1, *Y, *X, 0, *Z, 10, 9, 2, 4)


def fixture():
    # Setters use compact indices. Independently retain the physical key
    # and the expected bytes before ordering the getter calls.
    rows, expected = {}, {(g,): CONFIG for g in (0, 2)}
    for g in (0, 2):
        for plane, width in enumerate((9, 4)):
            for j, y in enumerate(Y):
                for i, x in enumerate(X[:width]):
                    mark = bytes((g, i, j, plane))
                    samples = mark + bytes((len(rows)+c*11) % 256 for c in range(22)) + mark[::-1]
                    data = pack('<II', 1, 10) + samples
                    rows[i, j, plane, g] = data
                    expected[x, y, Z[plane], g] = data
    assert len(rows) == len(set(rows.values())) == 260
    assert len(expected) == 262 and sum(map(len, expected.values())) == 10028
    return rows, expected


def load(d, group, rows, pad):
    t = read.dual.Display(d, read.dual.sources.D, group)
    for g in (2, 0):
        t.set_block((55, (g,), CONFIG+bytes([pad])*2, b''))
    for key, data in reversed(rows.items()):
        t.set_block((54, key, data+bytes([pad])*30, b''))
    return t


def collect(t, host, buffered, active):
    out = []

    def get(block, key):
        req = host.begin(block, key, 0x5a)
        reply, internal = read.respond(t, req, buffered)
        status, data = host.finish(reply)
        assert (internal, int.from_bytes(reply[-4:], 'little'), status) == (0, 0, 0)
        out.append(read.capture.saved(block, key, data))
        return data

    put(t.m, read.dual.ACTIVE, 'B', active)
    before = read.receiver_state(t)
    for g in ((2, 0) if buffered else (0, 2)):
        keys = pair.keys(get(55, (g,)), g)
        for key in (reversed(keys) if buffered else keys):
            get(54, key)
    assert read.receiver_state(t) == before and len(out) == 262
    return dict(blocks=out)


def controls(rows):
    # Only alter synthesized inputs before the model receives them.
    # Keep every coordinate present and every status successful.
    altered = rows.copy()
    last = (3, 9, 1, 2)
    altered[last] = rows[last][:-1] + bytes([rows[last][-1] ^ 1])
    yield altered, {(X[3], Y[9], Z[1], 2)}

    altered = rows.copy()
    a, b = (0, 0, 0, 0), (0, 0, 1, 0)
    altered[a], altered[b] = rows[b], rows[a]
    yield altered, {(X[0], Y[0], z, 0) for z in Z}

    altered = rows.copy()
    a, b = (8, 9, 0, 0), (8, 9, 0, 2)
    altered[a], altered[b] = rows[b], rows[a]
    yield altered, {(X[8], Y[9], Z[0], g) for g in (0, 2)}

    altered = {(i, j, z, g): rows[i, j, z, 2-g] for i, j, z, g in rows}
    yield altered, {(X[i], Y[j], Z[z], g) for i, j, z, g in rows}


def audit(v, k, d):
    host = read.Host(v, k)
    rows, expected = fixture()
    for group in (0, 2):
        for pad in (0, 0xab):
            t = load(d, group, rows, pad)
            for active in (0, 1):
                for buffered in (False, True):
                    current = collect(t, host, buffered, active)
                    assert pair.parse(current) == ('by_key', expected)
    print("PASS. All 260 unique synthetic coordinates match in 16 sweeps (4192 reads).")
    baseline = dict(blocks=[read.capture.saved(55 if len(key) == 1 else 54, key, data)
                            for key, data in expected.items()])
    for altered, wrong in controls(rows):
        observed = collect(load(d, 0, altered, 0), host, False, 1)
        _, found = pair.parse(observed)
        assert found.keys() == expected.keys()
        assert {k for k in expected if expected[k] != found[k]} == wrong
        outcome = pair.compare(baseline, observed)
        assert not outcome['equal']
        for item in outcome['groups']:
            assert item['configuration_equal'] and item['shared_keys'] == 130
            assert item['changed_rows'] == sum(k[-1] == item['group'] for k in wrong)
    print("PASS. With every status successful, detected changes in 1, 2, 2 and 260 rows.")


if __name__ == '__main__':
    if not __debug__:
        raise ValueError('enable assertions')
    audit(read.route.Images(), read.route.host.boot_image(), read.route.gate.image())
