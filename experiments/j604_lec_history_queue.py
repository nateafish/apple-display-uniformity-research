"""Check whether matching LTS writeback receipts distinguish spatial changes.

In-memory CPU slices only. The interrupts below are separate synthetic inputs.
No DMA transfer, hardware access or actual completion is implied.
"""

import argparse
from hashlib import sha256, sha384
from itertools import product
from pathlib import Path
from struct import unpack_from

from bcal_isolation import get
from j604_lec_m3_control import (
    CODE, CTRL, PORT, RAM, REFERENCE, STACK, VERSIONS, apple, check, dcp_file,
    image, reg, uc,
)
from j604_lec_zone_history import HISTORY, N, STATE, Rows, columns, staged

QUEUE = RAM + 0x68D0
TRANSFER = PORT + 0x93C
STATUS = RAM + 0x6C80
SENTINEL = CODE + 0x8F00


class Completion:
    def __init__(self, raw):
        # Keep the runtime gap between vectors and Thumb text so that the
        # original vector and indirect callback pointers both resolve.
        d, b = raw[4096:], image(raw)
        desc = 0x874BD8 if sha256(raw).hexdigest() == REFERENCE else 0x879FB8
        src, base, n = unpack_from("<III", d, desc)
        src2, base2, n2 = unpack_from("<III", d, desc+32)
        assert (base, n, src2, base2, n2) == (0x400000, 0x3D4, src+n, 0x200000, 0x7C5E)
        assert b == d[src:src+n+n2] and unpack_from("<I", b, 4)[0] == 0x100925
        m = self.m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
        m.mem_map(CODE, 0x9000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.mem_write(CODE, b[:n])
        m.mem_write(CODE+0x400, b[n:])
        for addr, size in ((RAM, 0x12000), (PORT, 0x4000), (0x40298000, 4096)):
            m.mem_map(addr, size, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        self.accesses = []
        m.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, self.record)
        self.ctx = m.context_save()

    def record(self, cpu, kind, addr, n, v, _):
        self.accesses.append((kind, addr, n, v if kind == uc.UC_MEM_WRITE else None))

    def run(self, parent, vector):
        m = self.m
        m.context_restore(self.ctx)
        for a, n in ((RAM, 0x12000), (PORT, 0x4000), (0x40298000, 4096)):
            m.mem_write(a, bytes(parent.mem_read(a, n)))
        self.accesses.clear()
        m.reg_write(reg.UC_ARM_REG_SP, STACK)
        m.reg_write(reg.UC_ARM_REG_LR, SENTINEL | 1)
        pc = get(m, CODE + 4*vector, "I")[0]
        assert pc == {148: 0x105CEB, 150: 0x105D09}[vector]
        m.emu_start(pc, SENTINEL, count=300)
        assert m.reg_read(reg.UC_ARM_REG_PC) == SENTINEL
        ok = vector == 148
        assert get(m, QUEUE+0x190, "III") == (int(not ok), int(ok), 1)
        assert get(m, QUEUE+0x1A0, "B") == (0,)
        assert get(m, STATUS, "I") == (3 if ok else 4,)
        assert get(m, PORT+0x18, "I") == (1 << (22 if ok else 23),)
        m.reg_write(reg.UC_ARM_REG_LR, SENTINEL | 1)
        m.emu_start((CODE + 0x3C9E + 0x2C) | 1, SENTINEL, count=30)
        assert m.reg_read(reg.UC_ARM_REG_PC) == SENTINEL
        assert m.reg_read(reg.UC_ARM_REG_R0) == (1 if ok else 3)
        assert get(m, STATUS, "I") == (0 if ok else 4,)
        assert not any(a < HISTORY + N*4 and a+n > HISTORY for _, a, n, _ in self.accesses)
        assert not any(a < CTRL+4 and a+n > CTRL for _, a, n, _ in self.accesses)
        return tuple(self.accesses)


def threshold(rows, coeff):
    # Idle, shared flag set, queue nonempty and an unrelated high bit.
    for bits, count, (flag, depth) in product(
        range(16), (0, 239, 240, 2400, 2401), ((0, 0), (1, 0), (0, 1), (2, 0))
    ):
        rows.init(bits, coeff, 1, 1, 20)
        rows.put(RAM+0xC48, flag)
        rows.put(QUEUE+0x190, depth)
        rows.put(STATE+0x18, count)
        busy = (flag & 1) or depth
        reset = busy and count > 2400
        pending = not busy and count >= 240
        # Stop before the diagnostic call on the busy timeout path.
        rows.run(0x3C1A, 0x3C6E if reset else 0x3B78, r8=STATE)
        assert get(rows.m, STATE+0x18, "IB") == (0 if reset else count, int(pending))
        assert get(rows.m, STATE+0x30, "B") == (int(reset),)


def submit(rows, irq, bits, coeff, mirror):
    rows.init(bits, coeff, 1, 1, 20)
    m, execute, write = rows.m, rows.run, rows.put
    write(TRANSFER, 0)
    write(TRANSFER+8, 0)
    write(PORT+0x166C, 0, 0, 0)
    write(PORT+0x970, 0, 0, 0, 0)
    write(RAM+0xC48, 0)
    words = ((0,)*28+(0x3FFF,)*28)*36
    if mirror:
        words = words[::-1]
    levels = tuple(range(N))
    rows.frame(words, levels, 239)
    assert get(m, STATE+0x18, "I") == (239,)
    sums = rows.frame(words, levels, 1, due=True)
    assert get(m, STATE+0x18, "I") == (240,)
    assert get(m, QUEUE+0x190, "I") == (0,)
    execute(0x37C2, 0x3880, sp=STACK)
    entry = get(m, QUEUE, "10I")
    assert entry == (1, 0x1E9DDD, 112*37, 112, 37, 0, 0, 0, 0, 0x10348B)
    assert get(m, QUEUE+0x190, "III") == (1, 0, 1)
    assert get(m, HISTORY-4, "I") == (240,)
    assert get(m, STATE+0x18, "IB") == (0, 0)
    assert get(m, STATE+0x30, "B") == (1,)
    assert get(m, RAM+0xC48, "I") == (1,)
    execute(0x1994, 0x1A7E, sp=STACK)
    assert get(m, QUEUE+0x1A0, "B") == (1,)
    assert get(m, TRANSFER, "I") == (5,)
    assert get(m, TRANSFER+8, "I") == (0x7A4000 + HISTORY - RAM - 4,)
    assert get(m, PORT+0x166C, "III") == (2*112*37, 224, 37)
    assert get(m, CTRL, "I")[0] & 0x3C == bits << 2
    receipts = tuple(irq.run(m, v) for v in (148, 150))
    return sums, entry, receipts


def audit(raw, vendor=None):
    key = sha256(raw).hexdigest()
    check(__debug__ and key in VERSIONS, "need pinned DCP and assertions")
    mini = columns.fixture()[0]
    if key == REFERENCE:
        check(vendor and sha384(vendor).hexdigest() == columns.VENDOR, "J604 DVEn required")
        coeff = columns.trial(raw[4096:], vendor, mini, 0)[1]
    else:
        coeff = staged.trial(raw[4096:], mini)[1]
    rows, irq = Rows(raw), Completion(raw)
    threshold(rows, coeff)
    ref = {}
    for bits, mirror in product(range(16), range(2)):
        result = submit(rows, irq, bits, coeff, mirror)
        assert result == ref.setdefault(mirror, result)
    assert ref[0][1:] == ref[1][1:]
    a, b = ref[0][0], ref[1][0]
    assert a[:2] == b[:2] and a[2] == b[2][::-1]
    assert all(u != v for u, v in zip(a[2], b[2]))
    print(VERSIONS[key][0], "320 threshold checks, 64 frames, 32 queue entries, 64 simulated interrupts.")
    print("Different histories. Same descriptors and callback traces. No DMA or hardware test.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--apple", action="store_true")
    group.add_argument("--file", type=Path, help="26D5036l")
    group.add_argument("--files", nargs=2, type=Path, metavar=("DCP_26B123", "J604_DVEN"))
    args = parser.parse_args()
    if args.staged or args.file:
        raw = args.file.read_bytes() if args.file else dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
        audit(raw)
    else:
        public = apple() if args.apple else tuple(p.read_bytes() for p in args.files)
        audit(*public)
