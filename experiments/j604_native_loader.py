"""J604 26D5036l. Match retained native loader logs to the installed arm64e slice.

Only local files, published booleans and unified logs. Never launch the
loader, open display connections or emit messages, identifiers or wall time.
"""
import collections
import ctypes
import datetime as dt
import hashlib
import json
import plistlib
import re
import subprocess
import uuid

from bcal_adcl_dispatch_static import loader_map
from bcal_boot_order_static import BLM, DIGEST, calls, cfg, dcp_file, mandatory, reachable, slot, verify
from bcal_handoff_static import check as handoff
from bcal_loader_sources_static import audit, literal, slices

# Addresses immediately following the result log call. Distinct from SetBlock.
RESULTS = {0xD4C4: "BCAL", 0xE208: "PSFA", 0xE798: "PSFM",
           0x22A00: "PRC_config", 0x22AF4: "PRC_LUT_success"}
SOURCE = re.compile(r"Num Sources (\d+) Curr\[\s*(\d+)\s*\] ->Source (0x[\da-f]+) keys (0x[\da-f]+)", re.I)
MARKERS = {
    "attach": "start_ios_gated(): created ap services",
    "keep": "set_device_enabled_gated: current state: 1, requested state: 1",
    "off": "set_device_enabled_gated: current state: 1, requested state: 0",
    "on": "set_device_enabled_gated: current state: 0, requested state: 1",
    "quiescing": "quiescing callback", "blm_imem": "load blm m3 imem",
    "blm_en": "blm_en 1", "power_off": "power on -> off", "power_on": "power off -> on",
    "adcl_reload": "reloading adcl", "adcl_parse": "adcl blob parsing",
    "adcl_skip": "adcl already set", "property": "display-data-adcl", "bcal": "set bcal",
}


def display(d):
    handoff(d)
    assert 0x4728 + 0x49 == 0x3A9C + 0xCD5 == 0x4771
    assert d.startswith(b"%s: Driver didn't load in iBoot", 0x829F90)
    verify(d, {
        0x28E688: "bl #0x1ed400", 0x1ED41C: "mov w9, #0x4728",
        0x1ED420: "add x21, x0, x9", 0x1ED430: "strb wzr, [x21, #0x49]",
        0x281798: "mov w8, #0x3a9c", 0x2817A0: "add x22, x0, x8",
        0x281A3C: "bl #0x283144", 0x281A44: "mov w21, w0",
        0x281A74: "cbz w21, #0x281ab8", 0x281A9C: "b #0x282bdc",
        0x281AB4: "cbnz w21, #0x281a78", 0x281AB8: "mov w8, #1", 0x281AC8: "strb w8, [x22, #0xcd5]",
        0x1ED2C8: "mov w9, #0x4771", 0x1ED2D0: "add x20, x0, x9",
        0x1ED2DC: "ldrb w19, [x20]", 0x1ED2F0: "tbz w19, #0, #0x1ed318",
        0x1ED314: "b #0x1ed344", 0x1ED330: "add x3, x3, #0xf90",
        0x1ED340: "bl #0x30938", 0x1ED348: "mov w0, w19",
        0x2999F0: "bl #0x1ed2b4", 0x2999F4: "tbz w0, #0, #0x29a4a8",
        0x29A514: "mov w0, wzr", 0x29A518: "b #0x29a568",
    })
    start = cfg(d, 0x28176C, 0x282C34)
    mandatory(start, 0x28176C, 0x281AC8, 0x2817A0, 0x281A3C, 0x281A44, 0x281AB8)
    assert {p for p, out in start.items() if 0x281AB8 in out} == {0x281A74, 0x281AB4}
    attach = cfg(d, 0x29998C, 0x29A588)
    mandatory(attach, 0x29998C, 0x299FE0, 0x2999F0, 0x2999F4)
    assert not reachable(attach, 0x29A4A8, 0x299FE0)
    # BLM timing events, not an identification of an RTKit power request.
    slot(d, BLM, 0x110, 0x2CA5F0, 0x3A3E)
    slot(d, BLM, 0x108, 0x2CA6A4, 0x79AA)
    assert d.startswith(b"Quiescing callback ", 0x83EC44)
    assert b"set_timings_enabled" in d[0x83EBAC:0x83EC19]
    verify(d, {
        0x3324FC: "ldr x0, [x8, #0x3d98]", 0x332518: "mov x17, #0x110",
        0x332524: "movk x16, #0x3a3e, lsl #48", 0x332528: "blraa x8, x16",
        0x2CA604: "mov x20, x0", 0x2CA614: "cmp w8, #0x11",
        0x2CA620: "mov w19, #1", 0x2CA624: "cmp w8, #0xf",
        0x2CA63C: "add x3, x3, #0xc44", 0x2CA64C: "strb w19, [x20, #0xc1]",
        0x2CA650: "mov w19, wzr", 0x2CA654: "b #0x2ca694",
        0x2CA698: "mov w0, w19", 0x2CA6A0: "retab",
        0x33252C: "cbz w0, #0x3325cc", 0x3325DC: "retab",
        0x2CA70C: "ldrb w8, [x19, #0xc1]", 0x2CA710: "tbnz w8, #0, #0x2ca744",
        0x2CA75C: "mov w2, wzr", 0x2CA760: "bl #0x2cb150",
        0x2CA884: "bl #0x2cb150", 0x2CA8BC: "strb wzr, [x19, #0xc1]",
        0x2CB328: "strb w19, [x20, #0xc0]", 0x2CF3B8: "bl #0x2c8214",
        0x2C8294: "ldrb w8, [x0, #0x1d0]",
    })


