"""J604 26D5036l DCP: VDCL and ADCL resource handling and cached refresh.

Local static analysis only. No execution or emulation of firmware and no
access to live properties, endpoints, calibration data or hardware.
"""
import hashlib
import json
import struct

from bcal_boot_order_static import (
    BLM, MAIN, SECONDARY, SERVICE, cfg, mandatory, reachable, slot,
)
from bcal_direction import dcp_file
from pza_timing_override import code, verify, word
from pza_write_window_static import DIGEST


def jump(d, table, base, idx):
    return base + struct.unpack_from("<i", d, table + 4*idx)[0]


def ordered_request(d):
    assert jump(d, 0x33981C, 0x3392C8, 31) == 0x339650
    # 24-byte request records to 20-byte internal records. No permutation.
    # The success status covers the batch, even when no instance matched.
    verify(d, {
        0x339650: "cmp x25, #0x18", 0x339674: "bl #0x339a8c", 0x339678: "b #0x3397cc",
        0x3397CC: "mov w22, w0", 0x3397D0: "b #0x3391a0", 0x3391A0: "ldr x8, [sp, #0x10]",
        0x3391AC: "stp x21, x8, [sp, #0x18]", 0x3391C8: "ldr x9, [x16, #0x100]",
        0x3391D4: "mov w2, w22", 0x3391EC: "movk x17, #0xcc9b, lsl #48", 0x3391F0: "blraa x9, x17",
        0x339AE4: "str xzr, [x21]", 0x339AE8: "ldr w21, [x23, #0x14]", 0x339B58: "mov x8, xzr",
        0x339B60: "add x9, x23, #0x18", 0x339B64: "mov w10, #1", 0x339B68: "add x12, x8, x8, lsl #1",
        0x339B6C: "add x13, x8, x8, lsl #2", 0x339B70: "add x14, x9, x12, lsl #3",
        0x339B74: "add x12, x22, x13, lsl #2", 0x339B80: "cmp w13, #1", 0x339B84: "b.ne #0x339b90",
        0x339B88: "ldr w13, [x14, #4]", 0x339B94: "str w13, [x12, #4]",
        0x339BA4: "ldr x15, [x14, #8]", 0x339BB0: "str x15, [x12, #8]",
        0x339BC0: "ldr x14, [x14, #0x10]", 0x339BC4: "lsr x15, x14, #0x20",
        0x339BC8: "cbz x15, #0x339be0", 0x339BE0: "add x8, x8, #1",
        0x339BE4: "str w14, [x12, #0x10]", 0x339BE8: "subs x11, x11, #1", 0x339BEC: "b.ne #0x339b68",
        0x339BF4: "mov x2, x22", 0x339BF8: "mov w3, w21", 0x339BFC: "bl #0x1af090",
        0x339C00: "mov w20, w0", 0x339C0C: "cmp w20, #0", 0x339C10: "csel w19, wzr, w19, ne",
        0x339C18: "mov w0, w19", 0x1AF0B4: "mov x19, x2", 0x1AF0D0: "cbz w9, #0x1af114",
        0x1AF104: "b.eq #0x1af148", 0x1AF110: "b.ne #0x1af0e0", 0x1AF11C: "adrp x3, #0x825000",
        0x1AF12C: "add x3, x3, #0x951", 0x1AF140: "mov w0, #1", 0x1AF144: "b #0x1af1f0",
        0x1AF150: "mov w23, w3", 0x1AF19C: "mov x2, x19", 0x1AF1A0: "mov x3, x23",
        0x1AF1B0: "bl #0x1af224", 0x1AF1B8: "mov w19, w0", 0x1AF1E8: "cmp w19, #0",
        0x1AF1EC: "cset w0, eq",
    })
    assert d.startswith(b"%s: Cannot find display instance\n\0", 0x825951)
    handler = cfg(d, 0x339A8C, 0x339C30)
    mandatory(handler, 0x339A8C, 0x339C10, 0x339AE4, 0x339BFC)
    instance = cfg(d, 0x1AF090, 0x1AF224)
    assert reachable(instance, 0x1AF090, 0x1AF140, omit=0x1AF1B0)
    assert not reachable(instance, 0x1AF140, 0x1AF1B0)


