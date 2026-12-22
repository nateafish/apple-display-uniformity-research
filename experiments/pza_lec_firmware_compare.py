"""Compare J604 normal/restore DCP and T8132 LTS buffer selection, statically."""

import argparse
import json
import plistlib
import struct
from pathlib import Path

from lac_read import check, validate
from pza_access import decode
from pza_external import apple_member, blms, normalized, sha
from pza_generations import fetch
from pza_lec_completion import thumb_sites

VERSIONS = {
    "26D5036g": ("Mac-26D5036g", "Mac-26D5036g-t8132dcp.im4p"),
    "26C62": ("MacBoo-26C62", "MacBoo-26C62-t8132dcp.im4p"),
    "24B2083": ("MBP-24B2083", "24B2083-t8132.dcp"),
}
WINDOWS = {
    "26D5036g": (
        0x2A98,
        ((0x2C8294, 0x2C832C), (0x2C853C, 0x2C8564), (0x2C96A0, 0x2C9984)),
    ),
    "26C62": (
        0x2AB8,
        ((0x2C8EFC, 0x2C8F94), (0x2C91A4, 0x2C91CC), (0x2CA300, 0x2CA5EC)),
    ),
    "24B2083": (0, ((0x2787A0, 0x279F40),)),
}


def read_image(name, source, directory):
    data = (directory / name).read_bytes() if directory else apple_member(source)
    if sha(data) != source["sha256"]:
        check(sha(data) == source["raw_sha256"], name)
        data = normalized(data)
    check(sha(data) == source["sha256"], name)
    return data


def blm_payload(data, version):
    ((start, first, code),) = blms(data)
    # Descriptor file coordinates omit the 4096-byte outer area in older inputs.
    fix = 0 if version == "26D5036g" else 4096
    descriptor = data.index(struct.pack("<III", start - fix, 0x400000, first))
    last = 0x60 if version == "24B2083" else 0x70
    end = start
    segments = []
    for row in range(0, last + 1, 16):
        offset, memory, size = struct.unpack_from("<III", data, descriptor + row)
        if memory:
            check(offset + fix == end and size, "packed BLM segment")
            end += size
            segments.append(size)
    return data[start:end], segments, first, code


def paired_sources(inputs, build):
    prefix, normal_name = VERSIONS[build]
    identities = plistlib.loads(inputs[prefix + "-BuildManifest.plist"])
    check(identities["ProductBuildVersion"] == build, "manifest build")
    board = [
        i["Manifest"]
        for i in identities["BuildIdentities"]
        if i["Info"]["DeviceClass"] == "j604ap"
    ]
    pair = [
        (identity["DCP"]["Info"]["Path"], identity["RestoreDCP"]["Info"]["Path"])
        for identity in board
        if "DCP" in identity and "RestoreDCP" in identity
    ]
    check(
        set(pair)
        == {("Firmware/dcp/t8132dcp.im4p", "Firmware/dcp/t8132dcp_restore.im4p")},
        "J604 member pair",
    )
    restore = inputs[prefix + "-t8132dcp_restore.im4p"]
    return inputs[normal_name], restore


def compare(normal, restore, build):
    if build == "26D5036g":
        normal, restore = normal[4096:], restore[4096:]
    left, sizes, first, code = blm_payload(normal, build)
    right, other_sizes, _, _ = blm_payload(restore, build)
    check(left == right and sizes == other_sizes, "BLM vectors, code and data")
    delta, windows = WINDOWS[build]
    matches = []
    for start, stop in windows:
        part = normal[start:stop]
        check(
            part == restore[start - delta : stop - delta], "DCP control/packing window"
        )
        matches.append(
            {
                "normal": hex(start),
                "restore": hex(start - delta),
                "bytes": len(part),
                "sha256": sha(part),
            }
        )
    return (
        {
            "blm_bytes": len(left),
            "blm_sha256": sha(left),
            "blm_segment_sizes": sizes,
            "identical_a64_windows": matches,
        },
        first,
        code,
    )


