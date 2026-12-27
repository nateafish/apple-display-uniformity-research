"""Connect two offline J604 emulators at the loader's block-47 boundary.

Source 4 normally contains user records. A and B there are counterfactual
parser inputs, not EAN files, not the result of a user calibration. No
storage, system service, live firmware, mapping or driver is called. Reads
a local model-specific reference, emits only counts and labels.
"""
import hashlib
import json
import struct

import unicorn.arm64_const as arm

from bcal_hibernate_static import boot_image
from bcal_isolation import N, SIZE
from factory_bcal import local_record, payload, split_adcl
from j604_bcal_pair import make_pair, compare
from j604_loader_cycle import ERROR
from j604_loader_last import REJECT, capture
from j604_loader_launch import Launch, assets, user_layout
from j604_loader_power import CTRL, LIMIT, OUT, Power, verify_paths
from j604_usercal_order import check_result, load_images


class Relay(Launch):
    """Use actual parser order. Impose only when the simulated panel turns off."""
    def __init__(self, code, factory, extra, panel, off):
        super().__init__(code, factory, assets(143), extra, initial=True)
        self.panel = panel
        self.off = off
        self.received = []
        self.packed = None
        self.activated = None
        self.next_frame = None
        self.frames = []

    def stub(self, u, pc, size, data):
        selector = u.reg_read(arm.UC_ARM64_REG_X1)
        t = self.panel
        if pc == 0x35E30 and not selector:
            assert not self.received and self.packed is None
            if self.off == 'before_factory':
                t.turn_off()
        if pc == 0x35E40 and selector == 47:
            assert self.packed is None and ('power', 0) in self.events
            assert u.reg_read(arm.UC_ARM64_REG_X3) == 288
            assert u.reg_read(arm.UC_ARM64_REG_X4) == u.reg_read(arm.UC_ARM64_REG_X5) == 0
            header = u.reg_read(arm.UC_ARM64_REG_X2)
            body = self.get(header+0x110)
            assert self.get(header+0x10C, 4) == 32768 and self.get(header+0x118, 4) == N
            frame = bytes(u.mem_read(header, 288)), bytes(u.mem_read(body, 32768))
            current, = [key for key, raw in t.source.items() if raw[255:-1] == frame[1][:SIZE]]
            self.frames.append(frame)
            source = self.get(0x48050, 4)
            # The first user-source call follows 76 factory + 21 generic calls.
            if source == 4:
                assert len(self.received) == 1 and sum(e[0] == 'block' for e in self.events) == 97
            else:
                assert source == 2 and not self.received
            # No DCP parser substitution: both buffers come from this loader call.
            status = t.send(current, framed=frame)
            assert status in (0, REJECT)
            self.block_error = {0: 0, REJECT: ERROR}[status]
            self.received.append((source, current, 'failure' if status else 'success'))
            if self.off == 'after_factory' and source == 2:
                t.turn_off()
        if pc == 0x35E30 and selector:
            # Ordinary second power-up. Do not assume a table is valid just
            # because the last source was present or the loader continued.
            assert self.packed is None and self.received
            if self.off == 'after_sources':
                t.turn_off()
            assert not t.active()
            t.start(False)
            self.packed = t.static()
            t.check_controls()
            if t.valid:
                self.activated = t.enable()
                self.next_frame = t.step(0x2D82E4)
                assert t.mask() == 0
        super().stub(u, pc, size, data)


