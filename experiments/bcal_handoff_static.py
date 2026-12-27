"""Compare display enable on iBoot hardware start and OS attach, J604 26D5036l.

Checks the staged DCP image, not running hardware. A taken equality branch
is conditional on the post-log reload. It does not imply BCAL persistence.
"""
from hashlib import sha256

from bcal_boot_order_static import (
    DCP_PARTS, DIGEST, DISPLAY, MAIN, calls, cfg, code, dcp_file,
    mandatory, reachable, slot, verify,
)
from bcal_lifetimes_static import module_lifetime, repeats, startup


def check(d):
    startup(d)
    repeats(d)
    module_lifetime(d)
    slot(d, DISPLAY, 0x38, 0x29998C, 0x50CA)
    slot(d, MAIN, 0x870, 0x261A14, 0x8DDC)
    slot(d, MAIN, 0x300, 0x317398, 0x8048)
    for addr, name in {
        0x83844A: b"%s: current state: %d, requested state: %d",
        0x838476: b"set_device_enabled_gated",
        0x8384BE: b"%s: Created AP Services",
        0x8384D7: b"virtual bool UnifiedPipeline::start_ios_gated()",
        0x83852D: b"%s: Flushed RTPs",
        0x838554: b"%s: start_hardware_boot failed.",
        0x838575: b"iomfb_override_headless_poweroff",
        0x838663: b"bool UnifiedPipeline::start_hardware_iboot_gated()",
    }.items():
        assert d.startswith(name, addr), hex(addr)

    verify(d, {
        0x283174: "mov x19, x0", 0x283640: "mov x0, x19",
        0x283644: "mov w1, #1", 0x283654: "bl #0x2843a8",
        0x2838F8: "ldr x0, [x19, #0x6330]", 0x283910: "ldr x8, [x16, #0x38]!",
        0x283914: "movk x16, #0x24bf, lsl #48", 0x283918: "blraa x8, x16",
        0x2999AC: "mov x19, x0", 0x2999B0: "ldr x0, [x0, #0x6330]",
        0x2999D4: "mov x17, #0x870", 0x2999E0: "movk x16, #0x8ddc, lsl #48",
        0x2999E4: "blraa x8, x16", 0x2999F0: "bl #0x1ed2b4",
        0x2999F4: "tbz w0, #0, #0x29a4a8",
        0x299FC4: "add x23, x23, #0x4d7", 0x299FCC: "add x3, x3, #0x4be",
        0x299FD4: "mov w2, #0xcc6", 0x299FE0: "bl #0x30938",
        0x29A158: "mov w2, #0xce5", 0x29A160: "bl #0x30938",
        0x29A204: "add x3, x3, #0x52d", 0x29A20C: "mov w2, #0xced",
        0x29A214: "bl #0x30938", 0x29A234: "mov x0, x19",
        0x29A238: "mov w1, #1", 0x29A23C: "bl #0x2843a8",
        0x29A240: "ldr x8, [x19, #0x6330]", 0x29A268: "mov x17, #0x300",
        0x29A274: "movk x16, #0x8048, lsl #48", 0x29A278: "blraa x8, x16",
        0x29A478: "mov w1, wzr", 0x29A47C: "bl #0x2843a8",
        0x29A4B4: "mov w1, wzr", 0x29A4BC: "bl #0x2843a8",
    })
    cold = cfg(d, 0x283144, 0x2842F8)
    mandatory(cold, 0x283144, 0x283918, 0x283644, 0x283654)
    attach = cfg(d, 0x29998C, 0x29A588)
    mandatory(attach, 0x29998C, 0x29A23C, 0x2999B0, 0x2999E4, 0x299FE0, 0x29A214, 0x29A238)
    assert reachable(attach, 0x29A23C, 0x29A47C)
    assert reachable(attach, 0x29998C, 0x29A4BC, omit=0x29A23C)
    # Direct calls and this specific slot discriminator only, not a transitive graph.
    branches, uses = calls(d, DCP_PARTS, [0x283144, 0x2843A8], [0x24BF])
    assert branches[0x283144] == [0x281A3C] and uses[0x24BF] == [0x283914]
    assert [p for p in branches[0x2843A8] if p in attach] == [0x29A23C, 0x29A47C, 0x29A4BC]

    verify(d, {
        0x2843D4: "mov w9, #0x5b0c", 0x2843D8: "add x27, x0, x9",
        0x2843E0: "mov w9, w1", 0x2843E4: "mov w19, w1",
        0x2843EC: "ldrb w8, [x27, #0x62d]", 0x2843F8: "stp x8, x9, [sp, #8]",
        0x284408: "add x9, x9, #0x476", 0x284410: "add x3, x3, #0x44a",
        0x284418: "mov w2, #0x9fc", 0x284420: "bl #0x30938",
        0x284424: "cbz w19, #0x28443c", 0x284428: "ldrb w8, [x27, #0x62d]",
        0x28442C: "cmp w8, w19", 0x284430: "b.eq #0x284830",
        0x284434: "strb w19, [x27, #0x62d]", 0x284438: "b #0x284498",
        0x284844: "b.ne #0x28492c", 0x284864: "retab",
    })
    assert 0x5B0C + 0x62D == 0x6139
    assert [op for op, _ in code(d, 0x284830, 0x284868).values()] == [
        "adrp", "ldur", "add", "ldr", "cmp", "b.ne", *["ldp"] * 6, "add", "retab"]


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    if sha256(raw).hexdigest() != DIGEST:
        raise SystemExit("Different DCP image")
    check(raw[4096:])
    print("26D5036l: both request enable. Unchanged 1 at recheck goes to the helper epilogue.")
