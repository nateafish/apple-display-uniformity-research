"""One group parameter feeds both the Mapper launch and an LTS interpolation.

Only CPU instruction slices in emulated RAM. No display calls. Synthetic
packets are provided separately from the simulated Mapper configuration.
"""

import argparse
from hashlib import sha256, sha384
from itertools import product
from pathlib import Path

from bcal_isolation import OBJ, STACK as A64_STACK, STREAM, get, put, run
from j604_lec_m3_control import (
    CTRL, MAPPER, PORT, RAM, REFERENCE, STACK, STAGED, VERSIONS, apple, check,
    dcp_file, job,
)
from j604_lec_zone_history import N, STATE, Rows, columns, staged
from j604_linux_output_reload import SHARED, SHIFT

FIELDS = (0xC54, 0xC58, 0xC9C, 0xCE0, 0xD24)
DEFAULTS = (0, 0x2999A, 0x533, 0x1FFFFF, 0x3FFF)
JOB_WORDS = (0x244, 0x284, 0x2A4, 0x14F4, 0x1514)


def shared(raw, vendor, mini, local):
    d = raw[4096:]
    _, shift = VERSIONS[sha256(raw).hexdigest()]
    if shift:
        m = staged.receiver(d, mini)[0].m
        coeff = staged.trial(d, mini)[1]
        bias = 0
    else:
        m = columns.Reload(d, vendor, mini, 0, 1).m
        coeff = columns.trial(d, vendor, mini, 0)[1]
        bias = SHIFT
    assert get(m, STREAM+12, "I") == (bias,)
    assert get(m, OBJ+0x1D0, "B") == (1,)
    # The generic synthetic receiver uses unit bounds. Give that fixture
    # the four constants from the built-in branch for the Mapper comparison.
    want = (DEFAULTS[3], DEFAULTS[1], DEFAULTS[4], DEFAULTS[2])
    if not local:
        put(m, OBJ+0xC8, "IIHH", *want)
    assert get(m, OBJ+0xC8, "IIHH") == want
    streams = {}
    for valid, p in ((1, None), (0, None), (1, 21), (1, 10502)):
        # Only synthetic controls alter an emulated receiver field.
        if local and p is not None:
            continue
        put(m, OBJ+0x1D0, "B", valid)
        if p is not None:
            put(m, OBJ+0xD2, "H", p)
        for offset in FIELDS:
            put(m, SHARED+bias+offset, "I", 0xFFFFFFFF)
        run(m, 0x2C722C+shift, 0x2C73EC+shift, x0=OBJ, x19=STREAM, x20=OBJ, sp=A64_STACK)
        vals = tuple(get(m, SHARED+bias+o, "I")[0] for o in FIELDS)
        assert vals == (*DEFAULTS[:2], p or DEFAULTS[2], *DEFAULTS[3:])
        streams[valid, p] = vals
    assert streams[0, None] == streams[1, None]
    return coeff, streams


def same_source(rows, fields, stats, bits, split):
    m, write, execute = rows.m, rows.put, rows.run
    rows.init(bits, stats, 1, 1, split)
    # Mapper init publishes its object. The LTS caller must pick up that
    # exact object instead of the independent row fixture's input table.
    for o, v in zip(FIELDS, fields):
        write(RAM+o, v)
    execute(0x26DE, 0x2724, r0=RAM+0x8404, sp=STACK)
    assert get(m, RAM+0x840C, "I") == (MAPPER,)
    execute(0x5376, 0x3584, r4=RAM+0x8404, r5=RAM, sp=STACK)
    execute(0x3584, 0x35C4)
    assert get(m, STATE+0x34, "I") == (MAPPER,)
    assert get(m, STATE+0x1D, "BB") == (1, 1)
    _, low, p, high, q = fields
    for j in range(2):
        assert get(m, MAPPER+0x68+48*j, "HH") == (p, q)
    job(m, write, execute, "Mapper")
    assert get(m, CTRL, "I")[0] & 0x3C == bits << 2
    regs = tuple(get(m, PORT+o, "II") for o in JOB_WORDS)
    expect = ((q << 16) | p, 0x45B, 0x313B, low, high)
    assert regs == tuple((v, v) for v in expect)
    values = tuple(i*23 for i in range(N))
    words = tuple((i*7919) & 65535 for i in range(N))
    sums = rows.frame(words, values, 4)
    assert get(m, STATE+0x58, "HH") == (p, p)
    return regs, sums


def audit(raw, vendor=None, saved=None):
    key = sha256(raw).hexdigest()
    check(__debug__ and key in VERSIONS, "need pinned J604 image and assertions")
    if key == REFERENCE:
        check(vendor and sha384(vendor).hexdigest() == columns.VENDOR, "J604 DVEn required")
    rows = Rows(raw)
    for local in ([False, True] if saved else [False]):
        source = columns.read_blob(saved/"A-original.adcl") if local else columns.fixture()[0]
        stats, streams = shared(raw, vendor, source, local)
        _, cleared = shared(raw, vendor, columns.subset(source, 15), local)
        assert streams == cleared
        results = {}
        for split, bits in product((20, 24), range(16)):
            for key2, fields in streams.items():
                if not key2[0]:
                    continue
                result = same_source(rows, fields, stats, bits, split)
                assert result == results.setdefault(key2[1], result)
        assert results[None][0][0] == (0x3FFF0533,)*2
        if not local:
            lo, hi = results[21], results[10502]
            assert lo[0][0] != hi[0][0] and lo[0][1:] == hi[0][1:]
            assert lo[1][:2] == hi[1][:2] and lo[1][2] != hi[1][2]
            assert all((i*7919) & 0x8000 or u == v
                       for i, (u, v) in enumerate(zip(lo[1][2], hi[1][2])))
        print(VERSIONS[key][0], "existing copy" if local else "synthetic",
              len(results)*32, "Mapper launches and LTS frames, group parameter shared.")
    print("Synthetic input packets only. No inference that Mapper produced those packets.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--apple", action="store_true")
    group.add_argument("--file", type=Path, help="26D5036l")
    group.add_argument("--files", nargs=2, type=Path, metavar=("DCP_26B123", "J604_DVEN"))
    parser.add_argument("--pair", type=Path, help="optional local A-original.adcl directory")
    args = parser.parse_args()
    if args.staged or args.file:
        raw = args.file.read_bytes() if args.file else dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
        audit(raw, saved=args.pair)
    else:
        public = apple() if args.apple else tuple(p.read_bytes() for p in args.files)
        audit(*public, saved=args.pair)