def resource_slots(d):
    cases = {n: jump(d, 0x1B0068, 0x1AF2D8, n-3) for n in range(3, 20)}
    assert (cases[7], cases[13]) == (0x1AF404, 0x1AF44C)
    for offset, target, tag in ((0, 0x28A52C, 0x409E), (0x50, 0x28A194, 0x1274),
                                (0x58, 0x28A16C, 0x2467)):
        slot(d, SERVICE, offset, target, tag)
    for offset, target, tag in ((0x608, 0x2FF880, 0x7ED1), (0x610, 0x2FF13C, 0x75DE),
                                (0x628, 0x25CDAC, 0xAE9D)):
        slot(d, SECONDARY, offset, target, tag)
    verify(d, {
        0x1AF248: "mov x19, x1", 0x1AF24C: "mov w24, w3", 0x1AF254: "mov x20, x2",
        0x1AF258: "mov x26, xzr", 0x1AF25C: "add x25, x19, #0x860", 0x1AF260: "mov w23, #1",
        0x1AF268: "add x8, x26, x26, lsl #2", 0x1AF26C: "add x8, x20, x8, lsl #2",
        0x1AF274: "cmp w9, #1", 0x1AF27C: "ldr w9, [x8, #4]", 0x1AF290: "sbfiz x10, x9, #5, #0x20",
        0x1AF294: "sub x10, x10, #0x20", 0x1AF298: "add x21, x25, x10", 0x1AF29C: "ldrb w10, [x21]",
        0x1AF2A0: "tbnz w10, #0, #0x1afe98", 0x1AF2AC: "sub w16, w9, #3",
        0x1AF2B4: "stur q0, [x21, #1]", 0x1AF2B8: "strb w23, [x21]", 0x1AF2BC: "cmp w16, #0x10",
        0x1AF2CC: "adrp x17, #0x1b0000", 0x1AF2D0: "add x17, x17, #0x68",
        0x1AF2D4: "ldrsw x16, [x17, x16, lsl #2]", 0x1AF2D8: "adr x17, #0x1af2d8",
        0x1AF2E0: "br x16", 0x1AF410: "ldr w28, [x8, #0x10]", 0x1AF414: "ldr x22, [x8, #8]",
        0x1AF418: "b #0x1af9e0", 0x1AF9EC: "bl #0x257db4", 0x1AFA34: "cbz x0, #0x1afd9c",
        0x1AFA80: "ldr x9, [x16, #0x50]!", 0x1AFA84: "movk x16, #0x1274, lsl #48",
        0x1AFA88: "blraa x9, x16", 0x1AFACC: "str xzr, [x21, #0x18]", 0x1AFAD0: "b #0x1afe90",
        0x28A1A8: "mov x17, #0x608", 0x28A1B4: "movk x16, #0x7ed1, lsl #48",
        0x28A1B8: "braa x4, x16", 0x2FF880: "sub x0, x0, #0x10", 0x2FF884: "b #0x2ff888",
        0x1AF458: "ldr w1, [x8, #0x10]", 0x1AF45C: "ldr x0, [x8, #8]", 0x1AF460: "b #0x1afbb4",
        0x1AFBB8: "bl #0x257db4", 0x1AFBF8: "cbz x0, #0x1afe40", 0x1AFC20: "str x22, [x21, #0x18]",
        0x1AFC24: "mov x1, x23", 0x1AFC38: "ldr x8, [x16, #0x58]!",
        0x1AFC3C: "movk x16, #0x2467, lsl #48", 0x1AFC40: "blraa x8, x16", 0x1AFC44: "b #0x1afe94",
        0x28A16C: "ldr x0, [x0, #0x8c8]", 0x28A170: "ldr x16, [x0, #0x10]!",
        0x28A180: "mov x17, #0x610", 0x28A18C: "movk x16, #0x75de, lsl #48",
        0x28A190: "braa x2, x16", 0x2FF13C: "sub x0, x0, #0x10", 0x2FF140: "b #0x2ff144",
        0x1AFE90: "strb wzr, [x21]", 0x1AFE94: "mov w23, #1", 0x1AFE98: "add x26, x26, #1",
        0x1AFE9C: "subs x24, x24, #1", 0x1AFEA0: "b.ne #0x1af268", 0x1B0024: "ldr x0, [x19, #0x18]",
        0x1B0038: "ldr x8, [x16]", 0x1B003C: "movk x16, #0x409e, lsl #48", 0x1B0040: "blraa x8, x16",
        0x1B0048: "mov w0, wzr", 0x28A540: "mov x17, #0x628", 0x28A54C: "movk x16, #0xae9d, lsl #48",
        0x28A550: "braa x1, x16", 0x25CDAC: "ret",
    })
    assert b"map VDCL" in d[0x825A3C:0x825A54] and b"map ADCL" in d[0x825A24:0x825A3C]
    g = cfg(d, 0x1AF224, 0x1B0068)
    g[0x1AF2E0] = set(cases.values())
    for action in (0x1AFA88, 0x1AFC40):
        mandatory(g, 0x1AF224, action, 0x1AF29C, 0x1AF2A0, 0x1AF2B8, 0x1AF2E0)
        mandatory(g, action, 0x1B0048, 0x1AFE98, 0x1AFEA0, 0x1B0040)
    mandatory(g, 0x1AFC40, 0x1AFA88, 0x1AFE98, 0x1AFEA0)
    mandatory(g, 0x1AFA88, 0x1AFE98, 0x1AFE90)
    mandatory(g, 0x1AFC40, 0x1AFE98, 0x1AFE94)
    assert not reachable(g, 0x1AFC40, 0x1AFE90, omit=0x1AFE98)
    assert reachable(g, 0x1AFBF8, 0x1AFE90, omit=0x1AFC40)
    return {str(n): hex(0x860 + (n-1)*0x20) for n in (7, 13)}


