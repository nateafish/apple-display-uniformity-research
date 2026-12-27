"""Look for LEC address terms outside the named H16G tunables.

Static analysis of twelve display components per kernel. This is not a
complete search for dynamic addresses. No calls to drivers or devices.
"""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from struct import pack, unpack_from

import j604_lec_host_names as host
from j604_lec_host_writers import SUFFIX
from pza_access import decode

BASES = (0, 0x1000000, 0x40000000)
WORDS = (0x6b4010, 0x6b8800, 0x6c0b40)
SITES = {0x6b4014: 3, 0x6b4034: 3, 0x6b7f04: 2, 0x6b7f08: 2,
         0x6b4940: 1, 0x6b4958: 1, 0x6b495c: 1, 0x6b54e0: 1}


def checks(image, component, base, body, found):
    # Verify what these five promising names actually do in each module.
    code = [(n, p) for n, p in host.symbols(image, component) if base <= p < base+len(body)]
    simple = [("record_dmem_info", []),
              ("set_2D_temp_compensation", ["mov w0, #0x2c7", "movk w0, #0xe000, lsl #16"])]
    simple.extend((n, ["mov w0, #0"]) for n in ("need_2D_temp_comp",
                   "get_prc_config_backlight_levels_count", "needs_compass_display_calibration_coef"))
    for term, ops in simple:
        positions = {p for n, p in code if term in n}
        assert len(positions) == 3
        for p in positions:
            end = min(x for _, x in code if x > p)
            seq = [(op+" "+r).strip() for _, _, op, r in host.A64.disasm_lite(body[p-base:end-base], p)]
            assert seq == ["bti c", *ops, "ret"]
    for pc in found:
        address = base+pc-(base & 0xffffffff)
        start = max(p for _, p in code if p <= address)
        assert any(n.endswith(SUFFIX) and "adispregs_pcc_pcc_blm" in n
                   for n, p in code if p == start)


def audit(image, key):
    assert sha256(image).hexdigest() == host.SPECS[key][-1]
    modules = dict(host.components(image))
    assert len(modules) == 12
    words = mobile = 0
    counts = Counter()
    for name, member in modules.items():
        segments = {bytes(image[p+8:p+24]).rstrip(b"\0"): unpack_from("<4Q", image, p+24)
                    for k, p, _ in host.commands(image, member) if k == 25}
        assert set(segments) == {b"__TEXT", b"__TEXT_EXEC", b"__DATA", b"__DATA_CONST", b"__LINKEDIT"}
        del segments[b"__LINKEDIT"]
        for segment, (start, _, offset, n) in segments.items():
            body = bytes(image[offset:offset+n])
            assert all(pack("<I", b+w) not in body for b in BASES for w in WORDS)
            if segment != b"__TEXT_EXEC":
                continue
            assert n % 4 == 0
            words += n//4
            terms = decode(body, "arm", start & 0xffffffff, 0, n, region=(0x6b4000, 0x406e1840))
            hits = []
            for pc, op, addr, arg in terms:
                if any(0x6b4000 <= addr-b < 0x6e1840 for b in BASES):
                    assert name == "AppleMobileDispH16G-DCP"
                    assert op in ("braa", "blraa") and arg == "arg1"
                    counts[addr] += 1
                    hits.append(pc)
            if name.startswith("AppleMobileDisp"):
                checks(image, member, start, body, hits)
                mobile += 1
    assert mobile == 1
    assert words == (458049 if key == "mac16g" else 422551)
    assert counts == (SITES if key == "mac16g" else {})
    print(key, words, "instruction slots,", sum(counts.values()),
          "address terms before loop expansion. No extra control or table hits.")


def main():
    if not __debug__:
        raise ValueError("leave assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--files", type=Path, help="register suite directory")
    args = parser.parse_args()
    if args.staged:
        audit(host.staged_kernel(), "mac16g")
    else:
        for key in host.SPECS:
            audit(host.expand((args.files / ("kernelcache.release."+key)).read_bytes(), key), key)


if __name__ == "__main__":
    main()
