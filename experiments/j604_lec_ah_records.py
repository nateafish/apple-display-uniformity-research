"""Identify what the AH producer and its DCP consumer actually exchange.

The virtual CPUs exchange only fabricated measurements. No host calls, no
change to a display mode, no access to a device or to an actual trace.
"""
from itertools import product
from struct import pack

import unicorn.arm64_const as arm
from j604_lec_packet_lanes import (
    BLM, CTRL, LEC, LTS, PACKETS, PORT, RAM, READ, Lane, get, programs, run, uc,
)
from j604_lec_register_sources import A64, TH

# File offsets for the DCP format check and the halfword decoder, respectively.
SITES = {
    "24B2083-t8132.dcp": (0x27F05C, 0x2830F4),
    "MBP-24B2083-t604xdcp.im4p": (0x249848, 0x24D958),
    "MacBoo-26C62-t604xdcp.im4p": (0x28368C, 0x287B18),
    "MacBoo-26C62-t8132dcp.im4p": (0x2CF688, 0x2D3A04),
    "iPad16-21F84-t8132dcp.im4p": (0x286239, 0x289A69),
    "26B123": (0x2CB590, 0x2CF90C),
    "26D5036l": (0x2CFA20, 0x2D3D9C),
}
# M3 setup call, setup routine, producer, AH state. DCP loop end from count.
POINTS = {
    32822: (0x4512, 0x7136, 0x5132, 0x6F40, 0xC4),
    32818: (0x4506, 0x70DE, 0x50DA, 0x6F48, 0xD0),
    30830: (0x42D6, 0x6EB2, 0x4F58, 0x6F3C, 0xCC),
}
BUFFER, DEST, PTR, CODE = 0x220000, 0x320000, 0x420000, 0x120000
RECORDS = 1024//3


def formats(name, b, data):
    p, t = SITES[name]
    size = len(b)
    shift = -4 if size == 30830 else 0
    flag = 0x16AC+shift
    site, init, _, _, end = POINTS[size]
    decoded = [(o, r) for _, _, o, r in TH.disasm_lite(b[site-2:site+4], site-2)]
    assert decoded == [("movs", "r0, #3"), ("bl", f"#{init:#x}")]
    # Check the request and the zero test statically, including both halfword
    # stores. No execution of that request or of its mode checks.
    ins = {pc-t: o+" "+r for pc, _, o, r in A64.disasm_lite(data[t-0xEC:t+0x30], t-0xEC)}
    recent = size == 32818
    assert ins[-0xE0 if recent else -0xD4].endswith(f", #{flag:#x}")
    assert ins[-0xAC if recent else -0xA4] == "mov w10, #1"
    assert ins[-0x9C if recent else -0x94] == "str w10, [x8, w9, uxtw]"
    branch = -0x4C if recent else -0x40
    assert ins[branch-4] == "ldr w9, [x8, w9, uxtw]"
    assert ins[branch] == f"cbz w9, #{t+branch+0x18:#x}"
    payload = {32818: -0x28, 32822: -0x1C, 30830: -0x10}[size]
    assert ins[payload].endswith(f", #{flag+4:#x}")
    assert ins[0] == "rev w13, w12" and ins[4] == "lsr w13, w13, #0x10"
    assert ins[8].startswith("strh w13, [x19")
    assert ins[0x2C if recent else 0x24].startswith("strh w14, [x19")
    loop = p+(0x474 if size == 30830 else 0x24)
    ops = {pc-p: o+" "+r for pc, _, o, r in A64.disasm_lite(data[p-24:loop+end], p-24)}
    assert ops[-24] == f"mov w8, #{flag:#x}"
    assert ops[0] == "and w10, w9, #0xf0" and ops[4] == "cmp w10, #0x30"
    assert ops[loop-p].endswith("w9, #8, #0xa")
    return flag, data[p:loop+end]


