"""J604 EAN reader and common dispatch, 26D5036l only.

Static checks through the real storage reader. Offline execution only at
the common parser boundary, on an ordinary layout and the two prior isolated
parser controls. None of those fixtures represents an accepted EAN record.
No EAN or device access, no digest creation or storage emulation.
"""
from itertools import product
import json
import subprocess

import unicorn.arm64_const as reg

from bcal_loader_sources_static import LOADER, check, slices
from factory_bcal import local_record, payload, split_adcl
from j604_bcal_pair import make_pair
from j604_ean_producer import SIZE, ROUNDED
from j604_loader_cycle import STREAM, user_layout
from j604_loader_service import Properties, USER, ALL, CUSTOM, NORMAL, ACTIVE


def reader(code, arch):
    check(code, arch)  # pins matching key, body check, tag tree and dispatch
    x1 = arch.endswith('.x1')
    delta = 0xD4 if x1 else 0
    stream = 0x898C if x1 else 0x8ADC
    listing = subprocess.check_output(['/usr/bin/otool', '-arch', arch, '-tvV', str(LOADER)],
                                      text=True)
    op = {int(s[:16], 16)-0x100000000: ' '.join(s[16:].split())
          for s in listing.splitlines() if s.startswith('00000001')}

    def addr(p):
        return hex(0x100000000+p-delta)

    for p, text in {
        0x3C9C: 'ldr x8, [sp, #0x78]', 0x3CA0: 'cbz x8, '+addr(0x3F00),
        0x3D0C: 'cbz w0, '+addr(0x40E4), 0x40E4: 'ldr x1, [sp, #0x78]',
        0x40E8: 'mov x0, x19', 0x40EC: f'bl {0x100000000+stream:#x}',
        0x4110: 'ldr w8, [sp, #0x84]', 0x411C: 'ADCL version is',
        0x41E0: 'MD5 checksum passed', 0x41FC: '_IOServiceClose',
        0x4210: 'b '+addr(0x4620), 0x46E0: 'b.ne '+addr(0x4704),
        0x46F4: 'subs w20, w20, #0x1', 0x46F8: 'b.ne '+addr(0x46E8),
        0x4708: 'adds x19, x8, w19, uxtw', 0x4718: 'b.eq '+addr(0x6228),
    }.items():
        assert text in op[p-delta], (arch, hex(p), op[p-delta])
    assert [op[stream+x] for x in (0x14, 0x18, 0x38, 0x3C)] == [
        'mov x20, x1', 'mov x21, x0',
        ('addpt' if x1 else 'add')+' x8, x21, x20', 'stp x21, x8, [x0]']
    assert '_funopen' in op[stream+0x5C]
    # From version logging to the integrity comparison there is no
    # version-dependent choice or check on the date in this loader.
    assert not [pc for pc in range(0x4110-delta, 0x41CC-delta, 4)
                if op[pc].split()[0].startswith(('cb', 'tb', 'b.'))]
    return dict(size_from_service=True, version_logged=True, body_check='MD5',
                v5_header_words=9)


class Tail(Properties):
    """Count bytes requested by the common parser, not libc read-ahead."""
    def __init__(self, code, factory, user, selection, fixture):
        super().__init__(code, factory, {USER: user, ALL: False, CUSTOM: None,
                                         NORMAL: True, ACTIVE: True}, schedule=selection)
        self.records[4] = [fixture]
        self.closed = []

    def stub(self, u, pc, size, data):
        if pc == 0x36130 and self.get(0x48050, 4) == 4:
            assert u.reg_read(reg.UC_ARM64_REG_X0) == STREAM
            self.closed.append((self.pos, len(self.data)-self.pos))
            u.reg_write(reg.UC_ARM64_REG_X0, 0)
            u.reg_write(reg.UC_ARM64_REG_PC, u.reg_read(reg.UC_ARM64_REG_LR))
            return
        return super().stub(u, pc, size, data)


def audit():
    images = dict(slices())
    checks = {a: reader(c, a) for a, c in images.items()}
    factory = payload(local_record()[0])
    standard = user_layout(split_adcl(factory))
    assert len(standard) == SIZE
    a, b = make_pair()
    assert len(a) == len(b) == 24448 and a[255:-1] == factory[255:24447] != b[255:-1]
    fixtures = {'standard': standard, 'rounded': standard+bytes(ROUNDED-SIZE),
                'isolated_A': a, 'isolated_B': b}
    n = 0
    rows = []
    for user, policy in product((None, False, True), product((False, True), repeat=3)):
        first = bool(user or policy[0])
        last = bool(user or policy[2])
        for kind, buf in fixtures.items():
            ordinary = kind in ('standard', 'rounded')
            m = Tail(images['arm64e'], factory, user, policy, buf)
            power, results, failure = m.play()
            assert not failure and not m.schedule
            assert tuple(v for k, v, _ in m.reads if k == ALL) == policy
            assert [v for k, v, _ in m.reads if k == USER] == [user]
            assert power == ([0, 1] if user else [])
            assert m.closed == ([(SIZE, len(buf)-SIZE)] if ordinary else [(len(buf), 0)])
            sources = [e for e in m.events if e[0] == 'source']
            assert sources[0] == ('source', 2, 1, 0, first)
            assert sources[-1] == ('source', 4, 32, 0, last)
            calls = [e for e in m.events if e[0] == 'block']
            tail = [e[2] for e in calls if e[1] == 4]
            assert tail == ([99, 100, 5]+[3]*72 if ordinary else [47] if last else [])
            expected = ([2] if first else [])+([4] if last and not ordinary else [])
            assert [e[1] for e in calls if e[2] == 47] == expected
            assert results == [(s, 'success') for s in expected]  # synthetic framework return
            assert m.samples == [(a if s == 2 else buf)[255:-1] for s in expected]
            if user:
                assert m.events[-2:] == [('power', 1), ('normal', 1)]
                if not ordinary:
                    assert m.events[-3] == ('block', 4, 47, 288)
            if user is not False and policy.count(policy[0]) == 3 and kind in ('standard', 'isolated_B'):
                rows.append(dict(user=bool(user), load_all=policy[0], input=kind, power=power,
                                 parser_47_sources=expected, source4_calls=len(tail)))
            n += 1
    assert n == 96 and len(rows) == 8
    return dict(static=checks, offline_cases=n, ordinary_reads=SIZE, rounded_unused=ROUNDED-SIZE,
                stable_flags=rows, actual_EAN=None, actual_DCP=None)


if __name__ == '__main__':
    print(json.dumps(audit(), indent=2))
