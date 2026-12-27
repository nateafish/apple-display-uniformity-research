"""J604 display save stage, 26D5036l. Only an isolated instruction emulator.

Use the installed framework's parser and save call sites, with all power,
display, logging and storage calls replaced by in-memory test boundaries.
No live framework or driver invocations. No recording of calibration bytes.
"""
from collections import Counter
import json

import unicorn as uc
import unicorn.arm64_const as arm

from factory_bcal import local_record, payload, split_adcl
from j604_bcal_pair import make_pair
from j604_calibration_blocks import functions, verify
from j604_calibrator_toolbox import B, BUF, FB, OB, SAVE, SP, TMP, Fragment, Images, enter
from j604_loader_cycle import ERROR, user_layout
from j604_loader_last import capture

CODE = range(0x1B6C99000, 0x1B6CE2000, 0x1000)
GLOBAL = 0x1EC59F000
HEAP, LIMIT = 0x200000, 0x1200000


class Save(Fragment):
    """Trace the command from its call to SetCalibrationData to its result."""
    def __init__(self, v, raw, *, errors=None, down=0, up=0, store=0, end=0, alss=1):
        super().__init__(v, *CODE)
        u = self.u
        self.events, self.frames, self.per_block, self.aggregate = [], [], [], []
        self.pos = HEAP
        self.queries = []
        self.alss = alss
        u.hook_add(uc.UC_HOOK_CODE, self.boundary, begin=B+0x4424, end=B+0x4424)
        self.errors, self.power = errors or {}, [down, up]
        self.storage, self.final = store, end
        self.size = len(raw)
        assert 0 < len(raw) <= TMP-BUF
        u.mem_write(BUF, raw)
        u.mem_map(HEAP, LIMIT-HEAP, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        u.mem_map(GLOBAL, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        u.mem_map(0x1E023D000, 4096, uc.UC_PROT_READ)
        self.put(0x1E023DCA8, TMP)
        self.put(TMP, 123)
        for slot in (0xE20, 0xF58, 0xF70):
            self.put(OB+slot, 1)  # registered service present, no device call
        for lo in (0x1B80F9000, 0x1B80FD000, 0x1B80FE000, 0x1B8119000, 0x1B811A000,
                   0x1B811D000, 0x1B8135000):
            u.mem_map(lo, 4096, uc.UC_PROT_EXEC)
            u.hook_add(uc.UC_HOOK_CODE, self.external, begin=lo, end=lo+4095)
        for p in (0xCBF0, 0xCCB4, 0xCD20, 0xBE88, 0xC7DC, 0xC05C, 0xCC84):
            u.hook_add(uc.UC_HOOK_CODE, self.boundary, begin=B+p, end=B+p)
        p = 0x1B6C9BF78
        u.hook_add(uc.UC_HOOK_CODE, self.boundary, begin=p, end=p)

    def alloc(self, n, alignment=16):
        assert 0 < n < LIMIT and alignment in (16, 0x4000)
        ptr = (self.pos+alignment-1) & -alignment
        self.pos = ptr+n
        assert self.pos <= LIMIT
        return ptr

    def external(self, u, pc, size, _):
        x, y, z = [self.x(i) for i in range(3)]
        lr = u.reg_read(arm.UC_ARM64_REG_LR)
        result = 0
        if pc == 0x1B81358B0:
            result = self.alloc(x)
        elif pc == 0x1B80FDFB0:
            result = self.alloc(x*y)
        elif pc == 0x1B8135900:
            result = self.alloc(y, x)
        elif pc in (0x1B80F93D0, 0x1B80F93E0):
            assert z <= LIMIT-HEAP
            u.mem_write(x, bytes(u.mem_read(y, z)))
            result = x
        elif pc == 0x1B80F9360:
            assert y <= LIMIT-HEAP
            u.mem_write(x, bytes(y))
        elif pc == 0x1B80F93F0:
            assert z <= LIMIT-HEAP
            u.mem_write(x, bytes([y & 255])*z)
            result = x
        elif pc in (0x1B80F9390, 0x1B8135880, 0x1B8135890, 0x1B8119FE0, 0x1B811AFF0, 0x1B811AFD0):
            pass  # release or log
        else:
            raise ValueError(('unknown call', hex(pc), hex(lr)))
        u.reg_write(arm.UC_ARM64_REG_X0, result)
        u.reg_write(arm.UC_ARM64_REG_PC, lr)

    def boundary(self, u, pc, size, _):
        x, y, z, w = [self.x(i) for i in range(4)]
        if pc == B+0x4424:
            assert x == OB
            self.queries.append(y)
            u.reg_write(arm.UC_ARM64_REG_X0, {0x1E647E6E8: 0, 0x1E647E6C8: self.alss}[y])
            u.reg_write(arm.UC_ARM64_REG_PC, u.reg_read(arm.UC_ARM64_REG_LR))
            return
        if pc == B+0xCC84:
            self.aggregate.append(x)
            return
        if pc == 0x1B6C9BF78:
            self.per_block.append(x)
            return
        if pc in (B+0xCBF0, B+0xCCB4, B+0xCD20):
            assert (x, y) == (OB, int(pc != B+0xCBF0))
            self.events.append(('power', y))
            result = self.power[y]
        elif pc == B+0xBE88:
            assert x == OB
            self.events.append(('block', y))
            if y == 47:
                assert w == 288 and self.x(4) == self.x(5) == 0
                assert self.get(z+0x10C, 'I') == 32768 and self.get(z+0x118, 'I') == 2016
                self.frames.append((bytes(u.mem_read(z, w)),
                                    bytes(u.mem_read(self.get(z+0x110), 32768))))
            result = self.errors.get(y, 0)
        elif pc == B+0xC7DC:
            assert (x, y) == (BUF, self.size)
            self.events.append(('storage_boundary', y))
            result = self.storage
        elif pc == B+0xC05C:
            assert (x, y, z, self.get(w)) == (OB, 21, 1, 2)
            self.events.append(('request21', 2))
            result = self.final
        else:
            raise ValueError(hex(pc))
        u.reg_write(arm.UC_ARM64_REG_X0, result)
        u.reg_write(arm.UC_ARM64_REG_PC, pc+4)

    def play(self):
        u = self.u
        for i, x in enumerate((OB, BUF, self.size, 1)):
            u.reg_write(arm.UC_ARM64_REG_X0+i, x)
        for i, x in [(19, 0xE00002C2), (20, OB), (23, BUF), (24, self.size), (26, SAVE)]:
            u.reg_write(arm.UC_ARM64_REG_X0+i, x)
        try:
            u.emu_start(B+0xC7CC, B+0xBF48, timeout=5_000_000, count=5_000_000)
        finally:
            self.pc = u.reg_read(arm.UC_ARM64_REG_PC)
        assert self.pc == B+0xBF48 and u.reg_read(arm.UC_ARM64_REG_SP) == SP
        return self.x(0)


def verify_paths(v):
    assert verify(*functions())['process_bcal'] == dict(block=47, argument_bytes=288)
    for off, name in [(0x27B0, '_IOMobileFramebufferRequestPowerChange'),
                      (0x850C, '_kern_RequestPowerChange'), (0x4424, '_getDriverIntProp'),
                      (0xCB9C, '_UserCalibration_SetCalibrationData'),
                      (0xCD68, '_UserCalibration_WriteEAN')]:
        v.label(FB, B+off, name)
    for p, prop in [(0x1E647E6E8, b'ACSSSupported'), (0x1E647E6C8, b'ALSSSupported')]:
        assert v.read(v.ptr(p+16), len(prop)+1) == prop+b'\0'
    v.check({B+p: op for p, op in {
        0x27B4: 'ldr x2, [x0, #0xe20]', 0x539C: 'adrp x16, #0x1b6cc8000',
        0x53A0: 'add x16, x16, #0x50c', 0x53A8: 'str x16, [x0, #0xe20]',
        0xA83C: 'adrp x16, #0x1b6cc8000', 0xA840: 'add x16, x16, #0x50c',
        0xA848: 'str x16, [x21, #0xe20]', 0xC7CC: 'bl #0x1b6cccb9c',
        0xC7DC: 'bl #0x1b6cccd68', 0xCBE0: 'ldr x8, [x20, #0xe20]',
        0xCCA4: 'ldr x8, [x20, #0xe20]', 0xCD10: 'ldr x8, [x20, #0xe20]',
        0xCBF0: 'blraaz x8', 0xCCB4: 'blraaz x8', 0xCD20: 'blraaz x8',
        0xBE88: 'blraaz x8', 0xC05C: 'blraaz x8',
    }.items()})
    v.check({0x1B6C9BF78: 'tbnz w0, #0, #0x1b6c9bfbc', 0x1B6C9C050: 'bl #0x1b6c9c08c',
             0x1B6C9C054: 'mov x21, x0', 0x1B6C9BDF8: 'mov x0, x21'})
    m = enter(v, SAVE, 0xC7CC)
    assert [m.x(i) for i in range(4)] == [OB, BUF, 113284, 1]


def audit():
    v = Images()
    verify_paths(v)
    record, flags = local_record(extra_flags=('ACSSSupported', 'ALSSSupported'))
    assert flags['ACSSSupported'] is False and flags['ALSSSupported'] is True
    full = payload(record)
    user = user_layout(split_adcl(full))
    header, attachment = capture(full)
    a, b = make_pair()
    assert a[255:-1] == attachment[:24192] != b[255:-1]
    paths = Counter()
    for alss in (0, 1):  # test both integer conversion outcomes
        for name, raw in [('ordinary', user), ('isolated_A', a), ('isolated_B', b)]:
            ordinary = name == 'ordinary'
            tests = [('ok', {}), ('power_down_failure', dict(down=ERROR)),
                     ('power_up_failure', dict(up=ERROR)), ('storage_failure', dict(store=ERROR)),
                     ('request_failure', dict(end=ERROR))]
            tests.extend(('block_'+str(k), dict(errors={k: ERROR}))
                         for k in ((99, 100, 5, 3) if ordinary else (47,)))
            for case, kwargs in tests:
                m = Save(v, raw, alss=alss, **kwargs)
                result = m.play()
                paths[name] += 1
                events = [('power', 0)]
                assert bool(result) == (case in ('power_down_failure', 'power_up_failure',
                                                 'storage_failure'))
                if result:
                    assert result == ERROR
                if case == 'power_down_failure':
                    assert not (m.aggregate or m.per_block or m.queries or m.frames)
                else:
                    assert m.aggregate == [1] and Counter(m.queries) == {0x1E647E6E8: 2, 0x1E647E6C8: 1}
                    if ordinary:
                        assert not m.frames
                        ids = [99, 100, 5]+[3]*(0 if case == 'block_5' else 72)
                        assert m.per_block == [int(case != 'block_99')]+[1]*72+[int(case != 'block_100')]
                    else:
                        ids = [47]
                        assert m.per_block == [int(case != 'block_47')]
                        (h, t), = m.frames
                        # The independent guest buffers are at different addresses.
                        assert h[:272]+h[280:] == header[:272]+header[280:]
                        assert t[:24192] == raw[255:-1] and t[24192:] == attachment[24192:]
                    events += [('block', k) for k in ids] + [('power', 1)]
                    if case != 'power_up_failure':
                        events += [('storage_boundary', len(raw))]
                        if case != 'storage_failure':
                            events += [('request21', 2)]
                assert m.events == events
    assert paths == {'ordinary': 18, 'isolated_A': 12, 'isolated_B': 12}
    return dict(offline=True, cases=dict(paths), normal_user_block47=0, normal_user_calls=75,
                isolated_bcal_failure_propagated=False, real_storage_calls=0, panel_writes=0)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit()))
