"""Check the LCD control processor separately from BLM. Private synthetic RAM only."""

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path
from struct import pack, unpack_from

from j604_lec_m3_control import REFERENCE, STAGED, apple, check, dcp_file
from j604_lec_reader_family import CODE, TH, decode, inputs, register, uc

RAM = 0x10000000
CTX, SRC, DST, STACK = (RAM + i * 4096 for i in (1, 2, 3, 10))
ENTRY = {0x2C5: 0x280, 0x305: 0x2C0, 0x100401: 0x3E0}


def extract(name, ctrl, raw):
    marker = b"ctrlm3_pcc2d.c\0"
    assert raw.count(marker) == 1
    stop = raw.index(marker)
    (a, vector), = [
        (i, v) for i in range(stop-0xE000, stop-0x3000)
        if raw[i] == 0 and raw[i+3] == 16
        and unpack_from("<I", raw, i)[0] in (0x1000C000, 0x10009800)
        and (v := unpack_from("<I", raw, i+4)[0]) in ENTRY
    ]
    return name, ctrl, ENTRY[vector], raw[a:stop]


def offset(args):
    return int(args.split("#")[1].split("]")[0], 0)


def layout(ctrl, x, b):
    refs = list(decode(b, "thumb", 0, x, len(b), region=(ctrl, ctrl+4)))
    (pc, op, addr, access), = refs
    assert (op, addr, access) == ("ldr", ctrl, "r0, [r0]")
    ins = [(p, o.removesuffix(".w"), a) for p, _, o, a in TH.disasm_lite(b[x:], x)]
    idx = next(i for i, row in enumerate(ins) if row[0] == pc)
    literal = ins[idx-1][1] == "ldr" and "[pc," in ins[idx-1][2]
    if literal:
        start = ins[idx-1][0]
        pool = ((start+4) & ~3) + offset(ins[idx-1][2])
        assert unpack_from("<I", b, pool)[0] == 0x40000000 + ctrl
    else:
        assert ins[idx-2][1] in ("movs", "movw") and ins[idx-1][1] == "movt"
        start = ins[idx-2][0]

    i = idx+1
    if ins[i][1] == "ldr" and "[sp," in ins[i][2]:
        i += 1
    assert ins[i][1:] == ("ubfx", "r1, r0, #0x14, #1")
    assert ins[i+1][1:] == ("tst", "r0, #0x100000")
    assert ins[i+2][1] == "strb"
    dest = ins[i+2][2]
    obj = dest.split("[")[1].split(",")[0]
    call = next(j for j in range(i+3, i+10) if ins[j][1] == "bl")
    assert ins[call-1][1:] == ("ldrb", "r0, [r0]")
    assert ins[call-2][1] == "ldr"
    src = offset(ins[call-2][2])
    j = next(t for t in range(call+1, call+5) if ins[t][1] == "strb")
    assert offset(ins[j-1][2]) == src + 4
    if literal:
        assert ins[i+3][1] == "beq" and ins[j+1][1] == "b"
        assert ins[i+3][2] == ins[j+1][2]
        stop = offset(ins[j+1][2])
    else:
        assert ins[i+4][1:] == ("popeq", "{r4, r6, r7, pc}")
        assert ins[j+1][1:] == ("pop", "{r4, r6, r7, pc}")
        stop = 0xF000
    helper = offset(ins[call][2])
    mode, = [offset(a) for _, _, o, a in TH.disasm_lite(b[helper:helper+16], helper)
             if o.startswith("ldr") and "r1, [r1, #" in a]
    return start, stop, obj, offset(dest), src, offset(ins[j][2]), mode, literal


def replay(name, ctrl, x, b):
    start, stop, obj, flag, src, dest, mode, literal = layout(ctrl, x, b)
    address = 0x40000000 + ctrl
    cpu = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    cpu.mem_map(CODE, 0x10000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    cpu.mem_write(CODE, b)
    cpu.mem_map(RAM, 0xC000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    cpu.mem_map(address & ~4095, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    events = []

    def access(m, k, a, n, v, _):
        if a == address or k == uc.UC_MEM_WRITE:
            events.append((k, a, n, v if k == uc.UC_MEM_WRITE else None))

    cpu.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, access)

    def put(a, v):
        cpu.mem_write(a, pack("<I", v))

    cpu.reg_write(register("sp"), STACK)
    cpu.reg_write(register(obj), CTX)
    put(STACK+12, CODE+0xF001)
    put(STACK+0x58, CTX)
    put(CTX+src, SRC)
    put(CTX+src+4, DST)
    state = cpu.context_save()
    count = 0
    for m, idx, bit, bg, nibble in product((0, 1, 2, 255), (0, 1, 2, 3, 255),
                                          range(2), (0, 0xFFFFFFFF), range(16)):
        cpu.context_restore(state)
        put(RAM+mode, m)
        put(SRC, idx)
        cpu.mem_write(CTX+flag, b"\xAA")
        cpu.mem_write(DST+dest, b"\xA5")
        put(address, (bg & ~0x10003C) | (bit << 20) | (nibble << 2))
        events.clear()
        cpu.emu_start((CODE+start) | 1, CODE+stop, count=100)
        assert cpu.reg_read(reg.UC_ARM_REG_PC) == CODE+stop
        expected = [(uc.UC_MEM_READ, address, 4, None), (uc.UC_MEM_WRITE, CTX+flag, 1, bit)]
        out = {1: 4, 2: 8}.get(idx, idx) if m & 0xFD == 0 else idx
        if bit:
            expected.append((uc.UC_MEM_WRITE, DST+dest, 1, out))
        assert events == expected, (name, m, idx, events)
        assert cpu.mem_read(DST+dest, 1)[0] == (out if bit else 0xA5)
        count += 1
    print(name, "literal" if literal else "split", hex(start), count)
    return literal, count


def j604(raw, staged=False):
    check(sha256(raw).hexdigest() == (STAGED if staged else REFERENCE), "pinned J604 DCP")
    return extract("26D5036l" if staged else "26B123", 0x6B4010, raw)


def audit(items, full):
    totals = Counter(replay(*item) for item in items)
    assert totals == (Counter({(True, 1280): 6, (False, 1280): 15}) if full
                      else Counter({(True, 1280): 1}))
    print(len(items), "LCD inputs. Bit 20 gates the index store. Bits 2..5 have no effect here.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--apple", action="store_true", help="20 public Apple DCP inputs plus 26B123")
    group.add_argument("--files", type=Path, help="same 20 named inputs as BLM plus 26B123.dcp")
    group.add_argument("--staged", action="store_true", help="26D5036l only")
    group.add_argument("--file", type=Path, help="decompressed 26D5036l only")
    args = parser.parse_args()
    check(__debug__, "run with assertions enabled")
    if args.staged or args.file:
        raw = args.file.read_bytes() if args.file else dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
        audit([j604(raw, True)], False)
    else:
        family = inputs(args.files, extract)
        raw = (args.files / "26B123.dcp").read_bytes() if args.files else apple()[0]
        audit(family + [j604(raw)], True)
