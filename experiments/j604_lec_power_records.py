"""Synthetic AH + LTS report, DCP ring and block-58 print arguments.

Does not launch IOMFBDiagnose, call a display service or consume a real
record. Optionally check the local formatter with --host-only.
"""
from hashlib import sha256
from pathlib import Path
from struct import pack, unpack, unpack_from
import sys

from bcal_isolation import X, put, run, uc
from j604_lec_ah_report import (
    AH, CHECKS, CURRENT, GROUPS, LEVEL, OBJ, PAGE, PENDING, RAM, SHARED, STACK, STREAM,
    configuration, get, main, model, run_pair,
)
from j604_lec_register_sources import A64

RING, INDICES, OUT = OBJ+0x27f80, OBJ+0x2be00, OBJ+0x31000
SERIAL = RAM+0x85b8
MASK = 0xffffffff
FIRST = (7 << 32) - 4


def insert(grid, page):
    m = grid.m
    before, tail = get(m, INDICES, "2I")
    assert len(page) == 76 and unpack_from("<I", page, 72) == (1,)
    m.mem_write(SHARED+0x36b0, page)
    # Event 0x19 has w2=0. Retain the original stack arguments around
    # the unrelated reporting callback, which is not entered.
    grid.part(0x2cb368, 0x2cb540, x0=OBJ, x1=STREAM, x2=0, sp=STACK)
    assert get(m, SHARED+0x36f8, "I") == (0,)
    grid.part(0x2cb5b8, 0x2cb658)
    after = (before+1) % 500
    assert get(m, INDICES, "2I") == (after, (tail+int(after == tail)) % 500)
    words = unpack("<19I", page)
    ordered = tuple(words[i] for i in (2, 3, 0, 1, 4, 5, 17, 16))
    assert get(m, RING+before*32, "8I") == ordered
    return ordered


def collect(grid, expected):
    m = grid.m
    # Only the ring count, record packing and consumer index arithmetic.
    m.mem_write(OUT, bytes([0xa5])*16384)
    grid.part(0x2d4dbc, 0x2d4fcc, x0=OBJ, x4=OUT, x5=16384)
    assert get(m, OUT, "I") == (len(expected),)
    assert get(m, INDICES, "I") == get(m, INDICES+4, "I")
    for i, entry in enumerate(expected):
        assert get(m, OUT+4+28*i, "7I") == entry[:7]
    assert m.mem_read(OUT+4+28*len(expected), 16) == bytes([0xa5])*16


def audit(raw, vendor=None):
    o, blob = model(raw, vendor)
    g, m = o.grid, o.cpu
    cfg = configuration(g, blob, 3)
    assert RING+32*500 == INDICES and get(g.m, INDICES, "2I") == (0, 0)
    d = raw[4096:]
    event = 0x2ce6bc-g.shift
    ops = {p-event: (op, x) for p, _, op, x in A64.disasm_lite(d[event:event+64], event)}
    assert ops[0] == ("cmp", "w8, #0x19") and ops[56] == ("mov", "w2, wzr")
    assert ops[60] == ("bl", f"#{0x2cb344-g.shift:#x}")
    examples = []
    for a, b in ((LEVEL, CHECKS), (CHECKS, LEVEL), (CHECKS, GROUPS), (GROUPS, CHECKS)):
        page, _, (first, second) = run_pair(o, cfg, 3, 15, False, a, b)
        assert get(m, AH+0x3d0, "I") == (second[-1],)
        row = insert(g, page)
        assert (row[1], *row[4:6]) == first != second
        assert row[6:] == (0, 0) and get(m, SERIAL, "Q") == (1,)
        examples.append(row)
    assert len(set(r[0] for r in examples)) == 1
    collect(g, examples)
    collect(g, [])

    # Isolate the delivery counter from the number of tasks. No additional
    # LED output, LTS or AH task runs during this synthetic overflow test.
    put(m, SERIAL, "Q", FIRST)
    preserved = get(m, CURRENT, "4I")
    records = []
    for i in range(501):
        current = FIRST+i
        for pending, elapsed in ((1, 10), (0, 9), (0, 10)):
            o.put(PENDING, pending, 9)
            o.put(RAM+0x85c4, elapsed)
            o.go(0x780c)
            ok = int(not pending and elapsed > 9)
            assert get(m, SERIAL, "Q") == (current+ok,)
            assert get(m, PENDING, "I") == (pending or ok,)
            assert get(m, CURRENT, "4I") == preserved
        row = insert(g, bytes(m.mem_read(PAGE, 76)))
        assert row[6:] == (current & MASK, current >> 32)
        records.append(row)
    assert len(set(row[:6] for row in records)) == 1
    assert get(g.m, INDICES, "2I") == (5, 6)
    collect(g, records[-499:])
    collect(g, [])
    print("26B123" if vendor else "26D5036l",
          "4 mixed observations, 501 synthetic sends, 499 unread records.",
          "The block keeps the low half of the 64-bit delivery count.")


def host():
    data = Path("/usr/bin/IOMFBDiagnose").read_bytes()
    assert unpack_from(">2I", data) == (0xcafebabe, 2)
    versions = (
        (0x452c, 0x151c4, "c35ac02f3b1f5c9fe5fc88d4d6738bd5b8c996ce7bea85d0a976f6f6dab82003"),
        (0x450c, 0x150a4, "d1aaf27e2ede7455a0a492d234422ea38ecc3806aabc11e0a545f84d872ff5f2"),
    )
    for i, (begin, fmt, digest) in enumerate(versions):
        cpu, _, offset, size, _ = unpack_from(">5I", data, 8+i*20)
        code = data[offset:offset+size]
        assert cpu == 0x100000c and sha256(code).hexdigest() == digest
        string = code[fmt:code.index(b"\0", fmt)]
        assert string.startswith(b"packet_id[%d]") and string.count(b"%x") == 6
        fields = (b"current_ma", b"voltage_v", b"system_nits", b"azl",
                  b"max_zone_current", b"max_row_step_to_step_current")
        pos = [string.index(s) for s in fields]
        assert pos == sorted(pos)
        ops = {p-begin: (op, arg) for p, _, op, arg in A64.disasm_lite(
            code[begin-0x48:begin+0x60], begin-0x48)}
        assert ops[-0x34] == ("mov", "w1, #0x3a") and ops[0x5c][0] == "bl"
        m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        m.mem_map(0, 0x20000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.mem_write(0, code[:0x20000])
        m.mem_map(OBJ, 0x40000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        # Load the argument slots for the print call, never the call itself.
        for j in (0, 1, 498):
            words = (1024+j, 9, 4, 12, 2048, 286720, (FIRST+j) & MASK)
            m.mem_write(OUT+4+28*j, pack("<7I", *words))
            run(m, begin, begin+0x5c, x19=OUT, x21=j, sp=STACK)
            assert m.reg_read(X) == fmt
            assert get(m, STACK, "7Q") == (words[-1], *words[:6])
    print("Both local print loops: 7 words, index first, then six measurements.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    if sys.argv[1:] == ["--host-only"]:
        host()
    else:
        main(audit)
