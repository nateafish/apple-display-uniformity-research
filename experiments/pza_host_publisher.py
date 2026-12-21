"""Read the J604 host/display property path. No framework calls or device messages."""

import json
import re
import subprocess

from factory_bcal import COLS, ROWS, check
from pza_boot_resource import payloads
from pza_provider_route import instructions, target

BRIGHTNESS = (
    "/System/Library/PrivateFrameworks/BrightnessControl.framework/Versions/A/"
    "BrightnessControl"
)
LOADER = "/usr/bin/IOMFB_FDR_Loader"


def output(*args):
    return subprocess.check_output(args, text=True)


def host_disassembly():
    loader = output("otool", "-arch", "arm64e", "-tvV", LOADER)
    registry_calls = re.findall(
        r"^([0-9a-f]+)\s+bl\s+.*symbol stub for: _IORegistryEntrySetCFProperty$",
        loader,
        re.M,
    )
    check(
        [int(address, 16) for address in registry_calls]
        == [0x100000CA8, 0x100003518, 0x100003804, 0x1000074EC],
        "loader registry calls",
    )
    check(
        re.search(r"^0*10000855c\s+bl\s+.*_IOMobileFramebufferSetBlock$", loader, re.M)
        is not None,
        "loader BCAL block call",
    )
    constants = output(
        "dyld_info", "-arch", "arm64e", "-section", "__DATA_CONST", "__cfstring", LOADER
    )
    check('string: "NormalModeEnable"' in constants, "loader mode key")
    check('string: "ADCL"' in constants, "loader FDR record class")

    brightness = output("dyld_info", "-arch", "arm64e", "-disassemble", BRIGHTNESS)
    decoded = {}
    for line in brightness.splitlines():
        match = re.match(r"^0x([0-9A-F]+)\s+(.*)$", line)
        if match:
            address, asm = match.groups()
            decoded[int(address, 16)] = " ".join(asm.split())
    for address, prefix in {
        0x2391D9F20: "ldr x2, [x8, #0xe10] ; _kBCDCPExpertService",
        0x2391D9F48: "bl 0x24001c8c0",
        0x2391D9F90: "bl 0x24001c8c0",
        0x2391CE14C: "mov w8, #0x1e6",
        0x2391CE150: "sub x21, x8, x23",
        0x2391CE154: "cmp x0, x21",
        0x2391CE158: "b.hs 0x2391ce248",
        0x2391CE1D0: "add x4, x24, #0x5",
        0x2391CE1D8: "mov w2, #0x43",
        0x2391CE484: "mov w2, #0x42",
    }.items():
        check(decoded.get(address, "").startswith(prefix), f"BrightnessControl at {address:#x}")
    # Store counts only. The lower bound excludes the BCAL axes and all other ADCL blocks.
    return {
        "loader_registry_set_calls": len(registry_calls),
        "loader_bcal_block": 47,
        "brightness_control_property_get_command": "0x42",
        "brightness_control_property_set_command": "0x43",
        "brightness_control_inline_request_max_bytes": 490,
        "bcal_sample_bytes_minimum": ROWS * COLS * 6 * 2,
    }


def firmware_paths():
    iboot, dcp = payloads()
    instructions(
        iboot,
        {
            0xFFFC4: "mov w8, #0x1f",
            0x100028: "bl #0x1013a8",
            0x1013B8: "add x5, x5, #0x665",
            0x1013BC: "add x7, x5, #0xe",
            0x1013C8: "mov w4, #0x23",
            0x1013CC: "mov x6, x5",
            0x1013DC: "b #0x1271d4",
            0x10164C: "add x5, x5, #0x673",
            0x101650: "add x7, x5, #0x12",
            0x1012BC: "mov w4, #0x22",
            0x127EA4: "mov w8, #0x41",
            0x197B80: "bl #0x101254",
            0x198350: "bl #0x19b0f8",
        },
    )
    check(iboot[0x27D665:0x27D673] == b"disp0-service\0", "iBoot display name")
    check(iboot[0x27D673:0x27D685] == b"dcpexpert-service\0", "iBoot expert name")
    instructions(
        dcp,
        {
            0x18D5E4: "sub w16, w3, #0x40",
            0x18DAEC: "bl #0x191728",
            0x18DB00: "b #0x18db6c",
            0x18DB90: "ldr x8, [x16, #0xc0]!",
            0x2FCB4C: "bl #0x1c4484",
            0x2FF98C: "bl #0x1c4484",
            0x2D7C68: "strb wzr, [x0, #0x1d0]",
            0x2D7C6C: "tbnz w9, #0, #0x2d7f28",
        },
    )
    for command, address in {0x41: 0x18DB04, 0x42: 0x18D838, 0x43: 0x18DAA0}.items():
        check(
            target(dcp, 0x18E0F0, 0x18D604, command - 0x40) == address,
            f"EPIC dispatch {command:#x}",
        )
    return {
        "iboot_long_resource_service": "disp0-service",
        "iboot_long_resource_command": 31,
        "iboot_adcl_resource": 7,
        "dcp_whole_adcl_parser": "0x1c4484",
        "active_bcal_receiver_clears_valid_before_refusing": True,
    }


if __name__ == "__main__":
    print(json.dumps({"host": host_disassembly(), "firmware": firmware_paths()}, indent=2))
