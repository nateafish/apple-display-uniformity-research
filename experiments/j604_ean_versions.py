"""The ADCL container version and BCAL record version on J604, 26D5036l.

Trace the existing v5 ordinary layout and separate v3 single-item controls
only at the common parser. Never turn them into storage records. All block
callbacks are simulated and no calibration bytes are exported.
"""
from collections import Counter
import json
import subprocess

import unicorn as uc
import unicorn.arm64_const as reg

from bcal_adcl_dispatch_static import loader_map
from bcal_loader_sources_static import LOADER, slices
from factory_bcal import local_record, payload, split_adcl
from j604_bcal_pair import make_pair, compare
from j604_ean_reader import reader
from j604_loader_launch import Launch, assets, user_layout


def static(code, arch):
    reader(code, arch)
    mapping, gate = loader_map(code, arch)
    x1 = arch.endswith('.x1')
    text = subprocess.check_output(['/usr/bin/otool', '-arch', arch, '-tvV', str(LOADER)],
                                   text=True)
    ops = {int(s[:16], 16)-0x100000000: ' '.join(s[16:].split())
           for s in text.splitlines() if s.startswith('00000001')}
    for p, op in {
        0x467C: 'mov x21, x0', 0x46DC: 'cmp w21, #0x50, lsl #12',
        0x477C: 'mov x21, x0', 0x4780: 'str w0, [sp, #0x6c]',
        0x478C: 'str w0, [sp, #0x70]', 0x4794: 'cmp x19, w0, uxtw',
        0x51E0: 'add x0, sp, #0x68',
    }.items():
        assert ops[p-(0xD4 if x1 else 0)] == op
    entry = mapping['BCAL'][2]
    assert gate['BCAL'][1] == entry+0x28
    for rel, op in {
        0x24: 'cmp w8, #0x1', 0x2C: 'ldr w8, [x1, #0x8]',
        0x3C: 'ldr w9, [x1, #0x4]', 0x40: 'cmp w9, #0x10, lsl #12',
        0xD35C-0xD054: 'cmp w2, #0x6', 0xD384-0xD054: 'cmp w13, #0x5',
        0xD3A8-0xD054: 'cmp w9, #0x6', 0xD3FC-0xD054: 'madd w8, w9, w8, w10',
        0xD408-0xD054: 'udiv w9, w9, w8', 0xD40C-0xD054: 'str w9, [sp, #0x118]',
    }.items():
        assert ops[entry+rel] == op, (arch, hex(entry+rel), ops[entry+rel])
    return dict(item_version=1, gated=True, counts_upper_bounds=[6, 5, 6])


class View(Launch):
    def __init__(self, code, factory, control, full):
        super().__init__(code, factory, assets(143), control, initial=full)
        self.visits = Counter()
        self.child = []
        self.geometry = []
        for pc in (0x46DC, 0x4768, 0x477C, 0x4780, 0x4794, 0x895C, 0xD054, 0xD400, 0xD470, 0xD4D0,
                   0xD4F8):
            self.u.hook_add(uc.UC_HOOK_CODE, self.watch, begin=pc, end=pc)

    def watch(self, u, pc, size, data):
        if self.get(0x48050, 4) != 4:
            return
        self.visits[pc] += 1

        def x(i):
            return u.reg_read(reg.UC_ARM64_REG_X0+i)

        sp = u.reg_read(reg.UC_ARM64_REG_SP)
        if pc == 0x46DC:
            assert self.pos == 12 and x(20) == int.from_bytes(b'ADCL', 'big')
            self.version = x(21) >> 16
        elif pc == 0x4768 and self.visits[pc] == 1:
            self.start = self.pos
            assert self.start == {3: 12, 5: 36}[self.version]
        elif pc == 0x477C:
            if self.visits[pc] == 1:
                assert x(21) == self.version << 16
            self.child.append((x(20), x(0)))
        elif pc == 0x4780:
            assert x(21) == x(0) == self.child[-1][1]
        elif pc == 0x4794:
            assert (self.get(sp+0x68, 4), self.get(sp+0x6C, 4)) == self.child[-1]
            assert x(0) == self.get(sp+0x70, 4) <= x(19)
        elif pc == 0x895C:
            assert (self.get(x(3), 4), self.get(x(3)+4, 4)) == self.child[-1]
            assert self.get(x(3)+8, 4)*4 == x(2)+12
        elif pc == 0xD054:
            assert self.get(x(1), 4).to_bytes(4, 'big') == b'BCAL'
            assert self.get(x(1)+4, 4) == 1 << 16
        elif pc == 0xD400:
            assert [self.get(sp+p, 1) for p in (0xE2, 0xF0, 0xFC)] == [4, 1, 2]
            assert x(8) == 6
        elif pc == 0xD4F8:
            # Both a skipped record and a simulated successful API return report true.
            assert x(19) == 1
        elif pc == 0xD470:
            self.geometry.append((self.get(sp+0x118, 4), x(21), self.get(sp+0x10C, 4)))


def audit():
    images = dict(slices())
    checks = {a: static(d, a) for a, d in images.items()}
    data = payload(local_record()[0])
    a, b = make_pair()
    changed, pairs = compare(a, b)
    assert (changed, pairs) == (8038, 4032)
    controls = {'standard': user_layout(split_adcl(data)), 'A': a, 'B': b}
    results = []
    for name, control in controls.items():
        for full in (False, True):
            m = View(images['arm64e'], data, control, full)
            m.run()
            single = name != 'standard'
            expect = [('BCAL', 1)] if single else [('UPCl', 1)]+[(' PRC', 2)]*72+[('AFTG', 1)]
            assert [(n.to_bytes(4, 'big').decode(), v >> 16) for n, v in m.child] == expect
            assert m.visits[0x46DC] == 1 and m.visits[0x895C] == len(expect)
            assert m.visits[0xD054] == int(single) and m.visits[0xD400] == int(full and single)
            assert m.visits[0xD4D0] == int(single and not full) and m.visits[0xD4F8] == int(single)
            assert m.geometry == ([(2016, 12096, 32768)] if single and full else [])
            tail = [e for e in m.events if e[:3] == ('block', 4, 47)]
            assert len(tail) == len(m.geometry)
            results.append(dict(input=name, complete_selection=full, container=m.version,
                                header=m.start, records=len(m.child),
                                bcal_parser_visits=m.visits[0xD054], calls47=len(tail)))
    return dict(slices=checks, cases=results, changed_offsets=changed, changed_pairs=pairs,
                user_v5_with_bcal_tested=False, storage_acceptance=None)


if __name__ == '__main__':
    print(json.dumps(audit(), indent=2))
