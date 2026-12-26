"""Distinguish J604 RTKit boot tunables from both BLM tables (26D5036l).

Static file parses and disassembly only. Never maps a device address. Report
offsets and counts, not masks, factory content, or live platform identifiers.
"""
import hashlib
import json
import struct

from bcal_boot_order_static import (
    DIGEST, IBOOT_DIGEST, calls, cfg, dcp_file, mandatory, verify, word,
)
from bcal_display_roles_static import field_list, role_fields

TREE = "5df3b0591d82642e4425ff9754d2082c241ea930ceaf30ac2a4c2100e7358ada"
DISP = 0x308000000
CP = 0x30A800000
WR = 0x30AE00000


def apertures(buf):
    """Translate reg tuples using the bus ranges in the file, not IORegistry."""
    nodes = {}

    def walk(pos, path):
        n, children = struct.unpack_from("<II", buf, pos)
        pos += 8
        props = {}
        for _ in range(n):
            k, size = struct.unpack_from("<32sI", buf, pos)
            size &= 0xFFFFFF
            pos += 36
            assert pos + size <= len(buf)
            props[k.split(b"\0")[0]] = buf[pos:pos+size]
            pos += (size+3) & ~3
        path += b"/" + props[b"name"].split(b"\0")[0]
        assert path not in nodes
        nodes[path] = props
        for _ in range(children):
            pos = walk(pos, path)
        return pos

    assert walk(0, b"") == len(buf) and len(nodes) == 503
    bus = b"/device-tree/arm-io"
    ranges = list(struct.iter_unpack("<QQQ", nodes[bus][b"ranges"]))

    def resolve(path, index):
        off, size = struct.unpack_from("<QQ", nodes[bus + path][b"reg"], 16*index)
        physical, = [dst + off - src for src, dst, n in ranges
                     if src <= off and off + size <= src + n]
        return physical, size

    assert resolve(b"/disp0", 0) == (DISP, 0xC20000)
    assert resolve(b"/disp0", 3) == (CP, 0x800000)
    assert resolve(b"/dcp", 0) == (WR, 0x88000)
    assert resolve(b"/dcp", 1) == (CP + 0x50000, 0x4000)
    assert b"adisp-register" not in buf and b"service-node-match" not in buf