def installed():
    assert list(map(tuple, audit()["J604"])) == [(2, 1), (3, 1), (4, 32)]
    arch, b = next(slices())
    assert arch == "arm64e"
    loader_map(b, arch)
    # All direct branches to the three named imports in the matching __text.
    sites, _ = calls(b, [(0x9D0, 0x35C60)], [0x35E40, 0x35E90, 0x35ED0])
    assert sites == {
        0x35E40: [0x1EC8, 0x1F48, 0x1FA4, 0x201C, 0x2090, 0x227C, 0x2B74, 0x33A4, 0x855C, 0x8764],
        0x35E90: [0xCA8, 0x3518, 0x3804, 0x74EC], 0x35ED0: [0x3A24]}
    assert literal(b, 0x45150) == b"NormalModeEnable"
    assert b"display-data-adcl" not in b.lower() and b"dcpexpert" not in b.lower()
    assert b.startswith(b"AppleNVMeEAN\0", 0x38DB5)
    verify(b, {
        0x1EB0: "mov w1, #9", 0x1F3C: "mov w1, #0xb", 0x1F98: "mov w1, #0xa",
        0x200C: "mov w1, #0x1c", 0x2084: "mov w1, #0x1b", 0x2270: "mov w1, #0x1b",
        0x2B64: "mov w1, #0x25", 0x3394: "mov w1, #0x25", 0x8758: "mov w1, #0x24",
        0x853C: "mov x19, x0", 0x8548: "mov x1, x19", 0xD470: "mov w0, #0x2f",
        0x39E4: "adrp x0, #0x38000", 0x39E8: "add x0, x0, #0xdb5",
        0xCA4: "ldr x2, [x8]", 0xCA0: "csel x8, x8, x9, ne",
        **{p: "add x1, x1, #0x140" for p in (0x3514, 0x3800, 0x74E8)},
    })
    assert b.startswith(b"UserCal: powering down", 0x3851C)
    assert b.startswith(b"Num Sources", 0x3854E)
    verify(b, {
        0x1BD8: "bl #0x383c", 0x1C88: "bl #0x383c", 0x34D4: "bl #0x383c",
        0x38AC: "bl #0x36340", 0xD480: "blraaz x8", 0xD498: "cmp w0, #0",
        0xD4B0: "csel x21, x9, x8, ne", 0xD4D0: "mov w19, #1",
        **{pc-4: "bl #0x36310" for pc in RESULTS},
    })
    for pc, name in [(0x3A753, b"BCAL data"), (0x3B282, b"PSFA data"), (0x3B1C9, b"PSFM data"),
                     (0x3EC7B, b"PRC table config"), (0x3ECD8, b"PRC LUTs")]:
        assert b.startswith(b"Parser i: set " + name + b" succeeded", pc), hex(pc)
    # LC_UUID in the verified slice, never printed.
    pos = 32
    for _ in range(int.from_bytes(b[16:20], "little")):
        cmd = int.from_bytes(b[pos:pos+4], "little")
        if cmd == 0x1B:
            return str(uuid.UUID(bytes=b[pos+8:pos+24]))
        pos += int.from_bytes(b[pos+4:pos+8], "little")
    raise ValueError("missing loader UUID")


