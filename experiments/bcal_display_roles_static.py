"""J604 26D5036l. From iBoot display roles to the BLM construction gate.

Only parses staged images. Never changes a role, executes firmware, or calls a
display service. A matching field in the file cannot demonstrate a live handoff.
"""
import hashlib
import json
import struct

from bcal_boot_order_static import (
    BLM, DIGEST, IBOOT_DIGEST, MAIN, SECONDARY, calls, cfg, code, dcp_file,
    mandatory, profiles, reachable, slot, verify, word,
)
from bcal_preset_led_static import LED
from bcal_registration_static import Function

ROLE = 0x9FFD10
SETUP = 0x31ED78


def role_fields(ib):
    modes = profiles(ib)
    vm, = struct.unpack_from("<Q", ib, 0x380)

    def ref(p):
        return struct.unpack_from("<Q", ib, p)[0] - vm

    assert ref(0x2EF058 + 0x28) == ref(0x2EF058 + 0x30) == 0x35F7A8
    assert ref(0x2EF058 + 0x38) == 0x35F7A8 + 3 * 0x890
    values = []
    for k in range(3):
        p = 0x235D18 + 0x890*k
        name = ib[ref(p + 0x6A8):ref(p + 0x6B8)]
        assert ref(p+0x6A8) == ref(p+0x6B0)
        assert name == (b"DispTarget604\0" if not k else b"DispTargetEXT\0")
        values.append(word(ib, p+0x6A0))
    assert values == [0x01000000, 0x03100101, 0x03100202]
    assert [k for k, m in enumerate(modes) if m[1]] == [0]
    # The early selector copies the entire retained descriptor. A later
    # instruction writes a compacted index to the separate 13-byte descriptor.
    verify(ib, {
        0xC6750: "adrp x20, #0x235000", 0xC6754: "add x20, x20, #0xd18",
        0xC675C: "adrp x24, #0x35f000", 0xC6760: "add x24, x24, #0x7a8",
        0xC6780: "cbz x22, #0xc67a8", 0xC6794: "ldrb w8, [x20, #0x6a1]", 0xC67A8: "mov w0, #0xb",
        0xC67AC: "bl #0x43b70", 0xC67B8: "mov w8, #0x890", 0xC67BC: "umull x8, w26, w8",
        0xC67C0: "adds x0, x8, x24", 0xC67E4: "mov x1, x20", 0xC67E8: "mov w2, #0x890",
        0xC67EC: "bl #0x12e190", 0xC681C: "mov w2, #0xd", 0xC6820: "bl #0x12e190",
        0xC6840: "str w8, [x9, #8]", 0xC6854: "add x20, x20, #0x890", 0xC686C: "adrp x0, #0x2ef000",
        0xC6870: "add x0, x0, #0x58", 0x38BF0: "mov x21, #0", 0x38C1C: "cmp x21, x8",
        0x38C20: "b.hs #0x38d94", 0x38CBC: "mov x0, x21", 0x38CC0: "bl #0x101e80",
        0x38D80: "add x21, x21, #1", 0x38D90: "b #0x38c1c", 0x101D4C: "bl #0xc6718",
        0x101E9C: "mov x20, x0", 0x101EA0: "bl #0x101d40", 0x101EC8: "ldr x8, [x21, #0x28]",
        0x101ECC: "mov w9, #0x890", 0x101ED0: "umull x23, w20, w9", 0x101ED4: "adds x1, x8, x23",
        0x101EE0: "mov w9, #0x418", 0x101EE4: "umull x8, w8, w9", 0x101EE8: "adrp x24, #0x362000",
        0x101EEC: "add x24, x24, #0xbf8", 0x101EF0: "adds x19, x8, x24",
        0x101F10: "str w20, [x19, #0x410]", 0x101F20: "ldr w8, [x1, #0x6a0]",
        0x101F24: "str w8, [x19, #0x3e8]", 0x101F28: "add x22, x19, #0xf0",
        0x101F30: "mov w2, #0x268", 0x101F34: "bl #0x12e190", 0x101F48: "adrp x16, #0x102000",
        0x101F4C: "add x16, x16, #0xe4", 0x101F5C: "stp x16, x8, [x19, #0xb0]",
        0x101F60: "stp x19, x24, [x19, #0xc0]", 0x101F6C: "adrp x9, #0x23c000",
        0x101F70: "add x9, x9, #0x8f8", 0x101F74: "stp x8, x9, [x19, #0xd0]",
    })
    # Direct, unsigned-offset scalar stores touching the runtime field in
    # the DCP preparation segment. Include other bases with that displacement.
    writes = []
    for k, (v,) in enumerate(struct.iter_unpack("<I", ib[0x100000:0x104000])):
        if v & 0x3FC00000 != 0x39000000:
            continue
        sz = 1 << (v >> 30)
        off = ((v >> 10) & 4095) * sz
        if off < 0x3EC and 0x3E8 < off + sz:
            writes.append(0x100000 + 4*k)
    assert writes == [0x101F24]
    assert calls(ib, [(0, 0x1D0000)], [0x1017A8, 0x101E80])[0] == {
        0x1017A8: [0x102190, 0x1024A8], 0x101E80: [0x38CC0]}
    # Both preparation paths reach the same role lookup. 0x102d48 is
    # the upper bound of [entry+0x358, entry+0x3e8), not another STR.
    verify(ib, {
        0x10215C: "tbz w19, #0, #0x102208", 0x102180: "bl #0x103f38", 0x102190: "bl #0x1017a8",
        0x10248C: "mov x0, x23", 0x102498: "ldr x3, [sp, #0x38]", 0x1024A8: "bl #0x1017a8",
        0x102D44: "add x22, x25, #0x358", 0x102D48: "add x23, x25, #0x3e8", 0x102D54: "mov x1, x22",
        0x102D58: "mov x2, x22", 0x102D5C: "mov x3, x23", 0x102D64: "bl #0x72bc",
        0x1017CC: "mov x25, x3", 0x1017D0: "mov x27, x2", 0x1017D4: "mov x28, x1",
        0x1017D8: "bl #0x103ebc", 0x103EBC: "mov x24, x0", 0x1017DC: "bl #0x1a3584",
        0x101800: "mov x0, x24", 0x101804: "mov x1, x28", 0x101808: "mov x2, x27",
        0x10180C: "mov x3, x25", 0x101810: "bl #0x103be8", 0x103BE8: "adrp x4, #0x23c000",
        0x103BEC: "add x4, x4, #0x8f8", 0x10182C: "mov x25, x0", 0x101834: "ldr w8, [x0, #0x410]",
        0x10183C: "mov w10, #0x890", 0x101840: "umull x8, w8, w10", 0x1018B4: "mov w23, #0x7049",
        0x1018B8: "movk w23, #0x6473, lsl #16", 0x1018D4: "add w4, w23, #0xb",
        0x1018DC: "bl #0x16381c", 0x1018E0: "tbz w0, #0, #0x101980",
        0x101928: "ldr x0, [x8, #0x6a8]", 0x10192C: "ldr x1, [x8, #0x6b0]",
        0x101930: "ldr x2, [x8, #0x6b8]", 0x101934: "ldr x3, [x8, #0x6c0]", 0x10195C: "bl #0x12de00",
        0x10198C: "mov w4, #0x6c65", 0x101990: "movk w4, #0x726f, lsl #16", 0x101994: "bl #0x16381c",
        0x101998: "tbz w0, #0, #0x1019b0", 0x10199C: "ldr w5, [x25, #0x3e8]",
        0x1019A0: "bl #0x103c74", 0x103C74: "mov x0, x24", 0x103C78: "mov x1, x20",
        0x103C7C: "mov x2, x21", 0x103C80: "mov x3, x22", 0x1019A4: "mov w4, #0x6c65",
        0x1019A8: "movk w4, #0x726f, lsl #16", 0x1019AC: "bl #0x163974",
    })
    flow = cfg(ib, 0x1017A8, 0x101D40)
    mandatory(flow, 0x1017A8, 0x1019AC, 0x101810, 0x10182C, 0x101994, 0x101998, 0x10199C)
    assert reachable(flow, 0x101998, 0x1019B0, omit=0x10199C)
    assert not reachable(flow, 0x10199C, 0x1019B0, omit=0x1019AC)
    # TAG -> exact-length check -> copy 4 bytes to the payload, preserving order.
    verify(ib, {
        0x16398C: "stur w5, [x29, #-4]", 0x16399C: "sub x6, x29, #4", 0x1639A0: "sub x7, x29, #4",
        0x1639A4: "mov w5, #4", 0x1639A8: "bl #0x163780", 0x16379C: "bl #0x163b88",
        0x1637A0: "tbz w0, #0, #0x1637f8", 0x163B88: "mov x19, x7", 0x163B8C: "mov x20, x6",
        0x163B90: "mov x21, x5", 0x163BB8: "b #0x16381c", 0x163854: "mov x22, x4",
        0x163860: "mov w23, #4", 0x1638E4: "ldr w8, [sp, #0x3c]", 0x1638E8: "cmp w8, w22",
        0x1638EC: "b.eq #0x163928", 0x163900: "bl #0x163b00", 0x163B0C: "ldr w8, [x0, #4]",
        0x163B10: "add x8, x0, x8", 0x163B14: "add x0, x8, #8", 0x1637B0: "bl #0x163b40",
        0x163B44: "add x22, x8, #8", 0x163B48: "mov w10, #4", 0x163B6C: "add x4, x8, #4",
        0x163B84: "b #0x12e624", 0x1637B4: "ldr w8, [sp, #0xc]", 0x1637B8: "cmp w8, w21",
        0x1637C0: "b.ne #0x1637fc", 0x1637D0: "mov w8, w21", 0x1637D4: "str x8, [sp]",
        0x1637E0: "mov x0, x22", 0x1637E8: "mov x4, x20", 0x1637EC: "mov x5, x19",
        0x1637F0: "bl #0x12e624", 0x12E64C: "mov x22, x0", 0x12E650: "ldr x24, [x29, #0x10]",
        0x12E664: "mov x23, x4", 0x12E6B0: "mov x0, x22", 0x12E6B4: "mov x1, x23",
        0x12E6B8: "mov x2, x24", 0x12E6BC: "bl #0x12e190", 0x12E288: "ldrb w6, [x1], #1",
        0x12E28C: "strb w6, [x3], #1",
    })
    return values

