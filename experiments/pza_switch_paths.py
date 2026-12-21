"""Locate real inputs to J604's current padding branch and post-pack selectors.

Static disassembly of pinned DCP files plus an optional read of display properties.
Does not run firmware, set properties, request zone current or write hardware.
"""

import argparse
import collections
import ctypes as c
import hashlib
import json
import re
import struct
from pathlib import Path

import capstone as cs
from lac_read import Reader, check, validate
from pza_access import decode
from pza_controls import controls, live
from pza_generations import CASES, LOCAL, M3_CASES

TEXT = 0x38C9FC
A64 = cs.Cs(cs.CS_ARCH_ARM64, cs.CS_MODE_ARM)
TH = cs.Cs(cs.CS_ARCH_ARM, cs.CS_MODE_MCLASS | cs.CS_MODE_THUMB)
TH.skipdata = True
OTHER = {
    "20B29-ipad13.dcp": (
        0x1C754E,
        "320886bf09cfc1b49a6fa6af63bbd7b53b1813c90d24b9994fe049da86028d23",
    ),
    "20D64-ipad13.dcp": (
        0x1C982E,
        "ef30adec072817a99169a00b2174dcca80d0af65a30f969d44f45ffde9917ba9",
    ),
}


def u32(b, i):
    return struct.unpack_from("<I", b, i)[0]


def hx(xs):
    return [hex(i) for i in xs]


def op(d, p):
    return " ".join(next(A64.disasm_lite(d[p : p + 4], p))[2:]).strip()


def sites(d, ps):
    return {hex(p): op(d, p) for p in ps}


def direct(d):
    # Direct calls and branches to the packer, its zero-fill block and its interior.
    # Decode even when Capstone would stop on padding or a literal island.
    out = collections.defaultdict(list)
    for i, (w,) in enumerate(struct.iter_unpack("<I", memoryview(d)[:TEXT])):
        pc = i * 4
        if w & 0x7C000000 == 0x14000000:
            x, k = w, 26
        elif w & 0xFF000010 == 0x54000000 or w & 0x7E000000 == 0x34000000:
            x, k = w >> 5, 19
        elif w & 0x7E000000 == 0x36000000:
            x, k = w >> 5, 14
        else:
            continue
        sign = 1 << (k - 1)
        target = pc + 4 * (((x & (2 * sign - 1)) ^ sign) - sign)
        if (
            target == 0x2C8DA0
            or 0x2C9820 <= target <= 0x2C9990
            or 0x2C8DA0 < target < 0x2C99DC
            and not 0x2C8DA0 <= pc < 0x2C99DC
        ):
            out[target].append(pc)
    check(
        out[0x2C8DA0] == [0x2C81F4, 0x2CF474] and out[0x2C991C] == [0x2C9834],
        "branch targets",
    )
    return {hex(t): hx(v) for t, v in sorted(out.items())}


