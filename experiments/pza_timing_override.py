"""J604, 26D5036g. Decode timing-dependent BLM writers in the installed DCP.

Static analysis only. No execution of the image, display transactions, timing
changes, calibration file reads or emulated registers. The only IORegistry
values reported are the non-unique chip type and revision.
"""

import json
import struct
from collections import Counter

from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs
from factory_bcal import check, registry
from lac_read import validate
from pza_telemetry import tree

MD = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
MAIN = 0x87F1B0
SECONDARY = 0x880540


def word(d, p):
    return struct.unpack_from("<I", d, p)[0]


def code(d, first, limit):
    rows = {a: (op, args) for a, _, op, args in MD.disasm_lite(d[first:limit], first)}
    check(len(rows) * 4 == limit - first, f"decode gap at {first:#x}")
    return rows


def verify(d, entries):
    for pc, expected in entries.items():
        found = " ".join(code(d, pc, pc + 4)[pc]).strip()
        check(found == expected, f"check {pc:#x}: {found}")


def slots(d):
    # Check the target and discriminator together, not just the slot number.
    out = {}
    for base, offset, target, tag in [
        (0x86B490, 0x158, 0x1803D8, 0x4D19),
        (0x86B490, 0x130, 0x180404, 0xF03F),
        (0x8579A8, 0xF0, 0x1071D0, 0x40EB),
        (MAIN, 0x2B0, 0x31997C, 0x2460),
        (MAIN, 0x550, 0x315FE0, 0xEDD0),
        (MAIN, 0x11C8, 0x303414, 0x8E20),
        (SECONDARY, 0x440, 0x300998, 0x844C),
        (SECONDARY, 0x578, 0x3004E8, 0xBB9C),
        (SECONDARY, 0x558, 0x3005A8, 0xE2A0),
        (SECONDARY, 0x8B8, 0x2FD1A4, 0x8DC1),
        (SECONDARY, 0x8C0, 0x25BEE8, 0x3771),
        (0x89DC38, 0xF0, 0x23C13C, 0x7CAC),
        (0x89DC38, 0xE8, 0x249CCC, 0x4E3C),
        (0x87D3F0, 0, 0x2AC278, 0x9804),
        (0x87C3E0, 0, 0x2AC2B8, 0x9804),
    ]:
        p = base + offset
        check(word(d, p) == target and word(d, p + 4) & 65535 == tag, hex(p))
        out[hex(p)] = hex(target)
    return out


