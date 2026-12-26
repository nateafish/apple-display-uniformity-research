"""Separate J604 user calibration, WPC curve selection and BLM calibration.

Static disassembly only. Never calls the display framework or any of the
calibration, reset, power, property or loading operations described here.
"""
import hashlib
import json
import struct

import bcal_hibernate_static as kernel
from bcal_boot_order_static import (
    DISPLAY, MAIN, SECONDARY, calls, cfg, mandatory, reachable, slot,
)
from bcal_direction import dcp_file
from bcal_preset_led_static import framework
from lec_axis_consumer_static import DCP_PARTS
from pza_timing_override import verify, word
from pza_write_window_static import DIGEST

BACKLIGHT = 0x8A0950


def host_cleanup():
    # Preserve the ordering of the host-side destructive operation and reset
    # request. We only disassemble the former's caller, never invoke either.
    labels, ins = framework()
    u = labels["_IOMobileFramebufferCalibrationToolboxCommand"]
    begin = labels["_IOMobileFramebufferCalibrationBegin"]
    assert [ins[begin+x] for x in (0x28, 0x38, 0x3C, 0x40, 0x50, 0x54, 0x58)] == [
        "bl _IOMobileFramebufferIsMainDisplay", "mov w8, #0x1", "str x8, [sp]",
        "ldr x8, [x19, #0xf70]", "mov w1, #0x15", "mov w2, #0x1", "blraaz x8"]
    assert ins[u+0x154] == "bl _UserCalibration_EraseEAN"
    assert ins[u+0x158].startswith("cbnz w0, ")
    assert [ins[u+x] for x in (0x15C, 0x160, 0x164, 0x16C, 0x174, 0x178, 0x17C)] == [
        "mov w8, #0x4", "str x8, [sp, #0x20]", "ldr x8, [x20, #0xf70]",
        "add x3, sp, #0x20", "mov w1, #0x15", "mov w2, #0x1", "blraaz x8"]
    image = kernel.boot_image()
    symbols, _ = kernel.inspect(image)
    kernel.dispatch(image, symbols)
    kernel.paths(image)
    assert "D106_callback" in symbols[0x9B3C400]
    assert "removePropertyEPKc" in symbols[0xC4F1DBC]
    kernel.pointer(image, 0x8628470 + 16 + 0x2C0, 0xC4F1DBC, 0x1262)
    kernel.verify(image, {
        0x9B3C418: "cmp w3, #0x40", 0x9B3C41C: "b.hs #0x9b3c42c",
        0x9B3C468: "strb wzr, [x2, #0x3f]", 0x9B3C480: "ldr x0, [x10, x9]",
        0x9B3C488: "ldr x16, [x0, #-0x90]!", 0x9B3C498: "mov x17, #0x2c0",
        0x9B3C4A4: "mov x1, x2", 0x9B3C4A8: "movk x16, #0x1262, lsl #48",
        0x9B3C4AC: "blraa x8, x16",
    })