def slot_writes(d):
    # Include overlapping scalar, vector and paired stores. This is an immediate
    # offset search. No claim of alias resolution across indirect calls.
    hits = []
    reads = []
    stream = []
    stack = []
    address_refs = []
    A64.skipdata = True
    for p, _, o, r in A64.disasm_lite(d[:TEXT], 0):
        if o in ("adr", "adrp"):
            target = int(r.split("#")[-1], 0)
            if (o == "adrp" and target in (0x2C8000, 0x2C9000)) or (
                o == "adr" and 0x2C8DA0 <= target < 0x2C99DC
            ):
                address_refs.append(p)
        if o == "strb" and r.endswith(", #0x19e]"):
            hits.append(p)
        if o.startswith("st") and r.endswith(", #0x6380]"):
            stream.append(p)
        if not 0x2C587C <= p < 0x2D8F50:
            continue
        if r.endswith(", #0x19e]") and o.startswith("ld"):
            reads.append(p)
        if not o.startswith(("str", "stur", "stp", "stnp")):
            continue
        m = re.search(r"\[(x\d+|sp)(?:, #(0x[0-9a-f]+|[0-9]+))?\]$", r)
        if not m:
            continue
        off = int(m[2] or "0", 0)
        size = {"b": 1, "h": 2, "w": 4, "s": 4, "x": 8, "d": 8, "q": 16}.get(r[0], 0)
        if o.endswith("h"):
            size = 2
        if o.endswith("b"):
            size = 1
        if o in ("stp", "stnp"):
            size *= 2
        if m[1] == "sp":
            if 0x2C8DA0 <= p < 0x2C99DC and off <= 0x20 < off + size:
                stack.append(p)
        elif off <= 0x19E < off + size:
            hits.append(p)
    check(
        set(hits) == {0x2D7E64} and stack == [0x2C9328], "count or saved object writer"
    )
    check(stream == [0x283430, 0x28E6E4, 0x295F28], "stream stores")
    # Scan aligned low-word code offsets, as in the BLM method table.
    slots = [
        i
        for i in range((TEXT + 7) & ~7, len(d) - 7, 8)
        if 0x2C8DA0 <= u32(d, i) < 0x2C99DC
    ]
    check(u32(d, 0x87B418) == 0x2D8468, "positive control: BLM setup method")
    return {
        "packer_adr_or_page_refs": hx(address_refs),
        "packer_aligned_slots": hx(slots),
        "block47": sites(
            d,
            [
                0x2CFAA0,
                0x2CFAC0,
                0x2CFB10,
                0x2CFB14,
                0x2CFB1C,
                0x2CFB20,
                0x2D7C5C,
                0x2D7C68,
                0x2D7C6C,
            ],
        ),
        "initial_clear": sites(
            d, [0x2D856C, 0x2D8570, 0x2D8574, 0x2D8584, 0x2D8594, 0x2D85A0]
        ),
        "direct_count_stores": sites(d, sorted(set(hits))),
        "blm_count_reads": sites(d, reads),
        "packer_saved_object_stores": sites(d, stack),
        "stream_pointer_stores": sites(d, stream),
    }


def type_slots(d, key):
    # A repeated type tag alone does not identify a method. Check slot number
    # and neighbouring implementation before treating a match as the interface.
    return [
        m.start() - 4
        for m in re.finditer(struct.pack("<H", key), d)
        if m.start() % 8 == 4
        and d[m.start() + 3] & 128
        and u32(d, m.start() - 4) < TEXT
    ]


def observer(d):
    block = d[:TEXT]
    uses = [
        m.start()
        for m in re.finditer(re.escape(d[0x2C98C8:0x2C98CC]), block)
        if not m.start() % 4
    ]
    check(
        uses and all(op(d, p + 4) == "autda x16, x17" for p in uses), "stream type use"
    )
    calls = {
        q
        for p in uses
        if re.fullmatch(r"ldr x[0-9]+, \[x16\]", op(d, p + 8))
        for q in [
            next(
                i
                for i in range(p + 12, p + 80, 4)
                if d[i : i + 4] == d[0x2C98D4:0x2C98D8]
            )
        ]
    }
    check(len(calls) == len(uses), "stream call pattern")
    match = type_slots(d, 0xF4C9)
    check(
        match == [0x85C9C8] and u32(d, match[0]) == 0x13034C, "unexpected method entry"
    )
    other = [
        m.start()
        for m in re.finditer(re.escape(d[0x2C98D4:0x2C98D8]), block)
        if m.start() % 4 == 0 and m.start() not in calls
    ]
    check(
        other == [0x194D38] and u32(d, 0x85C9BC) & 65535 == 0x6324, "object method tags"
    )
    return {
        "different_call": sites(d, [0x194D2C, 0x194D34, 0x194D38, 0x194D3C, 0x194D40]),
        "other_table_slot_zero_tag": hex(u32(d, 0x85C9BC) & 65535),
        "object_type_use_count": len(uses),
        "slot_zero_and_method_tag": len(calls),
        "same_method_tag": hx(match),
        "different_object_constructor": sites(
            d, [0x130368, 0x13036C, 0x130370, 0x130378, 0x130384]
        ),
        "stream_ctor": sites(d, [0x2833E0, 0x2833E4, 0x283428, 0x283430]),
        "write_and_notify": sites(
            d,
            [
                0x2C98B0,
                0x2C98B4,
                0x2C98B8,
                0x2C98C8,
                0x2C98CC,
                0x2C98D0,
                0x2C98D4,
                0x2C98D8,
                0x2C98DC,
                0x2C98E0,
                0x2C9958,
                0x2C9980,
            ],
        ),
    }


