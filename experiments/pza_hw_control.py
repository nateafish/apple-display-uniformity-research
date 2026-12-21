"""Compare the J604 BLM SPI paths and optional Studio Display XDR CUR paths.

Run with Python -B. Only ioreg, pinned firmware reads, and disassembly are used.
The addresses in the result are firmware operands or device-tree descriptions.
"""

import argparse
import json
import struct
from pathlib import Path

from factory_bcal import registry
from lac_read import check, validate
from pza_external import sha
from pza_m3 import image
from pza_switch_paths import TH

LINUX_SOURCE = (
    "https://github.com/torvalds/linux/blob/"
    "3974a585be78a1dc90a19d5cf1846a99954e3842/drivers/spi/spi-apple.c#L20-L89"
)


def instructions(blob, lo, hi):
    return {
        address: f"{opcode} {operands}".strip()
        for address, _, opcode, operands in TH.disasm_lite(blob[lo:hi], lo)
    }


def sites(code, expected):
    for address, instruction in expected.items():
        check(code.get(address) == instruction, f"instruction at {address:#x}")
    return {hex(address): code[address] for address in expected}


def map_address(code, low, high):
    parts = code[low].split()
    check(
        parts[0] == "movw" and code[high].startswith(f"movt {parts[1]} "),
        "SPI address pair",
    )
    low_value = int(code[low].split("#")[1], 0)
    high_value = int(code[high].split("#")[1], 0)
    return low_value | high_value << 16


def j604_spi(full):
    m3 = image(full)
    code = instructions(m3, 0x3D4, len(m3))
    vector = struct.unpack_from("<I", m3, 4 * 90)[0]
    check(vector - 0x10002D == 0x5B2A, "SPI interrupt vector")
    spi = map_address(code, 0x1560, 0x1564)
    bcon_spi = map_address(code, 0x112E, 0x1132)
    irq = map_address(code, 0x162E, 0x1632)
    check(spi == bcon_spi == 0x42204000 and irq == spi + 0x130, "SPI windows")
    (spi4,) = registry("-p", "IODeviceTree", "-n", "spi4", "-r", "-d", "2")
    (child,) = [
        n
        for n in spi4.get("IORegistryEntryChildren", [])
        if n.get("compatible") == b"parade,DP855\0"
    ]
    check(spi4["device_type"] == b"spi\0", "TCON host SPI")
    return {
        "linux_spi_comparator": LINUX_SOURCE,
        "j604_tcon_device_tree": {
            "parent": spi4["name"].rstrip(b"\0").decode(),
            "parent_compatible": spi4["compatible"].rstrip(b"\0").decode(),
            "child_compatible": child["compatible"].rstrip(b"\0").decode(),
        },
        "m3_spi_operand": hex(spi),
        "lec_output": sites(
            code,
            {
                0x22C8: "bl #0x155e",
                0x156C: "movs r4, #2",
                0x156E: "bic lr, lr, #1",
                0x1576: "ldr.w lr, [ip, #4]",
                0x157E: "bfi lr, r4, #5, #2",
                0x1582: "str.w lr, [ip, #4]",
                0x1596: "ldr.w r4, [ip, #0x150]",
                0x15A2: "str.w r4, [ip, #0x150]",
                0x15B0: "ldr.w r5, [ip, #0x30]",
                0x15B8: "bfi r5, r4, #0, #0xb",
                0x15BC: "str.w r5, [ip, #0x30]",
                0x161A: "orr r1, r0, #1",
                0x1620: "str.w r1, [ip]",
            },
        ),
        "bcon_register_transfer": sites(
            code,
            {
                0x10EA: "bl #0x10f2",
                0x112E: "movw lr, #0x4000",
                0x1132: "movt lr, #0x4220",
                0x113E: "bic r5, r5, #1",
                0x1142: "str.w r5, [lr]",
                0x1146: "ldr.w r5, [lr, #4]",
            },
        ),
        "spi_irq": sites(
            code,
            {
                0x5B34: "bl #0x1626",
                0x1636: "ldr r6, [r4]",
                0x1638: "ldr r5, [r4, #4]",
                0x1642: "lsls r0, r6, #0x1e",
                0x164A: "lslsmi.w r0, r5, #0x1e",
                0x164E: "bmi #0x167e",
                0x1650: "lsls r0, r6, #0x1f",
                0x1654: "lslsne.w r0, r5, #0x1f",
                0x1658: "bne #0x168a",
                0x167E: "ldr.w r0, [r8]",
                0x1686: "blx r0",
                0x168A: "ldr.w r0, [r8]",
                0x1692: "blx r0",
            },
        ),
    }


def dp865_cur(path):
    # Source and digest follow the already pinned accessory package.
    sources = json.loads(
        Path(__file__).with_name("pza_external_sources.json").read_text()
    )
    raw = path.read_bytes()
    check(sha(raw) == sources["xdr1-banyan.uarp"]["sha256"], "DP865 asset")
    toc, table_size = struct.unpack_from(">II", raw, 36)
    entries = (
        struct.unpack_from(">I4s8I", raw, p) for p in range(toc, toc + table_size, 40)
    )
    ((offset, length),) = [row[-2:] for row in entries if row[1] == b"blfw"]
    b = raw[offset + 8 : offset + length]
    check(b"CUR ALRDY ENABLED" in b[0x6CEC:0x6D14], "DP865 CUR diagnostic")
    events = {}
    for label, lo, hi, pcs in [
        (
            "cur_switch",
            0x637C,
            0x639C,
            (0x637C, 0x6380, 0x6384, 0x6388, 0x638C, 0x6390, 0x6394, 0x6398),
        ),
        (
            "cur_init",
            0x639C,
            0x63FE,
            (
                0x639E,
                0x63A2,
                0x63AA,
                0x63AC,
                0x63B0,
                0x63B4,
                0x63B6,
                0x63BA,
                0x63BE,
                0x63C2,
                0x63C4,
                0x63C8,
                0x63CC,
                0x63D0,
                0x63D4,
                0x63D8,
                0x63DA,
                0x63DE,
                0x63E2,
                0x63E4,
                0x63E6,
                0x63E8,
            ),
        ),
        ("gain_init", 0x6CB0, 0x6CEC, (0x6CB2, 0x6CB6, 0x6CBA, 0x6CBC, 0x6CBE)),
    ]:
        code = instructions(b, lo, hi)
        events[label] = {hex(pc): code[pc] for pc in pcs}
    check(events["cur_init"].get("0x63c2") == "movs r1, #0xb", "CUR entry count")
    check(
        events["cur_init"].get("0x63de") == "str.w r2, [r0, r1, lsl #2]",
        "CUR indexed store",
    )
    return events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dp865-uarp", type=Path, help="optional pinned external display asset"
    )
    args = parser.parse_args()
    result = {"j604": j604_spi(validate())}
    if args.dp865_uarp:
        result["dp865"] = dp865_cur(args.dp865_uarp)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