def index_delivery(d):
    # The generated endpoint and the display service share a provider.
    for relation, offset in ((0x9FB438, 0x510), (0x9FAF98, 0x7D0)):
        assert word(d, relation) == 0xB16C00
        assert word(d, relation + 8) == 0xB379F0 + offset
    slot(d, 0x86AEA8, 0xE8, 0x17EA04, 0x991E)
    slot(d, 0x86AEA8, 0xC0, 0x18E88C, 0xDD42)
    slot(d, 0x86B490, 0xC0, 0x1853C8, 0xDD42)
    slot(d, 0x8A20E8, 0x48, 0x337F90, 0xD5A9)
    assert d.startswith(b"dcpexpert-service\0", 0x39AE00)
    assert jump(d, 0x18E0F0, 0x18D604, 0x41 - 0x40) == 0x18DB04
    verify(d, {
        0x387578: "bl #0x1beac", 0x1BEB0: "adrp x1, #0x39a000", 0x1BEB8: "add x1, x1, #0xe00",
        0x3889B4: "adrp x24, #0xb37000", 0x3889B8: "add x24, x24, #0x9f0",
        0x38985C: "add x0, x24, #0x510", 0x389868: "adrp x16, #0x86a000",
        0x38986C: "add x16, x16, #0xe98", 0x389870: "add x16, x16, #0x10",
        0x389884: "str x16, [x24, #0x510]", 0x387678: "adrp x22, #0xb37000",
        0x38767C: "add x22, x22, #0x9f0", 0x387AE4: "add x0, x22, #0x7d0",
        0x387AF4: "adrp x16, #0x8a2000", 0x387AF8: "add x16, x16, #0xd8",
        0x387AFC: "add x16, x16, #0x10", 0x387B0C: "str x16, [x22, #0x7d0]", 0x17EA30: "mov x21, x0",
        0x17EA34: "cmp w3, #0xc0", 0x17EA38: "b.le #0x17eaf0", 0x17EAF0: "cbz w3, #0x17ed7c",
        0x17EAF4: "cmp w3, #0xc0", 0x17EAF8: "b.ne #0x17ede8", 0x17EDE8: "mov x0, x21",
        0x17EE20: "b #0x18d5a8", 0x18D5D0: "cmp x6, #1", 0x18D5D4: "b.ne #0x18d674",
        0x18D5E0: "mov x21, x0", 0x18D5E4: "sub w16, w3, #0x40", 0x18D5F8: "adrp x17, #0x18e000",
        0x18D5FC: "add x17, x17, #0xf0", 0x18D604: "adr x17, #0x18d604", 0x18D60C: "br x16",
        0x18DB10: "ldr w25, [x22], #4", 0x18DB6C: "ldr x1, [sp, #0x50]",
        0x18DB70: "cbz x1, #0x18dba0", 0x18DB74: "ldr x2, [sp, #0x28]",
        0x18DB78: "cbz x2, #0x18dba0", 0x18DB7C: "bl #0x381fd0", 0x381FD0: "ldr x16, [x21]",
        0x381FD4: "mov x0, x21", 0x18DB80: "mov x3, x21", 0x18DB90: "ldr x8, [x16, #0xc0]!",
        0x18DB94: "movk x16, #0xdd42, lsl #48", 0x18DB98: "blraa x8, x16", 0x18E8A0: "bl #0x382094",
        0x382094: "mov x19, x2", 0x382098: "mov x21, x1", 0x38209C: "mov x20, x0",
        0x18E8A4: "cmp x3, x0", 0x18E8A8: "b.eq #0x18e8cc", 0x18E8D0: "bl #0x192908",
        0x18E8D8: "mov x1, x21", 0x18E8DC: "mov x2, x19", 0x18E8EC: "ldr x4, [x16, #0xc0]!",
        0x18E910: "movk x16, #0xdd42, lsl #48", 0x18E914: "braa x4, x16", 0x1853F0: "bl #0x181348",
        0x181440: "bl #0x19251c", 0x19253C: "ldr x0, [x19, #0x28]", 0x192544: "cbz x20, #0x192554",
        0x19254C: "bl #0x18b730", 0x18144C: "cbz x0, #0x181480", 0x181470: "mov w1, #0x4001",
        0x181474: "movk w1, #0x4000, lsl #16", 0x181478: "mov x2, x20", 0x18147C: "bl #0x194bfc",
    })
    # Check both the single-recipient and list cases. Availability and
    # registration are preconditions, not observations on a particular boot.
    verify(d, {
        0x194C18: "adrp x16, #0x194000", 0x194C1C: "add x16, x16, #0xc4c",
        0x194C2C: "str w1, [sp, #0x38]", 0x194C30: "add x1, sp, #8",
        0x194C34: "stp x16, x8, [sp, #0x18]", 0x194C38: "stp x0, x2, [sp, #0x28]",
        0x194C3C: "bl #0x194ca4", 0x194CA4: "mov w2, wzr", 0x194CA8: "b #0x1927b8",
        0x1927D4: "mov w21, w2", 0x1927E4: "add x8, x19, #0x10",
        0x1927E8: "add x21, x8, w21, uxtw #3", 0x1927F4: "cbz x0, #0x19281c",
        0x192800: "bl #0x196bc8", 0x192808: "bl #0x332a0", 0x192814: "bl #0x196f48",
        0x196F74: "cbz x0, #0x196f9c", 0x196F98: "b #0x18a318", 0x196FAC: "ldr x9, [x8, #0x10]!",
        0x196FB8: "blraa x9, x8", 0x18A344: "ldr x8, [x19, #0x10]", 0x18A34C: "blraa x8, x22",
        0x18A350: "cbz w0, #0x18a338", 0x194C70: "ldr w1, [x19, #0x30]",
        0x194C74: "ldr x2, [x19, #0x28]", 0x194C84: "ldr x8, [x16, #0x48]!",
        0x194C8C: "movk x16, #0xd5a9, lsl #48", 0x194C90: "blraa x8, x16", 0x194C98: "mov w0, wzr",
        0x337FBC: "mov x21, x2", 0x337FC4: "mov w20, w1", 0x338000: "mov w8, #0x4001",
        0x338004: "movk w8, #0x4000, lsl #16", 0x338008: "cmp w20, w8", 0x33800C: "b.eq #0x338094",
        0x338094: "cbz x21, #0x338b18", 0x338098: "ldr x8, [x19, #0x90]",
        0x33809C: "cbz x8, #0x338b18", 0x338774: "adrp x22, #0x75b000",
        0x338778: "add x22, x22, #0x15d", 0x338784: "bl #0x197048", 0x338788: "cbz w0, #0x3387c4",
        0x338790: "ldr x8, [x8, #0x2768]", 0x338794: "ldp x9, x1, [x8, #0x10]",
        0x338798: "ldr x0, [x9, #0x10]", 0x33879C: "bl #0x29d2ec", 0x29D360: "bl #0x29d3c4",
        0x29D3D8: "ldr x0, [x0, #0x6330]", 0x29D3DC: "ldr x16, [x0, #0x10]!",
        0x29D3EC: "mov x17, #0xa28", 0x29D3F8: "movk x16, #0xc951, lsl #48",
        0x29D3FC: "blraa x8, x16", 0x2FC72C: "bl #0x2fc73c", 0x2FC7B4: "mov x1, xzr",
        0x2FC7C4: "mov x17, #0x10a8", 0x2FC7D0: "movk x16, #0xb1f3, lsl #48",
        0x2FC7D4: "blraa x8, x16", 0x2FC83C: "blraa x9, x17", 0x2FC848: "mov w0, #1",
    })
    slot(d, SECONDARY, 0xA28, 0x2FC71C, 0xC951)
    slot(d, MAIN, 0x10A8, 0x2FF144, 0xB1F3)
    mandatory(cfg(d, 0x181348, 0x181498), 0x181348, 0x18147C, 0x181440, 0x18144C)
    mandatory(cfg(d, 0x337F90, 0x338B38), 0x337F90, 0x33879C,
              0x33800C, 0x338094, 0x33809C, 0x338788)
    assert d.startswith(b"color-accuracy-index\0", 0x75B15D)