def selectors(d):
    verify(
        d,
        {
            0x17FC54: "add x1, x1, #0xd84",
            0x17FC5C: "add x0, x19, #0xac",
            0x1803D8: "ldr w0, [x0, #0xac]",
            0x184BA0: "ldp w8, w9, [x19, #0xa8]",
            0x184BA4: "ubfx w10, w9, #4, #4",
            0x184BA8: "add w10, w10, #0x41",
            0x184BAC: "and w9, w9, #0xf",
            0x184BE0: "add x0, x0, #0xe4e",
            0x24CA08: "ldr x9, [x16, #0x158]",
            0x24CA14: "movk x17, #0x4d19, lsl #48",
            0x24CA1C: "and w8, w0, #0xfffffffe",
            0x24CA24: "cmp w8, #0x10",
            0x24CA28: "cset w8, eq",
            0x24CA2C: "adrp x21, #0xb33000",
            0x24CA30: "str w8, [x21, #0x5a8]",
            0x31F03C: "add w9, w8, #1",
            0x31F048: "str w9, [x19, #0x370]",
            0x316044: "ldr w0, [x19, #0x370]",
            0x300A04: "ldr w0, [x19, #0x360]",
            0x303448: "cmp w0, #5",
            0x2FD1A4: "sub x0, x0, #0x10",
            0x2FD1D8: "mov x17, #0x11c8",
            0x2FD204: "mov x17, #0x550",
            0x2FD21C: "cbnz x20, #0x2fd250",
            0x2FD24C: "cbz x0, #0x2fd2cc",
            0x2FD1EC: "cbz w0, #0x2fd2cc",
            0x2FD218: "mov w19, w0",
            0x2FD258: "mov w1, #1",
            0x2FD268: "ldr x8, [x16, #0xf0]!",
            0x2FD26C: "movk x16, #0x40eb, lsl #48",
            0x1071D4: "mov w9, #0x14",
            0x1071D8: "orr x8, x9, x8, lsl #5",
            0x1071DC: "add x9, x0, #0x2c",
            0x1071E0: "ldr w0, [x9, x8]",
            0x11001C: "add x1, x1, #0xac8",
            0x110024: "add x0, x20, #0x28",
            0x110028: "mov w1, #1",
            0x11002C: "bl #0x1102c4",
            0x1102DC: "mov w23, w1",
            0x1102E0: "add x22, x0, #4",
            0x1102E8: "add x21, x22, x23, lsl #5",
            0x110440: "add x1, x1, #0xb9a",
            0x110448: "ldr w2, [x21, #0x14]",
            0x110470: "ldr w2, [x21, #0x18]",
            0x2FD274: "mov w8, w0",
            0x2FD278: "mov w0, wzr",
            0x2FD27C: "asr w8, w8, #0x10",
            0x2FD280: "cmp w8, #0x3a",
            0x2FD284: "b.le #0x2fd2a4",
            0x2FD2A0: "b #0x2fd2cc",
            0x2FD2B4: "cmp w19, #5",
            0x2FD2B8: "mov w8, #7",
            0x2FD2BC: "b #0x2fd2c8",
            0x2FD2C0: "cmp w19, #5",
            0x2FD2C4: "mov w8, #6",
            0x2FD2C8: "csel w0, w8, wzr, eq",
        },
    )
    for a, label in [
        (0xB98E4E, b"[AFK]ChipID %x ChipRev %c%d ChipVariant"),
        (0x3A9AC8, b"VerticalAttributes"),
        (0x3A9B9A, b"PreciseSyncRate"),
        (0x8354D5, b"IOMFB: Overriding tunables with target"),
    ]:
        check(d.startswith(label, a), hex(a))
    names = {}
    for index in (4, 5, 6):
        at = word(d, 0x87F0C0 + 8 * index)
        names[index + 1] = d[at : d.index(b"\0", at)].decode("ascii")
    check(
        list(names.values())
        == ["DispTarget604", "DispTarget604SFM2", "DispTarget604SFM3"],
        "target table",
    )
    rules = {}
    for pc in [0x2FD288, 0x2FD290, 0x2FD298, 0x2FD2A4, 0x2FD2AC]:
        pair = code(d, pc, pc + 8)
        m, r = pair[pc]
        branch, target = pair[pc + 4]
        check(m == "cmp" and r.startswith("w8, #"), hex(pc))
        hz = int(r.split("#")[1], 0)
        if branch == "b.ne":
            check(pc == 0x2FD2AC and target == "#0x2fd2cc", "fallthrough")
            dest = pc + 8
        else:
            check(branch == "b.eq", "conditional target")
            dest = int(target[1:], 0)
        rules[hz] = {0x2FD2C0: 6, 0x2FD2B4: 7}[dest]
    rates = []
    for t in tree(d, 0x8A3928)[1]["vid-link-data"]["timing"]:
        v = t["axis-1"]
        sr = v["syncRate"]
        rates.append([sr, v["derivedSyncRate"], rules.get(sr >> 16, 0)])
    (chosen,) = registry("-p", "IODeviceTree", "-n", "chosen", "-r", "-d", "1")
    (io,) = registry("-p", "IODeviceTree", "-n", "arm-io", "-r", "-d", "1")
    chip = int.from_bytes(chosen["chip-id"], "little")
    rev = int.from_bytes(io["chip-revision"], "little")
    check(chip == 0x8132 and rev <= 255, "chip")
    return {
        "chip": hex(chip),
        "arm_io_revision": hex(rev),
        "revision_family_if_same_as_AFK": int((rev & ~1) == 0x10),
        "targets": names,
        "target5_integer_vertical_Hz_to_override": rules,
        "dictionary_sync_derived_Q16_candidate_only": rates,
    }


