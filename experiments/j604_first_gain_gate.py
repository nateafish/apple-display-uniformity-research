"""J604 26D5036l. Is the first gain read in the same critical section as 47?

Offline DCP instructions and a local framework replay. Preserve the gain
handler's constructor default. The display, handler, storage service and
scheduler are synthetic. No live requests, changes or exported records.
"""
import json
import struct

import unicorn as uc

from bcal_boot_order_static import DISPLAY, cfg, mandatory, slot, verify
from bcal_hibernate_static import inspect, pointer, verify as host_verify
from bcal_receipt_conditions_static import Sources, intersect
from j604_bcal_gate import D, G, L, M, P, T1, T2, THREAD, check_dispatch
from j604_bcal_gate_outcomes import REJECT
from j604_first_pipe import ACTIVE, BLM, TIME, USER
from j604_first_replay import Pipe
from j604_first_serial import BASE, bind, finish, start
from j604_ucal_neutral import Children
from j604_ucal_panel import Lab, SIZE
from j604_ucal_restore import Restore

HANDLER, CLOSURE, BUFFER, STACK = (BASE+i for i in (0x3400, 0x3500, 0x3600, 0x7F00))
VT = 0x8A14B0


def host(k):
    sym, _ = inspect(k)
    assert 's_get_block' in sym[0xAE98AF0] and 'get_block_dcp' in sym[0xAE7C1DC]
    for table, name in [(0x827A598, 'UnifiedPipeline2'), (0x827B6F8, 'AppleCLCD2'),
                        (0x827C898, 'IOMobileFramebufferShim'), (0x8628480, 'IOMobileFramebufferAP')]:
        assert sym[table-16].endswith(name)
        pointer(k, table+0xA68, 0xAE66640, 0x09F0)
        pointer(k, table+0xD38, 0xAE7C1DC, 0x3719)
        rpc = 0xAE77E78 if name == 'IOMobileFramebufferAP' else 0x9B27044
        pointer(k, table+0xBF0, rpc, 0xFD64)
        assert '3rpcE' in sym[rpc]
    host_verify(k, {
        0xAE98B1C: 'ldr w8, [x9]', 0xAE98B48: 'mov x17, #0xa68', 0xAE98B60: 'mov x2, x8',
        0xAE98B68: 'movk x17, #0x9f0, lsl #48', 0xAE98B6C: 'braa x16, x17',
        0xAE66670: 'cmp w2, #0xbc', 0xAE66674: 'b.eq #0xae666f0', 0xAE6667C: 'mov x25, x2',
        0xAE66680: 'cmp w2, #0x87', 0xAE66684: 'b.ne #0xae66704',
        0xAE66710: 'tbz w8, #0, #0xae66798', 0xAE667F8: 'ldr x9, [x16, #0xd38]',
        0xAE66804: 'mov x2, x25', 0xAE66820: 'movk x17, #0x3719, lsl #48',
        0xAE66824: 'blraa x9, x17', 0xAE7C218: 'mov x26, x2',
        0xAE7C2E0: 'stp w26, w25, [sp, #0x28]', 0xAE7C324: 'mov x17, #0xbf0',
        0xAE7C338: 'mov w1, #0x3932', 0xAE7C33C: 'movk w1, #0x4134, lsl #16',
        0xAE7C34C: 'movk x16, #0xfd64, lsl #48', 0xAE7C350: 'blraa x8, x16',
        0x9B37978: 'mov w1, #0x3230', 0x9B3797C: 'movk w1, #0x4131, lsl #16',
    })


