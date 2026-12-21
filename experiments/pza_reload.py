"""J604 PZA stores, power-on reload and failure paths. Static disassembly plus
read-only device-tree queries. Use the DCP image pinned in lac_read.validate.
No firmware execution, display transactions, register reads or writes.
"""

import json
import struct

from factory_bcal import registry
from lac_read import check, validate
from pza_m3 import image
from pza_switch_paths import A64, TH, op, sites, u32


def label(d, pc):
    return d[pc : d.index(b"\0", pc)].decode("ascii").strip()


def imm(ins):
    return int(ins.split("#")[1].split(",")[0], 0)


def tree(key):
    (node,) = registry("-p", "IODeviceTree", "-n", key, "-r", "-d", "1")
    return node


def mapping(d):
    disp, io = tree("disp0"), tree("arm-io")
    offset, size = struct.unpack_from("<QQ", disp["reg"])
    (physical,) = [
        base + offset - start
        for start, base, n in struct.iter_unpack("<QQQ", io["ranges"])
        if start <= offset and offset + size <= start + n
    ]
    default = imm(op(d, 0x283380)) | imm(op(d, 0x283384)) << 32
    check(physical == default and size >= 0x6D4640, "display aperture")
    # A matching default is evidence of the target, not a live selection read.
    pointers = {}
    for v, pc, tag in (
        (0x875BB8, 0x258D68, 0xF71D),
        (0x8758E0, 0x257730, 0xD81),
        (0x875790, 0x2571C8, 0xE704),
        (0x8A2AA8, 0x28E634, 0xB749),
        (0x87B528, 0x2C81D0, 0x714C),
        (0x87F1E0, 0x332D4C, 0xC1AA),
        (0x87B448, 0x2CF178, 0x4E2C),
    ):
        check(u32(d, v) == pc and u32(d, v + 4) & 65535 == tag, "dispatch slot")
        pointers[hex(v)] = [hex(pc), hex(tag)]
    return {
        "compatible": disp["compatible"].rstrip(b"\0").decode("ascii"),
        "first_reg_length": hex(size),
        "matches_default_base": default == physical,
        "static_slots_target_tag": pointers,
        "strings": {
            hex(i): label(d, i) for i in [0x846F36, 0x846F27, 0x846F14, 0x835B01]
        },
        "select_map_stream": sites(
            d,
            [
                0x28332C,
                0x283330,
                0x283380,
                0x283384,
                0x283394,
                0x28339C,
                0x2833A0,
                0x2833B4,
                0x2833B8,
                0x2833BC,
                0x2833E0,
                0x2833E4,
                0x2833E8,
                0x2833F0,
                0x283408,
                0x28341C,
                0x283420,
                0x283424,
                0x283428,
                0x283430,
            ],
        ),
        "descriptor_and_device_va": sites(
            d,
            [
                0x258D8C,
                0x258D90,
                0x258D94,
                0x258D98,
                0x258D9C,
                0x258DA4,
                0x258DB4,
                0x258DB8,
                0x258DD0,
                0x258DD4,
                0x258DD8,
                0x257E3C,
                0x257E44,
                0x257E50,
                0x25774C,
                0x257764,
                0x257768,
                0x25776C,
                0x257770,
                0x257774,
                0x25777C,
                0x257810,
                0x257814,
                0x257818,
                0x25782C,
                0x257830,
                0x257250,
                0x257254,
                0x257260,
                0x25728C,
                0x2572E8,
                0x257328,
                0x25732C,
                0x257368,
                0x2571C8,
            ],
        ),
    }


