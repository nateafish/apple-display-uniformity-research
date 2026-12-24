"""Verify the J604 powertrace host record layout without calling diagnostics."""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs

HOST_SITES = {
    0x1FD8: "cmp w0, #0xd6",
    0x1FE4: "add x8, x8, #0x598",
    0xCA34: "mov w1, #0x86",
    0xCA54: "mov w1, #0x87",
    0xCF5C: "add x11, x19, x8, lsl #5",
    0xCF74: "str w10, [x12]",
    0xCF8C: "add x10, x20, x8, lsl #5",
    0xCFA4: "str wzr, [x11]",
    0xCB28: "ldrb w26, [x23, #9]",
    0xCB2C: "ldr x22, [x23]",
    0xCB30: "ldrh w24, [x23, #0xa]",
    0xCB3C: "ldr w8, [x23, #0xc]",
    0xCB40: "ldrb w9, [x23, #8]",
    0xCB54: "ldr x10, [x23, #0x10]",
    0xCB7C: "ldp x10, x11, [x23, #0x10]",
    0xCB9C: "ldp w10, w11, [x23, #0x10]",
}
AP_SITES = {
    0xAE66680: "cmp w2, #0x87",
    0xAE6669C: "mov x17, #0xbd0",
    0x9B2B758: "mov x17, #0x678",
    0x9B15E30: "and w8, w0, #0x3ff",
    0x9B15E34: "mov w9, #0x1bb8",
    0x9B15E3C: "add x25, x9, x8, lsl #5",
    0x9B15E4C: "strh w24, [x25, #0xa]",
    0x9B15E50: "stp w0, w23, [x25, #0xc]",
    0x9B15ECC: "cmp x8, #8, lsl #12",
    0x9B15ED4: "mov w8, #0x1bb8",
    0x9B15EF4: "bl #0x9b4080c",
    0xAE98C24: "mov x17, #0xa78",
    0xAE66978: "mov x17, #0xd48",
    0xAE7C5C0: "mov w1, #0x3934",
    0xAE7C5C4: "movk w1, #0x4134, lsl #16",
}
DCP_SITES = {
    0x1F1A38: "add x16, x16, #0x650",
    0x26A244: "mov w8, #0x86",
    0x26A264: "str w8, [x0, #0x1c]",
    0x26A2BC: "add x16, x16, #0x4e8",
    0x26A2C4: "stp x16, xzr, [x21, #0x50]",
    0x26A2CC: "bl #0x1dc618",
    0x26A50C: "adrp x9, #0xb3b000",
    0x26A510: "add x9, x9, #0xa18",
    0x26A51C: "add x9, x9, #0x37, lsl #12",
    0x26A520: "add x2, x9, #0xc00",
    0x26A53C: "bl #0x1aa544",
    0x2ABFB8: "mov w10, #0x1be0",
    0x2ABFC8: "adrp x10, #0xb3b000",
    0x2ABFCC: "add x10, x10, #0xa18",
    0x2ABFD4: "add x19, x10, x8, lsl #5",
    0x2ABFF4: "strh w20, [x19, #0xa]",
    0x2807BC: "mov w0, #0x9c",
    0x2807C0: "bl #0x2abf58",
    0x2807D4: "stp x20, x8, [x0, #0x10]",
    0x30C040: "mov w0, #0x35",
    0x30C044: "bl #0x2abf58",
    0x30C214: "mov w0, #0x36",
    0x30C218: "bl #0x2abf58",
    0x3329E4: "strb w8, [x10, #0xb8]",
}


def require(condition, label):
    if not condition:
        raise ValueError(label)


