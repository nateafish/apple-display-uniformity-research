"""J604 offline. Verify two BLM registration routines and the 140-byte field in block 57.

Use only synthetic block 57 and BCAL in emulated RAM. No OS requests, hardware,
active capture, live panel data, persistence, or changes to a firmware file.
"""
import argparse
from pathlib import Path
from struct import pack

import j604_dual_reload as dual
from bcal_isolation import DATA, N, OBJ, get, put, uc
from j604_linux_output_reload import SHIFT, STATS
from pza_timing_override import code

# Payload / descriptor bytes, ordinary reader, setter, attached reader.
# Code locations relative to the 26B123 body. Both images are checked below.
TABLE = {
    44: (16, 0x2c2318, 0x2c22c8, 0),
    45: (20, 0, 0x2c1c34, 0),
    47: (288, 0, 0x2d37bc, 0),
    48: (372, 0, 0x2d11e8, 0),
    49: (24, 0, 0, 0x2d1a94),
    54: (68, 0x2d2f8c, 0x2d2d3c, 0),
    55: (76, 0x2d2640, 0x2d23d0, 0),
    57: (2216, 0x2cd09c, 0x2ccfe0, 0),
    58: (24, 0, 0, 0x2d08e8),
    59: (20, 0, 0x2cfd90, 0x2d0014),
    60: (20, 0, 0x2cf980, 0x2cfb20),
    61: (92, 0x2cf8d4, 0x2cf6fc, 0),
    63: (214, 0x2cefc4, 0, 0),
    64: (20, 0, 0, 0x2ce738),
    70: (124, 0, 0x2cde88, 0),
    71: (24, 0, 0, 0x2ce5e8),
    96: (884, 0, 0x2cd7bc, 0),
}


def registrations(image, shift):
    allocate, register, ctor = ((0x2ae54, 0x1dc618, 0x2119ac) if shift else
                                (0x2ad74, 0x1db3e0, 0x210090))
    assert code(image, 0x2cb4f4+shift, 0x2cb4f8+shift)[0x2cb4f4+shift] == (
        "bl", f"#{0x2c13ec+shift:#x}")
    common = code(image, ctor, ctor+0xa8)
    # Arguments x2 and x3 are the attached read and set callbacks, respectively.
    for off, insn in (
            (0x34, ("mov", "w8, #0x14")), (0x3c, ("mov", "x20, x3")),
            (0x4c, ("str", "w1, [x0, #0x1c]")), (0x54, ("str", "w8, [x0, #0x38]")),
            (0x58, ("mov", "x22, x2")), (0x88, ("stp", "xzr, x20, [x21, #0x40]")),
            (0x9c, ("stp", "x22, xzr, [x21, #0x50]"))):
        assert common[ctor+off] == insn, (hex(off), common[ctor+off])
    result = {}
    for low, high, count in ((0x2c13ec, 0x2c15c4, 2), (0x2cb600, 0x2cbfe8, 15)):
        ops = code(image, low+shift, high+shift)
        alloc = [pc for pc, row in ops.items() if row == ("bl", f"#{allocate:#x}")]
        calls = [pc for pc, row in ops.items() if row == ("bl", f"#{register:#x}")]
        assert len(alloc) == len(calls) == count
        for start, end in zip(alloc, calls):
            assert start < end and ops[start-4] == ("mov", "w0, #0x68")
            args, slots = {"xzr": 0, "x19": -1}, {}
            number = size = None
            for pc in range(start+4, end, 4):
                op, fields = ops[pc]
                if op == "mov" and fields.startswith(("w8, #", "w1, #")):
                    args[fields[:2]] = int(fields.split("#")[1], 0)
                if (op, fields) == ("str", "w8, [x0, #0x1c]"):
                    number = args["w8"]
                if (op, fields) == ("str", "w8, [x0, #0x38]"):
                    size = args["w8"]
                if (op, fields) == ("paciza", "x16"):
                    assert ops[pc-8][0] == "adrp" and ops[pc-8][1].startswith("x16, #")
                    assert ops[pc-4][0] == "add" and ops[pc-4][1].startswith("x16, x16, #")
                    args["x16"] = sum(int(ops[pc-i][1].split("#")[1], 0)
                                      for i in (8, 4))-shift
                if op == "mov" and fields.startswith(("x2, ", "x3, ")):
                    reg, value = fields.split(", ")
                    args[reg] = args[value]
                if (op, fields) == ("bl", f"#{ctor:#x}"):
                    number, size = args["w1"], 20
                    slots = {64: 0, 72: args["x3"], 80: args["x2"], 88: 0}
                if op in ("str", "stp") and "[x21, #0x" in fields:
                    operands, offset = fields.split(", [x21, #")
                    offset = int(offset.rstrip("]"), 0)
                    if offset < 64:
                        continue
                    for i, reg in enumerate(operands.split(", ")):
                        dest = offset+8*i
                        assert dest not in slots
                        slots[dest] = args[reg]
            assert number not in result and slots[88] == 0
            result[number] = (size, slots[64], slots[72], slots[80])
    assert result == TABLE
    assert all(TABLE[k][1] == fn for k, fn in dual.GET.items())
    assert all(TABLE[k][2] == fn for k, fn in dual.SLOTS.items())
    return result