def stamp(record):
    return dt.datetime.strptime(record["timestamp"], "%Y-%m-%d %H:%M:%S.%f%z")


def ms_per_tick():
    t = (ctypes.c_uint32*2)()
    assert ctypes.CDLL(None).mach_timebase_info(t) == 0 and all(t)
    return t[0]/t[1]/1e6


def summarize(data, image, kernel=b""):
    scale = ms_per_tick()
    groups = {}
    display_events = collections.defaultdict(list)
    first_adcl = {}
    for line in kernel.splitlines():
        a = json.loads(line)
        msg = a.get("eventMessage", "").lower()
        if "dcpext" in msg or not re.search(r"\[dcp0?:", msg):
            continue
        for label, marker in MARKERS.items():
            if marker in msg:
                display_events[a["bootUUID"]].append((a["machTimestamp"], label))
    for line in data.splitlines():
        a = json.loads(line)
        if not a.get("senderImagePath", "").endswith("/IOMFB_FDR_Loader"):
            continue
        if a.get("senderImageUUID", "").lower() != image:
            continue
        if not a.get("bootUUID") or not a.get("processID"):
            raise ValueError("missing boot or process identity")
        key = (a["bootUUID"], a["processID"])
        sources, counts = groups.setdefault(key, ([], collections.Counter()))
        msg = a.get("eventMessage", "")
        if "success adcl:" in msg.lower():
            first_adcl[key] = min(a["machTimestamp"], first_adcl.get(key, a["machTimestamp"]))
        pc = a.get("senderProgramCounter")
        if pc in RESULTS:
            counts[RESULTS[pc]] += 1
        hit = SOURCE.search(msg)
        if hit:
            sources.append([int(x, 0) for x in hit.groups()])
        for label, text in (("ADCL", "success adcl:"), ("EAN_error", "ean read failed"),
                            ("user_power", "usercal: powering"), ("PRC_LUT_ok", "set prc luts succeeded"),
                            ("PRC_config_ok", "set prc table config succeeded"),
                            ("BCAL_text", "bcal"), ("PSFA_text", "psfa"), ("PSFM_text", "psfm")):
            if text in msg.lower():
                counts[label] += 1
    rows = []
    for key, (sources, counts) in groups.items():
        events = sorted(display_events[key[0]])
        if key in first_adcl:
            events = sorted(events + [(first_adcl[key], "loader_ADCL")])
        anchors = [t for t, label in events if label == "attach"]
        rows.append({
            "sources": sources,
            "counts": {k: counts[k] for k in (*RESULTS.values(), "BCAL_text", "PSFA_text",
                        "PSFM_text", "user_power", "ADCL", "EAN_error", "PRC_LUT_ok", "PRC_config_ok")},
            "events_ms_from_first_attach": [[k, round((t-anchors[0])*scale, 3)]
                                            for t, k in events] if anchors else None,
        })
    return {"distinct_boots": len({k[0] for k in groups}), "loader_processes": rows}


def current_panel():
    tree = plistlib.loads(subprocess.check_output(
        ["ioreg", "-a", "-l", "-r", "-n", "IOMobileFramebufferShim"]))
    panel = [x for x in tree if x.get("IOMFBSupports2DBL") is True]
    if len(panel) != 1:
        return "ambiguous"
    def flag(k):
        x = panel[0].get(k)
        return x if type(x) is bool else "not_boolean" if k in panel[0] else "absent"
    return {k: flag(k) for k in ("ADCLLoadAll", "IOMFBLaunchFDRUserCal", "IOMFBLaunchFDR")}


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    display(raw[4096:])
    image = installed()
    cmd = ["/usr/bin/log", "show", "--style", "ndjson", "--info", "--debug", "--last", "3d", "--predicate"]
    data = subprocess.check_output(cmd + ['process == "IOMFB_FDR_Loader"'], timeout=90)
    pred = ('process == "kernel" AND (eventMessage CONTAINS[c] "[DCP:" OR '
            'eventMessage CONTAINS[c] "[DCP0:") AND (' +
            ' OR '.join(f'eventMessage CONTAINS[c] "{s}"' for s in MARKERS.values()) + ')')
    kernel = subprocess.check_output(cmd + [pred], timeout=180)
    print(json.dumps({"current_2DBL_service": current_panel(), **summarize(data, image, kernel)}, indent=2))