def transitions(d):
    assert d.startswith(b"UserCal: set user cal state", 0x82B19E)
    assert d.startswith(b"UPCl: Resetting UPCl cache", 0x836722)
    assert d.startswith(b"iomfb_ucal_norestore_on_exit\0", 0x83B1BF)
    assert d.startswith(b"IOMFB: Defaulting to primary calibration", 0x8367BC)
    assert d.startswith(b"NO LINK CALLS ALLOWED IN IBOOT", 0x824460)
    assert d.startswith(b"IOMFBLaunchFDRUserCal\0", 0x83B266)
    for n, destination in [(21, 0x1E4ED8), (23, 0x1E5A54)]:
        assert 0x1E4E58 + struct.unpack_from("<i", d, 0x1E5F80 + 4*n)[0] == destination
    slot(d, DISPLAY, 0x468, 0x296F2C, 0xC1D2)
    slot(d, 0x8787E0, 0, 0x2A3340, 0x6D69)
    slot(d, MAIN, 0xDD8, 0x25F188, 0xD5B7)
    slot(d, MAIN, 0xDE0, 0x25F184, 0x32F)
    slot(d, DISPLAY, 0x8C0, 0x29E950, 0x26D6)
    slot(d, DISPLAY, 0x8B8, 0x28E63C, 0x8E42)
    slot(d, DISPLAY, 0x38, 0x29998C, 0x50CA)
    assert calls(d, DCP_PARTS, (0x275AF8, 0x2741B0))[0] == {
        0x275AF8: [0x296F38, 0x32FF18], 0x2741B0: [0x275C90, 0x27620C, 0x29CC18]}
    verify(d, {
        0x1E4E38: "cmp w19, #0x20", 0x1E4E4C: "adrp x17, #0x1e5000",
        0x1E4E50: "add x17, x17, #0xf80", 0x1E4E58: "adr x17, #0x1e4e58", 0x1E4EF8: "cmp w23, #1",
        0x1E4F04: "ldr x22, [x21]", 0x1E4F68: "bl #0x1e6118", 0x1E6128: "mov x17, #0x468",
        0x1E6134: "movk x16, #0xc1d2, lsl #48", 0x296F2C: "ldr x8, [x0, #0x6330]",
        0x296F30: "cbz x8, #0x296f3c", 0x296F38: "b #0x275af8",
        0x32FEE4: "movk x16, #0x4760, lsl #48", 0x32FEEC: "cbz w0, #0x32ff1c",
        0x32FF10: "ldr x0, [x19, #0x1c8]", 0x32FF14: "mov w1, #3", 0x32FF18: "bl #0x275af8",
        0x323874: "adrp x8, #0xb33000", 0x323878: "strb wzr, [x8, #0x371]", 0x32387C: "mov w8, #1",
        0x323880: "str x8, [x24, #0x18]", 0x323884: "str x24, [x19, #0x1c8]",
        0x275B24: "cbz x0, #0x275b94", 0x275B2C: "mov w20, w1", 0x275B6C: "cmp w20, #2",
        0x275B70: "b.gt #0x275ba0", 0x275B78: "b.eq #0x275d38", 0x275B8C: "mov w1, #3",
        0x275B90: "b #0x2762c0", 0x275BA0: "cmp w20, #3", 0x275BA4: "b.eq #0x276038",
        0x275BA8: "cmp w20, #4", 0x275BAC: "b.ne #0x2762dc", 0x275D78: "mov w1, #2",
        0x275D8C: "movk x16, #0x6d69, lsl #48", 0x275D90: "blraa x8, x16", 0x275EC4: "mov w1, #1",
        0x275ECC: "bl #0x2a3348", 0x275F50: "bl #0x26c1f4", 0x2A3340: "str w1, [x0, #0x18]",
        0x2A336C: "ldrb w8, [x22, #0x370]", 0x2A3374: "tbz w8, #0, #0x2a34a4",
        0x2A33A8: "ldp x26, x27, [x9, #8]", 0x2A3474: "csel x8, x26, x27, ne",
        0x2A34A0: "strb wzr, [x22, #0x370]", 0x276074: "mov w1, wzr", 0x276078: "bl #0x2a3348",
        0x2760D8: "blraa x8, x16", 0x276104: "add x0, x20, #0x2d4", 0x276108: "mov w2, #0x24",
        0x27610C: "strb wzr, [x20, #0x2fc]", 0x276110: "bl #0x583c",
        0x276114: "ldr w8, [x19, #0x18]", 0x276118: "cmp w8, #3", 0x27611C: "b.eq #0x276158",
        0x276154: "bl #0x583c", 0x2761A8: "bl #0x33b420", 0x2761AC: "cbz w0, #0x2761c8",
        0x2761B0: "adrp x0, #0x83b000", 0x2761B4: "add x0, x0, #0x1bf",
        0x2761B8: "add x1, sp, #0x1c", 0x2761BC: "mov w2, #4", 0x2761C0: "bl #0x19fc0",
        0x2761C4: "tbnz w0, #0, #0x2762b4", 0x276204: "bl #0x274268", 0x27620C: "bl #0x2741b0",
        0x276234: "blraa x8, x17", 0x27628C: "mov w0, #0x3033", 0x276290: "mov x1, xzr",
        0x276294: "mov w2, wzr", 0x2762A0: "movk w0, #0x4431, lsl #16", 0x2762A4: "bl #0x1a2724",
        0x2762A8: "adrp x8, #0xb33000", 0x2762AC: "mov w9, #1", 0x2762B0: "strb w9, [x8, #0x371]",
        0x2762BC: "mov w1, #1", 0x2762D0: "movk x16, #0x6d69, lsl #48", 0x2762D4: "blraa x8, x16",
        0x275C24: "str wzr, [x19, #0x1c]", 0x275C74: "add x0, x21, #0x2d4",
        0x275C78: "mov w2, #0x24", 0x275C7C: "strb wzr, [x21, #0x2fc]", 0x275C80: "bl #0x583c",
        0x275C88: "bl #0x274268", 0x275C90: "bl #0x2741b0", 0x275D08: "mov w0, #0x3033",
        0x275D10: "mov w2, wzr", 0x275D1C: "movk w0, #0x4431, lsl #16", 0x275D20: "bl #0x1a2724",
        0x275D28: "adrp x8, #0xb33000", 0x275D2C: "mov w9, #1", 0x275D30: "strb w9, [x8, #0x371]",
        0x275D34: "b #0x2762dc", 0x25F188: "ret", 0x25F184: "ret", 0x274280: "ldr w8, [x0, #0x26c]",
        0x2743CC: "ldrb w8, [x19, #0x2fc]", 0x274408: "bl #0x26c1f4", 0x274464: "bl #0x2693bc",
        0x274478: "bl #0x2694ac", 0x2745A4: "adrp x3, #0x836000", 0x2745B0: "add x3, x3, #0x7bc",
    })
    e = cfg(d, 0x275AF8, 0x276310)
    mandatory(e, 0x276038, 0x2762D4, 0x276078, 0x276110, 0x2761A8, 0x2762BC)
    mandatory(e, 0x276038, 0x2762B0, 0x276204, 0x27620C, 0x2762A4)
    mandatory(e, 0x275BB0, 0x275D34, 0x275C80, 0x275C88, 0x275C90, 0x275D20, 0x275D30)
    assert not reachable(e, 0x275BB0, 0x2761A8)
    assert not reachable(e, 0x275B84, 0x2762A4)
    assert reachable(e, 0x2761C4, 0x2762D4, omit=0x276204)
    assert not reachable(e, 0x2761C8, 0x2762D4, omit=0x276204)
    verify(d, {
        0x1A2740: "adrp x8, #0xb33000", 0x1A2744: "ldrb w8, [x8, #0x384]",
        0x1A274C: "tbz w8, #0, #0x1a28f4", 0x1A2908: "adrp x0, #0x824000",
        0x1A2910: "add x0, x0, #0x460", 0x1A2920: "b #0x1a2950", 0x1A2954: "bl #0x2a6ac",
        0x2999B4: "adrp x8, #0xb33000", 0x2999B8: "mov w9, #1", 0x2999C0: "strb w9, [x8, #0x384]",
        0x332D78: "bl #0x269654", 0x2696E8: "mov w8, #0x1e34", 0x2696F4: "tbnz w9, #0, #0x26a2f0",
        0x26A2F0: "ldr x21, [x19, #0x1c8]", 0x26A2F4: "cbz x21, #0x26a3a8",
        0x26A330: "adrp x20, #0xb33000", 0x26A334: "ldrb w8, [x20, #0x371]",
        0x26A33C: "b.ne #0x26a3a8", 0x26A364: "blraa x8, x16", 0x26A368: "mov x8, #-0x5a68",
        0x26A380: "adrp x1, #0x83b000", 0x26A38C: "ldr x9, [x16, #0x8c0]",
        0x26A394: "add x1, x1, #0x266", 0x26A39C: "movk x17, #0x26d6, lsl #48",
        0x26A3A0: "blraa x9, x17", 0x26A3A4: "strb wzr, [x20, #0x371]",
        0x29E968: "adrp x9, #0xb33000", 0x29E974: "ldrb w8, [x9, #0x384]",
        0x29E978: "tbz w8, #0, #0x29e9a0", 0x29E984: "cmp x8, #0x3f", 0x29E98C: "ldrb w10, [x1, x8]",
        0x29E994: "strb w10, [x9, x8]", 0x29E9B4: "mov x17, #0x8b8",
        0x29E9E0: "movk x16, #0x8e42, lsl #48", 0x29E9E4: "braa x2, x16", 0x28E63C: "ret",
        0x29E9E8: "mov w0, #0x3036", 0x29E9FC: "movk w0, #0x4431, lsl #16",
        0x29EA00: "mov w2, #0x40", 0x29EA04: "strb wzr, [x9, x8]", 0x29EA08: "bl #0x1a2724",
    })
    e = cfg(d, 0x269654, 0x26A4E8)
    mandatory(e, 0x269654, 0x26A3A4, 0x26A2F0, 0x26A334, 0x26A3A0)
    assert reachable(e, 0x2696F4, 0x26A334, omit=0x269700)
    assert not reachable(e, 0x26A3A8, 0x26A3A0)


