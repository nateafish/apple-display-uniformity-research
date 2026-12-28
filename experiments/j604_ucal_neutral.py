"""J604 offline v5 A/B with an identity UPCl and unit AFTG.

Run the installed arm64e writers for the 74 stock children. Inputs are
synthetic, with PRC arrays reconstructed from the already available local
reference. Only the test harness adds the BCAL control. No record export,
service access, instrument claim or panel I/O.
"""
import json
import struct
import sys

import unicorn as uc
import unicorn.arm64_const as reg

from j604_bcal_gate import P, D
from j604_ucal_aftg import bits
from lec_axis_consumer_static import slot
from pza_timing_override import MAIN, SECONDARY, verify
from j604_ucal_panel import BLM, Lab, expected_blocks
from j604_ucal_prc import Combined, paths
from j604_ucal_v5 import OBJ, DATA, HEAD, SIZE, MIXED, ENC, END, SP, entries

VALUE, POINTS = OBJ+0x1000, OBJ+0x2000
IDENTITY = (1, 0, 0, 0, 1, 0, 0, 0, 1)


class Children:
    def __init__(self, ref):
        self.ref = ref
        self.copies = self.clears = 0
        self.u = ref.u
        self.hooks = [self.u.hook_add(uc.UC_HOOK_CODE, self.lib, begin=p, end=p)
                      for p in (0x6D414, 0x6D444, 0x6D894, 0x6D91C)]

    def lib(self, u, pc, size, data):
        x, y, n = [u.reg_read(reg.UC_ARM64_REG_X0+i) for i in range(3)]
        if pc == 0x6D894:
            assert y == 1548
            u.mem_write(x, bytes(y))
            self.clears += 1
        elif pc == 0x6D91C:
            assert x == DATA+HEAD+48+self.copies*1572 and n == 1572
            u.mem_write(x, bytes(u.mem_read(y, n)))
            self.copies += 1
        else:
            assert pc in (0x6D414, 0x6D444)  # omit the matrix printout
        u.reg_write(reg.UC_ARM64_REG_PC, pc+4)

    def build(self):
        ref, u = self.ref, self.u
        u.mem_write(OBJ, bytes(256))
        u.mem_write(OBJ, struct.pack('<4Q', DATA, SIZE, SIZE, 0))
        u.mem_write(DATA, bytes(SIZE)+b'end')
        ref.call(0xF8)
        u.mem_write(VALUE, struct.pack('<9d', *IDENTITY))
        ref.call(0x344, VALUE)
        matrix = bytes(u.mem_read(DATA+HEAD, 48))
        assert matrix == ref.ordinary[0][:12]+struct.pack('<9i', *(n << 24 for n in IDENTITY))
        # Reproduce the indexed PRC rows, not a single duplicate. Use a
        # synthetic rate that maps to the same integer duration index.
        for i, part in enumerate(ref.ordinary[1:-1]):
            zero, temp, duration, level, version = struct.unpack_from('<4HI', part, 12)
            assert zero == 0 and version == 1 and duration in range(2, 11)
            rate = 240//duration
            assert 240//rate == duration
            points = struct.unpack_from('<774H', part, 24)
            u.mem_write(VALUE, struct.pack('<3Q', *(POINTS+8*258*n for n in range(3))))
            u.mem_write(POINTS, struct.pack('<774d', *points))
            u.reg_write(reg.UC_ARM64_REG_SP, SP)
            u.reg_write(reg.UC_ARM64_REG_LR, END)
            for j, arg in enumerate((OBJ, temp, rate, level, VALUE, len(points)*8)):
                u.reg_write(reg.UC_ARM64_REG_X0+j, arg)
            u.emu_start(ENC+0x768, END, count=10000)
            assert u.reg_read(reg.UC_ARM64_REG_PC) == END and u.reg_read(reg.UC_ARM64_REG_SP) == SP
            assert u.reg_read(reg.UC_ARM64_REG_X0) == 1
            assert u.mem_read(DATA+HEAD+48+1572*i, 1572) == part
        assert self.copies == self.clears == 72
        u.reg_write(reg.UC_ARM64_REG_S0, bits(1))
        ref.call(0x95C)
        assert struct.unpack('<2Q', u.mem_read(OBJ+16, 16)) == (0, SIZE)
        assert struct.unpack('<H', u.mem_read(OBJ+0x69, 2)) == (0x1D,)
        ref.length = SIZE
        ref.calls = []
        ref.call(0x1C4)
        assert ref.calls == [0x2C8, 0x2D8, 0x2E4, 0x304] and u.mem_read(DATA+SIZE, 3) == b'end'
        raw = bytes(u.mem_read(DATA, SIZE))
        parts = [r[2] for r in entries(raw)]
        assert len(parts) == 74 and parts[0] == matrix
        assert parts[1:-1] == ref.ordinary[1:-1]
        assert parts[-1] == ref.ordinary[-1][:12]+struct.pack('<f', 1)
        return raw, parts

    def records(self):
        ref = self.ref
        try:
            stock, parts = self.build()
        finally:
            for h in self.hooks:
                self.u.hook_del(h)
        previous = ref.ordinary
        try:
            ref.ordinary = parts
            assert ref.case() == stock
            records = {k: ref.case(k) for k in 'AB'}
        finally:
            ref.ordinary = previous
        assert all(len(v) == MIXED and v[HEAD:SIZE] == stock[HEAD:] for v in records.values())
        assert all(v[SIZE:] == ref.pair[k][12:] for k, v in records.items())
        return {None: stock, **records}