def packer(d):
    check(op(d, 0x2C9834) == "cbz w8, #0x2c991c", "wrong padding site")
    return dict(
        branch_targets=direct(d),
        **slot_writes(d),
        source=sites(
            d,
            [
                0x1B74C8,
                0x1B74CC,
                0x1B7594,
                0x1B759C,
                0x1B75A0,
                0x1B75A8,
                0x1B75B0,
                0x2D7CE8,
                0x2D7CEC,
                0x2D7CF0,
                0x2D7CF4,
                0x2D7CF8,
                0x2D7CFC,
                0x2D7E38,
                0x2D7E3C,
                0x2D7E60,
                0x2D7E64,
                0x2D7E78,
                0x2D8100,
                0x2D8104,
                0x2D8114,
                0x2D8120,
            ],
        ),
        entry_and_padding=sites(
            d,
            [
                0x2C81E8,
                0x2C81F4,
                0x2CF468,
                0x2CF474,
                0x2C8DC8,
                0x2C8DE4,
                0x2C92C0,
                0x2C92F4,
                0x2C9328,
                0x2C9438,
                0x2C96AC,
                0x2C96B0,
                0x2C96B8,
                0x2C96BC,
                0x2C96C4,
                0x2C9820,
                0x2C9828,
                0x2C9834,
                0x2C98EC,
                0x2C98F0,
                0x2C98F4,
                0x2C98F8,
                0x2C9914,
                0x2C9918,
                0x2C991C,
                0x2C9938,
                0x2C9958,
                0x2CCD38,
            ],
        ),
        observer=observer(d),
    )


def thumb_terms(b, start):
    # Scan every halfword, covering data islands skipped by a linear decoder.
    # MOVT and both 16- and 32-bit PC-relative literal loads.
    high = []
    literals = []
    for i in range(start, len(b) - 3, 2):
        h, l = struct.unpack_from("<HH", b, i)
        if h & 0xFBF0 == 0xF2C0 and not l & 0x8000:
            k = ((h & 15) << 12) | ((h & 0x400) << 1) | ((l & 0x7000) >> 4) | (l & 255)
            if 0x406B <= k <= 0x406E:
                reg = next(TH.disasm_lite(b[i : i + 4], i))[3].split(",")[0]
                lo = None
                for j in range(i - 2, max(i - 34, start - 2), -2):
                    _, _, o, r = next(TH.disasm_lite(b[j : j + 4], j))
                    if o in ["movw", "mov.w", "movs"] and r.startswith(reg + ", #"):
                        lo = int(r.split("#")[1], 0)
                        break
                high.append((i, (k << 16) | lo if lo is not None else None))
        if h & 0xF800 == 0x4800 or h in [0xF85F, 0xF8DF]:
            j = ((i + 4) & ~3) + (
                (h & 255) * 4
                if h & 0xF800 == 0x4800
                else (l & 4095) * (-1 if h == 0xF85F else 1)
            )
            if 0 <= j <= len(b) - 4 and 0x406B0000 <= (t := u32(b, j)) < 0x406E1840:
                literals.append((i, t))
    return high, literals


