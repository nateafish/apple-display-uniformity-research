"""26B123, J604: compare a single receiver call with the normal ADCL replay.

Offline only. A private parser supplies descriptors. Nothing constructs a Linux
RPC or contacts a device. All addresses below are in separate Unicorn instances.
"""
import argparse
from hashlib import sha256, sha384
from itertools import product
import math
from pathlib import Path

import numpy as np
import unicorn as uc

from bcal_isolation import (
    BANK, GROUPS, LENGTH, OUTPUT, STREAM, OBJ, META, DATA, STACK, WORK, N, SIZE, X,
    expected, f32, get, put, run,
)
from j604_adcl_audit import compare, read_blob
from j604_linux_lus_check import REFERENCE, VENDOR, apple, check, groups
from j604_linux_sloper import audit as check_gates
from j604_lus_replay import Parser, Receiver, fixture


def readback(receiver, vendor, sent, *, full):
    """Read the local software copy using original axis values, not slot indices."""
    m = receiver.m
    receiver.filled(full)
    expected_rows = {args: payload for block, args, payload, _ in sent if block == 54}
    check(len(expected_rows) == 260, "first pass")
    for group, rows in groups(vendor).items():
        axes = [sorted(set(axis)) for axis in zip(*rows)]
        for row in rows:
            indices = tuple(axis.index(v) for axis, v in zip(axes, row)) + (group,)
            original = expected_rows.pop(indices)
            put(m, DATA+0x1000, "4Q", *row, group)
            m.mem_write(DATA, bytes(68))
            result = receiver.call(0x2D2F8C, OBJ, DATA, DATA+0x1000, 4)
            if full:
                check(result == 0 and m.mem_read(DATA, 68) == original, "row readback")
            else:
                check(result == 0x80000007, "missing row control")
    check(not expected_rows, "missed a row")