def paths(d):
    verify(
        d,
        {
            0x3201B8: "mov w8, #0x3ce8",
            0x3201CC: "adrp x16, #0x89d000",
            0x3201D0: "add x16, x16, #0xc28",
            0x3201D4: "add x16, x16, #0x10",
            0x3201E8: "str x0, [x8]",
            0x27DA58: "cbz w0, #0x27da98",
            0x27DA60: "ldr x1, [x19, #0x6380]",
            0x27DA64: "mov x2, x20",
            0x27DA78: "mov x17, #0x2b0",
            0x31997C: "ldr x0, [x0, #0x3ce8]",
            0x319990: "ldr x3, [x16, #0xe8]!",
            0x249CF8: "mov x20, x2",
            0x249D38: "ldr x9, [x16, #0x8b8]",
            0x249D4C: "cbz w0, #0x24b234",
            0x249D80: "cbz w8, #0x24a7dc",
            0x249D84: "cmp w20, #7",
            0x249D88: "b.eq #0x24b250",
            0x249D8C: "cmp w20, #6",
            0x24A7DC: "cmp w20, #7",
            0x24A7E0: "b.eq #0x24bc28",
            0x24A7E4: "cmp w20, #6",
            0x24C8CC: "ldr x8, [x16, #0xf0]!",
            0x24C8D0: "movk x16, #0x7cac, lsl #48",
            0x23C17C: "mov x17, #0x558",
            0x23C190: "cbz w0, #0x23c224",
            0x23C1A8: "mov x17, #0x440",
            0x23C1E8: "ldr w8, [x8, #0x5a8]",
            0x23C1EC: "cbz w8, #0x23c244",
            0x23C2DC: "cmp w21, #5",
            0x23C2E0: "b.eq #0x246634",
            0x246634: "ldr x0, [x19, #0x30]",
            0x246638: "bl #0x35a254",
            0x242F0C: "cmp w21, #5",
            0x242F10: "b.eq #0x249cb4",
            0x249CB4: "ldr x0, [x19, #0x30]",
            0x249CB8: "bl #0x33e5a0",
            0x249C78: "ldr x3, [x16, #0xe8]!",
            0x249C7C: "mov x2, xzr",
            0x24C9CC: "adrp x16, #0x87c000",
            0x24C9D0: "add x16, x16, #0x3d0",
            0x24C9EC: "str x0, [x19, #0x38]",
            0x24C998: "adrp x16, #0x87d000",
            0x24C99C: "add x16, x16, #0x3e0",
            0x24C9B0: "stp x16, x20, [x0]",
            0x24C9B4: "str x0, [x19, #0x30]",
            0x2AC278: "ldr x8, [x0, #8]",
            0x2AC27C: "ldr w9, [x8, #0xc]",
            0x2AC284: "add w1, w9, w1",
            0x2AC288: "and w9, w1, #0xfffffffc",
            0x2AC28C: "str w2, [x10, w9, uxtw]",
            0x2AC290: "ldr x0, [x8, #0x18]",
            0x2AC2D4: "mov w3, #1",
            0x2AC2D8: "bl #0x1a3a7c",
            0x298748: "mov w9, #0x608c",
            0x298764: "add x25, x0, x9",
            0x2989BC: "mov x17, #0x8b8",
            0x2989CC: "blraa x8, x16",
            0x2989D0: "str w0, [x25]",
            0x3004EC: "add x8, x8, #6, lsl #12",
            0x3004FC: "ldr w9, [x8, #0x8c]",
            0x300504: "str w9, [x2]",
            0x2833E0: "stp xzr, xzr, [x20, #8]",
            0x2833E4: "str xzr, [x20, #0x18]",
            0x283428: "str x0, [x20]",
            0x283430: "str x20, [x19, #0x6380]",
            0x180404: "ldrb w8, [x0, #0x9b]",
            0x180408: "and w0, w8, #3",
            0x3005D0: "mov x17, #0x130",
            0x3005E4: "and w8, w0, #0xfffffffe",
            0x3005EC: "cmp w8, #2",
            0x3005F0: "cset w0, ne",
            0x2D84D4: "mov x17, #0x558",
            0x2D8514: "strb w0, [x22]",
            0x2D851C: "str x22, [x19, #0xb8]",
            0x2CF1B0: "tbz w8, #0, #0x2cf3b0",
            0x2CF1B8: "ldr x22, [x19, #0xb8]",
            0x2CF1CC: "mov x17, #0x440",
            0x2CF1E0: "ldrb w8, [x22]",
            0x2CF1E4: "cmp w8, #1",
            0x2CF1DC: "blraa x8, x16",
            0x2CF1E8: "b.ne #0x2cf240",
            0x2CF21C: "stp x16, x20, [x0]",
            0x2CF220: "str x0, [x22, #8]",
            0x2CF228: "ldr w8, [x23, #0x5a8]",
            0x2CF230: "cmp w21, #5",
            0x2CF238: "bl #0x359f70",
            # The fallback writes 0x01204010 as data to 0x6b54e0.
            0x2CF244: "mov w22, #0x4014",
            0x2CF248: "movk w22, #0x6b, lsl #16",
            0x2CF258: "mov w10, #0x2000000",
            0x2CF25C: "str w10, [x8, w9, uxtw]",
            0x2CF28C: "adrp x23, #0x3fe000",
            0x2CF290: "add w22, w22, #0x20",
            0x2CF294: "add x23, x23, #0x7f8",
            0x2CF298: "mov w24, #8",
            0x2CF2A0: "ldr w2, [x23, x21, lsl #2]",
            0x2CF2B0: "str w2, [x9, w8, uxtw]",
            0x2CF2DC: "add w22, w22, #4",
            0x2CF2E4: "b.ne #0x2cf29c",
            0x2CF2F0: "mov w9, #0x4010",
            0x2CF2F4: "add w8, w8, #0x6b5, lsl #12",
            0x2CF2F8: "add w1, w8, #0x4e0",
            0x2CF2FC: "movk w9, #0x120, lsl #16",
            0x2CF304: "str w9, [x10, w8, uxtw]",
            0x2CF340: "bl #0x33e2bc",
            0x2CF354: "add x2, sp, #0xc",
            0x2CF364: "mov x17, #0x578",
            0x2CF380: "cmp w8, #7",
            0x2CF390: "bl #0x35879c",
            0x2CF3A0: "bl #0x33cb58",
            0x2CF3B8: "bl #0x2c8214",
            0x2CF3C4: "tbnz w8, #1, #0x2cf46c",
            0x2CF474: "bl #0x2c8da0",
        },
    )