def descriptor(ib):
    # Same retained 0x890-byte descriptor as the display role. Its first
    # 0x268 bytes stay referenced across the nested object construction.
    assert role_fields(ib)[0] == 0x01000000
    primary = 0x235D18
    key = word(ib, primary+0x21C)
    assert key == 12 and word(ib, primary+0x264) == 0x60
    verify(ib, {
        0x101F28: "add x22, x19, #0xf0", 0x101F2C: "mov x0, x22", 0x101F30: "mov w2, #0x268",
        0x101F34: "bl #0x12e190", 0x101F38: "str x22, [x19]", 0x101FC0: "mov x4, x19",
        0x101FCC: "bl #0x19d6d8", 0x19D708: "mov x20, x4", 0x19D740: "stp x20, x28, [sp]",
        0x19D748: "bl #0x19d78c", 0x19D7C4: "ldr x28, [x29, #0x10]", 0x19D7EC: "ldr x4, [x28]",
        0x19D80C: "add x0, x0, #0x60", 0x19D818: "mov x5, x4", 0x19D81C: "bl #0x1a2a0c",
        0x1A2A38: "mov x19, x4", 0x1A2A44: "mov x20, x0", 0x1A2A60: "stp x19, x23, [x20, #0x110]",
        0x1A4AE4: "ldp x8, x9, [x25, #0x110]", 0x1A4AF8: "ldr w9, [x8, #0x21c]",
        0x1A4AFC: "ldr w8, [x8, #0x264]", 0x1A4B00: "and w10, w9, #0xffff",
        0x1A4B04: "tst w8, #0x80", 0x1A4B08: "csel w24, w9, w10, eq", 0x1A4B0C: "stp w24, w26, [sp]",
        0x1A4B38: "bl #0x16201c",
    })
    # Two dispatch tables. This audit covers the fixed selector 1 writer,
    # not a claim that a specific boot used that implementation.
    verify(ib, {
        0x103394: "mov w1, #0x7274", 0x103398: "movk w1, #0x7363, lsl #16", 0x10339C: "mov w2, #0",
        0x1033A4: "bl #0x12a900", 0x1033B4: "cbz w8, #0x1033c0", 0x1033B8: "bl #0x14ef84",
        0x1033C0: "bl #0x14ed1c", 0x103DF4: "mov w0, #0x7066", 0x103DF8: "movk w0, #0x6463, lsl #16",
        0x14ED1C: "mov w5, #1", 0x14ED20: "b #0x14ed24", 0x14EF84: "mov w5, #2",
        0x14EF88: "b #0x14ed24", 0x14ED58: "mov x28, x5", 0x14EE04: "mov x4, x28",
        0x14EE08: "bl #0x16154c", 0x161558: "str w4, [x0, #0x1a8]",
        0x162040: "ldp w28, w27, [x29, #0x10]", 0x162044: "bl #0x1615cc",
        0x162054: "ldr x8, [x0, #0x30]", 0x16205C: "stp w28, w27, [x29, #0x10]",
        0x162088: "braaz x8", 0x1615D8: "ldr w0, [x0, #0x1a8]", 0x1615E8: "b #0x358d4",
        0x358EC: "cmp w0, #2", 0x358F0: "b.eq #0x35908", 0x358F4: "cmp w0, #1",
        0x35900: "bl #0x15e8c0", 0x3590C: "bl #0x15dbb8", 0x15E8C0: "adrp x9, #0x23f000",
        0x15E8C4: "add x9, x9, #0xb00", 0x15DBB8: "adrp x9, #0x23f000",
        0x15DBBC: "add x9, x9, #0xa20",
    })
    assert word(ib, 0x23FB00 + 0x30) == 0x15E370
    assert word(ib, 0x23FA20 + 0x30) == 0x15B9F0
    assert calls(ib, [(0, 0x1D0000)], [0x162970, 0x1623C4])[0] == {
        0x162970: [0x15E434], 0x1623C4: [0x162AC0]}
    verify(ib, {
        0x15E3A8: "mov x23, x0", 0x15E3AC: "ldr w26, [x29, #0x10]", 0x15E3B4: "bl #0x6e88",
        0x15E3B8: "bl #0x15eae8", 0x15E3BC: "mov w4, #0x4164", 0x15E3C0: "movk w4, #0x4370, lsl #16",
        0x15E3C4: "bl #0x1639bc", 0x15E3CC: "bl #0x6e28", 0x15E3D4: "mov w4, #0x4164",
        0x15E3D8: "movk w4, #0x5772, lsl #16", 0x15E3DC: "bl #0x1639bc",
        0x15E424: "ldp x4, x5, [x23, #0x110]", 0x15E434: "bl #0x162970", 0x15EAE8: "mov x5, x0",
        0x6E34: "bl #0x7bb4", 0x6E48: "ldr x0, [x0, #8]", 0x6E94: "bl #0x7bb4",
        0x6EA8: "ldr x0, [x0, #0x18]", 0x7BC0: "and w8, w0, #0xffff", 0x7BC4: "adrp x1, #0x287000",
        0x7BC8: "add x1, x1, #0x20", 0x7BCC: "mov w9, #0x19", 0x7BFC: "add x12, x0, #0x1c0",
        0x7C00: "ldr w13, [x0]", 0x7C04: "cmp w13, w8", 0x7C08: "b.ne #0x7be8",
    })
    row, = [p for p in range(0x287020, 0x289A20, 0x1C0) if word(ib, p) == key]
    assert row == 0x2881A0
    assert struct.unpack_from("<Q8xQ", ib, row+8) == (WR, CP)
    return key