def field_list(raw):
    """Interpret one packed Mach-O section, matching iBoot's +8+length walk."""
    assert raw[:4] == b"\xcf\xfa\xed\xfe"
    pos = 32
    parts = []
    for _ in range(word(raw, 16)):
        cmd, size = struct.unpack_from("<II", raw, pos)
        if cmd == 0x19:
            for k in range(word(raw, pos+64)):
                p = pos + 72 + 80*k
                name, seg, addr, n, offset = struct.unpack_from("<16s16sQQI", raw, p)
                if name.rstrip(b"\0") == b"_rtk_patchbay":
                    assert seg.rstrip(b"\0") == b"__DATA"
                    parts.append((addr, n, offset))
        pos += size
    assert parts == [(0x9FF6CC, 0x75A, 0xA006CC)]
    start, n, at = parts[0]
    data = raw[at:at+n]
    tags = {}
    p = 0
    while p < n:
        key = data[p:p+4][::-1].decode("ascii")
        length = word(data, p+4)
        assert key not in tags and p + 8 + length <= n
        tags[key] = (start+p, length)
        p += 8+length
    assert len(tags) == 61 and p == n
    assert tags["role"] == (ROLE, 4) and word(raw, ROLE+4096+8) == 0
    assert tags["dspT"] == (0x9FFDE9, 32)
    assert tags["STG_"] == (0x9FFE1A, 4)
    return len(tags)


