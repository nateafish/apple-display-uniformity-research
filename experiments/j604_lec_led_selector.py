"""Compare the four-bit LED auxiliary selector with the J604 LEC word.

Replay constant assembly, the registration arguments, isolated callbacks and
LED routing against synthetic variables. No display access or property calls.
"""

import argparse
from hashlib import sha256
from itertools import product
from pathlib import Path

import unicorn as uc

from bcal_isolation import META, OBJ, OUTPUT, STREAM, X, get, put, run
from j604_lec_control_matrix import REFERENCE, STAGED, VERSIONS, apple, check, dcp_file
from j604_lus_replay import Sandbox
from pza_led_gain import channels
from pza_led_route import LED
from pza_timing_override import code

SLOT = LED + 0xB574
COPY = 0x479900
M3_DIGEST = "a73b5d3315213b5b0ace3f36398358946461774df4e0cd91b2560a0b4bd0dd5b"


def arguments(m, d, shift, mode):
    # Inspect inputs only, stop before the two external registration calls.
    a = 0x2DF13C + shift
    base = 173 if shift else 172
    text = code(d, a-0x54, a+0x44)
    assert text[a-0x40] == ("ldr", "w20, [sp, #4]")
    for pc, target in ((a-12, 0x2DF21C+shift), (a+32, 0x2DF198+shift)):
        assert text[pc] == ("adrp", f"x16, #{hex(target & ~4095)}")
        assert text[pc+4] == ("add", f"x16, x16, #{hex(target & 4095)}")
    args = []
    for pc, end, n in ((a, a+0x1C, base), (a+0x2C, a+0x40, base+1)):
        run(m, pc, end, x19=OBJ, x20=mode)
        assert m.reg_read(X+1) == n and m.reg_read(X+4) == OBJ
        args.append(m.reg_read(X+2))
    assert args == [int(bool(mode)), mode]
    return args


def callback(m, pc, value, active):
    put(m, META+0x40, "I", value)
    put(m, OBJ+0x47, "B", active)
    # After stack setup, stop at the first diagnostic call or after the store.
    run(m, pc+0x10, pc+(0x38 if active else 0x58), x0=OBJ, x1=META)


def audit(raw):
    digest = sha256(raw).hexdigest()
    check(__debug__ and digest in (REFERENCE, STAGED), "pinned DCP and assertions required")
    name, shift = VERSIONS[digest]
    d = raw[4096:]
    key = 0x83F779 if shift else 0x83A8B6
    assert d[key:].startswith(b"iomfb_pcc2d_led_mode\0")
    start = 0x2DF0E8 + shift
    text = code(d, start, start+20)
    assert text[start] == ("adrp", f"x0, #{hex(key & ~4095)}")
    assert text[start+4] == ("add", f"x0, x0, #{hex(key & 4095)}")
    assert text[start+8] == ("add", "x1, sp, #4")
    assert text[start+12] == ("mov", "w2, #4")
    assert text[start+16][0] == "bl"
    m = Sandbox(d).m
    ctrl = 0x6B4010
    for a in (SLOT, COPY):
        m.mem_map(OUTPUT+(a & ~4095), 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    put(m, STREAM, "QIIQ", OUTPUT, 0, 0, 0)
    put(m, OBJ+0x40, "I", LED)
    # Reuse the exact M3 channel fixture with the same verified compact image.
    pos = 0x3E8C6C if shift else 0x3E43FC
    image = d[pos:pos+0x82E6]
    assert sha256(image).hexdigest() == M3_DIGEST
    fixture = bytes(0x3E8C6C) + image
    trace = []
    m.hook_add(uc.UC_HOOK_MEM_WRITE, lambda _, k, a, n, v, data: trace.append((a-OUTPUT, n, v)),
               begin=OUTPUT, end=OUTPUT+ctrl+3)
    runs = 0
    for mode in (*range(16), 16, 32, 0x100, 0xFFFFFFFF):
        default, pick = arguments(m, d, shift, mode)
        # Feed defaults explicitly and also test the opposite bypass state.
        # This does not assume that the property service applies defaults.
        for bypass, active in product((default, 1-default), range(2)):
            put(m, OBJ+0x48, "II", 0xAA, 0xAA)
            callback(m, 0x2DF21C+shift, bypass, active)
            callback(m, 0x2DF198+shift, pick, active)
            observed = get(m, OBJ+0x48, "II")
            if active:
                assert observed == (0xAA, 0xAA)
                continue
            assert observed == (bypass, mode)
            trace.clear()
            put(m, OUTPUT+COPY, "I", 13)
            run(m, 0x2E1E20+shift, 0x2E1E5C+shift, x20=OBJ, x21=STREAM, x22=0, x23=0)
            run(m, 0x2E24B0+shift, 0x2E2560+shift, x19=OBJ, x20=STREAM)
            word = get(m, OUTPUT+SLOT, "I")[0]
            low = mode & 15
            assert word == 0x4000 | (bypass << 12) | low
            assert trace == [(SLOT, 4, word)] + ([(COPY, 4, 9)] if bypass else []) + [
                (COPY+32, 4, 19 if bypass else 15)]
            assert get(m, OUTPUT+COPY, "I")[0] == (9 if bypass else 13)
            if bypass:
                assert channels(fixture, low, True)[3:5] == [0x50790C]*2
            else:
                effective, rows = channels(fixture, low)
                assert effective == (low or 3)
                assert [r[1] for r in rows] == [0x504C34, 100, 0x504D4C, 105, 105, 102]
                selected = [j for j, r in enumerate(rows) if r[3] == 0x50A4CC]
                assert selected == ([[3], [0], [2], [3], [4], [5]][low] if low < 6 else [])
            runs += 1
    assert runs == 40
    print(name, "20 registration pairs, 80 callback pairs, 40 synthetic routing cases.")
    print("LED output selection and bypass differ. No LEC bit 2..5 assignment in these slices.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--apple", action="store_true", help="public Apple archive in memory")
    group.add_argument("--staged", action="store_true", help="staged J604 26D5036l")
    group.add_argument("--file", type=Path, help="pinned decompressed J604 DCP")
    args = parser.parse_args()
    if args.staged:
        audit(dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4"))
    else:
        audit(apple()[0] if args.apple else args.file.read_bytes())