def prepare(m):
    for location, size in ((BANK, LENGTH), (OUTPUT+0x7A4000, 0x12000)):
        m.mem_map(location, size, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    put(m, OBJ+0x68, "Q", META)
    put(m, META+0x28, "I", 0x7A4000)
    put(m, STREAM, "Q", OUTPUT)


def control(m, full):
    # Inspect the field before the rest of the full configuration routine.
    # Test both values of the independent option, without assuming its live value.
    saved = get(m, OBJ+0xA0, "B")[0], get(m, OBJ+0xB0, "I")[0]
    for group in (0, 2):
        for enabled in (0, 1):
            put(m, OBJ+0xA0, "B", enabled << 5)
            put(m, OBJ+0xB0, "I", group)
            run(m, 0x2C3D84, 0x2C3E50, sp=STACK, x0=OBJ, x1=STREAM)
            word = m.reg_read(X+21)
            check((word & 60) == 60 and (word >> 20 & 1) == (enabled and full), "control")
    put(m, OBJ+0xA0, "B", saved[0])
    put(m, OBJ+0xB0, "I", saved[1])


def downstream(m, samples):
    # Private memory stands in for the destination stream. No display writes.
    m.mem_write(BANK, b"\xa5"*LENGTH)
    run(m, 0x2C4910, 0x2C5548, sp=STACK, x0=OBJ, x1=STREAM)
    check(get(m, BANK+0x2C4, "I") == (20646,), "full scale")
    grid = np.frombuffer(samples, "<i2").reshape(N, 6)
    for base, stride, left, right, bits in GROUPS:
        words = expected(grid[:, left:right], bits, stride)
        check(m.mem_read(BANK+base, words.nbytes) == words.tobytes(), "packed samples")
    # Compare only the common coefficient before the unknown external inputs.
    run(m, 0x2C87F0, 0x2C8AFC, sp=STACK, x20=OBJ)
    denominator = f32(m, 3)
    run(m, 0x2C8AFC, 0x2C8B04)
    factor = f32(m, 0) / denominator
    check(math.isfinite(factor), "invalid factor")
    return bytes(m.mem_read(BANK, LENGTH)), factor


def receiver_state(receiver):
    # Include row storage outside the object. Only retain data in this process.
    m = receiver.m
    return (bytes(m.mem_read(OBJ, 0x30000)),
            {ptr: bytes(m.mem_read(ptr, n)) for ptr, n in receiver.live.items()})


def matched_control(d, vendor, pair):
    # Counterfactual comparison: same board bytes and BCAL on both sides.
    # The normal parser is a test control, not a proposed transport for board data.
    for alss, acss in product((False, True), repeat=2):
        for i, mini in enumerate(pair):
            pending, clean = (Parser(d, alss=alss, acss=acss) for _ in range(2))
            for p in (pending, clean):
                check(p.parse(pair[0]) == 1, "BCAL baseline")
                p.requests.clear()
            pending.entire_vendor(vendor)
            check(clean.parse(vendor[23:]) == 1, "ordinary parser control")
            check(pending.requests == clean.requests and len(pending.live) == 260
                  and not clean.live, "different first delivery or unexpected cleanup")
            sent = list(clean.requests)
            before = receiver_state(clean.receiver)
            check(receiver_state(pending.receiver) == before, "unequal initial BLM")
            for p in (pending, clean):
                p.requests.clear()
                check(p.parse(mini) == 1 and get(p.receiver.m, OBJ+0x1D0, "B") == (1,)
                      and p.receiver.m.mem_read(WORK, SIZE) == mini[255:-1], "mini result")
            check([r[0] for r in clean.requests] == [47] and not clean.failures,
                  "extra clean request")
            check([r[0] for r in pending.requests] == [47, 55, 55]+[54]*260
                  and len(pending.failures) == 260, "retained result")
            readback(clean.receiver, vendor, sent, full=True)
            readback(pending.receiver, vendor, sent, full=False)
            after = receiver_state(clean.receiver)
            reference = bytearray(before[0])
            reference[WORK-OBJ:WORK-OBJ+SIZE] = mini[255:-1]
            check(after == (reference, before[1]) and (after == before) == (i == 0),
                  "clean replay changed unrelated state")
    print("Matched BLM baselines, 4 ALSS/ACSS choices x A/B: "
          "ordinary cleanup 260/260 vs retained list 0/260, both returned 1")


def isolate(d, vendor, pair):
    diff = compare(*pair)
    check(diff["left"]["kind"] == diff["right"]["kind"] == "BCAL-only"
          and diff["identical_prefix_and_pad"] and diff["identical_s1_s2"]
          and not diff["left"]["all_offsets_zero"] and diff["right"]["all_offsets_zero"],
          "expected original/zero mini pair")
    matched_control(d, vendor, pair)
    # Parse each mini in a DIFFERENT instance from the receiver under test.
    only = []
    for mini in pair:
        separate = Parser(d)
        separate.parse(mini)
        check([r[0] for r in separate.requests] == [47], "not isolated")
        only.append(separate.requests[0])
    p = Parser(d)
    p.entire_vendor(vendor)
    sent = list(p.requests)
    r = p.receiver
    m = r.m
    prepare(m)
    readback(r, vendor, sent, full=True)
    touched = set()

    def record(_m, _kind, address, size, _value, _):
        if not (STACK-0x10000 <= address and address+size <= STACK):
            touched.update(range(address-OBJ, address-OBJ+size))

    allowed = set(range(0x20, 0x24)) | set(range(0xC4, 0x1D1)) | set(range(WORK-OBJ, WORK-OBJ+SIZE))
    results = []
    for index in (0, 0, 1, 0):
        req = only[index]
        touched.clear()
        hook = m.hook_add(uc.UC_HOOK_MEM_WRITE, record)
        try:
            r.accept(*req)
        finally:
            m.hook_del(hook)
        check(touched <= allowed and len(touched) == SIZE+266, "unexpected receiver writes")
        check(get(m, OBJ+0x20, "I")[0] & 2, "no update flag")
        readback(r, vendor, sent, full=True)
        control(m, True)
        state = bytes(m.mem_read(OBJ, 0x30000))
        results.append((state, *downstream(m, req[3])))

    a, repeat, b, restore = results
    check(a == repeat == restore, "repeat or restore")
    before = WORK-OBJ
    after = before+SIZE
    check(a[0][:before] == b[0][:before] and a[0][after:] == b[0][after:], "other BLM bytes")
    start = GROUPS[1][0]
    end = start + 4*N*GROUPS[1][1]
    check(a[1][:start] == b[1][:start] and a[1][end:] == b[1][end:] and
          any(a[1][start:end]) and not any(b[1][start:end]), "other packed bytes")
    check(a[2] != b[2], "expected the downstream coefficient to change")
    print("Isolated 47 A/A/B/A: 260/260 software rows identical at each step; "
          "only offset bank changed in tested packing; separate coefficient changed and returned")

    # The original parser still has its vendor rows. Re-reading A is not a
    # no-op even after successful direct A restoration.
    check(p.parse(pair[0]) == 1 and len(p.failures) == 260, "full parser control")
    readback(r, vendor, sent, full=False)
    control(m, False)
    r.accept(*only[0])
    readback(r, vendor, sent, full=False)
    control(m, False)
    print("ADCL A with retained list: 0/260 readable; isolated A afterwards: still 0/260")

    # Each refusal starts from a separate software object with valid BCAL.
    for active, capacity, status in [(1, 32768, 0x8000000B), (0, 0, 0x80000001),
                                     (0, SIZE, 0x80000001)]:
        candidate = Receiver(d)
        candidate.accept(*only[0])
        m = candidate.m
        put(m, OBJ+0xC0, "B", active)
        prior = bytearray(m.mem_read(OBJ, 0x30000))
        check(prior[0x1D0] == 1, "expected valid BCAL")
        prior[0x1D0] = 0
        result = candidate.call(0x2D37BC, OBJ, DATA, 0, 0, DATA+0x1000 if capacity else 0, capacity)
        check(result == status and m.mem_read(OBJ, 0x30000) == prior, "refusal")
    print("Active, missing and short attachment refusals cleared software BCAL validity. "
          "No IPC or optical test.")


def audit(raw, vendor, saved=None):
    check(sha256(raw).hexdigest() == REFERENCE and sha384(vendor).hexdigest() == VENDOR,
          "expected public J604 26B123 assets")
    check_gates(raw)
    print("Synthetic pair")
    isolate(raw[4096:], vendor, fixture())
    if saved:
        print("Local pair (aggregate only)")
        isolate(raw[4096:], vendor, tuple(read_blob(saved / name)
                                        for name in ("A-original.adcl", "B-s3-s6-zero.adcl")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true", help="read public Apple ranges into memory")
    source.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN_IM4P"))
    parser.add_argument("--pair", type=Path, help="existing private mini A/B directory, read only")
    args = parser.parse_args()
    public = apple() if args.apple else tuple(p.read_bytes() for p in args.files)
    audit(*public, args.pair)
