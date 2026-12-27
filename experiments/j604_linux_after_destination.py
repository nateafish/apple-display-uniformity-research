"""Static J604 26B123 register stream provenance. No device or firmware execution.

Verify the object relationships between the display description and the
destination of a pack. Do not calculate or print any physical addresses.
"""
import argparse
from hashlib import sha256
from pathlib import Path
from struct import unpack_from

from j604_blm_builds import REFERENCE
from pza_timing_override import verify


def audit(raw):
    if not __debug__ or sha256(raw).hexdigest() != REFERENCE:
        raise ValueError("Unmodified public 26B123 DCP and assertions required")
    d = raw[4096:]
    for pc, name in ((0x841FD9, b"adisp-register-len"), (0x841FEC, b"adisp-register"),
                     (0x841FFB, b"service-node-match")):
        assert d.startswith(name+b"\0", pc)
    # Resolve the interface views used by the descriptor and its map.
    assert unpack_from("<q", d, 0x870418-0x18)[0] == 0x30
    assert unpack_from("<q", d, 0x8704F8-0x50)[0] == -0x30
    for base, slot, target in ((0x870760, 0xB0, 0x2555C0), (0x8704F8, 0x40, 0x253F88),
                               (0x8703C8, 0x20, 0x253A20)):
        assert unpack_from("<I", d, base+slot)[0] == target
    # Single matching table entries for the two outer calls in this image.
    for tag, where in ((0x8011F71D, 0x870810), (0x8011E704, 0x8703E8)):
        assert [i for i in range(0x388210, len(d)-7, 8)
                if unpack_from("<I", d, i+4)[0] == tag] == [where]
    verify(d, {
        # The property and fallback paths both supply a base and length.
        0x27FB2C: "adrp x0, #0x841000", 0x27FB34: "add x0, x0, #0xffb",
        0x27FB4C: "bl #0x336e9c", 0x27FB50: "cbz w0, #0x27fb90",
        0x27FB58: "cbz w8, #0x27fb90", 0x27FB5C: "adrp x0, #0x841000",
        0x27FB60: "add x0, x0, #0xfec", 0x27FB64: "add x1, sp, #0x20",
        0x27FB68: "bl #0x336f84", 0x27FB70: "adrp x0, #0x841000",
        0x27FB74: "add x0, x0, #0xfd9", 0x27FB78: "add x1, sp, #0x28",
        0x27FB7C: "bl #0x336f84", 0x27FB80: "cbz w20, #0x27fb90",
        0x27FB84: "cbz w0, #0x27fb90", 0x27FB88: "ldp x1, x2, [sp, #0x20]",
        0x27FB8C: "b #0x27fc00", 0x27FBF8: "mov w2, #0x2800000",
        0x27FC04: "mov w3, #0x100", 0x27FC18: "ldr x8, [x16, #0xb0]!",
        0x27FC1C: "movk x16, #0xf71d, lsl #48", 0x27FC20: "blraa x8, x16",
        0x27FC24: "str x0, [x19, #0x5f10]", 0x27FC28: "cbz x0, #0x27fd14",
        # New descriptor starts with no cached mapping. The stored flags
        # and the first map request both use 0x100, so their union is 0x100.
        0x2555E4: "mov x0, x1", 0x2555E8: "mov x1, x2", 0x2555EC: "mov w2, w3",
        0x2555F0: "mov w19, w3", 0x2555F4: "bl #0x25460c", 0x2555FC: "mov w1, w19",
        0x254620: "mov x20, x0", 0x254628: "mov w19, w2", 0x25462C: "mov x21, x1",
        0x254648: "adrp x16, #0x870000", 0x25464C: "add x16, x16, #0x400",
        0x254650: "add x16, x16, #0x18", 0x254660: "str x16, [x22]",
        0x254664: "adrp x16, #0x870000", 0x254668: "add x16, x16, #0x400",
        0x25466C: "add x16, x16, #0xf8", 0x25467C: "str x16, [x22, #0x30]",
        0x254694: "stp xzr, x20, [x22, #0x10]", 0x25469C: "str w19, [x22, #0x28]",
        0x2546A8: "str x21, [x22, #0x20]", 0x25560C: "ldur x8, [x16, #-0x18]",
        0x255610: "add x20, x0, x8", 0x255628: "ldr x8, [x16, #0x40]!",
        0x255630: "blraa x8, x16", 0x255638: "mov x19, x0", 0x25565C: "mov x0, x19",
        0x253F98: "ldur x9, [x16, #-0x50]", 0x253F9C: "add x8, x0, x9",
        0x253FA0: "mov x0, x8", 0x253FA4: "b #0x253fa8", 0x253FBC: "ldr x0, [x0, #0x10]",
        0x253FC0: "cbnz x0, #0x253fdc", 0x253FC4: "ldr w9, [x19, #0x28]",
        0x253FC8: "ldp x0, x8, [x19, #0x18]", 0x253FCC: "orr w2, w9, w1",
        0x253FD4: "bl #0x254008", 0x253FD8: "str x0, [x19, #0x10]",
        0x253FF8: "ldr x0, [x19, #0x10]",
        # With those flags w23 = 0x600. The selected call has a specific
        # device-mapping diagnostic. The stream gets the returned address.
        0x254024: "mov w19, w2", 0x254060: "mov w3, w19",
        0x254068: "adrp x16, #0x870000", 0x25406C: "add x16, x16, #0x330",
        0x254070: "add x16, x16, #0x98", 0x254084: "str x16, [x0, #0x10]",
        0x254088: "bl #0x253a70", 0x253AA8: "mov w9, #0x700",
        0x253AAC: "mov w21, w3", 0x253AB8: "bic w23, w9, w3",
        0x253AE4: "cbnz w23, #0x253b3c", 0x253B40: "tbnz w21, #8, #0x253b68",
        0x253B80: "bl #0x2f408", 0x253B84: "str x0, [x19, #0x30]",
        0x253B88: "cbz x0, #0x253bbc", 0x253BBC: "adrp x0, #0x830000",
        0x253BC0: "add x0, x0, #0xc1b", 0x27FC3C: "ldr x0, [x19, #0x5f10]",
        0x27FC4C: "ldr x16, [x0, #0x10]!", 0x27FC54: "str x0, [x20, #0x20]",
        0x27FC6C: "ldr x0, [x20, #0x20]", 0x27FC80: "ldr x8, [x16, #0x20]!",
        0x27FC84: "movk x16, #0xe704, lsl #48", 0x27FC88: "blraa x8, x16",
        0x253A20: "ldr x0, [x0, #0x20]", 0x27FC8C: "str x0, [x20]",
        0x27FC94: "str x20, [x19, #0x5f38]", 0x28AE10: "ldr x0, [x0, #0x5f38]",
        0x2C4958: "mov x20, x1", 0x2C5408: "ldr w10, [x20, #0xc]",
        0x2C5414: "ldr x11, [x20]", 0x2C5418: "add w1, w10, w9",
        0x2C5420: "str w22, [x11, w9, uxtw]", 0x2C5424: "ldr x0, [x20, #0x18]",
    })
    assert b"RTK_vm_map_device" in d[0x830C1B:].split(b"\0", 1)[0]
    print("Display stream base comes from the device mapping on the traced success path.")
    print("No consumer timing or hardware readback inferred.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    audit(parser.parse_args().image.read_bytes())
