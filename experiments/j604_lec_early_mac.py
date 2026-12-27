"""Compare two early BLM implementations in Apple's 20B29 Mac DCP.

Synthetic descriptor and simulated register stream. No panel data, live I/O,
firmware changes or boot. Constants are offsets in the isolated image.
"""
import argparse
from hashlib import sha256
from pathlib import Path
from struct import pack_into, unpack_from

import unicorn as uc

from bcal_isolation import ALLOC, DATA, META, N, OBJ, OUTPUT, STREAM, get, put
from j604_linux_output_reload import assume
from j604_lus_replay import Sandbox, fixture
from pza_access import decode
from pza_external import blms, micro
from pza_generations import fetch
from pza_timing_override import check, verify


SOURCE = {
    "url": ("https://updates.cdn-apple.com/2020FallFCS/fullrestores/001-79706/"
            "93A4C43C-2B45-47AF-84EA-794F8886B85C/UniversalMac_11.0.1_20B29_Restore.ipsw"),
    "member": "Firmware/dcp/ipad13dcp.im4p",
    "range_start": 13519734460, "length": 3353528,
    "im4p_size": 7692313, "crc32": "0xc079ad97",
    "sha256": "320886bf09cfc1b49a6fa6af63bbd7b53b1813c90d24b9994fe049da86028d23",
}
BASE = 0x290000
# Receiver, object geometry, first per-zone sample, update, capability query.
EARLY = (0x115D48, 0x23BB4, 0x2F4, 0x113EE4, 0x113F00)
LATER = (0x11A238, 0x23E88, 0x5C8, 0x117A48, 0x117A78)


def original(raw):
    check(sha256(raw).hexdigest() == SOURCE["sha256"], "need decoded Mac 20B29 DCP")
    check(unpack_from("<QQI", raw, 0x88) == (0, 0x170FC4, 8192), "code section")
    return raw[8192:]


def writers(raw, d):
    ctrl = BASE+16
    found = [(p, op) for p, op, a, _ in decode(d, "arm", 0, 0, 0x170FC4,
                                               region=(ctrl, ctrl+4))
             if a == ctrl and op in ("ldr", "str")]
    check(found == [(0x113F60, "str"), (0x115CD0, "ldr"), (0x115CE0, "str"),
                    (0x117C98, "str")], "control stream references")
    verify(d, {
        0x113F00: "bl #0x113720", 0x113F54: "mov w10, #0x1000",
        0x113F58: "movk w10, #1, lsl #16", 0x114030: "tbz w8, #1, #0x114068",
        0x11403C: "bl #0x11522c", 0x115250: "ldrb w8, [x0, #0x188]",
        0x115254: "cbz w8, #0x115d18", 0x115CD4: "orr w2, w8, #0x3c",
        0x116178: "strb w9, [x19, #0x188]", 0x11A614: "strb w9, [x19, #0x188]",
        0x117A78: "bl #0x113720", 0x117C5C: "ldrb w8, [x27, #0x188]",
        0x117C64: "lsl w9, w8, #3", 0x117C68: "orr w9, w9, w8, lsl #2",
        0x117C6C: "orr w9, w9, w8, lsl #4", 0x117C70: "orr w8, w9, w8, lsl #5",
        0x117C78: "bfi w8, w10, #0x14, #8", 0x117D64: "tbz w8, #1, #0x1187cc",
    })
    programs = list(blms(raw))
    check([a for a, _, _ in programs] == [0x1C754E, 0x1CD040], "early BLM programs")
    for a, x, b in programs:
        fields = micro(a, x, b, ctrl)["bit_at_store"]
        check(sorted(fields.values()) == [7, 10, 12, 12, 16], "embedded control bits")
    print("20B29: three main control stores. Both BLM programs: five direct stores each.")


def descriptor(shape, samples, step=1):
    # Native request layout, constructed entirely from synthetic values.
    a, b, c = shape
    check(1 <= a <= 6 and 1 <= b <= 5 and 1 <= c <= 5, "positive axis sizes")
    check(len(samples) == 2*N*(a+b*c) and len(samples) <= 32768, "sample geometry")
    header = bytearray(288)
    pack_into("<I", header, 0, 1)
    # The two older implementations convert luminance codes differently.
    # Both accept the same positive synthetic values below.
    pack_into("<H2xII2H29H", header, 8, 20646, 65536, 32768, 20646, 1, *range(1, 30))
    for size, off in zip(shape, (0xE2, 0xF0, 0xFC), strict=True):
        pack_into(f"<Bx{size}H", header, off, size, *(step*i for i in range(1, size+1)))
    pack_into("<IQI", header, 0x10C, 32768, ALLOC, N)
    return bytes(header)


