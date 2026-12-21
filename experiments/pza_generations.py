"""Replay just the pinned packing code in private Unicorn RAM. No live display calls."""

import argparse
import ctypes as ct
import hashlib
import json
import struct
import subprocess
import zlib
from itertools import product
from pathlib import Path

import numpy as np
from bcal_isolation import (
    META,
    OBJ,
    OUTPUT,
    SIZE,
    STACK,
    STREAM,
    N,
    X,
    arm,
    check,
    expected,
    get,
    put,
    run,
    uc,
)
from bcal_postpack import fixture
from lac_read import validate
from pza_m3 import RAM, reg

# Image byte offset to add, nominal block origin, control offset and each path:
# pack entry, validity byte, sample offset, basic control fragment start/stop, late OR.
# For DNUB use file offsets, not run-time addresses. Fragments are position independent.
CASES = {
    "18E199-ipad13.dcp": (
        8192,
        0x290000,
        16,
        [
            (0x11DD60, 0x1A8, 0x314, 0x11CA74, 0x11CA98, True),
            (0x122948, 0x1C0, 0xEA4, 0x1222A8, 0x122328, False),
        ],
    ),
    "21A559-t600x.dcp": (
        8192,
        0x290000,
        16,
        [
            (0x151240, 0x1A8, 0x314, 0x14FEA4, 0x14FEC8, True),
            (0x157BE8, 0x1C8, 0xF4C, 0x15776C, 0x157810, False),
        ],
    ),
    "23A344-t602x.dcp": (
        4096,
        0x310000,
        16,
        [(0x17C2B8, 0x1D0, 0xF54, 0x17BE70, 0x17BF00, False)],
    ),
    "24B2083-t8132.dcp": (
        4096,
        0x6B4000,
        16,
        [(0x278244, 0x1D0, 0xF54, 0x277718, 0x2777B8, False)],
    ),
    "26C62-t600x.dcp": (
        4096,
        0x290000,
        16,
        [
            (0x28B174, 0x1B0, 0x31C, 0x28B014, 0x28B038, True),
            (0x2902FC, 0x1D0, 0xF54, 0x28FE0C, 0x28FEC8, False),
        ],
    ),
    "26C62-t605x.bundle": (
        0,
        0x798000,
        32,
        [(0x2EF2D4, 0x1D0, 0xF9C, 0x2EE7A0, 0x2EE864, False)],
    ),
    "26C62-t8142.bundle": (
        0,
        0x6B8000,
        16,
        [(0x2EED60, 0x1D0, 0xF9C, 0x2EE22C, 0x2EE2F0, False)],
    ),
    "26D5036g-t8132.dcp": (
        4096,
        0x6B4000,
        16,
        [(0x2C8DA0, 0x1D0, 0xF9C, 0x2C824C, 0x2C8310, False)],
    ),
}
LOCAL = "26D5036g-t8132.dcp"


def fetch(spec):
    """Fetch one Apple-hosted ZIP member, never the full IPSW. Decompress in memory."""
    url = spec["url"]
    a, n = spec["range_start"], spec["length"]
    check(
        url.startswith("https://updates.cdn-apple.com/") and 0 < n < 5_000_000,
        "unexpected source",
    )
    packed = subprocess.check_output(
        [
            "curl",
            "-q",
            "--proto",
            "=https",
            "--fail",
            "--silent",
            "--show-error",
            "--retry",
            "2",
            "--max-time",
            "70",
            "--max-filesize",
            str(n),
            "--range",
            f"{a}-{a + n - 1}",
            url,
        ]
    )
    check(len(packed) == n, "short range")
    z = zlib.decompressobj(-15)
    buf = z.decompress(packed, 12_000_000)
    check(
        z.eof
        and len(buf) == spec["im4p_size"]
        and hex(zlib.crc32(buf)) == spec["crc32"],
        "archive mismatch",
    )
    start = buf.find(b"bvx2")
    if start == -1:
        check(buf[25:29] == bytes.fromhex("cffaedfe"), "unexpected container")
        return buf[25:]
    stop = buf.find(b"bvx$", start) + 4
    check(0 < start < 256 and stop > start + 4, "lzfse framing")
    size = 24 * 1024**2
    data = ct.create_string_buffer(size)
    decode = ct.CDLL("/usr/lib/libcompression.dylib").compression_decode_buffer
    decode.argtypes = [
        ct.c_void_p,
        ct.c_size_t,
        ct.c_void_p,
        ct.c_size_t,
        ct.c_void_p,
        ct.c_int,
    ]
    decode.restype = ct.c_size_t
    count = decode(data, size, buf[start:stop], stop - start, None, 0x801)
    check(0 < count < size, "image length")
    return data.raw[:count]