def sources(ib):
    verify(ib, {
        0x1629C4: "ldr w19, [x4, #0x21c]", 0x1629E4: "mov w4, #0x4e53",
        0x1629E8: "movk w4, #0x5455, lsl #16", 0x1629EC: "bl #0x163aa0", 0x162A04: "add w4, w28, #7",
        0x162A18: "bl #0x163ad0", 0x162A24: "cbz x8, #0x162ae8", 0x162A2C: "cbz w9, #0x162ae8",
        0x162A30: "and x25, x8, #3", 0x162A40: "and x4, x8, #0xfffffffffffffffc",
        0x162A50: "bl #0x15ff0c", 0x162A7C: "str w19, [sp, #0x20]", 0x162AA4: "bl #0x12ae4c",
        0x162AA8: "ldp w4, w8, [sp, #0x20]", 0x162AAC: "stp x19, x8, [sp, #8]",
        0x162AC0: "bl #0x1623c4", 0x162ADC: "bl #0x12ae4c", 0x1623F0: "mov x19, x4",
        0x16247C: "ldrb w8, [sp, #0x59]", 0x162480: "tst w8, #1", 0x162484: "mov w9, #0x14",
        0x162488: "mov w10, #0xc", 0x16248C: "csel x23, x10, x9, eq",
        0x162490: "ldrb w20, [sp, #0x5a]", 0x162514: "mov x4, x19", 0x162518: "bl #0x162280",
        0x16251C: "tbnz w0, #0, #0x162634", 0x162524: "cmp w8, #3", 0x162528: "b.eq #0x162540",
        0x16252C: "cmp w8, #1", 0x162538: "bl #0x714c", 0x162544: "bl #0x7170",
        0x162570: "bl #0x1626cc", 0x162580: "ldr w8, [x25]", 0x162584: "str w8, [sp, #0x5c]",
        0x1625B4: "bl #0x7158", 0x1625C0: "bl #0x717c", 0x162604: "bl #0x7164",
        0x162610: "bl #0x7188", 0x162634: "umull x20, w23, w20", 0x16263C: "strb w8, [sp, #0x5b]",
        0x16265C: "bl #0x1664f4",
    })
    # Optional first source has a null provider in this build.
    verify(ib, {
        0x16230C: "mov w0, #1", 0x162310: "bl #0x162094", 0x162314: "mov x21, x0",
        0x162318: "tbz w0, #0, #0x16239c", 0x16239C: "and w0, w21, #1",
        0x1620AC: "tbz w0, #0, #0x162184", 0x1620EC: "bl #0x185200", 0x185200: "mov x0, #0",
        0x185204: "mov x1, #0", 0x185208: "mov x2, #0", 0x18520C: "mov x3, #0", 0x185210: "ret",
        0x1620F0: "mov x21, x0", 0x1620F8: "cmp x0, #0", 0x1620FC: "cset w0, ne",
        0x162100: "cbz x21, #0x162264", 0x16226C: "bl #0x1636f4", 0x162274: "retab", 0x16370C: "ret",
    })
    # Secondary descriptors have zero entries in the unmodified file.
    verify(ib, {
        0x714C: "adrp x1, #0x1d3000", 0x7150: "add x1, x1, #0x7c0", 0x7154: "b #0x779c",
        0x7158: "adrp x1, #0x24d000", 0x715C: "add x1, x1, #0xdc0", 0x7164: "adrp x1, #0x24d000",
        0x7168: "add x1, x1, #0xde8", 0x7170: "adrp x1, #0x1d3000", 0x7174: "add x1, x1, #0xaf8",
        0x7178: "b #0x779c", 0x717C: "adrp x1, #0x24d000", 0x7180: "add x1, x1, #0xe10",
        0x7188: "adrp x1, #0x24d000", 0x718C: "add x1, x1, #0xe38", 0x77A4: "b #0x702c",
        0x7050: "bl #0x1852b8", 0x70A4: "ldr w15, [x14, #0x30]!", 0x70A8: "cmp w15, w20",
        0x70AC: "csel x9, x13, x9, eq", 0x70B8: "add x11, x11, #0x38", 0x70D4: "mov w10, #0x58",
        0x7108: "ldr w13, [x8]", 0x7110: "cmp w13, w0", 0x7114: "b.hi #0x70dc",
    })
    assert not any(ib[0x24DDC0:0x24DE60])
    # 20-byte variant. Bounds are in records. The optional subrange
    # predicate returns false on this build. Upper five bits are dropped.
    verify(ib, {
        0x162724: "ldrb w28, [x3, #1]", 0x162728: "tst w28, #1", 0x16272C: "mov w8, #0x14",
        0x162754: "bl #0x1853a8", 0x1853A8: "mov w0, #0", 0x1853AC: "ret", 0x162758: "mov x23, x0",
        0x162774: "tbnz w28, #0, #0x162844", 0x162848: "ldr x8, [x19, #0x30]",
        0x162880: "ldr w11, [x9]", 0x162884: "mov w10, #0x7ffffff", 0x162888: "bics wzr, w10, w11",
        0x16288C: "b.eq #0x162918", 0x162898: "ldrb w12, [x20, #2]", 0x16289C: "cmp w10, w12",
        0x1628A0: "b.hs #0x162944", 0x1628A4: "tbz w23, #0, #0x1628bc",
        0x1628C8: "and w8, w8, #0x7ffffff", 0x1628D0: "ldur x8, [x9, #4]",
        0x1628D8: "ldur x8, [x9, #0xc]", 0x1628F0: "mov w2, #0x14", 0x1628FC: "bl #0x1664f4",
        0x162908: "str w8, [x26]", 0x162910: "add x24, x24, #0x14",
    })


