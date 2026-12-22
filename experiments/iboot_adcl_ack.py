"""Check the J604 command 31 acknowledgement and visible boot records."""

import argparse
import datetime as dt
import hashlib
import json
import re
import struct
import subprocess

from bcal_direction import dcp_file
from factory_bcal import check, registry
from lac_read import validate
from pza_display_m3 import scan
from pza_lec_register_definitions import occurrences
from pza_m3 import image, sites
from pza_provider_route import instructions
from pza_switch_paths import TEXT, TH


def check_ack(dcp):
    iboot = dcp_file(
        "*/boot/*/usr/standalone/firmware/iBoot.img4",
        expected_size=3108104,
        macho=False,
    )
    check(
        hashlib.sha256(iboot).hexdigest()
        == "f65c3531c4ebd077727b7fd64da6044c41eff2e55f4b4b69d46d58492dffbeac",
        "unsupported iBoot",
    )
    instructions(iboot, {
        0x1978D0: "bl #0xffef0",
        0x198C60: "bl #0xffef0",
        0xFFFC4: "mov w8, #0x1f",
        0x100028: "bl #0x1013a8",
        0x100044: "mov w0, #1",
        0x100048: "cbnz w21, #0x100074",
        0x13FDC4: "str w10, [x9]",
        0x13FECC: "stp w20, w19, [x23, #0x10]",
        0x13FF04: "mov w0, #0x37",
        0x334A0: "mov w0, #1",
        0x334F0: "mov w8, #0x10",
        0x33524: "bl #0x117e78",
    })
    instructions(dcp, {
        0x339674: "bl #0x339a8c",
        0x339AE4: "str xzr, [x21]",
        0x339BFC: "bl #0x1af090",
        0x339C10: "csel w19, wzr, w19, ne",
        0x3397CC: "mov w22, w0",
        0x3391D4: "mov w2, w22",
        0x1AFA34: "cbz x0, #0x1afd9c",
        0x1AFA88: "blraa x9, x16",
        0x1AFAD0: "b #0x1afe90",
        0x1AFDE4: "b #0x1afe90",
        0x1B0048: "mov w0, wzr",
        0x1AF1EC: "cset w0, eq",
        0x2FF9D0: "strb w20, [x22]",
    })
    check(dcp[0x825A24:].startswith(b"%s: Could not map ADCL"), "mapping diagnostic")


def check_read_requests(dcp):
    # Match each handler's slot and type tag to the ADCL receiver's table.
    for slot, tag, target in (
        (0x50, 0x1274, 0x28A194),
        (0xB8, 0x6864, 0x289F18),
        (0xC0, 0x32B6, 0x289EC4),
        (0x190, 0x6629, 0x27D938),
    ):
        entry, = struct.unpack_from("<Q", dcp, 0x8A2E00 + slot)
        check(entry & 0xFFFFFFFFFFFF == (tag << 32) | target, f"display slot {slot:#x}")
    instructions(dcp, {
        0x33ADE8: "bl #0x1b1ec4",
        0x33B1B0: "bl #0x1b23a4",
        0x33B3A4: "bl #0x1b241c",
        0x27D98C: "bl #0x1dda70",
        0x27D998: "bl #0x1abf90",
        0x27D9A4: "bl #0x1ac064",
        0x297188: "bl #0x275588",
        0x297284: "bl #0x2753a8",
        0x27542C: "mov w2, wzr",
        0x275480: "bl #0x1dca04",
        0x275628: "mov w2, #3",
        0x275640: "bl #0x1dca04",
        0x1DCA58: "bl #0x1dc880",
        0x2CFAAC: "add x16, x16, #0xd60",
        0x2CFAA0: "mov w8, #0x2f",
        0x2CFADC: "bl #0x1a3658",
        0x2CFAE0: "mov w1, #1",
        0x2CFB1C: "stp xzr, x16, [x21, #0x40]",
        0x2CFB20: "stp xzr, xzr, [x21, #0x50]",
    })