def other_ordinary(image, shift):
    # The remaining three ordinary readers. No serial number or board input.
    t = dual.Sandbox(image)
    m = t.m
    put(m, DATA, "I", 1)
    put(m, OBJ+0x74, "B", 1)
    put(m, OBJ+0x78, "II", 100, 200)
    assert t.call(TABLE[44][1]+shift, OBJ, DATA, 0, 0) == 0
    assert get(m, DATA, "4I") == (1, 1, 400000000//200, 400000000//100)
    # A separate subordinate software object supplies seven contiguous words
    # and other short fields in 61. Give it an isolated synthetic region.
    child = DATA+0x2000
    put(m, OBJ+0xa8, "Q", child)
    put(m, child+0x370, "7I", *range(1, 8))
    m.mem_write(DATA, bytes(92))
    assert t.call(TABLE[61][1]+shift, OBJ, DATA, 0, 0) == 0
    assert get(m, DATA+0x24, "7I") == tuple(range(1, 8))
    # 63 has space for 200 variable bytes. Resolve the helper reference in
    # the public executable, without calling the panel identification service.
    r = TABLE[63][1]+shift
    ops = code(image, r, r+0xb0)
    assert ops[r+0xa0] == ("add", "x2, x19, #0xd")
    assert ops[r+0xa4] == ("mov", "w3, #0xc8")
    assert ops[r+0x78][0] == "bl"
    helper = int(ops[r+0x78][1][1:], 0)
    q = code(image, helper, helper+0xbc)
    assert q[helper+0x20] == ("add", "x21, x0, #0x5f8")
    assert q[helper+0x84][0] == "adrp" and q[helper+0x88][0] == "add"
    label = sum(int(q[helper+k][1].split("#")[1], 0) for k in (0x84, 0x88))
    assert image[label:label+13] == b"FAKE_PANEL_ID"


def read57(t, expected):
    m = t.m
    size, reader, _, _ = TABLE[57]
    put(m, dual.ACTIVE, "B", 1)
    before = bytes(m.mem_read(OBJ, 0x30000))
    m.mem_write(DATA, bytes(size))
    seen, unwanted, hooks = set(), [], []

    def cache(cpu, op, addr, width, value, _):
        seen.update(range(addr, addr+width))

    def elsewhere(cpu, op, addr, width, value, _):
        unwanted.append((addr, width))

    try:
        hooks.append(m.hook_add(uc.UC_HOOK_MEM_READ, cache,
                                begin=OBJ+0x6f8, end=OBJ+0xf9a))
        for delta in (0, SHIFT):
            for addr, width in ((STATS, 140), (dual.GAIN, 40*N), (dual.OFFSET, 12*N)):
                hooks.append(m.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE,
                                        elsewhere, begin=addr+delta, end=addr+delta+width-1))
        m.ctl_flush_tb()
        status = t.call(reader+t.d, OBJ, DATA, 0, 0)
    finally:
        for hook in hooks:
            m.hook_del(hook)
        m.ctl_flush_tb()
    assert not unwanted and before == m.mem_read(OBJ, 0x30000)
    put(m, dual.ACTIVE, "B", 0)
    if expected is None:
        assert status != 0 and seen == {OBJ+0xf9a}
        return
    assert status == 0 and set(range(OBJ+0x704, OBJ+0x790)) <= seen
    returned = bytes(m.mem_read(DATA, size))
    assert returned == expected and returned[16:156] == m.mem_read(OBJ+0x704, 140)
    return returned[16:156]


