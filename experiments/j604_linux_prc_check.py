"""Run aurora22's PRC parser offline with synthetic LUTs. No device access."""
import argparse
import hashlib
import struct
import subprocess
import sys
import tempfile
from itertools import product
from pathlib import Path

from j604_adcl_audit import GRID, compare, read_blob, require

# aurora-silicon/linux de3d42b76e4f3aaf6b47159955504a79853859b9, drm/apple
DIGESTS = {
    "dcp-prc-cal.c": "d720f2d40d9fec7ebf62807cd658a2b8fc39ebb3625b883e96dc22b256222bd5",
    "dcp-prc-cal.h": "a29fee99b575e0077da70e26456fe854134b48fbf1290d61dcc110051cd3fba1",
    "dcp-internal.h": "0c19d81df8fa3854ea7b0d5c95b0526e56cb334796a395c7201744686250c122",
}
# The tested files need only small kernel helpers for little-endian user space.
SHIM = r"""
#include <errno.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdbool.h>
#include <string.h>
typedef uint8_t u8;
typedef uint16_t u16, __le16;
typedef uint32_t u32, __le32;
typedef uint64_t __le64;
#define static_assert(expr) _Static_assert(expr, #expr)
#define __packed __attribute__((packed))
#define cpu_to_le32(v) ((uint32_t)(v))
#define cpu_to_le64(v) ((uint64_t)(v))
#define BIT(i) (1U << (i))
#define struct_size(p, m, n) (sizeof(*(p)) + sizeof((p)->m[0]) * (n))
#define kvzalloc(size, gfp) calloc(1, size)
#define kvfree free
#define bitmap_zalloc(n, gfp) calloc(((n) + 63) / 64, sizeof(unsigned long))
#define bitmap_free free
static_assert(sizeof(unsigned long) == 8);
static bool test_and_set_bit(u32 i, unsigned long *words) {
    unsigned long mask = 1UL << (i % 64);
    bool old = words[i / 64] & mask;
    words[i / 64] |= mask;
    return old;
}
static u16 get_unaligned_le16(const void *p) { u16 x; memcpy(&x,p,2); return x; }
static u32 get_unaligned_le32(const void *p) { u32 x; memcpy(&x,p,4); return x; }
"""
# No kernel IPC. Only the test parent consumes stdout, through an anonymous pipe.
MAIN = r"""
int main(void) {
    static u8 buf[256 * 1024];
    size_t n = fread(buf, 1, sizeof(buf), stdin);
    if (ferror(stdin) || n == sizeof(buf)) return 1;
    struct dcp_prc_cal *cal = NULL;
    int ret = dcp_prc_cal_parse(buf, n, &cal);
    if (ret == -ENOENT) return 2;
    if (ret || !cal || cal->nr_luts != 72) return 3;
    struct dcp_iomfb_set_block_req req;
    for (u32 i = 0; i <= cal->nr_luts; i++) {
        if (i == 0) dcp_prc_cal_fill_config_req(cal, &req);
        else dcp_prc_cal_fill_lut_req(cal, i-1, &req);
        if (fwrite(&req, sizeof(req), 1, stdout) != 1) return 4;
    }
    free(cal);
    return 0;
}
"""


def build(src, exe):
    sources = {}
    for name, digest in DIGESTS.items():
        data = (src / name).read_bytes()
        require(hashlib.sha256(data).hexdigest() == digest, f"unexpected aurora22 source: {name}")
        sources[name] = data.decode().splitlines(keepends=True)
    # Use the two actual request structs, size and offset assertions, then
    # the whole parser and packers. Substitute only includes/kernel helpers.
    lines = sources["dcp-internal.h"][2597:2617]
    for name in ("dcp-prc-cal.h", "dcp-prc-cal.c"):
        lines.extend(line for line in sources[name] if not line.startswith("#include"))
    code = SHIM + "".join(lines) + MAIN
    subprocess.run(["clang", "-std=gnu11", "-O2", "-Wall", "-Werror", "-x", "c",
                    "-", "-o", str(exe)], input=code.encode(), check=True)


