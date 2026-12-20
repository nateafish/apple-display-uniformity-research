"""Find candidate stream offsets, then test four store sites on the pinned DCP.

Linear address terms are a search aid, not proof of reachability or completeness.
Use only the named, independently observed sites as structural controls.
"""

import json
import re
import struct
from collections import Counter

import capstone as cs
from bcal_isolation import META, OBJ, STREAM, X, check, get, put, uc
from bcal_postpack import CTRL, LIMIT, PC, SLOTS, banks, configure, fixture, scalar
from pza_controls import live
from pza_display_m3 import scan
from pza_m3 import image, validate
from pza_split import layout


def decode(blob, arch, base, start, end, *, region=None):
    """Forward scan of selected constant address terms. Loops not unrolled."""
    lo, hi = region if region is not None else (0x6B4000, 0x6E1841)
    arg_end = hi if region is not None else 0x6E0000
    arm = arch == "thumb"
    md = (
        cs.Cs(cs.CS_ARCH_ARM, cs.CS_MODE_THUMB | cs.CS_MODE_MCLASS)
        if arm
        else cs.Cs(cs.CS_ARCH_ARM64, cs.CS_MODE_ARM)
    )
    md.skipdata = True
    regs = {}

    def arg(x):
        if x.startswith("#"):
            return int(x[1:], 0)
        return regs.get(x, 0)

    def combine(f):
        a = arg(f[0])
        b = arg(f[1]) if len(f) > 1 else 0
        if len(f) > 2 and f[2].startswith("lsl #"):
            b <<= int(f[2][5:], 0)
        if len(f) > 2 and f[2].startswith("lsr #"):
            b >>= int(f[2][5:], 0)
        # Keep the peripheral origin separately from a dynamic offset.
        return (a + b) & 0xFFFFFFFF

    mask = 0x40000000 if arm else 0
    for p, n, op, r in md.disasm_lite(blob[start:end], base + start):
        if not arm:
            r = re.sub(r"\bw([0-9]+)\b", r"x\1", r)
        op = op.removesuffix(".w")
        f = r.split(", ")
        dst = f[0]
        if not arm and op in ("blraa", "blr", "bl", "braa"):
            for k in range(3):
                val = regs.get("x" + str(k), 0)
                if lo <= val < arg_end:
                    yield p, op, val, "arg" + str(k)
        if op.startswith(("ld", "st")) and "[" in r:
            mem = r.split("[", 1)[1].split("]")[0].split(", ")
            a = combine(mem) - mask
            if lo <= a < hi:
                yield p, op, a, r
            if op.startswith("ld"):
                regs.pop(dst, None)
                if op.startswith(("ldp", "ldrd")):
                    regs.pop(f[1], None)
                if arm and len(mem) > 1 and mem[0] == "pc" and mem[1].startswith("#"):
                    pos = ((p + 4) & ~3) - base + arg(mem[1])
                    if 0 <= pos <= len(blob) - 4:
                        regs[dst] = struct.unpack_from("<I", blob, pos)[0]
            continue
        if op in ("mov", "movs", "movz", "movw", "adr", "adrp"):
            regs[dst] = arg(f[1])
        elif op in ("movt", "movk"):
            sh = 16 if arm else int(f[2].split("#")[1]) if len(f) > 2 else 0
            regs[dst] = (arg(dst) & ~(65535 << sh)) | (arg(f[1]) << sh)
        elif op in ("add", "adds"):
            regs[dst] = combine(f[1:] if len(f) > 2 else f)
        elif op in ("sub", "subs") and len(f) > 2:
            regs[dst] = (arg(f[1]) - arg(f[2])) & 0xFFFFFFFF
        elif op in ("and", "bic", "orr") and len(f) > 2 and f[2].startswith("#"):
            v = arg(f[1])
            c = arg(f[2])
            regs[dst] = v & c if op == "and" else v & ~c if op == "bic" else v | c
        elif op in ("bl", "blraa", "blr", "blx"):
            for i in range(4 if arm else 19):
                regs.pop(("r" if arm else "x") + str(i), None)
            regs.pop("ip", None)
        elif op.startswith(("ret", "paci", "push", "pop")) or (
            op == "bx" and r == "lr"
        ):
            regs.clear()
        elif op not in (
            "cmp",
            "cmn",
            "cbz",
            "cbnz",
            "tbz",
            "tbnz",
            "tst",
        ) and not op.startswith("b."):
            regs.pop(dst, None)