def rows(ib, table, expected):
    base, = struct.unpack_from("<Q", ib, 0x380)

    def span(p, stride):
        a, b, c = struct.unpack_from("<QQQ", ib, p)
        assert a == b and base <= a < c <= base + len(ib)
        assert (c-a) % stride == 0
        return range(a-base, c-base, stride)

    devices = span(table, 0x38)
    assert len(devices) == word(ib, table+0x20) == expected
    groups = {}
    for p in devices:
        key = word(ib, p+0x30)
        assert key not in groups
        groups[key] = {}
        for r in span(p, 0x58):
            revision = word(ib, r)
            entries = []
            for q in span(r+0x30, 20):
                off, mask, value = struct.unpack_from("<IQQ", ib, q)
                off &= 0x7FFFFFF
                if off == 0x7FFFFFF:
                    break
                assert off < (1 << 26) and off % 8 == 0
                entries.append((off, mask, value))
            else:
                raise AssertionError("missing terminator")
            assert revision not in groups[key]
            groups[key][revision] = tuple(entries)
        assert list(groups[key]) == [0x11, 0x10, 0]
    return groups


def boot_fields(raw, d):
    assert field_list(raw) == 61
    for at, tag, length in (
            (0x9FFC6B, b"TUNS", 8), (0x9FFC7B, b"TUNZ", 4),
            (0x9FFC97, b"CpAd", 8), (0x9FFD80, b"SOCR", 4)):
        assert d[at:at+4][::-1] == tag and word(d, at+4) == length
    start, = struct.unpack_from("<Q", d, 0x9FFC73)
    size = word(d, 0x9FFC83)
    assert (start, size) == (0x9FFE26, 0x6A0)
    section = raw.index(b"_rtk_tunables\0")
    assert struct.unpack_from("<QQI", raw, section+32) == (start, size, start+4096)
    for idx, kind in enumerate((1, 3)):
        p = start + 0x350*idx
        assert struct.unpack_from("<BBBBI", d, p) == (kind, 3, 42, 0, 0xFFFFFFFF)
        assert not any(d[p+8:p+0x350])
        desc = 0x9FADE8 + 16*idx
        assert word(d, desc+8) == 1
        assert word(d, desc) == 0x8A8048 + 8*idx
        assert word(d, word(d, desc)) == p

    def handler(table, pc, selector):
        return pc + struct.unpack_from("<i", d, table+4*(selector-1))[0]

    assert all(handler(0x29E04, 0x29460, s) == 0x2946C for s in (1, 3))
    assert word(d, 0xB74148) == 0x1F6F8
    assert handler(0x1FA3C, 0x1F738, 1) == 0x1F744
    assert handler(0x1FA3C, 0x1F738, 5) == 0x1F838
    verify(d, {
        0x29404: "sub w16, w1, #1", 0x29414: "adrp x22, #0xb73000", 0x2941C: "add x22, x22, #0x618",
        0x29458: "add x17, x17, #0xe04", 0x29460: "adr x17, #0x29460", 0x2947C: "cbnz x8, #0x2948c",
        0x29480: "adrp x8, #0xb74000", 0x29484: "add x8, x8, #0x148", 0x29488: "str x8, [x22]",
        0x29494: "adrp x8, #0x9fa000", 0x2949C: "add x8, x8, #0xde8", 0x294A0: "add x9, x8, #0x10",
        0x294A8: "stp x8, x9, [x22, #0x20]", 0x294DC: "adrp x1, #0x9ff000",
        0x294E0: "add x1, x1, #0xc9b", 0x294E4: "ldr w2, [x1], #4", 0x294EC: "bl #0x59fc",
        0x294F4: "cbz x8, #0x294fc", 0x294F8: "str x8, [x21, #0x20]",
        0x29878: "ldr x8, [x21, #0x20]", 0x2987C: "cbz x8, #0x29888", 0x29880: "mov w9, #0x160000",
        0x29884: "stp x8, x9, [x22, #8]", 0x29888: "ldr x8, [x22]", 0x29890: "bl #0x380f30",
        0x29894: "blraaz x8", 0x380F34: "ldr x8, [x8]", 0x380F3C: "mov w1, #1",
    })
    flow = cfg(d, 0x2946C, 0x298D4)
    mandatory(flow, 0x2946C, 0x29894, 0x294A8, 0x294EC, 0x29878, 0x29890)
    verify(d, {
        0x1F70C: "sub w16, w1, #1", 0x1F730: "add x17, x17, #0xa3c", 0x1F738: "adr x17, #0x1f738",
        0x1F748: "mov w8, #0x600000", 0x1F758: "str x8, [x19, #0x10]", 0x1F774: "bl #0x1f380",
        0x1F778: "tbnz w0, #0x1f, #0x1f8fc", 0x1F39C: "ldr x0, [x19, #8]",
        0x1F3A4: "ldr x8, [x19, #0x10]", 0x1F3B0: "bl #0x2f4dc", 0x1F3BC: "str x0, [x19, #8]",
        0x1F79C: "bl #0x1fa5c", 0x1F7A4: "bl #0x1fa64", 0x1F840: "tbnz w0, #0, #0x1f890",
        0x1F84C: "ldr w20, [x8, #0x380]", 0x1F850: "ldr w8, [x19, #0x30]", 0x1F858: "b.eq #0x1f888",
        0x1F860: "bl #0x1fa5c", 0x1F868: "ldr x8, [x8, #0x398]", 0x1F86C: "mov w9, #0xf1ac",
        0x1F870: "movk w9, #0xbaad, lsl #16", 0x1F874: "cmp x8, x9", 0x1F878: "b.ne #0x1f884",
        0x1F880: "bl #0x1fa64", 0x1F884: "str w20, [x19, #0x30]", 0x1FA5C: "ldr x1, [x0, #0x20]",
        0x1FA60: "b #0x1fbc0", 0x1FA64: "ldr x1, [x0, #0x28]", 0x1FA68: "b #0x1fbc0",
    })
    # One vector per group, selecting a qualifying revision with flag bit 0.
    verify(d, {
        0x1FBD8: "bl #0x382c2c", 0x382C2C: "adrp x1, #0x9ff000", 0x382C30: "add x1, x1, #0xd84",
        0x382C34: "ldr w2, [x1], #4", 0x382C38: "mov x19, x0", 0x382C48: "b #0x59fc",
        0x1FBF4: "ldr w15, [x20, #8]", 0x1FC10: "csel w14, w16, w14, eq", 0x1FC20: "ldr x16, [x20]",
        0x1FC24: "ldr x16, [x16, x13, lsl #3]", 0x1FC28: "ldr w17, [x16, #4]",
        0x1FC2C: "cmp w17, w14", 0x1FC30: "b.hi #0x1fc6c", 0x1FC38: "tbnz w0, #0, #0x1fc54",
        0x1FC68: "mov x9, x16", 0x1FCCC: "cbz x9, #0x1fd24", 0x1FCD4: "add x12, x9, #8",
        0x1FCD8: "add x13, x11, x11, lsl #2", 0x1FCDC: "add x13, x12, x13, lsl #2",
        0x1FCE4: "lsl w15, w14, #5", 0x1FCE8: "cmn w15, #0x20", 0x1FCEC: "b.eq #0x1fd24",
        0x1FCF0: "ldrb w15, [x9, #3]", 0x1FCF8: "b.hs #0x1fd24", 0x1FCFC: "ldr x15, [x19, #8]",
        0x1FD00: "sbfx w14, w14, #0, #0x1b", 0x1FD04: "ldur x16, [x13, #4]",
        0x1FD08: "ldur x13, [x13, #0xc]", 0x1FD0C: "ldr x17, [x15, w14, uxtw]",
        0x1FD14: "bic x16, x17, x16", 0x1FD18: "orr x13, x16, x13",
        0x1FD1C: "str x13, [x15, w14, uxtw]", 0x1FD24: "dsb sy",
    })