def packer_fixture(d, base, state, entry, valid, samples, begin):
    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    m.ctl_set_cpu_model(arm.UC_CPU_ARM64_MAX)
    page = begin & ~4095
    length = (entry + 0x2000 - page) & ~4095
    m.mem_map(page, length, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(page, d[page : page + length])
    out = OUTPUT + base
    # The BLM microcontroller data view is independent of the table bank.
    # Use the pinned resource descriptor for J604 and disjoint synthetic
    # storage for all other builds. Only the relative layout is compared.
    shared = 0x7A4000 if entry == 0x2C8DA0 else 0x900000
    for addr, n in [
        (OBJ, 0x30000),
        (META, 0x60000),
        (out, 0x40000),
        (OUTPUT + shared, 0x5000),
    ]:
        m.mem_map(addr, n, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m.mem_write(OBJ + valid - 0x10C, state[0xC4:0x1D0])
    put(m, OBJ + samples + 0x238D0, "I", 2800)
    put(m, OBJ + (0x60 if valid in [0x1A8, 0x1C0, 0x1C8] else 0x68), "Q", META)
    put(m, META + 0x28, "I", shared)
    put(m, STREAM, "Q", OUTPUT)
    raw = state[0xF9C : 0xF9C + SIZE]
    m.mem_write(OBJ + samples, raw)
    return m, out, shared, raw


def replay(d, base, control, state, entry, valid, samples, begin, end, late):
    m, out, shared, raw = packer_fixture(d, base, state, entry, valid, samples, begin)
    # Execute the control-building fragment separately, without calling external services.
    built = []
    for v in (0, 1):
        put(m, OBJ + valid, "B", v)
        run(
            m,
            begin,
            end,
            sp=STACK,
            x0=OBJ if entry != 0x122948 else 0,
            x1=STREAM,
            x19=STREAM,
            x20=STREAM if late else OBJ,
            x28=base + control,
            x11=0x48,
        )
        word = (
            get(m, out + control, "I")[0] if late else m.reg_read(X + 21) & 0xFFFFFFFF
        )
        check(word == (0x11000 if late or not v else 0x1103C), "basic control")
        built.append(hex(word))
    # All 2016 active records in J604 order, with the original padding layout.
    grid = np.frombuffer(raw, "<i2").reshape(N, 6)
    dual = 0xCB40 if control == 16 else 0xCBC0
    current = 0x4800 if control == 16 else 0x4880
    left = expected(grid[:, :2], 14, 10).ravel().tolist()
    right = expected(grid[:, 2:], 13, 3).ravel().tolist()
    addresses = [
        k
        for i in range(N)
        for p, stride in ((dual, 10), (current, 3))
        for k in range(p + 4 * i * stride, p + 4 * (i + 1) * stride, 4)
    ]
    values = [
        v
        for i in range(N)
        for v in left[10 * i : 10 * i + 10] + right[3 * i : 3 * i + 3]
    ]
    trace = []

    def observe(cpu, access, p, n, v, ctx):
        check(n == 4 and not p % 4, "output alignment")
        trace.append((p - out, v & 0xFFFFFFFF))

    hook = m.hook_add(
        uc.UC_HOOK_MEM_WRITE, observe, begin=out, end=OUTPUT + shared + 0x4FFF
    )

    def pack(v, seed, data):
        m.mem_write(out, b"\xa5" * 0x40000)
        put(m, out + control, "I", seed)
        put(m, OBJ + valid, "B", v)
        m.mem_write(OBJ + samples, data)
        trace.clear()
        run(m, entry, 0x600000, sp=STACK, x0=OBJ, x1=STREAM, lr=0x600000)
        final = get(m, out + control, "I")[0]
        check(final == (seed | (60 if late and v else 0)), "control semantics")
        check(bytes(m.mem_read(OBJ + samples, SIZE)) == data, "input changed")
        if not v:
            check(not trace, "unexpected invalid output")
            return []
        check(len(trace) == 26374 + int(late), "store count")
        if late:
            check(trace[-1] == (control, seed | 60), "late mask")
        body = trace[166:26374]
        check([p for p, v in body] == addresses, "packing order")
        check(
            [v for p, v in body] == (values if data == raw else [0] * len(values)),
            "word mismatch",
        )
        header = trace[:166]
        check(
            header[4][1] == 20646 and sum(v == 0x20104 for _, v in header) == 1,
            "scale/count",
        )
        check(not any(p == control for p, v in header), "early control write")
        check(
            [i for i, (p, _) in enumerate(header) if p >= shared - base]
            == [0, 1, 2, 3],
            "MCU fields",
        )
        return header

    pack(0, 0x11000, raw)
    head = pack(1, 0x11000, raw)
    check(pack(1, 0x11000, bytes(SIZE)) == head, "changed global configuration")
    for nibble in range(16):
        check(pack(1, 0xA55A0003 | (nibble << 2), raw) == head, "flag dependency")
    m.hook_del(hook)
    return {
        "entry": hex(entry),
        "control_offset": hex(base + control),
        "built_invalid_valid": built,
        "scale_offset": hex(base + head[4][0]),
        "axis_offset": hex(base + next(p for p, v in head if v == 0x20104)),
        "zone_offsets": [hex(base + dual), hex(base + current)],
        "post_table_or": "0x3c" if late else None,
        "all_16_control_patterns_checked": True,
        "nonzero_words": sum(v != 0 for v in values),
        "unchanged_nonzone_prefix": len(head),
    }


M3_CASES = {
    "18E199-ipad13.dcp": (0x1D6564, 0x711, 0x8F4, 0xB40, 0x40290000),
    "21A559-t600x.dcp": (0x1E79DC, 0x709, 0x908, 0xAE4, 0x40290000),
    "23A344-t602x.dcp": (0x20D038, 0x709, 0x916, 0xB80, 0x40310000),
    "26C62-t600x.dcp": (0x3657E0, 0x721, 0x8F4, 0xAC8, 0x40290000),
    "24B2083-t8132.dcp": (0x3860F8, 0x10091D, 0xB32, 0xE46, 0x406B4000),
    "26C62-t605x.bundle": (0x4C1AF4, 0x100401, 0x1AA2, 0x1DAC, 0x40798000),
    "26C62-t8142.bundle": (0x3F86BC, 0x100925, 0xB36, 0xE40, 0x406B8000),
    LOCAL: (0x3E05B4, 0x100925, 0xB36, 0xE40, 0x406B4000),
}


def microcontroller(d, name):
    vector, reset, begin, end, control = M3_CASES[name]
    b = d[vector : vector + 0x9000]
    check(
        struct.unpack_from("<II", b) == (0x10012000, reset) and b"BLMPipeline.c\0" in b,
        "M3 code",
    )
    new = reset >= 0x100000
    code = 0x100000 if new else 0
    off = CASES[name][2]
    check(CASES[name][1] + 0x40000000 == control, "different block origin")
    stack = RAM + 0x10000
    m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    for a, n in [(RAM, 0x12000), (control, 0x2000), (0x40340000, 0x10000)]:
        m.mem_map(a, n, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    if new:
        m.mem_map(control + 0x34000, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m.mem_map(code, 0x9000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(code, b)
    changes = []

    def record(c, a, p, n, v, ctx):
        changes.append((p - control, v))

    m.hook_add(uc.UC_HOOK_MEM_WRITE, record, begin=control, end=control + 0x1FFF)
    count = 0
    for b16, b7, b10, seed in product(range(2), repeat=4):
        reference = None
        for nibble in range(16):
            m.mem_write(RAM, bytes(0x12000))
            m.mem_write(control, bytes(0x2000))
            base = (0xFFFEFB43 if seed else 0) | (nibble << 2)
            put(m, control + off, "I", base)
            put(m, stack, "5I", 0, 1, b7, b10, 0)
            put(m, RAM, "8H", *range(8))
            for r, v in zip((0, 1, 2, 3), [RAM, RAM, RAM, b16]):
                m.reg_write(reg.UC_ARM_REG_R0 + r, v)
            m.reg_write(reg.UC_ARM_REG_SP, stack)
            changes.clear()
            m.emu_start((code + begin) | 1, code + end, count=5000)
            check(m.reg_read(reg.UC_ARM_REG_PC) == code + end, "M3 return")
            direct = [v for p, v in changes if p == off]
            check(
                len(direct) == (6 if new else 3)
                and (direct[-1] & 0x10480) == ((b16 << 16) | (b7 << 7) | (b10 << 10)),
                f"control field {direct}",
            )
            check(all((v & 60) == (nibble << 2) for v in direct), "PZA bits changed")
            norm = [(p, v & ~60 if p == off else v) for p, v in changes]
            check(reference is None or reference == norm, "side effects")
            reference = norm
            count += 1
    return {
        "vector": hex(vector),
        "fragment": [hex(code + begin), hex(code + end)],
        "cases": count,
        "ctrl_writes": len(direct),
        "other_offsets": [hex(k) for k in sorted({p for p, v in changes if p != off})],
    }


def main():
    ap = argparse.ArgumentParser()
    group = ap.add_mutually_exclusive_group()
    group.add_argument(
        "--images", type=Path, help="local directory with decompressed images"
    )
    group.add_argument(
        "--apple",
        action="store_true",
        help="read seven Apple-hosted DCP members into memory",
    )
    args = ap.parse_args()
    _, state, _ = fixture()
    sources = json.loads(Path(__file__).with_name("pza_sources.json").read_text())
    results = {}
    for name, (offset, base, control, configs) in CASES.items():
        if name == LOCAL:
            d = validate()
        elif args.images or args.apple:
            source = sources[name]
            d = (args.images / name).read_bytes() if args.images else fetch(source)
            check(hashlib.sha256(d).hexdigest() == source["sha256"], "DCP hash")
        else:
            continue
        results[name] = [
            replay(d[offset:], base, control, state, *cfg) for cfg in configs
        ]
        results[name] = {
            "packer": results[name],
            "m3": microcontroller(d[offset:], name),
        }
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
