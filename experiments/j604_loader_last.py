"""J604 in-memory controls for BCAL receipt versus repacking.

The factory descriptor is observed inside the simulated loader. The alternative
is a lab-only DCP parser control. The two emulators are separate; no host
transport, storage write, real frame, light measurement or device API.
"""
import json
import numpy as np
import unicorn as uc
import unicorn.arm64_const as arm

from bcal_hibernate_static import boot_image
from bcal_isolation import GROUPS, N, SIZE, expected, run
from bcal_loader_sources_static import slices
from factory_bcal import local_record, payload, split_adcl
from j604_bcal_gate_outcomes import (
    ALLOC, BLM, CLOSURE, DATA, META, REJECT, STACK, T2, Trial, WORK, image,
)
from j604_bcal_pair import make_pair, compare
from j604_loader_launch import Launch, assets, user_layout
from pza_sample_source_static import verify_reload_order
from pza_timing_override import verify

OUT = 0x3000000
BANK = OUT + 0x6B4000
BANK_SIZE = 0x30000
STREAM = META + 0x10000


class Capture(Launch):
    def stub(self, u, pc, size, data):
        if pc == 0x35E40 and u.reg_read(arm.UC_ARM64_REG_X1) == 47:
            assert not hasattr(self, 'header')
            assert u.reg_read(arm.UC_ARM64_REG_X4) == u.reg_read(arm.UC_ARM64_REG_X5) == 0
            header = u.reg_read(arm.UC_ARM64_REG_X2)
            self.header = bytes(u.mem_read(header, 288))
            self.attachment = bytes(u.mem_read(self.get(header+0x110), 32768))
        super().stub(u, pc, size, data)


def capture(factory):
    code = dict(slices())['arm64e']
    reference = None
    for extra in (None, user_layout(split_adcl(factory))):
        sim = Capture(code, factory, assets(143), extra, initial=True)
        events = sim.run()
        assert events[:3] == [('normal', 0), ('power', 0), ('source', 2, 1, 0, 1)]
        assert events[3] == ('block', 2, 47, 288)
        assert events[-2:] == [('power', 1), ('normal', 1)]
        assert sim.samples == [factory[255:24447]]
        if reference is None:
            reference = sim.header, sim.attachment
        else:
            assert reference == (sim.header, sim.attachment)
    return reference