def property_source(d):
    # Registration links the display service as a child of its provider.
    # A recursive property lookup tries local storage before the parents.
    slot(d, 0x8A20E8, 0x78, 0x336D48, 0xCF42)
    for table in (0x8A20E8, 0x86AEA8):
        slot(d, table, 0x68, 0x194074, 0x1C42)
    for table in (0x8A20E8, 0x86B490):
        slot(d, table, 0xB0, 0x192840, 0x78D2)
        slot(d, table, 0xB8, 0x192574, 0xAA1A)
    verify(d, {
        0x19665C: "mov x1, x20", 0x196664: "blraa x8, x16", 0x19408C: "mov x20, x0",
        0x194098: "mov x19, x1", 0x1940D8: "tbz w0, #0, #0x1941c0", 0x1941C4: "add x1, x19, #0x10",
        0x1941CC: "mov x1, x20", 0x1941D4: "bl #0x196ca0", 0x1941E4: "add x0, x19, #0x10",
        0x1941EC: "bl #0x196bc8", 0x194218: "add x1, x20, #0x18", 0x194220: "mov x1, x19",
        0x194228: "bl #0x196ca0", 0x194238: "add x0, x20, #0x18", 0x194240: "bl #0x196bc8",
        0x196670: "mov x1, x20", 0x196678: "ldr x8, [x16, #0x78]!",
        0x19667C: "movk x16, #0xcf42, lsl #48", 0x196680: "blraa x8, x16", 0x336D78: "mov x19, x0",
        0x336D80: "mov x20, x1", 0x336E2C: "str x20, [x19, #0x58]", 0x336E40: "adrp x8, #0xb33000",
        0x336E50: "str x19, [x8, #0x6b0]",
    })
    # The Expert EPIC endpoint has its own getter delegate. The display
    # service lookup above starts at disp0, not at the EPIC endpoint.
    slot(d, 0x86AEA8, 0xB0, 0x18E918, 0x78D2)
    verify(d, {
        0x18E92C: "cmp x2, x0", 0x18E930: "b.eq #0x18e954", 0x18E950: "b #0x192840",
        0x18E958: "bl #0x192908", 0x18E974: "ldr x3, [x16, #0xb0]!",
        0x18E990: "movk x16, #0x78d2, lsl #48", 0x18E994: "braa x3, x16", 0x25E4B4: "b #0x29ee94",
        0x29EED0: "cmp w8, #1", 0x29EED4: "b.ne #0x29ef18", 0x29EEE0: "cbz x8, #0x29ef58",
        0x29EEE8: "cbz x0, #0x29ef58",
    })
    # Local branch and the alternative AP request. Do not infer the
    # run-time state of either selector from its file image alone.
    verify(d, {
        0x25E4A8: "mov x0, x1", 0x29EECC: "ldrb w8, [x9, #0x384]", 0x29EF54: "b #0x33b5ec",
        0x33B610: "bl #0x197120", 0x33B614: "adrp x8, #0xb33000", 0x33B618: "ldr x3, [x8, #0x6b0]",
        0x33B620: "mov w2, #1", 0x33B63C: "ldr x8, [x16, #0xb8]!",
        0x33B640: "movk x16, #0xaa1a, lsl #48", 0x33B644: "blraa x8, x16", 0x192658: "bl #0x1926b0",
        0x1926B0: "pacibsp", 0x1926F0: "ldr x8, [x16, #0xb0]!",
        0x1926FC: "movk x16, #0x78d2, lsl #48", 0x192700: "blraa x8, x16",
        0x192864: "ldr x0, [x19, #0x28]", 0x19286C: "bl #0x18b98c", 0x192720: "cbz x8, #0x192730",
        0x192730: "ldr w21, [x19, #0x40]", 0x19273C: "tbnz w21, #0, #0x192758",
        0x192768: "bl #0x1927b0", 0x1927B0: "mov w2, #1", 0x33B650: "lsl w23, w23, #2",
        0x33B660: "cmp x0, w23, uxtw", 0x33B664: "csel x23, x0, x23, lo",
        0x33B668: "cbz x23, #0x33b6a0", 0x33B670: "bl #0x18ad4c", 0x33B674: "cbz x0, #0x33b6a0",
        0x33B684: "bl #0x59fc", 0x33B694: "mov w20, #1", 0x33B6A0: "mov w20, wzr",
        0x33B6C0: "mov w0, w20", 0x2999B4: "adrp x8, #0xb33000", 0x2999B8: "mov w9, #1",
        0x2999C0: "strb w9, [x8, #0x384]", 0x29EF14: "cbz w0, #0x29ef58",
        0x29EFF8: "mov w0, #0x3234", 0x29F004: "movk w0, #0x4431, lsl #16", 0x29F014: "bl #0x1a2724",
        0x29F050: "ldrb w8, [sp, #0x40]", 0x29F078: "and w0, w8, #1",
    })
    assert d[0xB33384] == 0


