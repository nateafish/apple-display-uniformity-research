"""Read J604 calibration files or macOS boot metadata. No device or file writes."""
import argparse
from collections import Counter
import json
from pathlib import Path
import plistlib
import struct
import subprocess
import sys

CAP = 8 * 1024**2
GRID = 36 * 56


def require(condition, description):
    if not condition:
        raise ValueError(description)


def read_blob(path):
    with path.open("rb") as f:
        data = f.read(CAP + 1)
    require(len(data) <= CAP, "file exceeds size limit")
    return data


def inspect_adcl(data):
    """Validate one complete v3 ADCL or a single-BCAL lab sample, not its origin."""
    def block(i):
        require(i + 12 <= len(data), "truncated header")
        tag, ver, words = struct.unpack_from("<4sII", data, i)
        end = i + 4 * words
        require(words >= 3 and end <= len(data), "invalid block size")
        return tag[::-1], ver, end

    require(len(data) <= CAP and block(0) == (b"ADCL", 3 << 16, len(data)),
            "expected an unwrapped ADCL v3")
    counts = Counter()
    versions = {b"BCAL": 1, b" PRC": 2, b"PSFM": 2, b"PSFA": 4}
    pos = 12
    while pos < len(data):
        tag, ver, end = block(pos)
        require(tag in versions and ver == versions[tag] << 16, "unknown section/version")
        counts[tag] += 1
        require(sum(counts.values()) <= 75, "too many sections")
        if tag == b"BCAL":
            body = data[pos+12:end]
        pos = end
    mini = counts == {b"BCAL": 1}
    require(mini or counts == {b"BCAL": 1, b" PRC": 72, b"PSFM": 1, b"PSFA": 1},
            "unexpected section counts")
    require(len(body) == 24424 and body[214:217] == bytes([4, 1, 2]) and body[-1] == 0,
            "unexpected BCAL geometry")
    axes = struct.unpack_from("<7H", body, 217)
    require(all(axes[i] < axes[i+1] for i in (0, 1, 2, 5)), "invalid axis order")
    grid = list(struct.iter_unpack("<6h", body[231:-1]))
    require(len(grid) == GRID, "unexpected zone count")
    n = [sum(row[k] != 0 for row in grid) for k in range(2, 6)]
    return body, dict(kind="BCAL-only" if mini else "full", adcl_bytes=len(data),
                      bcal_body_bytes=len(body), zones=len(grid), nonzero_s3_s6=n,
                      zones_with_offsets=sum(any(row[2:]) for row in grid),
                      all_offsets_zero=not any(n))


def compare(left, right):
    a, sa = inspect_adcl(left)
    b, sb = inspect_adcl(right)
    return dict(left=sa, right=sb, identical_adcl=left == right, identical_bcal=a == b,
                identical_prefix_and_pad=a[:231] == b[:231] and a[-1:] == b[-1:],
                identical_s1_s2=all(a[i:i+4] == b[i:i+4] for i in range(231, len(a)-1, 12)),
                bcal_bytes_changed=sum(x != y for x, y in zip(a, b)))


def boot_metadata(node):
    out = {}
    # Look up the class afresh in each list. Only return display-specific entries.
    for name, key, value in (
        ("early_status", "syscfg-erly-kbgs-data-class", "syscfg-erly-kbgs-load-status"),
        ("provider", "syscfg-keybag-ids", "syscfg-keybag-ids-providers"),
    ):
        labels, values = node.get(key), node.get(value)
        require(isinstance(labels, bytes) and isinstance(values, bytes) and
                len(labels) == len(values) and len(labels) % 4 == 0, "missing or uneven arrays")
        out[name] = {}
        for tag in ("ADCL", "dCfg"):
            slots = [i for i in range(0, len(labels), 4) if labels[i:i+4] == tag.encode()[::-1]]
            require(len(slots) == 1, "missing or ambiguous display tag")
            i, = slots
            out[name][tag] = dict(slot=i//4, value=struct.unpack_from("<I", values, i)[0])
    for action in ("allowed", "used"):
        data = node.get("syscfg-keybag-fallback-" + action)
        if isinstance(data, bytes):
            out[action] = dict(exported_bytes=len(data), visible_adcl_tag=any(
                data[i:i+4] == b"LCDA" for i in range(0, len(data), 4)))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", type=Path, metavar="ADCL")
    parser.add_argument("--mac", action="store_true", help="inspect the matching macOS cache and boot metadata")
    args = parser.parse_args()
    if not 1 <= len(args.files) + int(args.mac) <= 2:
        parser.error("specify one or two sources including --mac if applicable")
    blobs, result = [], {}
    if args.mac:
        if sys.platform != "darwin":
            parser.error("--mac requires macOS and the repository Python environment")
        from factory_bcal import local_record, payload
        blobs.append(payload(local_record()[0]))
        node, = plistlib.loads(subprocess.check_output(
            ["/usr/sbin/ioreg", "-p", "IODeviceTree", "-r", "-n", "chosen", "-d", "1", "-al"]))
        result["display_boot"] = boot_metadata(node)
    blobs.extend(read_blob(p) for p in args.files)
    result["files"] = inspect_adcl(blobs[0])[1] if len(blobs) == 1 else compare(*blobs)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Cannot verify input ({type(exc).__name__})") from None