def block(tag, major, payload):
    require(len(payload) % 4 == 0, "unaligned fixture")
    return struct.pack("<4sII", tag[::-1], major << 16, 3 + len(payload) // 4) + payload


def synthetic_pair():
    header = bytes(214) + struct.pack("<3B7H", 4, 1, 2, 1, 2, 3, 4, 1, 5, 6)

    def mini(zero):
        grid = b"".join(struct.pack("<6h", i, -i, *([0] * 4 if zero else [1, -2, 3, -4]))
                        for i in range(GRID))
        return block(b"ADCL", 3, block(b"BCAL", 1, header + grid + b"\0"))

    return mini(False), mini(True)


def fixture(mini, changed=False):
    # 72 controlled PRC v2 sections and opaque PSF sentinels, not a factory image.
    parts = [mini[12:], block(b"PSFA", 4, b"test")]
    for index, keys in enumerate(product(range(3), range(3), range(4), range(2))):
        fields = struct.pack("<6H", 0, *keys, 0)
        values = bytearray(struct.pack("<H", index + 1) * (3 * 258))
        if changed and index == 35:
            values[0] ^= 1
        parts.append(block(b" PRC", 2, fields + values))
    parts.append(block(b"PSFM", 2, b"test"))
    return block(b"ADCL", 3, b"".join(parts))


def requests(exe, data, no_prc=False):
    run = subprocess.run([str(exe)], input=data, stdout=subprocess.PIPE, timeout=10)
    if no_prc:
        require(run.returncode == 2 and not run.stdout, "expected -ENOENT for BCAL alone")
        return
    require(run.returncode == 0 and len(run.stdout) == 73 * 4204, "unexpected PRC output")
    req = [run.stdout[i:i + 4204] for i in range(0, len(run.stdout), 4204)]
    require([struct.unpack_from("<I", r, 8)[0] for r in req] == [5] + [3] * 72,
            "unexpected block types")
    return req


def check(exe, a, b):
    diff = compare(a, b)
    require(diff["left"]["kind"] == diff["right"]["kind"] == "BCAL-only" and
            diff["identical_prefix_and_pad"] and diff["identical_s1_s2"] and
            not diff["left"]["all_offsets_zero"] and diff["right"]["all_offsets_zero"],
            "expected an original and a zero-offset mini pair with all other bytes preserved")
    for mini in (a, b):
        requests(exe, mini, no_prc=True)
    base = requests(exe, fixture(a))
    require(requests(exe, fixture(b)) == base == requests(exe, fixture(a)),
            "BCAL affected PRC requests")
    control = requests(exe, fixture(a, changed=True))
    require([i for i, (x, y) in enumerate(zip(base, control)) if x != y] == [36] and
            sum(x != y for x, y in zip(base[36], control[36])) == 1,
            "positive control: expected exactly one changed LUT byte")
    print("PASS A/B/A: 73 identical PRC requests (block 5 x 1, block 3 x 72), 0 BCAL requests")
    print("PASS mini A and B: -ENOENT; synthetic PRC control: 1 byte in LUT #36")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="aurora22 drivers/gpu/drm/apple directory")
    parser.add_argument("--pair", type=Path, help="optional existing local A/B mini directory")
    args = parser.parse_args()
    require(sys.byteorder == "little", "requires a little-endian host")
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "parser"
        build(args.source, exe)
        print("Synthetic BCAL and synthetic PRC")
        check(exe, *synthetic_pair())
        if args.pair:
            print("Saved BCAL pair and synthetic PRC")
            check(exe, read_blob(args.pair / "A-original.adcl"),
                  read_blob(args.pair / "B-s3-s6-zero.adcl"))


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.SubprocessError) as exc:
        raise SystemExit(f"Cannot run check ({type(exc).__name__})") from None
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
