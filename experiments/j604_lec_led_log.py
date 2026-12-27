"""Identify the optional LED software log and compare it with zone storage.

Private CPU memory, synthetic records and isolated copying loops only.
No device requests, session changes, or access to a physical log.
"""
from struct import pack

import unicorn.arm64_const as arm
from j604_lec_packet_lanes import CODE, END, LEC, RAM, STACK, get, programs, reg, run, uc
from j604_lec_register_sources import A64, TH

# File offsets of the log-source word construction, not virtual addresses.
POSITIONS = {
    "24B2083-t8132.dcp": 0x295DF4,
    "MBP-24B2083-t604xdcp.im4p": 0x26278C,
    "MacBoo-26C62-t604xdcp.im4p": 0x29ECE8,
    "MacBoo-26C62-t8132dcp.im4p": 0x2EA4CC,
    "iPad16-21F84-t8132dcp.im4p": 0x29982D,
    "26B123": 0x2E63D4,
    "26D5036l": 0x2EA864,
}
# Start and stop of pointer setup, final record fields, log base, index.
BUILD = {
    33510: (0x1058, 0x10D2, 0x1F16, 0xD808, 0xE3D4),
    33626: (0x1076, 0x10F2, 0x1E7A, 0xD804, 0xE3D0),
    33706: (0x1050, 0x10CC, 0x1DD2, 0xD804, 0xE3D0),
}
WIDTH, COPIED = 188, 2944
SIZE = 16*WIDTH
REQ = 0xB588
READ = uc.UC_HOOK_MEM_READ
WRITE = uc.UC_HOOK_MEM_WRITE


