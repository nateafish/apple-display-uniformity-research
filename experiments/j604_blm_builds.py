"""J604 display processing comparison. Offline except explicit --apple download.

Compare stock DCP images in memory. Optional calibration replay uses private
Unicorn memory only. No real boot, display IPC, MMIO or per-panel output.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import struct

import numpy as np
import unicorn as uc
import unicorn.arm64_const as arm

from bcal_boot_order_static import DIGEST, code, dcp_file
from bcal_isolation import (
    ALLOC, BANK, DATA, GROUPS, LENGTH, META, N, OBJ, OUTPUT, SIZE, STACK, STREAM,
    WORK, X, expected, get, put, run,
)

REFERENCE = "52a66f510d003b89428a40ac173e0a3319fd55dafc0eed65386ba39aff095f40"
MEMBER = {
    "url": "https://updates.cdn-apple.com/2026FallFCS/c9671975-52db-4fb5-9af2-00217169ba8d/UniversalMac_27.2_26B123_Restore.ipsw",
    "range_start": 24739200705, "length": 4153859,
    "crc32": "0x83cc9b49", "im4p_size": 4155367,
}


def m3(d, table):
    segments = []
    for pos in range(table, table + 128, 16):
        src, dst, size = struct.unpack_from("<III", d, pos)
        if dst:
            segments.append((dst, d[src:src + size]))
    assert [len(b) for _, b in segments] == [980, 31838, 1204, 60, 400]
    return segments


def receiver(old, new):
    # Compare every instruction. For differing literal loads check register
    # identity and actual zero-terminated string, not just the relocation type.
    delta = 0x4490
    lo, hi = 0x2D7C4C, 0x2D812C
    a, b = code(old, lo-delta, hi-delta), code(new, lo, hi)
    changed = Counter()
    pages = {}
    for p, (op, args) in b.items():
        q = p - delta
        prev, before = a[q]
        assert op == prev
        if old[q:q+4] != new[p:p+4]:
            changed[op] += 1
        if op == "adrp":
            reg, page = args.split(", #")
            r, prior = before.split(", #")
            assert r == reg and reg in ("x1", "x3", "x8")
            pages[reg] = (p, int(prior, 0), int(page, 0))
        elif op == "add" and before != args:
            op1, dst = args.split(", #")
            op2, src = before.split(", #")
            reg = op1.split(",")[0]
            assert op1 == op2 == f"{reg}, {reg}"
            at, old_page, new_page = pages.pop(reg)
            assert 0 < p-at <= 24
            left = old_page + int(src, 0)
            right = new_page + int(dst, 0)
            literal = new[right:new.index(b"\0", right)]
            assert literal and old[left:old.index(b"\0", left)] == literal
            assert literal.startswith((b"%s:", b"set_bl_calib_data", b"UPBlock_PCC2DBlm"))
        elif op == "bl":
            assert (p, before, args) in (
                (0x2D7F20, "#0x30858", "#0x30938"), (0x2D8104, "#0x59fc", "#0x59fc"))
        else:
            assert old[q:q+4] == new[p:p+4]
    assert not pages and changed == {"add": 27, "adrp": 18, "bl": 2}
    return {"instructions": len(b), "different_encodings": dict(changed)}


def replay(d, old, pair):
    # Start at the BCAL child. Model a successful allocation and mapping.
    # No execution of the manager, AP transport, real M3 or screen power path.
    parser, allocation, dispatch = ((0x1B6278, 0x1B6544, 0x1B6584) if old else
                                    (0x1B7304, 0x1B75D0, 0x1B7610))
    delta = 0x4490 if old else 0
    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    m.ctl_set_cpu_model(arm.UC_CPU_ARM64_MAX)
    m.mem_map(0, len(d), uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(0, d)
    for p, n in ((OBJ, 0x30000), (META, 0x60000), (BANK, LENGTH), (OUTPUT+0x7A4000, 0x12000)):
        m.mem_map(p, n, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    put(m, OBJ+0x2485C, "II", 36, 56)
    put(m, OBJ+0x2486C, "I", 2800)
    put(m, OBJ+0x68, "Q", META)
    put(m, STREAM, "Q", OUTPUT)
    outputs = []
    for blob in (pair[0], pair[1], pair[0]):
        child = blob[12:]
        samples = child[12+231:-1]  # Child header, J604 v1 fields, one pad byte.
        assert len(samples) == SIZE
        m.mem_write(DATA, child)
        m.mem_write(ALLOC, bytes(32768))
        put(m, META+0x18, "QQ", DATA+12, len(child)-12)
        run(m, parser, allocation, sp=STACK, x0=META, x1=DATA)
        assert m.reg_read(X) == 32768
        run(m, allocation+4, dispatch, x0=ALLOC)
        header = m.reg_read(X+1)
        assert (m.reg_read(X), m.reg_read(X+2)) == (47, 288)
        assert get(m, header+0x10C, "IQI") == (32768, ALLOC, N)
        run(m, 0x2D7C4C-delta, 0x2D7F28-delta, sp=STACK-4096,
            x0=OBJ, x1=header, x2=0, x3=0, x4=ALLOC, x5=32768)
        assert m.reg_read(X+8) == 0 and get(m, OBJ+0x1D0, "B") == (1,)
        assert m.mem_read(WORK, SIZE) == samples
        put(m, META+0x28, "I", 0x7A4000)
        m.mem_write(BANK, b"\xa5"*LENGTH)
        run(m, 0x2C824C-delta, 0x2C8358-delta, sp=STACK, x0=OBJ, x1=STREAM)
        assert m.reg_read(X+21) == 0x1103C
        run(m, 0x2C8DA0-delta, 0x2C99D8-delta, sp=STACK, x0=OBJ, x1=STREAM)
        assert get(m, BANK+0x2C4, "I") == (20646,)
        grid = np.frombuffer(samples, "<i2").reshape(N, 6)
        groups = []
        for offset, stride, first, last, bits in GROUPS:
            raw = bytes(m.mem_read(BANK+offset, 4*N*stride))
            assert raw == expected(grid[:, first:last], bits, stride).tobytes()
            groups.append(raw)
        outputs.append(groups)
    assert outputs[0] == outputs[2] and outputs[0][0] == outputs[1][0]
    assert outputs[0][1] != outputs[1][1] and not any(outputs[1][1])
    return outputs


def compare(old_raw, new_raw, local=False):
    assert sha256(old_raw).hexdigest() == REFERENCE and sha256(new_raw).hexdigest() == DIGEST
    a, b = old_raw[4096:], new_raw[4096:]
    assert m3(a, 0x874BD8) == m3(b, 0x879FB8)
    assert a[0x2C4910:0x2C5550] == b[0x2C8DA0:0x2C99E0]
    result = {"builds": ["26B123", "26D5036l"], "BLM_M3_equal_bytes": 34482,
              "packer_equal_bytes": 3136, "receiver": receiver(a, b), "replay": None}
    if local:
        from j604_bcal_pair import make_pair
        pair = make_pair()
        assert replay(a, True, pair) == replay(b, False, pair)
        result["replay"] = {"order": "A-B-A", "equal_packed_groups": True, "zones": N,
                            "unchanged_S1_S2": True, "zeroed_S3_S6": True, "full_scale": 20646}
    return result


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--image", type=Path, help="Decoded 26B123 DCP including outer header")
    src.add_argument("--apple", action="store_true", help="Download only the compressed DCP member")
    parser.add_argument("--local-pair", action="store_true", help="Replay panel records in RAM")
    args = parser.parse_args()
    if args.apple:
        from pza_generations import fetch
        old = fetch(MEMBER)
    else:
        old = args.image.read_bytes()
    current = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    print(json.dumps(compare(old, current, args.local_pair), indent=2))
