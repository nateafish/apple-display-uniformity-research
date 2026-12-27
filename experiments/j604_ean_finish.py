"""J604 26D5036l. Does failure while reading UCAL return to normal power-up?

Pin the reporting and cleanup branches in both installed images. Replay
arm64e at *error returns* with no UCAL bytes or checksum computation.
All device, storage and exit operations stay outside the emulated code.
"""
from itertools import product
import json
import plistlib
import subprocess

import unicorn.arm64_const as reg

from bcal_loader_sources_static import LOADER, PLIST, launch, literal, slices
from factory_bcal import local_record, payload
from j604_loader_cycle import ERROR
from j604_loader_service import Properties, USER, ALL, CUSTOM, NORMAL, ACTIVE

CASES = ('no_service', 'open_error', 'query_error', 'zero_length', 'allocation_error',
         'read_error', 'stream_error', 'integrity_error')


def check(code, arch):
    asm = subprocess.check_output(['/usr/bin/otool', '-arch', arch, '-tvV', str(LOADER)],
                                  text=True)
    ops = {int(s[:16], 16)-0x100000000: ' '.join(s[16:].split())
           for s in asm.splitlines() if s.startswith('00000001')}
    other = arch == 'arm64e.x1'
    delta = 0xD4 if other else 0
    clean = 0x7394 if other else 0x7474

    def at(pc):
        return hex(0x100000000+pc)

    assert literal(code, NORMAL+16) == b'NormalModeEnable'
    assert [pc for pc, op in ops.items() if '_IOMobileFramebufferRequestPowerChange' in op] == [
        0x1B20 if other else 0x1BE8, 0x34E4-delta]
    for pc, text in {
        0x34D0: 'UserCal: powering up', 0x34E0: 'mov w1, #0x1',
        0x3518: '_IORegistryEntrySetCFProperty', 0x351C: 'bl '+at(clean),
        0x3A04: 'cbz w0, '+at(0x3BEC-delta), 0x3A48: 'b '+at(0x4230-delta),
        0x3BF8: 'b '+at(0x4230-delta), 0x3CD0: 'cbz x0, '+at(0x404C-delta),
        0x3D24: 'b '+at(0x3F14-delta), 0x3F18: 'b '+at(0x41F8-delta),
        0x4068: 'b '+at(0x41F8-delta), 0x40F4: 'cbz x0, '+at(0x41F4-delta),
        0x41CC: 'b.ne '+at(0x64D8-delta), 0x41FC: '_IOServiceClose',
        0x4200: 'cbz x25, '+at(0x4214-delta), 0x423C: 'b '+at(0x6228-delta),
        0x64E0: '"ean_open"', 0x64EC: 'MD5 mismatch', 0x64F0: 'bl '+at(0xB08),
    }.items():
        assert text in ops[pc-delta], (arch, hex(pc), ops[pc-delta])
    for pc, text in {
        0xB78: '_vsyslog', 0xB84: 'tbnz w8, #0x0, '+at(0xB8C), 0xB88: 'bl '+at(clean),
        0xB8C: 'mov w0, #0x1', 0xB90: 'symbol stub for: _exit',
        clean+0x44: 'add x1, x1, #0x140', clean+0x54: 'setting back to normal mode',
        clean+0x74: 'add x1, x1, #0x140', clean+0x78: '_IORegistryEntrySetCFProperty',
    }.items():
        assert text in ops[pc], (arch, hex(pc), ops[pc])
    return dict(power_sites=2, integrity_error='cleanup_then_exit', ordinary_end='conditional_power_up')


