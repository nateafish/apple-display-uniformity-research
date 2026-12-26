"""J604 26D5036l: distinguish two system-type inputs, PCC mode and BCAL.

Inspect the control flow of staged DCP and the primary iBoot role. Do not set
a boot argument, run the firmware, access a display or simulate any state.
"""
import hashlib
import json

from bcal_boot_order_static import (
    BLM, DIGEST, DISPLAY, IBOOT_DIGEST, MAIN, SECONDARY, cfg, code, dcp_file,
    mandatory, reachable, slot, verify,
)
from bcal_display_roles_static import role_fields
from pza_boot_host import name_rows


def system_type(d, role):
    slot(d, DISPLAY, 0x890, 0x28E668, 0xD9CD)
    slot(d, MAIN, 0x28, 0x333640, 0xC3AF)
    slot(d, 0x86B490, 0x128, 0x180410, 0x8C5A)
    assert d.startswith(b"iomfb_system_type\0", 0x837F2F)
    assert ((role >> 16) & 15) == 0
    verify(d, {
        0x337010: "ldr x0, [x19, #0x90]", 0x33702C: "ldr x8, [x16, #0x890]",
        0x337038: "movk x17, #0xd9cd, lsl #48", 0x33703C: "blraa x8, x17", 0x28E684: "mov x19, x0",
        0x28E8BC: "mov w8, #0x6b80", 0x28E8F0: "add x23, x19, x8", 0x28E914: "str wzr, [x23]",
        0x28E918: "bl #0x33b420", 0x28E920: "cbz w0, #0x28e9dc", 0x28E924: "adrp x0, #0x837000",
        0x28E928: "add x0, x0, #0xf2f", 0x28E934: "bl #0x19fc0", 0x28E938: "cbz w0, #0x28e9dc",
        0x28E93C: "ldr w8, [sp, #8]", 0x28E95C: "str w8, [x23]", 0x28E968: "b #0x28ea50",
        0x28E9E0: "ldrb w8, [x8, #0x384]", 0x28E9E4: "tbz w8, #0, #0x28ea14",
        0x28E9E8: "mov w0, #0x3233", 0x28E9F8: "movk w0, #0x4431, lsl #16", 0x28EA00: "bl #0x1a2724",
        0x28EA04: "ldrb w8, [sp, #0xc]", 0x28EA08: "cmp w8, #1", 0x28EA0C: "b.eq #0x28ea48",
        0x28EA18: "ldr x0, [x8, #0x58]", 0x28EA2C: "mov x17, #0x128",
        0x28EA38: "movk x16, #0x8c5a, lsl #48", 0x28EA3C: "blraa x8, x16", 0x28EA40: "cmp w0, #1",
        0x28EA44: "b.ne #0x28ea50", 0x28EA48: "mov w8, #2", 0x28EA4C: "str w8, [x23]",
        0x180410: "ldrh w8, [x0, #0x9a]", 0x180414: "and w0, w8, #0xf",
        0x28ED50: "ldr x0, [x19, #0x6330]", 0x28ED5C: "mov x1, x19",
        0x28ED6C: "ldr x8, [x16, #0x28]!", 0x28ED70: "movk x16, #0xc3af, lsl #48",
        0x28ED74: "blraa x8, x16", 0x33367C: "bl #0x273510", 0x273528: "mov x19, x0",
        0x273530: "str x1, [x0, #0x90]", 0x2738D8: "strb wzr, [x19, #0x3f0]",
        0x2738DC: "bl #0x33b420", 0x2738E0: "cbz w0, #0x273910", 0x2738E4: "adrp x0, #0x837000",
        0x2738E8: "add x0, x0, #0xf2f", 0x2738F4: "bl #0x19fc0", 0x2738F8: "cbz w0, #0x273910",
        0x2738FC: "ldr w8, [sp, #8]", 0x273900: "cmp w8, #2", 0x273904: "b.ne #0x273910",
        0x273908: "mov w8, #1", 0x27390C: "strb w8, [x19, #0x3f0]",
    })
    outer = cfg(d, 0x28E668, 0x28F17C)
    mandatory(outer, 0x28E668, 0x28ED74, 0x28E914, 0x28E918, 0x28EA50, 0x28ED5C)
    inner = cfg(d, 0x273510, 0x2739A0)
    mandatory(inner, 0x273510, 0x273910, 0x273530, 0x2738D8, 0x2738DC)
    assert reachable(outer, 0x28E9DC, 0x28ED74, omit=0x28E95C)
    assert reachable(inner, 0x2738D8, 0x273910, omit=0x27390C)


