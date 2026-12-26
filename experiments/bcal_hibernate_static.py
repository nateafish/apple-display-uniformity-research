"""26D5036l J604: reconstruct normal display service registrations during hibernation.

Only read the on-disk, staged kernel collection. Addresses in this file are
unslid vmaddrs minus KC. No calls to IOKit, the loader or the running kernel.
"""
import ctypes as ct
import hashlib
import json
import struct
from pathlib import Path

from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs

KC = 0xFFFFFE0000000000
BASE = 0x7004000
DIGEST = "2ba4969bf5e4f176a2ad6c29c8953466e3356a677ec08cca2dbe28fec2b416fc"
BUNDLES = {"AppleDCP", "AppleMobileDispH16G-DCP", "IOMobileGraphicsFamily-DCP",
           "IOMobileGraphicsFamily", "kernel"}
MD = Cs(CS_ARCH_ARM64, CS_MODE_ARM)


def boot_image():
    matches = list(Path("/System/Volumes/Preboot").glob(
        "*/boot/*/System/Library/Caches/com.apple.kernelcaches/kernelcache"))
    assert len(matches) == 1, "Need one local 26D5036l boot collection"
    raw = matches[0].read_bytes()
    a = raw.index(b"bvx2")
    b = raw.rindex(b"bvx$") + 4
    assert 0 < a < 256 and b > a and raw[20:24] == b"IM4P"
    out = ct.create_string_buffer(160 * 1024 * 1024)
    dec = ct.CDLL("/usr/lib/libcompression.dylib").compression_decode_buffer
    dec.restype = ct.c_size_t
    dec.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_int]
    n = dec(out, len(out), raw[a:b], b-a, None, 0x801)
    assert 0 < n < len(out)
    image = out[:n]
    assert hashlib.sha256(image).hexdigest() == DIGEST, "Different kernelcache"
    return image


def commands(d, base):
    assert d[base:base+4] == b"\xcf\xfa\xed\xfe"
    q = base + 32
    count = struct.unpack_from("<I", d, base+16)[0]
    assert count < 16000
    for _ in range(count):
        t, n = struct.unpack_from("<II", d, q)
        assert n >= 8
        yield t, q, n
        q += n


def inspect(d):
    files, symbols, regions = {}, {}, []
    for t, q, n in commands(d, 0):
        if t == 0x80000035:  # LC_FILESET_ENTRY
            _, off, k = struct.unpack_from("<QQI", d, q+8)
            name = d[q+k:q+n].split(b"\0")[0].decode().split(".")[-1]
            if name in BUNDLES:
                assert name not in files
                files[name] = off
    assert files.keys() == BUNDLES
    for name, base in files.items():
        for t, q, _ in commands(d, base):
            if t == 0x19 and name != "kernel":
                seg, start, size, off = struct.unpack_from("<16sQQQ", d, q+8)
                if seg.rstrip(b"\0") == b"__TEXT_EXEC":
                    assert start - KC - BASE == off
                    regions.append((start-KC, start-KC+size))
            if t == 2:
                table, cnt, strs, ss = struct.unpack_from("<IIII", d, q+8)
                for p in range(table, table+16*cnt, 16):
                    off, _, _, _, value = struct.unpack_from("<IBBHQ", d, p)
                    assert off < ss
                    if value and off:
                        symbols[value-KC] = d[strs+off:d.index(b"\0", strs+off)].decode(
                            "utf-8", "replace")
    assert len(regions) == 4
    return symbols, regions


def verify(d, pairs):
    for p, expected in pairs.items():
        _, _, op, args = next(MD.disasm_lite(d[p-BASE:p-BASE+4], p))
        actual = (op+" "+args).strip()
        assert actual == expected, (hex(p), actual)


def pointer(d, address, target, tag=None):
    raw = struct.unpack_from("<Q", d, address-BASE)[0]
    assert BASE + (raw & 0x3fffffff) == target, hex(address)
    if tag is not None:
        assert raw >> 63 and (raw >> 32) & 65535 == tag, hex(address)


def stub(d, pc, target):
    # Decode the import's adrp/add pair. Follow the fileset fixup statically.
    a, b = struct.unpack_from("<II", d, pc-BASE)
    assert a & 0x9f00001f == 0x90000011 and b & 0xffc003ff == 0x91000231
    delta = ((((a >> 5 & 0x7ffff) << 2) | (a >> 29 & 3)) ^ 0x100000) - 0x100000
    slot = (pc & ~4095) + delta * 4096 + ((b >> 10) & 4095)
    pointer(d, slot, target)


