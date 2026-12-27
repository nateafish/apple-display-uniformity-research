"""Compare early and current M4 Mac display presets by name and argument order.

Reads existing archive members, or selected public Apple members only when
--apple is explicit. Analyzes the host driver as data. Never runs driver code.
"""
import argparse
from collections import Counter
from hashlib import sha256, sha384
import json
from pathlib import Path
import plistlib
import re
from struct import unpack_from

import j604_lec_host_names as host
from j604_lec_host_writers import SUFFIX, programs, project
from j604_lec_named_writers import OFFSETS
from pza_external import apple_member

EARLY = json.loads(Path(__file__).with_name("pza_external_sources.json").read_text())
MAC = EARLY["MBP-24B2083-BuildManifest.plist"]
IPAD = dict(url=EARLY["iPad16-21F84-t8132dcp.im4p"]["url"], member="BuildManifest.plist",
            range_start=7798835793, length=90081, size=1507952, compression=8, crc32="0x7d0c98a5",
            raw_sha256="1d646703b6caacca7626bff966600b38e053a0809c9c5115bfd42a15439bfbd5")
BUILDS = {"24B2083": MAC, "21F84": IPAD}
# Archive member, decoded kernel, matching normal manifest entries, display symbols.
PINS = {
    "mac16g": ("24B2083", 15438006120, 29231493, 29267353, "0x15b0a7ed",
               "9d14801ec46bb5b1c499b2b8425240e9ad9ec620702ce0c7e644e43bb49cb404",
               "35de14ffa7b0bb71f889105b9c70eefeb152fa1f51e3e5030bb547d5527d68de", 12, 19866),
    "mac16j": ("24B2083", 15467237689, 28813101, 28845927, "0xc9a3fa82",
               "0e4aca74358751836c6e172322649d48a447b216c02d8dea72296ad0151aaf3e",
               "516712bf26f564c4d34579b08d79d69654c9003292f10f3108dea99c87636f2b", 15, 17690),
    "ipad16": ("21F84", 8084774605, 19170090, 19179811, "0xad1410c9",
               "bffdd9e8c305684feec1476a8ef1b67528af46435002b85be2ea3fc2180448b9",
               "90d590033071a1a102c4f7ba7d65703a2496bf303a9f6f86da176e482db20d6f", 8, 0),
}
PATTERN = re.compile(rb"pza|(?<![a-z])lec(?![a-z])|current_?(offset|gain)|"
                     rb"zone_?current|pcc_?blm|blm_|bcal", re.I)
ROOTS = ("__ZN2a013DispTarget604", "__ZN2a017DispTarget604SFM2", "__ZN2a017DispTarget604SFM3")


def member(key):
    build, start, length, size, crc, digest, *_ = PINS[key]
    return dict(url=BUILDS[build]["url"], member="kernelcache.release."+key, range_start=start,
                length=length, size=size, compression=8, crc32=crc, raw_sha256=digest)


def examine(image, key):
    assert sha256(image).hexdigest() == PINS[key][6]
    modules = list(host.components(image))
    count, matches = Counter(), Counter()
    for _, offset in modules:
        for symbol, _ in host.symbols(image, offset):
            count["symbols"] += 1
            hit = PATTERN.search(symbol.encode())
            if hit:
                matches[hit.group().lower()] += 1
        for k, at, _ in host.commands(image, offset):
            if k != 25:
                continue
            for i in range(unpack_from("<I", image, at+64)[0]):
                p = at+72+i*80
                label = bytes(image[p:p+16]).rstrip(b"\0")
                if label not in (b"__os_log", b"__cstring"):
                    continue
                count[label] += 1
                length, start = unpack_from("<QI", image, p+40)
                assert start+length <= len(image)
                assert not PATTERN.search(bytes(image[start:start+length]))
    assert len(modules) == count[b"__cstring"] == 11 and count[b"__os_log"] == 5
    assert count["symbols"] == PINS[key][-1]
    assert matches == {
        "mac16g": {b"blm_": 19, b"pcc_blm": 19, b"bcal": 1},
        "mac16j": {b"blm_": 2, b"bcal": 1}, "ipad16": {},
    }[key]
    print(key, len(modules), "selected display components,", count["symbols"], "symbols available.")


def inputs(get):
    manifests = {}
    for build, pin in BUILDS.items():
        source = get(build, pin)
        assert sha256(source).hexdigest() == pin["raw_sha256"]
        manifest = plistlib.loads(source)
        assert manifest["ProductBuildVersion"] == build
        manifests[build] = manifest["BuildIdentities"]
    result = None
    for key, (build, *_) in PINS.items():
        spec = member(key)
        data = get(build, spec)
        entries = [q["Manifest"]["KernelCache"] for q in manifests[build]
                   if q["Manifest"].get("KernelCache", {}).get("Info", {}).get("Path") == spec["member"]]
        assert len(entries) == PINS[key][-2]
        digest = sha384(data).digest()
        assert all(q["Digest"] == digest for q in entries)
        image = host.decode_member(data, *PINS[key][5:7])
        examine(image, key)
        if key == "mac16g":
            result = image
    assert result is not None
    return result