def pcc(d):
    slot(d, MAIN, 0x11A0, 0x3034D8, 0x6FD4)
    slot(d, SECONDARY, 0x168, 0x3019B8, 0x336E)
    slot(d, MAIN, 0x1250, 0x2FDA78, 0xAEB2)
    slot(d, MAIN, 0x1258, 0x302DC0, 0xA54B)
    slot(d, SECONDARY, 0x7C8, 0x2FDB50, 0x6B9A)
    assert d.startswith(b"twod-backlight\0", 0x75ADE6)
    assert d.startswith(b"iomfb_pcc2d_mode\0", 0x84562B)
    verify(d, {
        0x31F0A4: "mov w9, #0x3c68", 0x31F0A8: "add x25, x19, x9",
        0x31F10C: "add x8, x19, #0x16, lsl #12", 0x31F110: "add x0, x25, #4",
        0x31F114: "mov w1, #0x70", 0x31F118: "add x22, x8, #0x1f8", 0x31F11C: "bl #0x57c0",
        0x31F19C: "adrp x1, #0x75a000", 0x31F1A4: "add x1, x1, #0xde6", 0x31F1B8: "bl #0x18b4d8",
        0x31F1BC: "cbz x0, #0x31fa20", 0x31F1D8: "mov w8, #1", 0x31F1E0: "sturb w8, [x25, #4]",
        0x3019B8: "ldrb w8, [x0, #0x3e0]", 0x3019C0: "ldr x8, [x0, #0x80]",
        0x3019E0: "mov w8, #0x3c5c", 0x3034D8: "ldrb w8, [x0, #0x3f0]",
        0x3034DC: "tbnz w8, #0, #0x303500", 0x3034E0: "ldr x8, [x0, #0x90]",
        0x3034E4: "mov w9, #0x6b80", 0x3034E8: "add x8, x8, x9", 0x3034EC: "ldr w8, [x8]",
        0x3034F0: "cmp w8, #2", 0x3034F4: "b.ne #0x303500", 0x3034F8: "mov w8, wzr",
        0x3034FC: "b #0x30350c", 0x303500: "mov w8, #0x3c6c", 0x303504: "add x8, x0, x8",
        0x303508: "ldrb w8, [x8]", 0x30350C: "and w0, w8, #1", 0x31FA34: "mov x17, #0x11a0",
        0x31FA40: "movk x16, #0x6fd4, lsl #48", 0x31FA44: "blraa x8, x16",
        0x31FA48: "cbz w0, #0x31fa64", 0x31FA4C: "ldr x8, [x19, #0x90]", 0x31FA50: "mov w9, #0x6b80",
        0x31FA54: "add x8, x8, x9", 0x31FA58: "ldr w8, [x8]", 0x31FA5C: "cmp w8, #2",
        0x31FA60: "b.ne #0x31fa6c", 0x31FA64: "mov w8, #1", 0x31FA68: "b #0x31fa70",
        0x31FA6C: "mov w8, #3", 0x31FA74: "str w8, [x22, #0xdb0]", 0x31FA80: "mov x17, #0x1250",
        0x31FA8C: "movk x16, #0xaeb2, lsl #48", 0x31FA90: "blraa x8, x16",
        0x2FDA94: "add x19, x0, #0x16, lsl #12", 0x2FDAA4: "mov x17, #0x11a0",
        0x2FDAB4: "blraa x8, x16", 0x2FDAB8: "cbz w0, #0x2fdafc", 0x2FDAC0: "cbz w0, #0x2fdafc",
        0x2FDAC4: "adrp x0, #0x845000", 0x2FDAC8: "add x0, x0, #0x62b", 0x2FDAD4: "bl #0x19fc0",
        0x2FDAD8: "cbz w0, #0x2fdafc", 0x2FDAE0: "cbz w8, #0x2fdb40", 0x2FDAE4: "cmp w8, #1",
        0x2FDAE8: "b.eq #0x2fdb38", 0x2FDAEC: "cmp w8, #2", 0x2FDAF0: "b.ne #0x2fdb48",
        0x2FDAF4: "mov w8, #3", 0x2FDAF8: "b #0x2fdb00", 0x2FDAFC: "ldr w8, [x19, #0xfa8]",
        0x2FDB00: "str w8, [x19, #0xfa4]", 0x2FDB38: "mov w8, #2", 0x2FDB40: "mov w8, #1",
        0x2FDB48: "ldr w8, [x19, #0xfa4]", 0x302DC0: "add x8, x0, #0x16, lsl #12",
        0x302DC4: "add x8, x8, #0xfa4", 0x302DC8: "ldr w0, [x8]",
        0x2FDB50: "add x8, x0, #0x16, lsl #12", 0x2FDB54: "add x8, x8, #0xf94",
        0x2FDB58: "ldr w0, [x8]",
    })
    assert 0x16000 + 0x1F8 + 0xDB0 == 0x16FA8 and 0x10 + 0x16F94 == 0x16FA4
    assert not any("x22" in s or "w22" in s for _, s in code(d, 0x31F11C, 0x31FA74).values())
    a = list(code(d, 0x3019B8, 0x3019F4).values())
    b = list(code(d, 0x3034D8, 0x303514).values())
    for i, ((op, args), (op2, args2)) in enumerate(zip(a, b, strict=True)):
        assert op == op2
        if i in (0, 2, 10):
            assert int(args2.split("#")[-1].rstrip("]"), 0) - int(args.split("#")[-1].rstrip("]"), 0) == 16
        elif op.startswith("b") or op == "tbnz":
            assert int(args2.split("#")[-1], 0) - int(args.split("#")[-1], 0) == 0x3034D8 - 0x3019B8
        else:
            assert args == args2


