"""J604 26B123: compare all 35 statistics words against the two zone banks.

A Unicorn fixture only. No real mapping, display requests, power changes,
firmware changes or sample output. The harness schedules the calls explicitly.
"""
import argparse
from pathlib import Path

import numpy as np
import unicorn as uc

from bcal_isolation import (
    BANK, GROUPS, LENGTH, OBJ, OUTPUT, SIZE, STACK, STREAM, WORK, X, N,
    expected, get, run,
)
from j604_adcl_audit import compare, read_blob
from j604_linux_bcal_consumers import audit as verify_paths
from j604_linux_lus_check import apple, check, verify
from j604_linux_stats_paths import audit as verify_update
from j604_lus_isolation import control, prepare, readback
from j604_lus_replay import PC, Parser, Receiver, fixture

SHARED = OUTPUT+0x7A4000
STATS = SHARED+0x6334


def capacity(m, pc, *_):
    # External capacity query for a memory-only stream. Leave the original
    # bounds comparison and array writer in place.
    check(m.reg_read(X) == STREAM and get(m, STREAM+8, "II") == (0, 0), "stream")
    m.reg_write(X+21, STREAM)
    m.reg_write(X+20, m.reg_read(X+3))
    m.reg_write(X+23, m.reg_read(X+2))
    m.reg_write(X+22, m.reg_read(X+1))
    m.reg_write(X+19, m.reg_read(X+1)+4*m.reg_read(X+3))
    m.reg_write(X, 0x7B6000)
    m.reg_write(PC, 0x1A2A50)


def alternatives(d, a, b, board_a, board_b):
    # Independent fixture with no BLTS. Do not clear a loaded board record.
    r = Receiver(d)
    m = r.m
    prepare(m)
    r.at(0x1A2A18, capacity)
    check([get(m, 0x8760D0+8*i, "I")[0] for i in range(4)] ==
          [0x2D4850, 0x2D47C0, 0x2D472C, 0x2D4688], "default providers")
    names = [get(m, 0x879B40+8*i, "I")[0] for i in range(12)]
    check([i+1 for i, addr in enumerate(names) if d.startswith(b"DispTarget604\0", addr)]
          == [5], "J604 target")
    results = []
    for req in (a, b, a):
        r.accept(*req)
        results.append(statistics(m, embedded=True))
    first, second, last = results
    check(first == last and [i for i in range(35) if first[i] != second[i]] == [0, 1],
          "embedded A/B/A")
    for x, y in ((first, board_a), (second, board_b)):
        check(x[2] != y[2] and x[3:] != y[3:], "source distinction")
    print("Embedded J604 control: first two coefficients also changed; source baselines differ.")


def default_values(m):
    # Run the four table providers after their target/capacity queries.
    # The scalar provider receives the J604 target number (index + 1).
    run(m, 0x2C86AC, 0x2C8738, x20=OBJ, x24=OBJ+0x2BE70, x0=STREAM, sp=STACK)
    run(m, 0x2D4860, 0x2D4878, x1=STACK+0x1E0)
    run(m, 0x2D480C, 0x2D482C, x19=STACK+0xC8, sp=STACK)
    run(m, 0x2D4778, 0x2D4798, x19=STACK+0x80, sp=STACK)
    run(m, 0x2D46D0, 0x2D471C, x0=5, x21=STACK+0x3C, x20=STACK+0x38, x19=STACK+0x34, sp=STACK)
    run(m, 0x2C87F0, 0x2C8C84, x20=OBJ, x23=STREAM, sp=STACK)


def zero_codes(d):
    # Independent check of what zero in each 13-bit output field means to
    # the statistics decoder. Test both endpoints and direct selection.
    verify(d, {0x2C53D8: "bfxil w22, w10, #0, #0xd", 0x2C53F4: "bfi w22, w9, #0x10, #0xd"})
    m = Receiver(d).m
    codes = [x for x in range(65536) if not x & 0x1FFF]
    check(len(codes) == 8, "zero encodings")
    for start, stop, reg in ((0x2C89FC, 0x2C8A0C, 5), (0x2C8A48, 0x2C8A58, 7),
                             (0x2C8A74, 0x2C8A84, 5)):
        for x in codes + [1, 4095, 4096, 8191]:
            m.reg_write(X+reg, x if x < 32768 else x | 0xFFFF0000)
            run(m, start, stop)
            ref = (x & 4095) - 16384*((x >> 12) & 1)
            check(m.reg_read(X+reg) == (ref & 0xFFFFFFFF), "statistics decoding")
    print("All eight halfwords packing to zero also decode to zero on all three statistics paths.")