def local_controllers(d):
    out = {}
    for desc in (0x8794D0, 0x879580, 0x879630, 0x879FB8, 0x87A148, 0x87A2C8):
        start, _, vec, _, _, _, gap, _, p, _, size = struct.unpack_from("<11I", d, desc)
        check(vec + gap == 0x400 and start + vec == p, "packed M3 layout")
        b = d[start : p + size]
        high, lits = thumb_terms(b, vec)
        check(all(y is not None for _, y in high), "unknown high half")
        hits = list(decode(b, "thumb", 0, vec, len(b), region=(0x6B4000, 0x6E1840)))
        out[hex(start)] = {
            "descriptor": hex(desc),
            "vector_gap": hex(gap),
            "movt_count": len(high),
            "ctrl_high_half_sites": hx(i for i, t in high if t == 0x406B4010),
            "literal_loads": [[hex(i), hex(t)] for i, t in lits],
            "linear_terms": len(hits),
            "ctrl_terms": hx(i for i, o, t, r in hits if t == 0x6B4010),
            "axis_or_zone_terms": hx(
                i for i, o, t, r in hits if t == 0x6B44C8 or t >= 0x6B8800
            ),
        }
        if start == 0x3E05B4:
            vectors = interrupts(b, vec, gap, hits)
            check(
                len({item[0] for rows in vectors.values() for item in rows}) == 63,
                "expected distinct vectors",
            )
            check([102, "0x5eb4", 4] in vectors["0x6b4020"], "paired enable")
            out[hex(start)]["interrupt_writes"] = vectors
            out[hex(start)]["irq_examples"] = {
                hex(q): " ".join(next(TH.disasm_lite(b[q : q + 4], q))[2:])
                for q in (
                    0x5D10,
                    0x5D14,
                    0x5D18,
                    0x5D1A,
                    0x5D1C,
                    0x5EB2,
                    0x5EB4,
                    0x6588,
                    0x6592,
                    0x6598,
                    0x659C,
                    0x659E,
                    0x65A2,
                    0x7F22,
                    0x7F2C,
                    0x7F32,
                )
            }
    return out


def interrupts(b, vec, gap, hits):
    # Canonicalise encoded handler addresses to offsets in the packed file.
    vectors = struct.unpack_from(f"<{vec // 4}I", b)
    starts = {((v & ~1) - 0x100000 - gap): i for i, v in enumerate(vectors) if v & 1}
    check(starts[0x8F8] == 1 and starts[0x5AD0] == 84, "reset and interrupt vector")
    ins = list(TH.disasm_lite(b[vec:], vec))
    pos = {a: i for i, (a, *_) in enumerate(ins)}
    out = {}
    for pc, o, t, r in hits:
        if t not in [0x6B4018, 0x6B4020, 0x6B4028] or not o.startswith("st"):
            continue
        if not 0x5AD0 <= pc < 0x6364:
            continue
        entry = max(i for i in starts if i <= pc)
        window = ins[pos[entry] : pos[pc]]
        if not any(op == "bl" and a == "#0x6a6" for _, _, op, a in window):
            continue
        values = [
            int(a.split("#")[-1], 0)
            for _, _, op, a in window
            if op in ("movs", "mov.w", "movw") and a.startswith(r.split(",")[0] + ", #")
        ]
        if not values or values[-1].bit_count() != 1:
            continue
        out.setdefault(hex(t), []).append(
            [starts[entry], hex(pc), values[-1].bit_length() - 1]
        )
    check(
        [84, "0x5aea", 12] in out["0x6b4018"] and [86, "0x5d14", 14] in out["0x6b4018"],
        "vector pairing",
    )
    return out


def control_bit(ins, j):
    # Identify the bit encoded at each store's local read/modify/write sequence.
    # The second bit-22 path uses an add of a masked, disjoint bit.
    reg = ins[j][3].split(",")[0]
    for k in range(j - 1, j - 6, -1):
        _, _, o, r = ins[k]
        if not r.startswith(reg + ", "):
            continue
        if o == "bfi" and r.endswith(", #1"):
            return int(r.split(", #")[-2], 0)
        if o in ("orr", "bic", "orr.w", "bic.w") and ", #" in r:
            mask = int(r.split("#")[-1], 0)
            check(mask.bit_count() == 1, "not a single bit")
            return mask.bit_length() - 1
        if o == "addpl":
            check(
                any(
                    op == "bic" and arg.endswith("#0x400000")
                    for _, _, op, arg in ins[j - 6 : j]
                )
                and any(
                    op == "and" and arg.endswith("#0x400000")
                    for _, _, op, arg in ins[j - 6 : j]
                ),
                "bit 22 source",
            )
            return 22
    raise ValueError(hex(ins[j][0]))


