"""Compare adjacent DCP builds and the external T8150's BCAL dispatch.

This reads pinned firmware images and manifest bytes. It reports file
offsets, configuration stream offsets and decoded instructions. There
are no live display calls, register accesses or firmware simulation.
"""

import argparse
import json
import plistlib
from pathlib import Path

from lac_read import check
from pza_access import decode
from pza_external import apple_member, blms, micro, normalized, sha
from pza_generations import fetch
from pza_switch_paths import op, sites

# Configuration offset, validity load, the three A64 writers and parser labels.
M5_CASES = {
    "26C62-t605x.bundle": (
        0x798020,
        0x2EE7E8,
        (0x2ED51C, 0x2EEAB4, 0x2EF250),
        ((0x1F490C, 0x1F4930), (0x1F5058, 0x1F5078)),
    ),
    "26C62-t8142.bundle": (
        0x6B8010,
        0x2EE274,
        (0x2ECFA8, 0x2EE540, 0x2EECDC),
        ((0x1F556C, 0x1F5590), (0x1F5CB8, 0x1F5CD8)),
    ),
}
MANIFEST = "MacBoo-26C62-BuildManifest.plist"
EXTERNAL = ("xdr1-t8150dcp.im4p", "xdr2-t8150dcp.im4p")


def referenced_string(image, base, offset):
    page = int(op(image, base).split("#")[1], 0)
    rel = int(op(image, offset).split("#")[1], 0)
    address = page + rel
    return image[address : image.index(0, address)].decode()


def dispatch(image, pairs, bcal_id):
    result = {}
    for (label, size, block_id), (pc, log) in zip(
        (("BCAL", 0x120, bcal_id), ("BLAH", 0x174, bcal_id + 1)), pairs, strict=True
    ):
        check(
            op(image, pc) == f"mov w0, #{block_id:#x}"
            and op(image, pc + 4) == f"mov w2, #{size:#x}",
            label + " descriptor",
        )
        call = next(
            addr
            for addr in range(pc + 8, pc + 0x18, 4)
            if op(image, addr) == "blraaz x8"
        )
        # Both layouts use an ADRP/ADD for the exact label's success message.
        text = referenced_string(image, log - 8, log)
        check(f"set {label} data succeeded" in text, label + " label")
        result[label] = {
            "dispatch_id": block_id,
            "descriptor_bytes": size,
            "instructions": sites(image, [pc, pc + 4, call, log - 8, log]),
        }
    return result


def m5(image, ctrl, validity, writers, parsers):
    [(start, vector, program)] = blms(image)
    arm = list(decode(image, "arm", 0, 0x10000, start, region=(ctrl, ctrl + 4)))
    check(
        tuple(pc for pc, mnemonic, *_ in arm if mnemonic == "str") == writers,
        "A64 writes",
    )
    thumb = micro(start, vector, program, ctrl)
    bits = thumb["bit_at_store"].values()
    check(sorted(bits) == [7, 10, 12, 12, 12, 16, 21, 21, 21, 22, 22], "M3 bits")
    read_modify, install, crosstalk = writers
    options = {
        hex(crosstalk - 0x68): referenced_string(
            image, crosstalk - 0x70, crosstalk - 0x68
        ),
        hex(crosstalk - 0x40): referenced_string(
            image, crosstalk - 0x44, crosstalk - 0x40
        ),
    }
    check(
        list(options.values())
        == ["iomfb_blm_row_x_talk_enable", "iomfb_blm_single_phase_mode_disable"],
        "row crosstalk inputs",
    )
    expected = {
        validity: "ldrb w8, [x0, #0x1d0]",
        validity + 0x24: "mov w11, #0x34",
        validity + 0x28: "mul w11, w8, w11",
        validity + 0x38: "add w10, w11, w8, lsl #3",
        validity + 0x3C: "mov w11, #0x1000",
        validity + 0x40: "movk w11, #1, lsl #16",
        validity + 0x44: "orr w10, w10, w11",
        validity + 0x48: "orr w21, w10, w9",
        read_modify - 0x2C: "ldr w19, [x9, w8, uxtw]",
        read_modify - 0x14: "bfi w19, w8, #6, #1",
        install - 0x24: "mov w9, #0x17bc",
        install - 0x20: "movk w9, #0x11, lsl #16",
        install - 0x1C: "and w21, w21, w9",
        install - 0x14: "bfi w21, w8, #6, #1",
        crosstalk - 0x60: "ldr w20, [x9, w8, uxtw]",
        crosstalk - 0x1C: "and w9, w20, #0xff9fffff",
        crosstalk - 0x14: "orr w9, w9, w8, lsl #21",
        crosstalk - 0x10: "orr w2, w9, w8, lsl #22",
    }
    for addr, instruction in expected.items():
        check(op(image, addr) == instruction, f"{addr:#x}: {instruction}")
    return {
        "stream_offset": hex(ctrl),
        "A64_scan_file_offsets": [hex(0x10000), hex(start)],
        "A64_references": {hex(addr): mnemonic for addr, mnemonic, *_ in arm},
        "A64_instructions": sites(image, sorted([*expected, *writers])),
        "A64_crosstalk_options": options,
        "M3": {**thumb, "bytes": len(program), "code_offset": hex(vector)},
        "parser": dispatch(image, parsers, 47),
    }