CHIP, USER, PROFILE, STACK = 0x1780000, 0x1781000, 0x1782000, 0x1784000


def check_color(d):
    slot(d, 0x876700, 0x60, 0x26BD20, 0x1DE)
    slot(d, 0x8A14B0, 0x60, 0x32CDD4, 0x1DE)
    slot(d, SECONDARY, 0x590, 0x3004C0, 0x239)
    slot(d, MAIN, 0xCB8, 0x25FFD4, 0xEAF3)
    slot(d, MAIN, 0xA58, 0x260674, 0x63FC)
    verify(d, {
        0x269F64: 'mov w8, #0x63', 0x269F80: 'str w8, [x0, #0x1c]',
        0x269F84: 'mov w8, #0x28', 0x269F98: 'str w8, [x0, #0x38]',
        0x269FD0: 'adrp x16, #0x26c000', 0x269FD4: 'add x16, x16, #0x178',
        0x269FDC: 'stp xzr, x16, [x21, #0x40]', 0x269FE8: 'bl #0x1dc618',
        0x325E6C: 'adrp x16, #0x32c000', 0x325E70: 'add x16, x16, #0xac8',
        0x325E7C: 'adrp x16, #0x32c000', 0x325E80: 'add x16, x16, #0xa18',
        0x325E90: 'mov w1, #0x64', 0x325E98: 'bl #0x326f24', 0x325EA4: 'bl #0x1dc618',
        0x326F58: 'mov w8, #4', 0x326F70: 'str w1, [x0, #0x1c]',
        0x326F78: 'str w8, [x0, #0x38]', 0x326FAC: 'stp x22, x20, [x21, #0x40]',
    })