def construction(d):
    slot(d, 0x87C5C8, 0xE8, 0x2E0178, 0xB88E)
    slot(d, 0x87D2B8, 0x108, 0x2E38DC, 0x8A7)
    slot(d, BLM, 0x38, 0x2CF954, 0xE074)
    assert b"UPBlock_PCC2DLTM_v1" in d[0x83F551:0x83F5A1]
    assert d.startswith(b"2DBL system. ODBLC will not be created", 0x841F4D)
    verify(d, {
        0x320EE0: "blraa x9, x17", 0x320EE8: "cbz w0, #0x320f14", 0x320F10: "b #0x320fa0",
        0x320F9C: "str x23, [x19, #0x3d90]", 0x320FAC: "mov x17, #0x1258",
        0x320FB8: "movk x16, #0xa54b, lsl #48", 0x320FC0: "cmp w0, #1", 0x320FC4: "b.eq #0x320ff0",
        0x320FE0: "movk x16, #0xa54b, lsl #48", 0x320FE8: "cmp w0, #2", 0x320FEC: "b.ne #0x32250c",
        0x320FF0: "mov w0, #0x9c48", 0x321000: "bl #0x2e328c", 0x321004: "mov w8, #0x3d88",
        0x321008: "str x23, [x19, x8]", 0x322524: "movk x16, #0xa54b, lsl #48",
        0x32252C: "cmp w0, #3", 0x322530: "b.ne #0x32100c", 0x322540: "bl #0x2e328c",
        0x322544: "str x0, [x19, #0x3d88]", 0x32255C: "adrp x16, #0x87d000",
        0x322560: "add x16, x16, #0x2a8", 0x322564: "add x16, x16, #0x10",
        0x32257C: "str x0, [x19, #0x3da0]", 0x3225D4: "mov w8, #0x3da8", 0x3225D8: "b #0x321008",
        0x2E329C: "adrp x16, #0x87c000", 0x2E32A0: "add x16, x16, #0x5b8",
        0x2E32A4: "add x16, x16, #0x10", 0x2E32B8: "stp x16, xzr, [x0]",
        0x2E02B0: "adrp x8, #0x83f000", 0x2E02B4: "add x8, x8, #0x551", 0x321014: "bl #0x2ae54",
        0x32102C: "adrp x16, #0x87b000", 0x321030: "add x16, x16, #0x3f8",
        0x321034: "add x16, x16, #0x10", 0x321048: "stp x16, xzr, [x0]",
        0x3210EC: "str x0, [x19, #0x3d98]", 0x3239BC: "bl #0x1b5cd4",
        0x3239C0: "str x0, [x19, #0x158]", 0x3239F4: "bl #0x1b5cd4",
        0x3239F8: "str x0, [x19, #0x1c0]", 0x324F5C: "ldr x0, [x19, #0x3d98]",
        0x324F64: "bl #0x2c68c0", 0x324F68: "cbz w0, #0x325100", 0x324F70: "ldr x22, [x19, #0x3f30]",
        0x324F78: "str x22, [x8, #0x68]", 0x325100: "ldr x8, [x19, #0x3d88]",
        0x325104: "cbz x8, #0x325208", 0x325108: "ldr x8, [x19, #0x90]", 0x32510C: "mov w9, #0x6b80",
        0x325114: "ldr w8, [x8]", 0x325118: "cmp w8, #2", 0x32511C: "b.eq #0x325208",
        0x32517C: "bl #0x2b3a50", 0x325180: "str x0, [x19, #0x3f48]",
        0x3251D4: "ldr x8, [x19, #0x3d88]", 0x3251D8: "ldr x0, [x19, #0x3f48]",
        0x3251DC: "str x0, [x8, #0x70]", 0x325334: "ldr x0, [x21, x20, lsl #3]",
        0x32534C: "ldr x8, [x16, #0x38]!", 0x325358: "blraa x8, x16",
        0x2CF978: "add x8, x0, #0x27, lsl #12", 0x2CF980: "add x21, x8, #0xf7d",
        0x2CF99C: "mov x17, #0x7c8", 0x2CF9A8: "movk x16, #0x6b9a, lsl #48",
        0x2CF9AC: "blraa x8, x16", 0x2CF9B0: "cmp w0, #3", 0x2CF9B4: "b.eq #0x2cf9dc",
        0x2CF9B8: "cmp w0, #2", 0x2CF9BC: "b.eq #0x2cf9d4", 0x2CF9C0: "cmp w0, #1",
        0x2CF9C4: "b.ne #0x2cfa5c", 0x2CF9C8: "mov w8, #1", 0x2CF9CC: "strb w8, [x21]",
        0x2CF9D4: "strb wzr, [x21]", 0x2CF9F8: "bl #0x19fc0", 0x2CFA14: "strb w8, [x21]",
        0x2CFA58: "bl #0x21dbfc", 0x2CFA5C: "ldr x0, [x19, #8]", 0x2CFA84: "blraa x8, x16",
        0x2CFA88: "cbz x0, #0x2d0498", 0x2CFB10: "adrp x16, #0x2d7000",
        0x2CFB14: "add x16, x16, #0xc4c", 0x2CFB1C: "stp xzr, x16, [x21, #0x40]",
        0x2CFB28: "bl #0x1dc618",
    })
    e = cfg(d, 0x31ED78, 0x326854)
    mandatory(e, 0x31ED78, 0x3210EC, 0x31F11C, 0x31FA44, 0x31FA74, 0x31FA90, 0x320EE0, 0x320FBC, 0x321014)
    for path in (0x320FF0, 0x322534):
        mandatory(e, path, 0x3210EC, 0x321008, 0x32100C)
    mandatory(e, 0x3210EC, 0x325358, 0x3239C0, 0x3239F8, 0x324F5C, 0x325208, 0x325330)
    assert reachable(e, 0x324F78, 0x32511C)
    assert reachable(e, 0x32511C, 0x325358, omit=0x325180)
    assert reachable(e, 0x325180, 0x325358)
    reg = cfg(d, 0x2CF954, 0x2CFB2C)
    for path in (0x2CF9C8, 0x2CF9D4, 0x2CF9DC):
        mandatory(reg, path, 0x2CFB28, 0x2CFA5C, 0x2CFA88)