def parser_pair(d):
    # Compare two different parser *instances* in the same build. Normalize
    # PC-relative calls. The only semantic operand change is the source line.
    slot(d, MAIN, 0x650, 0x262464, 0xBE43)
    verify(d, {
        0x3239BC: "bl #0x1b5cd4", 0x3239C0: "str x0, [x19, #0x158]", 0x3239C4: "adrp x16, #0x332000",
        0x3239C8: "add x16, x16, #0x864", 0x3239D0: "str x16, [x0]",
        0x3239E0: "stp x16, x19, [x0, #8]", 0x3239F4: "bl #0x1b5cd4",
        0x3239F8: "str x0, [x19, #0x1c0]", 0x3239FC: "adrp x16, #0x332000",
        0x323A00: "add x16, x16, #0x680", 0x323A08: "str x16, [x0]",
        0x323A18: "stp x16, x19, [x0, #8]", 0x332708: "mov x17, #0x650", 0x33271C: "mov w2, w9",
        0x332720: "mov w3, wzr", 0x332724: "strb w11, [sp, #-0x10]!",
        0x332728: "movk x16, #0xbe43, lsl #48", 0x33272C: "blraa x10, x16",
        0x332754: "mov w2, #0x27ba", 0x332938: "mov w2, #0x278b", 0x33275C: "bl #0x30938",
        0x332940: "bl #0x30938", 0x332794: "bl #0x57a8", 0x332978: "bl #0x57a8",
        0x262470: "ldr x0, [x0, #0x1e18]",
    })
    verify(d, {
        0x334A10: "ldr x0, [x19, #0x1c0]", 0x334A18: "cbz x0, #0x334a20", 0x334A1C: "bl #0x2b144",
        0x334A24: "str xzr, [x19, #0x1c0]", 0x2FF8E8: "ldr x8, [x0, #0x158]",
        0x2FF970: "ldr x8, [x19, #0x158]", 0x2FF988: "mov x0, x8", 0x2FF98C: "bl #0x1c4484",
    })
    assert d.startswith(b"IOMFB: DCP set_lock failed", 0x845F58)
    delta = 0x332864 - 0x332680
    diffs = [p for p in range(0x332680, 0x332798, 4) if word(d, p) != word(d, p + delta)]
    assert diffs == [0x332754, 0x33275C, 0x332794]
    for p in diffs[1:]:
        assert code(d, p, p+4)[p] == code(d, p+delta, p+delta+4)[p+delta]
    return (0x332798 - 0x332680) // 4


