"""26D5036l, J604. Ordinary macOS LUS read path in files, never a live call.

Inspect the shared cache and two pinned staged executables. No framebuffer open,
IOKit calls, active sampling, system changes or panel records. All object and
operation names below concern only the ordinary read path.
"""
from struct import unpack_from

import bcal_hibernate_static as host
import j604_bcal_gate as gate
from j604_calibrator_toolbox import B, FB, IO, Images
from j604_lus_readers import registrations
from j604_dual_reload import sources
from j604_calibration_blocks import functions


def framework(v):
    funcs, labels = functions()
    for name, off in (("_IOMobileFramebufferGetBlock", 0x3070),
                      ("_kern_GetBlock", 0x9648),
                      ("_IOMobileFramebufferGetBlockSize", 0x3128),
                      ("_kern_GetBlockSize", 0x99c8)):
        assert labels[name] == B+off and name in funcs
        v.label(FB, B+off, name)
    v.check({B+i: text for i, text in {
        0x3074: "ldr x6, [x0, #0xf60]", 0x307c: "braaz x6",
        0x55ec: "adrp x16, #0x1b6cc9000", 0x55f0: "add x16, x16, #0x648",
        0x55f8: "str x16, [x0, #0xf60]", 0x9690: "add w21, w5, #2",
        0x9708: "ldr w12, [x24, x9, lsl #2]", 0x9710: "str x12, [x22, w11, uxtw #3]",
        0x975c: "mov w1, #0x4f", 0x9778: "bl #0x1b811c720",
        0x312c: "ldr x3, [x0, #0xfe0]", 0x9a1c: "mov w1, #0x60",
    }.items()})
    v.label(IO, v.stub(0x1b811c720), "_IOConnectCallMethod")


def kernel(k):
    sym, _ = host.inspect(k)
    # Named ordinary read, set and size entries are distinct. Inspect only
    # the address of the adjacent entry to rule out a one-slot mix-up.
    for i, name, pc in [(78, "s_set_block", 0xae989f8), (79, "s_get_block", 0xae98af0),
                        (96, "s_get_block_size", 0xae98d74)]:
        host.pointer(k, 0x862e6d0+i*40, pc)
        assert name in sym[pc]
    for table in (0x827a598, 0x827b6f8, 0x827c898, 0x8628480):
        host.pointer(k, table+0xa68, 0xae66640, 0x09f0)
        host.pointer(k, table+0xd38, 0xae7c1dc, 0x3719)
        host.pointer(k, table+0xbf0, 0xae77e78 if table == 0x8628480 else 0x9b27044, 0xfd64)
        start = unpack_from("<Q", k, table-host.BASE+0x900)[0]
        assert "wait_for_start_complete" in sym[host.BASE+(start & 0x3fffffff)]
    host.verify(k, {
        0xae98034: "mov x17, #0x900", 0xae98048: "cbz w0, #0xae9805c",
        0xae9805c: "adrp x3, #0x862e000", 0xae98060: "add x3, x3, #0x6d0",
        0xae98070: "mov w4, #0x65", 0xae98af4: "ldr x6, [x2, #0x58]",
        0xae98b00: "subs w5, w8, #2", 0xae98b1c: "ldr w8, [x9]",
        0xae98b20: "ldr w3, [x9, #8]", 0xae98b28: "csel x4, xzr, x10, eq",
        0xae98b34: "ldr w7, [x2, #0x60]", 0xae98b48: "mov x17, #0xa68",
        0xae98ddc: "mov x17, #0xa98", 0xae66670: "cmp w2, #0xbc",
        0xae66680: "cmp w2, #0x87", 0xae66710: "tbz w8, #0, #0xae66798",
        0xae667f8: "ldr x9, [x16, #0xd38]", 0xae7c24c: "cmp w23, #9",
        0xae7c2a8: "cmp x20, #1, lsl #12", 0xae7c2e0: "stp w26, w25, [sp, #0x28]",
        0xae7c2fc: "str x11, [x10, x8, lsl #3]", 0xae7c30c: "str w23, [sp, #0x70]",
        0xae7c310: "stur x20, [sp, #0x74]", 0xae7c338: "mov w1, #0x3932",
        0xae7c33c: "movk w1, #0x4134, lsl #16", 0xae7c340: "mov w3, #0x5c",
        0xae7c348: "mov w5, #0x1004", 0xae7c370: "ldr w0, [x19, #0x1000]",
    })
    host.stub(k, 0xae8e6a4, 0xaea0244)


def firmware(d):
    registered = registrations(d, sources.D)
    gate.slot(d, gate.DISPLAY, 0x3d8, 0x2971f8, 0x4841)
    for low, length, count, block, table, predicate, reader in (
            (0x2cfb58, 68, 4, 54, 0x87b7c8, 0x2d6b98, 0x2d6ef4),
            (0x2cfc20, 76, 1, 55, 0x87b8b0, 0x2d622c, 0x2d6588)):
        gate.verify(d, {
            low: f"mov w8, #{block:#x}", low+4: f"movi v0.2s, #{count}",
            low+0x24: "str w8, [x0, #0x1c]", low+0x28: f"mov w8, #{length:#x}",
            low+0x34: "strb wzr, [x0, #0x18]", low+0x38: "str d0, [x0, #0x30]",
            low+0x3c: "str w8, [x0, #0x38]", low+0x50: "adrp x16, #0x87b000",
            low+0x54: f"add x16, x16, #{table-0x87b010:#x}", low+0x58: "add x16, x16, #0x10",
        })
        gate.slot(d, table, 0x90, predicate, 0xa0ce)
        gate.slot(d, table, 0x58, reader, 0x6570)
        gate.verify(d, {
            predicate: "ldr x8, [x0, #0x40]", predicate+8: "cset w0, ne",
            reader+0x20: "ldr w9, [x0, #0x30]", reader+0x2c: "ldr w9, [x0, #0x34]",
            reader+0x38: "ldr w9, [x0, #0x38]", reader+0x40: f"b.ne #{reader+0x7c:#x}",
            reader+0x170: "ldr x6, [x9, #0x40]", reader+0x174: "ldr x0, [x9, #0x60]",
        })
        assert registered[block][0] == length and registered[block][1]
    assert not registered[47][1] and not registered[70][1]
    gate.verify(d, {
        0x1f5a28: "ldr w8, [x21, #0x50]", 0x1f5ad0: "ldur x8, [x21, #0x54]",
        0x1f5ad8: "ldp w2, w3, [x21, #8]", 0x1f5ae8: "mov x17, #0x3d8",
        0x1f5b08: "add x4, x21, #0x10", 0x1f5b10: "blraa x10, x16",
        0x1f5b14: "bl #0x1de370", 0x1f5b18: "str w0, [x20, #0x1000]",
        0x297284: "bl #0x2753a8", 0x2753a8: "cbz w3, #0x2753b4",
        0x27542c: "mov w2, wzr", 0x275480: "bl #0x1dca04",
        0x1dcddc: "ldr x10, [x16, #0x58]!",
    })


def check(v, k, d):
    framework(v)
    kernel(k)
    firmware(d)
    print("PASS. Local 26D5036l ordinary GetBlock and GetBlockSize have different entries.")
    print("A492 request/reply sizes 92/4100. Slots for 54 and 55 require 4/68 and 1/76.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    check(Images(), host.boot_image(), gate.image())