def spans(d, begin, end):
    """Recover w1 at each writer statically, collapsing simple counted ranges.

    Only handles the fixed generated functions listed below. Each backward edge
    covers exactly one call with a 4-byte step, a literal count and no alternate
    exits. No branch is executed, and no data is written into a simulated map.
    """
    rows = code(d, begin, end)
    widths = {}
    for p, (op, arg) in rows.items():
        if op != "b.ne":
            continue
        start = int(arg[1:], 0)
        loop = [q for q in range(start, p, 4) if rows[q][0] == "blraa"]
        (call,) = loop
        if rows[p - 4] == ("adds", "x23, x23, #4"):
            check(
                rows[start - 4] == ("mov", "x23, #-0x8000")
                and ("add", "w1, w23, #0x935, lsl #12")
                in [rows[q] for q in range(start, call, 4)],
                hex(p),
            )
            widths[call] = 0x8000 // 4
            continue
        check(rows[p - 8] == ("add", "w20, w20, #4"), hex(p))
        check(("mov", "w1, w20") in [rows[q] for q in range(start, call, 4)], hex(call))
        sub, operands = rows[p - 4]
        counter, src, step = operands.split(", ")
        check(sub == "subs" and src == counter and step == "#1", hex(p))
        definition = next(
            q
            for q in range(start - 4, begin - 1, -4)
            if rows[q][1].startswith(("w" + counter[1:] + ", ", counter + ", "))
        )
        init, val = rows[definition]
        check(init == "mov" and ", #" in val, hex(definition))
        count = int(val.split("#")[1], 0)
        check(0 < count <= 4096, "writer range")
        widths[call] = count

    refs = []
    constants = {}
    for pc, (op, arg) in rows.items():
        fields = arg.split(", ")
        dest = fields[0]
        if dest.startswith("x") and op in {
            "add",
            "adrp",
            "mov",
            "movk",
            "ldp",
            "ldr",
            "subs",
        }:
            constants.pop("w" + dest[1:], None)
        if op in ("blraa", "braa"):
            check(rows[pc - 4] == ("movk", "x16, #0x9804, lsl #48"), hex(pc))
            check(constants["w1"] % 4 == 0 and constants["w1"] < 0x2800000, hex(pc))
            refs.append((pc, constants.pop("w1"), widths.get(pc, 1)))
            constants.pop("w9", None)
        elif op == "b.ne":
            constants.pop("w20", None)
            for q in range(int(arg[1:], 0), pc, 4):
                if rows[q][0] in {"add", "adds", "subs"}:
                    constants.pop("w" + rows[q][1].split(",")[0][1:], None)
        elif op == "mov" and arg == "x23, #-0x8000":
            constants["w23"] = -0x8000
        elif op == "adds":
            check(arg == "x23, x23, #4", hex(pc))
        elif op == "bl":
            callee = int(arg[1:], 0)
            limit = {
                0x358848: 0x358EA0,
                0x358EA0: 0x359938,
                0x359938: 0x359F70,
                0x359F70: 0x35A114,
                0x33CC04: 0x33D25C,
                0x33D25C: 0x33DCF4,
                0x33DCF4: 0x33E2BC,
                0x33E2BC: 0x33E460,
                0x33CB58: 0x33CC04,
                0x35879C: 0x358848,
            }[callee]
            constants.pop("w9", None)
            constants.pop("w1", None)
            refs.extend(spans(d, callee, limit))
        elif op == "b":
            check(arg == "#0x24c5fc" and pc + 4 == end, hex(pc))
        elif op in ("mov", "movk", "add", "orr") and dest in (
            "w1",
            "w9",
            "w24",
            "w25",
            "w26",
            "w20",
            "w22",
            "w23",
        ):
            src = fields[1]
            if src == "wzr" or (
                not src.startswith("#") and src not in constants and op != "movk"
            ):
                check(dest != "w1", hex(pc))
                constants.pop(dest, None)
                continue
            if op == "mov":
                v = int(src[1:], 0) if src.startswith("#") else constants[src]
            elif op == "movk":
                check(fields[2] == "lsl #16", hex(pc))
                v = (constants[dest] & 65535) | int(src[1:], 0) << 16
            else:
                delta = (
                    int(fields[2][1:], 0)
                    if fields[2].startswith("#")
                    else constants[fields[2]]
                )
                if len(fields) == 4:
                    check(fields[3] == "lsl #12", hex(pc))
                    delta <<= 12
                v = constants[src] + delta if op == "add" else constants[src] | delta
            constants[dest] = v & 0xFFFFFFFF
        elif op not in {
            "sub",
            "mov",
            "movk",
            "add",
            "orr",
            "ldr",
            "ldp",
            "stp",
            "adrp",
            "autda",
            "autibsp",
            "pacibsp",
            "retab",
            "subs",
            "b.ne",
        }:
            raise ValueError(f"unreviewed operation at {pc:#x}")
    return refs