def pack(d):
    start, end = 0x2C8DA0, 0x2C99E0
    code = list(A64.disasm_lite(d[start:end], start))
    check(len(code) * 4 == end - start, "disassembly gap")
    pairs = {}
    queue = []
    for j, (pc, _, m, a) in enumerate(code):
        if "[x20, #0x10]" in a:
            queue.append(hex(pc))
        if m not in ("bl", "blr", "blraa", "blrab", "blraaz", "blrabz"):
            continue
        check((m, a) == ("blraa", "x8, x16"), "unexpected call")
        prev = code[j - 10 : j]
        (load,) = [
            i for i, x in enumerate(prev) if x[2:] == ("ldr", "x0, [x20, #0x18]")
        ]
        check(
            load >= 1 and prev[load - 1][2] == "str" and "uxtw" in prev[load - 1][3],
            "prior store",
        )
        check(
            any(
                t == "cbz" and s.startswith("x0, ") and imm(s) > pc
                for _, _, t, s in prev[load + 1 :]
            )
            and "#0xf4c9" in prev[-1][3],
            "callback guard",
        )
        pairs[hex(pc)] = hex(prev[load - 1][0])
    check(len(pairs) == 24 and not queue, "packer calls")
    cbase = imm(op(d, 0x2C9894)) | imm(op(d, 0x2C989C)) << 16
    # Fixed geometry and stride from pza-output-filter, no replay here.
    counts = [imm(op(d, i)) for i in (0x2C9690, 0x2C9684)]
    check(counts == [8400, 28000] and cbase == 0x6B8800, "word capacities")
    banks = {}
    base = cbase
    for k, n in zip(("S3-S6", "S1-S2"), counts, strict=True):
        stride = n // 2800
        banks[k] = {
            "start": hex(base),
            "words_per_zone": stride,
            "end_exclusive_2016": hex(base + 2016 * 4 * stride),
            "capacity_words": n,
        }
        base += n * 4
    return {
        "full": sites(
            d,
            [
                0x2FFA5C,
                0x2FFA80,
                0x28E634,
                0x2FFA8C,
                0x2FFAC0,
                0x2FF824,
                0x2FF838,
                0x2FF848,
                0x2FF854,
                0x2FF860,
                0x2FF874,
                0x2C81E8,
                0x2C81F4,
                0x2C81FC,
                0x2C8210,
            ],
        ),
        "power": sites(
            d,
            [
                0x283924,
                0x283940,
                0x2902D8,
                0x2902F4,
                0x332D74,
                0x33324C,
                0x333268,
                0x33326C,
                0x2CF3B8,
                0x2CF1A8,
                0x2CF3BC,
                0x2CF3C4,
                0x2CF468,
                *range(0x2CF46C, 0x2CF49C, 4),
                0x2CF3CC,
                0x2CF3DC,
                0x2CF3FC,
                0x2D8204,
                0x2D826C,
            ],
        ),
        "instructions": len(code),
        "observer_call_to_store": pairs,
        "direct_stream_plus_0x10": queue,
        "banks_using_prior_geometry": banks,
        "zone_loop": sites(
            d,
            [
                0x2C8DC8,
                0x2C8DCC,
                0x2C8DD0,
                0x2C8DE8,
                0x2C8F04,
                0x2C8F0C,
                0x2C8F10,
                0x2C8F14,
                0x2C8F20,
                0x2C9674,
                *range(0x2C9680, 0x2C969C, 4),
                0x2C9768,
                0x2C97E8,
                *range(0x2C9890, 0x2C98DC, 4),
                0x2C9958,
                0x2C99B4,
                0x2C99B8,
                0x2C99D8,
                0x2C99DC,
            ],
        ),
    }