def references(d, regions):
    by_tag = {0xd106: [], 0x6489: [], 0x5b12: []}
    direct = {0x9B289F0: [], 0xAE77F1C: [], 0xAEB0FC4: [], 0x9B28A98: []}
    for lo, hi in regions:
        for p in range(lo, hi, 4):
            w = struct.unpack_from("<I", d, p-BASE)[0]
            if w & 0xffe00000 == 0xf2e00000 and (tag := w >> 5 & 65535) in by_tag:
                by_tag[tag].append(p)
            if w & 0x7c000000 == 0x14000000:
                dest = p + 4 * (((w & 0x3ffffff) ^ 0x2000000) - 0x2000000)
                if dest in direct:
                    direct[dest].append(p)
    assert by_tag == {0xd106: [0x9B2950C], 0x6489: [0x9B29574], 0x5b12: [0xAE64BBC]}
    assert direct == {0x9B289F0: [], 0xAE77F1C: [], 0xAEB0FC4: [], 0x9B28A98: [0x9B3C134]}


def dispatch(d, symbols):
    for a, fragment in {
        0x9B29468: "UnifiedPipeline213setPowerState", 0x9B29590: "16preSetPowerState",
        0x9B296A8: "17postSetPowerState", 0x9B2B24C: "is_waking_from_hibernate",
        0x9B28250: "UnifiedPipeline25start", 0x9B28B98: "UnifiedPipeline24stop",
        0x9B289F0: "18trigger_fdr_loader", 0x9B28A98: "23trigger_user_cal_loader",
        0x9B3C100: "D103_callback", 0x9B1644C: "pipe_is_dispext",
        0xAE63380: "get_system_hibernate_state", 0xCDED278: "gIOHibernateStateKey",
        0xAE63F88: "IOMobileFramebufferAP5start", 0xAE652A4: "IOMobileFramebufferAP4stop",
        0xAE8748C: "DCPPowerManager5start", 0xAE8636C: "DCPLink5start",
        0xC513530: "getPMRootDomain", 0x7F85B80: "OSData9metaClass",
        0xC46BB60: "safeMetaCast", 0xC474514: "getLength", 0xC474284: "getBytesNoCopy",
        0xC4F1D08: "getPropertyEPK8OSSymbol", 0xC4F21CC: "setPropertyEPKcb",
        0xC4F1DBC: "removePropertyEPKc", 0xC5025B0: "registerServiceEj", 0xBCC1BF0: "_strncmp"
    }.items():
        assert fragment in symbols[a], (hex(a), symbols[a])
    for p, t in [(0x9B4013C, 0xAE63380), (0xAE8EE44, 0xC513530), (0xAE8E824, 0xC46BB60),
                 (0x9B4034C, 0xAE8748C), (0x9B404CC, 0xAE8636C), (0x9B408BC, 0xBCC1BF0)]:
        stub(d, p, t)
    pointer(d, 0x862C410, 0x7F85B80)
    pointer(d, 0x7F41880, 0xC4F1D08, 0x82EB)
    pointer(d, 0x7F2D7F0, 0xC474514, 0xBB9B)
    pointer(d, 0x7F2D828, 0xC474284, 0xD240)
    pointer(d, 0x827F748, 0x8628470)
    pointer(d, 0x8279860, 0x9B1656C, 0x7C6B)
    for vt, cls in [(0x827A588, "UnifiedPipeline2"), (0x827B6E8, "AppleCLCD2"),
                    (0x827C888, "IOMobileFramebufferShim"), (0x8628470, "IOMobileFramebufferAP")]:
        assert symbols[vt].startswith("__ZTV") and cls in symbols[vt]
        v = vt + 16
        ap = cls == "IOMobileFramebufferAP"
        shim = cls == "IOMobileFramebufferShim"
        pointer(d, v+0x298, 0xC4F21CC, 0x122E)
        pointer(d, v+0x2C0, 0xC4F1DBC, 0x1262)
        pointer(d, v+0x5E0, 0xC5025B0, 0x7D59)
        pointer(d, v+0x5F0, 0xAE63F88 if ap else (0x9B2E274 if shim else 0x9B28250), 0x3C68)
        pointer(d, v+0x5F8, 0xAE652A4 if ap else 0x9B28B98, 0xB085)
        pointer(d, v+0x818, 0xAE69FD0 if ap else (0x9B35EA0 if shim else 0x9B29468), 0x699E)
        pointer(d, v+0xDE8, 0xAE77F1C if ap else 0x9B289F0, 0x5B12)
        if not ap:
            pointer(d, v+0xFA8, 0x9B29590, 0xD106)
            pointer(d, v+0xFB0, 0x9B296A8, 0x6489)