def addresses(d):
    summary = {}
    for name, buf, lo in [
        ("dcp", d[4096 : 4096 + 0x38C9FC], 0),
        ("blm", image(d), 0x3D4),
        ("lcd", scan(d)[0], 0x3E0),
    ]:
        hits = list(
            decode(buf, "thumb" if lo else "arm", 0x100000 if lo else 0, lo, len(buf))
        )
        ctrl = [[hex(pc), op] for pc, op, addr, src in hits if addr == CTRL]
        zone = [[hex(pc), op, hex(addr)] for pc, op, addr, src in hits if addr in SLOTS]
        nearby = [
            [hex(pc), op, hex(addr)]
            for pc, op, addr, src in hits
            if LIMIT <= addr < 0x6B454C
        ]
        if name == "dcp":
            check(
                [int(pc, 16) for pc, op, addr in zone if op == "str"]
                == [0x2C9768, 0x2C97E8, 0x2C98B0, 0x2C9958],
                "packer stores",
            )
            check(
                [int(pc, 16) for pc, op, addr in zone if op == "blraa"]
                == [0x2C9790, 0x2C9810, 0x2C98D8, 0x2C9980],
                "observer call sites",
            )
            check(
                Counter(op for pc, op in ctrl)
                == {"str": 3, "ldr": 2, "blraa": 2, "braa": 1},
                "control references",
            )
            check(["0x2c92f4", "str", "0x6b44c8"] in nearby, "axis field")
        else:
            check(
                not zone and not nearby and any(op.startswith("ld") for pc, op in ctrl),
                "M3 candidate range",
            )
        summary[name] = {
            "zone_terms": zone,
            "control_terms": ctrl,
            "common_terms": nearby,
        }
    return summary


def callback(d):
    m, s, _ = fixture()
    layout(m, d)
    original, _ = configure(m, s, entry=0x2C8DA0)
    reference = banks(m)
    # Place the synthetic observer after the 166 common words. Model the
    # external callback as side-effect-free and vary only the return register.
    entries = {
        0x2C9774: (0x2C9794, 21),
        0x2C97F4: (0x2C9814, 21),
        0x2C98BC: (0x2C98DC, 22),
        0x2C9964: (0x2C9984, 22),
    }
    calls = []
    token = META + 0x1800

    def attach(c, pc, n, user):
        put(c, STREAM + 0x18, "Q", token)

    def boundary(c, pc, n, user):
        after, src = entries[pc]
        a = c.reg_read(X + 1) & 0xFFFFFFFF
        v = c.reg_read(X + src) & 0xFFFFFFFF
        check(
            c.reg_read(X) == token and scalar(c, a) == v,
            "store not visible before observer",
        )
        calls.append((a, v))
        c.reg_write(X, reply)
        c.reg_write(PC, after)

    m.hook_add(uc.UC_HOOK_CODE, attach, begin=0x2C96BC, end=0x2C96BC)
    for pc in entries:
        m.hook_add(uc.UC_HOOK_CODE, boundary, begin=pc, end=pc)
    result = []
    for reply in (0, 1, 0xFFFFFFFF):
        put(m, STREAM + 0x18, "Q", 0)
        calls.clear()
        tr, reads = configure(m, s, entry=0x2C8DA0)
        check(
            tr == original and calls == tr[166:] and len(calls) == 26208,
            "callback effect",
        )
        check(
            not reads and get(m, OBJ + 0x1D0, "B") == (1,) and reference == banks(m),
            "sampled status",
        )
        result.append([hex(reply), len(calls)])
    return result


if __name__ == "__main__":
    raw = validate()
    print(
        json.dumps(
            {
                "terms": addresses(raw),
                "model_observer_return_and_calls": callback(raw[4096:]),
                "reported": live(
                    [
                        "RuntimeProperty::registerTraceEnable",
                        "registerTraceEnable",
                        "RuntimeProperty::frameInfoTraceEnable",
                        "enablePowerTrace",
                        "PCC2DLedAccelLog",
                        "PCC2DLedAccelOut",
                    ]
                ),
            },
            indent=2,
        )
    )
