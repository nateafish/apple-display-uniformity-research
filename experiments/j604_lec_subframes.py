"""Follow two subframe inputs into the LAS step and a BLM method argument.

Static tables and arithmetic fragments only, using private memory labels.
Both implementations of an optional method are accounted for. No driver calls.
"""
import argparse
from hashlib import sha256
from itertools import product
from pathlib import Path
from struct import unpack_from

from bcal_isolation import X, get, put, run, uc
from j604_lec_host_writers import host, programs, project
from j604_lec_register_sources import REFERENCE, STAGED, sources
from pza_timing_override import code

OWNER, REC, STREAM, STEP, BLM = range(0x500000, 0x505000, 4096)
OUT = 0x800000
ACTIVE = 0x195000
RATE = 0x298020
assert RATE+0x40000000 == 0x40298020


def named(image):
    writers, names, view = programs(image)
    rows = []
    for n, seq in writers.values():
        if "vftg" in n and "DispTarget604" in n:
            row = [(p-ACTIVE, names[src].split("vftg_blk_")[-1].removesuffix("_tunableE"),
                    unpack_from("<I", view(src, 4))[0]) for _, p, src in project(seq, writers, 0)[0]
                   if ACTIVE <= p < ACTIVE+16]
            if not row:
                continue
            cfg = 1296 if "SFM3" in n else 1080
            assert row == [(0, "active_sub_frame_cnt", 2), (4, "active_sub_frame_cfg", cfg),
                           (12, "idle_sub_frame_cfg", cfg)]
            rows.append(cfg)
    assert sorted(rows) == [1080, 1080, 1296]


def arguments(d, old):
    # Compare the static method labels and slots. These are candidates,
    # not observed runtime types. Only arithmetic below is executed.
    t, b, r = (0x2d5c, 0x4490, 0x4738) if old else (0, 0, 0)
    first, step, spare, blm = ((0x89ac98, 0x878090, 0x875950, 0x875bf0) if old else
                               (0x8a0258, 0x87d5f0, 0x87aeb0, 0x87b150))
    base = 0x3b98 if old else 0x3d60
    insn = code(d, 0x324bbc-r, 0x324c70-r)
    for addr, reg, off in ((0x324bbc, 0, 0), (0x324be8, 0, 0), (0x324c10, 8, 32),
                           (0x324c48, 0, 56)):
        assert insn[addr-r] == ("ldr", f"x{reg}, [x19, #{base+off:#x}]")
    for addr, reg, label, entry, method in (
        (0x324bdc, 16, 0x3959, first, 0x24e090-t),
        (0x324c08, 17, 0x7593, first+8, 0x24dfc8-t),
        (0x324c40, 16, 0x4cbe, step, 0x2ea4cc-b),
        (0x324c40, 16, 0x4cbe, spare, 0x2c53e4-b),
        (0x324c68, 16, 0xee93, blm, 0x2c5848-b),
        (0x324c68, 16, 0xee93, blm+0x3b0, 0x2c5848-b),
    ):
        assert insn[addr-r] == ("movk", f"x{reg}, #{label:#x}, lsl #48")
        assert insn[addr+4-r][0] == "blraa"
        assert unpack_from("<IHH", d, entry) == (method, label, 0x8011)
    assert insn[0x324be4-r] == ("mov", "w24, w0")
    assert insn[0x324c14-r] == ("mov", "w25, w0")
    assert code(d, 0x2c53e4-b, 0x2c53e8-b)[0x2c53e4-b][0] == "ret"
    # Inspect the data selected by index 4 (target ID 5) in two static arrays.
    array = 0x86f4b0 if old else 0x874770
    for base in (array, array+13*8):
        pos, = unpack_from("<I", d, base+4*8)
        assert unpack_from("<H", d, pos) == (2,)
    return t, b, r


