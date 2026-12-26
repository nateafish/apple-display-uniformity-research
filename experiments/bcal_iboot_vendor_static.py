"""Verify the J604 iBoot resources and the subsequent pair of index keys.

Read a staged 26D5036l iBoot only. No firmware execution. Never emit lookup
keys, per-device values or calibrated data. The contents of RAM are unknown.
"""
import hashlib
import json
import struct

from bcal_boot_order_static import (
    IBOOT_DIGEST, calls, cfg, long_resources, mandatory, profiles, reachable,
)
from bcal_direction import dcp_file
from pza_timing_override import code, verify, word


def resources(ib):
    profiles(ib)
    long_resources(ib)
    normal = cfg(ib, 0x196D30, 0x197A74)
    refs, _ = calls(ib, [(0, 0x1D0000)], (0x1997B8, 0x19A2B0, 0x185490))
    assert refs[0x1997B8] == [0x1972A0, 0x197CCC]
    assert refs[0x19A2B0] == [0x198CE0, 0x198D18]
    assert refs[0x185490] == [0xC7198, 0xC71A8, 0xC71D0, 0x198C94]
    assert not reachable(normal, 0x1972A0, 0x197988)  # other branch returns
    descriptor = 0x2EE028
    groups = []
    for i in range(2):
        group = descriptor + 0x240 + i * 0x110
        ids = [word(ib, group + 0x10 + j * 0x20) for j in range(8)]
        n = ids.index(0)
        assert not any(ids[n:])
        groups.append(ids[:n])
    assert groups == [[6, 12, 10, 13], [5]]
    slot = descriptor + 0x240 + 0x10 + 3 * 0x20
    assert struct.unpack_from("<II", ib, slot) == (13, 2)
    assert [word(ib, slot + off).to_bytes(4, "big") for off in (0x10, 0x14, 0x18)] == [
        b"dven", b"vdco", b"vdcs",
    ]
    # Cache hit returns the existing array. On a miss, the two group
    # preparation paths fill the same +0/+0x28/+0x30/+0x38 record fields.
    verify(ib, {
        0x1972A0: "bl #0x1997b8", 0x197CB8: "add x8, sp, #0x120", 0x197CC0: "add x0, x8, #0x240",
        0x197CC8: "add x2, x8, #0x460", 0x197CCC: "bl #0x1997b8", 0x197CD0: "mov x28, x0",
        0x1997E4: "adrp x8, #0x36c000", 0x1997E8: "ldrb w8, [x8, #0x660]",
        0x1997F0: "tbz w8, #0, #0x199830", 0x1997F8: "add x8, x8, #0x660", 0x199800: "strb w9, [x8]",
        0x199804: "add x0, x8, #0x3d0", 0x19980C: "add x2, x8, #0x7d0", 0x199858: "cmp x20, #2",
        0x199860: "add x8, x20, x20, lsl #4", 0x199868: "adds x21, x9, x8, lsl #4",
        0x199880: "ldr w0, [x21]", 0x199884: "cbz w0, #0x1997f4", 0x199888: "bl #0x185730",
        0x19989C: "bl #0x1858d0", 0x1998A0: "tbz w0, #0, #0x1998e8", 0x1858FC: "ldr x8, [x19]",
        0x185900: "cbz x8, #0x185914", 0x185904: "ldr x8, [x19, #0x10]", 0x185908: "cmp x8, #0",
        0x18590C: "cset w0, ne", 0x1999DC: "mov w26, #8", 0x1999EC: "mov w8, #0x10",
        0x1999F0: "orr x8, x8, x25, lsl #5", 0x1999F4: "add x19, x21, x8", 0x1999F8: "ldr w8, [x19]",
        0x1999FC: "cbz w8, #0x199bb4", 0x199A0C: "add x9, x9, #0xa30",
        0x199A10: "add x28, x9, x23, lsl #6", 0x199A20: "str w8, [x28]",
        0x199A48: "str x8, [x28, #0x28]", 0x199AC4: "ldr w8, [x19, #4]", 0x199B2C: "cmp w8, #2",
        0x199B50: "ldr w8, [x19, #0x10]", 0x199B64: "str w8, [sp, #0x10]", 0x199B88: "bl #0xca474",
        0x199B98: "strb w8, [x28, #0x38]", 0x199B9C: "add x23, x23, #1",
        0x199BA0: "add x25, x25, #1", 0x199D14: "orr x8, x8, x25, lsl #5",
        0x199D18: "add x27, x21, x8", 0x199D34: "add x10, x10, #0xa30",
        0x199D38: "add x28, x10, x8, lsl #6", 0x199D48: "ldr w1, [x27, #0x14]",
        0x199D5C: "bl #0x12a9dc", 0x199D64: "cbnz w8, #0x199dbc", 0x199D68: "ldr w1, [x27, #0x18]",
        0x199D70: "mov x19, x0", 0x199D80: "bl #0x12a9dc", 0x199D8C: "ldr w8, [x27]",
        0x199D90: "str w8, [x28]", 0x199DA8: "add x8, x23, x19",
        0x199DAC: "stp x8, x0, [x28, #0x28]", 0x199DB4: "strb w8, [x28, #0x38]",
        0x199DB8: "add w20, w20, #1", 0x199DD0: "add x20, x20, #1", 0x199DD4: "b #0x199858",
    })
    assert 0x36C660 + 0x3D0 == 0x36CA30
    # The request loop takes the ready prefix (up to 8 records), not all
    # 16 possible storage slots. No assumption that #13 actually loaded.
    verify(ib, {
        0x19B0B8: "cmp x0, #8", 0x19B0C0: "add x9, x8, x0, lsl #6", 0x19B0D0: "ldrb w9, [x9, #0x38]",
        0x19B0D4: "cmp w9, #1", 0x19B0D8: "b.ne #0x19b0e4", 0x19B0DC: "add x0, x0, #1",
        0x198118: "mov x0, x28", 0x198124: "bl #0x19b0b0", 0x198128: "cmp x19, w0, uxtb",
        0x19812C: "b.hs #0x198178", 0x198144: "add x8, x28, x19, lsl #6", 0x198154: "ldr w3, [x8]",
        0x198158: "ldp x4, x5, [x8, #0x28]", 0x19815C: "ldrb w6, [sp, #0x650]",
        0x198168: "bl #0x19b0f8", 0x19816C: "add x19, x19, #1", 0x198170: "add x22, x22, #0x18",
        0x198174: "b #0x198114", 0x19B110: "and w8, w6, #0xff", 0x19B114: "str w8, [x0]",
        0x19B118: "cmp w8, #1", 0x19B120: "str w3, [x0, #4]", 0x19B124: "stp x4, x5, [x0, #8]",
        0x19834C: "mov w3, #7", 0x198350: "bl #0x19b0f8",
    })
    g = cfg(ib, 0x197BC4, 0x19853C)
    mandatory(g, 0x197BC4, 0x198350, 0x197CCC, 0x198124, 0x19812C, 0x198178, 0x198290)
    mandatory(g, 0x198168, 0x198350, 0x19816C, 0x198170, 0x198178)
    assert not reachable(g, 0x198350, 0x198168)
    assert reachable(g, 0x197BC4, 0x198350, omit=0x198168)
    return groups