def gate(d):
    slot(d, 0x86B490, 0x118, 0x180428, 0x646)
    slot(d, 0x86B490, 0x130, 0x180404, 0xF03F)
    slot(d, MAIN, 0x38, SETUP, 0x24BF)
    slot(d, MAIN, 0xAD8, 0x26048C, 0x269E)
    slot(d, MAIN, 0x1258, 0x302DC0, 0xA54B)
    slot(d, SECONDARY, 0xD8, 0x25E0F4, 0x8A68)
    slot(d, SECONDARY, 0xE0, 0x301B88, 0x7C6B)
    slot(d, SECONDARY, 0x558, 0x3005A8, 0xE2A0)
    assert d.startswith(b"iomfb_ext_display\0", 0x841E35)
    assert d.startswith(b"enable_backlight_gated\0", 0x838DC7)
    # DISPLAY+0x4775 checks bits 25:24. MAIN+0x3f63 checks bits 15:8.
    verify(d, {
        0x183F34: "bl #0x17fbd8", 0x17FCC8: "adrp x1, #0x9ff000", 0x17FCCC: "add x1, x1, #0xd14",
        0x17FCD0: "ldr w2, [x1], #4", 0x17FCD4: "add x0, x19, #0x98", 0x17FCF0: "b #0x59fc",
        0x180404: "ldrb w8, [x0, #0x9b]", 0x180408: "and w0, w8, #3", 0x18040C: "ret",
        0x180428: "ldrb w0, [x0, #0x99]", 0x18042C: "ret", 0x28318C: "mov w8, #0x472c",
        0x283190: "add x23, x0, x8", 0x283198: "adrp x22, #0xb33000",
        0x28319C: "ldr x8, [x22, #0x6b0]", 0x2831A4: "ldr x0, [x8, #0x58]",
        0x2831B8: "ldr x8, [x16, #0x130]", 0x2831C4: "movk x17, #0xf03f, lsl #48",
        0x2831C8: "blraa x8, x17", 0x2831CC: "and w8, w0, #0xfffffffe", 0x2831D0: "cmp w8, #2",
        0x2831D4: "cset w8, eq", 0x2831D8: "strb w8, [x23, #0x42]",
        0x2831DC: "strb w8, [x23, #0x49]", 0x2838F8: "ldr x0, [x19, #0x6330]",
        0x283910: "ldr x8, [x16, #0x38]!", 0x283914: "movk x16, #0x24bf, lsl #48",
        0x283918: "blraa x8, x16", 0x28391C: "tbz w0, #0, #0x283b4c",
        0x283938: "ldr x8, [x16, #0x30]!", 0x283940: "blraa x8, x16", 0x33B4C4: "adrp x8, #0xb33000",
        0x33B4C8: "ldr x8, [x8, #0x6b0]", 0x33B4CC: "ldr x19, [x8, #0x58]",
        0x33B4E4: "mov x17, #0x118", 0x33B4F0: "movk x16, #0x646, lsl #48",
        0x33B4F4: "blraa x8, x16", 0x33B4F8: "cbz w0, #0x33b52c", 0x33B510: "mov x17, #0x118",
        0x33B51C: "movk x16, #0x646, lsl #48", 0x33B520: "blraa x8, x16", 0x33B524: "cmp w0, #0x20",
        0x33B528: "cset w0, ne", 0x33B534: "retab", 0x31EDA8: "mov w8, #0x3efd",
        0x31EDB0: "mov x19, x0", 0x31EDB4: "add x26, x0, x8", 0x31EDB8: "bl #0x33b4b4",
        0x31EDBC: "strb w0, [x26, #0x66]", 0x31EE0C: "ldr x8, [x16, #0xad8]",
        0x31EE1C: "movk x17, #0x269e, lsl #48", 0x31EE20: "blraa x8, x17",
        0x31EE30: "ldrb w9, [x26, #0x66]", 0x31EE38: "str w0, [sp, #0x68]",
        0x31EE68: "adrp x0, #0x841000", 0x31EE6C: "add x0, x0, #0xe35",
        0x26048C: "ldr x8, [x0, #0x90]", 0x260490: "mov w9, #0x4775", 0x260494: "add x8, x8, x9",
        0x260498: "ldrb w0, [x8]", 0x26049C: "ret", 0x31F12C: "str x26, [sp, #0x60]",
        0x31F670: "ldr x26, [sp, #0x60]", 0x31F758: "ldr x26, [sp, #0x60]",
        0x31F89C: "ldr x26, [sp, #0x60]", 0x333680: "mov w8, #0x3ce8", 0x333684: "add x0, x19, x8",
        0x333688: "mov w1, #0x148", 0x33368C: "bl #0x57c0", 0x320868: "ldrb w8, [x26, #0x66]",
        0x32086C: "ldr w9, [sp, #0x68]", 0x320878: "orr w8, w8, w9",
        0x32087C: "tbnz w8, #0, #0x321318", 0x320B84: "str x23, [x19, #0x3d20]",
        0x320FAC: "mov x17, #0x1258", 0x320FB8: "movk x16, #0xa54b, lsl #48",
        0x320FBC: "blraa x8, x16", 0x320FC0: "cmp w0, #1", 0x320FC4: "b.eq #0x320ff0",
        0x320FE4: "blraa x8, x16", 0x320FE8: "cmp w0, #2", 0x320FEC: "b.ne #0x32250c",
        0x322518: "mov x17, #0x1258", 0x322524: "movk x16, #0xa54b, lsl #48",
        0x322528: "blraa x8, x16", 0x32252C: "cmp w0, #3", 0x322530: "b.ne #0x32100c",
        0x32257C: "str x0, [x19, #0x3da0]", 0x3225D8: "b #0x321008", 0x32100C: "mov w0, #0xc8c8",
        0x321010: "movk w0, #2, lsl #16", 0x321014: "bl #0x2ae54", 0x32102C: "adrp x16, #0x87b000",
        0x321030: "add x16, x16, #0x3f8", 0x321034: "add x16, x16, #0x10",
        0x321048: "stp x16, xzr, [x0]", 0x3210EC: "str x0, [x19, #0x3d98]",
        0x321318: "ldrb w8, [x26, #0x66]", 0x32131C: "ldr w9, [sp, #0x68]",
        0x321320: "orr w8, w8, w9", 0x321324: "tbnz w8, #0, #0x321890",
        0x3238B4: "ldr x0, [x26, x20, lsl #3]", 0x3238B8: "cbz x0, #0x323908",
        0x3238D8: "blraa x8, x16",
    })
    slot(d, BLM, 0x10, 0x2D8468, 0x5B9F)
    verify(d, {
        0x3201B8: "mov w8, #0x3ce8", 0x3201BC: "add x8, x19, x8",
        0x3201F0: "stp x20, x8, [sp, #0x40]", 0x3233E8: "ldr x26, [sp, #0x48]",
        0x3238D0: "ldr x8, [x16, #0x10]!", 0x3238D4: "movk x16, #0x5b9f, lsl #48",
        0x32390C: "cmp x20, #0x29", 0x31EE48: "cmp w9, #1", 0x31EE4C: "b.ne #0x31ee88",
        0x31EE5C: "strb w9, [x8]", 0x31EE78: "bl #0x19fc0", 0x31EE84: "cbz w8, #0x324d6c",
        0x324D6C: "mov w0, wzr",
    })
    assert 0x3EFD + 0x66 == 0x3F63 == 0x10 + 0x3F53
    assert 0x472C + 0x49 == 0x4775
    assert 0x3CE8 + 8*22 == 0x3D98
    first = cfg(d, 0x283144, 0x2842F8)
    mandatory(first, 0x283144, 0x283940, 0x2831C8, 0x2831DC, 0x283918, 0x28391C)
    m = Function(d, SETUP, 0x32684C)
    e = m.graph
    assert m.origin(0x31EDBC, 0) == 0x31EDB8
    assert m.origin(0x31EE38, 0) == 0x31EE20
    assert m.origin(0x31F12C, 26) == m.origin(0x31EDBC, 26) == 0x31EDB4
    assert m.origin(0x32087C, 8) == 0x320878
    assert m.origin(0x320878, 8) == 0x320868 and m.origin(0x320878, 9) == 0x32086C
    # Resolve all direct reaching definitions of x26, including stack reloads.
    todo, seen, origins = [0x320868], set(), set()
    while todo:
        q = todo.pop()
        if q in seen:
            continue
        seen.add(q)
        assert m.pred[q]
        for p in m.pred[q]:
            if 26 in m.writes[p]:
                origins.add(p)
            else:
                todo.append(p)
    assert origins == {0x31EDB4, 0x31F670, 0x31F758, 0x31F89C}
    for pc in origins - {0x31EDB4}:
        mandatory(e, SETUP, pc, 0x31F12C)
    mandatory(e, SETUP, 0x3210EC, 0x31EDBC, 0x31EE38, 0x320868, 0x32087C, 0x321014)
    for p in (0x320B84, 0x3210EC, 0x32257C):
        assert reachable(e, 0x320880, p)
        assert not reachable(e, 0x321318, p)
    mandatory(e, 0x320880, 0x321318, 0x321014, 0x3210EC)
    assert reachable(e, 0x321318, 0x3238B4)  # later common initialization still reachable
    # The 44-row alternative has the opposite polarity to the same high-bit test.
    verify(d, {
        0x2D84D4: "mov x17, #0x558", 0x2D8504: "movk x16, #0xe2a0, lsl #48",
        0x2D8508: "blraa x9, x16", 0x2D8514: "strb w0, [x22]", 0x2D851C: "str x22, [x19, #0xb8]",
        0x3005B4: "adrp x8, #0xb33000", 0x3005B8: "ldr x8, [x8, #0x6b0]",
        0x3005BC: "ldr x0, [x8, #0x58]", 0x3005D0: "mov x17, #0x130",
        0x3005DC: "movk x16, #0xf03f, lsl #48", 0x3005E0: "blraa x8, x16",
        0x3005E4: "and w8, w0, #0xfffffffe", 0x3005EC: "cmp w8, #2", 0x3005F0: "cset w0, ne",
        0x2CF1B0: "tbz w8, #0, #0x2cf3b0", 0x2CF1B8: "ldr x22, [x19, #0xb8]",
        0x2CF1E0: "ldrb w8, [x22]", 0x2CF1E4: "cmp w8, #1", 0x2CF1E8: "b.ne #0x2cf240",
        0x2CF28C: "adrp x23, #0x3fe000", 0x2CF294: "add x23, x23, #0x7f8", 0x2CF340: "bl #0x33e2bc",
        0x2CF3B8: "bl #0x2c8214", 0x2C8294: "ldrb w8, [x0, #0x1d0]",
    })


