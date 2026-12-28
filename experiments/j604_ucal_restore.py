"""J604 offline v5 replay at the separate framework gain query.

The record is a local in-memory return value. No storage, macOS service,
physical panel or calibration session is touched. User-gain and backlight
objects are separate simulated objects. Other blocks get modeled success.
"""
import json
import struct
import sys

import unicorn as uc
import unicorn.arm64_const as reg

from j604_bcal_gate_outcomes import REJECT
from j604_ean_gain import GAIN, NO_RECORD, B, OB, SP, TMP, DSP, P, USER, Session, checks
from j604_loader_cycle import ERROR
from j604_loader_save import Save
from j604_ucal_panel import Dispatch, Lab, SIZE, expected_blocks


class Gain:
    stack = DSP

    def __init__(self, d, control):
        s = self.s = Session(d, control)
        self.buf = DSP+0x800
        assert s.get(USER+0x1C, 'f') == 0 and s.state_value() == 1 and self.read() == 0

    def read(self):
        s, p = self.s, self.buf
        s.put(p, -1.0, 'f')
        s.go(0x32CAC8, 0x32CB0C, x0=P, x1=p, sp=self.stack)
        assert s.reg(2) == 11109
        s.go(0x32CB10, 0x32CB60)
        return s.get(p, 'f')

    def write(self, raw):
        s, p = self.s, self.buf
        assert raw in tuple(struct.pack('<f', v) for v in (0, 0.75, 0.92, 0.98, 1, 1.04, 1.08))
        s.cpu.mem_write(p, raw)
        s.go(0x32CA18, 0x32CA60, x0=P, x1=p, sp=self.stack)
        assert (s.reg(2), s.reg(3)) == (11123, 0x84626C)
        s.go(0x32CA64, 0x32CAAC)
        assert self.read() == struct.unpack('<f', raw)[0]


class Restore(Save):
    def __init__(self, lab, gain, panel):
        # Save normally puts parser data at a fixed address in its scratch
        # space. Here its scratch is unused. A separate allocation holds each
        # returned in-memory record, including the larger mixed layout.
        super().__init__(lab.v, bytes(4))
        self.gain, self.panel = gain, panel
        self.seen = []
        self.put(OB+0xF60, 1)
        self.reads = []
        # Synthetic globals and read-only service replies. The original
        # framework computes the word count, allocation and requested bytes.
        self.u.mem_map(0x1E01E5000, 4096, uc.UC_PROT_READ)
        self.put(0x1E01E5F08, TMP+8)
        self.put(0x1E023DF30, TMP+16)
        for off in (0xCA18, 0xCA2C, 0xCA54, 0xCA60, 0xCAA8, 0xCAD4, 0xCB10, 0xCB28, 0xCB8C):
            self.u.hook_add(uc.UC_HOOK_CODE, self.memory, off, begin=B+off, end=B+off)

    def memory(self, u, pc, size, off):
        result = 0
        x = self.x(0)
        if off == 0xCA18:
            result = 11
        elif off == 0xCA2C:
            assert self.x(1) == 11
            result = 12
        elif off == 0xCA54:
            assert x == 12
            self.put(self.x(3), 13, 'I')
        elif off == 0xCA60:
            assert x == 12
        elif off == 0xCAA8:
            assert x == 13 and self.get(self.x(2)) == int.from_bytes(b'UCAL', 'big')
            self.put(self.x(6), len(self.data))
            self.reads.append('size')
        elif off == 0xCAD4:
            assert x == len(self.data) and x > 0
            result = self.addr = self.alloc(x)
            self.reads.append('allocated')
        elif off == 0xCB10:
            ptr = self.x(2)
            assert x == 13 and self.get(ptr+8) == self.addr
            assert self.get(ptr+16) == len(self.data)
            u.mem_write(self.addr, self.data)
            self.reads.append('body')
        else:
            assert x == 13 and off == (0xCB8C if self.data else 0xCB28)
            self.reads.append('closed')
        u.reg_write(reg.UC_ARM64_REG_X0, result)
        u.reg_write(reg.UC_ARM64_REG_PC, pc+4)

    def boundary(self, u, pc, size, data):
        assert pc not in (B+0xC7DC, B+0xC05C, B+0xCBF0, B+0xCCB4, B+0xCD20)
        if pc == B+0xBE88:
            key, ptr, n = self.x(1), self.x(2), self.x(3)
            if key == 100:
                self.gain.write(bytes(u.mem_read(ptr, n)))
            if key == 47:
                frame = bytes(u.mem_read(ptr, n)), bytes(u.mem_read(self.get(ptr+0x110), 32768))
                status = self.panel.receive(*frame)
                self.errors[47] = ERROR if status else 0
                self.seen.append(status)
        super().boundary(u, pc, size, data)

    def query(self, raw, padded=False):
        out = TMP+0x100
        self.run(B+0xCEF4, B+0xD044, x0=GAIN, x1=out)
        assert self.x(0) == 0 and self.get(out) == 4
        self.run(B+0xBFF0, B+0xC234, x19=0xE00002C2, x20=OB, x21=out, x22=4, x23=0,
                 x24=0, x25=SP+0x20, x26=GAIN, x29=SP+0x160)
        args = [OB, 100, SP+0x20, 4, 0, 0]
        assert [self.x(i) for i in range(6)] == args
        first = self.gain.read()
        self.put(SP+0x20, first, 'f')
        self.run(B+0xC238, B+(0xBF44 if first else 0xC24C), x0=0)
        if first:
            assert self.get(out, 'f') == first and self.x(19) == 0 and not self.events and not self.reads
            return 'direct'
        assert [self.x(i) for i in range(2)] == [SP+0xF0, SP+0xEC]
        self.data = (raw or b'')+bytes((-len(raw)) % 4096 if raw and padded else 0)
        self.run(B+0xC24C, B+0xC250)
        if raw is None:
            assert self.x(0) == NO_RECORD and self.reads == ['size', 'closed']
            self.run(B+0xC250, B+0xBF44)
            assert self.x(19) == NO_RECORD and not self.events
            return 'absent'
        assert self.x(0) == 0 and self.reads == ['size', 'allocated', 'body', 'closed']
        assert self.get(SP+0xF0) == self.addr and self.get(SP+0xEC, 'I') == len(self.data)//4
        self.run(B+0xC250, B+0xC674)
        assert [self.x(i) for i in range(4)] == [OB, self.addr, len(raw), 0]
        self.u.emu_start(B+0xC674, B+0xC710, timeout=5_000_000, count=5_000_000)
        assert self.u.reg_read(reg.UC_ARM64_REG_PC) == B+0xC710
        assert self.aggregate == [1] and [self.x(i) for i in range(6)] == args
        second = self.gain.read()
        self.put(SP+0x20, second, 'f')
        self.run(B+0xC714, B+0xC688, x0=0)
        assert self.get(out, 'f') == second and self.x(19) == 0
        return 'replayed'



