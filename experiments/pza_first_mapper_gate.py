"""Inspect J604's first Mapper phase gate and installed calibration alternatives."""

import json
import struct
from collections import Counter
from pathlib import Path

import numpy as np
from factory_bcal import CACHE, bcal, check, local_record, payload, registry, split_adcl
from lac_read import validate
from pza_lec_completion import thumb_sites
from pza_m3 import image
from pza_timing_override import verify


def installed_assets():
    (product,) = registry("-r", "-d", "1", "-p", "IODeviceTree", "-n", "product")
    panel = product["coverglass-serial-number"].decode("ascii")
    entries = [p for p in CACHE.iterdir() if p.name.startswith("ADCL") and p.is_file()]
    record, _ = local_record()
    parts = split_adcl(payload(record))
    (body,) = parts[b"BCAL"]
    grid, _ = bcal(body)
    generic = {}
    for file in sorted(Path("/System/Library/Display/J604").glob("*.bin")):
        data = file.read_bytes()
        tag, version, words = struct.unpack_from("<4sII", data)
        check(
            (tag, version, words * 4) == (b"LCDA", 3 << 16, len(data)), "generic ADCL"
        )
        counts = Counter()
        offset = 12
        while offset < len(data):
            check(offset + 12 <= len(data), "short generic child")
            child, _, length = struct.unpack_from("<4sII", data, offset)
            check(
                length >= 3 and offset + 4 * length <= len(data), "generic child size"
            )
            counts[child[::-1].decode("ascii").strip()] += 1
            offset += 4 * length
        generic[file.name] = dict(counts)
    check(len(generic) == 9, "installed J604 variant count")
    return {
        "cached_adcl_files": len(entries),
        "cache_names_matching_current_panel": sum(panel in p.name for p in entries),
        "matched_adcl_bcal_version": 1,
        "matched_bcal_axis_counts": list(body[214:217]),
        "nonzero_samples_by_column": np.count_nonzero(grid, axis=(0, 1)).tolist(),
        "j604_generic_top_level_blocks": generic,
    }


def mapper_phase(firmware, code):
    position = firmware.index(code)
    descriptor = firmware.index(struct.pack("<III", position - 4096, 0x400000, 0x3D4))
    (gap,) = struct.unpack_from("<I", firmware, descriptor + 24)
    (start,) = struct.unpack_from("<I", firmware, descriptor + 104)
    source, kind, size = struct.unpack_from("<III", firmware, descriptor + 112)
    check((gap, start, kind, size) == (0x2C, 0x66A0, 0x500000, 0x190), "M3 mapper data")
    phase_table = 4096 + source + 0x66BC - start
    states = []
    for index in range(7):
        state, event, worker, callback = struct.unpack_from(
            "<4I", firmware, phase_table + 16 * index
        )
        check(state == index, "mapper state")
        states.append(
            {
                "state": state,
                "event": event,
                "worker": hex((worker & ~1) - 0x100000 - gap),
                "callback": hex((callback & ~1) - 0x100000 - gap),
            }
        )
    check(states[1]["event"] == 1 and states[1]["worker"] == "0x1b1a", "opening state")
    vectors = {102: 0x5E9C, 103: 0x5ED0, 144: 0x5E7C}
    for index, handler in vectors.items():
        (pointer,) = struct.unpack_from("<I", code, index * 4)
        check(pointer == 0x100000 + gap + handler + 1, "mapper phase vector")
    sites = thumb_sites(
        code,
        {
            0x535E: "ldr.w r0, [r5, #0xc34]",
            0x5366: "ubfx r0, r0, #1, #1",
            0x5372: "bl #0x26de",
            0x26EA: "movs r4, #0",
            0x272E: "movs r2, #1",
            0x2730: "strb r1, [r5, #1]",
            0x274A: "str.w r2, [r5, #0x1dc]",
            0x274E: "str.w r4, [r5, #0x1e0]",
            0x2752: "str.w r2, [r5, #0x1e4]",
            0x2756: "str.w r4, [r5, #0x1e8]",
            0x2812: "bl #0x6366",
            0x2820: "bl #0x6366",
            0x2868: "strb.w r0, [r5, #0x204]",
            0x2614: "cmp r3, r1",
            0x2616: "bne #0x262a",
            0x2620: "blx r2",
            0x268A: "cmp r3, r1",
            0x268C: "bne #0x26a0",
            0x2696: "blx r2",
            0x5EA6: "bl #0x5816",
            0x5EDA: "bl #0x57f4",
            0x5E88: "bl #0x2f56",
            0x581A: "movs r0, #2",
            0x581C: "bl #0x2f56",
            0x57F8: "movs r0, #1",
            0x57FA: "bl #0x2f56",
            0x2F90: "str.w r2, [r1, #0x1e0]",
            0x2FB2: "str.w r0, [r4, #0x1e8]",
            0x2FD2: "str r1, [r0]",
            0x303E: "str r4, [r3]",
            0x1B2A: "cbz r0, #0x1b42",
            0x1B50: "b.w #0x1c88",
            0x1C7A: "bl #0xb36",
            0x1C94: "ldrb.w r0, [r0, #0x204]",
            0x1C9A: "cbz r0, #0x1cb2",
            0x1CC0: "b.w #0x1d58",
            0x1D4A: "bl #0xb36",
            0x219A: "bl #0xb36",
            0xE3A: "str.w r1, [r8, #0x58]",
        },
    )
    strings = [
        ("mapper_frame0_isr_config", 0x8435),
        ("signal_out_of_sync", 0x8218),
    ]
    for name, address in strings:
        check(
            firmware.startswith(
                name.encode() + b"\0", 4096 + 0x3E85E6 + address - 0x805E
            ),
            "BLM mapped string",
        )
    return {"states": states, "vectors": vectors, "m3_sites": sites}


def firmware_sites(dcp):
    sites = {
        0x2CA990: "tbnz w8, #0, #0x2ca9f0",
        0x2CAA88: "bl #0x329980",
        0x2CAAF0: "bl #0x31beec",
        0x2CAB08: "and w8, w8, #0x1f",
        0x2CAB0C: "cmp w8, #4",
        0x329A2C: "add x8, x8, #0x562",
        0x31BF40: "add x8, x8, #0x5ef",
        0x1B7330: "cmp w9, #0x10, lsl #12",
        0x1B74E0: "cmp w2, #6",
        0x1B74E4: "b.hi #0x1b7530",
        0x1C248C: "cbz x2, #0x1c24cc",
        0x1B759C: "madd w8, w9, w8, w10",
        0x2C8318: "mov w10, #0x3624",
        0x2C8DD0: "b.ne #0x2c99b8",
        0x2C9828: "ldrb w8, [x27, #0x19e]",
        0x2C9834: "cbz w8, #0x2c991c",
    }
    verify(dcp, sites)
    for address, name in (
        (0x845562, "write_bcon_register_safe"),
        (0x8455EF, "read_bcon_register_safe"),
    ):
        check(dcp.startswith(name.encode() + b"\0", address), "BCON method name")
    return {hex(address): row for address, row in sites.items()}


if __name__ == "__main__":
    firmware = validate()
    print(
        json.dumps(
            {
                "build": "26D5036g",
                "mapper_phase_gate": mapper_phase(firmware, image(firmware)),
                "dcp_sites": firmware_sites(firmware[4096:]),
                "installed_assets": installed_assets(),
            },
            indent=2,
        )
    )
