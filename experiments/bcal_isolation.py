"""Offline, build-pinned Unicorn experiment. No physical device, MMIO or output blobs."""
import hashlib
import json
import struct
import numpy as np
import unicorn as uc
import unicorn.arm64_const as arm
from bcal_direction import dcp_file
from factory_bcal import bcal, check, local_record, payload, split_adcl

# All addresses below are private Unicorn RAM or local code offsets.
OBJ, META, STREAM, DATA = 0x1000000, 0x1050000, 0x1060000, 0x1070000
ALLOC, STACK, OUTPUT = 0x1080000, 0x10a0000, 0x2000000
N = 2016
WORK = OBJ+0xf9c
SIZE = N*12
X = arm.UC_ARM64_REG_X0


def machine(*, extra_code=()):
    image = dcp_file('*/boot/*/usr/standalone/firmware/FUD/DCP.img4')
    check(hashlib.sha256(image).hexdigest() ==
          '2b9a8266d6d3865d407020b47f3f878a4b2b000bcef7cef462d625691ad2aff8',
          'unknown firmware revision')
    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    m.ctl_set_cpu_model(arm.UC_CPU_ARM64_MAX)
    for start, size in ((0x5000, 4096), (0x1b7000, 4096), (0x1c2000, 4096),
                        (0x2c8000, 8192), (0x2cc000, 4096), (0x2ce000, 4096),
                        (0x2d7000, 8192), (0x399000, 8192), *extra_code):
        m.mem_map(start, size, uc.UC_PROT_READ | (uc.UC_PROT_EXEC if start < 0x399000 else 0))
        m.mem_write(start, image[4096+start:4096+start+size])
    for start, size in ((OBJ, 0x30000), (META, 0x60000), (OUTPUT, 4096),
                        (OUTPUT+0x6b4000, 0x30000)):
        m.mem_map(start, size, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    return m


def run(m, start, stop, **regs):
    for name, value in regs.items():
        m.reg_write(getattr(arm, 'UC_ARM64_REG_'+name.upper()), value)
    m.emu_start(start, stop, count=2_000_000)
    check(m.reg_read(arm.UC_ARM64_REG_PC) == stop, 'unexpected stop')


def get(m, addr, fmt):
    return struct.unpack('<'+fmt, m.mem_read(addr, struct.calcsize('<'+fmt)))


def put(m, addr, fmt, *values):
    m.mem_write(addr, struct.pack('<'+fmt, *values))


def receive(m, block, samples, *, expect_refusal=False):
    # Start at the BCAL parser. Simulate one allocation, stop before dispatch.
    m.mem_write(DATA, block)
    put(m, META+0x18, 'QQ', DATA+12, len(block)-12)
    run(m, 0x1b7304, 0x1b75d0, sp=STACK, x0=META, x1=DATA)
    check(m.reg_read(X) == 32768, 'allocation')
    run(m, 0x1b75d4, 0x1b7610, x0=ALLOC)
    header = m.reg_read(X+1)
    check(m.reg_read(X) == 47 and m.reg_read(X+2) == 288 and
          get(m, header+0x10c, 'IQI') == (32768, ALLOC, N), 'block descriptor')
    # Geometry for DispTarget604. No block manager or live display object.
    put(m, OBJ+0x2485c, 'II', 36, 56)
    put(m, OBJ+0x2486c, 'I', 2800)
    put(m, OBJ+0x68, 'Q', META)
    put(m, STREAM, 'Q', OUTPUT)
    if expect_refusal:
        put(m, OBJ+0xc0, 'B', 1)
        before = bytearray(m.mem_read(OBJ, 0x30000))
        check(before[0x1d0] == 1, 'needs prior valid state')
        before[0x1d0] = 0
    run(m, 0x2d7c4c, 0x2d7f28, sp=STACK-4096, x0=OBJ, x1=header,
        x2=0, x3=0, x4=ALLOC, x5=32768)
    if expect_refusal:
        check(m.reg_read(X+8) == 0x8000000b and before == m.mem_read(OBJ, 0x30000),
              'active-state refusal mismatch')
        return
    check(m.reg_read(X+8) == 0 and get(m, OBJ+0x1d0, 'B') == (1,) and
          get(m, OBJ+0x20, 'I')[0] & 2 and get(m, OBJ+0x1c8, 'II') == (SIZE, N) and
          bytes(m.mem_read(WORK, SIZE)) == samples, 'receiver mismatch')
    return bytes(m.mem_read(OBJ, 0x30000))


def f32(m, n):
    return struct.unpack('<f', struct.pack('<I', m.reg_read(arm.UC_ARM64_REG_S0+n)))[0]


def knee(m):
    # Stop before applying the common factor to two unknown downstream inputs.
    run(m, 0x2ccc80, 0x2ccf8c, sp=STACK, x20=OBJ)
    mean = f32(m, 2)
    denom = f32(m, 3)
    run(m, 0x2ccf8c, 0x2ccfb4)
    return dict(mean_code=mean*16384, scale=f32(m, 0)/denom)


def curves(m):
    # Default (no RXTK) curve construction. Do not issue any actual I/O.
    run(m, 0x2c8810, 0x2c89d8, sp=STACK, x29=STACK+0x140, x20=OBJ, x24=OBJ+0x2485c)
    return tuple(get(m, STACK+i, fmt) for i, fmt in
                 [(0x70, '6I'), (0x58, '6I'), (0x40, '5I'), (0xb8, '6I'),
                  (0xa0, '6I'), (0x88, '5I')])


def expected(grid, bits, stride):
    fields = grid.astype('<u4') & ((1 << bits)-1)
    result = np.zeros((N, stride), dtype='<u4')
    result[:, :fields.shape[1]//2] = fields[:, ::2] | (fields[:, 1::2] << 16)
    return result


# Only inspect private emulated arrays, never export their contents or addresses.
BANK = OUTPUT+0x6b4000
LENGTH = 0x30000
GROUPS = [(0x6c0b40-0x6b4000, 10, 0, 2, 14), (0x4800, 3, 2, 6, 13)]


def snapshot(m, state, pack_data, *, mark_valid=True, trace=None):
    m.mem_write(OBJ, state)
    if not mark_valid:
        put(m, OBJ+0x1d0, 'B', 0)
    m.mem_write(OUTPUT, b'\xa5'*4096)
    m.mem_write(BANK, b'\xa5'*LENGTH)
    run(m, 0x2c824c, 0x2c8358, x0=OBJ, x1=STREAM)
    ctl = m.reg_read(X+21)
    rxt = curves(m)
    k = knee(m) if mark_valid else None
    # Split-consumer comparison: the packing routine alone sees another copy.
    old = bytes(m.mem_read(WORK, SIZE))
    m.mem_write(WORK, pack_data)
    if trace is not None:
        def observe(_cpu, _access, addr, size, value, _data):
            check(size == 4 and addr % 4 == 0, 'unexpected output word size')
            trace.append((addr-BANK, value & 0xffffffff))
        hook = m.hook_add(uc.UC_HOOK_MEM_WRITE, observe, begin=OUTPUT, end=BANK+LENGTH-1)
    run(m, 0x2c8da0, 0x2c99b8, sp=STACK, x0=OBJ, x1=STREAM)
    if trace is not None:
        m.hook_del(hook)
    m.mem_write(WORK, old)
    check(bytes(m.mem_read(WORK, SIZE)) == old, 'copy restore')
    buf = bytes(m.mem_read(BANK, LENGTH))
    cap = get(m, BANK+0x2c4, 'I')[0]
    check(cap == (20646 if mark_valid else 13860), 'unexpected full scale')
    check(rxt[1][-1] == cap and rxt[:3] == rxt[3:], 'unexpected default curves')
    check(ctl & 60 == (60 if mark_valid else 0), 'unexpected control field')
    groups = []
    residual = bytearray(buf)
    grid = np.frombuffer(pack_data, '<i2').reshape(N, 6)
    for off, stride, first, last, bits in GROUPS:
        words = np.frombuffer(buf, '<u4', count=N*stride, offset=off).reshape(N, stride)
        if mark_valid:
            check(np.array_equal(words, expected(grid[:, first:last], bits, stride)),
                  'packed output differs from independent reference')
        else:
            check(np.all(words == 0xa5a5a5a5), 'invalid case touched zone banks')
        groups.append(words)
        residual[off:off+words.nbytes] = bytes(words.nbytes)
    return (ctl, rxt, k, groups, (bytes(residual), bytes(m.mem_read(OUTPUT, 4096))))


def compare(a, b):
    check(a[0] == b[0] and a[1] == b[1] and a[4] == b[4], 'unexpected global change')
    return [int(np.any(x != y, axis=1).sum()) for x, y in zip(a[3], b[3])]


def trace_control(original, neutral, restored):
    # Independent comparison on captured Unicorn events only, including order.
    check(original == restored and len(original) == len(neutral), 'trace restore')
    expected_slots = {base+4*j for base, stride, *_ in GROUPS for j in range(N*stride)}
    seen = set()
    changed = 0
    for (p, value), (q, new) in zip(original, neutral):
        check(p == q, 'word order changed')
        if p in expected_slots:
            check(p not in seen and new == 0, 'repeated or nonzero slot')
            seen.add(p)
            changed += int(value != new)
        else:
            check(value == new, 'non-zone write changed')
    check(seen == expected_slots, 'incomplete zone trace')
    return dict(all_stores=len(original), zone_stores=len(seen), changed_words=changed,
                other_stores_identical=len(original)-len(seen), original_order_preserved=True)


def main():
    record, _ = local_record()
    raw = payload(record)
    body, = split_adcl(raw)[b'BCAL']
    _, pos = bcal(body)
    samples = body[pos:pos+SIZE]
    check(raw[24:24+len(body)] == body, 'expected BCAL first')
    m = machine()
    block = raw[12:24+len(body)]
    state = receive(m, block, samples)
    grid = np.frombuffer(samples, '<i2').reshape(N, 6)
    trace_a, trace_b, trace_a2 = [], [], []
    original = snapshot(m, state, samples, trace=trace_a)
    results = {}
    # All changes below exist only in this Python process, with no export path.
    neutral_block = block[:12+pos] + bytes(SIZE) + block[12+pos+SIZE:]
    receive(m, neutral_block, bytes(SIZE), expect_refusal=True)
    check(bytes(m.mem_read(WORK, SIZE)) == samples, 'stale samples changed')
    m = machine()
    neutral_state = receive(m, neutral_block, bytes(SIZE))
    for label, columns in [('dual_axis', slice(0,2)), ('current', slice(2,6)),
                           ('both', slice(0,6))]:
        variant = grid.copy()
        variant[:, columns] = 0
        packed = variant.tobytes()
        start = WORK-OBJ
        modified = state[:start]+packed+state[start+SIZE:]
        if label == 'both':
            check(neutral_state == modified, 'full reparse differs outside samples')
        early = snapshot(m, modified, packed)
        late = snapshot(m, state, packed, trace=trace_b if label == 'both' else None)
        check(compare(early, late) == [0, 0] and late[2] == original[2], 'split mismatch')
        results[label] = dict(changed_zones=compare(original, late), early_knee=early[2],
                              packing_only_knee=late[2],
                              early_mean_change_pct=100*(early[2]['mean_code']/original[2]['mean_code']-1))
        if label == 'both':
            check(not any(x.any() for x in late[3]), 'nonzero zone output')
    default = snapshot(m, state, samples, mark_valid=False)
    # Repeat from the input block and check against the first emulated object.
    m = machine()
    restored_state = receive(m, block, samples)
    check(restored_state == state, 'reparsed state mismatch')
    restored = snapshot(m, restored_state, samples, trace=trace_a2)
    check(compare(original, restored) == [0, 0] and original[2] == restored[2], 'A/B/A mismatch')
    print(json.dumps(dict(emulator=uc.__version__, model='Mac16,1', build='26D5036g',
                          packing_trace=trace_control(trace_a, trace_b, trace_a2),
                          simulated_active_refusal_cleared_flag_only=True,
                          neutral_reparse_changed_only_samples=True,
                          received_int16=len(samples)//2, original_knee=original[2],
                          original_axis=original[1][1], fallback_axis=default[1][1],
                          fallback_skipped_both_banks=True,
                          cases=results, packed_words_checked=sum(t.size for t in original[3]),
                          packing_only_other_observations_equal=True,
                          restored_equal=True, hardware_state=None), indent=2))


if __name__ == '__main__':
    main()
