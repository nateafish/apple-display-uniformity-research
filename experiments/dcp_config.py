"""Read the pinned DCP configuration dictionary without loading the simulator."""

import struct

from factory_bcal import check


def tree(d, base):
    """Only the dictionary variants in this build. No general parser for untrusted data."""
    check(d[base : base + 4] == b"\xd3\0\0\0", "dictionary frame")
    items = []
    i = base + 4

    def parse():
        nonlocal i
        n = struct.unpack_from("<I", d, i)[0]
        i += 4
        tag, length = (n >> 24) & 127, n & 0xFFFFFF
        if tag == 12:
            return items[length]
        pos = len(items)
        items.append(None)
        if tag in (8, 9, 10):
            v = d[i : i + length]
            if tag == 8:
                v = v.rstrip(b"\0").decode()
            elif tag == 9:
                v = v.decode()
            i += (length + 3) & ~3
        elif tag == 11:
            v = bool(length)
        elif tag == 4:
            v = struct.unpack_from("<Q", d, i)[0]
            i += 8
        elif tag in (1, 2, 3):
            check(length < 2500, "collection size")
            v = (
                {parse(): parse() for _ in range(length)}
                if tag == 1
                else [parse() for _ in range(length)]
            )
        else:
            raise ValueError("unexpected dictionary tag")
        items[pos] = v
        return v

    x = parse()
    return i, x