def nearby(d):
    # Recover BCon table pointers and loop counts from ADRP, ADD and MOV.
    bcon = {}
    for hi, lo, count in (
        (0x2CAD18, 0x2CAD20, 0x2CAD34),
        (0x2CAD3C, 0x2CAD48, 0x2CAD60),
        (0x2CAD28, 0x2CAD30, 0x2CAD34),
        (0x2CAD50, 0x2CAD5C, 0x2CAD60),
        (0x2CABF8, 0x2CAC00, 0x2CAC3C),
        (0x2CACCC, 0x2CACD8, 0x2CAD10),
        (0x2CAC30, 0x2CAC38, 0x2CAC3C),
        (0x2CAD00, 0x2CAD0C, 0x2CAD10),
    ):
        start = imm(op(d, hi)) + imm(op(d, lo))
        n = imm(op(d, count))
        commands = {}
        for entry in range(start, start + 16 * n, 16):
            dev, reg, _, data, length = struct.unpack_from("<BxHH8sB", d, entry)
            check(length <= 8 and (dev, reg) not in commands, "BCon descriptor")
            commands[dev, reg] = data[:length]
        (rate,) = commands[2, 0x327]
        check(
            all(commands[3, r] == bytes([rate]) for r in (0x16, 0x2B, 0x12)),
            "shared rate",
        )
        order = b"".join(
            v for (dev, reg), v in commands.items() if dev == 3 and 0xD0 <= reg <= 0x118
        )
        check(
            sorted(order[:rate]) == list(range(rate)) and not any(order[rate:]), "order"
        )
        bcon[hex(start)] = {
            "descriptors": n,
            "bytes": sum(map(len, commands.values())),
            "blink_rate_code": rate,
            "permutation_length": rate,
            "zero_tail_bytes": len(order) - rate,
            "runtime_halfword_fields": [
                hex(r) for dev, r in commands if dev == 3 and r in (0x24, 0x26)
            ],
        }
    return {
        "diagnostics": {
            hex(i): label(d, i)
            for i in [
                0x83EDA4,
                0x843DFF,
                0x83ED53,
                0x83E84A,
                0x83E861,
                0x83E88D,
                0x83E8BC,
                0x83E8E5,
                0x83E902,
                0x83E9D8,
                0x8428FC,
            ]
        },
        "control_word_and_table_flags": sites(
            d,
            [
                0x2C8278,
                0x2C828C,
                0x2C8294,
                0x2C82B4,
                0x2C82B8,
                0x2C82BC,
                0x2C82C0,
                0x2C82C4,
                0x2C82C8,
                0x2C82CC,
                0x2C82DC,
                0x2C8544,
                0x2C854C,
                0x2C8560,
                0x2C6BFC,
                0x2C6C00,
                0x2CA118,
                0x2CA148,
                0x2CA158,
                0x2CA164,
                0x2CA168,
                0x2CA178,
                0x2CA17C,
                0x2CA1E4,
                0x2CA1EC,
                0x2CA21C,
                0x2CA224,
                0x2CA22C,
                0x2CA3CC,
                0x2CA3D8,
            ],
        ),
        "sloper": sites(
            d,
            [
                *range(0x2C9C98, 0x2C9CC4, 4),
                0x1A3ADC,
                0x1A3AE0,
                0x2CA494,
                0x2CA49C,
                0x2CA4C0,
                0x2CA4D4,
                0x2C9D9C,
                0x2C9DA4,
                0x2C9DA8,
                0x2C9DAC,
                0x2C9DB0,
            ],
        ),
        "other_18x18": sites(d, [0x2CF7FC, 0x2CF808, *range(0x2CF814, 0x2CF858, 4)]),
        "bcon_tables": bcon,
        "bcon_selector_and_error": sites(
            d,
            [
                0x2CAB40,
                0x2CA6F0,
                0x2CA6F4,
                0x2CABC0,
                0x2CABC8,
                0x2CB050,
                0x2CB0C4,
                0x2CB0C8,
                0x2CB128,
                0x2CB134,
                0x2CABB4,
                0x2CAC6C,
                0x2CAC74,
                0x2CAC8C,
                0x2CACA4,
                0x2CB038,
                0x2CB0B4,
                0x2CB0C0,
                0x2CB124,
                0x2CB12C,
                0x2CB138,
                0x2CAD64,
                0x2CAD68,
                0x2CAD74,
                0x2CAD8C,
                0x2CAD98,
                0x2CAD9C,
                0x2CADAC,
                0x2CADB8,
                0x2CADC8,
                0x2CADD0,
                0x2CADDC,
                0x2CAE08,
                0x2CAE0C,
                0x2CAE28,
                0x2CAE2C,
                0x2CAE30,
                0x2CAE34,
                0x2CB024,
            ],
        ),
        "double_buffer": sites(
            d,
            [
                0x2CE9C4,
                0x2CE9C8,
                0x2CE9CC,
                0x2CEA08,
                0x2CEA54,
                0x2CEA58,
                0x2CEA94,
                0x2CEAA4,
                0x2CEB00,
                0x2CECE8,
                0x2CECFC,
                0x2CED34,
                0x2CED38,
            ],
        ),
    }


