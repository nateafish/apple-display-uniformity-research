"""26D5036l J604. Trace the other user blocks in the first-gain replay.

Same private emulated pipeline throughout. Simulate EAN, profile callbacks,
timer/queue conditions, allocation, external messaging and completion. Never
start a service, issue a request to a device or persist the memory records.
"""
from itertools import product
import json
import struct

import unicorn as uc

from bcal_adcl_result_static import continuations
from j604_bcal_gate import D, P, verify
from j604_first_replay import ACTIVE, BLM, Pipe, REJECT
from j604_ucal_neutral import CHIP, PROFILE, Children, Color, check_color
from j604_ucal_panel import Lab, expected_blocks
from j604_ucal_prc import PRC, paths
from j604_ucal_restore import B, Restore

NODE = CHIP+0x5000
ROUTES = ('cache', 'pending', 'timer', 'reason19')


class Replay(Restore):
    def __init__(self, lab, pipe, route):
        super().__init__(lab, pipe.gain, pipe.m)
        m = self.m = pipe.m
        self.route, self.cache = route, route == 'cache'
        self.prc = PRC(lab.d, m)
        self.handled = []
        self.refreshed = []
        for a in (0x26C000, 0x37F000, 0x25F000, 0x29B000, 0x281000, 0x292000, 0x1E1000):
            if not any(l <= a <= h for l, h, _ in m.cpu.mem_regions()):
                m.cpu.mem_map(a, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
                m.cpu.mem_write(a, lab.d[a:a+4096])
        m.cpu.mem_map(CHIP, 0x7000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        assert not m.get(P+0xC8) and not m.get(P+0x1E28)
        m.put(P+0xC8, PROFILE)
        m.put(P+0x2CC, int(self.cache), 'B')
        assert not m.get(P+0x3F69, 'B')
        assert m.get(D+0x6330) == P
        if route == 'pending':
            m.put(D+0x6138, 1, 'B')
        if route == 'timer':
            m.put(D+0x6588, NODE+0x1000)
            m.put(NODE+0x1000, NODE)
        if route == 'reason19':
            m.put(D+0x4771, 1, 'B')
            m.put(D+0x4290, NODE)
            m.put(NODE+0x48C, 19, 'I')

    def refresh(self, m):
        # Called by the matrix notification before its normal return.
        assert m.reg(0) == D and m.get(P+0x1ED0, 'B') == m.get(P+0x35C, 'B') == 1
        self.refreshed.append(self.route)
        if self.route == 'pending':
            m.go(0x26067C, 0x29B148)
            return
        m.go(0x26067C, 0x29B0E8)
        assert m.reg(0) == P+16
        m.go(0x2FE054, 0x2FE060)
        m.go(0x29B108, 0x29B114)
        assert m.reg(0) == P+16
        m.go(0x2FDC20, 0x2FDC2C)
        m.go(0x29B134, 0x29B16C)
        if self.route == 'timer':
            if not m.active():
                m.go(0x29B170, 0x29B148)
            else:
                m.go(0x29B170, 0x2810A0)
                # Model a zero reply from +0x138 and the elapsed time
                # returned by the two time callbacks. Stop at scheduling.
                m.go(0x2810C0, 0x2810F4, x0=0)
                m.go(0x281148, 0x2811A4)
                assert m.reg(0) == NODE and m.get(NODE+0x28, 'I') > 0
                m.go(0x2811A8, 0x2811C4)
                m.go(0x2811C8, 0x29B148)
            assert m.get(D+0x6138, 'B') == 1
        else:
            assert self.route == 'reason19'
            m.go(0x29B170, 0x29B19C)
            m.go(0x29B1A0, 0x29B1B8)
            assert [m.reg(i) for i in range(3)] == [D, 19, 0]
            m.go(0x2928BC, 0x2928F0)
            m.go(0x2928F4, 0x2928FC)
            m.go(0x292900, 0x1E1E7C, x0=0)
            assert m.reg(22) == 19
            m.go(0x1E1E80, 0x1E1ED4, x0=0)
            assert m.reg(8) == NODE and m.reg(9) == 19
            m.go(0x1E1ED4, 0x1E1E14)
            assert m.reg(0) == 0

    def boundary(self, u, pc, size, data):
        if pc != B+0xBE88:
            return super().boundary(u, pc, size, data)
        key, p, n, args, count = (self.x(j) for j in range(1, 6))
        m = self.m
        before = m.cpu.mem_read(BLM, 0x30000)
        body = bytes(u.mem_read(p, n))
        assert count == (5 if key == 3 else 0)
        self.handled.append(key)
        if key in (3, 5):
            extra = struct.unpack('<5I', u.mem_read(args, 20)) if count else ()
            assert self.prc.handle('gain', key, body, extra) == 0
        elif key == 99:
            m.cpu.mem_write(CHIP, body)
            Color.matrix(self, body, self.refresh)
        else:
            assert key in (100, 47)
        super().boundary(u, pc, size, data)
        if key != 47:
            assert before == m.cpu.mem_read(BLM, 0x30000)
        assert m.get(P+0x3D98) == BLM


def trial(lab, records, route, active, key):
    pipe = Pipe(lab)
    if active:
        pipe.open()
    m = pipe.m
    replay = Replay(lab, pipe, route)
    seen = []
    def touch(cpu, kind, addr, size, value, _):
        seen.append((replay.handled[-1] if replay.handled else None, kind, addr))

    hooks = [m.cpu.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, touch, begin=a, end=a)
             for a in (ACTIVE, BLM+0x1D0)]
    try:
        assert replay.query(records[key], padded=True) == 'replayed'
    finally:
        for h in hooks:
            m.cpu.hook_del(h)
    assert replay.handled == expected_blocks(key, False, True)
    assert replay.events == [('block', k) for k in replay.handled]
    assert replay.refreshed == ([] if route == 'cache' else [route])
    assert replay.aggregate == [1] and m.active() == active and pipe.gain.read() == 1
    assert len(replay.prc.calls) == 73 and len(replay.prc.live) == 72
    assert all(k == 47 for k, _, _ in seen)
    assert [(k, kind) for k, kind, a in seen if a == ACTIVE] == (
        [(47, uc.UC_MEM_READ)] if key else [])
    assert replay.seen == ([REJECT if active else 0] if key else [])
    assert m.valid == (not key or not active) and m.output == 'A'
    assert m.current == ('A' if active or not key else key)
    assert m.mask() == (2 if key and not active else 0)
    before = m.valid
    if active:
        m.turn_off()
        m.start(False)
    m.static()
    m.check_controls()
    assert m.valid == before and m.zones() == lab.zones[m.current]
    return len(replay.events), bool(key and not m.valid)


def audit():
    lab = Lab()
    paths(lab.d)
    check_color(lab.d)
    continuations(lab.d)
    verify(lab.d, {0x25FFE4: 'strb w9, [x8]', 0x25FFE8: 'strb w9, [x0, #0x35c]',
                   0x2811CC: 'strb w0, [x21, #0x138]', 0x1E1ED4: 'b.eq #0x1e1e84'})
    records = Children(lab.cases).records()
    runs = [trial(lab, records, *cfg) for cfg in product(ROUTES, (False, True), records)]
    assert len(runs) == 24 and sum(bad for _, bad in runs) == 8
    assert sum(n for n, _ in runs) == 8*(75+76+76)
    return dict(cases=len(runs), submitted_blocks=sum(n for n, _ in runs),
                prc_handled=73*len(runs), mixed_rejected=8, mixed_accepted=8, ordinary=8,
                live_calibration=None, asynchronous_callbacks=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
