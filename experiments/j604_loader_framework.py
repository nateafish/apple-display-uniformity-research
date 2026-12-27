"""J604 26D5036l. Check framework grouping and results in private guest memory.

The loader reads its local inputs through the same model as j604_loader_cycle.
The two framework methods run as instructions only. Stop before any system
operation, supply outcomes in memory, and compare the two sides byte for byte.
No display service, kernel method, calibration write or content export.
"""
from collections import Counter
import json
import struct

import unicorn as uc
import unicorn.arm64_const as reg

from bcal_loader_sources_static import slices
from factory_bcal import local_record, payload, split_adcl
from j604_bcal_pair import make_pair
from j604_calibration_blocks import functions
from j604_calibrator_toolbox import B, BUF, FB, IO, OB, SP, TMP, Fragment, Images
from j604_loader_cycle import DISPLAY, ERROR, assets, user_layout
from j604_loader_launch import Launch

AUX = TMP+0x100
END = B+0x9FF0


def sites(v):
    f, labels = functions()
    for name, off in [('SetBlock', 0x3054), ('RequestPowerChange', 0x27B0)]:
        ops = f['_IOMobileFramebuffer'+name]
        assert len(ops) == 7 and ops[3].startswith('braaz ') and ops[6] == 'ret'
        assert labels['_IOMobileFramebuffer'+name] == B+off
    v.check({B+k: op for k, op in {
        0x3058: 'ldr x6, [x0, #0xf58]', 0x27B4: 'ldr x2, [x0, #0xe20]',
        0x55DC: 'adrp x16, #0x1b6cc9000', 0x55E0: 'add x16, x16, #0x4c8',
        0x55E8: 'str x16, [x0, #0xf58]', 0x539C: 'adrp x16, #0x1b6cc8000',
        0x53A0: 'add x16, x16, #0x50c', 0x53A8: 'str x16, [x0, #0xe20]',
        0x8520: 'mov x19, x0', 0x8574: 'blraaz x8', 0x8590: 'bl #0x1b811c730',
        0x952C: 'blraa x16, x17', 0x954C: 'bl #0x1b80f93f0',
        0x95E8: 'bl #0x1b811c720', 0x9604: 'b.eq #0x1b6cc95b8',
    }.items()})
    v.label(FB, B+0x850C, '_kern_RequestPowerChange')
    v.label(FB, B+0x94C8, '_kern_SetBlock')
    v.label(IO, v.stub(0x1B811C720), '_IOConnectCallMethod')
    v.label(IO, v.stub(0x1B811C730), '_IOConnectCallScalarMethod')
    assert f['_kern_RequestPowerChange'][(0x8550-0x850C)//4] == 'bl _core_analytics_send_data'


class Framework(Fragment):
    """Compare one simulated call and its return. Never interpret guest addresses on the host."""
    def __init__(self, v, *, analytics):
        super().__init__(v, B+0x2000, B+0x3000, B+0x8000, B+0x9000)
        self.analytics = analytics
        self.calls = []
        self.u.mem_map(0x1E023D000, 4096, uc.UC_PROT_READ)
        self.u.mem_map(0x1E2161000, 4096, uc.UC_PROT_READ)
        self.put(0x1E023DCA8, TMP)
        self.put(TMP, 73)
        self.put(OB+0x14, 0, 'I')  # no connection
        self.put(OB+0xF70, 1)
        for off in (0x8550, 0x8574, 0x8590, 0x952C, 0x954C, 0x95E8):
            self.u.hook_add(uc.UC_HOOK_CODE, self.model, begin=B+off, end=B+off)

    def model(self, u, pc, size, _):
        x, y, z, w, p, n = (self.x(i) for i in range(6))
        result = 0
        if pc == B+0x952C:
            # A guest stack is already mapped. Bound it to the calls in this trace.
            assert self.x(8) in (16, 48, 64)
            u.reg_write(reg.UC_ARM64_REG_PC, pc+4)
            return
        if pc == B+0x954C:
            assert SP-1024 <= x < SP and y == 0xAA and z <= 56
            u.mem_write(x, bytes([y])*z)
            result = x
        elif pc == B+0x8550:
            assert self.kind == 'power' and self.selector == 0
            self.calls.append(('analytics',))
            result = self.analytics
        elif pc == B+0x8574:
            assert self.kind == 'power' and self.selector == 0 and self.analytics
            assert (x, y, z, self.get(w)) == (OB, 18, 1, 3)
            self.calls.append(('parameter', 18))
            result = ERROR  # auxiliary call outcome does not supply power result
        elif pc == B+0x8590:
            assert self.kind == 'power' and (x, self.get(z), w, p, n) == (0, self.selector, 1, 0, 0)
            self.calls.append(('power', self.selector))
            result = self.status
        elif pc == B+0x95E8:
            assert self.kind == 'block' and x == 0
            assert w == len(self.extra)+2 and self.get(z) == self.selector
            assert [self.get(z+8*i) for i in range(2, w)] == list(self.extra)
            offset = self.get(z+8)
            assert (offset, p, n) == (0, BUF, len(self.header))
            assert bytes(u.mem_read(p, n)) == self.header
            self.calls.append(('block', self.selector, n))
            if callable(self.status):
                self.status = self.status(self.header)
                assert self.status in (0, ERROR)
            result = self.status
        else:
            raise RuntimeError('unexpected instruction')
        u.reg_write(reg.UC_ARM64_REG_X0, result)
        u.reg_write(reg.UC_ARM64_REG_PC, pc+4)

    def check(self, kind, key, status, header=b'', extra=(), *, present=True):
        assert status in (0, ERROR) or (callable(status) and kind == 'block' and key == 47)
        self.kind, self.selector, self.status = kind, key, status
        self.header, self.extra = header, extra
        block = kind == 'block'
        assert len(header) < 4096 and len(extra) in (0, 4, 5)
        assert (len(header) > 0) == block
        if header:
            self.u.mem_write(BUF, header)
        if extra:
            self.u.mem_write(AUX, struct.pack('<'+'I'*len(extra), *extra))
        slot, start, target = (0xF58, 0x3054, 0x94C8) if block else (0xE20, 0x27B0, 0x850C)
        self.put(OB+slot, int(present))
        args = dict(x0=OB, x1=key, x2=BUF if header else 0, x3=len(header),
                    x4=AUX if extra else 0, x5=len(extra), x30=END)
        before = len(self.calls)
        if present:
            self.run(B+start, B+start+12, **args)
            assert self.x(6 if block else 2) == 1
            # The callback target is pinned by the two installation sites above.
            self.run(B+target, END)
            expected = [('block', key, len(header))] if block else [('power', key)]
            if not block and not key:
                expected[:0] = [('analytics',)] + ([('parameter', 18)] if self.analytics else [])
            assert self.calls[before:] == expected
            assert self.x(0) == self.status
        else:
            self.run(B+start, END, **args)
            assert before == len(self.calls)
            assert self.x(0) == (ERROR if block else 0xE00002C2)
        assert self.u.reg_read(reg.UC_ARM64_REG_SP) == SP
        return self.x(0)


class CheckedLaunch(Launch):
    def __init__(self, code, raw, user, framework, failure, *, reload=True):
        super().__init__(code, raw, assets(143), user, initial=reload)
        self.fw, self.failure = framework, failure
        self.bcal, self.refused = [], Counter()

    def response(self, source, key):
        return ERROR if (source, key) in self.failure else 0

    def stub(self, u, pc, size, data):
        if pc not in (0x35E30, 0x35E40):
            return super().stub(u, pc, size, data)
        fb, key, ptr, length, args, count = (u.reg_read(reg.UC_ARM64_REG_X0+i) for i in range(6))
        assert fb == DISPLAY
        source = self.get(0x48050, 4)
        if pc == 0x35E30:
            error = ERROR if ('up' if key else 'down') in self.failure else 0
            status = self.fw.check('power', key, error)
            if not key:
                self.down_error = status
        else:
            assert count in (0, 4, 5) and 0 < length <= 3488
            header = bytes(u.mem_read(ptr, length))
            extra = struct.unpack('<'+'I'*count, u.mem_read(args, 4*count)) if count else ()
            error = self.response(source, key)
            status = self.fw.check('block', key, error, header, extra)
            if status:
                self.refused[source, key] += 1
            if key == 47:
                assert not extra and len(header) == 288
                assert self.get(ptr+0x10C, 4) == 32768 and self.get(ptr+0x118, 4) == 2016
                body = self.get(ptr+0x110)
                self.bcal.append((source, bytes(u.mem_read(body, 24192)), status))
                self.block_error = status
        super().stub(u, pc, size, data)
        u.reg_write(reg.UC_ARM64_REG_X0, status)


def audit():
    v = Images()
    sites(v)
    raw = payload(local_record()[0])
    code = dict(slices())['arm64e']
    a, b = make_pair()
    assert raw[255:24447] == a[255:-1] != b[255:-1]
    normal = user_layout(split_adcl(raw))
    groups, gaps = Counter(), set()
    counts = {(2, 47): 1, (2, 53): 2, (2, 5): 1, (2, 3): 72, (3, 69): 1,
              (3, 8): 3, (3, 28): 1, (3, 27): 16}
    ordinary = {(4, 99): 1, (4, 100): 1, (4, 5): 1, (4, 3): 72}
    for analytics in (0, 1):
        for case, fixture, total in [('ordinary', normal, 172), ('no_user', None, 97),
                                     ('hypothetical_B', b, 98), ('boot', None, 94)]:
            is_b = case == 'hypothetical_B'
            reload = case != 'boot'
            kinds = counts.copy()
            if not reload:
                del kinds[2, 47], kinds[2, 53]
            if is_b:
                kinds[4, 47] = 1
            if case == 'ordinary':
                kinds.update(ordinary)
            assert sum(kinds.values()) == total
            tests = [()]
            if reload:
                tests += [('down',), ('up',), ((2, 47),)]
                if is_b:
                    tests += [((4, 47),), ((2, 47), (4, 47))]
                if case in ('ordinary', 'hypothetical_B'):
                    tests += [(sk,) for sk in kinds if sk[1] != 47]
                    tests += [((2, 5), (3, 28)), ((2, 47), (2, 5), (3, 28))]
            for error in tests:
                fw = Framework(v, analytics=analytics)
                m = CheckedLaunch(code, raw, fixture, fw, error, reload=reload)
                events = m.run()
                fw_events = [e for e in fw.calls if e[0] in ('power', 'block')]
                assert fw_events == [e[:1]+e[2:] if e[0] == 'block' else e for e in events
                                     if e[0] in ('block', 'power')]
                actual = kinds.copy()
                for source, k in kinds:
                    if (source, k) in error and k in (5, 28):
                        del actual[source, 3 if k == 5 else 27]
                assert m.refused == {sk: n for sk, n in actual.items() if sk in error}
                assert Counter(e[1:3] for e in events if e[0] == 'block') == actual
                if reload:
                    assert fw_events[0] == ('power', 0) and fw_events[-1] == ('power', 1)
                    assert fw_events[1] == ('block', 47, 288)
                    if is_b:
                        assert fw_events[-2] == ('block', 47, 288)
                        gaps.add(len(fw_events)-4)
                expected = ([(2, a[255:-1])]+([(4, b[255:-1])] if is_b else [])) if reload else []
                assert m.bcal == [(s, body, ERROR if (s, 47) in error else 0) for s, body in expected]
                assert m.results == [(s, 'failure' if (s, 47) in error else 'success') for s, _ in expected]
                groups[case] += 1
    fw = Framework(v, analytics=0)
    assert fw.check('power', 0, 0, present=False) == 0xE00002C2
    assert fw.check('block', 47, 0, bytes(288), present=False) == ERROR
    assert groups == {'ordinary': 34, 'no_user': 8, 'hypothetical_B': 30, 'boot': 2}
    assert gaps == {8, 24, 80, 96}
    return dict(offline=True, tests=dict(groups), active_io=0, max_inline=3488,
                bcal_per_call=1, bcal_header=288, attachment_bytes=32768,
                calls_between_if_user_B=sorted(gaps), live_result=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit()))
