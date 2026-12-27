"""Compare M4 Mac release/restore BCAL writers in one public 26D5036g archive.

Synthetic display dimensions and attachments. Private RAM only, no device,
restore, host call, firmware edit, system service or calibration file.
"""
import argparse
from collections import Counter
from hashlib import sha256, sha384
import json
from pathlib import Path
import plistlib
from struct import iter_unpack, pack, unpack_from

import unicorn as uc

from bcal_isolation import (ALLOC, BANK, DATA, LENGTH, META, N, OBJ, OUTPUT, STREAM,
                            WORK, X, get, put)
from j604_lec_board_trees import TREES
from j604_lec_dcp_family import scan, verify
from j604_lec_embedded_maps import BLM, LEC, programs
from j604_lec_point_counts import SEED, early, specimen
from j604_lec_target_dicts import scan as check_dicts
from j604_linux_output_reload import LUS, SHARED, assume
from j604_lus_replay import PC, Sandbox
from pza_external import apple_member, normalized

PUBLIC = json.loads(Path(__file__).with_name("pza_lec_sources.json").read_text())
PREFIX = "Mac-26D5036g-"
MANIFEST = PUBLIC[PREFIX+"BuildManifest.plist"]
# Code positions below are measured from the inner image, after the 4096 byte header.
# The shifts for configuration, receiver and capacity query are different.
SITES = {
    "t8132dcp.im4p": (0, 0x2D7C4C, 0x1A3AA8),
    "t604xdcp.im4p": (-0x4C12C, 0x28BC50, 0x18C13C),
    "t8132dcp_restore.im4p": (-0x2A98, 0x2D4C54, 0x1A3B98),
    "t604xdcp_restore.im4p": (-0x4E618, 0x289204, 0x18C1BC),
}
MEMBERS = {
    "t604xdcp.im4p": (26168003003, 3853133, 3854362, "0x5ed714d0",
        "f11c87b34dfd4369cc74132f4e25a07817fb3244969084b54c5fede0eb8118a1",
        "cb61d25afedcf017610556f3fad0d1bdfc6ad9ae0b6c5ad633459f8e440e0562"),
    "t604xdcp_restore.im4p": (26171856200, 3854540, 3855459, "0xaccc7bfa",
        "87b575df76799a94cfd917afe1e5c8671e43de356f51b649172f059d5020bd3a",
        "27c8746021edbafc9fa73d9e362e1c89e62ee734065d815e01ab7fa3018c0fd8"),
}


def source(name):
    if name in MEMBERS:
        start, length, size, crc, raw, after = MEMBERS[name]
        return dict(url=MANIFEST["url"], member="Firmware/dcp/"+name, range_start=start,
                    length=length, size=size, compression=8, crc32=crc, raw_sha256=raw, sha256=after)
    return PUBLIC[PREFIX+name]


def images(index, members):
    assert sha256(index).hexdigest() == MANIFEST["sha256"]
    manifest = plistlib.loads(index)
    assert manifest["ProductBuildVersion"] == "26D5036g"
    for board in TREES:
        entries = [d["Manifest"] for d in manifest["BuildIdentities"]
                   if d["Info"]["DeviceClass"] == board and "DCP" in d["Manifest"]]
        assert len(entries) == 2
        base = "t8132dcp" if board == "j604ap" else "t604xdcp"
        for entry in entries:
            for tag, suffix in (("DCP", ""), ("RestoreDCP", "_restore")):
                name = base+suffix+".im4p"
                assert entry[tag]["Info"]["Path"] == source(name)["member"]
                # Only the normal DCP manifest digest matches the bare file.
                match = sha384(members[name]).digest() == entry[tag]["Digest"]
                assert match == (tag == "DCP")
    result = {}
    for name in SITES:
        pin = source(name)
        assert sha256(members[name]).hexdigest() == pin["raw_sha256"]
        result[name] = normalized(members[name])
        assert sha256(result[name]).hexdigest() == pin["sha256"]
    return result