def lec_exits(b, start=0x1D58, spi=0x21AA, next_state=4):
    """Find local exits, treating calls as returning, branches as nondeterministic.

    Both arms of conditionals are traversed. No register values are simulated.
    A return via busy must be distinguished from finishing a LEC request.
    """
    code = {
        p: (n, m.removesuffix(".w"), a)
        for p, n, m, a in TH.disasm_lite(b[start:spi], start)
    }
    # For this family SPI follows LEC, whose final call precedes a MOV
    # of the next state and an epilogue. Check the structure at every build.
    end = spi - 2
    launch = spi - 16
    config = [p for p, (_, m, _) in code.items() if m == "bl"][-3]
    (busy,) = [
        p for p, (_, m, a) in code.items() if m == "b" and a == f"#{hex(spi - 10)}"
    ]
    check(
        code[end][1] == "pop"
        and "pc" in code[end][2]
        and code[launch][1] == "bl"
        and code[launch + 4][1:] == ("movs", f"r0, #{next_state}"),
        "LEC tail",
    )
    check(
        busy < start + 0x30
        and code[start + 0x14][1] == "cbz"
        and imm(code[start + 0x14][2]) == busy + 2,
        "busy return",
    )
    check(
        any(
            m == "ldr" and a.startswith("r0, [")
            for p, (_, m, a) in code.items()
            if busy - 4 <= p < busy
        ),
        "busy state read",
    )
    seen = set()
    pending = [(start, ())]
    exits = set()
    while pending:
        pc, via = pending.pop()
        if (pc, via) in seen:
            continue
        seen.add((pc, via))
        n, m, a = code[pc]
        check(
            m not in (".byte", "bx", "blx", "tbb", "tbh")
            and ("pc" not in a or pc == end),
            "unhandled control flow",
        )
        if pc in (busy, config, launch, launch + 4):
            check(pc not in via, "repeated landmark")
            via = (*via, pc)
        if pc == end:
            exits.add(via)
            continue
        if m in ("b", "beq", "bne", "bls", "bhs", "bhi", "cbz", "cbnz"):
            pending.append((imm(a), via))
            if m == "b":
                continue
        elif m.startswith("b"):
            check(m in ("bl", "bleq", "bfc", "bic", "bfi"), "unhandled branch " + m)
        pending.append((pc + n, via))
    check(exits == {(busy,), (config, launch, launch + 4)}, "LEC exits")
    return [[hex(v) for v in path] for path in sorted(exits)]


