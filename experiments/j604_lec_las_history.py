"""LAS increments and the array copied by the LAH reader.

The only inputs to the accumulator are synthetic words and padding in RAM.
No block request, panel identifiers, system configuration or device access.
"""
import argparse
from hashlib import sha256
from pathlib import Path
from struct import pack

from bcal_isolation import X, get, put, run, uc
from j604_lec_m4_pair import SITES, source
from j604_lec_register_sources import LEC, sources
from j604_lec_t604x_presets import member
from pza_timing_override import code

# Inner positions. Sizing, accumulation, LAH copy arguments, large copy loop.
CURRENT = (0x2c7ecc, 0x2ce90c, 0x2d46b0, 0x5a14)
LAYOUT = {
    "24B2083-t8132.dcp": (0x2773d8, 0x27e22c, 0x283460, 0x3f14),
    "MBP-24B2083-t604xdcp.im4p": (0x241bac, 0x248a18, 0x24dcc4, 0x3f14),
    "MacBoo-26C62-t604xdcp.im4p": (0x27bb18, 0x282578, 0x28842c, 0x4054),
    "MacBoo-26C62-t8132dcp.im4p": (0x2c7b34, 0x2ce574, 0x2d4318, 0x5a14),
    "iPad16-21F84-t8132dcp.im4p": (0x27e628, 0x28535c, 0x2899d0, 0x2610c),
    "26B123": (0x2c3a3c, 0x2ca47c, 0x2d0220, 0x5a14),
    "26D5036l": CURRENT,
    "t8132dcp.im4p": CURRENT,
    "t604xdcp.im4p": (0x27bda0, 0x282800, 0x2886b4, 0x4054),
    "t8132dcp_restore.im4p": (0x2c5434, 0x2cbe74, 0x2d1958, 0x5a14),
    "t604xdcp_restore.im4p": (0x2798b4, 0x280314, 0x285f08, 0x4054),
}
META, DESC, LAS, ACC, OUT = 0x500000, 0x501000, 0x510000, 0x520000, 0x530000
DELTA = META+0x2000
MASK = 2**64-1


def corpus(family, decoded):
    assert set(decoded) in (set(SITES), set())
    assert all(sha256(z).hexdigest() == source(n)["sha256"] for n, z in decoded.items())
    images = {n: z for n, c, z in family if c == LEC} | decoded
    if "26D5036l" in images and decoded:
        assert images.pop("26D5036l") == images["t8132dcp.im4p"]
    assert set(images) == (set(LAYOUT)-{"26D5036l"} if decoded else {"26D5036l"})
    for name, raw in images.items():
        yield name, raw[4096+(25 if name.startswith("iPad16") else 0):]