def request_pair(ib):
    for label, addr in ((b"color-accuracy-index", 0x27D11D), (b"bics-param-set", 0x27D132),
                        (b"dcpexpert-service", 0x27D673), (b"arm-io/disp0", 0x27D110)):
        assert ib.startswith(label + b"\0", addr)
    verify(ib, {
        0x198C3C: "bl #0x197bc4", 0x198C44: "cbz w8, #0x198c68", 0x198C4C: "cbz x4, #0x198c68",
        0x198C60: "bl #0xffef0", 0x198C64: "tbz w0, #0, #0x1992d0", 0x198C7C: "bl #0x19bad4",
        0x19BAD4: "ldr w9, [x8]", 0x19BAD8: "cmp w9, #1", 0x198C88: "b.ne #0x198d1c",
        0x198C8C: "bl #0x19be84", 0x19BE84: "ldr w8, [x8, #4]", 0x19BE88: "cmp w8, #1",
        0x198C90: "b.ne #0x198d1c", 0x198C94: "bl #0x185490", 0x198C98: "str w0, [sp, #0x20c]",
        0x198C9C: "cbz w0, #0x198d1c", 0x198CA0: "add x20, sp, #0x20c", 0x198CA4: "mov w24, #4",
        0x198CA8: "str x24, [sp]", 0x198CAC: "adrp x0, #0x27d000", 0x198CB0: "add x0, x0, #0x11d",
        0x198CC8: "add x4, sp, #0x20c", 0x198CCC: "add x5, sp, #0x20c", 0x198CD0: "add x6, x20, #4",
        0x198CE0: "bl #0x19a2b0", 0x198CE4: "str x24, [sp]", 0x198CE8: "adrp x0, #0x27d000",
        0x198CEC: "add x0, x0, #0x132", 0x198CF4: "add x4, sp, #0x20c",
        0x198CF8: "add x5, sp, #0x20c", 0x198CFC: "add x6, x20, #4", 0x198D18: "bl #0x19a2b0",
        0x198D3C: "bl #0x1008fc", 0x19A2C0: "cbz x0, #0x19a320", 0x19A2C4: "cbz x4, #0x19a320",
        0x19A2CC: "cbz x12, #0x19a320", 0x19A2D4: "adrp x13, #0x36c000",
        0x19A2D8: "ldr x0, [x13, #0x6b0]", 0x19A2DC: "cbz x0, #0x19a308", 0x19A2F8: "bl #0x101254",
        0x19A2FC: "tbz w0, #0, #0x19a308", 0x1012B8: "bl #0x101648", 0x101648: "adrp x5, #0x27d000",
        0x10164C: "add x5, x5, #0x673", 0x1012C4: "bl #0x127d04", 0x127E3C: "bl #0x12de00",
        0x127E40: "add w8, w0, #1", 0x127E44: "str w8, [x19]", 0x127E4C: "add x0, x21, x8",
        0x127E6C: "bl #0x12e624", 0x127EA4: "mov w8, #0x41", 0x127EB0: "str w8, [sp, #8]",
        0x127ED0: "bl #0x1271d4", 0xC7178: "adrp x4, #0x27d000", 0xC717C: "add x4, x4, #0x110",
        0xC7198: "bl #0x185490", 0xC719C: "cbz w0, #0xc71e8", 0xC71A8: "bl #0x185490",
        0xC71B0: "adrp x4, #0x27d000", 0xC71B4: "add x4, x4, #0x11d", 0xC71C4: "bl #0xc7bd0",
        0xC71D0: "bl #0x185490", 0xC71D8: "adrp x4, #0x27d000", 0xC71DC: "add x4, x4, #0x132",
        0xC71E4: "bl #0xc7bd0",
    })
    g = cfg(ib, 0x19853C, 0x1992EC)
    mandatory(g, 0x19853C, 0x198CE0, 0x198C3C, 0x198C7C, 0x198C8C, 0x198C94, 0x198C9C)
    mandatory(g, 0x198C60, 0x198CE0, 0x198C64)
    mandatory(g, 0x198CE0, 0x198D3C, 0x198D18)
    assert not reachable(g, 0x198CE0, 0x198C60)
    assert not reachable(g, 0x198D3C, 0x198CE0)
    # Optional request 31, independently optional pair of property writes.
    assert reachable(g, 0x19853C, 0x198CE0, omit=0x198C60)
    assert reachable(g, 0x198C60, 0x198D3C, omit=0x198CE0)
    assert reachable(g, 0x198D1C, 0x198D3C)