def comparisons(d, directory):
    sources = json.loads(Path(__file__).with_name("pza_sources.json").read_text())
    out = {}
    for name in [*M3_CASES, *OTHER]:
        if name == LOCAL:
            data = d
        elif directory is None or not (directory / name).is_file():
            continue
        else:
            raw = (directory / name).read_bytes()
            want = OTHER[name][1] if name in OTHER else sources[name]["sha256"]
            check(hashlib.sha256(raw).hexdigest() == want, "image mismatch")
            data = raw[CASES[name][0] :] if name in CASES else raw
        if name in OTHER:
            p, reset, base, off = OTHER[name][0], 0x709, 0x40290000, 16
        else:
            p, reset, _, _, base = M3_CASES[name]
            off = CASES[name][2]
        start = 0x280 if reset < 0x100000 else 0x3D4
        end = data.index(b"BLM atrani needed" if "605x" in name else b"debug.c\0", p)
        b = data[p:end]
        check(
            len(b) < 0x9000
            and struct.unpack_from("<II", b) == (0x10012000, reset)
            and b"BLMPipeline.c\0" in data[end : end + 800],
            "unexpected BLM container",
        )
        ins = list(TH.disasm_lite(b[start:], start))
        pos = {q: i for i, (q, *_) in enumerate(ins)}
        origin = base - 0x40000000
        first = origin + (0x4800 if off == 16 else 0x4880)
        ctrl = {}
        tbl = []
        for pc, o, t, r in decode(
            b, "thumb", 0, start, len(b), region=(origin, first + 2800 * 12)
        ):
            if t == origin + off and o.startswith("st"):
                ctrl[hex(pc)] = control_bit(ins, pos[pc])
            if first <= t < first + 2800 * 12:
                tbl.append([hex(pc), o, hex(t)])
        check(len(ctrl) >= 5, "missing control references")
        out[name] = {
            "vector": hex(p),
            "code_end_offset": hex(len(b)),
            "m3_sha256": hashlib.sha256(b).hexdigest(),
            "ctrl": hex(base + off),
            "store_site_bit": ctrl,
            "current_bank_address_terms": tbl,
        }
        if name in OTHER:
            out[name]["late_path"] = legacy(data, name)
    return out


def legacy(data, name):
    # Both earlier iPad images have a second, late control write.
    off = 0 if name.startswith("20B") else 0x159C

    def at(pc):
        return pc + off

    check(op(data, at(0x117CD4)) == "orr w2, w8, #0x3c", "late enable")
    stores = [
        i
        for i, o, t, r in decode(
            data, "arm", 0, at(0x115000), at(0x11A000), region=(0x290010, 0x290014)
        )
        if o == "str"
    ]
    check(
        stores == [at(i) for i in (0x115F60, 0x117CE0, 0x119C98)],
        "legacy control sites",
    )
    return {
        "control_stores": hx(stores),
        "stride_padding_and_masks": sites(
            data,
            [
                at(i)
                for i in (
                    0x115F54,
                    0x115F58,
                    0x117A50,
                    0x117A7C,
                    0x117BA8,
                    0x117BB0,
                    0x117C28,
                    0x117CD4,
                    0x119C5C,
                    0x119C64,
                    0x119C68,
                    0x119C6C,
                    0x119C70,
                )
            ],
        ),
    }