class Color(Combined):
    """Block 99, 100, 47 and PRC on a single modeled pipe.

    Stops at color notifications. No claim about a later profile update.
    The optional matrix mode and display service responses are test inputs.
    """
    def __init__(self, lab, record, panel, when, cache):
        super().__init__(lab, record, panel, when)
        self.cache, self.color = cache, []
        t, u = self.panel, self.panel.cpu
        for page in (0x323000, 0x32C000, 0x26C000, 0x300000, 0x37F000, 0x25F000, 0x260000):
            if not any(p <= page <= q for p, q, _ in u.mem_regions()):
                u.mem_map(page, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
                u.mem_write(page, lab.d[page:page+4096])
        u.mem_map(CHIP, 0x5000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        assert not t.get(P+0xC8) and not t.get(P+0x1C8) and not t.get(P+0x1E28)
        t.put(P+0xC8, PROFILE)
        t.put(P+0x2CC, int(cache), 'B')
        t.put(P+0x3F69, 0, 'B')
        t.go(0x3237C8, 0x3237F4, x0=USER)
        t.go(0x323810, 0x323814, x19=P)
        t.go(0x32387C, 0x323888)
        assert t.get(P+0x1C8) == USER and t.get(USER+8) == P and self.read_gain() == 0

    def read_gain(self):
        t = self.panel
        t.put(CHIP+64, -1, 'f')
        t.go(0x32CAC8, 0x32CB0C, x0=P, x1=CHIP+64, sp=STACK)
        assert t.reg(2) == 11109
        t.go(0x32CB10, 0x32CB74)
        assert t.reg(0) == 0
        return t.get(CHIP+64, 'f')

    def gain(self, body):
        t = self.panel
        assert body == struct.pack('<f', 1)
        t.go(0x32CA18, 0x32CA60, x0=P, x1=CHIP, sp=STACK)
        assert t.reg(2) == 11123
        t.go(0x32CA64, 0x32CAC4)
        assert t.reg(0) == 0 and self.read_gain() == 1

    def matrix(self, body, refresh=None):
        t = self.panel
        assert body == struct.pack('<I9i', 1, *(v << 24 for v in IDENTITY))
        t.go(0x26C178, 0x26C210, x0=P, x1=CHIP, sp=STACK)
        assert t.cpu.mem_read(P+0x2D4, 36) == body[4:] and t.get(P+0x2FC, 'B') == 1
        t.go(0x26C210, 0x26C218)
        assert t.reg(0) == P+16 and t.reg(20) == CHIP
        t.go(0x3004C0, 0x3004CC)
        assert t.reg(0) == 0
        if self.cache:
            t.go(0x26C238, 0x26C264)
            t.go(0x26C268, 0x26C1DC)
            assert not t.get(PROFILE+0x88, 'B')
        else:
            t.go(0x26C238, 0x37F5B0)
            assert (t.reg(0), t.reg(1)) == (PROFILE, CHIP)
            t.go(0x37F5B0, 0x37F5FC)
            t.go(0x37F5FC, 0x37F668)
            assert t.get(PROFILE+0x88, 'B') == 1
            assert t.cpu.mem_read(PROFILE+0x128, 72) == struct.pack('<9q', *(v << 32 for v in IDENTITY))
            # Profile callback and the downstream display notification are modeled.
            t.go(0x37F688, 0x26C2A0)
            t.go(0x26C2A4, 0x26C2A8)
            assert t.reg(0) == P and t.get(P+0x26C, 'I') == 3
            t.go(0x25FFD4, 0x25FFEC)
            t.go(0x260674, 0x26067C)
            assert t.reg(0) == D
            if refresh is not None:
                saved = t.cpu.context_save()
                try:
                    refresh(t)
                finally:
                    t.cpu.context_restore(saved)
            t.go(0x26C2C8, 0x26C1E0)
        t.go(0x26C1E0, 0x26C1F0)
        assert t.reg(0) == 0

    def stub(self, u, pc, size, data):
        k = u.reg_read(reg.UC_ARM64_REG_X1)
        super().stub(u, pc, size, data)
        if pc != 0x35E40 or k not in (99, 100):
            return
        assert self.get(0x48050, 4) == 4 and not self.fw.extra and self.fw.selector == k
        cpu = self.panel.cpu
        saved = cpu.context_save()
        before = cpu.mem_read(BLM, 0x30000)
        try:
            cpu.mem_write(CHIP, self.fw.header)
            (self.matrix if k == 99 else self.gain)(self.fw.header)
        finally:
            cpu.context_restore(saved)
        assert cpu.mem_read(BLM, 0x30000) == before and u.reg_read(reg.UC_ARM64_REG_X0) == 0
        self.color.append(k)



def audit():
    lab = Lab()
    paths(lab.d)
    check_color(lab.d)
    records = Children(lab.cases).records()
    runs, outputs, counts = 0, {}, {}
    for table, record in records.items():
        for cache in (False, True):
            for off in ('before_factory', 'after_factory', 'after_sources'):
                t = lab.new('A' if table == 'B' else 'B')
                r = Color(lab, record, t, off, cache)
                r.run()
                ids = r.verified()
                assert ids == expected_blocks(table, False, True)
                assert r.color == [99, 100] and r.read_gain() == 1
                assert [c[1] for c in r.prc.calls if c[0] == 4] == [5]+[3]*72
                assert len(ids) == len(r.color)+len(r.prc.calls)//2+int(bool(table))
                assert [k for k, *_ in t.receipts] == ['A']+([table] if table else [])
                expected = (table or 'A') if off == 'before_factory' else (
                    table if off == 'after_factory' else None)
                assert t.valid == bool(expected) and r.traces[0][0] == expected
                if expected:
                    assert outputs.setdefault(expected, r.traces[0]) == r.traces[0]
                    t.turn_off()
                    r.light()
                    assert r.traces[1] == r.traces[0] and r.read_gain() == 1
                    r.prc.check_nodes()
                counts.setdefault(table or 'ordinary', []).append(expected)
                runs += 1
    _, a, stats_a, next_a = outputs['A']
    _, b, stats_b, next_b = outputs['B']
    assert len(a) == len(b) == 48012 and [p for p, _ in a] == [p for p, _ in b]
    assert [(p, v) for (p, v), (_, x) in zip(b, a, strict=True) if v != x] == [
        (0x6B8800+12*i+j, 0) for i in range(2016) for j in (0, 4)]
    assert [i for i, (x, y) in enumerate(zip(stats_a, stats_b, strict=True)) if x != y] == [0, 1]
    assert next_a == next_b and len(next_a) == 336
    return dict(scenarios=runs, stock_writer_bytes=SIZE, mixed_bytes=MIXED, stock_children=74,
                matrix='identity', gain=1, reencoded_prc=72, modes=['load_matrix', 'cache_only'],
                off_order=['before_factory', 'after_factory', 'after_sources'],
                mixed_user_calls=76, packed=counts, config_writes=len(b), changed_words=4032,
                async_color_notifications=None, actual_meter_readings=None, actual_screen=None)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
