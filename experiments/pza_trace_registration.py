"""Audit J604 firmware trace registrations without setting display properties."""

import argparse
import json
import re
import struct
import subprocess
from collections import defaultdict

from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs
from lac_read import check, validate
from pza_boot_inputs import TEXT_SIZE, branches
from pza_timing_override import verify

REGISTRATION = 0x1DD2E8
CONSTRUCTORS = {0x1A31B0: 105, 0x21DBFC: 55, 0x1A329C: 35}
COMPUTED_IDS = {
    0x20A6D8: ("mov w1, w20", [66, 70]),
    0x22203C: ("mov w1, wzr", [0]),
    0x231E78: ("mov w1, w21", [280, 281]),
}


def registrations(dcp):
    check(
        list(branches(dcp, REGISTRATION)) == [0x1A3294, 0x1A3378, 0x21DCD8],
        "known insertion callers",
    )
    check(list(branches(dcp, 0x20A63C)) == [0x20AB2C, 0x2250F4], "wrapper callers")
    decoder = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    decoder.skipdata = True
    incoming = defaultdict(set)
    for pc, _, mnemonic, operands in decoder.disasm_lite(dcp[:TEXT_SIZE], 0):
        if mnemonic in {"b", "bl", "cbz", "cbnz", "tbz", "tbnz"} or mnemonic.startswith(
            "b."
        ):
            incoming[int(operands.split("#")[-1], 0)].add(pc)
    decoder.detail = True

    result = {}
    for target, count in CONSTRUCTORS.items():
        calls = list(branches(dcp, target))
        check(len(calls) == count, f"registration call count at {target:#x}")
        ids = set()
        for call in calls:
            start = call - 80
            window = list(decoder.disasm(dcp[start:call], start))
            for ins in reversed(window):
                check(
                    ins.id
                    and ins.mnemonic
                    not in {
                        "bl",
                        "b",
                        "blraa",
                        "blraaz",
                        "blr",
                        "braa",
                        "ret",
                        "retab",
                        "pacibsp",
                    },
                    f"unresolved property source at {call:#x}",
                )
                _, writes = ins.regs_access()
                if not any(ins.reg_name(reg) in {"w1", "x1"} for reg in writes):
                    continue
                check(
                    not any(
                        not ins.address <= edge < call
                        for pc in range(ins.address + 4, call + 4, 4)
                        for edge in incoming[pc]
                    ),
                    f"branch into property assignment at {call:#x}",
                )
                if call in COMPUTED_IDS:
                    expected, values = COMPUTED_IDS[call]
                    check(
                        f"{ins.mnemonic} {ins.op_str}" == expected,
                        f"computed property {call:#x}",
                    )
                    ids.update(values)
                else:
                    check(
                        ins.mnemonic == "mov"
                        and ins.op_str.startswith(("w1, #", "x1, #")),
                        hex(call),
                    )
                    ids.add(int(ins.op_str.split("#")[-1], 0))
                break
            else:
                raise ValueError(f"missing property assignment at {call:#x}")
        check(99 not in ids, "trace property registration found")
        result[hex(target)] = {"calls": count, "resolved_ids": sorted(ids)}
    return result


def relevant_sites(dcp):
    type_branch = 0x1EF034 + struct.unpack_from("<i", dcp, 0x1EF094 + 4 * 99)[0]
    check(type_branch == 0x1EF044, "type for property 99")
    sites = {
        0x1A31F8: "strh w21, [x0, #0x18]",
        0x1A322C: "str x22, [x0, #0x48]",
        0x1DD340: "ldrh w0, [x19, #0x18]",
        0x1DD394: "str x19, [x8, x9, lsl #3]",
        0x1DDAEC: "cmp w0, #1",
        0x1DDAF4: "ldr w0, [x20, #0x40]",
        0x1DDB30: "mov w0, wzr",
        0x1EF01C: "mov w8, wzr",
        0x20A680: "ldrh w20, [x19, #0x2c]",
        0x20AB14: "mov w8, #0x42",
        0x20AB1C: "strh w8, [x19, #0x2c]",
        0x2250DC: "mov w8, #0x46",
        0x2250E4: "strh w8, [x19, #0x2c]",
        0x231E28: "mov w21, #0x119",
        0x231E30: "mov w21, #0x118",
        0x2749A8: "b #0x1dcfbc",
        0x2837B8: "add x16, x16, #0x984",
        0x2837D0: "mov w1, #0x64",
        0x2837D4: "bl #0x1a31b0",
        0x2DF548: "mov w1, #7",
        0x2DF550: "bl #0x1ac064",
        0x2DF55C: "mov w1, #8",
        0x2DF564: "bl #0x1dda70",
        0x2DF5F8: "strb w21, [x19, #0xaa]",
        0x2DF630: "mov w21, #0x24",
        0x2DF634: "movk w21, #0x2a, lsl #16",
        0x2DF884: "ldrb w8, [x19, #0xaa]",
        0x2DF898: "ldrh w8, [x8]",
        0x2DF8A0: "mov w8, #0x1000",
        0x2DF8A8: "sub w1, w21, #4",
        0x2DF8B8: "bl #0x1a3a7c",
    }
    verify(dcp, sites)
    return {hex(pc): ins for pc, ins in sites.items()}


def host_swap_record():
    from pza_host_observation import kernel_op
    from pza_inputs import string

    name = string(0x7B1B3BA)
    check(name == "Last Swap Written Registers", "swap diagnostic field name")
    sites = {
        0xAEA4078: "ldr w8, [x1, #0x498]",
        0xAEA407C: "str w8, [x20, #0x44]",
        0xAEADD80: "ldr w2, [x25, #0x44]",
        0xAEADD8C: "mov w3, #0x20",
        0xAEADD90: "bl #0xaead500",
    }
    for pc, instruction in sites.items():
        check(kernel_op(pc) == instruction, hex(pc))
    return {"name": name, "sites": {hex(pc): ins for pc, ins in sites.items()}}


def live_diagnostic():
    from pza_controls import live

    names = (
        "RuntimeProperty::registerTraceEnable",
        "registerTraceEnable",
        "RuntimeProperty::frameInfoTraceEnable",
    )
    result = subprocess.run(
        ["/usr/bin/IOMFBDiagnose", "-s"], check=False, capture_output=True, timeout=12
    )
    return {
        "registry": live(names),
        "status_exit": result.returncode,
        "last_swap_field_count": result.stdout.count(b"Last Swap Written Registers"),
        "explicit_current_address_tokens": len(
            re.findall(
                rb"\b(?:0x)?(?:406b8800|6b8800|3086b8800)\b",
                result.stdout,
                re.IGNORECASE,
            )
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="read registry and IOMFBDiagnose status"
    )
    options = parser.parse_args()
    firmware = validate()[4096:]
    report = {
        "build": "26D5036g",
        "direct_constructors": registrations(firmware),
        "firmware_sites": relevant_sites(firmware),
        "host_swap_record": host_swap_record(),
    }
    if options.live:
        report["observed"] = live_diagnostic()
    print(json.dumps(report, indent=2))
