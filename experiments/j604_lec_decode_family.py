"""Compare M4 statistic decoders over all source halfwords in private RAM.

Only the matched arithmetic is executed. No control registers or emulated
hardware outputs. Older branches receive their checked 2^-14 multiplier.
"""
import argparse
from collections import Counter
from pathlib import Path
from struct import iter_unpack, unpack_from

import capstone as cs
import unicorn as uc
from unicorn import arm64_const as arm

from j604_lec_ah_windows import EARLY, LATE, image
from j604_lec_offset_codes import arithmetic, measured
from j604_lec_stream_flow import span

DIS = cs.Cs(cs.CS_ARCH_ARM64, cs.CS_MODE_ARM)
XY = arm.UC_ARM64_REG_X0


def sites(body, pattern):
    for i, (op,) in enumerate(iter_unpack("<I", body[:len(body) & ~3])):
        p = 4*i
        if op & ~1023 != pattern[0] or p+16 > len(body):
            continue
        words = unpack_from("<4I", body, p)
        if tuple(v & ~1023 for v in words) != pattern:
            continue
        # Check register flow separately, including iPad's different result reg.
        (a, tmp), (b, dst), (c, d), (e, out) = [(v >> 5 & 31, v & 31) for v in words]
        assert a == b and tmp == c and d == dst == e
        assert a != tmp and dst != tmp and max(a, dst, tmp, out) < 29
        assert [op for _, _, op, _ in DIS.disasm_lite(body[p:p+16], p)] == [
            "lsr", "and", "bfi", "sbfx"]
        yield p, a, out


def audit(modern):
    assert set(modern) == set(EARLY) | set(LATE)
    _, ref = span(modern["26B123"])
    pattern = tuple(v & ~1023 for v in unpack_from("<4I", ref, 0x2c89fc))
    cases, forms = Counter(), set()
    for name, raw in modern.items():
        _, body = span(raw)
        rows = list(sites(body, pattern))
        early = name in EARLY
        ipad = name.startswith("iPad16")
        layout = ((32, 7), (44, 7), (36, 18)) if early else ((24, 5), (28, 5), (28, 16))
        if ipad:
            layout = ((64, 7), *layout)
        assert len(rows) == len(layout)
        m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        m.mem_map(0, (len(body)+4095) & ~4095, 5)
        m.mem_write(0, body)
        if early:
            # Older M4 software first materializes a double constant. The
            # last input uses d18 already assigned by its preceding neighbor.
            first = rows[0][0]
            key = 14 if ipad else 16
            pc, = [p for p, _, op, s in DIS.disasm_lite(body[first-384:first], first-384)
                   if op == "mov" and s == f"x{key}, #0x3f10000000000000"]
            m.emu_start(pc, pc+4, count=1)
            assert m.reg_read(XY+key) == 0x3f10000000000000
        for (p, src, out), (length, result) in zip(rows, layout, strict=True):
            end = p+length
            assert next(DIS.disasm_lite(body[end-4:end], end-4))[2:] == (
                "fcvt", f"s{result}, d{result}")
            if early and result == 18:
                assert m.reg_read(arm.UC_ARM64_REG_D18) == 0x3f10000000000000
            forms.add(body[p:p+16])
            for x in range(65536):
                # For the last input d18 is consumed by the multiply.
                if early and result == 18:
                    m.reg_write(arm.UC_ARM64_REG_D18, 0x3f10000000000000)
                m.reg_write(XY+src, x | (0xffff0000 if x & 32768 else 0))
                m.emu_start(p, end, count=24)
                expected = arithmetic(x)
                assert m.reg_read(arm.UC_ARM64_REG_PC) == end
                assert m.reg_read(XY+out) == (expected & 0xffffffff)
                assert measured(m, result) == expected
            cases["positions"] += 1
            cases["inputs"] += 65536
        print(name, "arithmetic sites", [hex(p) for p, *_ in rows])
    assert len(forms) == 10 and cases == {"positions": 31, "inputs": 2031616}
    print("Four-instruction variants", len(forms), dict(cases))


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--files", type=Path)
    args = p.parse_args()
    audit({n: image(n, args.files) for n in (*EARLY, *LATE)})