def vendor_gate(d):
    slot(d, MAIN, 0xE38, 0x25E4A8, 0xF4B5)
    slot(d, MAIN, 0x1018, 0x304D70, 0x7A16)
    slot(d, MAIN, 0x1030, 0x304D60, 0x164A)
    slot(d, BLM, 0x120, 0x2C81D0, 0x714C)
    # Index-read status is distinct from the index value. The initial
    # 0x157 in the output slot does not by itself pass this test.
    verify(d, {
        0x2FF170: "mov w9, #0x157", 0x2FF174: "mov x20, x1", 0x2FF17C: "adrp x1, #0x75b000",
        0x2FF180: "add x1, x1, #0x15d", 0x2FF18C: "str w9, [sp, #0x24]",
        0x2FF190: "add x3, sp, #0x24", 0x2FF1A0: "mov x17, #0xe38", 0x2FF1AC: "mov w2, #1",
        0x2FF1B4: "movk x16, #0xf4b5, lsl #48", 0x2FF1B8: "blraa x8, x16", 0x2FF1BC: "mov w21, w0",
        0x2FF1C0: "cbz x20, #0x2ff214", 0x2FF1C4: "add x8, x19, #0x16, lsl #12",
        0x2FF1C8: "add x22, x8, #0xf48", 0x2FF1D0: "cbz x0, #0x2ff1f0", 0x2FF1EC: "blraa x8, x16",
        0x2FF1F0: "str x20, [x22]", 0x2FF210: "blraa x8, x16",
        0x2FF214: "add x8, x19, #0x16, lsl #12", 0x2FF218: "add x22, x8, #0xf48",
        0x2FF21C: "ldr x8, [x22]", 0x2FF220: "cbz x8, #0x2ff400", 0x2FF224: "ldr x8, [x19, #0x158]",
        0x2FF228: "cmp x8, #0", 0x2FF22C: "cset w8, ne", 0x2FF230: "and w8, w8, w21",
        0x2FF234: "cmp w8, #1", 0x2FF238: "b.ne #0x2ff400", 0x2FF2B0: "ldr x20, [x19, #0x158]",
        0x2FF2B4: "mov w8, #0x1c7b", 0x2FF2BC: "strb w0, [x8]", 0x2FF2C0: "ldr x0, [x22]",
        0x2FF2DC: "blraa x8, x16", 0x2FF304: "blraa x9, x16", 0x2FF308: "ldr w26, [sp, #0x24]",
        0x2FF320: "cmp w21, #0xc", 0x2FF324: "b.lo #0x2ff3d4", 0x2FF338: "bl #0x1b5d20",
        0x2FF340: "mov w9, #0x434c", 0x2FF344: "movk w9, #0x4144, lsl #16", 0x2FF348: "cmp w8, w9",
        0x2FF34C: "b.ne #0x2ff38c", 0x2FF350: "ldr w8, [sp, #0x40]", 0x2FF358: "lsl x9, x8, #2",
        0x2FF35C: "cmp x9, x10", 0x2FF360: "b.ls #0x2ff438", 0x2FF438: "sub w21, w9, #0xc",
        0x2FF450: "b.lo #0x2ff538", 0x2FF454: "mov w27, wzr", 0x2FF45C: "mov w22, #0x4e44",
        0x2FF464: "movk w22, #0x5645, lsl #16", 0x2FF474: "bl #0x1b5d20", 0x2FF480: "cmp w8, w22",
        0x2FF484: "b.ne #0x2ff4b4", 0x2FF488: "ldr w9, [x24]", 0x2FF490: "cmp w9, w26",
        0x2FF494: "b.eq #0x2ff544", 0x2FF4A8: "cmp w21, #0xb", 0x2FF4AC: "b.ls #0x2ff53c",
        0x2FF4C4: "bl #0x1b675c", 0x2FF4C8: "tbz w0, #0, #0x2ff4d4", 0x2FF4CC: "mov w27, #1",
        0x2FF4D0: "b #0x2ff520", 0x2FF530: "sub w21, w21, w8, lsl #2", 0x2FF534: "b #0x2ff4a8",
        0x2FF538: "mov w27, wzr", 0x2FF53C: "mov w21, wzr", 0x2FF540: "b #0x2ff67c",
        0x2FF550: "b.lo #0x2ff678", 0x2FF5A4: "bl #0x1b675c", 0x2FF5A8: "tbnz w0, #0, #0x2ff5f8",
        0x2FF614: "b #0x2ff678", 0x2FF678: "mov w21, #1", 0x2FF70C: "orr w8, w21, w27",
        0x2FF710: "tbz w8, #0, #0x2ff3d4", 0x2FF750: "ldr x9, [x16, #0x1030]",
        0x2FF760: "movk x17, #0x164a, lsl #48", 0x2FF768: "cbz x0, #0x2ff7dc",
        0x304D60: "ldr x0, [x0, #0x3da8]", 0x2FF7E8: "mov x17, #0x1018",
        0x2FF7F4: "movk x16, #0x7a16, lsl #48", 0x2FF7FC: "cbz x0, #0x2ff400",
        0x304D84: "ldr x0, [x0, #0x3d98]", 0x304D8C: "bl #0x2c68c0", 0x304D90: "cbz w0, #0x304d9c",
        0x2FF860: "ldr x9, [x16, #0x120]", 0x2FF870: "movk x17, #0x714c, lsl #48",
        0x2FF874: "blraa x9, x17", 0x2C81E8: "bl #0x2c8214", 0x2C824C: "ldr w9, [x0, #0xb0]",
        0x2C8250: "cmp w9, #3", 0x2C8254: "b.hs #0x2c8d80", 0x2C8D80: "brk #1",
        0x2C8294: "ldrb w8, [x0, #0x1d0]", 0x2C8304: "ldrb w8, [x20, #0x1d0]",
        0x2C8308: "tbz w8, #0, #0x2c8314", 0x2C8310: "cbnz w8, #0x2c8358",
        0x2C8318: "mov w10, #0x3624", 0x2C832C: "str w10, [x8, w9, uxtw]",
    })
    g = cfg(d, 0x2FF144, 0x2FF880)
    mandatory(g, 0x2FF144, 0x2FF874, 0x2FF1B8, 0x2FF21C, 0x2FF238, 0x2FF2B0,
              0x2FF2BC, 0x2FF338, 0x2FF34C, 0x2FF360, 0x2FF67C, 0x2FF70C, 0x2FF7FC)
    mandatory(g, 0x2FF1C4, 0x2FF238, 0x2FF1F0, 0x2FF210)
    assert not reachable(g, 0x2FF400, 0x2FF874)
    assert not reachable(g, 0x2FF214, 0x2FF1F0)
    assert not reachable(g, 0x2FF4CC, 0x2FF538)
    assert reachable(g, 0x2FF4CC, 0x2FF874, omit=0x2FF678)
    assert reachable(g, 0x2FF544, 0x2FF874, omit=0x2FF5A4)
    assert reachable(g, 0x2FF618, 0x2FF874)
    # The two w27=0 instructions precede or skip the global record loop.
    # w27 and w21 survive intervening calls under the ordinary AArch64 ABI.
    changes = [(pc, args) for pc, (op, args) in code(d, 0x2FF454, 0x2FF710).items()
               if args.startswith(("w27,", "x27,")) and op != "tst"]
    assert changes == [(0x2FF454, "w27, wzr"), (0x2FF4CC, "w27, #1"),
                       (0x2FF538, "w27, wzr")]
    basic = cfg(d, 0x2C8214, 0x2C8DA0)
    mandatory(basic, 0x2C8214, 0x2C832C, 0x2C8254, 0x2C8294, 0x2C8318)
    assert not reachable(basic, 0x2C8D80, 0x2C832C)