def curves(d):
    """Follow the actual short replacement curve all the way to WPC."""
    assert d.startswith(b"display-backlight-compensation-v1\0", 0x8468A5)
    for a, name in [(0x832573, b"DBCl"), (0x832539, b"UBCl")]:
        assert d.startswith(b"Error in setting up table for " + name, a)
    slot(d, MAIN, 0xB00, 0x260464, 0x3B8D)
    slot(d, MAIN, 0xAE8, 0x26047C, 0xF258)
    slot(d, DISPLAY, 0x4E0, 0x29665C, 0xEA67)
    slot(d, SECONDARY, 0x590, 0x3004C0, 0x239)
    slot(d, 0x875348, 0, 0x251528, 0x9C8B)
    slot(d, 0x875348, 8, 0x252AE4, 0x958A)
    for off, dest, tag in [
            (0x18, 0x205994, 0xE027), (0x28, 0x207BF8, 0x2B04),
            (0x38, 0x2056D0, 0x8ED6), (0x50, 0x207B38, 0xDB74),
            (0x70, 0x2077A4, 0xEB42), (0x78, 0x2076C4, 0x8B84),
            (0x80, 0x2075E0, 0xA7EA)]:
        slot(d, BACKLIGHT, off, dest, tag)
    assert struct.unpack_from("<8I", d, 0x3B0CA4) == (
        0, 0, 65536, 65536, 65536, 65536, 3014656, 39190528)
    # MAIN+0x110 and WPC+0xe8 refer to the same curve manager.
    verify(d, {
        0x3229C8: "stp xzr, xzr, [x23, #0x18]", 0x3229DC: "adrp x16, #0x8a0000",
        0x3229E0: "add x16, x16, #0x940", 0x3229F4: "str x16, [x23]", 0x322A1C: "and w8, w8, #0xf8",
        0x322A20: "orr w8, w8, #1", 0x322A24: "strb w8, [x23, #0x68]",
        0x322A28: "ldr x16, [x0, #0x88]!", 0x322A3C: "stp x17, xzr, [x23, #0x58]",
        0x322A4C: "mov x1, x23", 0x322A50: "movk x16, #0x9c8b, lsl #48", 0x322A54: "blraa x8, x16",
        0x322A5C: "str x23, [x19, #0x110]", 0x251528: "ldr x16, [x0, #-0x88]!",
        0x25152C: "str x1, [x0, #0xe8]", 0x2741C4: "ldr x22, [x0, #0x110]",
        0x2741E0: "mov x17, #0xb00", 0x2741EC: "movk x16, #0x3b8d, lsl #48",
        0x2741F8: "ldr x20, [x19, #0x110]", 0x27420C: "mov x17, #0xae8",
        0x27421C: "movk x16, #0xf258, lsl #48", 0x27423C: "ldr x8, [x16, #0x70]!",
        0x274248: "movk x16, #0xeb42, lsl #48", 0x27424C: "blraa x8, x16",
        0x2077F0: "str xzr, [x19, #0x20]", 0x207804: "adrp x2, #0x846000",
        0x20781C: "add x2, x2, #0x8a5", 0x207828: "blraa x8, x16", 0x207868: "str x0, [x19, #0x20]",
        0x20786C: "ldrb w8, [x19, #0x68]", 0x207870: "and w9, w8, #0xfffffffb",
        0x207874: "strb w9, [x19, #0x68]", 0x207878: "tbz w8, #1, #0x207884",
        0x20787C: "ldr x8, [x19, #0x60]", 0x207880: "cbnz x8, #0x207888", 0x207884: "mov x8, x0",
        0x207894: "str x8, [x19, #0x18]", 0x254720: "ldr x0, [x20, #0xe8]",
        0x25473C: "ldr x8, [x16, #0x80]!", 0x254740: "movk x16, #0xa7ea, lsl #48",
        0x254744: "blraa x8, x16", 0x20763C: "str x19, [x20, #0x20]",
        0x2551F8: "ldr x0, [x20, #0xe8]", 0x255214: "ldr x8, [x16, #0x78]!",
        0x255218: "movk x16, #0x8b84, lsl #48", 0x25521C: "blraa x8, x16",
        0x207728: "str x21, [x20, #0x60]", 0x2554F8: "ldr x23, [x24, #0xe8]",
        0x255514: "mov x17, #0x590", 0x255520: "movk x16, #0x239, lsl #48",
        0x255524: "blraa x8, x16", 0x255528: "ldrb w8, [x23, #0x68]",
        0x255538: "tbnz w9, #0, #0x255598", 0x255550: "strb w8, [x23, #0x68]",
        0x255554: "cbz w0, #0x255560", 0x255558: "ldr x8, [x23, #0x60]",
        0x25555C: "cbnz x8, #0x255564", 0x255560: "ldr x8, [x23, #0x20]",
        0x255574: "str x8, [x23, #0x18]",
    })
    verify(d, {
        0x1E4EFC: "b.ne #0x1e5d14", 0x2742A4: "ldrb w8, [x19, #0x29c]",
        0x2742F4: "ldrb w8, [x19, #0x2cc]", 0x3229C0: "ldr x0, [x19, #0x3d20]",
        0x3229E4: "add x16, x16, #0x10", 0x2051F4: "mov x22, x2", 0x205264: "mov x21, x5",
        0x205268: "mov x20, x4", 0x20526C: "mov x23, x3", 0x205270: "mov w24, w1",
        0x2052CC: "stp x8, x9, [x19, #0x38]", 0x2052D0: "str w10, [x19, #0x30]",
        0x2052E4: "add x10, x23, x23, lsl #1", 0x2052EC: "add x2, x22, x10, lsl #2",
        0x205304: "stp x22, x2, [x29, #-0x68]", 0x205330: "stp x20, x2, [x29, #-0x68]",
        0x2559D4: "mov w9, #0x33", 0x2559DC: "mov w11, #0x80000",
        0x2559E0: "str w11, [x10, x8, lsl #2]",
    })
    # A500 parameter 23 accepts a list of value/selector pairs.
    verify(d, {
        0x1E5AA4: "mov x1, x21", 0x1E5AA8: "mov x2, x23", 0x1E5ABC: "bl #0x1e6420",
        0x1E6430: "mov x17, #0x4e0", 0x1E643C: "movk x16, #0xea67, lsl #48",
        0x29668C: "add x8, x19, x21, lsl #3", 0x296690: "ldp w2, w1, [x8]", 0x296694: "cmp w1, #3",
        0x296698: "b.eq #0x2966bc", 0x29669C: "cmp w1, #4", 0x2966A0: "b.ne #0x2966dc",
        0x2966B4: "mov w1, #0x1e", 0x2966CC: "mov w1, #0x1d", 0x2966D4: "bl #0x1a3664",
        0x2966DC: "ldr x0, [x20, #0x6330]", 0x2966E0: "bl #0x274e58",
        0x274E84: "ldr x8, [x8, #0x108]", 0x274EB8: "cmp w1, #2", 0x274EBC: "b.eq #0x274ef0",
        0x274EC8: "ldr x8, [x8, #0xc0]", 0x274ED4: "ldr x8, [x8, #0xc8]",
        0x274EF0: "ldr x8, [x8, #0x110]", 0x274EFC: "cmp w2, #0", 0x274F10: "ldr x9, [x16, #0x50]!",
        0x274F14: "cset w1, ne", 0x274F18: "movk x16, #0xdb74, lsl #48", 0x274F1C: "blraa x9, x16",
        0x207B4C: "cbz w1, #0x207b94", 0x207B54: "ldr x0, [x20, #0xf38]",
        0x207B58: "cbnz x0, #0x207b8c", 0x207B64: "cbz x0, #0x207bf4",
        0x207B68: "adrp x2, #0x3b0000", 0x207B6C: "adrp x4, #0x3b0000",
        0x207B70: "add x2, x2, #0xca4", 0x207B74: "add x4, x4, #0xcbc", 0x207B78: "mov w1, #2",
        0x207B7C: "mov w3, #2", 0x207B80: "mov w5, #2", 0x207B84: "bl #0x2051cc",
        0x207B88: "str x0, [x20, #0xf38]", 0x207B8C: "str x0, [x19, #0x18]", 0x207B90: "b #0x207bb8",
        0x207B94: "ldrb w8, [x19, #0x68]", 0x207B98: "tbz w8, #1, #0x207ba4",
        0x207B9C: "ldr x8, [x19, #0x60]", 0x207BA0: "cbnz x8, #0x207ba8",
        0x207BA4: "ldr x8, [x19, #0x20]", 0x207BB4: "str x8, [x19, #0x18]",
        0x207BB8: "ldr x0, [x19, #0x58]", 0x207BD0: "ldr x1, [x16, #8]!",
        0x207BE0: "movk x16, #0x958a, lsl #48", 0x207BE4: "braa x1, x16",
        0x252AE4: "ldur w9, [x0, #-0x68]", 0x252AF0: "mov w10, #0x420", 0x252AF4: "orr w9, w9, w10",
        0x252AF8: "stur w9, [x8, #-0x68]",
    })
    # On the enabled path, three planes of 17 entries, an axis, 16 steps and a scalar.
    verify(d, {
        0x255840: "tbz w21, #4, #0x255b4c", 0x255844: "tbz w8, #5, #0x255acc",
        0x255850: "cbz x0, #0x2559ac", 0x255864: "ldr x8, [x16, #0x28]!",
        0x255868: "movk x16, #0x2b04, lsl #48", 0x255870: "cbz w0, #0x2559ac",
        0x207BF8: "ldrb w8, [x0, #0x10]", 0x207BFC: "tbnz w8, #1, #0x207c08",
        0x207C08: "ldrb w8, [x0, #0x68]", 0x207C0C: "and w0, w8, #1",
        0x25589C: "tbz w8, #0, #0x2559cc", 0x2558BC: "cbz w0, #0x2559cc",
        0x2558D4: "ldr x8, [x16, #0x18]!", 0x2558D8: "movk x16, #0xe027, lsl #48",
        0x2558DC: "blraa x8, x16", 0x2558E0: "cmp w0, #0x12", 0x2558E4: "b.lo #0x255e98",
        0x2558EC: "bl #0x2562bc", 0x205994: "ldr x8, [x0, #0x18]", 0x205998: "ldr w0, [x8, #0x30]",
        0x255EBC: "cmp x22, x23", 0x255EC0: "b.hs #0x255ef0", 0x255EC4: "ldr x0, [x27, #0xe8]",
        0x255EC8: "mov w1, w22", 0x255EE4: "ldr x8, [x16, #0x38]!",
        0x255EE8: "movk x16, #0x8ed6, lsl #48", 0x255EEC: "blraa x8, x16", 0x255EF4: "mov w9, #3",
        0x255EFC: "add x11, x8, x8, lsl #4", 0x255F04: "add x11, x11, x22",
        0x255F08: "lsl w10, w10, #3", 0x255F0C: "str w10, [x28, x11, lsl #2]",
        0x255F14: "b.ne #0x255ef8", 0x255F4C: "str w9, [x25, x22, lsl #2]",
        0x255F78: "str w9, [x10, x8, lsl #2]", 0x255F80: "cmp x22, #0x11",
        0x255F84: "b.ne #0x255ebc", 0x255A70: "mov w26, #0x80", 0x255A74: "movk w26, #0x90, lsl #16",
        0x255A7C: "add w1, w26, #0x488", 0x255A84: "mov w3, #0x33", 0x255A88: "bl #0x1a3a7c",
        0x255A90: "add w1, w26, #0x404", 0x255A98: "mov w3, #0x11", 0x255A9C: "bl #0x1a3a7c",
        0x255AA4: "add w1, w26, #0x448", 0x255AAC: "mov w3, #0x10", 0x255AB0: "bl #0x1a3a7c",
        0x255ACC: "tbz w8, #0xa, #0x255b4c", 0x255AD0: "ldr x22, [x24, #0xe8]",
        0x255AD8: "ldr x0, [x22, #0x18]", 0x255AE4: "bl #0x207a6c", 0x255B20: "cmp w8, #0x3ff",
        0x255B28: "csel w8, w8, w9, lo", 0x255B2C: "add w1, w26, #0x400", 0x255B34: "mov w3, #1",
        0x255B3C: "bl #0x1a3a7c",
    })
    lengths = [word(d, at) >> 5 & 0xFFFF for at in (0x255A84, 0x255A98, 0x255AAC, 0x255B34)]
    offsets = [(word(d, at) >> 10) & 0xFFF for at in (0x255A7C, 0x255A90, 0x255AA4, 0x255B2C)]
    windows = sorted((0x900080 + k, n) for k, n in zip(offsets, lengths))
    assert windows == [(0x900480, 1), (0x900484, 17), (0x9004C8, 16), (0x900508, 51)]
    return {hex(a): n for a, n in windows}


def main():
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    d = raw[4096:]
    host_cleanup()
    transitions(d)
    print(json.dumps({
        "static_only": True, "factory_reset_predecessor": "UserCalibration_EraseEAN",
        "power_on_request_cleanup": "D106 removes IOMFBLaunchFDRUserCal",
        "curve_destination_words": curves(d),
        "hardware_adoption": "not tested",
    }, indent=2))


if __name__ == "__main__":
    main()
