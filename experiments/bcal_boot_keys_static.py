"""Classify the 33 nonliteral boot-argument sites on J604, 26D5036l.

Static only. No boot arguments, properties or device state are set or read.
"""
import hashlib
import json
import re
from collections import Counter, defaultdict

from bcal_boot_order_static import DIGEST, DCP_PARTS, calls, code, dcp_file, verify, word
from bcal_registration_static import code_refs
from pza_boot_host import name_rows
from pza_boot_inputs import ARG_PARSER, TEXT_SIZE, literal
from pza_timing_override import MD


def string(d, pc):
    assert TEXT_SIZE <= pc < len(d)
    return d[pc:pc + 145].split(b"\0", 1)[0].decode("ascii")


def initial(d, sites):
    keys = defaultdict(list)
    unresolved = set()
    for pc in sites:
        # Reproduce the earlier 40-instruction window, including undecodable words.
        block = {p: (op, s) for p in range(pc - 160, pc, 4)
                 for _, _, op, s in MD.disasm_lite(d[p:p + 4], p)}
        candidates = set()
        if pc != 0x281C5C:  # RTP loop over suffixes
            for x in literal(block, pc, "x0"):
                if TEXT_SIZE <= x < len(d):
                    raw = d[x:x + 145].split(b"\0", 1)[0]
                    if re.fullmatch(rb"[A-Za-z_0-9.-]{1,144}", raw):
                        candidates.add(raw.decode())
        if not candidates:
            unresolved.add(pc)
        for name in candidates:
            keys[name].append(pc)
    assert (len(sites), len(keys), len(unresolved)) == (304, 244, 33)
    return keys, unresolved


def local_helpers(d, unknown):
    verify(d, {
        0x382D5C: "adrp x0, #0x812000", 0x382D60: "add x0, x0, #0x1ce", 0x382D64: "ret",
        0x383064: "adrp x0, #0x812000", 0x383068: "add x0, x0, #0x1e0", 0x38306C: "ret",
    })
    assert string(d, 0x8121CE) == "cb_dcp_use_syslog"
    assert string(d, 0x8121E0) == "cb_dcp_log_level"
    hits = Counter()
    for pc in list(unknown):
        rows = list(code(d, pc - 12, pc).values())
        if rows[0] not in (("bl", "#0x382d5c"), ("bl", "#0x383064")):
            continue
        assert rows[1][0] == "add" and rows[1][1].startswith("x1, ")
        assert rows[2] == ("mov", "w2, #4")
        hits[rows[0][1]] += 1
        unknown.remove(pc)
    assert hits == {"#0x382d5c": 12, "#0x383064": 11}
    verify(d, {
        0x1AD08: "adrp x2, #0x809000", 0x1AD0C: "add x2, x2, #0x5ce", 0x1AD10: "add x0, sp, #0x48",
        0x1AD1C: "bl #0x2bbc4", 0x1AD20: "add x0, sp, #0x48", 0x56000: "ldr w21, [x8, #8]",
        0x56008: "adrp x2, #0x80b000", 0x5600C: "add x2, x2, #0x153", 0x56010: "sub x0, x29, #0x68",
        0x56018: "bl #0x2bbc4", 0x5601C: "sub x0, x29, #0x68", 0x56034: "adrp x2, #0x80b000",
        0x56038: "add x2, x2, #0x166", 0x5603C: "sub x0, x29, #0x68", 0x56044: "bl #0x2bbc4",
        0x56048: "sub x0, x29, #0x68", 0x11465C: "adrp x2, #0x81a000",
        0x114660: "add x2, x2, #0xcd1", 0x114664: "add x0, sp, #0x18", 0x114678: "bl #0x2bbc4",
        0x1146DC: "cbz x0, #0x114a14", 0x114748: "cbz x0, #0x114a14", 0x114A20: "add x0, sp, #0x18",
        0x11477C: "adrp x2, #0x81a000", 0x114780: "add x2, x2, #0xce8",
        0x114784: "add x0, sp, #0x18", 0x114794: "bl #0x2bbc4", 0x1147F0: "cbz x0, #0x114a40",
        0x11485C: "cbz x0, #0x114a40", 0x114A4C: "add x0, sp, #0x18", 0x11488C: "adrp x2, #0x81a000",
        0x114890: "add x2, x2, #0xcfd", 0x114894: "add x0, sp, #0x18", 0x1148A4: "bl #0x2bbc4",
        0x114900: "cbz x0, #0x114a6c", 0x11496C: "cbz x0, #0x114a6c", 0x114A78: "add x0, sp, #0x18",
    })
    formats = {
        0x1AD30: (0x8095CE, "%s-afk-log"), 0x56028: (0x80B153, "appledptx-margin%u"),
        0x56054: (0x80B166, "appledptx-de%u"), 0x114A2C: (0x81ACD1, "av_%s_log_command_mask"),
        0x114A58: (0x81ACE8, "av_%s_log_event_mask"), 0x114A84: (0x81ACFD, "av_%s_log_size"),
    }
    for pc, (addr, fmt) in formats.items():
        assert string(d, addr) == fmt
        unknown.remove(pc)
    return hits


