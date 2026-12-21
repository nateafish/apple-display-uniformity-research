"""Check the startup service messages and the ADCL provider in local firmware."""

import json
import struct

from factory_bcal import check
from pza_boot_resource import payloads
from pza_switch_paths import op


def instructions(image, expected):
    for address, instruction in expected.items():
        check(op(image, address) == instruction, f"instruction at {address:#x}")


def target(image, table, base, command):
    return base + struct.unpack_from("<i", image, table + 4 * command)[0]


def startup_messages(iboot, dcp):
    instructions(
        iboot,
        {
            0x100338: "adrp x5, #0x27d000",
            0x10033C: "add x5, x5, #0x665",
            0x100A08: "adrp x23, #0x27d000",
            0x100A0C: "add x23, x23, #0x665",
            0x100ADC: "add x7, x23, #0xe",
            0x127308: "mov w19, #0x20",
            0x12733C: "str x19, [sp]",
            0x127360: "bl #0x12df30",
            0x127364: "cbz w0, #0x1273a4",
            0x1273A4: "ldur w27, [x22, #0x20]",
            0x12DF64: "ldrb w12, [x8]",
            0x12DF68: "ldrb w11, [x10], #1",
            0x12DF6C: "sub w11, w12, w11",
            0x12DF78: "cbz w12, #0x12df88",
            0x12DF80: "sub x9, x9, #1",
            0x12DF84: "cbnz x9, #0x12df4c",
            0x12DF8C: "sxtb w0, w11",
            0x127590: "bl #0x1289c4",
            0x1275CC: "bl #0x12e624",
            0x12765C: "bl #0x1294f4",
            0x100B28: "ldrh w8, [x26, #0xc]",
            0x100B2C: "strh w8, [x9, #0xd0]",
            0x100B30: "ldrh w8, [x26, #0xe]",
            0x100B34: "strh w8, [x9, #0xd2]",
        },
    )
    check(
        iboot[0x27D665:].startswith(b"disp0-service\0dcpexpert-service\0"),
        "iBoot service names",
    )
    instructions(
        dcp,
        {
            0x3392A0: "ldr w8, [x23]",
            0x339414: "bl #0x33a458",
            0x339778: "bl #0x1b3ce8",
            0x3397B4: "bl #0x339ffc",
            0x33A154: "bl #0x1b01e4",
            0x1B3EC0: "strh w0, [x19, #4]",
            0x1B3F04: "strh w8, [x19, #6]",
        },
    )
    check(dcp[0x846DD7:].startswith(b"setModeRequest\0"), "mode handler label")
    messages = []
    for code, length, header, call, dispatch, handler in (
        (3, 0x10, 0x1002EC, 0x100350, 0x3397A8, 0x339FFC),
        (6, 0x40, 0x100988, 0x100A28, 0x3393F4, 0x33A458),
        (24, 0x10, 0x100A68, 0x100AF0, 0x339770, 0x1B3CE8),
    ):
        immediate = str(code) if code < 10 else hex(code)
        instructions(
            iboot,
            {
                header: f"mov x8, #{immediate}",
                header + 4: f"movk x8, #{length:#x}, lsl #32",
                call: "bl #0x1271d4",
            },
        )
        entry = target(dcp, 0x33981C, 0x3392C8, code)
        if entry == 0x3392D4:
            entry = target(dcp, 0x3398A0, 0x3392F4, code)
        check(entry == dispatch, f"DCP command {code}")
        messages.append(
            {
                "command": code,
                "length": length,
                "iboot_call": hex(call),
                "dcp_handler": hex(handler),
            }
        )
    instructions(iboot, {0xFFFC4: "mov w8, #0x1f", 0xFFFCC: "str x8, [x0]"})
    instructions(dcp, {0x339674: "bl #0x339a8c"})
    check(target(dcp, 0x33981C, 0x3392C8, 31) == 0x339650, "resource dispatch")
    return messages


