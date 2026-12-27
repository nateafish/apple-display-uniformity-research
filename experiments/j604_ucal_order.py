"""J604 UCAL v5. Compare child order to set-block order with the same body types.

Only in-memory reproductions. No real services or raw argument output.
"""
from collections import Counter
import json
import sys

import unicorn.arm64_const as reg

from bcal_loader_sources_static import slices
from j604_ean_blocks import arguments
from j604_ucal_read import Read, expected_blocks
from j604_ucal_v5 import Cases, entries


class Timeline(Read):
    def __init__(self, code, factory, record):
        super().__init__(code, factory, record, aligned=True)
        self.user_calls = []
        self.positions = []

    def stub(self, u, pc, size, data):
        if pc == 0x35E40 and self.get(0x48050, 4) == 4:
            k = u.reg_read(reg.UC_ARM64_REG_X1)
            self.positions.append((k, sum(self.reads4), bool(self.closed)))
            self.user_calls.append(None if k == 47 else arguments(u))
        return super().stub(u, pc, size, data)


def audit():
    ref, code = Cases(), dict(slices())['arm64e']
    baseline = Timeline(code, ref.factory, ref.case())
    assert baseline.play() == ([0, 1], [(2, 'success')], None)
    assert baseline.verified() == expected_blocks(None, False, True)
    assert len(baseline.user_calls) == 75
    order, count = Counter(), 0
    for i in range(75):
        record = ref.case('B', position=i)
        parts = entries(record)
        assert len(parts) == 75 and parts[i][0] == b'BCAL'
        assert [part for k, _, part in parts if k != b'BCAL'] == ref.ordinary
        r = Timeline(code, ref.factory, record)
        assert r.play() == ([0, 1], [(2, 'success'), (4, 'success')], None)
        calls = r.verified()
        assert calls == expected_blocks('B', False, True, i)
        assert r.samples == [ref.pair[k][255:-1] for k in 'AB']
        assert [x for x in r.user_calls if x is not None] == baseline.user_calls
        idx = calls.index(47)
        assert r.user_calls[idx] is None
        assert r.positions[idx] == (47, 36+sum(len(c) for _, _, c in parts[:i+1]), False)
        assert all(n == len(record) for k, n, closed in r.positions if k in (5, 3))
        assert calls[-73:] == [5]+[3]*72
        assert r.events[-3:] == [('block', 4, 3, 1548), ('power', 1), ('normal', 1)]
        order[idx+1] += 1
        count += 1
    assert order == {1: 1, 2: 73, 3: 1} and count == 75
    return dict(mixed_positions=count, ordinal_of_user_47=dict(order),
                other_user_calls_unchanged=len(baseline.user_calls),
                final_47_in_mixed_cases=0, final_bcal='B', min_later_calls=73,
                device_result=None)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