def consumer(text, flag, snapshot, output, recent, *, page=0):
    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    for p, n in ((CODE, 4096), (BUFFER, 0x4000), (DEST, 0x30000), (PTR, 0x4000)):
        m.mem_map(p, n, uc.UC_PROT_READ | (uc.UC_PROT_EXEC if p == CODE else uc.UC_PROT_WRITE))
    m.mem_write(CODE, text)
    m.mem_write(BUFFER+flag, snapshot)
    for i, v in ((8, BUFFER), (9, int.from_bytes(snapshot[:4], "little")),
                 (19, DEST), (21, PTR), (22, PTR)):
        m.reg_write(getattr(arm, f"UC_ARM64_REG_X{i}"), v)
    reads = []
    m.hook_add(uc.UC_HOOK_MEM_READ, lambda cpu, k, a, n, v, _: reads.append((a, n)),
               begin=BUFFER, end=BUFFER+0x3FFF)
    m.emu_start(CODE, CODE+len(text), count=20000)
    assert m.reg_read(arm.UC_ARM64_REG_PC) == CODE+len(text)
    assert reads == [(BUFFER+flag+4+4096*page+4*i, 4) for i in range(RECORDS*3)]
    assert get(m, PTR+(0 if recent else 0x2588), "I") == (RECORDS,)
    assert m.mem_read(DEST+(0x259F8 if recent else 0x259B0), 20*RECORDS) == output
    return m.reg_read(arm.UC_ARM64_REG_W2)


def fill(o, b, flag, bits, variant, shift=0):
    m, w, size = o.cpu, o.put, len(b)
    _, init, worker, off, _ = POINTS[size]
    a, request = RAM+off, RAM+flag
    o.prepare(bits, 1, 20)
    o.go(init, r0=3)
    w(request, 1)
    m.mem_write(PACKETS, bytes([0x51+variant])*4096)
    m.mem_write(LTS, bytes([0xA0+variant])*4096)
    o.events.clear()
    expected, output = bytearray(), bytearray()
    for i in range(RECORDS):
        # All fields varied. The second byte is rounded and carried in the
        # record, but not copied into the 20-byte DCP expansion.
        low = (3*i+5) & 255
        rounded = ((7*i+16+shift) >> 5) & 255
        mid, high = (11*i+29) & 255, (13*i+71) & 255
        w(a+0x3F8, 7*i+shift)
        w(a+0x414, mid, high, low)
        ticks = 0x104860123498765+i*137
        w(PORT+0x3C44, ticks & 0xFFFFFFFF, ticks >> 32)
        o.go(worker)
        expected.extend(pack("<Q4B", ticks >> 6, low, rounded, mid, high))
        output.extend(pack("<QIII", ticks >> 6, low, mid, high))
        if i < RECORDS-1:
            assert get(m, request, "I") == (1,)
        if i == 335:
            assert len(expected) == 4032
            assert get(m, request, "I") == (1,)
            assert m.mem_read(request+4, 4032) == expected
    assert o.events == [(READ, PORT+k, 4, None) for k in (0x3C48, 0x3C44, 0x3C48)]*RECORDS
    assert get(m, CTRL, "I")[0] & 60 == bits << 2
    snapshot = bytes(m.mem_read(request, 4100))
    assert snapshot == pack("<I", 1 | 4 | 3 << 4 | RECORDS << 8)+expected+bytes(4)
    # The next record goes to buffer 1, not to the unused word in buffer 0.
    o.go(worker)
    assert m.mem_read(request, 4100) == snapshot
    assert m.mem_read(request+4100, 12) == expected[-12:]
    return snapshot, bytes(output)


def audit(items):
    n = 0
    for name, ctrl, raw in items:
        if ctrl != LEC:
            continue
        b, = [b for _, _, sp, _, _, b in programs(name, ctrl, raw) if sp == BLM]
        flag, text = formats(name, b, raw)
        o = Lane(raw, b)
        results = {fill(o, b, flag, bits, v) for bits, v in product(range(16), range(2))}
        (snapshot, output), = results
        consumer(text, flag, snapshot, output, len(b) == 32818)
        changed, same = fill(o, b, flag, 15, 0, shift=32)
        assert [i for i in range(4100) if snapshot[i] != changed[i]] == [
            13+12*j for j in range(RECORDS)]
        assert output == same
        consumer(text, flag, changed, output, len(b) == 32818)
        n += 1
    assert n == {1: 1, 21: 6, 22: 7}[len(items)]
    print(n, "DCP consumers,", n*32, "main AH buffers plus", n, "one-byte controls,", RECORDS, "records each")
    print("At 4032 bytes: status 1. At 4092 bytes: status 0x15535. No zero status.")


if __name__ == "__main__":
    run(audit, __doc__)