def bank(blob, first, snap, fresh, fresh_lts, saved_lts, index_load, base):
    # The two getters produce the same index representation from live or saved state.
    sites = {
        snap: "movw r1, #0x4054",
        snap + 8: "ldr r0, [r1, #0xc]",
        snap + 14: "and r0, r0, #3",
        snap + 22: "strh r0, [r2]",
        snap + 24: "mov.w r2, #0x10001",
        snap + 30: "str r2, [r1]",
        fresh: "movw r0, #0x4060",
        fresh + 4: "movt r0, #0x406b",
        fresh + 10: "and r0, r0, #3",
        fresh + 24: "ldrh r0, [r0]",
        fresh_lts: f"bl #{fresh:#x}",
        fresh_lts + 4: "str.w r0, [sb, #0x10]",
        saved_lts: f"bl #{fresh + 16:#x}",
        saved_lts + 4: "str.w r0, [sl, #0x10]",
        index_load: "ldr.w r3, [r8, #0x10]",
    }
    if base == "r4":
        sites.update(
            {
                index_load - 32: "movw r4, #0x9000",
                index_load - 22: "movt r4, #0x406e",
                index_load - 18: "mov.w ip, #0x2bc0",
                index_load: "ldr.w r3, [fp, #0x10]",
                index_load + 8: "mla r2, r3, ip, r4",
                index_load + 12: "ldr.w r2, [r2, r1, lsl #2]",
            }
        )
    else:
        base_load = 0x3904 if base == "r6" else 0x38CA
        sites.update(
            {
                base_load: f"movw {base}, #0x9000",
                base_load + 12: f"movt {base}, #0x406e",
                index_load + 8: "mov.w r1, #0x2bc0",
                index_load + 12: f"mla r1, r3, r1, {base}",
                index_load + 20: "ldr.w r1, [r1, fp, lsl #2]",
            }
        )
    trace = thumb_sites(blob, sites)
    hits = list(decode(blob, "thumb", 0, first, len(blob), region=(0x6B4000, 0x6BE680)))
    status = [
        (hex(pc), op, args) for pc, op, address, args in hits if address == 0x6B4060
    ]
    check(
        len(status) == 4 and all(op == "ldr" for _, op, _ in status),
        "status references",
    )
    return {
        "status_references": status,
        "start_stores": [
            hex(pc)
            for pc, op, address, _ in hits
            if address == 0x6B4068 and op == "str"
        ],
        "pza_address_candidates": [
            hex(pc) for pc, _, address, _ in hits if 0x6B8800 <= address < 0x6BE680
        ],
        "bank_trace": trace,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument("--images", type=Path)
    options.add_argument("--apple", action="store_true")
    args = parser.parse_args()
    here = Path(__file__).parent
    extra = json.loads((here / "pza_lec_sources.json").read_text())
    common = json.loads((here / "pza_external_sources.json").read_text())
    early = json.loads((here / "pza_sources.json").read_text())["24B2083-t8132.dcp"]
    ipad = "iPad16-21F84-t8132dcp.im4p"
    names = (
        ipad,
        "MBP-24B2083-BuildManifest.plist",
        "MacBoo-26C62-BuildManifest.plist",
        VERSIONS["26C62"][1],
    )
    specs = {**extra, **{name: common[name] for name in names}}
    inputs = {name: read_image(name, spec, args.images) for name, spec in specs.items()}
    # The legacy manifest pins decoded bytes, but uses a different ZIP extraction helper.
    name = VERSIONS["24B2083"][1]
    inputs[name] = (args.images / name).read_bytes() if args.images else fetch(early)
    check(sha(inputs[name]) == early["sha256"], name)
    check(
        inputs[VERSIONS["26D5036g"][1]] == validate(), "CDN image versus installed DCP"
    )
    report = {}
    layouts = {
        "26D5036g": (0xE46, 0xE8C, 0x350E, 0x369C, 0x38E4, "ip"),
        "24B2083": (0xE4C, 0xE92, 0x3542, 0x36D0, 0x3920, "r6"),
    }
    for build in VERSIONS:
        normal, restore = paired_sources(inputs, build)
        report[build], first, code = compare(normal, restore, build)
        if build in layouts:
            report[build]["lts"] = bank(code, first, *layouts[build])
        else:
            check(
                report[build]["blm_sha256"] == report["26D5036g"]["blm_sha256"],
                "same BLM payload",
            )
            report[build]["lts_same_as"] = "26D5036g"
    ((_, first, code),) = blms(inputs[ipad])
    report["21F84 iPad16"] = bank(
        code, first, 0xD9E, 0xDE4, 0x340A, 0x3598, 0x37E8, "r4"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
