"""J604 26D5036l. Read pinned host and DCP code only, never open a service.

Check the AFK user command adapter, endpoint state and transport fragmentation.
Offsets are specific to the two digests, not runtime addresses.
"""
import hashlib
import json

import bcal_hibernate_static as host
from bcal_boot_order_static import DIGEST, dcp_file, slot, verify


def connections(k):
    # The default IOKit connection type and the AFK framework are distinct.
    # Separately, a framebuffer connection alone is not write authorization.
    host.verify(k, {
        0x9501908: "mov w19, #0x2c7", 0x950190C: "movk w19, #0xe000, lsl #16",
        0x9501918: "cmp w3, w8", 0x950191C: "b.ne #0x9501a74",
        0x9501A74: "mov x0, x19",
        0xAE98A14: "mov w23, #0x2c2", 0xAE98A18: "movk w23, #0xe000, lsl #16",
        0xAE98A50: "bl #0xae965ec", 0xAE98A54: "cbz w0, #0xae98ad4",
        0xAE98AD4: "sub w23, w23, #1", 0xAE98AD8: "mov x0, x23",
        0xAE966B4: "adrp x1, #0x7b13000", 0xAE966B8: "add x1, x1, #0x2a6",
        0xAE966BC: "bl #0xaeb26b8", 0xAE966C0: "cmp w0, #0", 0xAE966C4: "cset w0, ne",
    })
    assert k.startswith(b"com.apple.private.iomfb.set-block\0", 0x7B132A6 - host.BASE)
    symbols, _ = host.inspect(k)
    host.stub(k, 0xAEB26B8, 0xC5D1914)
    assert symbols[0xC5D1914] == "_IOTaskHasEntitlement"


def adapter(k):
    # Both user command paths pass their options into a legacy adapter.
    host.pointer(k, 0x8138C30 + 16 + 0x888, 0x94F7870, 0x68B6)
    host.pointer(k, 0x8138C30 + 16 + 0x8B8, 0x9501D8C, 0x0DFC)
    host.verify(k, {
        0x94FAAB0: "ldr w27, [x21, #0x30]", 0x94FAB58: "mov x7, x27",
        0x94FAB5C: "bl #0x9528da0", 0x94FAD38: "ldr w8, [x21, #0x10]",
        0x94FAD3C: "stp w9, w8, [sp, #0x38]", 0x94FAE60: "ldp w1, w7, [sp, #0x38]",
        0x94FAE78: "bl #0x9528da0", 0x9528DDC: "mov x22, x7",
        0x9528E24: "mov x17, #0x888", 0x9528E4C: "mov x7, x22",
        0x9528E54: "blraa x8, x16", 0x94F7898: "mov x28, x7",
        0x94F78C8: "bl #0x94f7a64", 0x94F7908: "tbz w28, #5, #0x94f7918",
        0x94F7914: "bl #0x951c850", 0x94F7918: "tbz w28, #2, #0x94f7934",
        0x94F7924: "bl #0x951c7e8", 0x94F7930: "bl #0x951c81c",
        0x94F79C0: "ldur x8, [x29, #-0x58]", 0x94F79C4: "str x8, [sp, #8]",
        0x94F79F0: "ldr x9, [x16, #0x8b8]", 0x94F79FC: "add x6, sp, #8",
        0x94F7A1C: "blraa x9, x17", 0x94F7A80: "str xzr, [sp, #8]",
        0x94F7A88: "mov w1, #0", 0x94F7A8C: "bl #0x951c850",
        0x94F7A94: "mov w1, #1", 0x94F7A98: "bl #0x951c7b4",
        0x94F7AA0: "mov w1, #1", 0x94F7AA4: "bl #0x951c7e8",
        0x94F7AAC: "mov w1, #1", 0x94F7AB0: "bl #0x951c81c",
        0x951C854: "eor w8, w1, #1", 0x951C85C: "and w9, w9, #0xfe",
        0x951C7B8: "mov w8, #2", 0x951C7EC: "mov w8, #4", 0x951C820: "mov w8, #8",
        0x951C8E0: "ubfx w0, w8, #5, #1", 0x951C924: "ubfx w0, w8, #6, #1",
    })


