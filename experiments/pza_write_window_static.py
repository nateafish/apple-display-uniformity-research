"""Read the pinned J604 DCP and check nearby BLM M3 write ranges statically."""

import hashlib
import json
import struct
from collections import Counter
from pathlib import Path

from capstone import CS_ARCH_ARM, CS_MODE_MCLASS, CS_MODE_THUMB, Cs

from bcal_direction import dcp_file
from pza_access import decode
from pza_m3 import image
from pza_stream_calls import BULK, DIRECT, callers
from pza_switch_paths import A64, TEXT, thumb_terms
from pza_timing_override import spans, verify

DIGEST = "2b9a8266d6d3865d407020b47f3f878a4b2b000bcef7cef462d625691ad2aff8"
FILL = 0x51C4
GENERATED_CONFIG = {
    "full 10/11": (0x35A254, 0x35DBD8),
    "full other": (0x33E5A0, 0x341EE0),
    "base 10/11": (0x359F70, 0x35A114),
    "base other": (0x33E2BC, 0x33E460),
    "SFM2 10/11": (0x249D94, 0x24A7DC),
    "SFM2 other": (0x24A7EC, 0x24B234),
    "SFM3 10/11": (0x24B250, 0x24BC28),
    "SFM3 other": (0x24BC28, 0x24C5FC),
}
# Transcribed from the caller instructions. None denotes a stack object.
FILL_DESTINATIONS = {
    0x5B6: 0x10001298,
    0x9D0: 0x10006840,
    0x18B8: 0x100068D0,
    0x2774: 0x10006C62,
    0x3154: 0x10006C6B,
    0x42C6: 0x10006F48,
    0x4474: 0x1000709C,
    0x4480: 0x100071B4,
    0x45FC: 0x100072CC,
    0x47C6: None,
    0x487C: None,
    0x4934: None,
    0x59FE: 0x10008618,
    0x6AD0: 0x1000843C,
    0x79EA: 0x10008700,
    0x7A5E: None,
}


def verify_sites(thumb, blob):
    expected = {
        # Adjacent timestamp read, and the indexed read above both PZA banks.
        0x1832: ("movw", "r0, #0x7c44"),
        0x1836: ("movt", "r0, #0x406b"),
        0x183A: ("ldr", "r1, [r0, #4]"),
        0x183C: ("ldr", "r5, [r0]"),
        0xD9E: ("movw", "r6, #0x8640"),
        0xDA4: ("movt", "r6, #0x406e"),
        0xDAC: ("ldr.w", "r4, [r6, r5, lsl #2]"),
        0xDBC: ("cmp", "r5, #0xa"),
        # Row count and successive copies into the row feedback loop.
        0x9C0: ("movw", "r4, #0x6840"),
        0x9C4: ("movt", "r4, #0x1000"),
        0x9E0: ("movw", "r0, #0x8038"),
        0x9E4: ("movt", "r0, #0x4029"),
        0x9EA: ("ubfx", "r1, r0, #8, #7"),
        0x9F2: ("strh", "r1, [r4, #4]"),
        0xE74: ("movw", "r0, #0x6840"),
        0xE78: ("movt", "r0, #0x1000"),
        0xE7C: ("ldrh", "r0, [r0, #4]"),
        0x7E86: ("movw", "r5, #0x8630"),
        0x7E8E: ("movt", "r5, #0x1000"),
        0x7EAA: ("bl", "#0xe74"),
        0x7EAE: ("str", "r0, [r5, #8]"),
        0x7D7C: ("movw", "ip, #0x8630"),
        0x7D80: ("movt", "ip, #0x1000"),
        0x7D92: ("movw", "r8, #0x5ba4"),
        0x7D9E: ("movt", "r8, #0x406b"),
        0x7DA6: ("movs", "r3, #0"),
        0x7DD8: ("str.w", "r0, [r8, r3, lsl #3]"),
        0x7DEE: ("add.w", "r1, r8, r3, lsl #3"),
        0x7DF6: ("str", "r0, [r1, #4]"),
        0x7DF8: ("ldr.w", "r0, [ip, #8]"),
        0x7DFC: ("adds", "r3, #1"),
        0x7DFE: ("cmp", "r3, r0"),
        0x7E04: ("blo", "#0x7db0"),
        # Byte fill helper.
        0x51CA: ("strb", "r1, [r3], #1"),
    }
    for pc, pair in expected.items():
        insn = next(thumb.disasm_lite(blob[pc : pc + 4], pc))
        assert insn[2:] == pair, (hex(pc), insn)


