"""J604 display-only trace of AbortBlock, BLM parameter 57 and six M3 job types.
No changes to a real device. --read adds fixed-size getters on the primary display.
"""

import argparse
import ctypes as c
import json
import struct

import bcal_isolation as bi
from lac_read import Reader
from pza_inputs import at, im, md, segs, where
from pza_mapper import (
    CTRL,
    MAPPER,
    PORT,
    RAM,
    REPORT,
    STACK,
    check,
    get,
    image,
    prepare_mapper,
    put,
    reg,
    validate,
)


def abort(d):
    # Identify the host message and DCP method without invoking the interface.
    def op(pc):
        return next(md.disasm_lite(d[pc : pc + 4], pc))[2:]

    start = where(0x9B37A38)
    tag = [s for _, _, _, s in md.disasm_lite(im[start : start + 8], 0x9B37A38)]
    check(tag == ["w1, #0x3231", "w1, #0x4131, lsl #16"], "host A121")
    check(
        0x1A00BC + struct.unpack_from("<i", d, 0x1A0FA0 + 4)[0] == 0x1A0774
        and op(0x1A0774) == ("adrp", "x16, #0x277000")
        and op(0x1A0778) == ("add", "x16, x16, #0xfcc")
        and op(0x278084) == ("bl", "#0x1dcf5c")
        and op(0x1DCF6C) == ("mov", "w2, #2")
        and op(0x1DC928) == ("ldr", "x8, [x16, #0xa8]!"),
        "abort dispatch",
    )
    check(
        struct.unpack_from("<I", d, 0x87B6E0 + 0xA8)[0] == 0x2D75E8
        and op(0x2D75E8) == ("ldr", "x8, [x0, #0x58]")
        and op(0x2D7B18) == ("ldr", "x2, [x0, #0x58]"),
        "BCAL predicate",
    )
    absent = []
    for a, b in [(0x2C58C0, 0x2C5A54), (0x2CFA90, 0x2D0498)]:
        cleared = False
        for p, _, name, args in md.disasm_lite(d[a:b], a):
            if name == "stp" and args in {
                "xzr, xzr, [x21, #0x50]",
                "x16, xzr, [x21, #0x50]",
                "xzr, x19, [x21, #0x58]",
            }:
                cleared = True
            if name == "bl" and args == "#0x2119ac":
                check(op(0x211A48) == ("stp", "x22, xzr, [x21, #0x50]"), "helper slot")
                cleared = True
            if name == "bl" and args == "#0x1dc618":
                check(cleared, "recheck registration")
                absent.append(hex(p))
                cleared = False
    check(len(absent) == 17 and "0x2cfb28" in absent, "registration count")
    base = min(v for v, *_ in segs)
    allow = []
    for i in range(5):
        p = 0x862E680 + 16 * i
        n = at(p + 8, "I")[0]
        check(0 < n < 100, "profile length")
        allow.append(57 in at(base + at(p, "I")[0], f"{n}I"))
    return dict(
        tag="A121",
        blm_registrations_with_null_abort=absent,
        release_set_profiles_for_57=sum(allow),
    )


