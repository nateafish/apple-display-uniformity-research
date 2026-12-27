"""Public 26B123 M3, static check of literal and MOVW/MOVT addresses only."""
from hashlib import sha256
from struct import unpack_from
from pathlib import Path
import argparse

from j604_blm_builds import REFERENCE
from pza_m3 import image
from pza_switch_paths import TH


def audit(raw):
    if not __debug__ or sha256(raw).hexdigest() != REFERENCE:
        raise ValueError("Expected public J604 26B123 DCP with assertions enabled")
    b = image(raw)
    assert raw.index(b) - 4096 == 0x3DBD44 and len(b) == 0x8032
    # The M3 control word is addressed at 0x406b4010. Test analogous table addresses.
    # Check every 2-byte alignment, not assuming linear disassembly.
    lows, highs = {}, {}
    for i in range(0x3D4, len(b) - 3, 2):
        word = unpack_from("<I", b, i)[0]
        assert not 0x406B8800 <= word < 0x406C0B40 + 28000 * 4
        ins = next(TH.disasm_lite(b[i:i + 4], i), None)
        if not ins or ins[2] not in ("movw", "movt"):
            continue
        r, imm = ins[3].split(", #")
        imm = int(imm, 0)
        if ins[2] == "movw":
            lows[r] = i, imm
        elif 0x406B <= imm <= 0x406D:
            assert imm == 0x406B
            p, low = lows[r]
            assert 0 < i-p <= 20
            highs[i] = low
    assert len(highs) == 107 and max(highs.values()) == highs[0x1836] == 0x7C44
    assert sum(x == 0x4010 for x in highs.values()) == 6
    for pc, expected in {
        0x9B0: "movw r5, #0x4010", 0x9B8: "movt r5, #0x406b",
        0xA0C: "ldr r0, [r5]", 0xA0E: "ubfx r0, r0, #0x14, #1",
        0x1832: "movw r0, #0x7c44", 0x1836: "movt r0, #0x406b",
        0x183A: "ldr r1, [r0, #4]", 0x183C: "ldr r5, [r0]",
        0x183E: "ldr r2, [r0, #4]", 0x184C: "ldr r5, [r0]",
        0x184E: "ldr r0, [r0, #4]", 0x186E: "lsrs r0, r5, #6",
        0xBB2: "str.w r0, [r8, #0x5c]", 0xE3A: "str.w r1, [r8, #0x58]",
        0x5ADA: "bl #0xfaa", 0x5AEA: "str r1, [r0]",
    }.items():
        _, _, op, args = next(TH.disasm_lite(b[pc:pc+4], pc))
        assert op + ' ' + args == expected, hex(pc)
    print("26B123: M3 control references present, no matching direct table constant")
    print("No conclusions on dynamic addressing, hardware table selection or optical output.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("image", type=Path)
    audit(p.parse_args().image.read_bytes())