class EndToEnd(Dispatch):
    def __init__(self, lab, raw, gain):
        super().__init__(lab, raw, lab.new('A'), 'before_factory')
        self.gain = gain

    def stub(self, u, pc, size, data):
        k = u.reg_read(reg.UC_ARM64_REG_X1)
        super().stub(u, pc, size, data)
        if pc == 0x35E40 and k == 100:
            assert self.fw.selector == 100
            self.gain.write(self.fw.header)


def mixed_control(cases):
    # Nonzero synthetic gain, for a separate test of the framework branch.
    part = cases.ordinary[-1]
    assert part[-4:] == bytes(4)
    try:
        cases.ordinary[-1] = part[:-4]+struct.pack('<f', 0.75)
        return cases.case('B')
    finally:
        cases.ordinary[-1] = part


def audit():
    lab = Lab()
    control = checks(lab.d)
    calls = failures = 0
    for key, only in ((None, False), ('A', True), ('B', True), ('A', False), ('B', False)):
        raw = lab.cases.case(key, only=only)
        for padded in (False, True):
            for active in (False, True):
                g = Gain(lab.d, control)
                seed = 'A' if key == 'B' else 'B'
                t = lab.new(seed)
                if not active:
                    t.turn_off()
                m = Restore(lab, g, t)
                assert m.query(raw, padded) == 'replayed'
                ids = expected_blocks(key, only, True)
                assert m.events == [('block', k) for k in ids]
                assert m.per_block == ([] if only else [1]*74)+([int(not active)] if key else [])
                if key:
                    assert m.seen == [REJECT if active else 0]
                    assert t.valid == (not active)
                    assert t.current == (seed if active else key)
                    assert len(m.frames) == 1 and m.frames[0][1][:SIZE] == lab.cases.pair[key][255:-1]
                    failures += int(active)
                else:
                    assert not m.seen and not m.frames and t.valid and t.current == seed
                assert t.active() == active and g.read() == 0
                calls += 1
    assert (calls, failures) == (20, 8)
    # Use the same v5 object at initial load and during a later query. If the
    # gain object changes, this does not imply the BLM also changes in vivo.
    trials = {}
    for name in ('zero', 'nonzero', 'new_gain_object', 'new_gain_off', 'no_record'):
        raw = lab.cases.case('B') if name == 'zero' else mixed_control(lab.cases)
        g = Gain(lab.d, control)
        r = EndToEnd(lab, raw, g)
        r.run()
        assert r.verified() == expected_blocks('B', False, True)
        t = r.panel
        assert t.active() and t.valid and t.current == t.output == 'B'
        assert g.read() == (0 if name == 'zero' else 0.75)
        if name in ('new_gain_object', 'new_gain_off', 'no_record'):
            g = Gain(lab.d, control)
        if name == 'new_gain_off':
            t.turn_off()
        m = Restore(lab, g, t)
        outcome = m.query(None if name == 'no_record' else raw, padded=True)
        if name in ('no_record', 'nonzero'):
            assert outcome == ('absent' if name == 'no_record' else 'direct')
            assert t.valid and not m.seen and not m.events and len(t.receipts) == 2
        else:
            assert outcome == 'replayed' and m.aggregate == [1]
            assert m.events == [('block', k) for k in expected_blocks('B', False, True)]
            assert m.seen == [REJECT if t.active() else 0]
            assert len(t.receipts) == 3 and t.receipts[-1][0] == 'B'
            assert t.valid == (not t.active())
        assert t.current == 'B' and t.zones() == lab.zones['B']
        assert g.read() == (0 if name in ('zero', 'no_record') else 0.75)
        trials[name] = dict(query=outcome, calls47=len(m.seen), valid=t.valid)
        if t.active():
            t.turn_off()
        r.light()
        assert r.traces[-1][0] == ('B' if t.valid else None)
    return dict(record_cases=calls, per_item_rejections=failures, success_despite_reject=failures,
                power_calls_during_query=0, after_B=trials, actual_queries_with_v5=None,
                storage_model='memory service, framework reader executed')


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