def reply(ib):
    # The descriptor transfer at 0x12765c and the reply wait at 0x127678
    # do different work. Check the request-side clear, incoming packet class,
    # ready byte, response word, and all local definitions of the return code.
    verify(ib, {
        0x100028: "bl #0x1013a8", 0x10002C: "mov x21, x0", 0x100044: "mov w0, #1",
        0x100048: "cbnz w21, #0x100074", 0x10007C: "mov w0, #0", 0x1013DC: "b #0x1271d4",
        0x1272EC: "bl #0x12794c", 0x1272F0: "mov x26, x0", 0x127370: "mov w25, #0x2c2",
        0x127374: "movk w25, #0xe000, lsl #16", 0x127380: "mov x0, x25", 0x1273F4: "mov w23, #0x2c2",
        0x1273F8: "movk w23, #0xe000, lsl #16", 0x12740C: "mov w23, #0x2c2",
        0x127410: "movk w23, #0xe000, lsl #16", 0x127474: "sub w25, w23, #5",
        0x1274DC: "sub w25, w23, #5", 0x12762C: "strb wzr, [x26, #0x260]",
        0x127644: "add x0, x26, #0x1b0", 0x12765C: "bl #0x1294f4", 0x127660: "tbz w0, #0, #0x127838",
        0x12766C: "add x0, x26, #0x260", 0x127678: "bl #0x129268", 0x12767C: "tbz w0, #0, #0x1276f4",
        0x127680: "ldr x4, [x26, #0x268]", 0x127698: "ldr w25, [x4], #4",
        0x12769C: "cbnz w25, #0x1276fc", 0x1276A0: "ldr x9, [x26, #0x288]",
        0x1276A4: "sub x19, x9, #4", 0x1276E8: "mov w25, #0", 0x1276F4: "bl #0x1291e0",
        0x1276F8: "add w25, w8, #0x14", 0x1277E0: "mov w10, #0x2c2",
        0x1277E4: "movk w10, #0xe000, lsl #16", 0x1277E8: "sub w10, w10, #6",
        0x1277F0: "csel w25, w10, w25, hi", 0x12782C: "mov w25, #0x2c2",
        0x127830: "movk w25, #0xe000, lsl #16", 0x127838: "bl #0x1291e0",
        0x12783C: "sub w25, w8, #6", 0x1291E0: "mov w8, #0x2c2",
        0x1291E4: "movk w8, #0xe000, lsl #16", 0x129268: "mov w4, #0x4b40",
        0x12926C: "movk w4, #0x4c, lsl #16", 0x12927C: "b #0x19f5bc", 0x19F608: "bl #0x19f668",
        0x19F60C: "tbnz w0, #0, #0x19f650", 0x19F61C: "cmp x0, x23", 0x19F620: "b.ls #0x19f600",
        0x19F64C: "b #0x19f668", 0x19F650: "mov w0, #1", 0x19F694: "ldrb w20, [x19]",
        0x19F698: "strb wzr, [x19]", 0x19F6A0: "mov x0, x20", 0x1284DC: "adrp x16, #0x128000",
        0x1284E0: "add x16, x16, #0xac4", 0x1284E8: "mov x4, x16", 0x1284EC: "add x0, x0, #0x140",
        0x1284F8: "bl #0x129d3c", 0x128B04: "bl #0x128fb0", 0x128B08: "mov x19, x0",
        0x128BE4: "ldr w8, [x0]", 0x128C0C: "add x27, x28, #0x18", 0x128C10: "ldrb w9, [x26, #5]",
        0x128C14: "lsr w9, w9, #4", 0x128C1C: "cmp w9, #2", 0x128C20: "b.eq #0x128c54",
        0x128C5C: "str x8, [x19, #0x288]", 0x128C60: "str x27, [x19, #0x268]",
        0x128C64: "str x22, [x19, #0x270]", 0x128C68: "str x23, [x19, #0x278]",
        0x128C74: "mov w8, #1", 0x128C78: "strb w8, [x19, #0x260]",
    })
    f = cfg(ib, 0x1271D4, 0x12785C)
    mandatory(f, 0x1271D4, 0x127698, 0x12762C, 0x12765C, 0x127660, 0x127678, 0x12767C)
    assert not reachable(f, 0x127838, 0x127698)
    assert not reachable(f, 0x1276F4, 0x127698)
    assert not reachable(f, 0x1271D4, 0x1276E8, omit=0x127698)
    # A return may also be reached via setup errors. Work backwards until
    # a definition of w25/x25. The select only preserves or adds an error.
    before = {pc: set() for pc in f}
    for pc, successors in f.items():
        for dst in successors:
            before[dst].add(pc)
    rows = code(ib, 0x1271D4, 0x12785C)
    pending, seen, defs = [0x127380], set(), set()
    while pending:
        pc = pending.pop()
        if pc in seen:
            continue
        seen.add(pc)
        op, args = rows[pc]
        if args.startswith(("w25, ", "x25, ")) and op not in ("str", "cbnz", "cbz"):
            defs.add(pc)
            if op not in ("csel", "movk"):
                continue
        pending.extend(before[pc])
    assert defs == {0x127370, 0x127374, 0x127474, 0x1274DC, 0x127698, 0x1276E8,
                    0x1276F8, 0x1277F0, 0x12782C, 0x127830, 0x12783C}
    assert 0x1271D4 not in seen
    assert 0xE00002C2 - 5 and 0xE00002C2 - 6 and 0xE00002C2 + 0x14


