"""Search for a named, separate BLM configuration in Apple restore images.

Use already unpacked, hash-matched files or fetch just the selected IPSW
members. No kernel, driver or firmware image is executed or installed.
"""

import argparse
import ctypes as ct
import hashlib
import json
import re
import struct
import subprocess
import zlib
from pathlib import Path

from pza_tunables import (
    CTRL,
    LIMIT,
    SLOTS,
    check,
    destinations,
    im,
    segments,
    symbols,
    where,
)

ROOT = Path(__file__).parent
SOURCES = json.loads((ROOT / "pza_host_sources.json").read_text())
URLS = {
    k.split("-")[0]: x["url"]
    for k, x in json.loads((ROOT / "pza_sources.json").read_text()).items()
}


def fetch(key):
    url = URLS[key.split("-")[0]]
    pos, n, size, crc, _ = SOURCES[key]
    check(
        url.startswith("https://updates.cdn-apple.com/")
        and 0 < n < 36000000
        and 0 < size < 36000000,
        "restore member",
    )
    chunks = []
    for start in range(pos, pos + n, 4194304):
        stop = min(start + 4194304, pos + n)
        raw = subprocess.check_output(
            [
                "curl",
                "-q",
                "--proto",
                "=https",
                "-fsS",
                "--retry",
                "2",
                "--max-time",
                "70",
                "--max-filesize",
                str(stop - start),
                "--range",
                f"{start}-{stop - 1}",
                url,
            ]
        )
        check(len(raw) == stop - start, "short range")
        chunks.append(raw)
    dec = zlib.decompressobj(-15)
    buf = dec.decompress(b"".join(chunks), size + 1)
    check(
        dec.eof
        and not dec.unused_data
        and len(buf) == size
        and hex(zlib.crc32(buf)) == crc,
        "IPSW member",
    )
    start, stop = buf.index(b"bvx2"), buf.rindex(b"bvx$") + 4
    check(0 < start < 512 and start < stop, "LZFSE framing")
    decode = ct.CDLL("/usr/lib/libcompression.dylib").compression_decode_buffer
    decode.restype = ct.c_size_t
    decode.argtypes = [
        ct.c_void_p,
        ct.c_size_t,
        ct.c_void_p,
        ct.c_size_t,
        ct.c_void_p,
        ct.c_int,
    ]
    out = ct.create_string_buffer(150 * 1024**2)
    m = decode(out, len(out), buf[start:stop], stop - start, None, 0x801)
    check(0 < m < len(out), "restore file length")
    return out.raw[:m]


def fields(data):
    ranges = segments(data)
    values = {}
    for target, kind, a in symbols(data):
        if "write_tunables" in kind:
            for dest, src in destinations(a, data, ranges):
                v = struct.unpack_from("<I", data, where(src, 4, ranges))[0]
                check((target, dest) not in values, "repeated field")
                values[target, dest] = v
    return values


def summary(data, reference):
    drivers = sorted(
        {
            m[0].decode()
            for m in re.finditer(
                rb"com\.apple\.driver\.AppleMobileDisp[0-9A-Z]+-DCP", data
            )
        }
    )
    flags = sorted(
        {
            m[0].decode()
            for m in re.finditer(rb"iomfb_RuntimeProperty_\w+", data)
            if re.search(rb"blm|bcal|pza|pcc2d|zone|bcon", m[0], re.I)
        }
    )
    result = {
        "display_drivers": drivers,
        "named_pcc_blm_refs": data.count(b"pcc_pcc_blm"),
        "matching_property_keys": flags,
    }
    if b"DispTarget604" in data and b"pcc_pcc_blm" in data:
        v = fields(data)
        check(len(v) == 33, "expected target groups")
        result.update(
            target_destinations={
                t: len([p for k, p in v if k == t])
                for t in sorted(set(t for t, p in v))
            },
            different_destinations=len(set(v) ^ set(reference)),
            different_values=sum(v[k] != reference[k] for k in set(v) & set(reference)),
            bcal_destinations=sorted(
                {
                    hex(p)
                    for t, p in v
                    if p in SLOTS or p in (CTRL, LIMIT) or 0x6B44C8 <= p <= 0x6B4548
                }
            ),
        )
    return result


def main():
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--images", type=Path)
    source.add_argument(
        "--apple",
        action="store_true",
        help="read six kernelcache.release.* members via byte ranges",
    )
    options = parser.parse_args()
    local = bytes(im)
    reference = fields(local)
    rows = {"26D5036g-staged": summary(local, reference)}
    for key, spec in SOURCES.items():
        data = fetch(key) if options.apple else (options.images / key).read_bytes()
        check(hashlib.sha256(data).hexdigest() == spec[4], "unexpected host image")
        rows[key] = summary(data, reference)
        del data
    print(json.dumps(rows, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
