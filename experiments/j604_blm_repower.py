"""26D5036l J604, offline BLM object lifetime and repeated configuration.

Only local instruction slices run in Unicorn RAM. The harness supplies a
successful attachment and chooses the enabled module path. No I/O to the
screen, no M3 execution, no memory from a running controller.
"""
from hashlib import sha256
from itertools import product
import json
import numpy as np
import unicorn as uc
import unicorn.arm64_const as arm

from bcal_boot_order_static import DIGEST, dcp_file
from bcal_isolation import (
    ALLOC, BANK, DATA, GROUPS, LENGTH, META, N, OBJ, OUTPUT, SIZE, STACK, STREAM,
    WORK, X, expected, get, put, receive, run,
)
from j604_bcal_pair import make_pair, compare
from pza_sample_source_static import verify_reload_order

STATS = OUTPUT + 0x7a4000 + 0x6334


def simulation():
    raw = dcp_file('*/boot/*/usr/standalone/firmware/FUD/DCP.img4')
    assert sha256(raw).hexdigest() == DIGEST
    d = raw[4096:]
    verify_reload_order(d)
    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    m.ctl_set_cpu_model(arm.UC_CPU_ARM64_MAX)
    m.mem_map(0, len(d), uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(0, d)
    for start, size in ((OBJ, 0x30000), (META, 0x60000), (BANK, LENGTH),
                        (OUTPUT+0x6e9000, 0xb000), (OUTPUT+0x7a4000, 0x12000)):
        m.mem_map(start, size, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    put(m, META+0x28, 'I', 0x7a4000)
    # The in-memory output stream has no external capacity provider.
    def bounds(cpu, pc, width, data):
        assert cpu.reg_read(X) == STREAM and get(cpu, STREAM+8, 'II') == (0, 0)
        offset, src, n = [cpu.reg_read(X+k) for k in (1, 2, 3)]
        for idx, val in [(21, STREAM), (20, n), (23, src), (22, offset), (19, offset+4*n)]:
            cpu.reg_write(X+idx, val)
        cpu.reg_write(X, 0x7b6000)
        cpu.reg_write(arm.UC_ARM64_REG_PC, 0x1a3ad0)
    m.hook_add(uc.UC_HOOK_CODE, bounds, begin=0x1a3a98, end=0x1a3a98)
    return m


def queued(m):
    return bool(get(m, OBJ+0x20, 'I')[0] & 2)


def state(m, active, valid=True):
    assert get(m, OBJ+0xc0, 'B') == (active,)
    assert get(m, OBJ+0x1d0, 'B') == (int(valid),)


def measure(m, operation):
    touched = bytearray(SIZE)
    writes = []

    def read(_, access, addr, size, value, user):
        i = addr-WORK
        lo, hi = max(0, i), min(SIZE, i + size)
        assert hi > lo
        touched[lo:hi] = bytes([1]) * (hi-lo)

    def write(_, access, addr, size, value, user):
        assert size == 4 and addr % 4 == 0
        writes.append((addr, value & 0xffffffff))

    h = m.hook_add(uc.UC_HOOK_MEM_READ, read, begin=WORK, end=WORK+SIZE-1)
    j = m.hook_add(uc.UC_HOOK_MEM_WRITE, write, begin=BANK, end=STATS+139)
    try:
        operation()
    finally:
        m.hook_del(h)
        m.hook_del(j)
    if sum(touched) == N*8:
        assert touched == (bytes(4) + bytes([1])*8)*N
    return sum(touched), writes


def stats(m, *, obj=OBJ, stream=STREAM, stack=STACK):
    # Embedded defaults for J604 target 5, not an assertion about live BLTS.
    # Execute table providers after capacity, target and dispatch decisions.
    run(m, 0x2ccb3c, 0x2ccbc8, x20=obj, x24=obj+0x2be70, x0=stream, sp=stack)
    run(m, 0x2d8cf0, 0x2d8d08, x1=stack+0x1e0)
    run(m, 0x2d8c9c, 0x2d8cbc, x19=stack+0xc8, sp=stack)
    run(m, 0x2d8c08, 0x2d8c28, x19=stack+0x80, sp=stack)
    run(m, 0x2d8b60, 0x2d8bac, x0=5, x21=stack+0x3c, x20=stack+0x38, x19=stack+0x34, sp=stack)
    run(m, 0x2ccc80, 0x2cd114, x20=obj, x23=stream, sp=stack)


def activity_reset(m):
    # Only activity-byte store and the local state reset in the power callback.
    run(m, 0x2cb324, 0x2cb32c, x19=1, x20=OBJ)
    state(m, 1)
    run(m, 0x2cf00c, 0x2cf02c, x19=OBJ)
    state(m, 0)


def partial(m):
    # Start after base configuration, with no unrelated pending bits.
    run(m, 0x2cf3bc, 0x2cf3ec, x19=OBJ, x20=STREAM, sp=STACK)


def full(m):
    run(m, 0x2c81ec, 0x2c81f8, x20=OBJ, x19=STREAM, sp=STACK)


def cycle(m, blob):
    samples = blob[255:-1]
    assert len(samples) == SIZE
    receive(m, blob[12:], samples)
    state(m, 0)
    assert queued(m)
    # Discard all input, descriptor and allocation storage before any reload.
    m.mem_write(DATA, bytes([0xce])*len(blob))
    m.mem_write(ALLOC, bytes([0xdb])*32768)
    m.mem_write(STACK-2048, bytes(4096))
    m.mem_write(META+0x18, bytes(16))
    m.mem_write(BANK, bytes([0xa5])*LENGTH)
    start = bytes(m.mem_read(WORK, SIZE))
    assert start == samples
    read, packed = measure(m, lambda: partial(m))
    assert not queued(m)
    bank = bytes(m.mem_read(BANK, LENGTH))
    assert get(m, BANK+0x2c4, 'I') == (20646,)
    grid = np.frombuffer(samples, '<i2').reshape(N, 6)
    for off, stride, a, b, bits in GROUPS:
        expected_bytes = expected(grid[:, a:b], bits, stride).tobytes()
        assert bank[off:off+len(expected_bytes)] == expected_bytes
    sread, baseline = measure(m, lambda: stats(m))
    assert sorted(a for a, _ in baseline) == list(range(STATS, STATS+140, 4))
    activity_reset(m)
    # No new receive in the next three passes.
    assert measure(m, lambda: partial(m)) == (0, [])
    assert bytes(m.mem_read(BANK, LENGTH)) == bank
    assert measure(m, lambda: stats(m)) == (sread, baseline)
    activity_reset(m)
    empty = bytes([0xa5])*LENGTH
    m.mem_write(BANK, empty)
    assert measure(m, lambda: partial(m)) == (0, [])
    assert bytes(m.mem_read(BANK, LENGTH)) == empty
    assert measure(m, lambda: stats(m)) == (sread, baseline)
    activity_reset(m)
    assert measure(m, lambda: full(m)) == (read, packed)
    assert bytes(m.mem_read(BANK, LENGTH)) == bank
    assert measure(m, lambda: stats(m)) == (sread, baseline)
    assert not queued(m) and bytes(m.mem_read(WORK, SIZE)) == start
    activity_reset(m)
    return read, packed, sread, baseline


def power_cycle(m, target):
    # Test the real two masks in order, including the shared-word update.
    # No new parser input and a different, empty destination each pass.
    read, packed, sread, baseline = target
    assert not queued(m)
    run(m, 0x2cb324, 0x2cb32c, x19=1, x20=OBJ)
    state(m, 1)
    run(m, 0x2d81f8, 0x2d8210, x19=OBJ, x20=STREAM)
    assert not queued(m)
    run(m, 0x2d8210, 0x2d8274)
    assert get(m, OBJ+0x20, 'I')[0] == 0x1fb and queued(m)
    run(m, 0x2cf00c, 0x2cf02c, x19=OBJ)
    state(m, 0)
    # Model completion of independent bit-0 work, then the cap/control
    # decision from the base configuration. Leave the pending field intact.
    run(m, 0x2cf3a4, 0x2cf3b8, x19=OBJ, x20=STREAM)
    run(m, 0x2c824c, 0x2c8358, sp=STACK, x0=OBJ, x1=STREAM)
    assert m.reg_read(X+21) == 0x1103c
    assert queued(m)
    def reload():
        # Stop before bit 7 and bit 3, which belong to other tables.
        stop = m.hook_add(uc.UC_HOOK_CODE, lambda cpu, *_: cpu.emu_stop(), begin=0x2cf484, end=0x2cf484)
        try:
            run(m, 0x2cf3bc, 0x2cf484, x19=OBJ, x20=STREAM, sp=STACK)
        finally:
            m.hook_del(stop)
    coverage, writes = measure(m, reload)
    assert not queued(m) and coverage == read
    assert writes[:0x2bc0] == [(OUTPUT+0x6e9000+4*i, 0) for i in range(0x2bc0)]
    assert writes[0x2bc0:] == packed
    assert measure(m, lambda: stats(m)) == (sread, baseline)
    state(m, 0)


def check_gates():
    # External query and module-ready results are inputs, not observations.
    m = simulation()
    count = 0
    for flag, query, ready in product((0, 1), repeat=3):
        put(m, META+0x268, 'B', flag)
        run(m, 0x333234, 0x333240, x19=META, x0=query)
        run(m, 0x333250, 0x333254)
        assert m.reg_read(X+2) == flag & query
        run(m, 0x2cf194, 0x2cf1a0, x0=OBJ, x1=STREAM)
        enters = ready and not (flag and query)
        run(m, 0x2cf1a4, 0x2cf1ac if enters else 0x2cf3ec, x0=ready)
        count += enters
    assert count == 3
    return count


def main():
    gates = check_gates()
    a, b = make_pair()
    samples, pairs = compare(a, b)
    m = simulation()
    original, zero, restored = (cycle(m, blob) for blob in (a,b,a))
    assert original == restored
    read, packed, sread, baseline = zero
    assert (read, len(packed), sread, len(baseline)) == (SIZE, 26374, N*8, 35)
    for i in (1,3):
        assert [p for p,_ in original[i]] == [p for p,_ in zero[i]]
    changed = {p for (p,x),(_,y) in zip(original[1],packed) if x != y}
    assert changed == {BANK+0x4800+12*i+j for i in range(N) for j in (0,4)}
    changed_stats = [(p-STATS)//4 for (p,x),(_,y) in zip(original[3],baseline) if x != y]
    assert changed_stats == [0, 1]
    assert len(changed) == pairs
    assert all(y == 0 for p, y in packed if p in changed)
    for blob, reference in ((a, original), (b, zero)):
        m = simulation()
        assert cycle(m, blob) == reference
        for marker in (0x31, 0x72, 0xb6):
            m.mem_write(BANK, bytes([marker])*LENGTH)
            m.mem_write(STATS, bytes([marker])*140)
            power_cycle(m, reference)
            assert bytes(m.mem_read(WORK, SIZE)) == blob[255:-1]
        # Cold initialization clears the valid byte even if old samples linger.
        run(m, 0x2d856c, 0x2d8578, x19=OBJ, sp=STACK)
        state(m, 0, valid=False)
        assert bytes(m.mem_read(WORK, SIZE)) == blob[255:-1]
        run(m, 0x2c824c, 0x2c8358, sp=STACK, x0=OBJ, x1=STREAM)
        assert m.reg_read(X+21) & 60 == 0 and get(m, BANK+0x2c4, 'I') == (13860,)
    print(json.dumps(dict(
        scope='26D5036l J604 offline slices', gate_cases_entered_of_8=gates,
        nonzero_offsets_removed=samples, changed_zone_words=len(changed),
        sample_bytes_read=read, pack_writes=len(packed), stats_bytes_read=sread,
        stats_writes=len(baseline), changed_stats_indices=changed_stats,
        repeated_reloads_per_input=3, cold_default=13860, valid_scale=20646,
        no_pending_partial_writes=0, restored_original=True,
    ), indent=2))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('assertions required')
    main()
