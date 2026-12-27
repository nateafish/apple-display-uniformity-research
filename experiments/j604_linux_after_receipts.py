"""Replay one DCP-local BLM message handler in private RAM (J604, 26B123).

Use the same hypothetical message in four distinct software states. No M3,
host RPC, hardware, timing, panel output or messages are generated outside RAM.
"""
import argparse
from hashlib import sha256, sha384
from itertools import product
from pathlib import Path

import unicorn as uc

from bcal_isolation import META, OBJ, OUTPUT, SIZE, WORK, put
from j604_adcl_audit import read_blob
from j604_linux_after_pack import FULL, Timeline, ZONE
from j604_linux_lus_check import REFERENCE, VENDOR, apple, check
from j604_linux_output_reload import SHARED, SHIFT, STATS, readback, receiver_state
from j604_lus_replay import fixture

MESSAGE = META+0x7000
MARKS = {(0, 13): 0x2BE80, (17, 15): 0xC1, (24, 14): 0xC2}


def replies(t, complete):
    m = t.m
    check(all(m.mem_read(OBJ+pos, 1) == bytes(1) for pos in MARKS.values()), 'prior flags')
    reads, stores, output = [], [], []
    result = []

    def watch(cpu, access, addr, width, value, _):
        if addr >= OUTPUT:
            output.append(access)
        elif access == uc.UC_MEM_WRITE:
            stores.append((addr-OBJ, width, value))
        else:
            reads.append((addr-OBJ, width))

    hooks = [m.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, watch,
                        begin=lo, end=hi-1)
             for lo, hi in [(OBJ, OBJ+0x30000), (OUTPUT, SHARED+SHIFT+0x12000)]]
    try:
        # Each pair appears twice. The second pass can write the same value
        # again even when a before/after snapshot would show no difference.
        for a, b in list(product((0, 17, 24), (13, 14, 15)))*2:
            put(m, MESSAGE, "5I", 0, 0, a, b, 0)
            old, rows = receiver_state(t.r)
            expected = bytearray(old)
            writes = []
            if (a, b) in MARKS:
                pos = MARKS[a, b]
                expected[pos] = 1
                writes.append((pos, 1, 1))
            stores.clear()
            ret = t.r.call(0x2C6160, OBJ, MESSAGE)
            check(ret == int((a, b) != (17, 15)) and stores == writes, "flag or return")
            check(not reads and not output, "handler inspected the BLM or output window")
            check(receiver_state(t.r) == (expected, rows), "additional state change")
            result.append((ret, tuple(stores)))
    finally:
        for hook in hooks:
            m.hook_del(hook)
    check(result[9:] == result[:9] and m.mem_read(WORK, SIZE) == t.samples,
          "repeat delivery or source")
    readback(t.r, t.vendor, t.p.requests, full=complete)
    return result


def compare(d, vendor, mini, group):
    results, stats, images = [], [], {}
    for complete, late in product((True, False), repeat=2):
        t = Timeline(d, vendor, mini, group, 1)
        if not complete:
            # Retained BLSP negative control. Restart from a fresh fixture
            # for each condition so all three status flags begin clear.
            first = list(t.p.requests)
            t.p.requests.clear()
            check(t.p.parse(mini) == 1 and len(t.p.failures) == 260 and
                  [n for n, *_ in t.p.requests] == [47, 55, 55]+[54]*260, "LUS loss control")
            t.p.requests[:] = first
            t.source_writes.clear()
        t.late = late
        result = t.event("full", False, complete=complete)
        check(any(t.points[FULL][1]) and any(result[0][ZONE]) == (not late), "wrong output")
        images[complete, late] = result[0][ZONE]
        off = STATS-SHARED
        stats.append(result[-1][off:off+140])
        results.append(replies(t, complete))
    check(len(set(stats)) == 1 and images[True, False] == images[False, False],
          "wrong control outputs")
    check(all(outcome == results[0] for outcome in results), "handler outcomes differ")
    print(f"Group {group}: 4 states x 18 messages. Identical returns and flag writes; "
          "no BLM reads or stream access by this handler.")


def audit(raw, vendor, saved=None):
    check(sha256(raw).hexdigest() == REFERENCE and sha384(vendor).hexdigest() == VENDOR,
          "expected public 26B123")
    sources = [fixture()[0]]
    if saved:
        sources.append(read_blob(saved/"A-original.adcl"))
    for mini in sources:
        for group in (0, 2):
            compare(raw[4096:], vendor, mini, group)
    print("Injected inputs only. Arrival and hardware adoption were not tested.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--apple", action="store_true")
    src.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN_IM4P"))
    p.add_argument("--pair", type=Path, help="read only A-original.adcl")
    args = p.parse_args()
    public = apple() if args.apple else tuple(p.read_bytes() for p in args.files)
    audit(*public, args.pair)