def endpoint(k):
    key = 0x74AB70C - host.BASE
    assert k[key:key+6] == b"state\0"
    host.verify(k, {
        0x9529970: "mov x21, x0", 0x9529FD0: "ldrb w0, [x21, #0xd2]",
        0x952A008: "adrp x1, #0x74ab000", 0x952A00C: "add x1, x1, #0x70c",
        0x95005B0: "ldrb w8, [x20, #0xd2]", 0x950036C: "cmp w8, #1",
        0x9500370: "b.ne #0x95003fc", 0x9500378: "bl #0x95005dc",
        0x95003B4: "b.eq #0x95003fc", 0x95003F0: "add x0, x19, #0xb8",
        0x95003F4: "mov w1, #6", 0x95003F8: "bl #0x95178f4",
        0x951798C: "strb w9, [x8, #0x1a]", 0x9519454: "cmp w9, #6",
        0x951945C: "mov w9, #1", 0x9519460: "strb w9, [x8, #0x1a]",
        0x9501DD0: "mov x19, x0", 0x9501DF0: "ldr x8, [x6]",
        0x9501E04: "bl #0x951c93c", 0x9501E44: "bl #0x951c840",
        0x9502204: "bl #0x95005dc", 0x9501FF4: "adrp x16, #0x9502000",
        0x9501FF8: "add x16, x16, #0x498", 0x950201C: "stp x19, x25, [sp, #0x68]",
        0x950202C: "ldur x9, [x29, #-0x88]", 0x9502034: "stp x9, x21, [sp, #0x88]",
        0x9502040: "add x1, sp, #0x30", 0x95024C4: "ldr x19, [x0, #0x38]",
        0x9502528: "ldrb w8, [x19, #0xd2]", 0x950252C: "cmp w8, #6",
        0x9502530: "b.ne #0x950255c", 0x9502570: "mov w9, #0x15",
        0x9502574: "mov w10, #0x2c2", 0x9502578: "movk w10, #0xe000, lsl #16",
        0x950257C: "orr w9, w10, w9", 0x9502580: "str w9, [x8, #0x18]",
        0x95025E8: "add x0, x19, #0xb8", 0x95025F0: "add x7, x20, #0x58",
        0x9502608: "bl #0x95199f0", 0x9519A18: "mov x20, x7",
        0x9519A54: "ldrb w8, [x19, #0x1a]", 0x9519A58: "sub w8, w8, #3",
        0x9519A60: "b.lo #0x9519afc", 0x9519A80: "mov x3, x20",
        0x9519A94: "bl #0x95163ec", 0x9516424: "mov x21, x3",
        0x9516480: "bl #0x951c8d8", 0x9516484: "cbz w0, #0x9516520",
        0x9516528: "bl #0x951c91c", 0x951652C: "cbz w0, #0x9516568",
    })


def split(k, d):
    host.verify(k, {
        0x9516630: "tbz w8, #0, #0x9516648", 0x9516640: "mov w3, #0x18",
        0x9516654: "mov w3, #8", 0x9519AA8: "bl #0x9516608",
        0x9519AC8: "mov w3, #0x10", 0x9519AE0: "bl #0x9517b50",
        0x951AC7C: "bl #0x9515c64", 0x951AC80: "cbz w0, #0x951ac90",
        0x951AC88: "mov w1, #0", 0x951AC8C: "bl #0x951c7b4",
        0x951ACA4: "bl #0x951b080", 0x951B180: "mov w9, #8",
        0x951B1A0: "stur w8, [x29, #-0x64]", 0x951B208: "bl #0x951c9b0",
        0x951B218: "bl #0x951c7d8", 0x951B21C: "tbz w0, #0, #0x951b244",
        0x951B174: "mov w22, #0x2d5", 0x951B178: "movk w22, #0xe000, lsl #16",
        0x951B220: "add w8, w22, #6", 0x951B224: "cmp w26, w8",
        0x951B228: "b.ne #0x951b27c", 0x951B23C: "bl #0x951b500",
        0x951B29C: "bl #0x951b500", 0x951B5FC: "mov w11, #0x404",
        0x951B688: "add w8, w8, #0x404", 0x951B68C: "str w8, [x19]",
    })
    for table in (0x84A490, 0x84A7B8):
        slot(d, table, 0x158, 0x447C0, 0xE97B)
    verify(d, {
        0x47BD4: "add x16, x16, #0xd8", 0x47BF0: "tbz w8, #0, #0x47c24",
        0x47C44: "ldr w9, [x19, #4]", 0x47C4C: "b.ne #0x47d70",
        0x48128: "cmp w22, w0", 0x4812C: "b.ne #0x48140",
        0x48138: "cmp w0, #4", 0x4813C: "b.ne #0x48148",
        0x48160: "mov x17, #0x158", 0x48174: "blraa x8, x16",
        0x4817C: "strb w0, [x19, #0x18]", 0x447C0: "add x0, x0, #0x58",
        0x447C4: "b #0x3f114", 0x3F130: "ldr w10, [x1, #4]",
        0x3F150: "b.ne #0x3f178", 0x3F1D8: "b #0x3f460",
        0x3F1F4: "ldr w23, [x21, #4]", 0x3F20C: "bl #0x847608",
        0x3F258: "cmp x11, x10", 0x3F25C: "b.hi #0x3f3bc",
        0x3F2BC: "ldrb w8, [x25], #1", 0x3F2C0: "strb w8, [x26]",
        0x3F35C: "ldr w8, [x21, #4]", 0x3F364: "cmp x10, x8",
        0x3F368: "b.ne #0x3f3a8", 0x3F384: "bl #0x3f460",
        0x3F48C: "subs x22, x27, #0x10", 0x3F524: "cmp w8, #1",
        0x3F580: "sub x9, x22, #8", 0x3F58C: "tbnz w10, #0, #0x3f710",
        0x3F590: "stp x9, x8, [x21, #0x50]", 0x3F594: "b #0x3f7a4",
    })


def main():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    k = host.boot_image()
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    connections(k)
    adapter(k)
    endpoint(k)
    split(k, raw[4096:])
    total = 24472 + 16 + 8
    print(json.dumps(dict(build="26D5036l", static_only=True, required_state=6,
                          inline_bytes=total, full_chunks_and_tail=divmod(total, 0x404),
                          hardware_delivery=None)))


if __name__ == "__main__":
    main()