def props(d):
    names = {}
    for key in [198, 318]:
        start = u32(d, 0x870E78 + (key - 301) * 8)
        names[key] = d[start : d.index(b"\0", start)].decode()
    check(
        names == {198: "BLMVLEDManual", 318: "enablePulseWidthMaximization"},
        "property IDs",
    )
    check(controls(d)[198]["callback"] == "0x2d0d0c", "VLED handler")
    slots = type_slots(d, 0x3405)
    check(
        len(slots) == 3
        and all(u32(d, i) == 0x264F10 and u32(d, i - 8) == 0x264FD4 for i in slots),
        "pulse dispatch",
    )
    check(d[0x3C1FD4:].startswith(b"lMinPulseWidthMaximization\0"), "pulse threshold")
    b = d[0x3E05B4 : 0x3E05B4 + 0x8032]
    reads = [
        p
        for p, _, o, r in TH.disasm_lite(b[0x3D4:], 0x3D4)
        if o.startswith("ldr") and r.endswith(", #0xd74]")
    ]
    check(reads == [0x43BE, 0x5898, 0x58B8], "VLED paths")
    return {
        "ids": names,
        "pulse_method_slots": hx(slots),
        "pulse_methods": sites(
            d,
            [
                0x266E20,
                0x266E24,
                0x266E3C,
                0x266E40,
                0x2690AC,
                0x2690C0,
                0x264F24,
                0x264F28,
                0x264F34,
                0x264F48,
                0x264F5C,
                0x264F60,
                0x264F68,
                0x264F84,
                0x264F88,
                0x264F94,
                0x264FA0,
                0x264FAC,
                0x264FD4,
                0x264FD8,
                0x25FD20,
                0x25FD28,
                0x25FD7C,
                0x25FD80,
                0x25FDB0,
            ],
        ),
        "vled_method": sites(d, [0x2D0D18, 0x2D0D1C, 0x2CBC88, 0x2CBC90, 0x2CBC98]),
        "vled_M3": {
            hex(q): " ".join(next(TH.disasm_lite(b[q : q + 4], q))[2:])
            for q in [
                *reads,
                0x43C6,
                0x43D4,
                0x43D8,
                0x589C,
                0x589E,
                0x58A2,
                0x58BC,
                0x58BE,
                0x58C6,
            ]
        },
    }


def machine():
    # Reader confirms primary display by an existing read-only LAC status query.
    obj = Reader()
    fb = c.CDLL(
        "/System/Library/PrivateFrameworks/IOMobileFramebuffer.framework/IOMobileFramebuffer"
    )
    get = fb.IOMobileFramebufferGetPulseWidthMaximization
    get.argtypes = [c.c_void_p, c.POINTER(c.c_ubyte)]
    get.restype = c.c_uint32
    result = c.c_ubyte(0xFF)
    status = get(obj._fb, c.byref(result))
    return {
        "model": "Mac16,1",
        "build": "26D5036g",
        "registry": live(
            [
                "BLMVLEDManual",
                "enablePulseWidthMaximization",
                "ModeBlm",
                "PCC2DEnable",
                "DisablePCC2DBrc",
                "BypassPCC2DLed",
                "BLMStandbyEnable",
                "BLMPLimitCfg",
                "enableBLMSloper",
                "BLMPowergateEnable",
                "enableLAC",
            ]
        ),
        "pulse_getter_status": hex(status),
        "pulse_getter_value": result.value if status == 0 else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--images", type=Path, help="optional existing decompressed local DCP files"
    )
    parser.add_argument(
        "--read", action="store_true", help="include matched internal display readback"
    )
    args = parser.parse_args()
    d = validate()[4096:]
    reports = comparisons(d, args.images)
    ids = {v["m3_sha256"] for v in reports.values()}
    summary = {
        "containers": len(reports),
        "unique_blm_images": len(ids),
        "unique_image_store_sites": sum(
            {
                v["m3_sha256"]: len(v["store_site_bit"]) for v in reports.values()
            }.values()
        ),
        "store_sites_by_container": sum(
            len(v["store_site_bit"]) for v in reports.values()
        ),
        "bits": sorted(
            {b for v in reports.values() for b in v["store_site_bit"].values()}
        ),
    }
    print(
        json.dumps(
            {
                "j604": packer(d),
                "local_M3": local_controllers(d),
                "properties": props(d),
                "BLM_summary": summary,
                "BLM_images": reports,
                "readout": machine() if args.read else None,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
