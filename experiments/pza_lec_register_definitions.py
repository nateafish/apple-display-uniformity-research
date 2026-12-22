"""Check literal and named sources for the two J604 LEC addresses."""

import json
import re
import struct

from capstone import CS_ARCH_ARM, CS_MODE_MCLASS, CS_MODE_THUMB, Cs
from lac_read import check, validate
from pza_display_m3 import scan
from pza_m3 import image
from pza_timing_override import verify, word

CONTROL = 0x6B4010
CURRENT_TABLE = 0x6B8800
TRACE_PROPERTY = 99


def occurrences(data, needle):
    offset = data.find(needle)
    while offset >= 0:
        yield offset
        offset = data.find(needle, offset + 1)


def address_literals(dcp):
    results = {}
    # Logical offset, M3 address, and both documented stream offsets.
    for base, fmt in (
        (0, "<I"),
        (0x40000000, "<I"),
        (0x308000000, "<Q"),
        (0x309000000, "<Q"),
    ):
        for offset in (CONTROL, CURRENT_TABLE):
            address = base + offset
            found = list(occurrences(dcp, struct.pack(fmt, address)))
            check(found == ([0x3C749C] if address == 0x406B4010 else []), hex(address))
            results[hex(address)] = [hex(position) for position in found]
    return results


def trace_path(dcp):
    slot = 0x870E78 + (TRACE_PROPERTY - 301) * 8
    name = b"RuntimeProperty::registerTraceEnable\0"
    pointer = word(dcp, slot)
    check(dcp[pointer : pointer + len(name)] == name, "trace property name")
    jump = struct.unpack_from("<i", dcp, 0x282C34 + TRACE_PROPERTY * 4)[0]
    check(jump + 0x281BCC == 0x281D68, "trace property boot path")
    check(word(dcp, 0x8A2898) == 0x289A80, "normal property dispatch slot")
    check(word(dcp, 0x8A289C) & 0xFFFF == 0x79AB, "property method tag")
    sites = {
        0x281C5C: "bl #0x19fc0",
        0x281C94: "blraa x8, x16",
        0x281D68: "adrp x23, #0x82c000",
        0x281D6C: "add x23, x23, #0x81b",
        0x289AA4: "and w23, w1, #0xffff",
        0x289ABC: "bl #0x1dd918",
        0x1DD950: "ldr x19, [x0, x8, lsl #3]",
        0x1DD95C: "ldrh w8, [x19, #0x18]",
        0x1DD968: "ldr x19, [x19, #0x38]",
        0x1DD9A0: "mov w0, #-0x7fffffff",
    }
    verify(dcp, sites)
    return {"id": TRACE_PROPERTY, "sites": {hex(pc): ins for pc, ins in sites.items()}}


def lcd_reference(dcp):
    decoder = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS)
    start, end = 0x3C71AE, 0x3C71C0
    rows = {
        hex(pc): f"{mnemonic} {operands}"
        for pc, _, mnemonic, operands in decoder.disasm_lite(dcp[start:end], start)
    }
    check(rows["0x3c71ae"] == "ldr r0, [pc, #0x2ec]", "LCD literal access")
    check(rows["0x3c71b2"] == "ubfx r1, r0, #0x14, #1", "LCD extracted bit")
    return rows


def register_writers(dcp):
    sites = {
        0x283380: "mov x1, #0x8000000",
        0x283384: "movk x1, #3, lsl #32",
        0x2C81E8: "bl #0x2c8214",
        0x2C81F4: "bl #0x2c8da0",
        0x2C8294: "ldrb w8, [x0, #0x1d0]",
        0x2C82B8: "mov w11, #0x34",
        0x2C82BC: "mul w11, w8, w11",
        0x2C82CC: "add w10, w11, w8, lsl #3",
        0x2C8560: "str w21, [x9, w8, uxtw]",
        0x2C9894: "mov w11, #0x8800",
        0x2C989C: "movk w11, #0x6b, lsl #16",
        0x2C98B0: "str w22, [x11, w9, uxtw]",
    }
    verify(dcp, sites)
    return {hex(pc): ins for pc, ins in sites.items()}


def main():
    firmware = validate()
    dcp = firmware[4096:]
    lcd, _ = scan(firmware)
    terms = re.compile(
        rb"\b(?:lec|pza)\b|current[ _-]?(?:offset|table|compensation)", re.IGNORECASE
    )
    names = {
        name: sum(
            bool(terms.search(m[0])) for m in re.finditer(rb"[ -~]{3,140}\x00", data)
        )
        for name, data in (("dcp", dcp), ("blm", image(firmware)), ("lcd", lcd))
    }
    print(
        json.dumps(
            {
                "build": "26D5036g",
                "address_literals": address_literals(dcp),
                "lcd_reference": lcd_reference(dcp),
                "candidate_names": names,
                "register_writers": register_writers(dcp),
                "register_trace_property": trace_path(dcp),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