def check(d):
    check_dispatch(d)
    slot(d, DISPLAY, 0x3D8, 0x2971F8, 0x4841)
    for off, target, tag in ((0x58, 0x32CF54, 0x6570), (0x60, 0x32CDD4, 0x1DE),
                             (0x90, 0x32CBF8, 0xA0CE), (0x98, 0x32CBE8, 0x483E)):
        slot(d, VT, off, target, tag)
    verify(d, {
        0x1F5AC4: 'ldr x0, [x10, x9]', 0x1F5ACC: 'ldr x16, [x0, #-0x10]!',
        0x1F5AD8: 'ldp w2, w3, [x21, #8]', 0x1F5AE8: 'mov x17, #0x3d8',
        0x1F5B0C: 'movk x16, #0x4841, lsl #48', 0x1F5B10: 'blraa x10, x16',
        0x297264: 'ldr x0, [x26, #0x6330]', 0x297284: 'bl #0x2753a8',
        0x275410: 'ldr x0, [x25, #0x1e18]', 0x27542C: 'mov w2, wzr',
        0x275440: 'adrp x16, #0x1dc000', 0x275444: 'add x16, x16, #0xdb4',
        0x27546C: 'stp x0, x20, [sp, #0x28]', 0x275480: 'bl #0x1dca04',
        0x1DCDCC: 'ldr x5, [x10, #0x11f0]', 0x1DCDDC: 'ldr x10, [x16, #0x58]!',
        0x325E70: 'add x16, x16, #0xac8', 0x325E80: 'add x16, x16, #0xa18',
        0x325E90: 'mov w1, #0x64', 0x325E98: 'bl #0x326f24', 0x325EA4: 'bl #0x1dc618',
        0x326F6C: 'strb wzr, [x0, #0x18]', 0x326F90: 'adrp x16, #0x8a1000',
        0x326F94: 'add x16, x16, #0x4a0', 0x326F98: 'add x16, x16, #0x10',
        0x32D0D0: 'braaz x6', 0x32CF50: 'braaz x6', 0x32CF98: 'ldrb w9, [x0, #0x18]',
        0x32CE18: 'ldrb w9, [x0, #0x18]', 0x32D0B0: 'bl #0x38c6b8', 0x32CF30: 'bl #0x38c6b8',
    })
    src = Sources(d, regions=[(0x32CA18, 0x32D230), (0x326F24, 0x326FCC), (0x1DC618, 0x1DCDB4)])
    assert [pc for pc, n, bases in src.stores() for obj in bases
            if obj.kind == 'in' and intersect(0x18, 0x19, obj, n)] == [0x326F6C]
    # Mandatory only for the locked branch. The conditional bounds checks
    # and a separate direct branch for other handler flags precede it.
    for a, b, lock, depth, call, dec, release in [
        (0x32CF54, 0x32D0D4, 0x32D02C, 0x32D064, 0x32D068, 0x32D078, 0x32D094),
        (0x32CDD4, 0x32CF54, 0x32CEAC, 0x32CEE4, 0x32CEE8, 0x32CEF8, 0x32CF14),
    ]:
        mandatory(cfg(d, a, b), a, release, lock, depth, call, dec)