def scan(thumb, blob):
    high_words = Counter()
    calls = set()
    for pc in range(0x3D4, len(blob) - 3, 2):
        (halfword,) = struct.unpack_from("<H", blob, pc)
        if halfword & 0xFBF0 != 0xF2C0 and halfword & 0xF800 != 0xF000:
            continue
        insn = next(thumb.disasm_lite(blob[pc : pc + 4], pc), None)
        if not insn:
            continue
        _, _, mnemonic, operands = insn
        if mnemonic == "movt":
            high_word = int(operands.split("#")[1], 0)
            if 0x406A <= high_word < 0x4070:
                high_words[high_word] += 1
        if mnemonic.startswith("b") and operands == f"#{FILL:#x}":
            calls.add(pc)
    assert high_words == {0x406B: 107, 0x406E: 5, 0x406F: 3}, high_words
    assert calls == FILL_DESTINATIONS.keys(), sorted(calls)
    feedback_end = 0x6B5BA4 + 127 * 8
    assert feedback_end == 0x6B5F9C and feedback_end < 0x6B8800
    print("BLM M3 display MOVT classes:", {hex(k): v for k, v in high_words.items()})
    for pc, address in FILL_DESTINATIONS.items():
        print(f"BLM M3 byte fill {pc:#06x}:", hex(address) if address else "stack")
    print(f"Row feedback upper bound (exclusive): {feedback_end:#x}")


def embedded_sources(dcp):
    for desc in (0x8794D0, 0x879580, 0x879630, 0x879FB8, 0x87A148, 0x87A2C8):
        start, _, vectors, _, _, _, gap, _, code, _, size = struct.unpack_from(
            "<11I", dcp, desc
        )
        assert vectors + gap == 0x400 and code == start + vectors, hex(desc)
        high, literals = thumb_terms(dcp[start : code + size], vectors)
        if desc == 0x879FB8:
            assert len(high) == 112 and not literals
            assert all(not 0x406B8800 <= addr < 0x406C0B40 for _, addr in high)
        elif desc == 0x8794D0:
            assert not high
            assert literals == [(0x2146, 0x406B553C), (0x36DE, 0x406B4010)]
        else:
            assert not high and not literals, hex(desc)


def generated_writer_ranges(dcp):
    timing_tail = spans(dcp, 0x24C5FC, 0x24C664)
    for name, (start, end) in GENERATED_CONFIG.items():
        ranges = spans(dcp, start, end)
        if name.startswith("SFM"):
            ranges += timing_tail
        # Compare logical addresses under both known relative mode biases.
        for shift in (-0x1000000, 0, 0x1000000):
            low = (0x6B8800 + shift) & 0xFFFFFFFF
            high = (0x6C0B40 + shift) & 0xFFFFFFFF
            overlapping = [
                pc for pc, dest, words in ranges if dest < high and dest + 4 * words > low
            ]
            assert not overlapping, (name, shift, overlapping)
        print(f"Generated {name}: {sum(words for _, _, words in ranges)} words, no overlap")


def verify_dcp_sites(dcp):
    verify(
        dcp,
        {
            0x2C9894: "mov w11, #0x8800",
            0x2C989C: "movk w11, #0x6b, lsl #16",
            0x2C98B0: "str w22, [x11, w9, uxtw]",
            0x2C993C: "mov w9, #0x8800",
            0x2C9944: "movk w9, #0x6b, lsl #16",
            0x2C9958: "str w22, [x10, w8, uxtw]",
            0x2CC8B8: "mov w25, #0x8000",
            0x2CC8BC: "mov w26, #0x8800",
            0x2CC8C4: "movk w25, #0x6b, lsl #16",
            0x2CC8C8: "movk w26, #0x6b, lsl #16",
            0x2CC8F8: "str w23, [x8, w9, uxtw]",
            0x2CC928: "add w25, w25, #4",
            0x2CC92C: "cmp w25, w26",
            0x2CC930: "b.ne #0x2cc8cc",
            0x2C8210: "b #0x2c99e0",
            0x2CA04C: "mov w25, #0x8000",
            0x2CA054: "movk w25, #0x6e, lsl #16",
            0x2CA0D8: "mov w26, w25",
            0x2CA104: "mov w2, wzr",
            0x2CA118: "str w2, [x9, w8, uxtw]",
            0x2CA144: "add w26, w26, #0x28",
            0x2CA148: "cmp x28, #0x14",
            0x2CA154: "add w25, w25, #4",
            0x2CA158: "cmp x21, #0xa",
            0x2CF3DC: "bl #0x2c99e0",
            0x2CF474: "bl #0x2c8da0",
            0x2CF494: "bl #0x2cf4b0",
            0x2FF414: "b.ne #0x2ff87c",
            0x2FF87C: "bl #0x57a8",
            0x2FF884: "b #0x2ff888",
            0x57BC: "bl #0x2a6ac",
        },
    )
    assert dcp.startswith(b"stk_fail\0", 0x809538)
    print("DCP writer, adjacent table end and setup entry checks passed")


