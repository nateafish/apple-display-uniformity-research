"""Three 2021 DCP images. Check direct controller accesses in private memory.

This describes early implementations, not the definition of any J604 bit.
No keys, device requests, live firmware, panel values or display mode changes.
"""
import argparse
import re
from collections import Counter
from itertools import product
from pathlib import Path

import j604_lec_dcp_family as maincpu
from bcal_isolation import DATA, OBJ, STACK, STREAM, X, get, put, run
from pza_external import TH, apple_member, blms, control_bit, decode, normalized, sha

IPAD = ("https://updates.cdn-apple.com/2021SpringFCS/fullrestores/071-17686/"
        "C410143E-34D8-4C3F-B380-262E63367283/iPad13,10,iPad13,11,iPad13,8,iPad13,9_14.5_18E199_Restore.ipsw")
MAC = ("https://updates.cdn-apple.com/2021FCSFall/fullrestores/002-23780/"
       "D3417F21-41BD-4DDF-9135-FA5A129AF6AF/UniversalMac_12.0.1_21A559_Restore.ipsw")
CTRL = 0x290010
ENTRIES = (
    (IPAD, "Firmware/dcp/ipad13dcp.im4p", 5323787501, 3388960, 7798809, "0x8fd955cf",
     "16c246f328e1a783d912ab78b5164b06467a5af710a99f5bda2a8a28f4def08d",
     "00b706f6f71b060567dcb95fc823ebaa895bc1a26f572d750da7a232a1f31069"),
    (MAC, "Firmware/dcp/t600xdcp.im4p", 14003503170, 3211370, 9449497, "0x76d6c754",
     "38fcc99604b51b870eef73a84a3ee7aed5441f203bc5510c8d5485935becb3d0",
     "99f3e1a6354a0ee22bda30638cf1e736bbcba75a9b55a933a3724473fcbdaeb5"),
    (MAC, "Firmware/dcp/ipad13dcp.im4p", 14000065358, 3437736, 9449497, "0xa2fe619c",
     "0f04d7675ee1fb3608c57e748ce3d889f287961b7c0943b7ec63d4e82f85af86",
     "af46b06c2ced0e2ec7d22269d68f9be08028926f691a0fe3c4dd9ce6b7774d96"),
)
# End of the receiver, control calculation start and stop, final store and register.
SITES = (
    (0x127b10, 0x1242a8, 0x124328, 0x124768, 21),
    (0x15d6c4, 0x15976c, 0x159810, 0x159a08, 21),
    (0x12ff88, 0x12bedc, 0x12bf7c, 0x12c1c0, 24),
)


def source(row, root):
    url, member, start, size, unpacked, crc, before, after = row
    name = ("18E199" if url == IPAD else "21A559")+"/"+Path(member).name
    if root:
        data = (root/name).read_bytes()
    else:
        data = apple_member(dict(url=url, compression=8, range_start=start, length=size,
                                 size=unpacked, crc32=crc, raw_sha256=before))
    assert sha(data) == before
    image = normalized(data)
    assert sha(image) == after
    return name, image


