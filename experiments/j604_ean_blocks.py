"""Compare ordinary J604 block arguments across save, gain restore and loader.

Only the existing parser fixture in memory: empty UPCl and AFTG fields and
72 local PRC bodies. This is not a measured user calibration or a storage
record. Keep the captured arguments in the emulators, report counts only.
"""
from itertools import product
import json

import unicorn.arm64_const as reg

from bcal_loader_sources_static import slices
from factory_bcal import local_record, payload, split_adcl
from j604_calibrator_toolbox import B, Images
from j604_ean_gain import replay_gain
from j604_ean_producer import SIZE, ROUNDED
from j604_ean_reader import Tail
from j604_loader_cycle import ERROR, user_layout
from j604_loader_save import Save

# Block number, byte count of the primary argument, count of extra 32-bit words.
LAYOUT = [(99, 40, 0), (100, 4, 0), (5, 308, 0)] + [(3, 1548, 5)]*72


def arguments(u):
    key, ptr, n, arg, words = (u.reg_read(reg.UC_ARM64_REG_X0+i) for i in range(1, 6))
    assert (key, n, words) in LAYOUT
    return key, bytes(u.mem_read(ptr, n)), bytes(u.mem_read(arg, 4*words)) if words else b''


class Framework(Save):
    def __init__(self, image, fixture, **kw):
        super().__init__(image, fixture, **kw)
        self.calls = []

    def boundary(self, u, pc, size, data):
        if pc == B+0xBE88:
            self.calls.append(arguments(u))
        return super().boundary(u, pc, size, data)


class Loader(Tail):
    def __init__(self, code, factory, user, selection, fixture):
        super().__init__(code, factory, user, selection, fixture)
        self.calls, self.initial = [], []

    def stub(self, u, pc, size, data):
        if pc == 0x35E40:
            source = self.get(0x48050, 4)
            if source == 4:
                self.calls.append(arguments(u))
            elif source == 2 and u.reg_read(reg.UC_ARM64_REG_X1) in (3, 5):
                self.initial.append(arguments(u))
        return super().stub(u, pc, size, data)


def audit():
    code = dict(slices())['arm64e']
    image = Images()
    factory = payload(local_record()[0])
    raw = user_layout(split_adcl(factory))
    assert len(raw) == SIZE
    saves = [Framework(image, raw, alss=i) for i in (0, 1)]
    for m in saves:
        assert m.play() == 0 and ('storage_boundary', SIZE) in m.events
    reference = saves[0].calls
    assert reference == saves[1].calls
    assert [(k, len(p), len(q)//4) for k, p, q in reference] == LAYOUT
    # There is no assumption about the physical meaning of these two indices.
    extras = [q for k, _, q in reference if k == 3]
    columns = [{q[i:i+4] for q in extras} for i in range(0, 20, 4)]
    assert list(map(len, columns)) == [1, 8, 9, 1, 1]
    assert {(q[4:8], q[8:12]) for q in extras} == set(product(columns[1], columns[2]))
    assert len({p for k, p, _ in reference if k == 3}) == 72

    gains = loads = absent = refused = 0
    for n, result in product((SIZE, ROUNDED), (0.0, 0.75)):
        m = Framework(image, raw)
        assert replay_gain(m, 0, n, result) == ['get100', 'ordinary_record', 'set75', 'get100']
        assert m.calls == reference and not any(k == 'storage_boundary' for k, _ in m.events)
        gains += 1
    for n in (SIZE, ROUNDED):
        fixture = raw+bytes(n-SIZE)
        for user, selection in product((None, False, True), product((False, True), repeat=3)):
            m = Loader(code, factory, user, selection, fixture)
            power, results, failure = m.play()
            assert not failure and power == ([0, 1] if user else [])
            assert results == ([(2, 'success')] if user or selection[0] else [])
            assert m.calls == reference and m.initial == reference[2:]
            loads += 1
        # Keep the same parser fixture but remove the preceding factory
        # source, or model refusal of its sole BCAL. Neither changes the tail.
        for first in (None, factory):
            m = Loader(code, first, True, (False,)*3, fixture)
            if first:
                m.block_error = ERROR
                refused += 1
            else:
                absent += 1
            assert m.play() == ([0, 1], [(2, 'failure')] if first else [], None)
            assert m.calls == reference and m.initial == (reference[2:] if first else [])
    assert (gains, loads, absent, refused) == (4, 48, 2, 2)
    return dict(save_cases=len(saves), gain_cases=gains, ordinary_load_cases=loads,
                no_factory_cases=absent, factory_47_error_cases=refused,
                compared_per_route=len(reference), user_block47=0, prc_parameter_pairs=len(extras),
                identical_in_fixture=True, measured_user_payload=None, physical_dimming=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