def resume(d):
    slot(d, BLM, 0x48, 0x2CEFBC, 0x1151)
    slot(d, LED, 0x48, 0x2E6814, 0x1151)
    slot(d, BLM, 0x40, 0x2CF178, 0x4E2C)
    verify(d, {
        0x301B88: "mov w8, #0x3f53", 0x301B8C: "add x8, x0, x8", 0x301B90: "ldrb w0, [x8]",
        0x301B94: "ret", 0x25E118: "ldr x8, [x16, #0xe0]!", 0x25E11C: "movk x16, #0x7c6b, lsl #48",
        0x25E120: "blraa x8, x16", 0x25E124: "tbz w0, #0, #0x25e138", 0x25E12C: "mov w0, #1",
        0x25E138: "ldr x16, [x19, #-0x10]!", 0x25E14C: "mov x17, #0xad8",
        0x25E164: "movk x16, #0x269e, lsl #48", 0x25E168: "braa x1, x16",
        0x27FF40: "mov w8, #0x4775", 0x27FF44: "add x8, x0, x8", 0x27FF48: "ldrb w8, [x8]",
        0x27FF4C: "tbnz w8, #0, #0x2803f4", 0x27FF90: "adrp x23, #0x838000",
        0x27FFA0: "add x23, x23, #0xdc7", 0x280408: "retab", 0x3331A0: "ldr x8, [x16, #0x48]!",
        0x3331A8: "blraa x8, x16", 0x3331AC: "tbz w0, #0, #0x33344c",
        0x333234: "ldrb w8, [x19, #0x268]", 0x33323C: "and w25, w8, w0", 0x333250: "and w2, w25, #1",
        0x333260: "ldr x8, [x16, #0x40]!", 0x333268: "blraa x8, x16",
        0x33326C: "tbz w0, #0, #0x333478", 0x2CEFDC: "ldr x0, [x0, #8]",
        0x2CEFF0: "ldr x8, [x16, #0xd8]!", 0x2CEFF4: "movk x16, #0x8a68, lsl #48",
        0x2CEFF8: "blraa x8, x16", 0x2CEFFC: "tbnz w0, #0, #0x2cf0d4", 0x2CF004: "bl #0x2c68c0",
        0x2CF008: "cbz w0, #0x2cf0d4", 0x2CF020: "strb wzr, [x19, #0xc0]", 0x2CF0D4: "mov w19, #1",
        0x2CF0DC: "mov w0, w19", 0x2CF0F0: "retab", 0x2E6848: "ldr x8, [x16, #0xd8]!",
        0x2E684C: "movk x16, #0x8a68, lsl #48", 0x2E6850: "blraa x8, x16",
        0x2E6854: "tbnz w0, #0, #0x2e6a18", 0x2E6A24: "mov w0, #1", 0x2E6A2C: "retab",
        0x2CF194: "mov w21, w2", 0x2CF1A0: "bl #0x2c68c0", 0x2CF1A4: "cbz w0, #0x2cf3ec",
        0x2CF1A8: "tbnz w21, #0, #0x2cf3ec", 0x2CF3B8: "bl #0x2c8214",
        0x2CF3C4: "tbnz w8, #1, #0x2cf46c", 0x2CF474: "bl #0x2c8da0",
    })
    prepare = cfg(d, 0x2CEFBC, 0x2CF178)
    assert reachable(prepare, 0x2CEFFC, 0x2CF0F0, omit=0x2CF020)
    assert not reachable(prepare, 0x2CF0D4, 0x2CF020)
    power = cfg(d, 0x332D4C, 0x333640)
    mandatory(power, 0x332D4C, 0x333268, 0x333234, 0x33323C, 0x333250)
    assert reachable(power, 0x3331AC, 0x333268)
    work = cfg(d, 0x2CF178, 0x2CF4B0)
    mandatory(work, 0x2CF178, 0x2CF474, 0x2CF1A0, 0x2CF1A8, 0x2CF3B8)
    assert not reachable(work, 0x2CF3EC, 0x2CF474)


def main():
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    ib = dcp_file("*/boot/*/usr/standalone/firmware/iBoot.img4", expected_size=3108104, macho=False)
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(ib).hexdigest() == IBOOT_DIGEST
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    values = role_fields(ib)
    d = raw[4096:]
    count = field_list(raw)
    gate(d)
    resume(d)
    print(json.dumps({
        "scope": "static descriptors only, no live roles or table state read",
        "patchbay_entries": count,
        "role_words": [f"0x{v:08x}" for v in values],
        "bits_25_24": [v >> 24 & 3 for v in values],
        "bits_15_8": [v >> 8 & 255 for v in values],
        "BLM_construction_gate": "0x32087c",
        "first_pass_skip_target": "0x2cf0d4",
        "second_pass_validity_read": "0x2c8294",
    }, indent=2))


if __name__ == "__main__":
    main()