def audit():
    code, d = load_images()
    host = boot_image()
    verify_paths(d)
    assert REJECT == 0x8000000B and ERROR == 0xE00002C7
    assert hex(REJECT) in check_result(code, d)
    factory, flags = local_record(extra_flags=('enableLAC', 'enableBLMSloper'))
    assert all(flags[k] for k in ('IOMFBSupports2DBL', 'enableLAC', 'enableBLMSloper'))
    full = payload(factory)
    a, b = make_pair()
    assert full[12:24448] == a[12:]
    # Negative controls only. Test these two existing lab inputs as-is.
    # Never build, change or save a storage envelope.
    for raw in (a, b):
        assert struct.unpack_from('<4sII4s', raw) == (b'LCDA', 3 << 16, len(raw)//4, b'LACB')
        assert raw[20:36] != hashlib.md5(raw[36:]).digest()
    changed, words = compare(a, b)
    pair = dict(A=a, B=b)
    reference = capture(full)

    def model(seed):
        return Power(d, host, pair, reference, seed, (1, 1, 1))

    refs = {key: model(key).zones() for key in pair}
    assert refs['A'] != refs['B']
    fixtures = {'absent': None, 'ordinary_user_types': user_layout(split_adcl(full)),
                'isolated_A': a, 'isolated_B': b}
    traces, stats, frames, swaps, rows = {}, {}, {}, {}, []
    for name, extra in fixtures.items():
        for off in ('before_factory', 'after_factory', 'after_sources'):
            # Begin with the opposite table to catch stale output.
            seed = 'A' if extra == b else 'B'
            t = model(seed)
            r = Relay(code, full, extra, t, off)
            events = r.run()
            assert events[:4] == [('normal', 0), ('power', 0), ('source', 2, 1, 0, 1),
                                  ('block', 2, 47, 288)]
            assert events[-2:] == [('power', 1), ('normal', 1)]
            assert [e for e in events if e[0] == 'power'] == [('power', 0), ('power', 1)]
            assert [e for e in events if e[0] == 'source'][-1] == ('source', 4, 32, 0, 1)
            results = [(2, 'A', 'success' if off == 'before_factory' else 'failure')]
            tail = None
            if name.startswith('isolated_'):
                tail = name[-1]
                results.append((4, tail, 'failure' if off == 'after_sources' else 'success'))
                assert events[-3] == ('block', 4, 47, 288)
            assert r.received == results
            assert r.results == [(s, status) for s, key, status in results]
            assert r.samples == [pair[key][255:-1] for _, key, _ in results]
            assert r.frames[0] == reference
            if tail:
                assert frames.setdefault(tail, r.frames[1]) == r.frames[1]
            valid = off == 'before_factory' or (tail is not None and off == 'after_factory')
            expected = (tail or 'A') if valid else seed
            assert t.current == t.output == expected and t.zones() == refs[expected]
            assert t.valid == valid and not t.pending()
            scale = t.get(OUT+LIMIT, 'I')
            assert scale == (20646 if valid else 13860)
            if valid:
                assert t.active() and len(r.packed) == 48012
                assert [v for p, v in r.packed if p == CTRL] == [0x11107C]*2
                assert traces.setdefault(expected, r.packed) == r.packed
                assert stats.setdefault(expected, r.activated) == r.activated
                assert swaps.setdefault(expected, r.next_frame) == r.next_frame
            else:
                assert r.activated is None and not t.active()
            rows.append(dict(last_source=name, off=off, calls=results,
                             packed_valid=expected if valid else None, scale=scale))
    assert frames['A'][0] == frames['B'][0] and frames['A'][1][SIZE:] == frames['B'][1][SIZE:]
    assert swaps['A'] == swaps['B'] and len(swaps['B']) == 336
    assert [x for x, _ in traces['A']] == [x for x, _ in traces['B']]
    delta = [(p, v) for (p, x), (_, v) in zip(traces['A'], traces['B']) if v != x]
    assert len(delta) == words == 2*N
    assert set(delta) == {(0x6B8800+12*i+j, 0) for i in range(N) for j in (0, 4)}
    assert [i for i, (x, y) in enumerate(zip(stats['A'], stats['B'])) if x != y] == [0, 1]
    return dict(offline=True, simulated_storage_and_transport=True, panel_writes=0,
                isolated_inputs_matching_user_record_check=0,
                original_changed_offsets=changed, different_words=len(delta),
                non_bcal_calls_between=96, dynamic_local_dimming=None, cases=rows)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
