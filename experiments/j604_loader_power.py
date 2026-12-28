"""J604 26D5036l. Compare full pending work, a deferred reload, and a late BCAL.

Only pinned instruction slices and RAM. Synthetic module eligibility, peripheral
responses, profile, feature grid, timing, ordering and target-5 statistics.
No OS loader process, DCP connection, M3 execution or panel measurement.
"""
import json

import unicorn as uc

from bcal_boot_order_static import cfg, mandatory, reachable
from bcal_hibernate_static import boot_image
from bcal_lifetimes_static import timings
from bcal_isolation import N, GROUPS, SIZE, run
from bcal_postpack import (CTRL, LIMIT, END, SLOTS, configuration_inputs,
                           install_fixture_calls)
from factory_bcal import local_record, payload
from j604_bcal_gate import D, P, image, verify
from j604_bcal_pair import make_pair, compare
from j604_blm_repower import stats
from j604_loader_last import (Panel, capture, BLM, STACK, META, STREAM,
                              OUT, BANK, WORK)
from j604_loader_signal import check_order
from pza_sample_source_static import verify_reload_order

SHARED = 0x7A4000
STATS = OUT + SHARED + 0x6334


class Power(Panel):
    def __init__(self, d, host, pair, captured, seed, features):
        super().__init__(d, host, pair, captured, seed)
        self.outputs = {seed: self.zones()}
        for page in (0x1A3000, 0x2C6000, 0x2C7000, 0x2CD000, 0x3FE000,
                     0x2B1000, 0x2D0000, 0x265000, 0x333000, 0x400000, 0x8A3000):
            self.cpu.mem_map(page, 4096, uc.UC_PROT_READ | (uc.UC_PROT_EXEC if page < 0x400000 else 0))
            self.cpu.mem_write(page, d[page:page+4096])
        for offset, length in ((0x1000, 4096), (0x82000, 4096),
                               (0x6E4000, 0x3C000), (SHARED, 0x12000)):
            self.cpu.mem_map(OUT+offset, length, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        self.put(BLM+8, P+0x10)
        self.put(META+0x28, SHARED, 'I')
        self.put(P+0x3D98, BLM)
        self.put(D+0x6380, STREAM)
        assert self.get(P+0x90) == D and self.get(BLM+0x68) == META
        install_fixture_calls(self.cpu, 0x7B6000, META)
        configuration_inputs(self.cpu, BLM, META, STACK, 123, 0, features)
        # Initialize the previous output including feature data and control word.
        self.step(0x2C81D0)
        self.feature_input = features
        self.check_controls()

    def check_controls(self):
        sloper, lac, first = self.feature_input
        expected = (0x1103C if self.valid else 0x11000) | sloper << 20 | lac << 6
        assert self.get(OUT+CTRL, 'I') == expected
        assert self.get(OUT+LIMIT, 'I') == (20646 if self.valid else 13860)
        grid = bytes(self.cpu.mem_read(OUT+0x6E1840, 2*N))
        assert grid == first.to_bytes(2, 'little')+b'\2\0'+bytes(2*N-4)

    def zones(self):
        return tuple(bytes(self.cpu.mem_read(BANK+off, 4*N*stride))
                     for off, stride, *_ in GROUPS)

    def mask(self):
        return self.get(BLM+0x20, 'I')

    def turn_off(self):
        assert self.active() and self.mask() == 0
        self.go(0x31EA00, 0x31EA20, x19=P, x20=STREAM)
        assert (self.reg(21), self.reg(0), self.reg(1)) == (22, BLM, STREAM)
        self.go(0x2D81F4, 0x2D8274, x0=1, x19=BLM, x20=STREAM)
        assert self.mask() == 0x1FB and self.active()
        self.off(False)
        self.verify_samples(self.current, self.valid)
        assert self.mask() == 0x1FB and not self.active()

    def start(self, initial):
        # Model the initial selector or one already cleared by a prior success.
        self.go(0x273550, 0x273570, x19=P)
        if not initial:
            self.go(0x333628, 0x333630, x19=P)
        assert self.get(P+0x268, 'B') == int(initial)
        self.go(0x333174, 0x333194, x19=P, x20=STREAM)
        assert (self.reg(25), self.reg(0), self.reg(1)) == (22, BLM, STREAM)
        self.go(0x2CF008, 0x2CF02C, x0=1, x19=BLM)
        self.verify_samples(self.current, self.valid)
        assert self.mask() == 0x1FB and not self.active()

    def static(self, mode=2, provider_flag=1):
        self.put(D+0x613A, provider_flag, 'B')
        self.go(0x265038, 0x265058, x0=mode, x19=P)
        self.go(0x333234, 0x333254, x0=self.reg(8) & 1, x19=P, x20=STREAM, x26=P+0x3CE8)
        assert (self.reg(27), self.reg(0), self.reg(1)) == (22, BLM, STREAM)
        skip = self.reg(2)
        assert skip == (self.get(P+0x268, 'B') and mode == 2 and provider_flag)
        trace = self.step(0x2CF178, skip)
        self.go(0x333628, 0x333630, x19=P)
        assert not self.get(P+0x268, 'B')
        return trace

    def step(self, pc, skip=0, *, stream=STREAM):
        assert self.get(stream) == OUT
        trace = []
        before = self.zones()

        def write(cpu, access, addr, length, value, data):
            assert length == 4 and addr % 4 == 0
            trace.append((addr-OUT, value & 0xFFFFFFFF))

        hook = self.cpu.hook_add(uc.UC_HOOK_MEM_WRITE, write, begin=OUT, end=OUT+0x7B5FFF)
        try:
            run(self.cpu, pc, END, x0=BLM, x1=stream, x2=skip, sp=STACK, lr=END)
        finally:
            self.cpu.hook_del(hook)
        packed = [(p, x) for p, x in trace if p in SLOTS]
        if packed:
            assert self.valid and not self.pending() and len(packed) == len(SLOTS) == 13*N
            assert {p for p, _ in packed} == SLOTS
            self.output = self.current
            assert self.outputs.setdefault(self.output, self.zones()) == self.zones()
        else:
            assert self.zones() == before
        self.verify_samples(self.current, self.valid)
        return trace

    def enable(self):
        assert self.valid and not self.active()
        self.go(0x2CB168, 0x2CB19C, x0=BLM, x1=STREAM, x2=1)
        self.go(0x2CB1E4, 0x2CB27C, x0=0)
        self.go(0x2CB280, 0x2CB28C, x0=1)
        assert (self.reg(0), self.reg(1)) == (BLM, STREAM)
        # Separately exercise the sample-dependent portion with target-5 defaults.
        before = self.zones()
        touched = bytearray(SIZE)

        def sample(cpu, access, addr, length, value, data):
            lo, hi = max(0, addr-WORK), min(SIZE, addr-WORK+length)
            assert lo < hi
            touched[lo:hi] = b'\1' * (hi-lo)

        hook = self.cpu.hook_add(uc.UC_HOOK_MEM_READ, sample, begin=WORK, end=WORK+SIZE-1)
        try:
            stats(self.cpu, obj=BLM, stream=STREAM, stack=STACK)
        finally:
            self.cpu.hook_del(hook)
        assert touched == (bytes(4) + bytes([1])*8)*N
        self.go(0x2CB324, 0x2CB32C, x19=1, x20=BLM)
        assert self.active() and self.zones() == before
        return tuple(self.get(STATS+4*i, 'I') for i in range(35))


def verify_paths(d):
    from pza_switch_paths import TEXT
    check_order(d)
    timings(d)
    verify_reload_order(d)
    verify(d, {
        0x290654: 'movk x16, #0x3679, lsl #48', 0x290658: 'blraa x8, x16',
        0x273550: 'mov w20, #1', 0x27356C: 'strb w20, [x19, #0x268]',
        0x333628: 'mov w0, #1', 0x33362C: 'strb wzr, [x19, #0x268]',
        0x332F34: 'mov w0, wzr', 0x3334D4: 'cbz w0, #0x332f38',
        0x2CB1E4: 'cbz w0, #0x2cb278', 0x2CB280: 'cbz w0, #0x2cb2dc',
        0x2CB28C: 'bl #0x2cb678', 0x2CB328: 'strb w19, [x20, #0xc0]',
    })
    wake = cfg(d, 0x28F218, 0x291AF4)
    mandatory(wake, 0x28F218, 0x290B90, 0x290658)
    assert not reachable(wake, 0x290B90, 0x290658)
    pipe = cfg(d, 0x332D4C, 0x333640)
    assert {p for p, dest in pipe.items() if 0x332F38 in dest} == {
        0x332F34, 0x3334D4, 0x333630}
    mandatory(pipe, 0x332D4C, 0x333630, 0x333628, 0x33362C)
    # Only STRB (unsigned immediate) sites. Does not exclude aliased writes.
    words = memoryview(d[:TEXT]).cast('I')
    assert [i*4 for i, insn in enumerate(words)
            if (insn & 0xFFFFFC00) == (0x39000000 | (0x268 << 10))] == [0x27356C, 0x33362C]
    shared = cfg(d, 0x2CB678, 0x2CD118)
    mandatory(shared, 0x2CB678, 0x2CCD8C, 0x2CCC80)
    assert reachable(shared, 0x2CB678, 0x2CD114, omit=0x2CCD8C)


def audit():
    d, host = image(), boot_image()
    verify_paths(d)
    factory, flags = local_record(extra_flags=('enableLAC', 'enableBLMSloper'))
    assert all(flags[k] for k in ('IOMFBSupports2DBL', 'enableLAC', 'enableBLMSloper'))
    captured = capture(payload(factory))
    a, b = make_pair()
    assert a[12:] == payload(factory)[12:24448]
    changed, words = compare(a, b)
    refs, stat, swaps, traces = {}, {}, {}, {}

    def model(seed='A', features=(1, 1, 1)):
        t = Power(d, host, dict(A=a, B=b), captured, seed, features)
        assert refs.setdefault(seed, t.zones()) == t.zones()
        return t

    def check_stats(t):
        values = t.enable()
        assert stat.setdefault(t.current, values) == values

    def swap(t, mask):
        before = t.zones()
        writes = t.step(0x2D82E4)
        assert not any(p in SLOTS for p, _ in writes)
        assert t.zones() == before and t.mask() == mask
        return writes

    # Use a fresh, private BLM object for each sequence, retaining it for every step.
    for seed in 'AB':
        model(seed)
    assert refs['A'] != refs['B']
    for seq in ('A', 'B', 'AB', 'BA', 'ABA', 'BAB'):
        t = model()
        t.turn_off()
        for key in seq:
            t.send(key)
        t.start(False)
        z = t.static()
        assert t.output == seq[-1] and t.zones() == refs[seq[-1]]
        assert t.mask() == 0x70 and len(z) == 48012
        assert traces.setdefault(seq[-1], z) == z
        assert [x for p, x in z if p == CTRL] == [0x11107C, 0x11107C]
        assert sum(0x6E1840 <= p < 0x6E1840+2*N for p, _ in z) == N//2
        assert sum(0x6E9000 <= p < 0x6E9000+11200*4 for p, _ in z) == 11200
        t.check_controls()
        check_stats(t)
        w = swap(t, 0)
        assert swaps.setdefault(seq[-1], w) == w
    assert swaps['A'] == swaps['B'] and len(swaps['A']) == 336
    assert [p for p, _ in traces['A']] == [p for p, _ in traces['B']]
    delta = [(p, y) for (p, x), (_, y) in zip(traces['A'], traces['B']) if x != y]
    assert len(delta) == words == 2*N
    assert set(delta) == {(0x6B8800+12*i+j, 0) for i in range(N) for j in (0, 4)}
    stats_diff = [i for i, (x, y) in enumerate(zip(stat['A'], stat['B'])) if x != y]
    assert stats_diff == [0, 1]

    # Contrast one-at-a-time changes with A/B. LAC and Sloper are not
    # substitutes for observing physical dynamic zone response.
    controls = {}
    for features in ((0, 1, 1), (1, 0, 1), (1, 1, 3)):
        t = model(features=features)
        t.turn_off()
        t.send('B')
        t.start(False)
        z = t.static()
        t.check_controls()
        assert t.zones() == refs['B'] and len(z) == len(traces['B'])
        assert [p for p, _ in z] == [p for p, _ in traces['B']]
        controls[features] = [(p, x ^ y) for (p, x), (_, y) in zip(z, traces['B']) if x != y]
    assert controls == {
        (0, 1, 1): [(CTRL, 1 << 20)]*2, (1, 0, 1): [(CTRL, 1 << 6)]*2,
        (1, 1, 3): [(0x6E1840, 2)]}

    # Last receipt versus last packed data. The late case is an imposed
    # order only, not an assertion that another sender could run here.
    mismatch = []
    for seed, incoming in (('A', 'B'), ('B', 'A')):
        for defer in (True, False):
            t = model(seed)
            t.turn_off()
            t.send(incoming if defer else seed)
            t.start(defer)
            writes = t.static()
            assert len(writes) == (0 if defer else 48012)
            if not defer:
                t.send(incoming)
            assert t.zones() == refs[seed] and t.current == incoming and t.valid
            assert t.mask() == (0x1FB if defer else 0x72)
            t.check_controls()
            check_stats(t)
            swap(t, 0x10B if defer else 2)
            assert t.zones() == refs[seed]
            mismatch.append(dict(reason='deferred' if defer else 'late',
                                 zones=t.output, stats=t.current, after_swap=hex(t.mask())))
            # A later static pass is imposed, not guaranteed by that swap.
            t.static()
            assert t.zones() == refs[incoming] and t.mask() == 0
            t.check_controls()

    # An active-state rejection invalidates B even in the long path.
    t = model('B')
    t.send('A')
    assert not t.valid and t.active()
    t.turn_off()
    t.start(False)
    z = t.static()
    assert not any(p in SLOTS for p, _ in z)
    assert t.zones() == refs['B'] and not t.pending()
    t.check_controls()
    return dict(offline=True, full_pending_traces=6, changed_samples=changed,
                writes_each=len(traces['A']), different_words=words, control='0x11107c',
                feature_controls=len(controls), identical_lac_grid_words=N//2,
                changed_stats=stats_diff, identical_swap_writes=len(swaps['A']),
                separated_sources=mismatch, invalid_scale=t.get(OUT+LIMIT, 'I'),
                dynamic_local_dimming_measured=False)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
