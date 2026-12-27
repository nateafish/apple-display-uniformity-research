"""Check M4 runtime property names, direct registrations and changed indices.

Only the pinned images, synthetic RAM and the control formation windows are
used. The older images are compared on a short common prefix only.
"""
from collections import Counter
from hashlib import sha256
import re
from struct import pack, unpack_from

from j604_lec_property_handlers import Sandbox, controls, defaults, direct_ids
from j604_lec_register_sources import run

# Offset of the common registration helper, displacement of the LEC
# formation windows relative to the later t8132, and the table generation.
M4 = {
    "26B123": (0x1DC0B0, -0x4490, "B"),
    "MacBoo-26C62-t8132dcp.im4p": (0x1DD160, -0x398, "C"),
    "MacBoo-26C62-t604xdcp.im4p": (0x1BDEB0, -0x4C3B4, "C"),
    "26D5036l": (0x1DD2E8, 0, "D"),
}
TABLES = {
    "B": (335, "3d71617090ae6f2110b68e8a67d1c1f8fe168bb67e8e44baba9acb44a4e9b628"),
    "C": (336, "dede54e71e7463edd16fbaf0381c5bc615be60bbcb915e0e8c63189475ccc0f3"),
    "D": (337, "24730add06b9c2aaa465017764d3b9dfeedb9db7faac77fcf578418d69ec8d1c"),
}


def names(raw, count):
    a, b = (raw.index(b"\0"+name+b"\0")+1
            for name in (b"BlendOutputCSCMethod", b"CMDegammaMethod"))
    (origin, pos), = (
        (base, m.start()) for base in (0x1000, 0x2000, 0x23019, 0x33000)
        for m in re.finditer(re.escape(pack("<I", a-base)), raw)
        if unpack_from("<I", raw, m.start()+8)[0] == b-base)
    result = []
    for i in range(count):
        p = origin+unpack_from("<I", raw, pos+8*i)[0]
        text = raw[p:raw.index(0, p, p+144)]
        assert text and all(32 <= v < 127 for v in text)
        result.append(text)
    return result


def audit(items):
    older, tables, registered, settings = Counter(), {}, {}, []
    for name, _, raw in items:
        if name in M4:
            key = M4[name][-1]
        elif "26C62" in name or "24C69" in name:
            key = "C"
        else:
            head = names(raw, 125)
            older[head.index(b"FrameInfoForRepeats")] += 1
            continue
        n, pin = TABLES[key]
        table = names(raw, n)
        assert table[-1] == b"RuntimeProperty::COUNT"
        assert sha256(b"\0".join(table)).hexdigest() == pin
        assert tables.setdefault(key, table) == table
        assert table[128] == b"FrameInfoForRepeats"
        assert table[140:142] == [b"PCCStabilityThreshold", b"PCCStabilityThresholdAOT"]
        prior = int(key == "B")
        assert [table[i-prior] for i in (197, 198, 202, 203, 245, 246, 247)] == [
            b"IOMFBTestBacklightDimValue", b"BLMVLEDManual", b"enableBLMSloper",
            b"enableLAC", b"BLMAHOutputLogEnable", b"BLMAHStatsLogEnable", b"BLMStandbyEnable"]
        if name not in M4:
            continue
        pos, shift, _ = M4[name]
        large = "t604x" in name
        reg, bases = direct_ids(raw, pos, large, prior)
        registered[key, large] = set(reg)
        d = raw[4096:]
        defaults(d, reg, bases, large)
        settings.append(controls(d, shift, reg, Sandbox(d), prior))
        print(name, len(reg), "IDs, Sloper", 202-prior, "LAC", 203-prior,
              "128/140/141 initial arguments 0/9/50000")
    assert settings and all(q == settings[0] for q in settings)
    if len(items) > 1:
        assert len(items) in (21, 22)
        assert older == {78: 1, 80: 3, 93: 1, 105: 1, 110: 1, 112: 2}
        b, c = tables["B"], tables["C"]
        assert c == b[:145]+[b"IOMFBSupportsVerificationOnlyKey"]+b[145:]
        common = registered["C", False]
        assert common == {i+(i >= 145) for i in registered["B", False]} | {145}
        assert registered["C", True]-common == {158, 197}
        if len(items) == 22:
            assert tables["D"] == c[:314]+[b"DualPipeFrameInfoMode"]+c[314:]
            assert registered["D", False] == {i+(i >= 314) for i in common}
    else:
        assert set(tables) == {"D"} and tables["D"][314] == b"DualPipeFrameInfoMode"
    print(len(items)-sum(older.values()), "complete label tables,", sum(older.values()),
          "older prefixes,", len(settings)*576, "M4 synthetic control formations")


if __name__ == "__main__":
    run(audit, __doc__)