def producer(b, pick):
    start, stop, log, base, pos = BUILD[len(b)]
    ops = list(TH.disasm_lite(b[0x3D4:], 0x3D4))
    assert sum(r.endswith(", #0xbc") and op.startswith("mov")
               for _, _, op, r in ops) == 6
    m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    m.mem_map(CODE, 0x9000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(CODE, b)
    m.mem_map(RAM, 0x17000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    hits, writes = [], []
    m.hook_add(READ, lambda c, k, a, n, v, _: hits.append(a),
               begin=RAM+0x64CC, end=RAM+0x908B)
    m.hook_add(WRITE, lambda c, k, a, n, v, _: writes.append((a-RAM-base, n)),
               begin=RAM+base, end=RAM+base+SIZE-1)

    def step(pc, end=None, **params):
        for k, value in dict(sp=STACK, lr=END | 1, **params).items():
            m.reg_write(getattr(reg, "UC_ARM_REG_"+k.upper()), value)
        limit = CODE+end if end else END
        m.emu_start((CODE+pc) | 1, limit, count=2000)
        assert m.reg_read(reg.UC_ARM_REG_PC) == limit

    m.mem_write(RAM+0xB574, pack("<I", 1 << 14 | pick))
    step(start, stop, r0=RAM)
    assert get(m, RAM+REQ+4, "I") == (base,)
    assert get(m, RAM+0xBB30, "I") == (pick or 3,)
    assert base+SIZE == pos-12
    m.mem_write(RAM+REQ, pack("<I", 1))
    # 0x50A4CC minus the J604 LED stream base 0x504000. This is a
    # distinct control region for the RAM-only comparison.
    m.mem_write(RAM+0x64CC, bytes([0xCC ^ pick])*0x2BC0)
    m.mem_write(RAM+base, pack("<752I", *(0x90000000+i for i in range(SIZE//4))))
    for i in range(16):
        step(0x634)
        assert get(m, RAM+pos, "II") == (i, 1)
        assert get(m, RAM+REQ, "I") == (1,)
        row = pack("<16I", *(0x70000000+(16*i+j) for j in range(16)))
        m.mem_write(RAM+0xBB4C, row)
        writes.clear()
        val, ptr = 0x180+i, RAM+0xC800
        if len(b) != 33510:
            val, ptr = ptr, val
        step(log, log+0x68, r8=val, r9=ptr, r11=0x1B0+i)
        assert sorted(writes) == [(i*WIDTH+p, 4) for p in range(0x60, WIDTH, 4)]
        assert m.mem_read(RAM+base+i*WIDTH+0x7C, 64) == row
    step(0x634)
    assert get(m, RAM+pos, "II") == (16, 0)
    assert get(m, RAM+REQ, "I") == (0,)
    assert not hits
    return base, bytes(m.mem_read(RAM+base, SIZE))


def reader(b, raw, p, base, log, busy=0):
    # Copy loop only, with a synthetic stream descriptor. Stop at its normal
    # exit or before the diagnostic logger if the producer is still busy.
    recent = len(b) == 33510
    start = p-(0x24 if len(b) == 33706 else 0x28)
    end = p+(0x50 if recent else 0x40)
    op = {i: (o, r) for i, _, o, r in A64.disasm_lite(raw[start:end], start)}
    assert op[p][1].endswith(", #0xb58c")
    assert op[start+8][1].endswith(", #0xb588")
    assert op[start+32][0] == "tbnz" and ", #0," in op[start+32][1]
    if busy:
        end = int(op[start+32][1].split("#")[-1], 0)
    src, dst, meta = 0x410000, 0x510000, 0x610000
    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    m.mem_map(CODE, 0x1000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    # Only execute the state test and fixed-length copying loop.
    m.mem_write(CODE, raw[start:start+0x80])
    for region, n in ((src, 0x10000), (dst, 4096), (meta, 4096)):
        m.mem_map(region, n, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m.mem_write(meta, pack("<Q", src))
    m.mem_write(src+REQ, pack("<II", busy, base))
    m.mem_write(src+base, log)
    m.mem_write(dst, b"\xED"*SIZE)
    for i, v in ((0, meta), (19, dst), (20, meta+0x100), (21, SIZE)):
        m.reg_write(getattr(arm, f"UC_ARM64_REG_X{i}"), v)
    reads = []
    m.hook_add(READ, lambda cpu, k, a, n, v, _: reads.append((a-src, n)),
               begin=src, end=src+0xFFFF)
    m.emu_start(CODE, CODE+end-start, count=18000)
    assert m.reg_read(arm.UC_ARM64_REG_PC) == CODE+end-start
    expected = [(REQ, 4)]
    n = 0 if busy else COPIED
    if not busy:
        expected += [(REQ+4, 4)]+[(base+i, 4) for i in range(0, n, 4)]
    assert reads == expected
    data = bytes(m.mem_read(dst, SIZE))
    assert data == log[:n]+b"\xED"*(SIZE-n)
    return data[:n]


def audit(items):
    programs_seen = set()
    n = 0
    for name, ctrl, raw in items:
        if ctrl != LEC:
            continue
        b, = [b for _, _, sp, _, _, b in programs(name, ctrl, raw) if sp == 0x10017000]
        programs_seen.add(b)
        base, log = producer(b, 4)
        for choice in set(range(16))-{4}:
            assert (base, log) == producer(b, choice)
        p = POSITIONS[name]
        assert reader(b, raw, p, base, log, 1) == b""
        out = reader(b, raw, p, base, log)
        assert len(out) == 15*WIDTH+0x7C == COPIED
        assert reader(b, raw, p, base, log[:COPIED]+bytes(64)) == out
        marker = log[:COPIED-4]+b"\x11\x22\x33\x44"+log[COPIED:]
        assert reader(b, raw, p, base, marker) == out[:-4]+marker[COPIED-4:COPIED]
        n += 1
    assert (n, len(programs_seen)) == {1: (1, 1), 21: (6, 3), 22: (7, 3)}[len(items)]
    print(n, "LED/DCP pairs,", len(programs_seen), "distinct LED programs")
    print("16 x 188 bytes. DCP copies 2944, omitting the last 64-byte group.")


if __name__ == "__main__":
    run(audit, __doc__)