def defaults(read):
    m = bi.machine(extra_code=((0x2D0000, 8192), (0x3FE000, 8192)))
    put(m, bi.OBJ + 0x2485C, "II", 36, 56)
    bi.run(m, 0x2D0724, 0x2D085C, x19=bi.OBJ, x21=bi.OBJ + 0x2485C, sp=bi.STACK)
    bi.run(m, 0x2D152C, 0x2D15C4, x0=bi.OBJ, x1=bi.DATA, sp=bi.STACK)
    sample = m.mem_read(bi.DATA, 2216)
    info = dict(default_scalars=list(struct.unpack_from("<IIB3xI", sample)))
    if read:
        reader = Reader()
        buf = c.create_string_buffer(2216)
        rc = reader._get(reader._fb, 57, buf, len(buf), None, 0)
        info["read_status"] = hex(rc)
        if not rc:
            # Only bytes actually filled by the firmware getter. No identifiers.
            keys = [*range(9), *range(12, 2214)]
            info.update(
                compared=len(keys),
                differences=sum(buf.raw[i] != sample[i] for i in keys),
            )
    m.mem_map(bi.OUTPUT + 0x7A4000, 0x5000, 3)
    put(m, bi.OBJ + 0x68, "Q", bi.META)
    put(m, bi.META + 0x28, "I", 0x7A4000)
    put(m, bi.STREAM, "Q", bi.OUTPUT)

    def shared():
        bi.run(m, 0x2CC688, 0x2CC784, x19=bi.STREAM, x20=bi.OBJ, sp=bi.STACK)
        return bytes(m.mem_read(bi.OUTPUT + 0x7A504C, 12))

    original = shared()
    put(m, bi.OBJ + 0x700, "I", 0)
    zero = shared()
    check(
        struct.unpack("<III", original) == (2097151, 28, 1311)
        and zero == original[:8] + bytes(4),
        "shared field",
    )
    return info, original, zero


def jobs(d, defaults):
    params = json.loads(REPORT.read_text())["variants"]["604"]
    pos = d.index(image(d))
    header = d.index(struct.pack("<III", pos - 4096, 0x400000, 0x3D4))
    # The simulator uses compact code labels. Preserve the actual gaps of constant data.
    src, kind, length = struct.unpack_from("<III", d, header + 80)
    check((kind, length) == (0x400000, 0x3C), "constant table")
    result = {}
    for k, start, call in [
        ("PL", 0x101B1A, 0x101C7A),
        ("RXTC", 0x101B1A, 0x101D4A),
        ("mapper", 0x101B1A, 0x10219A),
        ("LTS", 0x10375C, 0x1037B8),
        ("LAS", 0x103EE0, 0x103F3C),
        ("AH", 0x1046E8, 0x104744),
    ]:
        arr = []
        for values in defaults:
            m, run, events, _ = prepare_mapper(d, params, 1)
            m.mem_write(0x108514, d[4096 + src : 4096 + src + length])
            m.mem_write(RAM + 0x104C, values)
            put(m, MAPPER, "BB", 1, int(k == "PL"))
            put(m, MAPPER + 0x204, "B", int(k == "RXTC"))
            put(m, RAM + 0x689C, "B", 0)
            run(
                start,
                0x100B36,
                r0=MAPPER,
                r1=1,
                r8=RAM + 0x8000,
                r10=RAM + 0x8000,
                sp=STACK,
            )
            check(m.reg_read(reg.UC_ARM_REG_LR) - 5 == call, "caller")
            events.clear()
            run(0x100B36, 0x100E3E)
            word = get(m, CTRL, "I")[0]
            slots = get(m, RAM + 0x6888, "5I")
            check(
                sum(map(bool, slots)) == 1
                and word & 60 == 60
                and get(m, PORT + 0x68, "I") == (1,),
                "job",
            )
            cb = next(i for i, x in enumerate(slots) if x)
            addr = sorted({p for op, p, n in events if op == bi.uc.UC_MEM_WRITE})
            arr.append((word, cb, [(p, get(m, p, "I")[0]) for p in addr]))
        (word, cb, first), (w2, cb2, second) = arr
        check(
            word == w2
            and cb == cb2
            and [p for p, _ in first] == [p for p, _ in second],
            "layout",
        )
        diff = [
            (hex(p - 0x40000000), hex(x), hex(y))
            for (p, x), (_, y) in zip(first, second)
            if x != y
        ]
        result[k] = dict(
            caller=hex(call),
            selected_bits=[b for b in (7, 10, 16, 21) if word & (1 << b)],
            callback_slot=hex(0x6888 + cb * 4),
            when_scalar_1311_zeroed=diff,
        )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--read", action="store_true")
    args = p.parse_args()
    d = validate()
    info, original, zero = defaults(args.read)
    print(
        json.dumps(
            dict(manager=abort(d[4096:]), block57=info, jobs=jobs(d, (original, zero))),
            indent=2,
        )
    )
