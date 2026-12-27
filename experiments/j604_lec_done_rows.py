"""Replay Mapper and LTS completion vector 84 and all 36 row returns.

Software-only. Table contents, the synthetic interrupt and the two planes of
returned samples are independent inputs. No LEC, DMA, panel or host writes.
"""

import argparse
from hashlib import sha256, sha384
from itertools import product
from pathlib import Path
from struct import pack

from bcal_isolation import get
from j604_lec_bits_columns import BITS, END, N, WINDOWS, columns, staged
from j604_lec_history_queue import Completion, SENTINEL, STATUS
from j604_lec_m3_control import (
    CODE, CTRL, PORT, RAM, REFERENCE, STACK, STAGED, VERSIONS, apple,
    check, dcp_file, reg, uc,
)
from j604_lec_mapper_lts import ACTIVE, SLOT, Handoff
from j604_lec_zone_history import HISTORY, PACKET, STATE, VALUES, contribution

COEFF = RAM + 0x6334
READ, WRITE = uc.UC_MEM_READ, uc.UC_MEM_WRITE
LEVELS = tuple(i*23 for i in range(N))
WORDS = tuple((i*7919) & 0xFFFF for i in range(N))


def inputs(raw, vendor, mini):
    """Two independently packed tables. Keep old and recomputed coefficients apart."""
    results = []
    for mask in (0, 15):
        block = columns.subset(mini, mask)
        if vendor:
            trace, coeff = columns.trial(raw[4096:], vendor, block, 0)
            base = columns.BASE
        else:
            trace, coeff = staged.trial(raw[4096:], block)
            base = staged.BANK
        words = {PORT+a-base: v for a, v in trace}
        data = tuple(pack(f"<{(hi-lo)//4}I", *(words[i] for i in range(lo, hi, 4)))
                     for lo, hi in WINDOWS)
        results.append((data, coeff))
    (a, first), (b, second) = results
    assert a[0] == b[0] and a[1] != b[1]
    assert [i for i in range(35) if first[i] != second[i]] == [0, 1]
    return a, b, first, second


class Frame(Handoff):
    def __init__(self, raw):
        super().__init__(raw)
        # The second CPU has the actual 44-byte gap before the Thumb text.
        # It can follow the original vector and both stored callback pointers.
        self.irq = Completion(raw)
        for cpu in (self.m, self.irq.m):
            cpu.mem_map(PORT+0x4000, 0x1D000, uc.UC_PROT_READ)
        self.tables = []
        self.coefficient_reads = set()

        def watch(cpu, kind, addr, n, v, _):
            if COEFF <= addr < COEFF+140:
                assert kind == READ
                self.coefficient_reads.update(range(addr-COEFF, addr+n-COEFF))
            else:
                self.tables.append((kind, addr, n))

        for lo, hi in (*WINDOWS, (COEFF, COEFF+140)):
            self.m.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, watch, begin=lo, end=hi-1)
        self.m.ctl_flush_tb()

    def init(self, nibble, coeff, per_zone, total, split):
        super().init(nibble, self.stats, per_zone, total, split)
        for (lo, hi), data in zip(WINDOWS, self.arrays, strict=True):
            assert len(data) == hi-lo
            self.m.mem_write(lo, data)

    def dispatch(self, lts):
        m, irq = self.m, self.irq
        q = irq.m
        expected = 0x1034A1 if lts else 0x102E2F
        assert get(m, SLOT, "I") == (expected,) and get(m, ACTIVE, "B") == (1,)
        if lts:
            self.put(RAM+0x6760, 2)  # Required synthetic LTS state.
        self.put(PORT+0x30, self.flag << 12)
        self.put(0x4029806C, 102 if lts else 101)
        current = get(m, CTRL, "I")
        irq.m.context_restore(irq.ctx)
        blocks = ((RAM, 0x12000), (PORT, END), (0x40298000, 4096))
        for a, n in blocks:
            q.mem_write(a, bytes(m.mem_read(a, n)))
        irq.accesses.clear()
        q.reg_write(reg.UC_ARM_REG_SP, STACK)
        q.reg_write(reg.UC_ARM_REG_LR, SENTINEL | 1)
        entry, = get(q, CODE+4*84, "I")
        assert entry == 0x105AFD
        q.emu_start(entry, SENTINEL, count=600)
        assert q.reg_read(reg.UC_ARM_REG_PC) == SENTINEL
        for a, n in blocks:
            m.mem_write(a, bytes(q.mem_read(a, n)))
        seq = tuple(irq.accesses)
        assert [e for e in seq if PORT <= e[1] < PORT+END] == [
            (READ, PORT+0x30, 4, None), (WRITE, PORT+0x18, 4, 4096)]
        assert (READ, SLOT, 4, None) in seq
        assert ((READ, RAM+0x1698, 4, None) in seq) == (self.flag == 0)
        assert get(m, RAM+0x1500, "I") == (102 if lts else 101,)
        assert get(m, ACTIVE, "B") == (0,) and get(m, CTRL, "I") == current
        assert get(m, STATUS, "I") == (2 if lts else 0,)
        self.notifications.append(seq)

    def call(self, start, arg=0):
        if start == 0x2E02:
            # Let the stored callback run via the vector, not a second time here.
            self.dispatch(False)
        else:
            super().call(start, arg)


    def finish(self, arrays, coeff, bits, late, flag, packet=WORDS):
        self.arrays, self.stats, self.flag = arrays, coeff, flag
        self.tables.clear()
        self.coefficient_reads.clear()
        self.notifications = []
        self.reads.clear()
        self.writes.clear()
        # Default group bounds and 20+16 split. The two DCP arrays are real
        # packing results. Other task inputs follow the synthetic pair fixture.
        launches = self.pair(15 if late else bits, 20, (1, 1), 0, 0, 1, 1)
        if late:
            before, = get(self.m, CTRL, "I")
            self.put(CTRL, (before & ~BITS) | (bits << 2))
        assert get(self.m, CTRL, "I")[0] & BITS == bits << 2
        self.put(VALUES, *LEVELS)
        self.m.mem_write(PACKET, pack(f">{N}H", *packet))
        self.dispatch(True)
        assert len(self.notifications) == 2 and not self.tables
        assert get(self.m, STATE+0x14, "I") == (4,)
        scales = get(self.m, STATE+0x58, "2H")
        assert scales == (1331, 1331)
        assert get(self.m, STATE+0x30, "B") == (1,)
        assert not self.coefficient_reads
        self.reads.clear()
        self.writes.clear()
        self.written.clear()
        for row in range(36):
            self.call(0x388A)
            assert get(self.m, STATE+8, "I") == (row+1,)
            assert get(self.m, STATUS, "I") == (0 if row == 35 else 2,)
        assert self.written == [(HISTORY+4*i, 4) for i in range(N)]
        assert not self.tables
        assert get(self.m, COEFF, "35I") == coeff
        assert set(range(12)).issubset(self.coefficient_reads)
        assert get(self.m, CTRL, "I")[0] & BITS == bits << 2
        sums = get(self.m, STATE+0x28, "Q")[0], get(self.m, STATE+0x168, "Q")[0]
        history = get(self.m, HISTORY, f"{N}I")
        terms = [contribution(v, scales[int(i >= 56*20)], coeff) for i, v in enumerate(packet)]
        assert sums == (sum(LEVELS), sum(t for t, _ in terms))
        assert history == tuple((4*u) & 0xFFFFFFFF for _, u in terms)
        observed = (launches, tuple(self.notifications), tuple(self.reads), tuple(self.writes),
                    frozenset(self.coefficient_reads))
        return observed, sums, history


