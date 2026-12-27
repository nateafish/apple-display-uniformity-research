"""J604, offline only. Follow the PRC commands after the last user BCAL.

Replay the normal-mode handlers on the same simulated pipe and BLM as #47.
Allocator, logging, dispatch and the boundaries in j604_ucal_panel are modeled.
No display I/O, persistence, export or attempt to run a calibration service.
"""
import json
import struct
import sys

import unicorn as uc
import unicorn.arm64_const as reg

from j604_bcal_gate import P
from j604_ucal_panel import BLM, OUT, Dispatch, Lab, SIZE, expected_blocks
from lec_axis_consumer_static import slot
from pza_timing_override import MAIN, SECONDARY, verify

BUF = 0x1800000
ARGS, OBJ, SP, POOL = BUF+0x800, BUF+0x900, BUF+0x10000, BUF+0x11000
LIST, NODE, END = P+0x160C0, 0xC30, 0x2FE000
ALLOC, RELEASE, LOG = 0x2AE54, 0x2B144, 0x30938
SLOTS = [(0x873B38, 0x60, 0x2362D8, 0x1DE), (0x873D08, 0x60, 0x235568, 0x1DE),
         (SECONDARY, 0x6C0, 0x2FEC04, 0x2855), (SECONDARY, 0x718, 0x2FE6F0, 0x488D),
         (MAIN, 0x1318, 0x2FEC0C, 0x566C)]


def paths(d):
    for args in SLOTS:
        slot(d, *args)
    verify(d, {
        0x1DCE1C: 'ldr x10, [x16, #0x60]!',
        0x237CB0: 'mov w8, #3', 0x237CD0: 'str w8, [x0, #0x1c]',
        0x237CD4: 'mov w8, #0x60c', 0x237CE8: 'str w8, [x0, #0x38]',
        0x237D28: 'adrp x16, #0x236000', 0x237D2C: 'add x16, x16, #0x730',
        0x237D38: 'stp x16, xzr, [x22, #0x48]', 0x237E88: 'bl #0x1dc618',
        0x237DF0: 'mov w8, #5', 0x237E10: 'mov w8, #0x134',
        0x237E74: 'adrp x16, #0x235000', 0x237E78: 'add x16, x16, #0x9c0',
        0x237E80: 'stp x16, xzr, [x24, #0x48]', 0x237ED0: 'bl #0x1dc618',
        0x2359D4: 'mov x17, #0x718', 0x2359E0: 'movk x16, #0x488d, lsl #48',
        0x236904: 'mov x17, #0x6c0', 0x236928: 'movk x16, #0x2855, lsl #48',
        0x2FEF44: 'mov x17, #0x1318', 0x2FEF60: 'movk x16, #0x566c, lsl #48',
    })
    for pc, name in [(0x843C00, b'prc_set_tab_config\0'), (0x843C5E, b'temperatures\0'),
                     (0x843C6B, b'backlight levels\0'), (0x843C7C, b'durations\0'),
                     (0x843CA0, b'virtual IOMFBStatus IOMFB::UPPipeDCP_H16GSC::prc_set_normal_mode_LUTs(')]:
        assert d.startswith(name, pc)


