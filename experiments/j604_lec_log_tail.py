"""AH output log tail in two isolated CPUs, without running a current request.

Forward a single synthetic word per frame store. No hardware, no real log
or change to a system setting. The two CPU steps do not establish timing.
"""
from itertools import product
from struct import pack

from bcal_isolation import ALLOC, META, OBJ, OUTPUT, STACK, STREAM, X, get, put, uc
from j604_lec_ah_records import POINTS, RECORDS, formats
from j604_lec_las_luts import Luts
from j604_lec_packet_lanes import CTRL, PORT, RAM, Lane
from j604_lec_writeback_rows import image, main
from j604_lec_zone_format import formatter

COUNTS = (0, 1, 335, 336, 337, 340, 341)


def log_transition(dcp, board, flag, enable, interval):
    # AH output flag calculation. The mode remains fixed at 2 throughout.
    m = dcp.m
    assert get(m, OBJ+0xa0, "B") == (6 + 8*(1-enable),)
    put(m, META, "I", 1)
    put(m, META+0x40, "B", enable)
    dcp.part(0x2d0da8, 0x2d0dfc, x0=OBJ, x1=META, x2=META)
    assert get(m, OBJ+0xa0, "B") == (6+8*enable,)
    assert get(m, OBJ+0x20, "I") == (16,)
    # The DCP read and write views coincide in this RAM model. Stop before
    # each service call, check the arguments and forward just the value.
    prev, = get(board.cpu, RAM+flag, "I")
    put(m, OUTPUT+flag, "I", prev)
    dcp.part(0x2d8340, 0x2d8384, x19=OBJ, x20=STREAM, x29=STACK)
    assert [m.reg_read(X+i) for i in range(4)] == [STREAM, flag, STACK-0x2c, 1]
    status, = get(m, STACK-0x2c, "I")
    assert status == (prev & ~1) | enable
    board.put(RAM+flag, status)
    if enable:
        dcp.part(0x2d8388, 0x2d83b4)
        assert [m.reg_read(X+i) for i in range(4)] == [STREAM, 0x1044, STACK-0x28, 1]
        assert get(m, STACK-0x28, "I") == (interval,)
        board.put(RAM+0x1044, interval)
        dcp.part(0x2d83b8, 0x2d83c4)
    else:
        dcp.part(0x2d8388, 0x2d83c4)
    assert get(m, OBJ+0x20, "I") == (0,)
    return status


def record(i):
    ticks = (4 << 32)+9000+i*64
    low, mid, high = i & 255, (5*i) & 255, (7*i+31) & 255
    return (ticks, low, mid, high,
            pack("<Q4B", ticks >> 6, low, (3*i+16) >> 5, mid, high),
            pack("<QIII", ticks >> 6, low, mid, high))


def consume(dcp, flag, snapshot, expected):
    m = dcp.m
    status = int.from_bytes(snapshot[:4], "little")
    n = len(expected)//20
    assert status >> 8 == n and len(expected) == 20*n
    m.mem_write(OUTPUT+flag, bytes(snapshot))
    put(m, META, "I", 0)
    m.mem_write(OBJ+0x259f8, b"\0"*(20*n)+bytes([0xa5])*20)
    dcp.part(0x2cea20, 0x2ceb20, x8=OUTPUT, x9=status, x13=0, x14=0,
             x19=OBJ, x21=META, x22=META)
    assert get(m, META, "I") == (n,)
    assert m.mem_read(OBJ+0x259f8, 20*n+20) == expected+bytes([0xa5])*20
    assert m.reg_read(X+2) == status & ~4
    return m.reg_read(X+2)


def audit(raw):
    dcp = Luts(raw)
    name = "26B123" if dcp.shift else "26D5036l"
    m = dcp.m
    m.mem_map(OUTPUT+4096, 0x4000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    put(m, ALLOC+0x28, "I", 0)
    put(m, OBJ+0x346, "B", 1)
    b = image(raw)
    flag, _ = formats(name, b, raw)
    _, init, worker, fields, _ = POINTS[len(b)]
    _, as_pairs = formatter("t8132dcp.im4p" if not dcp.shift else name, raw)
    board = Lane(raw, b)
    addr = RAM+flag
    data = [record(i) for i in range(RECORDS)]
    decoded = b"".join(r[-1] for r in data)
    cases = {}
    for bits, n, interval in product(range(16), COUNTS, (0, 3)):
        board.prepare(bits, 1, 20)
        board.go(init, r0=3)
        put(m, OBJ+0xa0, "BB", 6, interval)
        assert log_transition(dcp, board, flag, 1, interval) == 1
        for i, (ticks, low, mid, high, _, _) in enumerate(data[:n]):
            board.put(RAM+fields+0x3f8, i*3)
            board.put(RAM+fields+0x414, mid, high, low)
            board.put(PORT+0x3c44, ticks & 0xffffffff, ticks >> 32)
            for _ in range(interval+1):
                board.go(worker)
        expected = b"".join(r[-2] for r in data[:n])
        assert board.cpu.mem_read(addr+4, 8192) == expected.ljust(8192, b"\0")
        if n == RECORDS:
            snap = bytes(board.cpu.mem_read(addr, 8196))
            value = consume(dcp, flag, snap, decoded)
            assert value == 0x15531
            board.put(addr, value)
        before, = get(board.cpu, addr, "I")
        off = log_transition(dcp, board, flag, 0, interval)
        for _ in range(interval):
            board.go(worker)
            assert get(board.cpu, addr, "I") == (off,)
        board.go(worker)
        final, = get(board.cpu, addr, "I")
        assert board.cpu.mem_read(addr+4, 8192) == expected.ljust(8192, b"\0")
        if 0 < n < RECORDS:
            snap = board.cpu.mem_read(addr, 8196)
            assert consume(dcp, flag, snap, decoded[:20*n]) == (n << 8) | 0x30
        if n == 336:
            # This size coincidence alone also passes a fixed halfword loop.
            pairs = as_pairs(bytes(board.cpu.mem_read(addr+4, 4032)))
            assert len(expected) == 4032 and len(pairs) == 2016
            assert pack(">2016H", *pairs) == expected
        assert get(board.cpu, CTRL, "I")[0] & 60 == bits << 2
        assert cases.setdefault(n, (before, off, final)) == (before, off, final)
    assert cases == {
        0: (1, 0, 0),
        **{n: (1, 0, (n << 8) | 0x34) for n in COUNTS[1:-1]},
        341: (0x15531, 0x15530, 0x3a),
    }
    print(name, len(cases)*32, "AH log tails. After 336 records,",
          "0x1 -> 0 -> 0x15034 with all 4032 log bytes unchanged.")


if __name__ == "__main__":
    main(audit)
