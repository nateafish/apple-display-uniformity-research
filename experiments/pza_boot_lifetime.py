"""Read static J604 DCP instructions for cold boot, ADCL and BLM wake."""

import json
import struct

from lac_read import check, validate
from pza_switch_paths import A64, op


def snapshot(image):
    slots = {
        "did_boot": (0x87F1E8, 0x31ED78, 0x24BF),
        "did_power_on": (0x87F1E0, 0x332D4C, 0xC1AA),
        "blm_did_boot": (0x87B418, 0x2D8468, 0x5B9F),
        "blm_wake": (0x87B450, 0x2CEFBC, 0x1151),
        "blm_static": (0x87B448, 0x2CF178, 0x4E2C),
        "blm_power_off": (0x87B438, 0x2D81D8, 0xB3C6),
        "factory_resource": (0x880250, 0x2FF888, 0x066F),
        "reload_property": (0x880EE8, 0x2FC9D4, 0xC83C),
    }
    for label, (slot, target, tag) in slots.items():
        pc, value = struct.unpack_from("<II", image, slot)
        check((pc, value & 0xFFFF) == (target, tag), label)

    cold = {
        0x281A3C: "bl #0x283144",
        0x281A74: "cbz w21, #0x281ab8",
        0x283918: "blraa x8, x16",
        0x28391C: "tbz w0, #0, #0x283b4c",
        0x283940: "blraa x8, x16",
        0x283944: "tbz w0, #0, #0x283b74",
        0x3238D8: "blraa x8, x16",
        0x2D856C: "add x0, x19, #0xc4",
        0x2D8570: "mov w1, #0x110",
        0x2D8574: "bl #0x57c0",
        0x2D8580: "mov w10, #0x1c60",
        0x2D8584: "add x9, x19, #0xf9c",
        0x2D8588: "movk w10, #1, lsl #16",
        0x2D8590: "add x8, x8, #8",
        0x2D8594: "str q0, [x9, x11]",
        0x2D8598: "subs x10, x10, #8",
        0x2D859C: "b.ne #0x2d858c",
        0x57D0: "eor x1, x1, x1",
    }
    wake = {
        0x2902F4: "blraa x8, x16",
        0x3331A4: "movk x16, #0x1151, lsl #48",
        0x333264: "movk x16, #0x4e2c, lsl #48",
        0x2CF020: "strb wzr, [x19, #0xc0]",
        0x2D8204: "orr w8, w8, w10",
        0x2D826C: "orr w8, w8, w9",
        0x2CF474: "bl #0x2c8da0",
        0x2CF47C: "and w8, w8, #0xfffffffd",
    }
    calibration = {
        0x2FF98C: "bl #0x1c4484",
        0x2FF9D0: "strb w20, [x22]",
        0x2FCB4C: "bl #0x1c4484",
        0x1C4680: "bl #0x1b675c",
        0x2FF4C4: "bl #0x1b675c",
        0x2FF5A4: "bl #0x1b675c",
        0x1B69A0: "b #0x1b7304",
        0x2D7C68: "strb wzr, [x0, #0x1d0]",
        0x2D8100: "add x0, x8, #0xf9c",
        0x2D8114: "orr w10, w10, #2",
        0x2D8120: "strb w10, [x9, #0x1d0]",
        0x2C81F4: "bl #0x2c8da0",
        0x2C8DC8: "ldrb w8, [x0, #0x1d0]",
        0x2C8DD0: "b.ne #0x2c99b8",
        0x2C8294: "ldrb w8, [x0, #0x1d0]",
        0x2CB6BC: "ldrb w8, [x0, #0x1d0]",
        0x2CCC80: "ldrb w8, [x20, #0x1d0]",
        0x2CCD38: "ldrb w16, [x20, #0x19e]",
        0x2C9828: "ldrb w8, [x27, #0x19e]",
    }
    for group in (cold, wake, calibration):
        for pc, instruction in group.items():
            check(op(image, pc) == instruction, f"instruction at {pc:#x}")

    # Searches direct references. Indirect stores and calls are not included.
    start, end = 0x2C5800, 0x2D9000
    writes = [
        pc
        for pc, _, mnemonic, operands in A64.disasm_lite(image[start:end], start)
        if mnemonic.startswith("st") and operands.endswith("#0x1d0]")
    ]
    check(writes == [0x2D7C68, 0x2D8120], "direct validity stores")
    return {
        "build": "26D5036g",
        "slots": {name: [hex(x) for x in row] for name, row in slots.items()},
        "cold_boot": {hex(pc): ins for pc, ins in cold.items()},
        "wake": {hex(pc): ins for pc, ins in wake.items()},
        "calibration": {hex(pc): ins for pc, ins in calibration.items()},
        "direct_valid_byte_writes_in_blm": [hex(x) for x in writes],
    }


if __name__ == "__main__":
    print(json.dumps(snapshot(validate()[4096:]), indent=2))