class Gain:
    def __init__(self, lab, pipe):
        m = self.m = pipe.m
        bind(m, lab.d)
        for page in (0x326000, 0x32D000):
            m.cpu.mem_map(page, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            m.cpu.mem_write(page, lab.d[page:page+4096])
        m.go(0x1F1648, 0x1F1B7C, x0=int.from_bytes(b'A492', 'big'))
        assert m.reg(16) == 0x1F596C
        m.go(0x326F24, 0x326F80, x0=HANDLER, x1=100, x2=0x32CAC8,
             x3=0x32CA18, x4=P, sp=STACK)
        m.go(0x326F90, 0x326FC8)
        assert [m.get(HANDLER+i) for i in (0x40, 0x48, 0x60)] == [0x32CAC8, 0x32CA18, P]
        assert m.get(HANDLER+0x1C, 'I') == 100 and not m.get(HANDLER+0x18, 'B')
        assert m.get(HANDLER+0x38, 'I') == 4 and m.get(P+0x1E18) == M
        self.actions = []

    def access(self, raw=None, *, blocked=False, thread=T2):
        m = self.m
        write = raw is not None
        if write:
            assert raw == struct.pack('<f', 1.0)
        m.put(THREAD, thread)
        before = m.state()
        m.cpu.mem_write(BUFFER, raw if write else bytes(4))
        # One selected, already matched 4-byte handler. No extra arguments.
        m.cpu.mem_write(CLOSURE+0x20, struct.pack('<5Q', M, BUFFER, 4, 0, 0))
        m.go(0x1DCDF4 if write else 0x1DCDB4, 0x1DCE18 if write else 0x1DCDD8,
             x0=CLOSURE, x1=HANDLER, x2=0, x3=0)
        m.go(0x1DCE20 if write else 0x1DCDE0, 0x1DCE2C if write else 0x1DCDEC)
        assert [m.reg(i) for i in range(6)] == [HANDLER, BUFFER, 4, 0, 0, G]
        begin, stop, wait = ((0x32CDD4, 0x32CF50, 0x32CF30) if write else
                             (0x32CF54, 0x32D0D0, 0x32D0B0))
        m.go(begin, wait if blocked else stop, sp=STACK)
        if blocked:
            assert m.state() == before and m.reg(0) == L+8
            return
        assert m.state() == (thread, before[1]+1)
        assert (m.reg(0), m.reg(1), m.reg(6)) == (P, BUFFER, 0x32CA18 if write else 0x32CAC8)
        m.go(m.reg(6), 0x32CA60 if write else 0x32CB0C)
        assert m.reg(2) == (11123 if write else 11109)
        assert m.state() == (thread, before[1]+1)
        self.actions.append(('set' if write else 'get', int(m.active())))
        m.go(0x32CA64 if write else 0x32CB10, 0x32CAC4 if write else 0x32CB74)
        assert not m.reg(0) and m.state() == (thread, before[1]+1)
        m.go(0x32CEEC if write else 0x32D06C, 0x32CE74 if write else 0x32CFF4)
        assert not m.reg(0) and m.state() == before
        assert m.get(USER+0x1C, 'f') == m.get(BUFFER, 'f')
        return m.get(BUFFER, 'f')

    def read(self):
        return self.access()

    def write(self, raw):
        assert self.access(raw) == 1


class Timed(Restore):
    def __init__(self, lab, gain, pipe, action):
        self.action, self.unlocked = action, []
        super().__init__(lab, gain, pipe)

    def memory(self, u, pc, size, off):
        if off in (0xCAA8, 0xCB10):
            stage = 'size' if off == 0xCAA8 else 'body'
            m = self.panel.m
            assert m.state() == (0, 0)
            self.unlocked.append(stage)
            if stage == self.action:
                self.panel.open()
        super().memory(u, pc, size, off)

    def boundary(self, u, pc, size, data):
        assert self.panel.m.state() == (0, 0)
        super().boundary(u, pc, size, data)
        assert self.panel.m.state() == (0, 0)


def compete(lab):
    rows = []
    for lane in ('mode', 'power', 'attach'):
        pipe = Pipe(lab)
        m, gain = pipe.m, Gain(lab, pipe)
        for active in (False, True):
            if active:
                pipe.open()
            owner = start(m, lane, T1)
            if not active and lane != 'attach':
                m.go(0x27F904, 0x27F918, x0=D, x1=1)
                assert m.get(TIME, 'B') == 1 and not m.get(ACTIVE, 'B')
            trace = pipe.trace.copy()
            for raw in (None, struct.pack('<f', 1.0)):
                gain.access(raw, blocked=True)
                assert m.state() == (T1, 1) and pipe.trace == trace
            # Same owner can recurse, so a shared lock does not universally
            # exclude work issued from a synchronous callback.
            assert gain.access(thread=T1) == 0
            assert m.state() == (T1, 1)
            finish(m, lane, T1, owner)
            assert m.state() == (0, 0) and gain.read() == 0
            assert m.active() == active
            rows.append((lane, active))
    return rows


def trial(lab, raw, key, action):
    pipe = Pipe(lab)
    m, gain = pipe.m, Gain(lab, pipe)
    if action == 'on':
        pipe.open()
    if action == 'delivery':
        pipe.at_delivery = pipe.open
    if action == 'off_before_delivery':
        pipe.open()
        pipe.at_delivery = m.turn_off
    replay = Timed(lab, gain, pipe, action)
    route = replay.query(raw, padded=True)
    at_get = int(action in ('on', 'off_before_delivery'))
    at_set = int(at_get or action in ('size', 'body'))
    at_check = int(action in ('on', 'size', 'body', 'delivery'))
    if raw is None:
        assert route == 'absent' and gain.actions == [('get', at_get)]
        assert not m.receipts and replay.unlocked == ['size']
        return dict(gain=gain.actions, result=route)
    assert route == 'replayed'
    assert replay.unlocked == ['size', 'body'] and replay.aggregate == [1]
    assert gain.actions == [('get', at_get), ('set', at_set), ('get', at_check)]
    assert [v for pc, _, v, _ in pipe.trace if pc == 0x2D7C5C] == [at_check]
    assert replay.seen == [REJECT if at_check else 0]
    n = 0 if at_check else SIZE
    assert m.receipts == [(key, replay.seen[0], n, n)]
    assert m.valid == (not at_check) and not m.state()[1]
    if m.active():
        m.turn_off()
    retry = Timed(lab, gain, pipe, 'retry')
    assert retry.query(raw, padded=True) == 'direct' and not retry.unlocked
    assert len(m.receipts) == 1 and gain.actions[-1] == ('get', 0)
    return dict(gain=gain.actions[:-1], active_at_47=at_check,
                result='reject' if at_check else 'accept', retry_size_reads=0)


def audit():
    lab = Lab()
    host(lab.host)
    check(lab.d)
    rows = compete(lab)
    records = Children(lab.cases).records()
    out = {}
    for name in ('on', 'size', 'body', 'delivery', 'off_before_delivery', 'off'):
        a, b = (trial(lab, records[k], k, name) for k in 'AB')
        assert a == b
        out[name] = b
    for name in ('off', 'on'):
        out[name+'_empty'] = trial(lab, None, None, name)
    return dict(contentions=len(rows)*2, reads_by_owner=len(rows), trials=14, cases=out)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