def supply57(t, field):
    # Emulated block input. Leave the five padding bytes zero.
    size, _, setter, _ = TABLE[57]
    assert len(field) == 140
    raw = pack("<I", 1)+bytes(12)+field+bytes(10)+bytes(range(256))*8+bytes(2)
    assert len(raw) == size and get(t.m, dual.ACTIVE, "B") == (0,)
    t.m.mem_write(DATA, raw)
    assert t.call(setter+t.d, OBJ, DATA, 0, 0, 0, 0) == 0
    assert read57(t, raw) == field
    return raw


def control(image, shift, group, board, reference, a, b):
    t = dual.new_display(image, shift, group, board, reference, a)
    m = t.m
    read57(t, None)

    def state():
        return tuple(bytes(m.mem_read(p, n)) for p, n in (
            (STATS, 140), (dual.GAIN, 40*N), (dual.OFFSET, 12*N)))

    original = state()
    # Deliberately create an exact numerical match with the 35 previous words.
    copied = supply57(t, original[0])
    assert state() == original
    activity = []
    h = m.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE,
                   lambda cpu, op, p, n, v, ctx: activity.append((p, n)),
                   begin=OBJ+0x6f8, end=OBJ+0xf9a)
    try:
        m.ctl_flush_tb()
        t.power_off()
        t.set_block(b)
        t.static()
        t.zone_bytes(b[3])
        t.prepare()
    finally:
        m.hook_del(h)
        m.ctl_flush_tb()
    changed = state()
    assert not activity
    assert [i for i in range(35) if original[0][4*i:4*i+4] != changed[0][4*i:4*i+4]] == [0, 1]
    assert changed[1] == original[1] and any(original[2]) and not any(changed[2])
    assert read57(t, copied) == original[0] != changed[0]
    # Change only the independent software input. Keep all 35 actual outputs fixed.
    other = supply57(t, bytes(x ^ 0xff for x in original[0]))
    assert state() == changed
    t.power_off()
    t.set_block(b)
    t.static()
    t.zone_bytes(b[3])
    t.prepare()
    assert state() == changed and read57(t, other) != original[0]


def audit(primary, vendor, secondary):
    board, reference = dual.inputs(primary, vendor, secondary)
    mini = dual.balanced()
    a, b = (dual.isolated(primary[4096:], x) for x in (mini, dual.subset(mini, 15)))
    for raw, shift in ((primary, 0), (secondary, dual.sources.D)):
        image = raw[4096:]
        registrations(image, shift)
        other_ordinary(image, shift)
        for group in (0, 2):
            control(image, shift, group, board, reference, a, b)
    print("PASS. 17 registrations per build. Six ordinary readers, six attached readers.")
    print("Both builds and groups: block 57 can match prior statistics while the new pair differs.")
    print("Changing all 140 input bytes in 57 left the tested statistics, gains and offsets intact.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true", help="Pinned public inputs in RAM")
    source.add_argument("--files", type=Path, help="Use previously saved public inputs")
    audit(*dual.files(parser.parse_args().files))