class Panel(Trial):
    """Use the existing private lock/receiver model with a persistent output table."""
    def __init__(self, d, host, pair, captured, seed):
        # Trial first receives its 'B' argument, then marks the backlight active.
        super().__init__(d, host, dict(A=pair['A'], B=pair[seed]))
        self.source = pair
        self.captured = captured
        self.current, self.valid = seed, True
        self.output = None
        self.cpu.mem_map(OUT, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        self.cpu.mem_map(BANK, BANK_SIZE, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        self.put(STREAM, OUT)
        self.verify_samples(seed, True)
        self.packed = {}
        self.trace = []
        self.refresh()  # initialize the prior output; independent of tested submissions
        self.trace.clear()

    def pending(self):
        return self.get(BLM+0x20, 'I') & 2

    def active(self):
        return bool(self.get(BLM+0xC0, 'B'))

    def bank(self):
        return bytes(self.cpu.mem_read(BANK, BANK_SIZE))

    def send(self, key, *, framed=None):
        """Use a supplied loader capture, or the original A/P/B test convention."""
        before, pending = self.bank(), self.pending()
        table = 'A' if key == 'P' else key
        self.prepare(table)
        header = self.get(CLOSURE+0x28)
        if key == 'A' or framed is not None:
            loader, attachment = self.captured if framed is None else framed
            assert len(loader) == 288 and len(attachment) == 32768
            parsed = self.cpu.mem_read(header, 288)
            # Ignore only an emulator-specific pointer, high bytes beyond
            # the 16-bit load at +8 and the masked byte at +12.
            diff = {i for i, (x, y) in enumerate(zip(loader, parsed)) if x != y}
            assert diff <= {10, 11, 15, *range(0x110, 0x118)}
            assert attachment[:SIZE] == self.source[table][255:-1]
            assert self.cpu.mem_read(ALLOC, SIZE) == attachment[:SIZE]
            # The receiver reads the separate attachment passed by the
            # simulated closure; it cannot dereference the loader's pointer.
            self.cpu.mem_write(header, loader)
            self.cpu.mem_write(ALLOC, attachment)
        active = self.active()
        self.submit(T2)
        status = self.reg(0)
        assert status == (REJECT if active else 0)
        self.valid = not active
        if self.valid:
            self.current = table
        assert self.pending() == (pending if active else 2)
        self.verify_samples(self.current, self.valid)
        self.cpu.mem_write(ALLOC, bytes(32768))
        self.cpu.mem_write(header, bytes(288))
        self.cpu.mem_write(DATA, bytes(24436))
        assert self.bank() == before
        self.trace.append(key + (' rejected' if active else ' accepted'))
        return status

    def refresh(self):
        """Run the base check and incremental bit-1 branch, retaining old output."""
        queued = self.pending()
        before = self.bank()
        assert self.get(BLM+0x20, 'I') == queued  # isolate this reload reason
        self.go(0x2C824C, 0x2C8358, x0=BLM, x1=STREAM, sp=STACK)
        control = self.reg(21)
        assert control & 0x3C == (0x3C if self.valid else 0)
        after_base = self.bank()
        if not self.valid:
            assert self.get(BANK+0x2C4, 'I') == 13860 and control == 0x11000
        for off, stride, *_ in GROUPS:
            end = off + stride*4*N
            assert after_base[off:end] == before[off:end]
        coverage = bytearray(SIZE)
        writes = []

        def read(cpu, access, addr, length, value, data):
            lo, hi = max(addr-WORK, 0), min(addr-WORK+length, SIZE)
            assert lo < hi
            coverage[lo:hi] = b'\1' * (hi-lo)

        def write(cpu, access, addr, length, value, data):
            assert length == 4
            writes.append((addr-BANK, value & 0xFFFFFFFF))

        r = self.cpu.hook_add(uc.UC_HOOK_MEM_READ, read, begin=WORK, end=WORK+SIZE-1)
        w = self.cpu.hook_add(uc.UC_HOOK_MEM_WRITE, write, begin=OUT, end=BANK+BANK_SIZE-1)
        try:
            run(self.cpu, 0x2CF3BC, 0x2CF3EC, x19=BLM, x20=STREAM, sp=STACK)
        finally:
            self.cpu.hook_del(r)
            self.cpu.hook_del(w)
        assert not self.pending()
        assert sum(coverage) == (SIZE if queued and self.valid else 0)
        assert len(writes) == (26374 if queued and self.valid else 0)
        bank = self.bank()
        if writes:
            self.output = self.current
            assert control == 0x1103C and self.get(BANK+0x2C4, 'I') == 20646
            grid = np.frombuffer(self.source[self.output][255:-1], '<i2').reshape(N, 6)
            for offset, stride, first, last, bits in GROUPS:
                packed = expected(grid[:, first:last], bits, stride).tobytes()
                assert bank[offset:offset+len(packed)] == packed
            assert self.packed.setdefault(self.output, writes) == writes
        else:
            # No table writes here. Base configuration may already have
            # changed the scale for an invalid receipt.
            assert bank == after_base
        self.verify_samples(self.current, self.valid)
        self.trace.append('packed '+self.output if writes else 'no pack')
        return writes

    def play(self, steps):
        for op in steps:
            if op in ('A', 'B', 'P'):
                self.send(op)
            elif op == 'off':
                assert self.active()
                self.off(False)
                self.trace.append(op)
            elif op == 'on':
                assert not self.active()
                self.go(0x2CB324, 0x2CB32C, x19=1, x20=BLM)
                assert self.active()
                self.trace.append(op)
            elif op == 'refresh':
                self.refresh()
            else:
                raise ValueError(op)
        return self.current, self.valid, self.output, bool(self.pending())


def audit():
    d, host = image(), boot_image()
    verify_reload_order(d)
    verify(d, {
        0x2D7D00: 'ldrh w8, [x1, #8]', 0x2D7D08: 'ldr w8, [x1, #0xc]',
        0x2D7D0C: 'ands w8, w8, #0xffffff', 0x2D8110: 'ldr w10, [x9, #0x20]',
        0x2D8114: 'orr w10, w10, #2', 0x2D8118: 'str w10, [x9, #0x20]',
        0x2D8120: 'strb w10, [x9, #0x1d0]', 0x2CF3C4: 'tbnz w8, #1, #0x2cf46c',
        0x2CF478: 'ldr w8, [x19, #0x20]', 0x2CF480: 'str w8, [x19, #0x20]',
    })
    factory = payload(local_record()[0])
    a, b = make_pair()
    assert a[12:] == factory[12:24448] and a[255:-1] != b[255:-1]
    changed, words = compare(a, b)
    capture_a = capture(factory)
    # Steps are imposed schedules, not a claim that a second sender exists.
    # Each expected result is stored sample identity, validity, last packed
    # zone bytes, pending bit. Old output can survive loss of validity.
    cases = [
        ('B', 'off A refresh', ('A', True, 'A', False)),
        ('B', 'off P refresh', ('A', True, 'A', False)),
        ('A', 'off B refresh', ('B', True, 'B', False)),
        ('A', 'off B A refresh', ('A', True, 'A', False)),
        ('B', 'off A B refresh', ('B', True, 'B', False)),
        ('A', 'off B A B refresh', ('B', True, 'B', False)),
        ('B', 'off A refresh B', ('B', True, 'A', True)),
        ('B', 'off A refresh B refresh', ('B', True, 'B', False)),
        ('B', 'off A B refresh A refresh', ('A', True, 'A', False)),
        ('B', 'A off refresh', ('B', False, 'B', False)),
        ('B', 'A off B refresh', ('B', True, 'B', False)),
        ('A', 'off B refresh on A off refresh', ('B', False, 'B', False)),
        ('A', 'off A refresh on B off refresh', ('A', False, 'A', False)),
        ('B', 'off A on B off refresh', ('A', False, 'B', False)),
        ('B', 'off refresh', ('B', True, 'B', False)),
    ]
    results, traces = [], {}
    for seed, steps, target in cases:
        panel = Panel(d, host, dict(A=a, B=b), capture_a, seed)
        actual = panel.play(steps.split())
        assert actual == target, (steps, actual)
        assert not panel.active()
        for key, trace in panel.packed.items():
            assert traces.setdefault(key, trace) == trace
        if steps == 'off A B refresh':
            assert panel.trace == ['off', 'A accepted', 'B accepted', 'packed B']
        results.append(dict(seed=seed, steps=steps, stored=actual[0], valid=actual[1],
                            zone_bytes=actual[2], pending=actual[3],
                            scale=panel.get(BANK+0x2C4, 'I')))
    assert [p for p, _ in traces['A']] == [p for p, _ in traces['B']]
    differences = [(p, v) for (p, u), (_, v) in zip(traces['A'], traces['B']) if u != v]
    assert len(differences) == words == 2*N
    assert set(differences) == {(0x4800+12*i+j, 0) for i in range(N) for j in (0, 4)}
    return {'offline_only': True, 'changed_samples': changed, 'changed_words': words,
            'pack_writes': len(traces['B']), 'cases': results}


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