def audit(raw, vendor=None, saved=None):
    key = sha256(raw).hexdigest()
    check(__debug__ and key in VERSIONS, "pinned DCP with assertions on")
    if key == REFERENCE:
        check(vendor and sha384(vendor).hexdigest() == columns.VENDOR, "pinned DVEn required")
    else:
        assert key == STAGED and vendor is None
    samples = [columns.fixture()[0]]
    if saved:
        samples.append(columns.read_blob(saved/"A-original.adcl"))
    frame = Frame(raw)
    for i, mini in enumerate(samples):
        a, b, original, changed = inputs(raw, vendor, mini)
        refs = {}
        for arrays, bits, late, flag in product((a, b), range(16), range(2), range(2)):
            result = frame.finish(arrays, original, bits, late, flag)
            assert result == refs.setdefault(flag, result)
        assert refs[0][1:] == refs[1][1:]
        assert refs[0][0][1] != refs[1][0][1]
        # Same completion handlers and inputs. Change statistics only.
        calc = frame.finish(b, changed, 15, 0, 1)
        assert calc[0] == refs[1][0]
        assert calc[1][0] == refs[1][1][0] and calc[1][1] != refs[1][1][1]
        assert calc[2] != refs[1][2]
        swap = frame.finish(b, original, 15, 0, 1, WORDS[::-1])
        assert swap[:2] == refs[1][:2]
        assert swap[2] != refs[1][2] and swap[2][::-1] == refs[1][2]
        assert frame.finish(a, original, 15, 0, 1) == refs[1]
        # The mixed test vector misses the last Y endpoint. Check its read
        # separately, including bit 14 and the distinct bit-15 input mode.
        all_bytes = set(range(140))
        except_last = all_bytes - set(range(96, 100))
        assert refs[1][0][-1] == except_last
        assert original[13] in (16383, 16384)
        if not i:
            assert original[13] == (16383 if vendor else 16384)
        edge = {}
        for x in (0x3FFE, 0x3FFF, 0x7FFF, 0xFFFF):
            case = frame.finish(a, original, 15, 0, 1, (x, *WORDS[1:]))
            t = 1331 if x & 0x8000 else x & 0x3FFF
            assert case[0][-1] == (all_bytes if t >= original[13] else except_last)
            assert case[0][:4] == refs[1][0][:4]
            assert case[2][1:] == refs[1][2][1:]
            edge[x] = case[1:]
        assert edge[0x3FFF] == edge[0x7FFF] != edge[0xFFFF]
        print(VERSIONS[key][0], "existing copy" if i else "synthetic", "128 cases and 7 controls.",
              "270 vector entries, 4,860 complete row calls. Packets supplied separately.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--apple", action="store_true")
    group.add_argument("--file", type=Path, help="26D5036l")
    group.add_argument("--files", nargs=2, type=Path, metavar=("DCP_26B123", "J604_DVEN"))
    parser.add_argument("--pair", type=Path, help="existing directory with A-original.adcl")
    args = parser.parse_args()
    if args.staged or args.file:
        raw = args.file.read_bytes() if args.file else dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
        audit(raw, None, args.pair)
    else:
        data = apple() if args.apple else tuple(p.read_bytes() for p in args.files)
        audit(*data, saved=args.pair)
