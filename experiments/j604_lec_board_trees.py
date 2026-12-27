"""Check public M4 Mac device-tree references and display range descriptions.

Only --apple fetches the five pinned DeviceTree members. No live registry,
factory store, panel access or restore action.
"""
import argparse
import ctypes as ct
from hashlib import sha256
from pathlib import Path
import re
from struct import iter_unpack, unpack_from

from j604_lec_host_names import URL
from pza_external import apple_member

# Only the regular DeviceTree members, matched to the 26D5036g manifest.
# A restore entry pointing at the same path is not another verified input.
TREES = {
    "j604ap": (25525776872, 55251, 55504, "0xb026582",
               "64e57a57ea7383b2b200c6a9f620bacb65b2c3b65728a114f5d9ec5027d8a14e",
               "5df3b0591d82642e4425ff9754d2082c241ea930ceaf30ac2a4c2100e7358ada"),
    "j614cap": (25525882126, 66922, 67509, "0x6478950c",
               "daf447d4a085a58d68484d0c46d2849b7f411393999057d1eb87f7a76143bc11",
               "9b9358b559744969831b45b3af0b2b66668c58d8fd49ece32710aa4cc9912157"),
    "j614sap": (25525949120, 64997, 65617, "0x578695eb",
               "622e45ea8b081359dbeabbac4dfe86a2efaa8b0c4bf72c2e7b7c5c57d8c1e273",
               "ed618965b4194be1db1edc5199f518cb722effbcfadb1cbe475da29153a441fd"),
    "j616cap": (25526064226, 66895, 67509, "0xabd6f8cc",
               "915eb2a731e1936e14161178ef873702d549333f88ff56455e050c001eff1859",
               "7283e06c6ef088ae4179fa1f1263996a3459e798399b7fa0b85b58e61a491e65"),
    "j616sap": (25526131193, 64969, 65619, "0xcd0de0eb",
               "9ba176296eb33af554999bf52ed2459435415f4e1fa26e61c128293399bf8933",
               "26fc677daa345f765c45015e25bc7549f0d8f5e2beb2cabaad4049ca3b31bd4f"),
}
ROOT = "/device-tree/"
EXPECTED = {
    ("arm-io/bluetooth", "bluetooth-taurus-calibration"): b"syscfg/BCAL\0",
    ("backlight", "backlight-calibration"): b"syscfg/BLCl/0x10,zeroes/0x10\0",
    ("product", "display-backlight-compensation"): b"syscfg/DBCl\0",
}
TARGET = re.compile(r"pza|blm|pcc2d|(?:^|[-_])lec(?:[-_]|$)|2d-bl|local-dimm", re.I)


def expand(board, raw):
    *_, before, after = TREES[board]
    if sha256(raw).hexdigest() == after:
        return raw
    assert sha256(raw).hexdigest() == before
    start, end = raw.index(b"bvx2"), raw.rindex(b"bvx$")+4
    out = ct.create_string_buffer(524288)
    decode = ct.CDLL("/usr/lib/libcompression.dylib").compression_decode_buffer
    decode.restype = ct.c_size_t
    decode.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_size_t,
                       ct.c_void_p, ct.c_int]
    n = decode(out, len(out), raw[start:end], end-start, None, 0x801)
    data = out.raw[:n]
    assert sha256(data).hexdigest() == after
    return data


def nodes(data):
    # Several siblings share the same name. Preserve every occurrence.
    rows = []

    def visit(pos, parent):
        count, children = unpack_from("<II", data, pos)
        pos += 8
        fields = {}
        assert 0 < count <= 4000 and children <= 4000
        for _ in range(count):
            label, meta = unpack_from("<32sI", data, pos)
            size = meta & 0xffffff
            pos += 36
            key = label.rstrip(b"\0").decode("ascii")
            assert size <= len(data)-pos and key not in fields
            fields[key] = data[pos:pos+size]
            pos += (size+3) & ~3
        path = parent + "/" + fields["name"].split(b"\0", 1)[0].decode()
        rows.append((path, fields))
        for _ in range(children):
            pos = visit(pos, path)
        return pos

    assert visit(0, "") == len(data)
    return rows


def audit(board, raw):
    data = expand(board, raw)
    rows = nodes(data)
    base = board == "j604ap"
    total = len(rows), sum(len(fields) for _, fields in rows)
    assert total == ((503, 5754) if base else (555, 6888) if board.endswith("cap")
                     else (547, 6703))
    found = []
    for path, fields in rows:
        for key, value in fields.items():
            assert not TARGET.search(key)
            if re.search(rb"syscfg/(?:BCAL|BLCl|DBCl)", value):
                found.append(((path.removeprefix(ROOT), key), value))
    assert len(found) == len(EXPECTED) and dict(found) == EXPECTED
    assert data.count(b"syscfg/BCAL") == 1
    disp, = (fields for path, fields in rows if path == ROOT+"arm-io/disp0")
    assert len(disp) == (22 if base else 28) and "reg-names" not in disp
    sizes = [n for _, n in iter_unpack("<QQ", disp["reg"])]
    assert sizes == [0xc20000 if base else 0x4000000, 0x10000, 0x4000, 0x800000, 0xbc000]
    update = disp["function-pcc_update"]
    assert len(update) == 8 and update[4:] == b"UCCP"
    ref, = ((p, f) for p, f in rows if f.get("AAPL,phandle") == update[:4])
    assert ref[0] == ROOT+"backlight"
    assert [unpack_from("<I", ref[1][k])[0] for k in ("pcc-table", "pcc-ramp-time")] == [6, 131072]
    print(board, *total, "nodes/properties. Five display ranges. PCCU -> backlight. BCAL -> Bluetooth.")


def main():
    if not __debug__:
        raise ValueError("use assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--apple", action="store_true", help="public 26D5036g in memory")
    group.add_argument("--files", type=Path, help="directory of DeviceTree.*.im4p or decoded trees")
    args = parser.parse_args()
    for board, (start, length, size, crc, pin, _) in TREES.items():
        if args.apple:
            raw = apple_member(dict(url=URL, range_start=start, compression=8, length=length,
                                    size=size, crc32=crc, raw_sha256=pin))
        else:
            raw = (args.files / f"DeviceTree.{board}.im4p").read_bytes()
        audit(board, raw)


if __name__ == "__main__":
    main()