def micro(d, b):
    # Offsets in the concatenated image. Code runs after an extra 0x2c byte
    # gap following the vector table. Function pointers have Thumb bit 0 set.
    def ptr(v):
        check(v & 1 and 0x100400 <= v < 0x10805E, "Thumb target")
        return v - 0x10002D

    ins = {p: (m, a) for p, n, m, a in TH.disasm_lite(b[0x3D4:], 0x3D4)}

    def select(*pcs):
        return {hex(p): " ".join(ins[p]).strip() for p in pcs}

    vectors = {i: hex(ptr(u32(b, 4 * i))) for i in (73, 84, 90, 148, 150)}
    wd = [p for p, v in ins.items() if v == ("bl", "#0x18f8")]
    check(wd == [0x3836, 0x3FD8], "WDMA callers")
    cb = {}
    for call, lo, hi in [(wd[0], 0x3806, 0x3822), (wd[1], 0x3F96, 0x3FB8)]:
        cb[hex(call)] = hex(ptr(imm(ins[lo][1]) | imm(ins[hi][1]) << 16))
    # Initialised RAM at +0x66bc. Each row holds an index, required completion
    # value, worker and callback. Use all seven rows, including repeated workers.
    rows = []
    for i in range(7):
        key, expected, work, done = struct.unpack_from(
            "<4I", d, 0x3E8AD6 + 0x1C + 16 * i
        )
        check(i == key, "mapper row")
        rows.append(
            {
                "state": key,
                "wait_for": expected,
                "worker": hex(ptr(work)),
                "callback": hex(ptr(done)),
            }
        )
    gate_writes = [
        p
        for p, (m, a) in ins.items()
        if m == "str.w" and ("#0x1e0]" in a or "#0x1e8]" in a) and "[sp" not in a
    ]
    return {
        "vectors_by_table_index": vectors,
        "names": {
            hex(i): label(d, i)
            for i in (
                0x3E86BC,
                0x3E86C9,
                0x3E8710,
                0x3E8722,
                0x3E874D,
                0x3E8765,
                0x3E87A0,
                0x3E8851,
                0x3E88AE,
            )
        },
        "wdma_direct_call_and_callback": cb,
        "wdma_submit": select(
            0x1906,
            0x190A,
            0x190E,
            0x1910,
            0x1912,
            0x1966,
            0x1954,
            0x197C,
            0x37B8,
            0x3806,
            0x3822,
            0x3830,
            0x3836,
            0x383A,
            0x3840,
            0x384E,
            0x3F3C,
            0x3F96,
            0x3FB8,
            0x3FC4,
            0x3FD8,
            0x3FDC,
            0x3FE2,
            0x3FF0,
        ),
        "wdma_irq": select(
            0x5CC8,
            0x1AAA,
            0x1ABC,
            0x1AC0,
            0x1AC2,
            0x1AC6,
            0x1AC8,
            0x1ACC,
            0x5CE6,
            0x1AE2,
            0x1AF0,
            0x1AF2,
            0x1AF4,
            0x1AF6,
            0x5D4E,
            0x199C,
            0x19A0,
            0x19A6,
            0x19AC,
            0x19B6,
            0x19C0,
            0x1A5E,
            0x1A54,
            0x1A56,
            0x1A58,
            0x1A6C,
            0x1A70,
            0x1A72,
            0x1A76,
        ),
        "wdma_status": select(
            0x3462,
            0x3464,
            0x346E,
            0x3470,
            0x3CA8,
            0x3CAC,
            0x3CB0,
            0x3CB8,
            0x3D7C,
            0x3D7E,
            0x3D88,
            0x3D8A,
            0x4038,
            0x403C,
            0x4040,
            0x404C,
        ),
        "mapper_rows": rows,
        "phase_dispatch": select(
            0x25FE,
            0x2602,
            0x260A,
            0x260E,
            0x2612,
            0x2614,
            0x2616,
            0x2618,
            0x2620,
            0x2626,
            0x2674,
            0x2678,
            0x2684,
            0x2688,
            0x268A,
            0x268C,
            0x268E,
            0x2696,
            0x269C,
            0x26EA,
            0x272E,
            0x274A,
            0x274E,
            0x2752,
            0x2756,
        ),
        "direct_phase_gate_store_candidates": select(*gate_writes),
        "stats_skip": select(
            0x1B26,
            0x1B2A,
            0x1B50,
            0x1C7A,
            0x1C7E,
            0x1C94,
            0x1C9A,
            0x1CC0,
            0x1D4A,
            0x1D4E,
        ),
        "lec_exit_landmarks": lec_exits(b),
        "lec_worker": select(
            0x1D68,
            0x1D6C,
            0x1D6E,
            0x1D76,
            0x1D7A,
            0x1D7E,
            0xF92,
            0xF9A,
            0x1D80,
            0x1D8E,
            0x1DA2,
            0x20BE,
            0x20C6,
            0x2158,
            0x217C,
            0x219A,
            0x219E,
            0x21A8,
        ),
        "lec_to_spi": select(
            0x5ADA,
            0xFAA,
            0xFB2,
            0xFB6,
            0x2E06,
            0x2E0A,
            0x2E2A,
            0x2E46,
            0x2E48,
            0x2E84,
            0x2E86,
            0x2EA8,
            0x21B8,
            0x21CE,
            0x21DC,
            0x22C8,
            0x22CC,
            0x2EB0,
            0x2EF0,
            0x2EF2,
            0x2F2E,
            0x2F30,
        ),
        "spi_interrupt": select(
            0x5B34,
            0xFFC,
            0x100C,
            0x100E,
            0x101A,
            0x101E,
            0x102A,
            0x1048,
            0x1050,
            0x161E,
            0x1620,
            0x1624,
            0x162E,
            0x1636,
            0x1638,
            0x163A,
            0x1642,
            0x164A,
            0x164E,
            0x1650,
            0x1654,
            0x1658,
            0x167E,
            0x1684,
            0x1686,
            0x1688,
            0x168A,
            0x1690,
            0x1692,
            0x2F52,
            0x102E,
            0x103C,
            0x1044,
        ),
        "sloper_cache_and_wait": select(
            0x9B0,
            0x9B8,
            0x9C0,
            0x9F6,
            0x9FE,
            0xA06,
            0xA0C,
            0xA0E,
            0xA12,
            0xA5E,
            0xA62,
            0xF30,
            0xF38,
            0x2886,
            0x288A,
            0x288C,
            0x2890,
            0x2894,
            0x2896,
            0x289A,
            0x28A0,
            0x28A4,
            0x28A6,
            0x28AA,
            0x28AC,
            0x28B0,
            0x28B4,
            0x28B8,
            0x28BC,
            0x28BE,
            0x28C2,
        ),
        "sloper_group_mask": select(
            0x2128,
            0x2130,
            0x2134,
            0x2138,
            0x2140,
            0x2158,
            0x2180,
            0x2184,
            0x2186,
            0x2188,
            0x218E,
            0x2198,
            0x219A,
            0xB36,
            0xB38,
            0xB48,
            0xB4C,
            0xB52,
            0xB82,
            0xBAA,
            0xBAE,
            0xBB2,
            0xBB6,
            0xBB8,
            0xBE0,
            0xBE4,
            0xBE6,
            0xBE8,
            0xBEE,
            0xBF2,
            0xE3A,
        ),
        "other_field_tests": select(
            0xD7E,
            0xD8C,
            0xD8E,
            0xD92,
            0xD94,
            0xD96,
            0xD9E,
            0xDA4,
            0xDAC,
            0xDB2,
            0xDBC,
            0xDC8,
            0xDE8,
            0xDEC,
            0xDF4,
            0xE26,
            0xE2A,
            0xE2C,
            0xE2E,
            0x3158,
            0x315C,
            0x3168,
            0x316C,
            0x3172,
            0x3174,
            0x3178,
            0x317A,
            0x317C,
            0x3180,
            0x3184,
            0x318C,
            0x318E,
            0x3190,
        ),
        "mapper_fault": select(
            0x2FC8,
            0x2FD8,
            0x3020,
            0x302E,
            0x336E,
            0x3378,
            0x337E,
            0x338E,
            0x1B04,
            0x1B12,
            0x2FD0,
            0x2FD2,
            0x2FE8,
            0x303E,
            0x3044,
            0x6CA0,
            0x6CA4,
            0x6CA8,
        ),
    }


if __name__ == "__main__":
    full = validate()
    d = full[4096:]
    result = {
        "target": "Mac16,1 / J604 / 26D5036g",
        "method": "IODeviceTree plus pinned static DCP and BLM M3, no live MMIO",
        "mapping": mapping(d),
        "packer": pack(d),
        "adjacent": nearby(d),
        "blm": micro(d, image(full)),
    }
    print(json.dumps(result, indent=2))