def reload(d):
    slot(d, BLM, 0x40, 0x2CF178, 0x4E2C)
    slot(d, SECONDARY, 0x470, 0x25D7C4, 0x262D)
    assert name_rows(d)[206]["property"] == "DisableBConBoot"
    verify(d, {
        0x333030: "mov w25, #0xd800", 0x333038: "mov x17, #0x11a0",
        0x333044: "movk w25, #0x14, lsl #16", 0x333048: "movk x16, #0x6fd4, lsl #48",
        0x33304C: "blraa x8, x16", 0x33305C: "add w8, w8, w25", 0x333060: "add w1, w8, #0x408",
        0x333068: "str w0, [x9, w8, uxtw]", 0x33309C: "mov x17, #0x11a0", 0x3330AC: "blraa x8, x16",
        0x3330B0: "cbz w0, #0x333118", 0x3330C0: "mov x17, #0x1258",
        0x3330CC: "movk x16, #0xa54b, lsl #48", 0x3330D0: "blraa x8, x16", 0x3330D8: "cmp w0, #3",
        0x3330E0: "add w8, w25, w8", 0x3330E4: "cset w2, eq", 0x3330E8: "add w1, w8, #0x40c",
        0x3330F0: "str w2, [x9, w8, uxtw]", 0x333230: "blraa x8, x16",
        0x333234: "ldrb w8, [x19, #0x268]", 0x33323C: "and w25, w8, w0",
        0x333240: "ldr x0, [x26, x27, lsl #3]", 0x333250: "and w2, w25, #1",
        0x333260: "ldr x8, [x16, #0x40]!", 0x333268: "blraa x8, x16", 0x2CF194: "mov w21, w2",
        0x2CF1A0: "bl #0x2c68c0", 0x2CF1A4: "cbz w0, #0x2cf3ec", 0x2CF1A8: "tbnz w21, #0, #0x2cf3ec",
        0x2CF3B8: "bl #0x2c8214", 0x2CF3C4: "tbnz w8, #1, #0x2cf46c",
        0x2CF468: "tbz w8, #1, #0x2cf3c8", 0x2CF474: "bl #0x2c8da0",
        0x2CA824: "movk x17, #0x6b9a, lsl #48", 0x2CA830: "mov w22, w0", 0x2CA884: "bl #0x2cb150",
        0x2CA92C: "ldrb w8, [x8]", 0x2CA930: "cmp w22, #2", 0x2CA934: "cset w9, eq",
        0x2CA938: "orr w8, w8, w20", 0x2CA93C: "orr w8, w8, w9", 0x2CA940: "tbz w8, #0, #0x2ca984",
        0x2CB27C: "bl #0x2c68c0", 0x2CB280: "cbz w0, #0x2cb2dc", 0x2CB28C: "bl #0x2cb678",
        0x2CB320: "blraa x8, x16", 0x2CB328: "strb w19, [x20, #0xc0]",
        0x2CB6BC: "ldrb w8, [x0, #0x1d0]", 0x2CB6C0: "cmp w8, #1", 0x2CB6C4: "b.ne #0x2cb6d8",
        0x2CB8B0: "add x9, x20, #0x27, lsl #12", 0x2CB8B4: "add x21, x9, #0xf7d",
        0x2CB8C8: "mov x17, #0x470", 0x2CB8D4: "movk x16, #0x262d, lsl #48",
        0x2CB8D8: "blraa x8, x16", 0x25D7C4: "ldr x8, [x0, #0x80]", 0x25D7C8: "mov w9, #0x6b80",
        0x25D7CC: "add x8, x8, x9", 0x25D7D0: "ldr w0, [x8]", 0x2CB8DC: "cmp w0, #2",
        0x2CB8E0: "b.ne #0x2cb8ec", 0x2CB8E4: "mov w22, #1", 0x2CB8E8: "b #0x2cb930",
        0x2CB918: "mov w1, #0xce", 0x2CB91C: "bl #0x1dda70", 0x2CB920: "mov w8, #1",
        0x2CB924: "cmp w0, #0", 0x2CB928: "movk w8, #3, lsl #16", 0x2CB92C: "csinc w22, w8, wzr, eq",
        0x2CB960: "orr w8, w22, #0x40000", 0x2CB968: "csel w22, w8, w22, ne",
        0x2CB96C: "ldrb w8, [x21]", 0x2CB970: "and w9, w22, #0xffff03ff",
        0x2CB978: "orr w21, w9, w8, lsl #14", 0x2CBA7C: "orr w23, w22, w21",
        0x2CBBF8: "add w1, w10, #0xc34", 0x2CBC00: "str w23, [x9, w10, uxtw]",
    })
    e = cfg(d, 0x332D4C, 0x333640)
    mandatory(e, 0x332D4C, 0x333268, 0x333068, 0x3330AC, 0x333230)
    mandatory(e, 0x3330B4, 0x333268, 0x3330F0, 0x333118)
    assert reachable(e, 0x3330B0, 0x333268, omit=0x3330F0)
    static = cfg(d, 0x2CF178, 0x2CF490)
    mandatory(static, 0x2CF178, 0x2CF474, 0x2CF1A0, 0x2CF1A8, 0x2CF3B8)
    enable = cfg(d, 0x2CA6A4, 0x2CB150)
    mandatory(enable, 0x2CA6A4, 0x2CA940, 0x2CA824, 0x2CA884, 0x2CA8C0)
    shared = cfg(d, 0x2CB678, 0x2CBC04)
    mandatory(shared, 0x2CB678, 0x2CBC00, 0x2CB6BC, 0x2CB8D8, 0x2CB96C, 0x2CBA7C)
    assert reachable(shared, 0x2CB8E4, 0x2CBC00, omit=0x2CB91C)


def main():
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    ib = dcp_file("*/boot/*/usr/standalone/firmware/iBoot.img4", expected_size=3108104, macho=False)
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(ib).hexdigest() == IBOOT_DIGEST
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    d = raw[4096:]
    system_type(d, role_fields(ib)[0])
    pcc(d)
    construction(d)
    reload(d)
    print(json.dumps({
        "scope": "J604 26D5036l static, no indication of active mode",
        "role_19_16_in_primary_template": 0,
        "system_type_and_explicit_2": ["DISPLAY+0x6b80", "MAIN+0x3f0"],
        "fallback_and_selected_PCC": ["MAIN+0x16fa8", "MAIN+0x16fa4"],
        "BLM_registration_merge": "0x2cfa5c",
        "power_stream_offsets": ["0x14dc08", "0x14dc0c"],
        "system_type_2_skips": ["LTM resource at 0x325180", "attribute 206 at 0x2cb91c"],
        "BCAL_selection": "BLM+0x1d0 still read in basic and M3 configurations",
    }, indent=2))


if __name__ == "__main__":
    main()