def offsets(refs):
    return [base + j * 4 for _, base, count in refs for j in range(count)]


def summarize(d):
    paths(d)
    results = {
        "model": "Mac16,1",
        "build": "26D5036g",
        "method_slots": slots(d),
        "selection": selectors(d),
    }
    check(code(d, 0x24C5FC, 0x24C664)[0x24C660][0] == "braa", "common tail")
    tail = spans(d, 0x24C5FC, 0x24C664)
    check(offsets(tail) == [0x985C3C, 0x985C40], "common destinations")
    cases = {}
    groups = {}
    for label, first, limit in [
        ("base_full_rev_10_11", 0x35A254, 0x35DBD8),
        ("base_full_other_rev", 0x33E5A0, 0x341EE0),
        ("base_other_rev", 0x33E2BC, 0x33E460),
        ("base_rev_10_11", 0x359F70, 0x35A114),
        ("SFM2_rev_10_11", 0x249D94, 0x24A7DC),
        ("SFM2_other_rev", 0x24A7EC, 0x24B234),
        ("SFM3_rev_10_11", 0x24B250, 0x24BC28),
        ("SFM3_other_rev", 0x24BC28, 0x24C5FC),
    ]:
        refs = spans(d, first, limit)
        if label.startswith("SFM"):
            refs += tail
            check(len(refs) == 64 and len(offsets(refs)) == 304, label)
        dest = offsets(refs)
        groups[label] = dest
        blm = [a for a in dest if 0x6B4000 <= a < 0x6E1840]
        fixed = [0x6B4014, *range(0x6B4034, 0x6B4054, 4)]
        if label.startswith("base"):
            fixed += [0x6B4940, 0x6B4958, 0x6B495C, 0x6B54E0, 0x6B7F04, 0x6B7F08]
        check(blm == fixed, label)
        cases[label] = {
            "begin": hex(first),
            "static_writer_sites_including_tail": len(refs),
            "word_count_from_ranges": len(dest),
            "blm_offsets": list(map(hex, blm)),
            "pages": {
                hex(k): n for k, n in sorted(Counter(a & ~4095 for a in dest).items())
            },
        }
    for suffix in ("other_rev", "rev_10_11"):
        base = groups["base_" + suffix]
        full = groups["base_full_" + suffix]
        check(
            [x for x in full if 0x6B4000 <= x < 0x6E1840] == base,
            "additional BLM offsets",
        )
    check(groups["base_other_rev"] == groups["base_rev_10_11"], "revision base")
    check(
        len({tuple(groups[k]) for k in groups if k.startswith("SFM")}) == 1, "overrides"
    )
    verify(
        d,
        {
            0x24A798: "adrp x23, #0x797000",
            0x24A7A0: "add x23, x23, #0x41c",
            0x24B1F0: "adrp x23, #0x797000",
            0x24B1F8: "add x23, x23, #0x41c",
            0x24BC20: "bl #0x35879c",
            0x24C5F8: "bl #0x33cb58",
            0x3587F4: "adrp x23, #0x78f000",
            0x3587FC: "add x23, x23, #0x4f8",
            0x33CBB0: "adrp x23, #0x78f000",
            0x33CBB8: "add x23, x23, #0x4f8",
            0x33E318: "adrp x24, #0x797000",
            0x33E320: "add x24, x24, #0x41c",
            0x359FCC: "adrp x24, #0x797000",
            0x359FD4: "add x24, x24, #0x41c",
        },
    )
    for pc in (0x24A780, 0x24B1D8, 0x3587D4, 0x33CB90, 0x33E2FC, 0x359FB0):
        verify(d, {pc: "mov w2, #0x2000000"})
    a, b = [struct.unpack_from("<8I", d, p) for p in (0x79741C, 0x78F4F8)]
    results["row_group_differences"] = {
        hex(0x6B4034 + 4 * j): [hex(x), hex(y)]
        for j, (x, y) in enumerate(zip(a, b))
        if x != y
    }
    check(
        results["row_group_differences"]
        == {"0x6b4034": ["0x130000", "0x170000"], "0x6b4038": ["0x230014", "0x230018"]},
        "group words",
    )
    results["fallback_0x2cf240"] = {
        "0x6b4014": "0x2000000",
        "first_two_words_at_0x6b4034": [hex(word(d, p)) for p in (0x3FE7F8, 0x3FE7FC)],
        "0x6b54e0": "0x1204010",
    }
    results["static_ranges"] = cases
    return results


if __name__ == "__main__":
    print(json.dumps(summarize(validate()[4096:]), indent=2))