def global_blsp(d):
    # BLAH and BLTS call the registered sender. Successful fresh BLSP
    # insertion is a different way to return success to the global loop.
    verify(d, {
        0x1B676C: "cbz x1, #0x1b680c", 0x1B6770: "ldr x8, [x0]", 0x1B6774: "cbz x8, #0x1b682c",
        0x1B677C: "ldr w9, [x3]", 0x1B6890: "mov w8, #0x4148", 0x1B6894: "movk w8, #0x424c, lsl #16",
        0x1B689C: "b.eq #0x1b6d04", 0x1B6D14: "b #0x1b7670", 0x1B7D54: "mov w0, #0x30",
        0x1B7D5C: "blraaz x8", 0x1B7D68: "cbz w0, #0x1b7d8c", 0x1B7D84: "mov w0, #1",
        0x1B7DA4: "mov w0, wzr", 0x1B68B0: "mov w8, #0x5453", 0x1B68B4: "movk w8, #0x424c, lsl #16",
        0x1B68BC: "b.ne #0x1b6ea8", 0x1B68D0: "b #0x1bb254", 0x1BB3E4: "mov w0, #0x46",
        0x1BB3EC: "blraaz x8", 0x1BB3F8: "cbz w0, #0x1bb41c", 0x1BB414: "mov w0, #1",
        0x1BB434: "mov w0, wzr", 0x1B68A0: "mov w8, #0x5350", 0x1B68A4: "movk w8, #0x424c, lsl #16",
        0x1B68A8: "cmp w9, w8", 0x1B68AC: "b.eq #0x1b6cb4", 0x1B6CB8: "mov x1, x3",
        0x1B6CC4: "b #0x1b92f8", 0x1B957C: "bl #0x1c40dc", 0x1B9590: "bl #0x1c41ac",
        0x1B95A4: "bl #0x1c4284", 0x1B95B8: "bl #0x1b6374", 0x1B95BC: "cbz w0, #0x1b94d0",
        0x1B95C4: "mov w0, #1", 0x1B95C8: "cbz w8, #0x1b94dc", 0x1B95F0: "b #0x1b94dc",
        0x1B94D8: "mov w0, wzr", 0x1B94F4: "retab", 0x1B6380: "mov w8, #0x1768",
        0x1B6384: "add x8, x0, x8", 0x1B6388: "ldr x9, [x8, w2, uxtw #3]",
        0x1B638C: "cbz x9, #0x1b63cc", 0x1B6390: "ldr w10, [x1, #0xc]",
        0x1B6398: "ldr w12, [x11, #0xc]", 0x1B63A0: "b.ne #0x1b63c4", 0x1B63A4: "ldr w12, [x1, #8]",
        0x1B63A8: "ldr w13, [x11, #8]", 0x1B63B0: "b.ne #0x1b63c4", 0x1B63B4: "ldr w12, [x1, #0x10]",
        0x1B63B8: "ldr w13, [x11, #0x10]", 0x1B63C0: "b.eq #0x1b63e0", 0x1B63C4: "ldr x11, [x11]",
        0x1B63C8: "cbnz x11, #0x1b6398", 0x1B63CC: "mov w0, #1", 0x1B63D0: "str x9, [x1]",
        0x1B63D4: "str x1, [x8, w2, uxtw #3]", 0x1B63F0: "add x3, x3, #0x425",
        0x1B6400: "mov w0, wzr", 0x1B6404: "b #0x1b63d8",
    })
    assert b"duplicate tables" in d[0x826425:0x826446]
    for lo, hi, known in (
        (0x1B92F8, 0x1B95FC,
         {0x2AE54, 0x57C0, 0x30938, 0x2B144, 0x1C40DC, 0x1C41AC, 0x1C4284, 0x1B6374, 0x33064}),
        (0x1B6374, 0x1B6408, {0x30938}), (0x1C40DC, 0x1C4358, {0x30938}),
    ):
        rows = code(d, lo, hi)
        assert {int(args[1:], 0) for op, args in rows.values() if op == "bl"} == known
        assert not any(op.startswith(("blr", "bra")) or op == "br" for op, _ in rows.values())
    blsp = cfg(d, 0x1B92F8, 0x1B95FC)
    mandatory(blsp, 0x1B92F8, 0x1B95C4, 0x1B95B8, 0x1B95BC)
    assert reachable(blsp, 0x1B95C4, 0x1B94F4, omit=0x1B94D8)
    assert not reachable(blsp, 0x1B94D0, 0x1B95C4)


def main():
    if not __debug__:
        raise RuntimeError("Use ordinary Python with assertions enabled.")
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    d = raw[4096:]
    ordered_request(d)
    slots = resource_slots(d)
    index_delivery(d)
    property_source(d)
    n = parser_pair(d)
    vendor_gate(d)
    global_blsp(d)
    print(json.dumps({
        "static_only": True, "dcp_sha256": DIGEST,
        "resource_slots": slots, "post_batch_method": "ret",
        "parser_adapter_instructions_each": n, "vendor_cache_offset": "0x16f48",
        "full_refresh_site": "0x2ff874", "check": "PASS",
    }, indent=2))


if __name__ == "__main__":
    main()