class Outcome(Properties):
    def __init__(self, code, factory, user, case, reject):
        super().__init__(code, factory, {USER: user, ALL: False, CUSTOM: None,
                                         NORMAL: True, ACTIVE: True})
        self.case = case
        self.block_error = ERROR if reject else 0
        self.closes = 0
        self.exit_status = None

    def source(self, s):
        if s != 4:
            return super().source(s)
        # Enter only a failure continuation. Set no service handles, read no
        # records and never run any part of the digest computation.
        self.events.append(('outcome', self.case))
        sp = self.u.reg_read(reg.UC_ARM64_REG_SP)
        if self.case == 'zero_length':
            self.put(sp+0x78, 0)
        failed = self.case in ('query_error', 'read_error')
        self.u.reg_write(reg.UC_ARM64_REG_X0, ERROR if failed else 0)
        self.u.reg_write(reg.UC_ARM64_REG_X19, 0)
        self.u.reg_write(reg.UC_ARM64_REG_X20, ERROR)
        self.u.reg_write(reg.UC_ARM64_REG_PC, {
            'no_service': 0x3BEC, 'open_error': 0x3A38, 'query_error': 0x3C94,
            'zero_length': 0x3C94, 'allocation_error': 0x404C, 'read_error': 0x3D08,
            'stream_error': 0x40F0, 'integrity_error': 0x64D8,
        }[self.case])

    def fail(self, u, pc, size, data):
        # Only the terminal ean_open diagnostic. Skip stderr and syslog.
        assert self.case == 'integrity_error' and u.reg_read(reg.UC_ARM64_REG_LR) == 0x64F4
        u.reg_write(reg.UC_ARM64_REG_PC, 0xB7C)

    def stub(self, u, pc, size, data):
        if pc == 0x35EA0:
            assert u.reg_read(reg.UC_ARM64_REG_LR) == 0x4200
            self.closes += 1
            u.reg_write(reg.UC_ARM64_REG_X0, 0)
            u.reg_write(reg.UC_ARM64_REG_PC, 0x4200)
        elif pc == 0x36120:
            self.exit_status = u.reg_read(reg.UC_ARM64_REG_X0)
            u.emu_stop()
        else:
            return super().stub(u, pc, size, data)

    def observe(self, user, reject):
        fatal = self.case == 'integrity_error'
        self.u.emu_start(0x75A0, 0x7DF4, count=50_000_000, timeout=12_000_000)
        assert self.u.reg_read(reg.UC_ARM64_REG_PC) == (0x36120 if fatal else 0x7DF4)
        assert self.primary == 1 and self.names == ([] if fatal else [b'primary-1'])
        assert self.exit_status == (1 if fatal else None)
        assert self.closes == int(self.case not in ('no_service', 'open_error', 'integrity_error'))
        assert self.props[NORMAL] and self.get(0x48098, 1) == 1
        assert [x[1] for x in self.events if x[0] == 'normal'] == [0, 1]
        power = [x[1] for x in self.events if x[0] == 'power']
        assert power == ([] if not user else [0] if fatal else [0, 1])
        assert self.results == ([(2, 'failure' if reject else 'success')] if user else [])
        tail = self.events[self.events.index(('outcome', self.case))+1:]
        assert tail == ([('power', 1)] if user and not fatal else []) + [('normal', 1)]
        return dict(power_requests=power, restore_normal_mode=True, later_set_blocks=0,
                    process_end='exit_1' if fatal else 'normal_return')


def audit():
    launch()
    job = plistlib.loads(PLIST.read_bytes())
    assert 'KeepAlive' not in job
    assert all(e['IOMatchLaunchStream'] for e in job['LaunchEvents']['com.apple.iokit.matching'].values())
    images = dict(slices())
    static = {a: check(c, a) for a, c in images.items()}
    factory = payload(local_record()[0])
    observed, count = {}, 0
    for case, (user, reject) in product(CASES, ((False, False), (True, False), (True, True))):
        test = Outcome(images['arm64e'], factory, user, case, reject)
        result = test.observe(user, reject)
        if user:
            assert result == observed.setdefault(case, result)
        count += 1
    assert count == 24
    return dict(slices=static, offline_cases=count, usercal=observed, keepalive_key=False,
                real_storage_access=False, physical_power_state=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
