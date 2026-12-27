"""Check named backlight keys in framed configuration dictionaries, offline."""
from collections import Counter
import re
from struct import unpack_from

from dcp_config import tree
from j604_lec_register_sources import LEC, run

FRAME = re.compile(rb"\xd3\0\0\0...\x81", re.S)
SIGNALS = {"fsync", "lsync", "spi-cs"}
LIMITS = {"max_system_brightness", "min_system_brightness"}
POWER = {"backlight-enable", "backlight-pmic-enable"}
TARGET = re.compile(r"pza|blm|pcc2d|(?:^|[-_])lec(?:[-_]|$)|2d-bl|local-dimm"
                    r"|uniform|current|pwm|zone|calib", re.I)


def keys(obj, path=()):
    if isinstance(obj, dict):
        for key, val in obj.items():
            yield path+(key,), val
            yield from keys(val, path+(key,))
    elif isinstance(obj, list):
        for val in obj:
            yield from keys(val, path)


def checked(frame, same):
    power = {"bcon-enable"} if "bcon-enable" in frame else POWER
    assert set(frame) == SIGNALS | LIMITS | power
    if same:
        assert power == POWER
    for k in SIGNALS:
        assert set(frame[k]) == {"index", "on", "off"}
    for k in power:
        assert set(frame[k]) == {"key", "on", "off"}
    for k in LIMITS:
        assert isinstance(frame[k], int)
    return power == POWER


def scan(raw, same):
    counts = Counter()
    assert b"pcc-table" not in raw and b"pcc-ramp-time" not in raw
    for match in FRAME.finditer(raw):
        base = match.start()
        end, table = tree(raw, base)
        assert base < end <= len(raw) and isinstance(table, dict) and table
        assert len(table) == unpack_from("<I", raw, base+4)[0] & 0xffffff
        counts["frames"] += 1
        for path, val in keys(table):
            label = path[-1]
            assert not TARGET.search(label), path
            if "bypass" in label.lower():
                assert path == ("phy-ldo-bypass",)
            if re.search(r"(^|[-_])masks?($|[-_])", label, re.I):
                assert (path == ("telemetry-mapping", "masks") or
                        (not same and path == ("failsafe-stats", "categories", "mask")))
            if label == "twod-backlight":
                assert path == (label,)
                counts["backlight" if checked(val, same) else "bcon"] += 1
    assert counts["frames"] > 0
    return counts


def audit(items):
    total, same = Counter(), Counter()
    for _, ctrl, raw in items:
        counts = scan(raw, ctrl == LEC)
        total.update(counts)
        if ctrl == LEC:
            same.update(counts)
    staged = Counter(frames=13, backlight=1)
    both = Counter(frames=175, backlight=26, bcon=5)
    shared = Counter(frames=70, backlight=9)
    assert total == {1: staged, 21: both-staged, 22: both}[len(items)], total
    assert same == {1: staged, 21: shared-staged, 22: shared}[len(items)], same
    print(len(items), "DCP files", dict(total), "J604 layout", dict(same))


if __name__ == "__main__":
    run(audit, __doc__)
