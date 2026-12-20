"""J604. Trace LED accelerator tables and copy destinations in isolated memory.

No calibration calls, factory records or hardware mappings. On the host, use
the specified device's installed DCP, a staged recovery image and IORegistry.
The synthetic mode and block cases below are not live configuration recipes.
"""

import json
import struct

from bcal_isolation import (
    DATA,
    META,
    OBJ,
    OUTPUT,
    STACK,
    STREAM,
    X,
    arm,
    check,
    get,
    machine,
    put,
    run,
)
from pza_access import decode
from pza_controls import live
from pza_inputs import at, md, validate
from pza_m3 import CODE, RAM, reg, uc
from pza_tunables import destinations

END = 0x5F00
GAIN = 0x479B00
WORDS = 2800
SOURCE = 0x793C40
BOUNDS = ((0x9B3000, 0x7000), (0x9D7000, 0x5000), (0xB33000, 4096))


def prepare(d):
    m = machine(extra_code=((0x2E6000, 0x6000), (0x2C5000, 0x1000), (0x1A3000, 0x1000)))
    for a, n in BOUNDS:
        m.mem_map(a, n, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        m.mem_write(a, d[a : a + n])
    m.mem_map(OUTPUT + 0x82000, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    return m


def hooks(m, mode, calls):
    # Stand-ins for the mode and target queries, the cached scalar getter,
    # the logger and the final stream writer. Do not emulate a system service.
    def resume(c, p, n, ctx):
        to, rv = ctx
        if rv is not None:
            c.reg_write(X, rv)
        c.reg_write(arm.UC_ARM64_REG_PC, to)

    for a, b, v in [
        (0x2EB4D0, 0x2EB4F4, mode),
        (0x2EA8E8, 0x2EA8EC, None),
        (0x2EA90C, 0x2EA910, None),
        (0x2EA928, 0x2EA92C, 1000 << 16),
        (0x2EA934, 0x2EA95C, mode),
        (0x2EA9E0, 0x2EAA08, mode),
        (0x2EAB1C, 0x2EAB20, None),
        (0x2EAB78, 0x2EABA0, mode),
        (0x2EABC8, 0x2EABF0, mode),
        (0x2E73A4, 0x2E73CC, 5),
        (0x2E778C, 0x2E77B4, 5),
        (0x2E8328, 0x2E8350, 5),
    ]:
        m.hook_add(uc.UC_HOOK_CODE, resume, (b, v), begin=a, end=a)

    def sink(c, p, n, ctx):
        size = c.reg_read(X + 3)
        check(size == 1, "not scalar")
        calls.append((hex(c.reg_read(X + 1)), get(c, c.reg_read(X + 2), "I")[0]))
        c.reg_write(arm.UC_ARM64_REG_PC, c.reg_read(arm.UC_ARM64_REG_LR))

    m.hook_add(uc.UC_HOOK_CODE, sink, begin=0x1A3A7C, end=0x1A3A7C)


def block22(d, mode, seq):
    m = prepare(d)
    writes = []
    hooks(m, mode, writes)
    put(m, META + 8, "I", 1)
    put(m, OBJ + 0xA4, "Ifff", 200 << 16, 2, 0.2, 1.5)
    put(m, STREAM, "Q", OUTPUT)
    m.mem_write(DATA, seq)
    run(m, 0x2EB488, END, x0=OBJ, x1=META, x4=DATA, x5=11200, sp=STACK, lr=END)
    check(m.reg_read(X) == 0 and m.mem_read(OBJ + 0xF8, 11200) == seq, "copy")
    check(get(m, OBJ + 0x20, "I") == (2,), "bit 1 set")
    reads = []

    def rd(c, op, p, n, v, ctx):
        reads.append((p, n))

    m.hook_add(uc.UC_HOOK_MEM_READ, rd, begin=OBJ + 0xF8, end=OBJ + 0xF8 + 11200 - 1)
    run(m, 0x2EA878, END, x0=OBJ, x1=STREAM, x2=0, sp=STACK, lr=END)
    return get(m, OBJ + 0x20, "I")[0], len(reads), writes


def block24(d, i, flag):
    m = prepare(d)
    writes = []
    hooks(m, 0, [])
    size = {1: 0x27A4, 2: 0x3014, 3: 0x444}[i]
    put(m, META + 8, "II", i, 1)
    put(m, 0xB335A8, "I", flag)
    m.mem_write(DATA, bytes([0x55]) * size)

    def wr(c, op, p, n, v, ctx):
        if not STACK - 0x1000 < p < STACK:
            check(
                any(a <= p and p + n <= a + size for a, size in BOUNDS)
                or OBJ <= p < OBJ + 0x4000,
                "unexpected write",
            )
            writes.append((p, n))

    m.hook_add(uc.UC_HOOK_MEM_WRITE, wr)
    run(m, 0x2E7350, END, x0=OBJ, x1=META, x4=DATA, x5=size, sp=STACK, lr=END)
    check(m.reg_read(X) == 0, "tunables input")
    return m, writes


def calc(d, a, override=None):
    # Static integer interpreter for the two target-specific writers only.
    # x0 and x19 represent the output object. For each virtual write, retain
    # the call site, computed stream offset and value, not a device pointer.
    code = {p: (o, r) for p, n, o, r in md.disasm_lite(d[a : a + 0x4000], a)}
    v = {}

    def rd(k):
        if k in ("xzr", "wzr"):
            return 0
        if k.startswith("#"):
            return int(k[1:], 0)
        if k == "sp":
            return 0
        if k[1:] not in v:
            raise ValueError((hex(pc), o, r, k))
        return v[k[1:]]

    def rs(ls):
        x = rd(ls[0])
        return x << (int(ls[1][5:], 0) if len(ls) > 1 else 0)

    pc = a
    writes = []
    last = None
    for _ in range(2_000_000):
        o, r = code[pc]
        check(
            o
            in (
                "add",
                "adds",
                "adrp",
                "autda",
                "autibsp",
                "b.ne",
                "bl",
                "blraa",
                "braa",
                "ldp",
                "ldr",
                "mov",
                "movk",
                "orr",
                "pacibsp",
                "retab",
                "stp",
                "sub",
                "subs",
            ),
            "writer opcode",
        )
        f = r.split(", ")
        reg = f[0]
        new = None
        if o in ("blraa", "braa"):
            check(r in ("x8, x16", "x3, x16"), "writer call")
            writes.append((pc, rd("w1") & 0xFFFFFFFF, rd("w2") & 0xFFFFFFFF))
            if o == "braa":
                return writes
            for j in range(19):
                v.pop(str(j), None)
        elif o == "bl":
            writes.extend(calc(d, rd(f[0]), override))
            for j in range(19):
                v.pop(str(j), None)
        elif o in ("ret", "retab"):
            return writes
        elif o == "b.ne":
            check(last is not None, "nzcv")
            if last:
                pc = rd(f[0])
                continue
        elif reg not in ("x0", "x19", "x29", "x17", "x16") and o in (
            "mov",
            "movk",
            "adrp",
            "add",
            "adds",
            "subs",
            "sub",
            "orr",
            "ldr",
        ):
            if o in ("mov", "adrp") and f[1] not in {"x0", "x19", "x16", "x17"}:
                new = rd(f[1])
            if o == "movk" and reg[1:] in v:
                shift = int(f[2].split("#")[-1])
                new = (rd(reg) & ~(65535 << shift)) | (rd(f[1]) << shift)
            if o in ("add", "sub", "adds", "subs", "orr"):
                x, y = rd(f[1]), rs(f[2:])
                new = (
                    (x | y) if o == "orr" else (x - y if o.startswith("sub") else x + y)
                )
            if o == "ldr" and reg.startswith("w"):
                q = r.split("[")[-1].strip("]").split(", ")
                ptr = rd(q[0]) + (rs(q[1:]) if len(q) > 1 else 0)
                new = (
                    get(override, ptr, "I")[0]
                    if override is not None
                    and any(a <= ptr < a + size for a, size in BOUNDS)
                    else struct.unpack_from("<I", d, ptr)[0]
                )
            if new is not None:
                new &= 0xFFFFFFFF if reg.startswith("w") else 0xFFFFFFFFFFFFFFFF
                v[reg[1:]] = new
                if o in ("adds", "subs"):
                    last = new
            else:
                v.pop(reg[1:], None)
        pc += 4
    raise ValueError(hex(a))


SLOTS = [0x40468000, 0x4046E100, 0x40479300, 0x40479600, 0x40479800, 0x40479A00]


def channels(d, pick, bypass=False):
    m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    m.mem_map(CODE, 0x9000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(CODE, d[0x3E8C6C : 0x3E8C6C + 0x3D4 + 0x7F12])
    m.mem_map(RAM, 0x20000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m.mem_map(0x40440000, 0x40000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    for i, q in enumerate(SLOTS):
        put(m, q + 4, "I", i + 100)
    put(m, RAM + 0xCD4E, "B", 36)
    put(m, RAM + 0xCD59, "B", 56)
    put(m, RAM + 0xB574, "I", 0x4000 | pick | (int(bypass) << 12))
    m.reg_write(reg.UC_ARM_REG_R0, RAM)
    m.reg_write(reg.UC_ARM_REG_SP, RAM + 0x10000)
    m.emu_start(0x101069, 0x10114C, count=500)
    check(m.reg_read(reg.UC_ARM_REG_PC) == 0x10114C, "LED config")
    # The common initializer precedes either the bypass or normal processing path.
    # Supply synthetic upstream IDs. A descriptor can copy an ID or select a buffer.
    m.reg_write(reg.UC_ARM_REG_R6, 0)
    m.reg_write(reg.UC_ARM_REG_R5, 1)
    m.emu_start(0x1011F9, 0x101352, count=3000)
    check(m.reg_read(reg.UC_ARM_REG_PC) == 0x101352, "initial descriptor")
    if bypass:
        return [get(m, q + 0x10, "I")[0] for q in SLOTS]
    m.reg_write(reg.UC_ARM_REG_R5, RAM + 0xCD4E)
    m.reg_write(reg.UC_ARM_REG_R8, RAM + 0xCD59)
    m.emu_start(0x100D5D, 0x100F8E, count=3000)
    check(m.reg_read(reg.UC_ARM_REG_PC) == 0x100F8E, "channels")
    return get(m, RAM + 0xBB30, "I")[0], [
        get(m, x + 0xC, "II")[0:2] + get(m, x + 0x2C, "II") for x in SLOTS
    ]


def copy_control(d, bypass):
    m = prepare(d)
    m.mem_map(OUTPUT + 0x479000, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    put(m, STREAM, "Q", OUTPUT)
    put(m, OBJ + 0x48, "B", bypass)
    put(m, OUTPUT + 0x479900, "I", 0xD)
    run(m, 0x2E6940, 0x2E69F0, x19=OBJ, x20=STREAM)
    pair = [get(m, OUTPUT + p, "I")[0] for p in (0x479900, 0x479920)]
    check(pair == ([9, 19] if bypass else [13, 15]), "BLM copy fields")
    return pair


def callers(d):
    roots = (0x33E5A0, 0x35A254)
    variants = ((0x33CC04, 0x33D25C), (0x358848, 0x358EA0))
    profiles = []
    ap = at(0xCCD4940, "2800I")
    check(
        ap == (0x40000,) * 2016 + (0,) * 784
        and struct.unpack_from("<2800I", d, SOURCE) == ap,
        "target gain",
    )
    # AP writer uses a byte offset, 2800 loads and 4-byte increments.
    for a, t in [
        (0x9AFC644, "w8, w1, #0x479, lsl #12"),
        (0x9AFC648, "w20, w8, #0xb00"),
        (0x9AFC654, "w23, #0xaf0"),
        (0x9AFC658, "x24, #0xccd4000"),
        (0x9AFC65C, "x24, x24, #0x940"),
        (0x9AFC684, "w20, w20, #4"),
    ]:
        check(
            next(md.disasm_lite(struct.pack("<I", at(a, "I")[0]), a))[3] == t,
            "target writer",
        )
    # Cross-check copy engines with the independent host tunable writer arguments.
    engines = {
        i: at(src, "I")[0]
        for fn in (0x9AFC184, 0x9AFC22C, 0x9AFC354, 0x9AFC3FC)
        for i, src in destinations(fn)
    }
    check(
        len(engines) == 15 and engines[0x479900] == 13 and engines[0x479920] == 15,
        "copy fields",
    )
    for flag, (root, pcs) in enumerate(zip(roots, variants, strict=True)):
        total = calc(d, root)
        blm = [i for _, i, _ in total if 0x6B4000 <= i < 0x6E1840]
        check(
            len(blm) == 15
            and all(
                i != 0x6B4010 and (i < 0x6B42C4 or 0x6B454C <= i < 0x6B8800)
                for i in blm
            ),
            "BCAL intersection",
        )
        ref = [k for p in pcs for k in calc(d, p)]
        check(
            len(ref) == 9294
            and set(engines.items()).issubset({(x, y) for _, x, y in ref}),
            "copy output",
        )
        for t in (total, ref):
            gain = [(i, v) for _, i, v in t if GAIN <= i < GAIN + 4 * WORDS]
            check(
                gain == [(GAIN + 4 * i, v) for i, v in enumerate(ap)],
                "2D gain sequence",
            )
        response = {}
        for kind in (1, 2, 3):
            m, w = block24(d, kind, flag)
            new = [k for p in pcs for k in calc(d, p, m)]
            check([t[:2] for t in new] == [t[:2] for t in ref], "dispatch changed")
            diff = [
                i for ((_, i, old), (_, _, v)) in zip(ref, new, strict=True) if old != v
            ]
            late = [hex(i) for i in diff if i >= 0x479600]
            check(
                late
                == (
                    ["0x47970c", "0x479714", "0x47990c", "0x479914"]
                    if kind == 3
                    else []
                ),
                "copy change",
            )
            response[kind] = {
                "input_stores": len(w),
                "changed_led_values": len(diff),
                "changed_copy_fields": late,
            }
        profiles.append(
            {
                "root": hex(root),
                "writer_calls": len(total),
                "blm_region_writes": len(blm),
                "led_calls": len(ref),
                "block24": response,
            }
        )
    return {
        "gain_first": hex(GAIN),
        "gain_last": hex(GAIN + 4 * (WORDS - 1)),
        "gain_0x40000_count": ap.count(0x40000),
        "gain_tail_zero_count": ap.count(0),
        "engine_match_count": len(engines),
        "copy_config_and_round_normal_then_bypass": [
            copy_control(d, k) for k in (0, 1)
        ],
        "profiles": profiles,
    }


def paths22(d):
    result = {}
    for mode in (1, 2):
        a = block22(d, mode, struct.pack("<2800I", *range(1, 2801)))
        b = block22(d, mode, bytes(11200))
        check(a == b and a[1] == 0 and len(a[2]) == 7, "PCC shadow copy")
        result[mode] = {
            "pending_after": a[0],
            "copy_reads": a[1],
            "same_scalar_writes": [x for x, _ in a[2]],
        }
    return result


def route(d):
    picks = {}
    for i in range(6):
        effective, rows = channels(d, i)
        check(
            [r[1] for r in rows] == [0x504C34, 100, 0x504D4C, 105, 105, 102],
            "channel connections",
        )
        selected = [j for j, r in enumerate(rows) if r[3] == 0x50A4CC]
        check(selected == [[3, 0, 2, 3, 4, 5][i]], "output selection")
        picks[i] = {"decoded": effective, "channel_with_extra_output": selected[0]}
    src = channels(d, 0, True)
    check(src[3:5] == [0x50790C] * 2, "bypass copy")
    return {
        "normal_channel_selection": picks,
        "normal_ch3_ch4_predecessor": 5,
        "normal_ch5_predecessor": 2,
        "bypass_initial_ch3_ch4_input": hex(src[3]),
    }


def refs(d):
    # Address terms are a locator, not a complete search for indirect loads.
    parts = {"DCP": (0, 0, 0x38C9FC)}
    for tbl in (0x8794D0, 0x879580, 0x879630, 0x879FB8, 0x87A148, 0x87A2C8):
        p, _, n = struct.unpack_from("<III", d, tbl)
        q, _, size = struct.unpack_from("<III", d, tbl + 32)
        check(q == p + n and n in (0x3D4, 0x3E0), "M3 descriptor")
        parts[hex(p)] = (p, n, n + size)
    hits = {}
    for name, (p, start, end) in parts.items():
        terms = decode(
            d[p : p + end],
            "thumb" if p else "arm",
            CODE if p else 0,
            start,
            end,
            region=(GAIN, GAIN + 4 * WORDS),
        )
        hits[name] = [hex(pc) for pc, op, i, arg in terms]
    check(
        hits["DCP"] == ["0x33dcc8", "0x35990c"]
        and not any(v for k, v in hits.items() if k != "DCP"),
        "new gain site",
    )
    return hits


def main():
    d = validate()[4096:]
    state = live(
        [
            "PCC2DLedAccelOut",
            "BypassPCC2DLed",
            "PCC2DEnable",
            "DisablePCC2DBrc",
            "ModeBlm",
        ]
    )
    print(
        json.dumps(
            {
                "reported": state,
                "writers": callers(d),
                "block22_other_modes": paths22(d),
                "led_m3": route(d),
                "gain_address_terms": refs(d),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