def display(d):
    for p, name in ((0x846F14, b"adisp-register-len"), (0x846F27, b"adisp-register"),
                    (0x846F36, b"service-node-match")):
        assert d[p:p+len(name)+1] == name+b"\0"
    for addr, fn in ((0x86B5A8, 0x180428), (0x875BB8, 0x258D68),
                     (0x875790, 0x2571C8), (0x8A2AA8, 0x28E634)):
        assert word(d, addr) == fn
    verify(d, {
        0x2832C8: "adrp x0, #0x846000", 0x2832D0: "add x0, x0, #0xf36", 0x2832E8: "bl #0x33b5ec",
        0x2832EC: "cbz w0, #0x28332c", 0x2832F4: "cbz w8, #0x28332c", 0x2832FC: "add x0, x0, #0xf27",
        0x283304: "bl #0x33b6d4", 0x283310: "add x0, x0, #0xf14", 0x283318: "bl #0x33b6d4",
        0x28331C: "cbz w20, #0x28332c", 0x283320: "cbz w0, #0x28332c",
        0x283324: "ldp x1, x2, [sp, #0x20]", 0x283328: "b #0x28339c", 0x28332C: "bl #0x33b4b4",
        0x283330: "cbz w0, #0x283380", 0x33B4E4: "mov x17, #0x118",
        0x33B4F0: "movk x16, #0x646, lsl #48", 0x33B4F8: "cbz w0, #0x33b52c",
        0x33B524: "cmp w0, #0x20", 0x33B528: "cset w0, ne", 0x180428: "ldrb w0, [x0, #0x99]",
        0x283380: "mov x1, #0x8000000", 0x283384: "movk x1, #3, lsl #32",
        0x283394: "mov w2, #0x2800000", 0x2833B4: "ldr x8, [x16, #0xb0]!",
        0x2833B8: "movk x16, #0xf71d, lsl #48", 0x2833BC: "blraa x8, x16",
        0x2833C0: "str x0, [x19, #0x6358]", 0x2833D8: "ldr x0, [x19, #0x6358]",
        0x28341C: "ldr x8, [x16, #0x20]!", 0x283420: "movk x16, #0xe704, lsl #48",
        0x283424: "blraa x8, x16", 0x2571C8: "ldr x0, [x0, #0x20]", 0x283428: "str x0, [x20]",
        0x283430: "str x20, [x19, #0x6380]", 0x28E634: "ldr x0, [x0, #0x6380]",
    })