def scalar_refs(firmware):
    dcp = firmware[4096:]
    instructions(dcp, {
        0x2C8318: "mov w10, #0x3624",
        0x2C832C: "str w10, [x8, w9, uxtw]",
        0x2C8F0C: "mov w22, #0x42c4",
        0x2C8F10: "movk w22, #0x6b, lsl #16",
        0x2C8F20: "str w2, [x8, w9, uxtw]",
    })
    literals = {}
    for addr in (0x6B42C4, 0x406B42C4, 0x3086B42C4, 0x3096B42C4, 0x406B4010):
        size = 4 if addr < 2**32 else 8
        literals[hex(addr)] = [hex(pos) for pos in occurrences(dcp, addr.to_bytes(size, "little"))]
    a64 = [
        hex(i * 4)
        for i, (word,) in enumerate(struct.iter_unpack("<I", dcp[:TEXT]))
        if word & 0x7FFFFFE0 == 0x52800000 | (0x42C4 << 5)
    ]
    blm = image(firmware)
    lcd, _ = scan(firmware)
    thumb = {}
    for name, blob, start in (("blm", blm, 0x3D4), ("lcd", lcd, 0x3E0)):
        refs = []
        for offset in range(start, len(blob) - 3, 2):
            if struct.unpack_from("<H", blob, offset)[0] != 0xF244:
                continue
            addr = 0x100000 + offset
            insn = next(TH.disasm_lite(blob[offset:offset + 4], addr), None)
            if insn and insn[2] == "movw" and insn[3].endswith(", #0x42c4"):
                refs.append(hex(addr))
        thumb[name] = refs
    return {
        "literal_offsets": literals,
        "a64_mov_low16_at": a64,
        "thumb_movw_low16_at": thumb,
        "blm_thumb_control_reference_count": len(sites(blm)),
    }


def boot_records():
    records = {}
    for node, key in (("options", "boot-breadcrumbs"), ("chosen", "iboot-handoff")):
        entry, = registry("-p", "IODeviceTree", "-r", "-d", "1", "-n", node)
        data = entry.get(key)
        if isinstance(data, bytes):
            markers = (b"BTDR", b"RDTB", b">DHH", b"<DHH", b">DDI", b"<DDI", b"DONE", b"COMMIT")
            records[key] = {
                "length": len(data),
                "markers": [marker.decode() for marker in markers if marker in data],
            }

    # Count known messages only. Never emit message bodies or device identifiers.
    terms = (
        "setLongResourceRequest", "dcp_resource_set", "DCPIbootInterface.cpp",
        "Could not map ADCL", "ADCL blob parsing", "IOMFB_FDR_Loader",
    )
    stats = dict.fromkeys(terms, 0)
    predicate = 'process != "log" AND (' + " OR ".join(
        "eventMessage CONTAINS[c] " + json.dumps(term) for term in terms
    ) + ")"
    boot_time = subprocess.check_output(["/usr/sbin/sysctl", "-n", "kern.boottime"], text=True)
    match = re.search(r"\bsec\s*=\s*(\d+)", boot_time)
    check(match, "unavailable boot epoch")
    boot = int(match[1])
    fmt = "%Y-%m-%d %H:%M:%S"
    start = dt.datetime.fromtimestamp(boot)
    end = min(start + dt.timedelta(minutes=30), dt.datetime.now())
    result = subprocess.run(
        ["/usr/bin/log", "show", "--info", "--debug", "--style", "ndjson",
         "--start", start.strftime(fmt), "--end", end.strftime(fmt), "--predicate", predicate],
        capture_output=True, check=True, text=True, timeout=40,
    )
    malformed = 0
    for row in result.stdout.splitlines():
        if not row.startswith("{"):
            continue
        try:
            event = json.loads(row)
        except ValueError:
            malformed += 1
            continue
        if (event.get("processImagePath") or "").rsplit("/", 1)[-1] == "log":
            continue
        message = (event.get("eventMessage") or "").lower()
        for term in terms:
            stats[term] += term.lower() in message
    return {"device_tree": records, "log_matches": stats, "malformed_records": malformed}


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--live", action="store_true", help="count boot records from this boot")
    live = args.parse_args().live
    firmware = validate()
    dcp = firmware[4096:]
    check_ack(dcp)
    check_read_requests(dcp)
    report = {
        "build": "26D5036g",
        "ack_anchors_checked": True,
        "read_request_anchors_checked": True,
        "scalar": scalar_refs(firmware),
    }
    if live:
        report["live"] = boot_records()
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
