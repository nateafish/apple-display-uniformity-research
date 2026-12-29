"""Exercise the passive A120 comparator with simulated replies. No device I/O."""
import argparse
import ctypes as c
from pathlib import Path
import struct
import subprocess
import tempfile

import j604_lus_compare_check as captures

dual = captures.dual
HERE = Path(__file__).resolve().parent
REQUEST = struct.Struct("<QII8QIQ")
REPLY = struct.Struct("<4096sI")

WRAPPER = r"""
#include "j604_lus_memory.h"
unsigned bytes_needed(void) { return sizeof(struct j604_lus_memory); }
int take(struct j604_lus_memory *p, unsigned pass, int ret,
         const unsigned char *q, unsigned n, const unsigned char *r, unsigned m)
{
    return j604_lus_accept(p, pass, ret, q, n, r, m);
}
int finish(struct j604_lus_memory *p, unsigned pass) { return j604_lus_finish(p, pass); }
int changed(const struct j604_lus_memory *p, unsigned g) { return j604_lus_differences(p, g); }
"""


def build(root):
    source = root/"wrapper.c"
    source.write_text(WRAPPER)
    output = root/"compare.so"
    cc = ["clang", "-std=c11", "-Wall", "-Wextra", "-Werror", "-pedantic",
          "-O2", "-I", str(HERE), str(source)]
    subprocess.run(cc+["-target", "aarch64-linux-gnu", "-ffreestanding", "-fsyntax-only"],
                   check=True)
    subprocess.run(cc+["-shared", "-fPIC", "-o", str(output)], check=True)
    lib = c.CDLL(str(output))
    lib.bytes_needed.argtypes = []
    lib.take.argtypes = [c.c_void_p, c.c_uint, c.c_int, c.c_char_p, c.c_uint, c.c_char_p, c.c_uint]
    lib.finish.argtypes = lib.changed.argtypes = [c.c_void_p, c.c_uint]
    assert lib.bytes_needed() == 10294
    return lib


def wire(snapshot):
    # Synthetic Linux envelope only. Original callback bytes include padding.
    result = []
    for item in snapshot["blocks"]:
        data = bytes.fromhex(item["data"])
        key = item["key"]
        assert len(data) == {54: 68, 55: 76}[item["block"]]
        args = key+[0]*(8-len(key))
        req = REQUEST.pack(0, item["block"], 0, *args, len(key), len(data))
        answer = REPLY.pack(data, item["status"])
        result.append((req, answer))
    assert len(result) == 262 and REQUEST.size == 92 and REPLY.size == 4100
    return result


def take(lib, state, n, record, ret=0):
    q, r = record
    return lib.take(state, n, ret, q, len(q), r, len(r))


def feed(lib, state, n, records):
    for record in records:
        if take(lib, state, n, record):
            return False
    return lib.finish(state, n) == 0


def flip(buf, offset):
    return buf[:offset]+bytes([buf[offset] ^ 1])+buf[offset+1:]


def verify(lib, left, right, adversarial):
    fresh = lambda: c.create_string_buffer(lib.bytes_needed())
    saved = fresh()
    assert lib.changed(saved, 0) < 0
    assert feed(lib, saved, 0, left)
    assert lib.changed(saved, 0) < 0
    headers = [right[0], right[131]]
    rows = right[1:131]+right[132:]
    assert len(rows) == 260
    for hdr in headers:
        assert hdr[0][8] == 55

    def counts(state):
        return tuple(lib.changed(state, g) for g in (0, 2))

    def clone():
        return c.create_string_buffer(saved.raw, lib.bytes_needed())

    after = clone()
    assert feed(lib, after, 1, headers[::-1]+rows[::-1])
    assert counts(after) == (0, 0)
    assert lib.changed(after, 1) < 0
    assert take(lib, after, 1, headers[0]) < 0 and counts(after) == (-1, -1)
    if not adversarial:
        return
    for i, (q, r) in enumerate(rows):
        state = clone()
        changed = rows[:i]+[(q, flip(r, 37))]+rows[i+1:]
        assert feed(lib, state, 1, headers+changed)
        assert counts(state) == ((1, 0) if i < 130 else (0, 1))
    state = clone()
    assert feed(lib, state, 1, headers+[(q, flip(r, 8)) for q, r in rows])
    assert counts(state) == (130, 130)
    state = clone()
    assert feed(lib, state, 1, [(q, flip(r, 74)) for q, r in headers]+
                [(q, flip(r, 38)) for q, r in rows])
    assert counts(state) == (0, 0)
    q, r = rows[0]
    h, body = headers[0]
    invalid = [(q[:-1], r), (q, r[:-1]), (q+b"x", r), (q, r+b"x"),
               (flip(q, 8), r), (flip(q, 80), r), (flip(q, 84), r), (flip(q, 91), r),
               (q, flip(r, 4096)), (q, flip(r, 4099)), (q, flip(r, 0)), (q, flip(r, 4))]
    for i in (23, 31, 39, 47):
        invalid.append((flip(q, i), r))
    for bad in invalid:
        state = clone()
        assert take(lib, state, 1, headers[0]) == 0
        assert take(lib, state, 1, bad) < 0
        assert take(lib, state, 1, rows[0]) < 0
        assert counts(state) == (-1, -1)
    for bad in [(h, flip(body, offset)) for offset in (0, 62, 66, 68, 70, 72)]:
        assert take(lib, clone(), 1, bad) < 0
    assert not feed(lib, clone(), 1, headers+rows[:-1])
    assert not feed(lib, clone(), 1, headers+rows[:-1]+[rows[0]])
    assert not feed(lib, clone(), 1, headers+headers)
    assert not feed(lib, clone(), 1, rows+headers)
    state = fresh()
    assert take(lib, state, 1, headers[0]) < 0
    state = fresh()
    assert take(lib, state, 0, headers[0], ret=-110) < 0
    assert take(lib, state, 0, headers[0]) < 0
    assert not feed(lib, clone(), 0, left)


def audit(primary, vendor, secondary):
    board, ref = dual.inputs(primary, vendor, secondary)
    mini = dual.balanced()
    a, b = (dual.isolated(primary[4096:], data) for data in (mini, dual.subset(mini, 15)))
    pairs = 0
    with tempfile.TemporaryDirectory() as tmp:
        lib = build(Path(tmp))
        for image, shift in ((primary[4096:], 0), (secondary[4096:], dual.sources.D)):
            for group in (0, 2):
                for sample in (a, b):
                    t = dual.new_display(image, shift, group, board, ref, a)
                    left = wire(captures.capture(t, 0x5a))
                    t.power_off()
                    t.set_block(sample)
                    t.static()
                    t.zone_bytes(sample[3])
                    t.prepare()
                    right = wire(captures.capture(t, 0xa5))
                    verify(lib, left, right, not pairs)
                    pairs += 1
    assert pairs == 8
    print("PASS. 8 x 524 original callback results in synthetic A120 envelopes.")
    print("10294 bytes of state. All 260 individual changes located to group, no row output.")
    print("Rejected duplicates, incomplete or late results, bad axes, lengths, statuses and phases.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    cli = argparse.ArgumentParser(description=__doc__)
    source = cli.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true", help="Pinned public inputs in RAM")
    source.add_argument("--files", type=Path, help="Use previously saved public inputs")
    audit(*dual.files(cli.parse_args().files))