def statistics(m, *, embedded=False):
    writes = []

    def trace(_m, _kind, address, size, _value, _):
        check(size == 4, "statistics store width")
        writes.append(address-STATS)

    m.mem_write(STATS, b"\xa5"*140)
    h = m.hook_add(uc.UC_HOOK_MEM_WRITE, trace, begin=STATS, end=STATS+139)
    try:
        # Start after selecting the 2D case and the output stream. The board
        # provided BLTS via its own actual parser and receiver, never edited.
        check(get(m, OBJ+0x2C4D0, "B") == (int(not embedded),), "wrong BLTS source")
        if embedded:
            default_values(m)
        else:
            run(m, 0x2C86AC, 0x2C8C84, x20=OBJ, x24=OBJ+0x2BE70, x0=STREAM, sp=STACK)
    finally:
        m.hook_del(h)
    check(sorted(writes) == list(range(0, 140, 4)), "35 statistics stores")
    return get(m, STATS, "35I")


def pending(m):
    return get(m, OBJ+0x20, "I")[0] & 2


def pack(m, samples):
    check(pending(m), "no pending BCAL")
    m.mem_write(BANK, b"\xa5"*LENGTH)
    run(m, 0x2CAFD8, 0x2CAFF4, x8=get(m, OBJ+0x20, "I")[0],
        x19=OBJ, x20=STREAM, sp=STACK)
    check(not pending(m) and get(m, BANK+0x2C4, "I") == (20646,), "pending pass")
    grid = np.frombuffer(samples, "<i2").reshape(N, 6)
    for offset, stride, first, last, bits in GROUPS:
        values = expected(grid[:, first:last], bits, stride)
        check(m.mem_read(BANK+offset, values.nbytes) == values.tobytes(), "zone packing")
    return bytes(m.mem_read(BANK, LENGTH))


def isolated(d, mini):
    source = Parser(d)
    source.parse(mini)
    check([req[0] for req in source.requests] == [47], "BCAL only")
    return source.requests[0]


def projected_output(original, zero):
    # A target for future comparisons. Only transform a Python list after
    # both calls have returned. Never put the projection back in the emulator.
    check(len(original) == len(zero) == 26409, "output store count")
    addresses = [a for a, _ in original]
    check(addresses == [a for a, _ in zero] and len(set(addresses)) == len(addresses),
          "different order or repeated store")
    check(GROUPS[1] == (0x4800, 3, 2, 6, 13), "zone layout")
    base = BANK + GROUPS[1][0]
    active = {base + 12*i + off for i in range(N) for off in (0, 4)}
    padding = {base + 12*i + 8 for i in range(N)}
    gains = {BANK+GROUPS[0][0]+4*i for i in range(N*GROUPS[0][1])}
    stats = {STATS + 4*i for i in range(35)}
    expected_addresses = active | padding | gains | stats | {BANK+0x2C4}
    check(expected_addresses <= set(addresses), "incomplete coverage")
    before = dict(original)
    check(before[BANK+0x2C4] == 20646 and all(before[a] == 0 for a in padding)
          and all(not before[a] & ~0x1FFF1FFF for a in active)
          and any(before[a] for a in active), "offset packing")
    target = [(a, 0 if a in active else v) for a, v in original]
    difference = [a for (a, x), (_, y) in zip(target, zero) if x != y]
    check(difference == [STATS, STATS+4], "actual B vs offset-only target")


def mapped_trace(r, req, reference, unchanged):
    from j604_linux_attachment import CAPACITY, STORAGE, mapped_control, select, setter

    m = r.m
    _, _, descriptor, samples = req
    # The dispatch is simulated in sections, with the same assumed map as
    # the positive control. Overwrite the entire buffer BEFORE downstream use.
    select(r, descriptor, 0)
    mapped_control(r, samples, 0xA5)
    check(setter(r, (STORAGE, CAPACITY)) == (0, 0), "mapped setter")
    m.mem_write(STORAGE, bytes([0x5A])*CAPACITY)
    check(m.mem_read(WORK, SIZE) == samples and pending(m), "attachment lifetime")
    stores = []

    def record(_m, _kind, addr, width, value, _):
        check(width == 4 and not addr % 4, "unaligned or non-word output")
        stores.append((addr, value & 0xFFFFFFFF))

    hook = m.hook_add(uc.UC_HOOK_MEM_WRITE, record, begin=OUTPUT, end=SHARED+0x11FFF)
    try:
        bank = pack(m, samples)
        first = stores.copy()
        check(len(first) == 26374, "pending pack")
        stores.clear()
        # Run only the packer call within the full configuration path.
        # Leave the object and its pending bit untouched between calls.
        run(m, 0x2C3D5C, 0x2C3D68, x20=OBJ, x19=STREAM, sp=STACK)
        check(stores == first and m.mem_read(BANK, LENGTH) == bank, "reload")
        words = statistics(m)
    finally:
        m.hook_del(hook)
    check((bank, words) == reference and not pending(m), "direct vs mapped")
    unchanged()
    # The allocator also contains temporary mapping objects. Compare only
    # the two existing board row arrays outside the backlight object.
    rows = {ptr: bytes(m.mem_read(ptr, n)) for ptr, n in r.live.items() if n == 130*68}
    check(len(rows) == 2, "two LUS arrays")
    return stores, (bytes(m.mem_read(OBJ, 0x30000)), rows)