def config(i, raw, last, observer):
    receive, start, stop, store, reg = SITES[i]
    assert last[0] == store and last[3].startswith(f"x{reg}, ")
    q, kind, moves = maincpu.observer(raw, store, reg)
    assert observer == (q, kind, "arg1")
    flag = 0x1c8 if i else 0x1c0
    m, check = maincpu.machine(raw, CTRL)
    # Receiver epilogue only. Copy the count and track the flag it sets.
    put(m, DATA+0x118, "I", 2016)
    run(m, receive-28, receive+4, x19=OBJ, x20=DATA)
    assert get(m, OBJ+flag-4, "IB") == (2016, 1)
    assert get(m, OBJ+0x69, "B") == (2,)
    # Confirm the single source, including instruction order. No reloads
    # between the first use and the fourth shift.
    head = maincpu.instructions(raw, start, stop)
    load = ("ldrb", f"w8, [x{0 if i else 20}, #{flag:#x}]")
    begin = next(pc for pc, op, x in head if (op, x) == load)
    terms = [(pc, int(x.rsplit("#", 1)[1], 0)) for pc, op, x in head
             if (op == "orr" and ", w8, lsl #" in x) or (op == "lsl" and ", w8, #" in x)]
    assert [n for _, n in terms] == [3, 2, 4, 5]
    assert not any(x.startswith(("x8,", "w8,")) and op not in ("str", "cmp", "tst")
                   for pc, op, x in head if begin < pc < terms[-1][0])
    middle = maincpu.instructions(raw, stop, store-36)
    uses = [(pc, op, x) for pc, op, x in middle if re.search(rf"\b[wx]{reg}\b", x)]
    if reg == 24:
        assert uses[0][1:] == ("str", "w24, [sp, #0xc]")
        assert uses[-1][1:] == ("ldr", "w24, [sp, #0xc]")
        assert sum("[sp, #0xc]" in x for _, _, x in middle) == 2
    else:
        assert not uses
    total = 0
    for valid, eligible, slope, lac, available in product((0, 1), repeat=5):
        if not i and not available:  # No separate availability input in this slice.
            continue
        put(m, OBJ+flag, "B", valid)
        put(m, OBJ+(0x386 if i else 0x37e), "B", eligible)
        put(m, OBJ+0x98, "B", (slope << 5) | (lac << 4))
        # In 18E199 two options are returned by separate calls. The later
        # pair instead receives these option bits from the object.
        run(m, start, stop, x0=OBJ if i else slope, x1=STREAM, x19=STREAM,
            x20=OBJ, x28=CTRL, sp=STACK)
        expected = 0x11000 | (valid*0x3c) | ((eligible & slope) << 20)
        assert m.reg_read(X+reg) == expected
        if reg == 24:
            run(m, uses[0][0], uses[0][0]+4)
            m.reg_write(X+reg, 0)
            run(m, uses[-1][0], uses[-1][0]+4)
            assert m.reg_read(X+reg) == expected
        run(m, store-(32 if i else 36), store+4, x0=available if i else lac,
            x19=STREAM, x20=OBJ, x28=CTRL)
        expected |= (lac & (available if i else 1)) << 6
        check(expected)
        assert m.reg_read(X+1) == CTRL
        for pc in moves:
            run(m, pc, pc+4)
        assert m.reg_read(X+2) == expected
        total += 1
    return total


def embedded(raw):
    programs = list(blms(raw))
    assert len(programs) == 2
    for number, (_, start, b) in enumerate(programs):
        ops = list(TH.disasm_lite(b[start:], start))
        by_pc = {pc: j for j, (pc, *_) in enumerate(ops)}
        pending = None
        stores, taps = [], []
        for pc, op, addr, _ in decode(b, "thumb", 0, start, len(b), region=(CTRL, CTRL+4)):
            assert addr == CTRL
            if op == "str":
                assert pending is not None
                stores.append(control_bit(ops, by_pc[pc]))
                pending = None
                continue
            assert op == "ldr"
            if pending is not None:
                j = by_pc[pending]
                reg = ops[j][3].split(",")[0]
                _, _, action, args = ops[j+1]
                if action == "ubfx":
                    assert args == f"{reg}, {reg}, #0x14, #1"
                    taps.append(20)
                else:
                    assert action == "lsls" and args.startswith(f"{reg}, {reg}, #")
                    assert ops[j+2][2] in ("bmi", "bpl")
                    taps.append(31-int(args.rsplit("#", 1)[1], 0))
            pending = pc
        assert pending is None and sorted(stores) == [7, 10, 12, 12, 12, 16]
        assert taps == ([20, 20, 6] if number else [])


def audit(i, raw):
    assert sha(raw) == ENTRIES[i][-1]
    name = ENTRIES[i][1].split("/")[-1]
    _, _, _, sites, calls = maincpu.scan(name, CTRL, raw)
    first = maincpu.verify(raw, CTRL, sites[:-1], calls[:-1])
    assert first == (Counter(default=1, tail=2, all=1, lac=1, trials=328) if i
                     else Counter(default=1, tail=1, all=1, trials=72))
    count = config(i, raw, sites[-1], calls[-1])
    assert count == (32 if i else 16)
    embedded(raw)
    print("21A559" if i else "18E199", name, first["trials"]+count,
          "DCP control tests and two BLM programs. Four joint shifts; no separate update.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--files", type=Path, help="directory with 18E199/ and 21A559/ original files")
    group.add_argument("--apple", action="store_true", help="three Apple release members in memory")
    args = parser.parse_args()
    for index, entry in enumerate(ENTRIES):
        audit(index, source(entry, args.files)[1])