def setup(name, d):
    a, p, q, copy = LAYOUT[name]
    tablet = name.startswith("iPad16")
    old = tablet or "24B2083" in name
    end = p+(0x88 if old else 0x9c)
    # Verify that both paths get the same object from the BLM member +0xa8.
    load = p-(0x5c if old else 0x60)
    reader = q-(0x1f8 if tablet else 0x234 if old else 0x1e0)
    width = q-(0x15c if tablet else 0x198 if old else 0x140)
    assert code(d, load, load+4)[load] == ("ldr", "x21, [x19, #0xa8]")
    obj = "x19" if old else "x21"
    assert code(d, reader, reader+4)[reader] == ("ldr", obj+", [x0, #0xa8]")
    assert code(d, width, width+8)[width] == ("mov", "w8, #8")
    assert code(d, width, width+8)[width+4] == ("strh", "w8, [x20, #4]")
    # The recent wrapper computes min(capacity, length) in 64-bit elements.
    target = copy-(20 if tablet else 24)
    link = q+(0x7c if tablet else 0x48 if old else 0x50)
    op, dest = code(d, link, link+4)[link]
    assert op == "bl"
    wrapper = int(dest[1:], 0)
    if old:
        assert wrapper == target
    else:
        assert code(d, wrapper+36, wrapper+40)[wrapper+36] == ("b", f"#{target:#x}")
    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    m.mem_map(0, 0x400000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_map(META, 0x40000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m.mem_write(0, d[:0x400000])

    def layout(h, w):
        n = h*w
        run(m, a, a+20, x8=h, x9=w, x20=DESC+0x18)
        size, stride = get(m, DESC+0x18, "II")
        assert stride == (2*w+127) & ~127 and size == stride*h
        put(m, DESC, "Q", LAS)
        if old:
            put(m, META, "QIIIII", ACC, n*8, 0, n, h, w)
        else:
            put(m, META+0x10, "QQ", ACC, n)
            put(m, META+0x28, "III", n, h, w)

        def apply(words, padding):
            assert len(words) == n
            rows = [pack(f"<{w}H", *words[i:i+w])+bytes([padding])*(stride-2*w)
                    for i in range(0, n, w)]
            m.mem_write(LAS, b"".join(rows))
            run(m, p, end, x21=META, x23=DESC)

        def read():
            # An artificial v1 prefix. Only its length fields are consumed.
            # Run the scalar argument setup and the original flat copy loop.
            prefix = pack("<IHHI", 1, 8, n, 18)+bytes(20)
            length = len(prefix)+8*n
            m.mem_write(OUT, prefix+bytes([0x5a])*(8*n+64))
            if old:
                run(m, q, target, x19=META, x20=OUT, x25=length)
            else:
                run(m, q, target, x19=length, x20=OUT, x21=META)
            assert tuple(m.reg_read(X+i) for i in range(3)) == (OUT+32, ACC, n*8)
            run(m, copy, copy+0x8c)
            assert m.mem_read(OUT, 32) == prefix
            assert m.mem_read(OUT+length, 64) == bytes([0x5a])*64
            assert m.mem_read(OUT+32, 8*n) == m.mem_read(ACC, 8*n)
            return get(m, OUT+32, f"{n}Q")

        def reset(values):
            put(m, ACC, f"{n}Q", *values)

        def merge(values):
            # Counterexample only. Isolated element additions on fake arrays.
            # No block handling, header parsing, state update or storage.
            put(m, DELTA, f"{n}Q", *values)
            start = q+(0x114 if tablet else 0xe0 if old else -0x2f4)
            run(m, start, start+(28 if old else 36), x8=n, x9=DELTA, x19=META, x20=META)

        return apply, read, reset, merge

    return layout, d[p:end]

def probe(layout, h, w):
    apply, read, reset, merge = layout(h, w)
    n = h*w
    # Includes high 64-bit baselines, some of which roll over on addition.
    baseline = tuple(MASK-i if i % 2 else i*10879057 for i in range(n))
    reset(baseline)
    before = read()
    assert before == baseline
    codes = set()
    frames = 0
    for offset in range(0, 65536, n):
        words = tuple((offset+i) & 65535 for i in range(n))
        codes.update(words)
        apply(words, 0x33)
        after = read()
        assert tuple((y-x) & MASK for x, y in zip(before, after, strict=True)) == words
        reset(before)
        apply(words, 0xcc)
        assert read() == after
        before = after
        frames += 2
    assert len(codes) == 65536
    # A single update, two nonzero updates in both orders, and a second
    # arithmetic source can all produce the exact same visible change.
    pairs = tuple((i*73 % 15001+1, 31473-i*13 % 15001) for i in range(n))
    first, last = zip(*pairs, strict=True)
    total = tuple(x+y for x, y in pairs)
    assert len(set(first)) == len(set(last)) == len(set(total)) == n
    assert all(x != y for x, y in pairs)
    apply(total, 0)
    reference = read()
    reset(before)
    merge(total)
    assert read() == reference
    for u, v in ((first, last), (last, first)):
        reset(before)
        apply(u, 0)
        assert read() != reference
        apply(v, 255)
        assert read() == reference
    return frames+5


def audit(family, decoded=None):
    loops, frames = set(), 0
    for name, d in corpus(family, decoded or {}):
        layout, loop = setup(name, d)
        loops.add(loop)
        frames += probe(layout, 36, 56)+probe(layout, 40, 64)
    count = 10 if decoded else 1
    assert len(loops) == (2 if decoded else 1)
    assert frames == count*(2*(33+26)+10)
    print(count, "DCP images,", len(loops), "accumulation loops,", frames,
          "synthetic LAS updates and", 2*count, "independent arithmetic controls.")
    print("All halfwords recovered after a single addition. Multiple changes can give the same history.")


def main():
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--files", type=Path, help="register suite directory")
    args = parser.parse_args()
    args.file = args.apple = None
    audit(sources(args), None if args.staged else {name: member(name, args.files) for name in SITES})


if __name__ == "__main__":
    main()