def mapped_series(r, a, b, original, zero, unchanged):
    results = [mapped_trace(r, req, ref, unchanged)
               for req, ref in ((a, original), (a, original), (b, zero), (a, original))]
    initial, repeat, changed, restored = results
    check(initial == repeat == restored, "mapped A/A/B/A")
    projected_output(initial[0], changed[0])
    obj, rows = initial[1]
    start = WORK-OBJ
    check(changed[1] == (obj[:start] + b[3] + obj[start+SIZE:], rows),
          "unrelated changes in backlight object or rows")
    print("Assumed map, attachment erased before packing: A/A/B/A matched the direct control.")
    print("26409 output stores. Both packer calls agree. B differs from the target at stats 0, 1.")
    print("The target is an offline comparison only. No Linux or optical test.")


def test(d, vendor, pair):
    diff = compare(*pair)
    check(diff["left"]["kind"] == diff["right"]["kind"] == "BCAL-only"
          and diff["identical_prefix_and_pad"] and diff["identical_s1_s2"]
          and not diff["left"]["all_offsets_zero"] and diff["right"]["all_offsets_zero"],
          "expected original and S3-S6 zero pair")
    a, b = (isolated(d, mini) for mini in pair)
    p = Parser(d)
    p.entire_vendor(vendor)
    r = p.receiver
    m = r.m
    prepare(m)
    r.at(0x1A2A18, capacity)
    board = bytes(m.mem_read(OBJ+0x1D4, 0x174)), bytes(m.mem_read(OBJ+0x2C4D0, 124))

    def unchanged():
        check(board == (m.mem_read(OBJ+0x1D4, 0x174), m.mem_read(OBJ+0x2C4D0, 124)),
              "BLAH/BLTS changed")
        readback(r, vendor, p.requests, full=True)
        control(m, True)

    def receive(req):
        old = bytes(m.mem_read(BANK, LENGTH)), get(m, STATS, "35I")
        check(r.accept(*req) and pending(m), "receiver")
        check(old == (m.mem_read(BANK, LENGTH), get(m, STATS, "35I")),
              "synchronous pack or statistics update")

    def cycle(req):
        receive(req)
        bank = pack(m, req[3])
        words = statistics(m)
        check(m.mem_read(BANK, LENGTH) == bank, "statistics touched packed samples")
        unchanged()
        return bank, words

    original, repeat, zero, restored = (cycle(req) for req in (a, a, b, a))
    check(original == repeat == restored, "A/A/B/A restore")
    start = GROUPS[1][0]
    end = start + 4*N*GROUPS[1][1]
    check(original[0][:start] == zero[0][:start] and original[0][end:] == zero[0][end:]
          and any(original[0][start:end]) and not any(zero[0][start:end]), "bank difference")
    changed = [i for i, (x, y) in enumerate(zip(original[1], zero[1])) if x != y]
    check(changed == [0, 1], "expected exactly the first two coefficients to change")
    print("A/A/B/A: S1-S2 and 20646 retained. B changed 2 of 35 statistics words. A restored all.")

    alternatives(d, a, b, original[1], zero[1])
    mapped_series(r, a, b, original, zero, unchanged)

    # Schedule two distinct observations. No evidence of a live scheduling window.
    receive(b)
    check(pack(m, b[3]) == zero[0] and get(m, STATS, "35I") == original[1],
          "old statistics before recomputation")
    receive(a)
    check(statistics(m) == original[1] and bytes(m.mem_read(BANK, LENGTH)) == zero[0]
          and pending(m), "temporary combination")
    unchanged()
    check(pack(m, a[3]) == original[0] and statistics(m) == original[1], "next update")
    unchanged()
    print("B packed then A received: 35/35 original with zero offsets only until the next pending pass.")
    receive(a)
    check(pack(m, a[3]) == original[0], "reverse pass")
    receive(b)
    check(statistics(m) == zero[1] and bytes(m.mem_read(BANK, LENGTH)) == original[0]
          and pending(m), "reverse control")
    check(cycle(a) == original, "reverse restore")
    print("Reverse order confirmed independent sampling. 260 rows, BLAH, BLTS and tested gates retained.")


def audit(raw, vendor, saved=None):
    verify_paths(raw, vendor)
    verify_update(raw)
    zero_codes(raw[4096:])
    print("Synthetic pair")
    test(raw[4096:], vendor, fixture())
    if saved:
        print("Local pair (aggregate only)")
        test(raw[4096:], vendor, tuple(read_blob(saved / name)
                                      for name in ("A-original.adcl", "B-s3-s6-zero.adcl")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--apple", action="store_true", help="read public Apple ranges into RAM")
    src.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN_IM4P"))
    parser.add_argument("--pair", type=Path, help="existing mini A/B directory, read only")
    args = parser.parse_args()
    public = apple() if args.apple else tuple(p.read_bytes() for p in args.files)
    audit(*public, args.pair)