def panel_assets(image):
    devices = (
        "j704ap",
        "j716cap",
        "j716sap",
        "k114cap",
        "k114sap",
        "k116cap",
        "k116sap",
    )
    digests = {}
    assets = {}
    for identity in plistlib.loads(image)["BuildIdentities"]:
        info, entries = identity["Info"], identity["Manifest"]
        board = info["DeviceClass"]
        if board in devices and info["Variant"] == "Customer Erase Install (IPSW)":
            digests[board] = {
                key: entry["Digest"].hex()
                for key, entry in entries.items()
                if key in ("DCP", "Ap,DCP2")
            }
            assets[board] = {
                key: entry["Info"]["Path"]
                for key, entry in entries.items()
                if key.startswith("Baobab,") or key == "Ap,DisplayVendorCalibration"
            }
    check(set(digests) == set(devices), "restore identities")
    t605x = digests["j716cap"]
    check(
        set(t605x) == {"DCP", "Ap,DCP2"}
        and all(digests[board] == t605x for board in devices[1:])
        and digests["j704ap"] != t605x,
        "same DCP across distinct panel types",
    )
    check(
        all(
            assets[board]["Baobab,TCON"].startswith("Firmware/DP855/")
            for board in devices[:3]
        )
        and all(
            assets[board]["Baobab,DisplayController0"].startswith("Firmware/ixora/")
            for board in devices[3:]
        ),
        "different packaged panel controllers",
    )
    return {"DCP_digests": digests, "panel_assets": assets}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument(
        "--images",
        nargs=2,
        type=Path,
        metavar=("MAC_BUNDLES", "MANIFEST_AND_EXTERNAL"),
        help="directories with decoded Mac DCP bundles and pinned external inputs",
    )
    inputs.add_argument("--apple", action="store_true", help="fetch pinned ZIP members")
    args = parser.parse_args()
    source_dir = Path(__file__).resolve().parent
    mac = json.loads((source_dir / "pza_sources.json").read_text())
    external = json.loads((source_dir / "pza_external_sources.json").read_text())
    result = {}
    for name, spec in M5_CASES.items():
        image = (
            (args.images[0] / name).read_bytes() if args.images else fetch(mac[name])
        )
        check(sha(image) == mac[name]["sha256"], name)
        result[name] = m5(image, *spec)

    images = {}
    for name in (MANIFEST, *EXTERNAL):
        spec = external[name]
        raw = (
            (args.images[1] / name).read_bytes() if args.images else apple_member(spec)
        )
        if sha(raw) != spec["sha256"]:
            check(sha(raw) == spec["raw_sha256"], "raw " + name)
            raw = normalized(raw)
        check(sha(raw) == spec["sha256"], name)
        images[name] = raw
    result["26C62_restore_identities"] = panel_assets(images[MANIFEST])
    image = images[EXTERNAL[0]]
    check(image == images[EXTERNAL[1]], "T8150 images differ")
    markers = (b"PZA LUT", b"BLMPipeline.c", b"PCC2DBlm_v5")
    check(
        not any(term in image for term in markers) and not list(blms(image)),
        "T8150 markers",
    )
    result["T8150_23D8128"] = {
        "images": EXTERNAL,
        "sha256": sha(image),
        "absent_literals": [term.decode() for term in markers],
        "parser": dispatch(image, ((0x2067C4, 0x2067F4), (0x206CAC, 0x206CD4)), 46),
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
