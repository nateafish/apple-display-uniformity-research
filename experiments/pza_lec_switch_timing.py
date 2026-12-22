"""Trace J604 PCCU and the boundaries of native backlight stop/start."""

import json
import struct

from factory_bcal import registry
from lac_read import check, validate
from pza_external import blms
from pza_host_observation import KERNEL_BASE, kernel_op
from pza_inputs import at, string
from pza_lec_completion import thumb_sites
from pza_timing_override import verify


def pcc_update():
    (display,) = registry("-p", "IODeviceTree", "-r", "-d", "1", "-n", "disp0")
    (backlight,) = registry("-p", "IODeviceTree", "-r", "-d", "1", "-n", "backlight")
    provider, token = struct.unpack("<2I", display["function-pcc_update"])
    check(
        provider == struct.unpack("<I", backlight["AAPL,phandle"])[0]
        and token == int.from_bytes(b"PCCU", "big"),
        "PCCU provider",
    )
    check(
        at(0x80031B0 + 16 + 0x880, "I")[0] + KERNEL_BASE == 0x8CDDE30,
        "AppleARMBacklight handler",
    )
    check(
        "pccOut" in string(0x717D711)
        and "scalar" in string(0x717D711)
        and string(0x717C359) == "pcc-brightness"
        and string(0x717C336) == "dpb-factor",
        "PCCU scalar names",
    )
    sites = {
        0x8CDE5C0: "mov w8, #0x4355",
        0x8CDE5C4: "movk w8, #0x5043, lsl #16",
        0x8CDE5C8: "ldr w9, [x0, #4]",
        0x8CDE5CC: "cmp w9, w8",
        0x8CDE5FC: "add x16, x16, #0xb68",
        0x8CDE600: "add x16, x16, #0x10",
        0x8CDE610: "str x16, [x0]",
        0x8CDE930: "mov x19, x3",
        0x8CDE938: "ldr x0, [x8, #0x28]",
        0x8CDE94C: "mov x17, #0x880",
        0x8CDE968: "str w8, [x19]",
        0x8CDDE58: "sxtw x2, w20",
        0x8CDDE64: "sxtw x3, w19",
        0x8CDDE8C: "add x16, x16, #0xf40",
        0x8CDDFDC: "subs w8, w22, #0x10, lsl #12",
        0x8CDDFE4: "ldrsw x9, [x20, #0x304]",
        0x8CDE070: "ldrb w8, [x20, #0x219]",
        0x8CDE08C: "lsr x25, x8, #0x10",
        0x8CDE0F8: "add x1, x1, #0x359",
        0x8CDE1F4: "add x1, x1, #0x336",
        0x8CDE470: "str w8, [x19]",
    }
    for pc, expected in sites.items():
        check(kernel_op(pc) == expected, hex(pc))
    return {
        "device_tree_action": "PCCU",
        "provider": "backlight",
        "kernel_sites": {hex(pc): ins for pc, ins in sites.items()},
    }


def work_state(code):
    return thumb_sites(
        code,
        {
            0xF42: "movw r5, #0x689c",
            0xF6C: "strb r0, [r5]",
            0xF82: "movw r1, #0x689c",
            0xF8E: "strb r2, [r1]",
            0xFFC: "movw r2, #0x68a0",
            0x1026: "strb r0, [r2]",
            0x1038: "movw r2, #0x68a0",
            0x1044: "strb r1, [r2]",
            0x1B62: "bl #0xf3e",
            0x1CD2: "bl #0xf3e",
            0x1D68: "bl #0xf92",
            0x1D8E: "bl #0xf3e",
            0x21B8: "bl #0x1054",
            0x21DC: "bl #0xffc",
            0x2EA8: "b.w #0xf82",
            0x2F52: "b.w #0x102e",
            0x34E6: "b.w #0xf82",
            0x376E: "bl #0xf3e",
            0x3EF2: "bl #0xf3e",
            0x46FA: "bl #0xf3e",
            0xB4C: "movw r8, #0x4010",
            0xB52: "movt r8, #0x406b",
            0xE26: "ldr.w r0, [r8]",
            0xE2E: "bfi r0, r1, #0x16, #1",
            0xE32: "str.w r0, [r8]",
            0xE3A: "str.w r1, [r8, #0x58]",
            0x57BE: "movs r0, #0x11",
            0x57C0: "movs r1, #0xf",
            0x57C2: "movs r2, #0",
            0x57C8: "b.w #0x7010",
        },
    )


def nearby_timebase(dcp, code):
    check(dcp.startswith(b"timers.c\0read_timebase\0", 0x3E869E), "timebase names")
    return thumb_sites(
        code,
        {
            0x1832: "movw r0, #0x7c44",
            0x1836: "movt r0, #0x406b",
            0x183A: "ldr r1, [r0, #4]",
            0x183C: "ldr r5, [r0]",
            0x183E: "ldr r2, [r0, #4]",
            0x1848: "cmp r1, r4",
            0x185C: "movw r1, #0x811f",
            0x186E: "lsrs r0, r5, #6",
            0x1870: "orr.w r0, r0, r4, lsl #26",
            0x1874: "lsrs r1, r4, #6",
            0x709A: "bl #0x182e",
            0x70B4: "bl #0x182e",
            0x70BA: "sbcs.w r2, r4, r1",
        },
    )


def power_boundary(dcp):
    sites = {
        0x2CA614: "cmp w8, #0x11",
        0x2CA624: "cmp w8, #0xf",
        0x2CA64C: "strb w19, [x20, #0xc1]",
        0x2CA708: "mov w20, #0x28",
        0x2CA70C: "ldrb w8, [x19, #0xc1]",
        0x2CA710: "tbnz w8, #0, #0x2ca744",
        0x2CA71C: "subs w20, w20, #1",
        0x2CA720: "b.ne #0x2ca70c",
        0x2CA740: "bl #0x30938",
        0x2CA750: "bl #0x2cb344",
        0x2CA75C: "mov w2, wzr",
        0x2CA760: "bl #0x2cb150",
        0x2CA880: "mov w2, #1",
        0x2CA884: "bl #0x2cb150",
        0x2CA8BC: "strb wzr, [x19, #0xc1]",
        0x2CB1E0: "blraa x8, x16",
        0x2CB308: "mov w2, #2",
        0x2CB320: "blraa x8, x16",
        0x2CB328: "strb w19, [x20, #0xc0]",
        0x2CF468: "tbz w8, #1, #0x2cf3c8",
        0x2CF474: "bl #0x2c8da0",
        0x2902F4: "blraa x8, x16",
        0x290350: "bl #0x27f8e8",
    }
    verify(dcp, sites)
    return {hex(pc): ins for pc, ins in sites.items()}


def main():
    dcp = validate()[4096:]
    ((_, _, code),) = blms(dcp)
    print(
        json.dumps(
            {
                "build": "26D5036g",
                "pcc_update": pcc_update(),
                "m3_job_and_spi_state": work_state(code),
                "nearby_timebase": nearby_timebase(dcp, code),
                "power_boundary": power_boundary(dcp),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