class PRC:
    def __init__(self, d, t):
        self.t, self.u = t, t.cpu
        self.calls, self.live, self.packed = [], set(), {}
        self.n = 0
        assert t.get(P+0x3D98) == BLM and t.get(BLM+8) == P+16
        assert not t.get(LIST) and not t.get(LIST+8, 'I')
        for page in (0x2FE000, 0x269000, 0x236000, 0x235000, 0x2A000, 0x2B000, 0x30000, 0x5000):
            if not any(lo <= page <= hi for lo, hi, _ in self.u.mem_regions()):
                self.u.mem_map(page, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
                self.u.mem_write(page, d[page:page+4096])
            assert self.u.mem_read(page, 4096) == d[page:page+4096]
        self.u.mem_map(BUF, 0x91000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        t.put(OBJ+8, P+16)

    def model(self, u, pc, size, data):
        v = self.t.reg(0)
        if pc == ALLOC:
            assert v == NODE and (self.n+1)*NODE <= 0x80000
            addr = POOL+self.n*NODE
            self.n += 1
            self.live.add(addr)
            u.reg_write(reg.UC_ARM64_REG_X0, addr)
        elif pc == RELEASE:
            self.live.remove(v)
        else:
            assert pc == LOG
        u.reg_write(reg.UC_ARM64_REG_PC, u.reg_read(reg.UC_ARM64_REG_LR))

    def run(self, start, stop=END, stack=SP):
        u = self.u
        u.reg_write(reg.UC_ARM64_REG_SP, stack)
        u.reg_write(reg.UC_ARM64_REG_LR, END)
        u.ctl_flush_tb()
        u.emu_start(start, stop, count=60000)
        assert u.reg_read(reg.UC_ARM64_REG_PC) == stop
        if stop == END:
            assert self.t.reg(0) == 0 and u.reg_read(reg.UC_ARM64_REG_SP) == stack

    def configure(self, raw, extra):
        t = self.t
        assert not extra and len(raw) == 308
        assert [t.get(BUF+off, 'I') for off in (0x64, 0xC8, 0x12C, 0x130)] == [8, 1, 9, 1]
        t.go(0x2359C0, 0x2359C4, x0=OBJ, x1=BUF)
        assert t.reg(0) == P+16
        self.run(0x2FE6F0)
        assert not self.live and not t.get(LIST) and not t.get(LIST+8, 'I')
        for src, dst, length, count in [(4, 0x3FE4, 8, 0x4004), (0x68, 0x4008, 1, 0x4048),
                                        (0xCC, 0x404C, 9, 0x40AC)]:
            assert t.get(P+count, 'I') == length
            assert self.u.mem_read(P+dst, 4*length) == raw[src:src+4*length]
        assert t.get(P+0x40B0, 'I') == 1
        self.packed.clear()

    def lut(self, raw, extra):
        t, u = self.t, self.u
        assert len(raw) == 1548 and len(extra) == 5
        _, temp, dur, bl, mode = extra
        assert extra == (0, temp, dur, 0, 1)
        u.mem_write(ARGS, struct.pack('<5Q', *extra))
        t.go(0x236730, 0x2368EC, x0=OBJ, x1=BUF, x2=ARGS, x3=5, sp=SP, lr=END)
        t.go(0x2368F0, 0x2368F8)
        t.go(0x236910, 0x236914)
        args = temp, bl, dur
        assert tuple(t.reg(i) for i in range(6)) == (P+16, BUF, *args, mode)
        self.run(0x2FEC04, 0x2FEF2C)
        node = t.get(LIST)
        assert node == t.reg(25) and node in self.live and t.get(node+12, 'I') == 2
        # The table configuration requests one input. Its companion is made
        # from the same data by a second call on the main interface.
        saved = u.context_save()
        t.go(0x2FEF30, 0x2FEF38)
        t.go(0x2FEF50, 0x2FEF60)
        assert tuple(t.reg(i) for i in range(6)) == (P, BUF, *args, 0)
        self.run(0x2FEC0C, stack=SP-0x2000)
        u.context_restore(saved)
        u.ctl_flush_tb()
        u.emu_start(0x2FEF68, END, count=40)
        assert u.reg_read(reg.UC_ARM64_REG_PC) == END and t.reg(0) == 0
        assert u.reg_read(reg.UC_ARM64_REG_SP) == SP
        assert args not in self.packed
        packed = b''.join(raw[4+514*i:4+514*(i+1)]+bytes(2) for i in range(3))
        self.packed[args] = packed
        assert u.mem_read(node, NODE-8) == struct.pack('<4I', *args, 3)+packed*2
        assert len(self.live) == t.get(LIST+8, 'I') == len(self.packed)

    def check_nodes(self):
        seen, keys = set(), set()
        node = self.t.get(LIST)
        while node:
            assert node in self.live and node not in seen
            seen.add(node)
            a, b, c, mask = struct.unpack('<4I', self.u.mem_read(node, 16))
            key = a, b, c
            assert mask == 3 and key not in keys
            keys.add(key)
            assert self.u.mem_read(node+16, NODE-24) == self.packed[key]*2
            node = self.t.get(node+0xC28)
        assert seen == self.live and len(seen) == 72
        assert keys == set(self.packed) == {(i, 0, j) for i in range(8) for j in range(9)}

    def handle(self, src, key, raw, extra):
        t, u = self.t, self.u
        u.mem_write(BUF, raw)
        saved, old = u.context_save(), u.mem_read(BLM, 0x30000)
        touched = []

        def access(cpu, kind, address, size, value, context):
            touched.append((kind, address))

        hooks = [u.hook_add(uc.UC_HOOK_CODE, self.model, begin=pc, end=pc)
                 for pc in (ALLOC, RELEASE, LOG)]
        hooks += [u.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, access, begin=p, end=q)
                  for p, q in [(BLM, BLM+0x2FFFF), (OUT, OUT+0xFFFFFF)]]
        try:
            (self.configure if key == 5 else self.lut)(raw, extra)
        except Exception:
            print('stopped at', hex(u.reg_read(reg.UC_ARM64_REG_PC)), file=sys.stderr)
            raise
        finally:
            for hook in hooks:
                u.hook_del(hook)
            u.context_restore(saved)
        assert not touched and u.mem_read(BLM, len(old)) == old and t.get(P+0x3D98) == BLM
        if len(self.packed) == 72:
            self.check_nodes()
        self.calls.append((src, key, raw, extra))
        return 0


class Combined(Dispatch):
    def __init__(self, lab, record, panel, when):
        super().__init__(lab, record, panel, when)
        self.prc = PRC(lab.d, panel)

    def stub(self, u, pc, size, data):
        key = u.reg_read(reg.UC_ARM64_REG_X1)
        super().stub(u, pc, size, data)
        if pc == 0x35E40 and key in (3, 5):
            assert key == self.fw.selector
            status = self.prc.handle(self.get(0x48050, 4), key, self.fw.header, self.fw.extra)
            assert status == u.reg_read(reg.UC_ARM64_REG_X0)



def audit():
    lab = Lab()
    paths(lab.d)
    totals = runs = 0
    results, outputs = {}, {}
    for table in (None, 'A', 'B'):
        packed = []
        for when in ('before_factory', 'after_factory', 'after_sources'):
            t = lab.new('A' if table == 'B' else 'B')
            r = Combined(lab, lab.cases.case(table), t, when)
            ev = r.run()
            assert r.verified() == expected_blocks(table, False, True)
            assert ev[-2:] == [('power', 1), ('normal', 1)]
            if table:
                ix, = [i for i, e in enumerate(ev) if e[:3] == ('block', 4, 47)]
                assert [e[2] for e in ev[ix+1:] if e[0] == 'block'] == [5]+[3]*72
            calls = r.prc.calls
            assert [(s, k) for s, k, _, _ in calls] == [
                (s, k) for s in (2, 4) for k in [5]+[3]*72]
            assert [c[1:] for c in calls[:73]] == [c[1:] for c in calls[73:]]
            assert r.prc.n == 144 and len(r.prc.live) == 72
            r.prc.check_nodes()
            (result, trace, stats, swap), = r.traces
            packed.append(result)
            if result:
                assert t.output == result and t.receipts[-1] == (result, 0, SIZE, SIZE)
                assert outputs.setdefault(result, (trace, stats, swap)) == (trace, stats, swap)
            else:
                assert not t.valid and t.receipts[-1][2:] == (0, 0)
            totals += len(calls)
            runs += 1
        assert packed == ([table, table, None] if table else ['A', None, None])
        results[table or 'ordinary'] = packed
    assert (runs, totals) == (9, 1314)
    a, b = outputs['A'], outputs['B']
    assert len(a[0]) == len(b[0]) == 48012 and a[2] == b[2] and len(b[2]) == 336
    assert [p for p, _ in a[0]] == [p for p, _ in b[0]]
    assert [(p, x) for (p, x), (_, y) in zip(b[0], a[0], strict=True) if x != y] == [
        (0x6B8800+12*i+j, 0) for i in range(2016) for j in (0, 4)]
    return dict(scenarios=runs, calls=totals, sources=[2, 4], calls_per_round=73,
                temperatures=8, backlight_levels=1, durations=9, tables_per_round=72,
                packed_copies_per_table=2, prior_tables_released=72, prc_accesses_blm=0,
                prc_accesses_output=0, packed_valid=results,
                off_order=['before_factory', 'after_factory', 'after_sources'],
                later_async_effects=None, optical_dimming=None)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