def index_source(ib):
    base = struct.unpack_from("<Q", ib, 0x380)[0]

    def ptr(p):
        address = struct.unpack_from("<Q", ib, p)[0] - base
        assert 0 <= address < len(ib) - 16
        return address

    def record(key):
        rows = [ptr(p) for p in range(0x2757F0, 0x276550, 0x20)]
        matches = [p for p in rows if word(ib, p) == key]
        assert len(matches) == 1
        return matches[0]

    # 0x02002500 is a table indexed by another registered key, 0x02004200.
    # The latter uses an authenticated function reference (low 32 bits).
    idx = record(0x02002500)
    assert (idx, word(ib, idx + 4)) == (0x235640, 0x03010000)
    spec = ptr(idx + 8)
    assert spec == 0x235628 and word(ib, spec + 16) == 0x02004200
    source = record(word(ib, spec + 16))
    assert source == 0x1D7980
    assert struct.unpack_from("<II", ib, source + 4) == (0x02010000, 0x3626C)
    count = struct.unpack_from("<Q", ib, spec)[0]
    start = ptr(spec + 8)
    assert (count, start) == (11, 0x26FC10)
    records = [struct.unpack_from("<QI", ib, start + i*0x38) for i in range(count)]
    assert len({k for k, _ in records}) == count
    nonzero = sum(v != 0 for _, v in records)
    assert nonzero == count

    verify(ib, {
        0x185490: "b #0x361b8", 0x361C8: "adrp x19, #0x2f8000", 0x361CC: "ldrb w8, [x19, #0x90]",
        0x361D4: "tbnz w8, #0, #0x36200", 0x361D8: "mov w0, #0x2500",
        0x361DC: "movk w0, #0x200, lsl #16", 0x361E0: "bl #0x130a14", 0x361E4: "cbz w0, #0x361f8",
        0x361F0: "bl #0x36210", 0x361F4: "str w0, [x20, #0x94]", 0x361FC: "strb w8, [x19, #0x90]",
        0x36200: "ldr w0, [x20, #0x94]", 0x36244: "mov w1, #0x10000", 0x36248: "bl #0x130d14",
        0x130D20: "bl #0x130c18", 0x130C30: "bl #0x130a64", 0x130C4C: "bl #0x130c68",
        0x130A20: "bl #0x130a64", 0x130A2C: "and w8, w8, #0xf000000", 0x130A30: "mov w9, #0x3000000",
        0x130A38: "b.ne #0x130a58", 0x130A3C: "mov x1, #0", 0x130A54: "b #0x130b70",
        0x130AB4: "adrp x20, #0x275000", 0x130AB8: "add x20, x20, #0x7f0",
        0x130ABC: "adrp x8, #0x276000", 0x130AC0: "add x8, x8, #0x550", 0x130AE4: "ldr x24, [x23]",
        0x130AEC: "tbnz w8, #4, #0x130b04", 0x130B00: "str x24, [x0]",
        0x130B04: "add x23, x23, #0x20", 0x130B20: "ldr x24, [x23]",
        0x130B28: "tbz w8, #4, #0x130b4c", 0x130B48: "str x24, [x0]",
        0x130B4C: "add x23, x23, #0x20", 0x130B98: "ldr x21, [x0, #8]", 0x130BA8: "bl #0x130ea8",
        0x130BB0: "ldp x9, x8, [x21]", 0x130BB4: "bl #0x131174", 0x130BC0: "ldr x10, [sp, #8]",
        0x130BC4: "cmp x8, x9", 0x130BC8: "b.hs #0x130be4", 0x130BCC: "ldr x11, [x8]",
        0x130BD0: "cmp x11, x10", 0x130BD4: "b.eq #0x130bec", 0x130BD8: "bl #0x1311a4",
        0x130BE4: "mov w0, #0", 0x130BEC: "cbz x19, #0x130c00", 0x130BF0: "ldr w1, [x20, #4]",
        0x130BF4: "add x0, x8, #8", 0x130BFC: "bl #0x1310b0", 0x130C00: "mov w0, #1",
        0x131174: "mov w10, #0x38", 0x1311A4: "adds x8, x8, #0x38", 0x130ED0: "ldr x8, [x0, #8]",
        0x130ED4: "ldr w0, [x8, #0x10]", 0x130ED8: "bl #0x130a64", 0x130EF4: "bl #0x130c68",
        0x130F00: "ldrb w8, [x23, #6]", 0x130F2C: "bl #0x130c68", 0x130F30: "ldr w8, [sp]",
        0x130F5C: "str x8, [x19]", 0x130C74: "mov x2, x1", 0x130CA4: "b #0x130b70",
        0x130CB8: "mov w9, #0x2000000", 0x130CC4: "ldur x9, [x0, #8]", 0x130CD8: "blraaz x9",
        0x1310B0: "and w8, w1, #0xff0000", 0x1310B4: "sub w8, w8, #0x10, lsl #12",
        0x1310B8: "lsr w16, w8, #0x10", 0x1310CC: "adrp x17, #0x131000",
        0x1310D0: "add x17, x17, #0x144", 0x1310D4: "ldrsw x16, [x17, x16, lsl #2]",
        0x1310D8: "adr x17, #0x1310d8", 0x1310E0: "br x16", 0x1310E4: "ldr w8, [x0]",
        0x1310E8: "str w8, [x2]",
    })
    assert 0x1310D8 + struct.unpack_from("<i", ib, 0x131144)[0] == 0x1310E4
    assert ib.startswith(b"tcon-device-id\0", 0x27A0F4)
    # In the fallback descriptor set, +8 is an inline 32-bit value.
    # No values are fetched from the device here.
    for key, value in ((0x02003A00, 1), (0x02004300, 6)):
        assert struct.unpack_from("<II", ib, record(key)+4) == (0x10010000, value)
    verify(ib, {
        0x130CA8: "tbnz w1, #0x1d, #0x130ce0", 0x130CAC: "mov w9, #0x1000000",
        0x130CB4: "b.eq #0x130cf4", 0x130CFC: "add x0, x0, #8", 0x130D00: "bl #0x1310b0",
        0x36290: "mov x19, x2", 0x362A4: "str wzr, [x2]", 0x362AC: "ldrb w8, [x8, #0x91]",
        0x362B4: "b.ne #0x362c8", 0x362BC: "ldr w8, [x8, #0x98]", 0x362C0: "str w8, [x19]",
        0x362E0: "adrp x0, #0x27a000", 0x362E4: "add x0, x0, #0xf4", 0x362EC: "add x20, x20, #0x98",
        0x36314: "bl #0x19a214", 0x36318: "tbnz w0, #0, #0x36468", 0x19A238: "ldr x0, [x13, #0x6b0]",
        0x19A23C: "cbz x0, #0x19a280", 0x19A270: "bl #0x1012ec", 0x3631C: "mov w27, #0x4300",
        0x36320: "movk w27, #0x200, lsl #16", 0x36324: "sub w0, w27, #0x900", 0x36328: "bl #0x36210",
        0x36330: "bl #0x36530", 0x36334: "mov w21, w0", 0x3633C: "cbz w22, #0x363dc",
        0x36530: "mov w0, #0x4300", 0x36534: "movk w0, #0x200, lsl #16", 0x36544: "b #0x36210",
        0x36380: "bl #0x36530", 0x36384: "bl #0x3651c", 0x36390: "bl #0x110c00",
        0x36394: "add x8, x20, x21", 0x363A4: "strb wzr, [x8]", 0x363A8: "mov w8, #0x10",
        0x363AC: "str w8, [sp]", 0x363C8: "bl #0x12cfa4", 0x363D0: "str w0, [x8, #0x98]",
        0x3646C: "add x8, x8, #0x91", 0x36470: "ldur w9, [x8, #7]", 0x36474: "str w9, [x19]",
        0x3647C: "strb w9, [x8]",
    })
    return {"lookup_rows": count, "nonzero_indices": nonzero}


def main():
    if not __debug__:
        raise RuntimeError("Use ordinary Python with assertions enabled.")
    ib = dcp_file("*/boot/*/usr/standalone/firmware/iBoot.img4",
                  expected_size=3108104, macho=False)
    assert hashlib.sha256(ib).hexdigest() == IBOOT_DIGEST
    groups = resources(ib)
    request_pair(ib)
    reply(ib)
    print(json.dumps({
        "static_only": True, "iboot_sha256": IBOOT_DIGEST,
        "resource_template_ids": groups, "optional_order": [13, 7],
        "index_table": index_source(ib), "expert_set_opcode": "0x41",
        "keys": ["color-accuracy-index", "bics-param-set"], "check": "PASS",
    }, indent=2))


if __name__ == "__main__":
    main()