def property_paths(dcp):
    check(target(dcp, 0x33981C, 0x3392C8, 11) == 0x339378, "property dispatch")
    check(dcp[0x846E23:].startswith(b"setPropertyRequest\0"), "property handler label")
    instructions(
        dcp,
        {
            0x339398: "bl #0x33aab0",
            0x33AC08: "bl #0x1b1ea0",
            0x1B1EA8: "ldp w1, w2, [x2, #4]",
            0x1B1EB8: "ldr x3, [x16, #0xe8]!",
            0x289AA4: "and w23, w1, #0xffff",
            0x289ABC: "bl #0x1dd918",
            0x1DD95C: "ldrh w8, [x19, #0x18]",
            0x38AB04: "bl #0x1bfec",
            0x38AB0C: "add x8, x8, #0x4a0",
            0x38AB10: "add x9, x20, #0x278",
            0x38AB18: "stp x9, x0, [x8, #0x10]",
            0x1A46C: "ldr x21, [x20]",
            0x1A4A8: "ldr x0, [x20, #8]",
            0x1A568: "ldr x19, [x1, #8]",
            0x1A56C: "mov x20, x0",
            0x1A5E8: "b #0x1965f4",
            0x196670: "mov x1, x20",
            0x196678: "ldr x8, [x16, #0x78]!",
            0x387578: "bl #0x1beac",
            0x387AE4: "add x0, x22, #0x7d0",
            0x1833D8: "add x0, x0, #0x940",
            0x1A5F8: "add x1, x1, #0x920",
            0x336E2C: "str x20, [x19, #0x58]",
            0x259544: "ldr x8, [x8, #0x58]",
            0x259560: "ldr x9, [x16, #0xb0]!",
            0x259568: "blraa x9, x16",
            0x183478: "adrp x16, #0x86b000",
            0x18347C: "add x16, x16, #0x480",
            0x183480: "add x16, x16, #0x10",
            0x183490: "str x16, [x8]",
            0x192864: "ldr x0, [x19, #0x28]",
            0x19286C: "bl #0x18b98c",
            0x38AE7C: "bl #0x1c808",
            0x38AE88: "add x9, x20, #0x718",
            0x38986C: "add x16, x16, #0xe98",
            0x389884: "str x16, [x24, #0x510]",
            0x17EE20: "b #0x18d5a8",
            0x18DB90: "ldr x8, [x16, #0xc0]!",
            0x18E8D0: "bl #0x192908",
            0x18E8EC: "ldr x4, [x16, #0xc0]!",
            0x1853F0: "bl #0x181348",
            0x181440: "bl #0x19251c",
            0x19253C: "ldr x0, [x19, #0x28]",
            0x19254C: "bl #0x18b730",
            0x181470: "mov w1, #0x4001",
            0x181474: "movk w1, #0x4000, lsl #16",
            0x18147C: "bl #0x194bfc",
            0x194C84: "ldr x8, [x16, #0x48]!",
            0x338000: "mov w8, #0x4001",
            0x338004: "movk w8, #0x4000, lsl #16",
            0x338668: "add x22, x22, #0x962",
            0x3386AC: "bl #0x29cefc",
            0x2FCA30: "add x22, x22, #0x962",
            0x2FCB4C: "bl #0x1c4484",
        },
    )
    for offset, expected in {
        0x8A2EE8: 0x289A74,
        0x8A2160: 0x336D48,
        0x9FAF98: 0xB16C00,
        0x9FAFA0: 0xB381C0,
        0x86B540: 0x192840,
        0x86B550: 0x1853C8,
        0x9FB438: 0xB16C00,
        0x9FB440: 0xB37F00,
        0x86AF68: 0x18E88C,
        0x86AF90: 0x17EA04,
        0x8A2130: 0x337F90,
        0x880EE8: 0x2FC9D4,
    }.items():
        check(struct.unpack_from("<I", dcp, offset)[0] == expected, f"word at {offset:#x}")
    check(dcp[0x39AE00:].startswith(b"dcpexpert-service\0"), "provider name")
    check(dcp[0x39B2A1:].startswith(b"dcpexpert-epic\0"), "provider property endpoint")
    check(dcp[0x846962:].startswith(b"display-data-adcl\0"), "ADCL property name")
    check(dcp[0x39AE58:].startswith(b"disp0-service\0"), "display service name")
    return {
        "set_property_dispatch": 11,
        "set_property_words": 2,
        "display_service": "disp0-service",
        "display_service_provider": "dcpexpert-service",
        "provider_descriptor_pair": ["0xb16c00", "0xb381c0"],
        "provider_local_property_lookup": "0x192840",
        "provider_property_endpoint": "dcpexpert-epic",
        "provider_local_property_write": "0x19251c",
        "property_change_message": "0x40004001",
        "display_property_change_handler": "0x337f90",
    }


def main():
    iboot, dcp = payloads()
    report = {
        "display_service_requests": startup_messages(iboot, dcp),
        "long_resource_positive_control": {"command": 31, "dcp_handler": "0x339a8c"},
        "property_paths": property_paths(dcp),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
