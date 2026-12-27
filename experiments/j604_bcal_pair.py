"""Prepare paired, panel-specific BCAL samples locally. No display writes.

The two files contain just a minimal ADCL and one BCAL record, without a
transport envelope. They are NOT factory replacements or restore images.
"""
import argparse
import os
import struct
import tempfile
from pathlib import Path

from factory_bcal import COLS, ROWS, bcal, check, local_record, payload, split_adcl

BASE = Path.home() / "Library/Application Support/J604-BCAL-Lab"


def compare(original, candidate):
    start = 24 + 231
    check(len(original) == len(candidate) == 24448, "Unexpected record size")
    check(original[:start] == candidate[:start] and original[-1:] == candidate[-1:],
          "Header, axes or padding changed")
    count = pairs = 0
    for i in range(ROWS * COLS):
        offset = start + i * 12
        before = struct.unpack_from("<6h", original, offset)
        after = struct.unpack_from("<6h", candidate, offset)
        check(after[:2] == before[:2] and after[2:] == (0, 0, 0, 0), "Bad sample change")
        count += sum(v != 0 for v in before[2:])
        pairs += int(any(before[2:4])) + int(any(before[4:]))
    check(count > 0, "No active offset samples")
    return count, pairs


def make_pair():
    full = payload(local_record()[0])
    body, = split_adcl(full)[b"BCAL"]
    grid, pos = bcal(body)
    check(pos == 231 and len(body) == 24424 and full[12:16] == b'LACB'
          and full[24:24+len(body)] == body, "Unexpected BCAL layout")
    mini = bytearray(full[:24+len(body)])
    struct.pack_into("<I", mini, 8, len(mini)//4)
    check(struct.unpack_from("<I", mini, 20)[0]*4 == len(mini)-12, "Child length")
    candidate = mini.copy()
    grid[:, :, 2:] = 0
    candidate[24+pos:-1] = grid.astype("<i2").tobytes()
    compare(mini, candidate)
    return bytes(mini), bytes(candidate)


def save(a, b):
    BASE.mkdir(mode=0o700, exist_ok=True)
    check(not BASE.is_symlink() and BASE.stat().st_uid == os.getuid()
          and BASE.stat().st_mode & 0o077 == 0, "Expected private local directory")
    root = Path(tempfile.mkdtemp(prefix="pair-", dir=BASE))
    files = [root / "A-original.adcl", root / "B-s3-s6-zero.adcl"]
    for path, data in zip(files, (a, b)):
        with path.open('xb') as f:
            f.write(data)
        check(path.read_bytes() == data, "Readback failed")
    compare(*(f.read_bytes() for f in files))
    print("Private local copies:", root)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save-local", action="store_true")
    args = parser.parse_args()
    a, b = make_pair()
    count, pairs = compare(a, b)
    print(f"{ROWS*COLS} zones, {len(a)} bytes each, {count} changed samples, {pairs} changed pairs")
    if args.save_local:
        os.umask(0o077)
        save(a, b)