def hierarchy(image, early):
    writers, data, view = programs(image, early)
    assert len(writers) == 384 and len(data) == 1792
    assert sum(len(seq) for _, seq in writers.values()) == (38706 if early else 35289)
    rows, controls = {}, Counter()
    bias = 0x1000000
    for name, seq in writers.values():
        # All conditional edges other than the counted loops skip just one
        # diagnostic instruction on the normal path, never a parameter.
        for i, (pc, op, arg) in enumerate(seq):
            if op in ("tbz", "b.eq"):
                assert seq[i+1][1] == "brk" and int(arg.split("#")[-1], 0) == pc+8
                controls[op] += 1
        a, calls, extra = project(seq, writers, 0)
        b, moved, again = project(seq, writers, bias)
        assert b == [(pc, offset+bias, src) for pc, offset, src in a]
        assert calls == [(pc, child, 0) for pc, child, _ in calls]
        assert moved == [(pc, child, bias) for pc, child, _ in calls]
        assert extra == again
        controls["nested"] += len(calls)
        controls["other"] += len(extra)
        controls["direct"] += len(a)
        controls["sites"] += len({pc for pc, _, _ in a})
        # Keep loop order at a single site. No child invocation occurs
        # inside these loops. Normalize sources by symbol and byte index.
        events, last = [], None
        for pc, addr, src in a:
            if pc != last:
                first, last = src, pc
            else:
                assert src == previous+4 and src not in data
            previous = src
            events.append((pc, (addr, data[first], src-first, unpack_from("<I", view(src, 4))[0])))
        assert all(x[0] <= y[0] for x, y in zip(events, events[1:]))
        events.extend((pc, writers[child][0]) for pc, child, _ in calls)
        assert name not in rows
        rows[name] = [item for _, item in sorted(events, key=lambda x: x[0])]
    assert controls == {"b.eq": 1283, "tbz": 218, "other": 2, "direct": 209036,
                        "sites": 1987, "nested": 233 if early else 231}
    written = [t for row in rows.values() for t in row if isinstance(t, tuple)]
    assert len({t[1] for t in written}) == 1790
    assert set(data.values()) >= {t[1] for t in written}
    assert {t[0] for t in written if 0x6b4000 <= t[0] < 0x6e1840} == set(OFFSETS)
    return rows


def flattened(rows, name, depth=0):
    assert depth <= 7
    for item in rows[name]:
        if isinstance(item, str):
            yield from flattened(rows, item, depth+1)
        else:
            yield item


def profiles(rows):
    data = []
    for i, root in enumerate(ROOTS):
        stream = list(flattened(rows, root+SUFFIX))
        index = {addr: (symbol, offset, value) for addr, symbol, offset, value in stream}
        assert len(stream) == len(index) == (304 if i else 23024)
        start, size = (293, 9) if i else (10869, 15)
        assert [(j, a) for j, a in enumerate(index) if 0x6b4000 <= a < 0x6e1840] == [
            (start+k, x) for k, x in enumerate(OFFSETS[:size])]
        data.append(index)
    base, two, three = data
    assert list(two) == list(three) and two.keys() <= base.keys()
    assert sum(base[k][-1] != v[-1] for k, v in two.items()) == 20
    diff = {k for k in two if two[k][-1] != three[k][-1]}
    assert len(diff) == 56 and diff == {k for k, v in three.items() if base[k][-1] != v[-1]}
    assert sum("adisp_vftg" in two[k][0] for k in diff) == 47
    assert sum("adisp_control" in two[k][0] for k in diff) == 3
    pcc = {k: (two[k][-1], three[k][-1]) for k in diff if "adispregs_pcc" in two[k][0]}
    assert pcc == {0x2a0038: (185, 617), 0x434020: (185, 617), 0x448120: (185, 617),
                   0x5d012c: (0xc40001, 0x2740001), 0x6b4034: (0x130000, 0x170000),
                   0x6b4038: (0x230014, 0x230018)}
    return data


def audit(early, recent):
    assert sha256(early).hexdigest() == PINS["mac16g"][6]
    assert sha256(recent).hexdigest() == host.SPECS["mac16g"][-1]
    before, after = hierarchy(early, True), hierarchy(recent, False)
    assert before.keys() == after.keys()
    changed = {k for k in before if before[k] != after[k]}
    assert changed == {"__ZN2a013DispTarget"+t+SUFFIX for t in ("717", "720")}
    for name in changed:
        child, = set(before[name])-set(after[name])
        assert isinstance(child, str) and "adisp_vftg" in child
        assert [s for s in before[name] if s != child] == after[name]
        group = list(flattened(before, child))
        assert len(group) == 280 and all(0x19402c <= t[0] <= 0x1950f4 for t in group)
        assert len(list(flattened(before, name))) == 30229
        assert len(list(flattened(after, name))) == 29949
    left, right = profiles(before), profiles(after)
    assert all(list(x.items()) == list(y.items()) for x, y in zip(left, right, strict=True))
    print("384 named writers, 209036 direct pairs unchanged. Only targets 717/720 lose a VFTG call.")
    print("J604: 23024 base and 304 per SFM preset, 56 SFM differences, including 6 PCC, 2 BLM.")


def main():
    if not __debug__:
        raise ValueError("use assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--files", type=Path, help="build subdirectories with bare archive members")
    group.add_argument("--apple", action="store_true", help="public Apple members in memory")
    args = parser.parse_args()

    def get(build, spec):
        return apple_member(spec) if args.apple else (args.files / build / spec["member"]).read_bytes()

    early = inputs(get)
    recent = host.fetch("mac16g") if args.apple else host.expand(
        (args.files / "26D5036g" / "kernelcache.release.mac16g").read_bytes(), "mac16g")
    audit(early, recent)


if __name__ == "__main__":
    main()
