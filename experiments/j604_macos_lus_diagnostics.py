"""J604 26D5036l. Static readers and ambiguous results. No live I/O.

Disassemble installed programs as files. Never start either program, load an
external method, request sampling or read a calibration record. Use synthetic
headers, a single synthetic LUS row and a synthetic LTS report in guest RAM.
"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
import struct

from bcal_isolation import DATA, OBJ, get, put, run
from bcal_loader_sources_static import LOADER, SHA
from j604_calibration_blocks import functions
from j604_lus_readers import registrations
from j604_preset_restore import info
import j604_macos_lus_replay as read

DIAG = Path("/usr/bin/IOMFBDiagnose")
DIGEST = "238fdc5596d4dc19d9dfb0387b37df5e35314cf263796cba3bcc118c2fbe0ee4"
ORD, ATT = ("_IOMobileFramebuffer"+s for s in ("GetBlock", "GetBufBlock"))
NOT_READY, INVALID = 0xe00002d8, 0xe00002c2


def static_calls(path, digest):
    assert sha256(path.read_bytes()).hexdigest() == digest
    listing = info("-disassemble", str(path))
    instructions = {int(s.split()[0], 16): " ".join(s.split()[1:])
                    for s in listing.splitlines() if re.match(r"^0x[0-9A-F]+ +\S", s)}
    found = {name: Counter() for name in (ORD, ATT)}
    for pc, op in instructions.items():
        if op not in ("bl "+ORD, "bl "+ATT):
            continue
        for j in range(1, 13):
            prev = instructions[pc-4*j]
            match = re.fullmatch(r"mov w1, #(0x[0-9a-f]+|\d+)", prev)
            if match:
                found[op[3:]][int(match[1], 0)] += 1
                break
            assert not re.match(r"(?:b|tb|cb|ret)", prev)
            assert not re.match(r"\w+ [xw]1,|ldp \w+, [xw]1,", prev)
        else:
            raise AssertionError("no immediate block number in local instruction sequence")
    if path == DIAG:
        assert instructions[0x100009df8] == "mov w1, #0x47"
        assert instructions[0x100009dfc] == "mov w3, #0x18"
        assert instructions[0x100009e08] == "bl "+ATT
    return found


def tools(d):
    calls = static_calls(DIAG, DIGEST)
    assert [(sum(c.values()), len(c)) for c in calls.values()] == [(43, 38), (11, 9)]
    blm = registrations(d, read.dual.sources.D)
    assert {i: v[0] for i, v in blm.items() if v[1]} == {
        44: 16, 54: 68, 55: 76, 61: 92, 63: 214, 57: 2216}
    assert set(calls[ORD]).isdisjoint(blm)
    assert set(calls[ATT]).intersection(blm) == {58, 71}
    assert not any(static_calls(LOADER, SHA).values())
    # The calibration toolbox can call the ordinary object slot directly.
    f, _ = functions()
    ops = f['_IOMobileFramebufferCalibrationToolboxCommand']
    numbers = []
    for i, op in enumerate(ops):
        if op == 'ldr x8, [x20, #0xf60]':
            end = ops.index('blraaz x8', i+1)
            assert end-i <= 12
            arg, = [s for s in ops[i+1:end] if s.startswith('mov w1, #')]
            numbers.append(int(arg.split('#')[-1], 0))
    assert numbers == [72, 126, 146, 100, 97, 153, 145, 100]
    print("PASS. 54 direct diagnostic reads, neither 54 nor 55. Toolbox 8 direct-slot reads.")


def reset(v, k):
    syms, _ = read.route.host.inspect(k)
    assert "is_dcp_reset_in_progress" in syms[0xae77e88]
    assert "dcp_reset_recovery_complete" in syms[0xae6d594]
    read.route.host.verify(k, {
        0xae77e8c: "mov w8, #0x7e88", 0xae77e90: "add x8, x0, x8",
        0xae77e94: "ldrb w8, [x8]", 0xae77e98: "and w0, w8, #1",
        0xae6d5c0: "mov w8, #0x7e88", 0xae6d5c4: "add x8, x19, x8",
        0xae6d5c8: "strb wzr, [x8]", 0xae66704: "mov w8, #0x7e88",
        0xae66708: "add x8, x19, x8", 0xae6670c: "ldrb w8, [x8]",
    })
    h = read.Host(v, k)
    for number, (n, width) in read.LIMIT.items():
        for flag in (0, 1, 2, 3):
            h.put(read.DISPLAY+0x7e88, flag, 'B')
            end = 0xae6684c if flag & 1 else 0xae667cc
            h.run(0xae66640, end, sp=read.KSTACK, x0=read.DISPLAY, x1=read.TASK, x2=number,
                  x3=0, x4=read.CALL, x5=n, x6=read.OUTPUT, x7=width)
            if flag & 1:
                assert h.x(0) == NOT_READY
    print("PASS. During reset the host returns 0xe00002d8 for either block before A492.")

def statuses(v, k, d):
    host = read.Host(v, k)
    good = 0, 0, 0
    missing = 0x80000007, 8, NOT_READY
    unknown = 0x80000001, 4, INVALID
    config = struct.pack('<I10I10H2B4H2x', 1, *range(1, 11), *range(1, 11), 1, 2, 10, 9, 2, 4)
    row = struct.pack('<II30s30x', 1, 10, bytes(range(30)))
    for active in (0, 1):
        t = read.dual.Display(d, read.dual.sources.D, 0)

        def get_key(key, expected):
            number = 55 if len(key) == 1 else 54
            put(t.m, read.dual.ACTIVE, 'B', active)
            response, internal = read.respond(t, host.begin(number, key, 0x5a), bool(active))
            status, body = host.finish(response)
            assert (internal, int.from_bytes(response[-4:], 'little'), status) == expected
            assert (body is None) == bool(status)
            put(t.m, read.dual.ACTIVE, 'B', 0)
            return body

        # Not configured, configured with no rows, one row, reset by a new 55.
        empty = get_key((0,), good)
        assert struct.unpack_from('<I', empty) == (1,)
        assert struct.unpack_from('<4H', empty, 66) == (0, 0, 0, 0)
        get_key((1, 1, 1, 0), unknown)
        t.set_block((55, (0,), config, b''))
        assert get_key((0,), good)[:74] == config[:74]
        get_key((1, 1, 1, 0), missing)
        t.set_block((54, (0, 0, 0, 0), row, b''))
        assert get_key((1, 1, 1, 0), good)[:38] == row[:38]
        get_key((1, 2, 1, 0), missing)
        get_key((1, 20, 1, 0), unknown)
        assert get_key((1, 1, 1, 0), good)[:38] == row[:38]
        t.set_block((55, (0,), config, b''))
        assert get_key((0,), good)[:74] == config[:74]
        get_key((1, 1, 1, 0), missing)
    print("PASS. Empty group returns a version-1 header. Missing row and unknown key differ.")


def report(d):
    blm = registrations(d, read.dual.sources.D)
    assert blm[71][3]+read.dual.sources.D == 0x2d2a78
    assert blm[64][3]+read.dual.sources.D == 0x2d2bc8
    read.route.gate.verify(d, {0x2d2b1c: 'mov w9, #0x36', 0x2d2cbc: 'mov w10, #0x16ac'})
    t = read.dual.Display(d, read.dual.sources.D, 0)
    m = t.m
    stamp = 0x1122334455
    words = tuple(range(1, 55))
    put(m, OBJ+0x2c3ec, '54I', *words)
    put(m, OBJ+0x2c4c8, 'Q', stamp)
    put(m, DATA+512, 'I', 1)
    m.mem_write(DATA, bytes([0x5a])*256)
    run(m, 0x2d2b04, 0x2d2b8c, x20=DATA, x21=OBJ, x22=DATA+512)
    assert get(m, DATA, 'IQ54I') == (54, stamp, *words)
    assert m.mem_read(DATA+228, 28) == bytes([0x5a])*28
    print("PASS. Block 71 copies 54 four-byte values plus count and timestamp, 228 bytes.")


if __name__ == '__main__':
    if not __debug__:
        raise ValueError("enable assertions")
    v, k, d = read.route.Images(), read.route.host.boot_image(), read.route.gate.image()
    read.route.check(v, k, d)
    tools(d)
    reset(v, k)
    statuses(v, k, d)
    report(d)