def main():
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    path = "*/boot/*/usr/standalone/firmware/"
    ib = dcp_file(path+"iBoot.img4", expected_size=3108104, macho=False)
    tree = dcp_file(path+"devicetree.img4", expected_size=395072, macho=False)
    raw = dcp_file(path+"FUD/DCP.img4")
    assert hashlib.sha256(ib).hexdigest() == IBOOT_DIGEST
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    assert hashlib.sha256(tree).hexdigest() == TREE
    apertures(tree)
    key = descriptor(ib)
    sources(ib)
    d = raw[4096:]
    boot_fields(raw, d)
    display(d)

    offsets = []
    summary = []
    for kind, start, count, number, total, uniques in (
            (1, 0x1D37C0, 14, 3, 684, 41), (3, 0x1D3AF8, 11, 36, 1053, 51)):
        devices = rows(ib, start, count)
        variants = devices[key]
        assert len(set(variants.values())) == 1
        chosen = [a for a, _, _ in variants[0]]
        assert len(chosen) == number <= 42
        offsets.extend(chosen)
        superset = [a for revisions in devices.values()
                    for entries in revisions.values() for a, _, _ in entries]
        assert len(superset) == total and len(set(superset)) == uniques
        assert min(superset) == 0x50090 and max(superset) == 0x34A010
        assert all(DISP+0x2800000 <= CP+a and CP+a+8 <= CP+0x600000 for a in superset)
        summary.append({"type": kind, "display_key_12": number, "descriptors": count,
                        "all_revision_entries_before_capacity_check": total})
    assert len(set(offsets)) == 39
    assert [a for a in offsets if 0x50000 <= a < 0x54000] == [0x50090]
    print(json.dumps({
        "scope": "Built-in tables and default file mappings only. No live application inferred.",
        "groups": summary, "defaults": {"disp0_reg0": hex(DISP), "CpAd": hex(CP)},
        "type_1_and_3_write_overlap_with_default_display_window": False,
    }, indent=2))


if __name__ == "__main__":
    main()