def blm(raw, rows):
    (_, _, _, n, gap, body), = [r for r in rows if r[2] == BLM]
    assert (n, gap, len(body)) == (980, 44, 32818)
    start = end = raw.index(body)
    pos = raw.index(pack("<III", start-4096, 0x400000, n))
    expected = [(0x400000, 980), (0, 44), (0x200000, 31838), (0x400000, 1204),
                (0, 2), (0x400000, 60), (0, 26272), (0x500000, 400)]
    for i, want in enumerate(expected):
        src, kind, size, tail = unpack_from("<4I", raw, pos+16*i)
        assert (kind, size) == want and tail == 0
        if kind:
            assert src+4096 == end
            end += size
        else:
            assert src == 0
    assert end-start == 34482
    return raw[start:end]


def replay(code, sites, samples, geometry=(36, 56)):
    shift, receive, capacity = sites
    r = Sandbox(code)
    m = r.m
    for addr, n in ((BANK, LENGTH), (SHARED, 0x12000), (LUS, 0x80000)):
        m.mem_map(addr, n, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    assert geometry[0] in (36, 40) and geometry[1] in (56, 64)
    total = geometry[0]*geometry[1]
    put(m, OBJ+0x2485C, "II", *geometry)
    put(m, OBJ+0x2486C, "I", 2800)
    put(m, OBJ+0x68, "Q", META)
    put(m, META+0x28, "I", SHARED-OUTPUT)
    put(m, OBJ+8, "Q", META)
    put(m, META, "Q", META+0x1000)
    put(m, STREAM, "Q", OUTPUT)

    def reply(cpu, pc, *_):
        assert cpu.reg_read(X+21) == STREAM and get(cpu, STREAM+8, "II") == (0, 0)
        start = cpu.reg_read(X+8)+cpu.reg_read(X+1)
        cpu.reg_write(X+22, start)
        cpu.reg_write(X+23, cpu.reg_read(X+2))
        cpu.reg_write(X+19, start+4*cpu.reg_read(X+3))
        cpu.reg_write(X, 0x7B6000)
        cpu.reg_write(PC, pc+40)

    r.at(capacity, reply)
    for pc, value in ((0x2C7A00, 1), (0x2C85C0, 3024), (0x2C85EC, 1964),
                      (0x2C8C9C, 0), (0x2C9A28, 1)):
        assume(r, pc+shift, value)
    if samples is not None:
        assert len(samples) == 12*total <= 32768
        # The helper constructs only a header. Its default is J604.
        # Supply the full synthetic count and the complete separate attachment.
        m.mem_write(DATA, early.descriptor(SEED, samples[:12*N], step=2048))
        put(m, DATA+0x118, "I", total)
        m.mem_write(ALLOC, samples)
        assert r.call(receive, OBJ, DATA, 0, 0, ALLOC, 32768) == 0
        assert get(m, OBJ+0x1C8, "IIB") == (len(samples), total, 1)
    else:
        assert get(m, OBJ+0x1D0, "B") == (0,)
    trace = []

    def record(cpu, access, addr, size, value, ctx):
        assert size == 4
        trace.append((addr-BANK, value & 0xffffffff))

    m.hook_add(uc.UC_HOOK_MEM_WRITE, record, begin=OUTPUT, end=SHARED+0x11fff)
    r.call(0x2C81D0+shift, OBJ, STREAM)
    if samples is not None:
        assert m.mem_read(WORK, len(samples)) == samples
    return trace


def verify_grid(reference, source_rows):
    expected = {}
    for i, row in enumerate(source_rows):
        expected[0xcb40+40*i] = row[0] | row[1] << 16
        expected.update({0xcb40+40*i+4*j: 0 for j in range(1, 10)})
        expected[0x4800+12*i] = row[2] | row[3] << 16
        expected[0x4804+12*i] = row[4] | row[5] << 16
        expected[0x4808+12*i] = 0
    assert len(expected) == 13*len(source_rows)
    assert [a for a, _ in reference if a in expected] == list(dict.fromkeys(
        a for a, _ in reference if a in expected))
    assert {a: v for a, v in reference if a in expected} == expected
    return expected.keys()


def contrast(reference, rows, mask):
    # Predict every different destination directly from the column number.
    changes = {}
    for i, row in enumerate(rows):
        for j, v in enumerate(row):
            if mask & (1 << j):
                addr = 0xcb40+40*i if j < 2 else 0x4800+12*i+4*((j-2)//2)
                changes[addr] = changes.get(addr, 0) | v << (16*(j % 2))
    assert len(changes) == len(rows)*sum(bool(mask & pair) for pair in (3, 12, 48))
    return [(a, v ^ changes.get(a, 0)) for a, v in reference]


def audit(decoded):
    anchor = decoded["t8132dcp.im4p"][4096:]
    expected = Counter(config=1, lac=1, row136=1, trials=392)
    samples = specimen(SEED)
    rows = list(iter_unpack("<6H", samples))
    assert len(rows) == N and all(0 < v < 4096 for row in rows for v in row)
    reference = replay(anchor, (0, 0x2D7C4C, 0x1A3AA8), samples)
    assert len(reference) == 34904
    assert [v for a, v in reference if a == 16] == [0x1103c]*2
    assert [v for a, v in reference if a == 0x2c4] == [20646]
    assert [v for a, v in reference if a == 0x4c8] == [0x020104]
    grid = verify_grid(reference, rows)
    arrays, embedded, blank = {}, set(), None
    for name, sites in SITES.items():
        raw = decoded[name]
        assert sha256(raw).hexdigest() == source(name)["sha256"]
        shift, receive, capacity = sites
        d = raw[4096:]
        for a, b, n in ((0x2D7C4C, receive, 44), (0x1A3AA8, capacity, 40),
                        (0x2C81D0, 0x2C81D0+shift, 40), (0x2C96A0, 0x2C96A0+shift, 740)):
            assert d.count(anchor[a:a+n]) == 1 and d[b:b+n] == anchor[a:a+n]
        _, _, _, hits, calls = scan(name, LEC, raw)
        assert len(hits) == 5 and hits[2][0] == 0x2c9560+shift
        assert verify(raw, LEC, hits, calls) == expected
        assert check_dicts(raw, True)["backlight"] == (1 if name.startswith("t8132") else 2)
        parts = list(programs(name, LEC, raw))
        arrays[name] = [body for *_, body in parts]
        embedded.add(blm(raw, parts))
        result = replay(d, sites, None)
        if blank is None:
            blank = result
        assert len(result) == 8531 and result == blank and not any(a in grid for a, _ in result)
        assert [v for a, v in result if a == 16] == [0x11000]*2
        assert [v for a, v in result if a == 0x2c4] == [13860]
        for mask in range(64):
            changed = bytearray(samples)
            for j in range(6):
                if mask & (1 << j):
                    for i in range(j*2, len(changed), 12):
                        changed[i:i+2] = b"\0\0"
            assert replay(d, sites, bytes(changed)) == contrast(reference, rows, mask)
        print(name, "392 field tests, 64 full configurations, 1 absent-BCAL control")
    for prefix in ("t8132dcp", "t604xdcp"):
        assert arrays[prefix+".im4p"] == arrays[prefix+"_restore.im4p"]
    assert len(embedded) == 1
    assert sorted(map(len, set(arrays["t8132dcp.im4p"]) & set(arrays["t604xdcp.im4p"]))) == [32818, 33510]
    print("All 34,482 BLM source bytes agree. Synthetic six-column masks match, no hardware modeled.")


def main():
    if not __debug__:
        raise ValueError("use assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--files", type=Path, help="extracted BuildManifest.plist and Firmware/dcp members")
    choice.add_argument("--apple", action="store_true", help="five public members in memory")
    args = parser.parse_args()

    def read(spec):
        return apple_member(spec) if args.apple else (args.files / spec["member"]).read_bytes()

    audit(images(read(MANIFEST), {name: read(source(name)) for name in SITES}))


if __name__ == "__main__":
    main()