def transmitter(d, sites):
    verify(d, {
        0x8ACC0: "ldrb w8, [x1]", 0x8ACC4: "ldr x9, [x0, #0x1c0]", 0x8ACC8: "adrp x10, #0x80f000",
        0x8ACCC: "add x10, x10, #0x697", 0x8ACD0: "adrp x11, #0x80f000",
        0x8ACD4: "add x11, x11, #0x691", 0x8ACD8: "cmp w8, #0x2d", 0x8ACDC: "csel x2, x11, x10, eq",
        0x8ACE0: "stp x9, x1, [sp]", 0x8ACE4: "add x0, sp, #0x48", 0x8ACEC: "bl #0x2bbc4",
        0x8ACF4: "b.lo #0x8ad8c", 0x8AD8C: "add x0, sp, #0x48", 0x8AD98: "bl #0x19fc0",
        0x4D638: "adrp x1, #0x39c000", 0x4D63C: "add x1, x1, #0x873", 0x4D640: "bl #0x3861cc",
        0x4D968: "adrp x1, #0x39c000", 0x4D96C: "add x1, x1, #0x88d", 0x4D970: "bl #0x3861cc",
        0x4D9AC: "adrp x1, #0x80a000", 0x4D9B0: "add x1, x1, #0x89e", 0x4D9B4: "bl #0x3861cc",
        0x5325C: "adrp x1, #0x80a000", 0x53260: "add x1, x1, #0xc02", 0x53264: "bl #0x3861cc",
        0x53284: "b #0x8ac94", 0x3861CC: "mov x2, x20", 0x3861D0: "mov w3, #4", 0x3861D4: "ret",
        0x8A7F0: "adrp x22, #0x80f000", 0x8A7F4: "add x22, x22, #0x7f2", 0x8A7FC: "bl #0x384320",
        0x8A804: "bl #0x8ac94", 0x8A80C: "bl #0x384320", 0x8A814: "bl #0x8ac94",
        0x384320: "mov x0, x20", 0x384324: "mov x1, x22", 0x384328: "ret",
    })
    assert [string(d, p) for p in (0x80F691, 0x80F697)] == ["-%s%s", "%s-%s"]
    preserved = {
        0x4D644: 0x39C873, 0x4D974: 0x39C88D, 0x4D9B8: 0x80A89E,
        0x53284: 0x80AC02, 0x8A804: 0x80F7F2, 0x8A814: 0x80F7F2,
    }
    names = []
    for pc in sites:
        loc = literal(code(d, pc - 160, pc), pc, "x1")
        assert (not loc) == (pc in preserved)
        address, = loc or {preserved[pc]}
        names.append(string(d, address))
    assert len(names) == 36 and len(set(names)) == 35
    assert not any(re.search("backlight|blm|adcl|bcal|pza|zone", n, re.I) for n in names)
    return len(set(names))