def dcp_address_scan(dcp):
    for shift in (-0x1000000, 0, 0x1000000):
        low = (0x6B8800 + shift) & 0xFFFFFFFF
        high = (0x6C0B40 + shift) & 0xFFFFFFFF
        stores = [
            (pc, address)
            for pc, op, address, _ in decode(dcp, "arm", 0, 0, TEXT, region=(low, high))
            if op.startswith("st")
        ]
        expected = [] if shift else [(0x2C98B0, 0x6B8800), (0x2C9958, 0x6B8800)]
        assert stores == expected, (shift, stores)
    for address in (0x6B8800, 0x6BE680, 0x6C0B40):
        assert all(struct.pack(fmt, address) not in dcp for fmt in ("<I", "<Q"))
    print("DCP linear address scan: two original store sites, no shifted matches")


def blm_bulk_ranges(dcp):
    # Retain the prior static call-site decode and bound the temperature count
    # upstream, without calling the archive's optional machine readout.
    archive = (
        Path(__file__).resolve().parents[1]
        / "evidence/local/2026-12-21-bcal/pza-stream-calls.json"
    )
    entries = json.loads(archive.read_text())["site_to_group_stream_offset_word_count"]
    calls = callers(dcp)
    assert calls.keys() == {int(pc, 16) for pc in entries}
    assert Counter(calls.values()) == {BULK: 39, DIRECT: 5}
    verify(
        dcp,
        {
            0x20657C: "ldr w9, [x0, x9]",
            0x206580: "str w9, [x3]",
            0x206664: "cmp w8, #0x12",
            0x20666C: "cmp w9, #0x13",
            0x2066A8: "str w8, [x19, #0x620]",
            0x2066B4: "str w8, [x19, #0x624]",
            0x206A8C: "mov x9, #-0x11",
            0x206AAC: "add w10, w9, #0x13",
            0x206AB0: "str w10, [x19, #0x620]",
            0x206AB8: "b.lo #0x206a90",
            0x206AC4: "mov x9, #-0x11",
            0x206AE4: "add w10, w9, #0x13",
            0x206AE8: "str w10, [x19, #0x624]",
            0x206AF0: "b.lo #0x206ac8",
            0x333550: "mov x0, x20",
            0x333554: "mov w1, #0xf700",
            0x333560: "movk w1, #0x14, lsl #16",
            0x333564: "mov w3, #1",
            0x333568: "bl #0x1a3a7c",
            0x2AC2D4: "mov w3, #1",
            0x2AC2D8: "bl #0x1a3a7c",
        },
    )
    assert struct.unpack_from("<II", dcp, 0x871690) == (0x20655C, 0x801198FB)
    uncovered = 0
    for group, address, count in entries.values():
        if group == "temperature_axis":
            assert count == "axis count"
            count = 18
        if not isinstance(count, int):
            assert group == "RXTK_v1"
            uncovered += 1
            continue
        lo = int(address, 16)
        hi = lo + 4 * count
        for shift in (-0x1000000, 0, 0x1000000):
            target_lo = (0x6B8800 + shift) & 0xFFFFFFFF
            target_hi = (0x6C0B40 + shift) & 0xFFFFFFFF
            assert hi <= target_lo or lo >= target_hi, (group, address, count)
    assert uncovered == 6
    print("BLM bulk: 38 bounded calls, 6 legacy RXTK-v1 lengths left dynamic")


def timing_writer_reference(dcp):
    verify(
        dcp,
        {
            0x24C9EC: "str x0, [x19, #0x38]",
            0x24CD00: "bl #0x2b144",
            0x246634: "ldr x0, [x19, #0x30]",
            0x249CB4: "ldr x0, [x19, #0x30]",
        },
    )
    assert struct.unpack_from("<II", dcp, 0x87C3E0) == (0x2AC2B8, 0x80319804)
    A64.skipdata = True
    loads = [
        (pc, mnemonic, args)
        for pc, _, mnemonic, args in A64.disasm_lite(dcp[0x23C000:0x24F300], 0x23C000)
        if mnemonic.startswith("ld") and args.endswith(", #0x38]")
    ]
    assert loads == [
        (0x24CCF8, "ldr", "x0, [x19, #0x38]"),
        (0x24CF00, "ldr", "w11, [x21, #0x38]"),
    ]
    print("Timing module: sole direct +0x38 pointer load is on the release path")


def main():
    firmware = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(firmware).hexdigest() == DIGEST, "unsupported staged DCP"
    blob = image(firmware)
    thumb = Cs(CS_ARCH_ARM, CS_MODE_MCLASS | CS_MODE_THUMB)
    verify_sites(thumb, blob)
    scan(thumb, blob)
    dcp = firmware[4096:]
    embedded_sources(dcp)
    verify_dcp_sites(dcp)
    dcp_address_scan(dcp)
    generated_writer_ranges(dcp)
    blm_bulk_ranges(dcp)
    timing_writer_reference(dcp)


if __name__ == "__main__":
    main()