def host_records():
    with TemporaryDirectory(prefix="j604-powertrace-") as directory:
        thin = Path(directory) / "IOMFBDiagnose.arm64e"
        subprocess.run(["xcrun", "lipo", "-thin", "arm64e", "/usr/bin/IOMFBDiagnose",
                        "-output", str(thin)], check=True)
        image = thin.read_bytes()
    pinned = "c35ac02f3b1f5c9fe5fc88d4d6738bd5b8c996ce7bea85d0a976f6f6dab82003"
    require(hashlib.sha256(image).hexdigest() == pinned, "IOMFBDiagnose arm64e build mismatch")
    decoder = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    for offset, expected in HOST_SITES.items():
        instruction = next(decoder.disasm(image[offset:offset + 4], 0x100000000 + offset))
        require(f"{instruction.mnemonic} {instruction.op_str}" == expected, f"host site {offset:#x}")
    labels = []
    for index in range(215):
        pointer, = struct.unpack_from("<Q", image, 0x1C598 + 8 * index)
        offset = pointer & ((1 << 43) - 1)
        require(pointer >> 51 in (0, 1) and 0x124D4 <= offset < 0x1AB38, "event string pointer")
        end = image.index(b"\0", offset, 0x1AB38)
        labels.append(image[offset:end].decode("ascii"))
    return labels


def check_ap():
    from pza_host_observation import kernel_op
    from pza_inputs import at, im, segs

    pinned = "2ba4969bf5e4f176a2ad6c29c8953466e3356a677ec08cca2dbe28fec2b416fc"
    require(hashlib.sha256(im).hexdigest() == pinned, "staged AP build mismatch")
    for address, expected in AP_SITES.items():
        require(kernel_op(address) == expected, f"AP site {address:#x}")
    base = min(address for address, *_ in segs)
    for site, target in {
        0x862E6D0 + 40 * 0x55: 0xAE98BCC,
        0x827A598 + 0xA78: 0xAE6689C,
        0x827A598 + 0xD48: 0xAE7C424,
        0x827A598 + 0xBD0: 0x9B2B734,
        0x827B6F8 + 0xBD0: 0x9B2B734,
        0x827C898 + 0xBD0: 0x9B2B734,
        0x8279070 + 0x670: 0x9B15D7C,
        0x8279070 + 0x678: 0x9B15E88,
    }.items():
        require(((base + at(site, "I")[0]) & 0xFFFFFFFF) == target, f"AP slot {site:#x}")


def check_dcp():
    from bcal_direction import dcp_file
    from pza_boot_inputs import branches
    from pza_timing_override import verify

    image = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    pinned = "2b9a8266d6d3865d407020b47f3f878a4b2b000bcef7cef462d625691ad2aff8"
    require(hashlib.sha256(image).hexdigest() == pinned, "DCP build mismatch")
    dcp = image[4096:]
    branch, = struct.unpack_from("<i", dcp, 0x1F1F48 + 4 * 4)
    require(0x1F16C0 + branch == 0x1F1A34, "A494 dispatch")
    require(struct.unpack_from("<QQ", dcp, 0x86F608) == (0x400000003AF948, 1), "block 134 schema")
    require(struct.unpack_from("<IHH", dcp, 0x3AF948) == (1, 12, 8), "block 134 buffer fields")
    require(struct.unpack_from("<QQ", dcp, 0x86F618) == (0, 0), "no DCP block 135 schema")
    verify(dcp, DCP_SITES)
    call_count = sum(1 for _ in branches(dcp, 0x2ABF58))
    require(call_count == 158, "DCP power event writer calls")
    return call_count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local", action="store_true", help="verify matching staged AP and DCP sites")
    parser.add_argument("--events", action="store_true", help="list host-decoded event names")
    args = parser.parse_args()
    labels = host_records()
    report = {"host_sites": len(HOST_SITES), "event_count": len(labels)}
    if args.local:
        check_ap()
        report["direct_dcp_writer_calls"] = check_dcp()
        report["ap_sites"] = len(AP_SITES)
        report["dcp_sites"] = len(DCP_SITES)
    if args.events:
        report["events"] = dict(enumerate(labels))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