def audit(image, raw):
    named(image)
    digest = sha256(raw).hexdigest()
    assert digest in (STAGED, REFERENCE)
    old, d = digest == REFERENCE, raw[4096:]
    t, b, r = arguments(d, old)
    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    m.mem_map(0, 0x400000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(0, d[:0x400000])
    for addr, size in ((OWNER, 0x5000), (OUT+0x194000, 0x2000), (OUT+0x298000, 4096)):
        m.mem_map(addr, size, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    put(m, OWNER+0xb0, "Q", REC)
    put(m, STREAM, "QII", OUT, 0, 0)
    run(m, 0x24f308-t, 0x24f310-t)
    origin = m.reg_read(X+22)
    assert origin == 0x19403c and origin+0xfc4 == ACTIVE
    run(m, 0x2ebad8-b, 0x2ebaf8-b, x0=STEP)
    run(m, 0x2c68a4-b, 0x2c68ac-b, x19=BLM)
    assert get(m, STEP+0xf4, "I") == get(m, BLM+0x90, "I") == (4,)
    run(m, 0x2ea7f0-b, 0x2ea80c-b, x19=STEP, x20=STREAM)
    assert get(m, OUT+RATE, "I") == (4,)
    put(m, OUT+ACTIVE, "4I", 2, 1080, 0, 1080)
    run(m, 0x2500cc-t, 0x2500f4-t, x19=STREAM, x20=OWNER, x0=0x15230202)
    assert get(m, REC+0x350, "I") == get(m, OUT+ACTIVE+8, "I") == (0x15230202,)
    run(m, 0x250588-t, 0x2505a0-t, x19=STREAM)
    assert get(m, OUT+ACTIVE, "4I") == (2, 1080, 0, 1080)
    assert get(m, REC+0x350, "I") == (0x15230202,)

    def pair(active, second, live, special):
        # Populate the timing record through the original stream loads.
        # Give the record and the alternate stream different labels.
        m1, m2 = (active ^ 0x10, second ^ 0x20) if live else (active, second)
        put(m, OUT+ACTIVE, "4I", m1, 1080, m2, 1296)
        run(m, 0x24f5a8-t, 0x24f720-t, x19=OWNER, x20=STREAM, x22=origin,
            x8=REC, x9=OUT, x10=0)
        assert get(m, REC+0x344, "4I") == (1080, m1, 1296, m2)
        put(m, OUT+ACTIVE, "4I", 0, 1296, 0, 1080)
        run(m, 0x24fc98-t, 0x24fcb4-t, x20=STREAM, x21=REC, x22=origin)
        assert get(m, OUT+ACTIVE, "4I") == (m1, 1296, 0, 1080)
        vals = (active, second) if live else (active ^ 0x10, second ^ 0x20)
        put(m, OUT+ACTIVE, "4I", vals[0], 1296, vals[1], 1080)
        put(m, OWNER+0x20, "B", 4*live)
        # Model the ordinary return or the final override of each getter.
        # No virtual calls. Only the selected branch arithmetic is replayed.
        run(m, 0x24e170-t, 0x24e194-t, x19=OWNER, x20=STREAM)
        run(m, 0x24e1d8-t, 0x24e1e8-t, x0=special)
        val1 = m.reg_read(X)
        run(m, 0x24e004-t, 0x24e030-t, x19=OWNER, x0=STREAM)
        run(m, 0x24e074-t, 0x24e084-t, x0=special)
        val2 = m.reg_read(X)
        assert (val1, val2) == ((1, 0) if special else (active & 65535, second & 65535))
        run(m, 0x324c20-r, 0x324c24-r, x24=val1, x25=val2)
        run(m, 0x2ea4cc-b, 0x2ea4d0-b, x0=STEP)
        run(m, 0x324c54-r, 0x324c58-r, x24=val1, x25=val2)
        run(m, 0x2c5848-b, 0x2c584c-b, x0=BLM)
        run(m, 0x2ea7f0-b, 0x2ea80c-b, x19=STEP, x20=STREAM)
        assert get(m, OUT+RATE, "I") == get(m, STEP+0xf4, "I") == (
            val1+val2,) == get(m, BLM+0x90, "I")
        return val1+val2

    samples = (0, 1, 2, 3, 4, 6, 10, 0xffff, 0x12340007, 0xa5a5ffff)
    totals = [pair(a, c, live, special) for a, c, live, special in
              product(samples, samples, range(2), range(2))]
    assert (min(totals), max(totals), len(totals)) == (0, 131070, 400)
    print("26B123" if old else "26D5036l", len(totals), "paired sums. Defaults 4, 4.")
    print("The optional no-op, runtime selection and the panel state are not inferred.")


def main():
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--files", type=Path, help="directory with 26B123.dcp and kernelcache.release.mac16g")
    args = parser.parse_args()
    if args.staged:
        args.file = None
        item, = sources(args)
        audit(host.staged_kernel(), item[2])
    else:
        image = host.expand((args.files / "kernelcache.release.mac16g").read_bytes(), "mac16g")
        audit(image, (args.files / "26B123.dcp").read_bytes())


if __name__ == "__main__":
    main()