def receiver(d, path, shape, samples, step=1):
    entry, geom, start, _, query = path
    r = Sandbox(d)
    m = r.m
    put(m, OBJ+geom, "II", 36, 56)
    put(m, OBJ+geom+16, "I", 2800)
    put(m, OBJ+0x50, "Q", META)
    put(m, META+0x28, "I", 0x7A4000)
    put(m, STREAM, "Q", OUTPUT)
    for off, n in ((BASE, 0x50000), (0x7A4000, 0x9000)):
        m.mem_map(OUTPUT+off, n, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m.mem_write(DATA, descriptor(shape, samples, step))
    m.mem_write(ALLOC, samples)
    assume(r, query, 1)  # BLM available, no external provider.
    check(r.call(entry, OBJ, DATA, 0, 0, ALLOC, 32768) == 0, "synthetic BCAL")
    check(get(m, OBJ+0x188, "B") == (1,) and get(m, OBJ+0x59, "B") == (2,)
          and get(m, OBJ+0x184, "I") == (N,) and m.mem_read(OBJ+start, len(samples)) == samples,
          "accepted and pending")
    trace = []

    def record(cpu, access, addr, width, value, ctx):
        check(width == 4, "store width")
        trace.append((addr-OUTPUT-BASE, value & 0xFFFFFFFF))

    m.hook_add(uc.UC_HOOK_MEM_WRITE, record, begin=OUTPUT, end=OUTPUT+0x7AC000-1)
    return r, trace


def verify_zones(trace, shape, samples, *, shift=0):
    a, b, c = shape
    stride = a+b*c
    for start, slots, left, count, width in (
            (0xCB40, 10, 0, b*c, 14), (0x4800, 3, b*c, a, 13)):
        actual = [(p, v) for p, v in trace if start <= p < start+4*N*slots]
        check(len(actual) == N*slots, "complete zone coverage")
        for i in range(N):
            points = unpack_from(f"<{count}H", samples, 2*(stride*i+left))
            value = sum((x & ((1 << width)-1)) << (j*16) for j, x in enumerate(points))
            for k in range(slots):
                j = i*slots + k
                check(actual[j] == (start+4*j, (value >> (k*32)) & 0xFFFFFFFF), "zone field")
    check([v for p, v in trace if p == 0x4D8+shift] == [a | b << 8 | c << 16], "axis sizes")


def sequence(d, path, samples):
    shape = (4, 1, 2)
    r, trace = receiver(d, path, shape, samples)
    first = path == EARLY
    updates = []
    for step in range(2):
        trace.clear()
        check(r.call(path[3], OBJ, STREAM, 0) == 1, "routine status")
        check(get(r.m, OBJ+0x59, "B") == (0,) and get(r.m, OBJ+0x188, "B") == (1,),
              "valid, no pending request")
        ctrls = [(i, v) for i, (p, v) in enumerate(trace) if p == 16]
        levels = [v for p, v in trace if p == 0x2D4]
        if first:
            check(ctrls == [(0, 0x11000)] + ([(29177, 0x1103C)] if step == 0 else []),
                  "late four-bit OR")
            check(levels == ([13860, 20646] if step == 0 else [13860]), "fallback")
        else:
            check(ctrls == [(0, 0x1103C)], "early four shifts")
            check(levels == ([20646] if step == 0 else []), "no fallback")
        if step == 0:
            verify_zones(trace, shape, samples)
        else:
            check(not any(0x4800 <= p < 0x4800+12*N or 0xCB40 <= p < 0xCB40+40*N for p, _ in trace),
                  "unexpected table update")
        updates.append(tuple(trace))
    return updates


def audit(raw):
    d = original(raw)
    writers(raw, d)
    left, right = (mini[255:-1] for mini in fixture())
    check(left != right and not any(right[i] for i in range(len(right)) if i % 12 >= 4),
          "synthetic offset control")
    for path in (EARLY, LATER):
        a, second = sequence(d, path, left)
        b, after = sequence(d, path, right)
        check(second == after, "history with no pending update")
        check(b == tuple((p, 0 if 0x4800 <= p < 0x4800+N*12 else v) for p, v in a),
              "only offset group differs")
        print(f"Routine {path[3]:#x}: {len(a)} then {len(second)} stores. "
              "No selective bit change when offset samples are zero.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--file", type=Path, help="decoded 20B29 DCP with header")
    args = p.parse_args()
    audit(fetch(SOURCE) if args.apple else args.file.read_bytes())
