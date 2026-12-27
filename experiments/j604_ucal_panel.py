"""Link the J604 v5 user reader, framework, receiver and repack in private RAM.

No live EAN access, display, register, or DMA I/O. The mapping and the
completion of power transitions are modeled. Non-47 calls reach the host
framework and get a modeled response, not a complete DCP simulation.
"""
import json
import struct
import sys

import unicorn as uc
import unicorn.arm64_const as reg

from bcal_hibernate_static import boot_image
from bcal_isolation import N, SIZE
from factory_bcal import local_record
from j604_bcal_gate_outcomes import ALLOC, BLM, CLOSURE, DATA, M, REJECT, T2, WORK
from j604_loader_cycle import ERROR
from j604_loader_framework import CheckedLaunch, Framework, Images, sites
from j604_loader_last import capture
from j604_loader_power import CTRL, LIMIT, OUT, Power, verify_paths
from j604_ucal_read import MemorySource, expected_blocks
from j604_ucal_v5 import Cases
from j604_usercal_order import check_result, load_images

DESCRIPTOR = 0x1750000  # a new page of synthetic RAM, separate from the parser


class Observed(Power):
    def __init__(self, d, host, pair, reference, seed, features):
        super().__init__(d, host, pair, reference, seed, features)
        self.cpu.mem_map(DESCRIPTOR, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        self.receipts = []
        self.cpu.mem_write(DATA, bytes(24436))
        self.cpu.mem_write(ALLOC, bytes(32768))

    def sample_label(self, samples):
        label, = [k for k, v in self.source.items() if samples == v[255:-1]]
        return label

    def receive(self, header, attachment):
        """Only the captured descriptor and bytes enter the mapped input.
        Do not prepare, preload or distribute a desired answer to this receiver.
        """
        assert len(header) == 288 and len(attachment) == 32768
        assert struct.unpack_from('<I', header, 0x10C)[0] == len(attachment)
        assert struct.unpack_from('<I', header, 0x118)[0] == N
        active, before, pending = self.active(), self.bank(), self.pending()
        old = bytes(self.cpu.mem_read(WORK, SIZE))
        self.cpu.mem_write(DESCRIPTOR, header)
        self.cpu.mem_write(ALLOC, attachment)
        self.cpu.mem_write(CLOSURE+0x20, struct.pack('<5Q', M, DESCRIPTOR, 288, 0, 0))
        reads, writes = bytearray(32768), bytearray(SIZE)

        def touch(cpu, kind, p, n, val, context):
            mask, base = context
            i, j = max(0, p-base), min(len(mask), p-base+n)
            assert i < j
            mask[i:j] = b'\1'*(j-i)

        hooks = [self.cpu.hook_add(kind, touch, (mask, base), begin=base, end=base+len(mask)-1)
                 for kind, mask, base in ((uc.UC_HOOK_MEM_READ, reads, ALLOC),
                                          (uc.UC_HOOK_MEM_WRITE, writes, WORK))]
        try:
            self.submit(T2)
            status = self.reg(0)
        finally:
            for hook in hooks:
                self.cpu.hook_del(hook)
            self.cpu.mem_write(DESCRIPTOR, bytes(288))
            self.cpu.mem_write(ALLOC, bytes(32768))
        result = bytes(self.cpu.mem_read(WORK, SIZE))
        self.valid = bool(self.get(BLM+0x1D0, 'B'))
        self.current = self.sample_label(result)
        self.receipts.append((self.sample_label(attachment[:SIZE]), status, sum(reads), sum(writes)))
        assert status == (REJECT if active else 0)
        assert self.valid == (not active) and self.pending() == (pending if active else 2)
        assert result == (old if active else attachment[:SIZE]) and self.bank() == before
        self.verify_samples(self.current, self.valid)
        return status


class Lab:
    def __init__(self):
        self.cases = Cases()
        self.code, self.d = load_images()
        self.host, self.v = boot_image(), Images()
        sites(self.v)
        verify_paths(self.d)
        assert hex(REJECT) in check_result(self.code, self.d)
        _, flags = local_record(extra_flags=('enableLAC', 'enableBLMSloper'))
        assert all(flags[k] for k in ('IOMFBSupports2DBL', 'enableLAC', 'enableBLMSloper'))
        self.reference = capture(self.cases.factory)
        self.zones = {k: self.new(k).zones() for k in 'AB'}
        assert self.zones['A'] != self.zones['B']

    def new(self, seed, features=(1, 1, 1)):
        return Observed(self.d, self.host, self.cases.pair, self.reference, seed, features)


class Dispatch(MemorySource, CheckedLaunch):
    def __init__(self, lab, record, panel, when, *, reload=True, factory=True, failure=()):
        super().__init__(lab.code, lab.cases.factory if factory else None, record,
                         Framework(lab.v, analytics=0), failure, reload=reload)
        self.prepare(record, aligned=True)
        self.lab, self.panel, self.when = lab, panel, when
        self.frames = []
        self.traces = []

    def response(self, source, key):
        if key != 47:
            return super().response(source, key)

        def boundary(header):
            size, addr, count = struct.unpack_from('<IQI', header, 0x10C)
            assert len(header) == 288 and (size, count) == (32768, N)
            data = bytes(self.u.mem_read(addr, size))
            self.frames.append((source, header, data))
            status = self.panel.receive(header, data)
            return ERROR if status else 0

        return boundary

    def light(self):
        t = self.panel
        assert not t.active()
        t.start(False)
        trace = t.static()
        t.check_controls()
        actual = None
        stats = swap = None
        if t.valid:
            actual, = [k for k, v in self.lab.zones.items() if t.zones() == v]
            assert actual == t.current == t.output
            assert len(trace) == 48012
            stats = t.enable()
            swap = t.step(0x2D82E4)
            assert len(swap) == 336 and t.mask() == 0 and t.active()
        self.traces.append((actual, trace, stats, swap))

    def stub(self, u, pc, size, data):
        key = u.reg_read(reg.UC_ARM64_REG_X1)
        super().stub(u, pc, size, data)
        t = self.panel
        if pc == 0x35E30 and not key and self.when == 'before_factory':
            t.turn_off()
        if pc == 0x35E40 and key == 47 and self.when == 'after_factory' and self.frames[-1][0] == 2:
            t.turn_off()
        if pc == 0x35E30 and key == 1:
            if self.when == 'after_sources':
                t.turn_off()
            self.light()


def observed_case(lab, key, only, when, features=(1, 1, 1), *, position=74):
    seed = 'A' if key == 'B' else 'B'
    t = lab.new(seed, features)
    r = Dispatch(lab, lab.cases.case(key, only=only, position=position), t, when)
    events = r.run()
    calls = r.verified()
    assert calls == expected_blocks(key, only, True, position)
    assert events[:4] == [('normal', 0), ('power', 0), ('source', 2, 1, 0, 1), ('block', 2, 47, 288)]
    assert events[-2:] == [('power', 1), ('normal', 1)]
    assert [e for e in r.fw.calls if e[0] in ('block', 'power')] == [
        e[:1]+e[2:] if e[0] == 'block' else e for e in events if e[0] in ('block', 'power')]
    assert r.frames[0][1:] == lab.reference
    wanted = [(2, 'A', when == 'before_factory')]
    if key:
        wanted.append((4, key, when != 'after_sources'))
    assert r.samples == [lab.cases.pair[k][255:-1] for _, k, _ in wanted]
    assert [s for s, _, _ in r.frames] == [src for src, _, _ in wanted]
    assert r.results == [(src, 'success' if ok else 'failure') for src, _, ok in wanted]
    assert t.receipts == [(k, 0 if ok else REJECT, SIZE if ok else 0, SIZE if ok else 0)
                          for _, k, ok in wanted]
    result = wanted[-1][1] if wanted[-1][2] else None
    (actual, trace, stats, swap), = r.traces
    assert actual == result and t.valid == (result is not None) and not t.pending()
    assert t.zones() == lab.zones[result or seed]
    assert t.get(OUT+LIMIT, 'I') == (20646 if result else 13860)
    if result:
        assert t.active() and t.current == t.output == result
        assert [p for p, _ in trace].count(CTRL) == 2
        assert sum(0x6E1840 <= p < 0x6E1840+2*N for p, _ in trace) == N//2
    else:
        assert not t.active() and stats is None and swap is None
    return r


def audit():
    lab = Lab()
    traces, headers, cases = {}, {}, {}
    runs = 0
    for key, only in ((None, False), ('A', True), ('B', True), ('A', False), ('B', False)):
        name = ('only_' if only else 'mixed_')+key if key else 'ordinary'
        results = []
        for when in ('before_factory', 'after_factory', 'after_sources'):
            r = observed_case(lab, key, only, when)
            k, writes, stats, swap = r.traces[0]
            if k:
                assert traces.setdefault(k, (writes, stats, swap)) == (writes, stats, swap)
            if key:
                # Separate descriptors may contain different emulated pointers.
                _, head, body = r.frames[1]
                common = head[:0x110]+head[0x118:], body[SIZE:]
                assert headers.setdefault('common', common) == common
            results.append(k)
            runs += 1
        cases[name] = results
    a, b = [traces[label] for label in 'AB']
    assert len(a[0]) == len(b[0]) == 48012 and [p for p, _ in a[0]] == [p for p, _ in b[0]]
    changed = [(p, v) for (p, w), (_, v) in zip(a[0], b[0], strict=True) if w != v]
    assert len(changed) == 2*N and set(changed) == {(0x6B8800+12*i+j, 0)
                                                   for i in range(N) for j in (0, 4)}
    changed_stats = [i for i, (x, y) in enumerate(zip(a[1], b[1], strict=True)) if x != y]
    assert len(a[1]) == 35 and changed_stats == [0, 1]
    assert a[2] == b[2] and len(a[2]) == 336
    # Positive controls: detect actual control or grid changes in the same path.
    controls = {(0, 1, 1): [(CTRL, 1 << 20)]*2, (1, 0, 1): [(CTRL, 1 << 6)]*2,
                (1, 1, 3): [(0x6E1840, 2)]}
    for settings, expected in controls.items():
        r = observed_case(lab, 'B', False, 'before_factory', settings)
        trace = r.traces[0][1]
        assert [p for p, _ in trace] == [p for p, _ in b[0]]
        assert [(p, x ^ y) for (p, x), (_, y) in zip(trace, b[0], strict=True) if x != y] == expected
        runs += 1
    assert runs == 18
    return dict(scenarios=runs, off_order=['before_factory', 'after_factory', 'after_sources'],
                packed_valid=cases, consumed_per_accepted_block=SIZE, writes=len(a[0]),
                changed_words=len(changed), changed_stats=changed_stats, next_frame=len(a[2]),
                scale=20646, contrast_controls=len(controls), storage_and_transport='modeled',
                full_non_bcal_firmware_effects=None, measured_dynamic_dimming=None)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