def wrappers(d, branches):
    refs = code_refs(d, (ARG_PARSER, 0x8AC94, 0x224B20, 0x2ABF10))
    assert refs[ARG_PARSER] == [(0x188250, 0x188254)]
    assert not refs[0x8AC94] and not refs[0x2ABF10]
    assert not branches[0x224B20]
    assert refs[0x224B20] == [(0x2BE39C, 0x2BE3E4), (0x2BE3E0, 0x2BE3E4)]
    verify(d, {
        0x188250: "adrp x16, #0x19000", 0x188254: "add x16, x16, #0xfc0",
        0x18825C: "adrp x8, #0xb33000", 0x188260: "str x16, [x8, #0xac0]",
        0x1880A4: "adrp x8, #0xb33000", 0x1880A8: "ldr x8, [x8, #0xac0]",
        0x1880AC: "cbz x8, #0x1881bc", 0x1880B8: "adrp x0, #0x809000",
        0x1880BC: "add x0, x0, #0xf45", 0x1880C8: "bl #0x19fc0", 0x2BE39C: "adrp x16, #0x224000",
        0x2BE3A0: "add x16, x16, #0xb78", 0x2BE3E0: "adrp x16, #0x224000",
        0x2BE3E4: "add x16, x16, #0xb20", 0x2BE3EC: "mov x1, x16", 0x2BE3F4: "bl #0x224960",
        0x224980: "mov x20, x1", 0x224988: "adrp x1, #0x834000", 0x22498C: "add x1, x1, #0x28c",
        0x2249B0: "blraaz x20", 0x2249C4: "adrp x1, #0x834000", 0x2249CC: "add x1, x1, #0x29c",
        0x2249D8: "blraaz x20", 0x2249F4: "adrp x1, #0x834000", 0x2249FC: "add x1, x1, #0x2ae",
        0x224A08: "blraaz x20", 0x224A2C: "adrp x24, #0x872000", 0x224A34: "add x24, x24, #0xfb0",
        0x224A38: "mov w25, #4", 0x224A3C: "ldr x1, [x24, x22, lsl #3]", 0x224A4C: "blraaz x20",
        0x224A70: "b.ne #0x224a3c", 0x224A7C: "adrp x23, #0x872000",
        0x224A80: "add x23, x23, #0xfd0", 0x224A88: "ldr x1, [x23, x22, lsl #3]",
        0x224A98: "blraaz x20", 0x224AA4: "cmp x22, #4", 0x224B3C: "mov x21, x1",
        0x224B40: "bl #0x33b420", 0x224B44: "cbz w0, #0x224b68", 0x224B4C: "mov x0, x21",
        0x224B64: "b #0x19fc0", 0x281C48: "bl #0x33b420", 0x281C4C: "cbz w0, #0x281cbc",
        0x281C50: "mov x0, x23", 0x281C5C: "bl #0x19fc0", 0x2ABF2C: "mov x21, x0",
        0x2ABF30: "bl #0x33b420", 0x2ABF34: "cbz w0, #0x2abf48", 0x2ABF38: "mov x0, x21",
        0x2ABF44: "bl #0x19fc0",
    })
    assert string(d, 0x809F45) == "rtkpmgr-loglvl"
    constants = [string(d, p) for p in (0x83428C, 0x83429C, 0x8342AE)]
    indexed = [string(d, word(d, p)) for p in range(0x872FB0, 0x872FF0, 8)]
    assert constants == [f"iomfb_piotr_{x}" for x in ("ctl", "f_all", "m_all")]
    assert indexed == [f"iomfb_piotr_{x}{i}" for x in "fm" for i in range(4)]
    inputs = {}
    for pc in branches[0x2ABF10]:
        address, = literal(code(d, pc - 160, pc), pc, "x0")
        inputs[pc] = string(d, address)
    assert inputs == {
        0x1ED948: "iomfb_keep_swaps_on_disconnect",
        0x310FB8: "iomfb_async_hw_panic_on_5_mismatch",
        0x310FE4: "iomfb_async_hw_force_panic_config_mismatch",
        0x314DF8: "subFramePerPiodma", 0x314E8C: "disableFollowerMode",
        0x32655C: "iomfb_gcp_handler_enable",
    }
    rows = name_rows(d)
    assert len({x["boot_name_suffix"] for x in rows}) == 324
    assert rows[301]["property"] == "ADCLLoadAll"
    verify(d, {
        0x2FF92C: "cmp w0, #4", 0x2FF930: "b.ne #0x2ff93c", 0x2FF934: "mov w0, #1",
        0x2FF938: "b #0x2ff970", 0x2FF968: "mov w1, #0x12d", 0x2FF96C: "bl #0x1ac064",
        0x2FF970: "ldr x8, [x19, #0x158]", 0x2FF974: "mov w9, #0x1c7b", 0x2FF97C: "add x9, x8, x9",
        0x2FF984: "strb w0, [x9]", 0x2FF98C: "bl #0x1c4484", 0x2FCB28: "mov w1, #0x12d",
        0x2FCB2C: "bl #0x1ac064", 0x2FCB30: "ldr x8, [x19, #0x158]", 0x2FCB34: "mov w9, #0x1c7b",
        0x2FCB3C: "add x9, x8, x9", 0x2FCB44: "strb w0, [x9]", 0x2FCB4C: "bl #0x1c4484",
    })
    return len(constants + indexed), len(inputs), len(rows)


def main():
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    d = raw[4096:]
    branches, _ = calls(d, DCP_PARTS, (ARG_PARSER, 0x8AC94, 0x224B20, 0x2ABF10))
    keys, unknown = initial(d, branches[ARG_PARSER])
    hits = local_helpers(d, unknown)
    assert unknown == {0x8AD98, 0x224B64, 0x281C5C, 0x2ABF44}
    dp = transmitter(d, branches[0x8AC94])
    fixed, forwarded, rtp = wrappers(d, branches)
    print(json.dumps({
        "J604_26D5036l_direct_sites": len(branches[ARG_PARSER]),
        "local_candidate_names": len(keys),
        "remaining_sites": {"logging_helpers": sum(hits.values()), "formatted": 6,
                            "wrappers_and_loop": [hex(p) for p in sorted(unknown)]},
        "DP_distinct_suffixes": dp, "PIO_names": fixed, "other_forwarded_names": forwarded,
        "RTP_named_rows": rtp, "RTP_idle_detector_rows": 12,
        "indirect_coverage": "bounded PC-relative references only",
    }, indent=2))


if __name__ == "__main__":
    main()