def paths(d):
    # PM root property, four-byte OSData, and named comparison for wake.
    verify(d, {
        0xAE63394: "bl #0xae8ee44", 0xAE63398: "adrp x8, #0xcded000",
        0xAE6339C: "ldr x1, [x8, #0x278]", 0xAE633B0: "mov x17, #0x2c8",
        0xAE633BC: "movk x16, #0x82eb, lsl #48", 0xAE633C0: "blraa x8, x16",
        0xAE633C4: "adrp x8, #0x862c000", 0xAE633C8: "ldr x8, [x8, #0x410]",
        0xAE633D0: "bl #0xae8e824", 0xAE633D4: "cbz x0, #0xae6343c", 0xAE633EC: "mov x17, #0x160",
        0xAE633F8: "movk x16, #0xbb9b, lsl #48", 0xAE63400: "cmp w0, #4",
        0xAE63404: "b.ne #0xae63438", 0xAE63418: "mov x17, #0x198",
        0xAE63428: "movk x16, #0xd240, lsl #48", 0xAE63430: "ldr w0, [x0]", 0xAE63438: "mov w0, #0",
        0x9B2B25C: "bl #0x9b4013c", 0x9B2B260: "cmp w0, #2", 0x9B2B264: "cset w0, eq",
    })
    # Shim delegates to the pipeline. The same service pointer crosses both hooks.
    verify(d, {
        0x9B35EC0: "mov x19, x2", 0x9B35F18: "bl #0x9b29468", 0x9B35F50: "bl #0x9b29468",
        0x9B35F6C: "mov x2, x19", 0x9B35F94: "b #0x9b29468", 0x9B29484: "mov x19, x2",
        0x9B294F4: "ldr x9, [x16, #0xfa8]", 0x9B29504: "mov x2, x19",
        0x9B2950C: "movk x17, #0xd106, lsl #48", 0x9B29510: "blraa x9, x17",
        0x9B29514: "cbnz w0, #0x9b2957c", 0x9B2951C: "tbnz w8, #0, #0x9b2957c",
        0x9B29524: "ldr x8, [x8, #0x748]", 0x9B2952C: "ldr x8, [x8, #0x828]",
        0x9B29544: "blraa x8, x17", 0x9B29548: "cbnz w0, #0x9b2957c", 0x9B2955C: "mov x17, #0xfb0",
        0x9B29570: "mov x2, x19", 0x9B29574: "movk x16, #0x6489, lsl #48",
        0x9B29578: "blraa x8, x16",
    })
    # Wake & re-start. AP::start samples the PM state a second time.
    verify(d, {
        0x9B295B8: "cbz x2, #0x9b295d4", 0x9B295BC: "mov w8, #0x8418", 0x9B295C0: "add x8, x20, x8",
        0x9B295C4: "ldr x8, [x8]", 0x9B295C8: "cmp x2, x8", 0x9B295CC: "cset w23, ne",
        0x9B295D4: "mov w23, #0", 0x9B2960C: "cbz w23, #0x9b2964c", 0x9B29614: "bl #0x9b4013c",
        0x9B29618: "cmp w0, #2", 0x9B2961C: "b.ne #0x9b2964c", 0x9B29620: "ldr x1, [x20, #0x198]",
        0x9B29634: "mov x17, #0x5f0", 0x9B29644: "movk x16, #0x3c68, lsl #48",
        0x9B29648: "blraa x8, x16", 0x9B2E298: "bl #0x9b28250", 0x9B284A4: "bl #0x9b4034c",
        0x9B28568: "bl #0x9b404cc", 0x9B28628: "adrp x8, #0x827f000",
        0x9B2862C: "ldr x8, [x8, #0x748]", 0x9B28634: "ldr x8, [x8, #0x600]",
        0x9B28644: "movk x17, #0x3c68, lsl #48", 0x9B28648: "blraa x8, x17",
        0xAE64B98: "bl #0xae63380", 0xAE64B9C: "cmp w0, #2", 0xAE64BA0: "b.ne #0xae64bc4",
        0xAE64BAC: "mov x17, #0xde8", 0xAE64BBC: "movk x16, #0x5b12, lsl #48",
        0xAE64BC0: "blraa x8, x16", 0xAE64BEC: "mov x17, #0x5e0", 0xAE64BFC: "mov w1, #0",
        0xAE64C00: "movk x16, #0x7d59, lsl #48", 0xAE64C04: "blraa x8, x16", 0xAE77F20: "ret",
    })
    # Non-external check, Boolean launch request, and separate user calibration event.
    verify(d, {
        0x9B28A08: "mov w8, #0x84a8", 0x9B28A0C: "add x8, x0, x8", 0x9B28A10: "ldr x0, [x8]",
        0x9B28A14: "ldr x16, [x0, #0x10]!", 0x9B28A24: "ldr x8, [x16, #0xe0]!",
        0x9B28A28: "movk x16, #0x7c6b, lsl #48", 0x9B28A2C: "blraa x8, x16",
        0x9B28A30: "tbz w0, #0, #0x9b28a40", 0x9B28A3C: "retab", 0x9B28A50: "mov x17, #0x298",
        0x9B28A60: "adrp x1, #0x76a2000", 0x9B28A64: "add x1, x1, #0xdde", 0x9B28A70: "mov w2, #1",
        0x9B28A90: "movk x17, #0x122e, lsl #48", 0x9B28A94: "braa x16, x17",
        0x9B16520: "cbz w0, #0x9b16540", 0x9B16524: "ldr w2, [sp, #0xc]",
        0x9B16528: "adrp x1, #0x76a1000", 0x9B1652C: "add x1, x1, #0xc68",
        0x9B16534: "bl #0x9b408bc", 0x9B16538: "cmp w0, #0", 0x9B1653C: "cset w0, eq",
        0x9B16570: "sub x0, x0, #0x10", 0x9B16574: "b #0x9b1644c", 0x9B3C134: "bl #0x9b28a98",
        0x9B28AEC: "movk x16, #0x7c6b, lsl #48", 0x9B28AF4: "tbz w0, #0, #0x9b28b08",
        0x9B28B18: "mov x17, #0x298", 0x9B28B24: "adrp x1, #0x76a2000",
        0x9B28B28: "add x1, x1, #0xe1d", 0x9B28B30: "mov w2, #1",
        0x9B28B34: "movk x16, #0x122e, lsl #48", 0x9B28B38: "blraa x8, x16",
        0x9B28B64: "ldr x16, [x16, #0x5e0]", 0x9B28B90: "movk x17, #0x7d59, lsl #48",
        0x9B28B94: "braa x16, x17",
    })
    # Hibernate-side stop and removal of the normal launch property.
    verify(d, {
        0x9B296CC: "mov x21, x2", 0x9B296D8: "add x23, x0, #8, lsl #12",
        0x9B296DC: "cbz x2, #0x9b296f0", 0x9B296E0: "ldr x8, [x23, #0x418]",
        0x9B296E4: "cmp x21, x8", 0x9B296E8: "cset w24, ne", 0x9B296F0: "mov w24, #0",
        0x9B297C8: "cbz w24, #0x9b29808", 0x9B297D0: "bl #0x9b4013c", 0x9B297D4: "cmp w0, #1",
        0x9B297D8: "b.ne #0x9b29808", 0x9B297DC: "ldr x1, [x19, #0x198]",
        0x9B297F0: "mov x17, #0x5f8", 0x9B29800: "movk x16, #0xb085, lsl #48",
        0x9B29804: "blraa x8, x16", 0x9B28C4C: "adrp x8, #0x827f000",
        0x9B28C50: "ldr x8, [x8, #0x748]", 0x9B28C58: "ldr x16, [x8, #0x608]",
        0x9B28C84: "movk x17, #0xb085, lsl #48", 0x9B28C88: "braa x16, x17",
        0xAE65310: "mov x17, #0x2c0", 0xAE6531C: "adrp x1, #0x7b09000",
        0xAE65320: "add x1, x1, #0xe61", 0xAE65328: "movk x16, #0x1262, lsl #48",
        0xAE6532C: "blraa x8, x16",
    })
    for addr, key in [(0x76A2DDE, b"IOMFBLaunchFDR"), (0x7B09E61, b"IOMFBLaunchFDR"),
                      (0x76A2E1D, b"IOMFBLaunchFDRUserCal"), (0x76A1C68, b"ext-display-subsystem")]:
        assert d.startswith(key + b"\0", addr-BASE)


def audit():
    d = boot_image()
    symbols, regions = inspect(d)
    dispatch(d, symbols)
    paths(d)
    references(d, regions)
    return {"static": "26D5036l", "driver_texts": len(regions),
            "ap_start_trigger_tag_sites": 1, "pre_start_pm_state": 2,
            "post_stop_pm_state": 1, "user_cal_direct_caller": "D103",
            "launch_request": "IOMFBLaunchFDR", "runtime_adoption": None}


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
