"""Read-only static audit & offline Unicorn replay for J604 IOMFB_FDR_Loader --fs/custom paths.

Target: Mac16,1 (J604 internal display, M4, macOS 27.4 / 26D5036l).
Only inspects on-disk staged boot images (kernelcache, DCP.img4, iBoot.img4,
devicetree.img4) and /usr/bin/IOMFB_FDR_Loader, plus isolated Unicorn RAM replay
with a 100% synthetic plaintext ADCL v3 BCAL buffer.

Does NOT launch /usr/bin/IOMFB_FDR_Loader, call display write APIs, touch NVRAM,
properties, system files, EAN, FDR, or read per-panel factory data / raw logs.
"""
import ctypes as ct
import hashlib
import json
import plistlib
import struct
import subprocess
from pathlib import Path

import unicorn as uc
import unicorn.arm64_const as reg

import bcal_hibernate_static as kernel
from bcal_boot_order_static import DIGEST as DCP_DIGEST, IBOOT_DIGEST, verify as verify_dcp
from bcal_direction import dcp_file
from bcal_loader_sources_static import LOADER, literal, slices, table, word

DT_DIGEST = "5df3b0591d82642e4425ff9754d2082c241ea930ceaf30ac2a4c2100e7358ada"
STACK, HEAP, LIMIT = 0x1F0000, 0x300000, 0x2300000
ARGV, DISPLAY, STREAM, PATHS = 0x110000, 0x120000, 0x130000, 0x114000
PATH_STRINGS = 0x115000
GLOB_NOSORT = 0x20


def cstr(buf, off):
    return buf[off:buf.index(b"\0", off)]


def kc_ptr(img, addr):
    raw = struct.unpack_from("<Q", img, addr - kernel.BASE)[0]
    return 0 if raw == 0 else kernel.BASE + (raw & 0x3FFFFFFF)


def audit_kernelcache():
    img = kernel.boot_image()
    syms, _ = kernel.inspect(img)

    # 1. String presence: ADCLLoadAll appears twice (RTP boot-arg + name);
    # IOMFBCalDataCustomLocation does not appear anywhere in the kernelcache.
    assert img.count(b"ADCLLoadAll") == 2
    assert img.startswith(b"iomfb_RuntimeProperty_ADCLLoadAll\0", 0x7B16E2B - kernel.BASE)
    assert img.startswith(b"ADCLLoadAll\0", 0x7B18830 - kernel.BASE)
    assert b"IOMFBCalDataCustomLocation" not in img
    assert b"IOMFBCalIdxOverride" not in img

    # 2. Symbol & vtable bindings for setProperties / applyProperty / D104 / power / set_block.
    for addr, frag in {
        0x9B35F98: "IOMobileFramebufferShim13setProperties",
        0x9B275C0: "UnifiedPipeline213setProperties",
        0x9B12BBC: "UnifiedPipeline213applyProperty",
        0x9B26690: "UnifiedPipeline220set_boolean_property",
        0x9B3C170: "D104_callback__",
        0x9B27044: "UnifiedPipeline23rpc",
        0x9B309A8: "IOMobileFramebufferShim16setAPIPowerState",
        0x9B34E08: "IOMobileFramebufferShim9set_block",
        0xAE658C8: "IOMobileFramebufferAP13setProperties",
        0xAE66404: "IOMobileFramebufferAP9set_block",
        0xAE6A37C: "IOMobileFramebufferAP16setAPIPowerState",
        0xAE6A458: "IOMobileFramebufferAP13newUserClient",
        0xAE7BFE0: "IOMobileFramebufferAP13set_block_dcp",
        0xAE8689C: "DCPLink3rpc",
        0xAE87B20: "DCPPowerManager23set_kernel_power_assert",
        0xAE92204: "iomfb_parse_boot_argn",
        0xAE961B8: "IOMobileFramebufferUserClient5start",
        0xAE96DC4: "IOMobileFramebufferUserClient20request_power_change",
        0xAE989F8: "IOMobileFramebufferUserClient11s_set_block",
        0xAE9913C: "IOMobileFramebufferUserClient22s_request_power_change",
        0xAEA302C: "IOMobileFramebufferLegacy19parse_RTP_boot_args",
        0xC4F1160: "IORegistryEntry13setProperties",
        0xC60F044: "_PE_parse_boot_argn",
        0xC6114AC: "_PE_i_can_has_debugger",
    }.items():
        assert frag in syms[addr], (hex(addr), syms.get(addr))

    # Vtable slots: Shim/UC setProperties, Shim applyProperty/rpc/setAPIPowerState/set_block.
    kernel.pointer(img, 0x827C888 + 16 + 0x320, 0x9B35F98, 0x7C85)
    kernel.pointer(img, 0x827C888 + 16 + 0xE60, 0x9B12BBC, 0xC66C)
    kernel.pointer(img, 0x827C888 + 16 + 0xAC8, 0x9B309A8)
    kernel.pointer(img, 0x827C888 + 16 + 0xBF0, 0x9B27044)
    kernel.pointer(img, 0x827C888 + 16 + 0xA60, 0x9B34E08)
    kernel.pointer(img, 0x862DB68 + 16 + 0x320, 0xC4F1160, 0x7C85)
    kernel.pointer(img, 0x862DB68 + 16 + 0x5F0, 0xAE961B8, 0x3C68)

    # 3. UnifiedPipeline2::setProperties loops RTP 0..0x14f (skips only 0x138..0x13a, NOT 0x12d=301)
    #    and forwards via applyProperty -> DCPLink::rpc('A352'). No privilege/debugger check.
    kernel.verify(img, {
        0x9B35FB4: "bl #0x9b275c0",
        0x9B27694: "bl #0x9b403dc",       # getRuntimePropertyName
        0x9B276C4: "cmp w24, #0x13a",
        0x9B276CC: "and w8, w24, #0x1fe",
        0x9B276D0: "cmp w8, #0x138",
        0x9B276FC: "bl #0x9b403ec",       # getRuntimePropertyType
        0x9B277C8: "mov x17, #0xe60",
        0x9B277E0: "movk x16, #0xc66c, lsl #48",
        0x9B277E4: "blraa x8, x16",       # applyProperty(301, val)
        0x9B277F4: "cmp w24, #0x150",
        0x9B27818: "movk x17, #0x7c85, lsl #48",
        0x9B2781C: "blraa x8, x17",       # fallback IOMobileFramebufferAP::setProperties
        0x9B12BF0: "mov w1, #0x3532",     # 'A352'
        0x9B12BF4: "movk w1, #0x4133, lsl #16",
        0x9B12C04: "bl #0x9b404bc",       # DCPLink::rpc
        # D104 callback writes boolean property from DCP (used by IOMFBCalDataCustomLocation)
        0x9B3C188: "cmp w3, #0x44",
        0x9B3C20C: "bl #0x9b26690",
        0x9B3C254: "bl #0x9b26690",
        # IORegistryEntry::setProperties (inherited by UserClient) returns kIOReturnUnsupported
        0xC4F1164: "mov w0, #0x2c7",
        0xC4F1168: "movk w0, #0xe000, lsl #16",
        0xC4F116C: "ret",
        # iomfb_parse_boot_argn gated by PE_i_can_has_debugger
        0xAE9222C: "bl #0xaeb2738",
        0xAE92230: "cbz w0, #0xae92260",
        0xAE9225C: "b #0xaeb2748",
    })
    kernel.stub(img, 0x9B404BC, 0xAE8689C)
    kernel.stub(img, 0xAEB2738, 0xC6114AC)
    kernel.stub(img, 0xAEB2748, 0xC60F044)

    # 4. IOMobileFramebufferAP::setProperties accepts only 8 hardcoded keys; returns 0xe00002c2 otherwise.
    ap_keys = []
    for a, off in [
        (0xAE6597C, 0x7B09E86), (0xAE65A2C, 0x7B09E98), (0xAE65A90, 0x7B09EAE),
        (0xAE65B60, 0x7B09EC2), (0xAE65BC4, 0x7B09552), (0xAE65C80, 0x7B09567),
        (0xAE65D30, 0x7B0957D), (0xAE65E1C, 0x7B09F43),
    ]:
        ap_keys.append(cstr(img, off - kernel.BASE).decode())
    assert ap_keys == [
        "CollectStatistics", "IOMFBPreserveContents", "IOMFBSetConsoleMode",
        "IOMFBSkipSpinner", "DCPResetLoopMaxCount", "DCPResetLoopWindowSec",
        "DualPipeFrameInfoMode", "BICSMigrationLastExpiry",
    ]
    kernel.verify(img, {
        0xAE658F8: "mov w20, #0x2c2",
        0xAE658FC: "movk w20, #0xe000, lsl #16",
        0xAE65E6C: "cbz w25, #0xae65e74",
    })

    # 5. XNU is_io_registry_entry_set_properties checks MACF (0xc63d194 -> Sandbox +0x9b0)
    #    and IORegistryEntryAllowableSetProperties, then dispatches vtable+0x320.
    kernel.verify(img, {
        0xBE5FA78: "bl #0xc5979e0",
        0xBE60338: "bl #0xc5979e0",
        0xC597ADC: "bl #0xc63d194",       # mac_iokit_check_set_properties
        0xC597AEC: "add w21, w21, #0x20", # kIOReturnNotPrivileged (0xe00002e2)
        0xC597BB8: "cbz x0, #0xc597cbc",  # skip AllowableSetProperties if absent
        0xC597D5C: "mov x17, #0x320",
        0xC597D70: "movk x16, #0x7c85, lsl #48",
        0xC597D74: "blraa x8, x16",
        0xC63D208: "ldr x10, [x10, #0x9b0]",  # mpo_iokit_check_set_properties
        0xB7B9668: "bl #0xb7f2604",       # _iokit_entry_is_nvram
        0xB7B971C: "bl #0xb7b6058",       # _label_get_sandbox
        0xB7B9F14: "bl #0xb7cf96c",       # _sb_evaluate_internal
    })
    # Verify only com.apple.security.sandbox populates mpo_iokit_check_set_properties (+0x9b0)
    mpo_hooks = []
    for t, q, n in kernel.commands(img, 0):
        if t == 0x80000035:
            _, off, k_off = struct.unpack_from("<QQI", img, q + 8)
            bname = img[q + k_off:q + n].split(b"\0")[0].decode()
            for t2, q2, _ in kernel.commands(img, off):
                if t2 == 2:
                    tab, cnt, strs, _ = struct.unpack_from("<IIII", img, q2 + 8)
                    for p in range(tab, tab + 16 * cnt, 16):
                        so, _, _, _, value = struct.unpack_from("<IBBHQ", img, p)
                        if value and so:
                            s = img[strs + so:img.index(b"\0", strs + so)].decode("utf-8", "replace")
                            if "policy_ops" in s and not s.startswith("__"):
                                va = value - kernel.KC
                                if kernel.BASE <= va + 0x9B8 < kernel.BASE + len(img):
                                    raw = struct.unpack_from("<Q", img, va + 0x9B0 - kernel.BASE)[0]
                                    if raw:
                                        mpo_hooks.append((bname, hex(kernel.BASE + (raw & 0x3FFFFFFF))))
    assert mpo_hooks == [("com.apple.security.sandbox", "0xb7b9628")]

    # 6. kern.osvariant_status is write-once by PID 1.
    kernel.verify(img, {
        0xC301544: "ldr w8, [x8, #0x60]",
        0xC301550: "cmp w8, #1",
        0xC301554: "ccmp x9, #0, #0, eq",
        0xC301564: "b #0xc305bbc",
    })

    # 7. External power-off & off-state set_block(47) path:
    #    s_request_power_change (s_methods[12]) has checkEntitlement == 0.
    #    set_block_dcp -> UnifiedPipeline2::rpc('A491') -> DCPLink::rpc takes/releases
    #    DCPPowerManager::set_kernel_power_assert via callback 0x9b26fb8.
    assert kc_ptr(img, 0x862E6D0 + 12 * 40) == 0xAE9913C
    assert struct.unpack_from("<Q", img, 0x862E6D0 + 12 * 40 + 32 - kernel.BASE)[0] == 0
    assert kc_ptr(img, 0x862E6D0 + 78 * 40) == 0xAE989F8
    kernel.verify(img, {
        0xAE99148: "b #0xae96dc4",        # s_request_power_change -> request_power_change
        0xAE97108: "mov x17, #0xac8",     # Shim::setAPIPowerState
        0xAE66470: "mov w8, #0x7e88",     # set_block only checks DCP-reset-in-progress
        0xAE6647C: "tbz w8, #0, #0xae6649c",
        0xAE7C17C: "mov w1, #0x3931",     # 'A491'
        0xAE7C180: "movk w1, #0x4134, lsl #16",
        0xAE7C198: "blraa x9, x17",       # UnifiedPipeline2::rpc
        0x9B27058: "mov w6, #0",          # do not bypass power assertion
        0x9B2705C: "b #0x9b404bc",        # DCPLink::rpc
        0xAE868E0: "cbz w25, #0xae86924",
        0xAE86928: "mov w1, #1",
        0xAE86930: "blraa x8, x17",       # acquire DCP kernel power assert
        0xAE8694C: "bl #0xae7fccc",       # AppleDCPLinkService::rpc
        0xAE86958: "mov w1, #0",
        0xAE86960: "blraa x8, x17",       # release DCP kernel power assert
        0x9B26DE8: "adrp x16, #0x9b26000",
        0x9B26DEC: "add x16, x16, #0xfb8",
        0x9B26DF0: "mov x17, #0xd507",
        0x9B26FC8: "b #0x9b4033c",        # DCPPowerManager::set_kernel_power_assert
    })
    kernel.stub(img, 0x9B4033C, 0xAE87B20)

    return {
        "kernelcache_adcl_load_all_hits": 2,
        "kernelcache_custom_location_hits": 0,
        "ap_set_properties_whitelist_count": len(ap_keys),
        "mpo_set_properties_hooks": mpo_hooks,
        "s_request_power_change_selector": 12,
        "s_request_power_change_entitlement": None,
    }


def audit_devicetree_dcp_iboot():
    tree = dcp_file("*/boot/*/usr/standalone/firmware/devicetree.img4",
                    expected_size=395072, macho=False)
    assert hashlib.sha256(tree).hexdigest() == DT_DIGEST
    assert b"ADCLLoadAll" not in tree
    assert b"IOMFBCalDataCustomLocation" not in tree

    raw_dcp = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(raw_dcp).hexdigest() == DCP_DIGEST
    d = raw_dcp[4096:]

    # DCP: IOMFBCalDataCustomLocation & ADCLLoadAll boot-args both gated by 0x33b420.
    assert d.startswith(b"iomfb_cal_custom_location\0", 0x8380BE)
    assert d.startswith(b"IOMFBCalDataCustomLocation\0", 0x8380D8)
    assert d.startswith(b"iomfb_RuntimeProperty_ADCLLoadAll\0", 0x82E703)
    assert d.startswith(b"ADCLLoadAll\0", 0x82FEF2)
    assert d[0x9FFCB7:0x9FFCBB] == b"GLFp"  # 'pFLG'
    assert struct.unpack_from("<Q", d, 0x9FFCBF)[0] == 2  # bit 0 = 0, bit 1 = 1
    assert d[0x9FFD8C:0x9FFD90] == b"fVED"  # 'DEVf'
    assert d[0x9FFD94] == 0

    verify_dcp(d, {
        # 0x33b420 checks pFLG (0x9ffcbf) bit 0 or DEVf (0x9ffd94)
        0x33B430: "adrp x8, #0x9ff000",
        0x33B434: "add x8, x8, #0xcbf",
        0x33B438: "ldr x8, [x8]",
        0x33B43C: "tbnz w8, #0, #0x33b44c",
        0x33B440: "adrp x9, #0x9ff000",
        0x33B444: "ldrb w9, [x9, #0xd94]",
        0x33B448: "cbz w9, #0x33b468",
        # IOMFBCalDataCustomLocation sole creator: boot-arg gated by 0x33b420 -> D104
        0x28F05C: "bl #0x33b420",
        0x28F060: "cbz w0, #0x28f0a0",
        0x28F064: "adrp x0, #0x838000",
        0x28F068: "add x0, x0, #0xbe",
        0x28F074: "bl #0x19fc0",
        0x28F088: "adrp x1, #0x838000",
        0x28F090: "add x1, x1, #0xd8",
        0x28F094: "mov w2, #1",
        0x28F098: "bl #0x29e810",
        0x29E8FC: "mov w0, #0x3034",      # 'D104'
        0x29E914: "movk w0, #0x4431, lsl #16",
        0x29E91C: "bl #0x1a2724",
        # ADCLLoadAll boot-arg also gated by 0x33b420
        0x282524: "adrp x23, #0x82e000",
        0x282528: "add x23, x23, #0x703",
        0x28252C: "b #0x281c48",
        0x281C48: "bl #0x33b420",
        0x281C4C: "cbz w0, #0x281cbc",
        # ADCLLoadAll registration (w1=0x12d, w2=1, callback x3=0, w5=0) & reset to 0
        0x267044: "mov x3, xzr",
        0x26704C: "mov w5, wzr",
        0x267050: "mov w1, #0x12d",
        0x267054: "mov w2, #1",
        0x267058: "bl #0x1a31b0",
        0x324940: "mov w2, wzr",
        0x324944: "mov w1, #0x12d",
        0x324948: "bl #0x1a3664",
        # A352 runtime write path -> UnifiedPipeline::applyProperty -> PropMgr -> PropBool -> D300
        # (NO 0x33b420 gate anywhere on this path!)
        0x1A0018: "mov w8, #0xcad0",
        0x1A001C: "movk w8, #0xbecc, lsl #16",
        0x1A0028: "b.ls #0x1a03f4",
        0x1A0A3C: "adrp x16, #0x2a2000",
        0x1A0A40: "add x16, x16, #0x84",
        0x2A2138: "mov x17, #0x6b8",
        0x2A2148: "blraa x8, x16",        # UnifiedPipeline::applyProperty (0x289a80)
        0x289ABC: "bl #0x1dd918",         # PropMgr::applyProperty
        0x1DDA4C: "b #0x1a3764",          # PropBool::setValue
        0x1A37EC: "bl #0x1a38a8",
        0x1A38D4: "strb w22, [x1, #0x40]",
        0x1A3874: "blraa x8, x16",        # PropBool::publish -> 0x1a3514 -> 0x1ddb44
        0x1DDBFC: "mov w0, #0x3030",      # 'D300'
        0x1DDC0C: "movk w0, #0x4433, lsl #16",
        0x1DDC1C: "bl #0x1a2724",
    })
    assert 0x1A0408 + struct.unpack_from("<i", d, 0x1A0E88 + 8)[0] == 0x1A0A3C
    assert (struct.unpack_from("<Q", d, 0x8A2898)[0] & 0xFFFFFFFF) == 0x289A80

    # iBoot: DEVf comes from security_allow_modes(0x20), gated on production fuse bit 8;
    # pFLG only updates bit 1 (never bit 0).
    ib = dcp_file("*/boot/*/usr/standalone/firmware/iBoot.img4",
                  expected_size=3108104, macho=False)
    assert hashlib.sha256(ib).hexdigest() == IBOOT_DIGEST
    verify_dcp(ib, {
        0xC5154: "bl #0x18524c",
        0xC5158: "tbnz w0, #8, #0xc5170",
        0xC5160: "mov w9, #0x20",
        0xC5168: "orr x8, x8, x9",
        0xC516C: "str x8, [x19, #0x5e0]",
        0x1A47B8: "mov w0, #0x20",
        0x1A47BC: "bl #0xc5530",
        0x1A47E0: "mov w4, #0x5666",      # 'DEVf'
        0x1A47E4: "movk w4, #0x4445, lsl #16",
        0x1A480C: "mov w4, #0x4c47",      # 'pFLG'
        0x1A4810: "movk w4, #0x7046, lsl #16",
        0x1A482C: "mov w8, #2",
        0x1A4838: "and x9, x9, #0xfffffffffffffffd",
        0x1A483C: "orr x5, x9, x8",
    })

    return {
        "devicetree_adcl_load_all_hits": 0,
        "devicetree_custom_location_hits": 0,
        "dcp_on_disk_pFLG": 2,
        "dcp_on_disk_DEVf": 0,
        "dcp_A352_has_33b420_gate": False,
        "dcp_custom_location_gated_by_33b420": True,
    }


def audit_loader_slices():
    # Read embedded entitlements from codesign (read-only metadata inspection).
    ent_xml = subprocess.check_output(
        ["codesign", "-d", "--entitlements", "-", "--xml", str(LOADER)],
        stderr=subprocess.DEVNULL,
    )
    ents = plistlib.loads(ent_xml)
    assert ents["com.apple.private.iomfb.set-block"] is True
    assert ents["com.apple.private.iomfb.set-block-client-profile"] == "iomfb_fdr_loader"
    assert ents["com.apple.security.iokit-user-client-class"] == "IOMobileFramebufferUserClient"

    out = {}
    for arch, d in slices():
        x = arch.endswith(".x1")
        # d11 = (1, 2) for -F; d9 = (1, 3) for --fs
        d11_off = 0x36110 if x else 0x36860
        assert struct.unpack_from("<II", d, d11_off) == (1, 2)
        assert struct.unpack_from("<II", d, d11_off + 8) == (1, 3)

        listing = subprocess.check_output(["otool", "-arch", arch, "-tvV", str(LOADER)], text=True)
        r = {int(s[:16], 16) - 0x100000000: " ".join(s[16:].split())
             for s in listing.splitlines() if s.startswith("00000001")}

        def check(delta, pairs):
            for pc, expected in pairs.items():
                actual = r[pc - delta if x else pc]
                assert expected in actual, (arch, hex(pc), expected, actual)

        # Exactly 2 calls to _IOMobileFramebufferRequestPowerChange in the entire binary.
        power_calls = sorted(pc for pc, op in r.items() if "_IOMobileFramebufferRequestPowerChange" in op)
        assert power_calls == ([0x1B20, 0x3410] if x else [0x1BE8, 0x34E4])

        # main(): -i gated by os_variant_has_internal_content(""); -F, --fs, -n, --launchd_boot NOT gated.
        check(0xE0, {
            0x7774: "_os_variant_has_internal_content",
            0x7788: f"cbz w0, 0x{0x100007818 - (0xE0 if x else 0):x}",
            0x7794: "cmp w8, #0x69",      # -i (internal only -> source 1)
            0x7808: "str d8, [x10]",      # (1, 1)
            0x7828: "cmp w8, #0x46",      # -F (source 2)
            0x7830: "cmp w8, #0x6e",      # -n (clear bit 0 of 0x48074)
            0x7848: "and w8, w8, #0xfe",
            0x786C: "str d11, [x25]",     # (1, 2)
            0x78B8: '"--fs"',
            0x78C4: f"cbz w0, 0x{0x1000079B8 - (0xE0 if x else 0):x}",
            0x79C4: "str d9, [x25]",      # (1, 3)
            0x78D0: '"--launchd_boot"',
            0x7A14: "orr w8, w8, #0x4",   # ONLY --launchd_boot sets bit 2
        })

        # Source 3 path selection, glob(GLOB_NOSORT), +0x1c7b, and glob[1+] loop bypass.
        check(0xC8, {
            0x1B68: "tbz w8, #0x2",       # UserCal read requires bit 2 (--launchd_boot)
            0x1BCC: "tbz w8, #0x3",       # power-down requires bit 3 (UserCal)
            0x1BE8: "_IOMobileFramebufferRequestPowerChange",
            0x1CA4: "cmp w8, #0x3",
            0x1CB8: "#0x100",             # IOMFBCalDataCustomLocation
            0x1D0C: "/System/Library/Display/%s/%d-*",
            0x1D14: "/AppleInternal/System/Library/Display/%s/%d-*",
            0x1D18: "csel x2, x9, x8, ne",
            0x1D44: "mov w1, #0x20",      # GLOB_NOSORT
            0x1D4C: "_glob",
            0x1DB0: "#0x120",             # ADCLLoadAll
            0x1DC0: "cmp w8, #0x1",       # source == 1 forces +0x1c7b = 1
            0x1DC4: "csinc w9, w0, wzr, ne",
            0x1DE8: "mov w10, #0x1c7b",
            0x1DF0: "strb w9, [x10]",
        })

        # Plaintext fopen("rb") for source 1 and source 3 (no AMFDR/MD5) -> 0x4620 ADCL parser.
        check(0xD4, {
            0x33D0: f"bl 0x{0x1000072A8 - (0xD4 if x else 0):x}",
            0x3460: "cmp w8, #0x3",
            0x3494: f"cbnz x8, 0x{0x100001E20 - (0xC8 if x else 0):x}",  # skips 0x1da8..0x1df0!
            0x34C8: "tbz w8, #0x3",       # power-up requires bit 3 (UserCal)
            0x34E4: "_IOMobileFramebufferRequestPowerChange",
            0x3918: "cmp w8, #0x2",
            0x3920: "cmp w8, #0x4",
            0x3928: "cmp w8, #0x3",
            0x3938: "tst w8, #0x6",
            0x3970: '"rb"',
            0x3974: "_fopen",
            0x39A4: f"cbnz x25, 0x{0x100004620 - (0xD4 if x else 0):x}",
        })
        out[arch] = {"power_calls": [hex(p) for p in power_calls], "verified": True}

    variant = ct.CDLL(None).os_variant_has_internal_content
    variant.argtypes, variant.restype = [ct.c_char_p], ct.c_bool
    out["host_os_variant_has_internal_content"] = bool(variant(b""))
    out["loader_set_block_entitled"] = True
    return out


def synthetic_adcl_bcal(fill=0x1234):
    """Build a 100% synthetic plaintext ADCL v3 container carrying a valid J604-geometry BCAL."""
    # BCAL v1 body: 12B scalar header + 2*(12+12+5+12+60)=202B arrays = 214B prefix,
    # then axis counts (4,1,2) + strictly increasing uint16 axes (14B) = 231B,
    # then 2016*6 int16 samples (24,192B) + 1 zero pad byte = 24,424B (6,106 words).
    prefix = bytearray(214)
    struct.pack_into("<H", prefix, 0, 1)
    axes = bytes([4, 1, 2]) + struct.pack("<4H1H2H", 100, 200, 300, 400, 100, 100, 200)
    samples = struct.pack("<h", fill) * (2016 * 6)
    body = bytes(prefix) + axes + samples + b"\0"
    assert len(body) == 24424 and len(body) % 4 == 0
    bcal_rec = struct.pack("<4sII", b"LACB", 1 << 16, 3 + len(body) // 4) + body
    adcl = struct.pack("<4sII", b"LCDA", 3 << 16, 3 + len(bcal_rec) // 4) + bcal_rec
    assert len(adcl) == 24448
    return adcl, samples


def synthetic_adcl_empty():
    """Minimal valid plaintext ADCL v3 container without BCAL."""
    return struct.pack("<4sII", b"LCDA", 3 << 16, 3)


class LoaderReplay:
    """Run the installed arm64e loader main() in isolated Unicorn RAM with synthetic files."""
    def __init__(self, code, args, files, *, internal_content=False,
                 load_all=False, custom_location=False, normal_enable=True):
        self.files = dict(files)
        self.internal_content = internal_content
        self.props = {
            0x450E0: False,            # IOMFBLaunchFDRUserCal
            0x45100: custom_location,  # IOMFBCalDataCustomLocation
            0x45120: load_all,         # ADCLLoadAll
            0x45140: normal_enable,    # NormalModeEnable
            0x45160: normal_enable,    # NormalModeActive
        }
        self.heap = HEAP
        self.streams = {}
        self.next_stream = STREAM
        self.glob_paths = []
        self.snprintf_formats = []
        self.opened_paths = []
        self.power_calls = []
        self.normal_writes = []
        self.blocks = []
        self.bcal_samples = []
        self.hit_usage = False
        self.fatal_lr = None

        u = self.u = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        u.ctl_set_cpu_model(reg.UC_CPU_ARM64_MAX)
        u.mem_map(0, 0x44000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        u.mem_write(0, code[:0x44000])
        for start, length in [(0x44000, 0x24000), (0x100000, 0x100000), (HEAP, LIMIT - HEAP)]:
            u.mem_map(start, length, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        u.mem_write(0x44000, code[0x44000:0x48000])
        for addr, obj in [(0x45920, 0x112018), (0x45928, 0x112008), (0x45930, 0x112010)]:
            self.put(addr, obj)
            self.put(obj, obj)
        self.put(0x459A0, 0x112000)
        for i in range(len(table(code))):
            p = 0x44070 + i * 80
            self.put(p, word(code, p))

        argv_items = [b"/usr/bin/IOMFB_FDR_Loader", *(a.encode() for a in args)]
        for i, item in enumerate(argv_items):
            ptr = ARGV + 0x100 * (i + 1)
            self.put(ARGV + i * 8, ptr)
            u.mem_write(ptr, item + b"\0")
        u.reg_write(reg.UC_ARM64_REG_X0, len(argv_items))
        u.reg_write(reg.UC_ARM64_REG_X1, ARGV)
        u.reg_write(reg.UC_ARM64_REG_SP, STACK - 0x1C310)
        u.reg_write(reg.UC_ARM64_REG_FP, STACK + 0x70)

        u.hook_add(uc.UC_HOOK_CODE, self.stub, begin=0x35C60, end=0x364FF)
        for pc in (0x9D0, 0xA38, 0xA90, 0xB08, 0xBF8, 0x1A5C, 0x383C, 0x3148C):
            u.hook_add(uc.UC_HOOK_CODE, self.stub, begin=pc, end=pc)

    def get(self, p, n=8):
        return int.from_bytes(self.u.mem_read(p, n), "little")

    def put(self, p, v, n=8):
        self.u.mem_write(p, v.to_bytes(n, "little"))

    def read_cstr(self, p, n=256):
        return bytes(self.u.mem_read(p, n)).split(b"\0", 1)[0]

    def alloc(self, n, align=16):
        p = (self.heap + align - 1) & -align
        assert p + n < LIMIT
        self.heap = p + n
        return p

    def stub(self, u, pc, size, data):
        x, y, z, w = (u.reg_read(reg.UC_ARM64_REG_X0 + i) for i in range(4))
        lr = u.reg_read(reg.UC_ARM64_REG_LR)
        if pc == 0x1A5C:  # stack probe
            u.reg_write(reg.UC_ARM64_REG_PC, pc + 4)
            return
        if pc == 0xB08:  # fatal error logger + exit
            self.fatal_lr = lr
            u.emu_stop()
            return
        if pc == 0x3148C:  # usage()
            self.hit_usage = True
            u.emu_stop()
            return
        r = 0
        if pc == 0x36290:  # os_variant_has_internal_content
            r = int(self.internal_content)
        elif pc == 0x36370:  # xpc_set_event_stream_handler
            r = 0
        elif pc == 0x36300:  # sysctlbyname("hw.targettype")
            assert self.read_cstr(x) == b"hw.targettype"
            u.mem_write(y, b"J604\0")
            self.put(z, 5)
        elif pc == 0x362F0:  # strncmp
            a_s, b_s = self.read_cstr(x, z), self.read_cstr(y, z)
            r = ((a_s > b_s) - (a_s < b_s)) & 0xFFFFFFFF
        elif pc == 0x362E0:  # strcmp
            a_s, b_s = self.read_cstr(x), self.read_cstr(y)
            r = ((a_s > b_s) - (a_s < b_s)) & 0xFFFFFFFF
        elif pc == 0x35E00:  # IOMobileFramebufferGetMainDisplay
            self.put(x, DISPLAY)
        elif pc == 0x35E10:  # IOMobileFramebufferGetServiceObject
            r = 1
        elif pc == 0x35E20:  # IOMobileFramebufferOpenByName("primary-1")
            self.put(y, 0)
            r = 0xE00002BC
        elif pc == 0x35DA0:  # CFStringCreateWithCString
            r = y
        elif pc in (0xA38, 0xA90):
            r = int(self.props[y])
        elif pc == 0x9D0:
            r = {0x451A0: 143, 0x45500: 1, 0x45520: 0}.get(y, z)
        elif pc == 0x35E90:  # IORegistryEntrySetCFProperty
            self.props[y] = (z == 0x112010)
            self.normal_writes.append((y, self.props[y]))
        elif pc == 0x35E30:  # IOMobileFramebufferRequestPowerChange
            self.power_calls.append((y, lr))
        elif pc == 0x362D0:  # snprintf (source 3 path builder)
            fmt = self.read_cstr(z).decode()
            sp = u.reg_read(reg.UC_ARM64_REG_SP)
            target = self.read_cstr(self.get(sp)).decode()
            idx = self.get(sp + 8, 4)
            self.snprintf_formats.append(fmt)
            rendered = (fmt % (target, idx)).encode()
            u.mem_write(x, rendered[:y - 1] + b"\0")
            r = len(rendered)
        elif pc == 0x361B0:  # glob(pattern, GLOB_NOSORT, NULL, &glob_t)
            assert y == GLOB_NOSORT
            pat = self.read_cstr(x).decode()
            prefix = pat[:-1] if pat.endswith("*") else pat
            matched = [p for p in self.files if p.startswith(prefix)]
            self.glob_paths = matched
            self.put(w, len(matched))
            self.put(w + 32, PATHS)
            for i, p in enumerate(matched):
                sp_addr = PATH_STRINGS + i * 0x100
                u.mem_write(sp_addr, p.encode() + b"\0")
                self.put(PATHS + 8 * i, sp_addr)
            r = 0 if matched else 3  # GLOB_NOMATCH
        elif pc == 0x36140:  # fopen(path, "rb")
            path = self.read_cstr(x).decode()
            assert self.read_cstr(y) == b"rb"
            self.opened_paths.append(path)
            if path in self.files:
                sid = self.next_stream
                self.next_stream += 0x100
                self.streams[sid] = [self.files[path], 0]
                r = sid
            else:
                r = 0
        elif pc == 0x36170:  # fread(ptr, size, nmemb, stream)
            buf, pos = self.streams[w]
            n = y * z
            chunk = buf[pos:pos + n]
            if chunk:
                u.mem_write(x, chunk)
            self.streams[w][1] = pos + len(chunk)
            r = len(chunk) // y if y else 0
        elif pc == 0x36130:  # fclose
            self.streams.pop(x, None)
        elif pc == 0x35E40:  # IOMobileFramebufferSetBlock
            assert x == DISPLAY and lr == 0x8560
            self.blocks.append((self.get(0x48050, 4), y, w))
            if y == 47:
                assert w == 0x120 and self.get(z + 0x118, 4) == 2016 and self.get(z + 0x10C, 4) == 32768
                self.bcal_samples.append(bytes(u.mem_read(self.get(z + 0x110), 24192)))
        elif pc in (0x36070, 0x36200, 0x36050):
            r = self.alloc(x)
        elif pc == 0x361E0:
            r = self.alloc(y, x)
        elif pc == 0x361F0:
            r = self.alloc(x * y)
        elif pc == 0x36110:
            if y:
                u.mem_write(x, bytes(y))
        elif pc in (0x36230, 0x36240):
            if z:
                u.mem_write(x, bytes(u.mem_read(y, z)))
            r = x
        elif pc == 0x36250:
            if z:
                u.mem_write(x, bytes([y & 255]) * z)
            r = x
        elif pc in (0xBF8, 0x383C, 0x362C0, 0x36310, 0x362A0, 0x36280, 0x36180, 0x35D80, 0x36040, 0x361C0):
            pass
        else:
            raise AssertionError((hex(pc), hex(lr)))
        u.reg_write(reg.UC_ARM64_REG_X0, r)
        u.reg_write(reg.UC_ARM64_REG_PC, lr)

    def run(self):
        self.u.emu_start(0x75A0, 0x7DF4, count=50_000_000, timeout=12_000_000)
        pc = self.u.reg_read(reg.UC_ARM64_REG_PC)
        expected = 0x3148C if self.hit_usage else (0xB08 if self.fatal_lr else 0x7DF4)
        assert pc == expected, hex(pc)
        return self


def audit_replay():
    code = dict(slices())["arm64e"]
    adcl_bcal, expected_samples = synthetic_adcl_bcal()
    adcl_empty = synthetic_adcl_empty()

    # Case 1: --fs, ADCLLoadAll=False -> no power change, BCAL skipped at 0xd07c.
    c1 = LoaderReplay(
        code, ["--fs"],
        {"/System/Library/Display/J604/143-00-bcal.bin": adcl_bcal},
        load_all=False,
    ).run()
    assert not c1.hit_usage and not c1.fatal_lr and not c1.power_calls and c1.blocks == []
    assert c1.snprintf_formats == ["/System/Library/Display/%s/%d-*"]

    # Case 2: --fs, ADCLLoadAll=True, BCAL is glob[0] -> reaches 0x855c SetBlock(47)!
    c2 = LoaderReplay(
        code, ["--fs"],
        {"/System/Library/Display/J604/143-00-bcal.bin": adcl_bcal,
         "/System/Library/Display/J604/143-dbm.bin": adcl_empty},
        load_all=True,
    ).run()
    assert not c2.power_calls and c2.blocks == [(3, 47, 0x120)]
    assert c2.bcal_samples == [expected_samples]
    assert len(c2.normal_writes) == 2

    # Case 3a: -n --fs with NormalModeEnable=True -> fatal exit at 0x3794->0xb08.
    c3a = LoaderReplay(
        code, ["-n", "--fs"],
        {"/System/Library/Display/J604/143-00-bcal.bin": adcl_bcal},
        load_all=True, normal_enable=True,
    ).run()
    assert c3a.fatal_lr == 0x37A0 and not c3a.blocks and not c3a.power_calls

    # Case 3b: -n --fs with NormalModeEnable=False -> 0 NormalModeEnable writes, 1 SetBlock(47).
    c3b = LoaderReplay(
        code, ["-n", "--fs"],
        {"/System/Library/Display/J604/143-00-bcal.bin": adcl_bcal},
        load_all=True, normal_enable=False,
    ).run()
    assert not c3b.fatal_lr and not c3b.power_calls and not c3b.normal_writes
    assert c3b.blocks == [(3, 47, 0x120)] and c3b.bcal_samples == [expected_samples]

    # Case 4: --fs, ADCLLoadAll=True, non-BCAL is glob[0], BCAL is glob[1] ->
    # 0x33d0->0x72a8->0xd050 zeroes +0x1c7b and 0x3494->0x1e20 skips recomputation => 0 SetBlock(47)!
    c4 = LoaderReplay(
        code, ["--fs"],
        {"/System/Library/Display/J604/143-aaa-empty.bin": adcl_empty,
         "/System/Library/Display/J604/143-zzz-bcal.bin": adcl_bcal},
        load_all=True,
    ).run()
    assert not c4.power_calls and len(c4.opened_paths) == 2 and c4.blocks == []

    # Case 5: --fs with synthetic IOMFBCalDataCustomLocation=True -> switches to /AppleInternal/...
    c5 = LoaderReplay(
        code, ["--fs"],
        {"/AppleInternal/System/Library/Display/J604/143-00-bcal.bin": adcl_bcal},
        load_all=True, custom_location=True,
    ).run()
    assert c5.snprintf_formats == ["/AppleInternal/System/Library/Display/%s/%d-*"]
    assert not c5.power_calls and c5.blocks == [(3, 47, 0x120)]

    # Case 6: -i <file> on customer macOS (os_variant_has_internal_content("") == 0) -> rejected at usage().
    c6 = LoaderReplay(
        code, ["-i", "/synthetic/bcal.bin"],
        {"/synthetic/bcal.bin": adcl_bcal},
        internal_content=False, load_all=False,
    ).run()
    assert c6.hit_usage and not c6.opened_paths and not c6.blocks

    # Case 7: -i <file> if internal content were true -> source 1 forces +0x1c7b=1 even with ADCLLoadAll=False.
    c7 = LoaderReplay(
        code, ["-i", "/synthetic/bcal.bin"],
        {"/synthetic/bcal.bin": adcl_bcal},
        internal_content=True, load_all=False,
    ).run()
    assert not c7.hit_usage and not c7.power_calls and c7.blocks == [(1, 47, 0x120)]
    assert c7.bcal_samples == [expected_samples]

    return {
        "fs_load_all_false_block47": len(c1.blocks),
        "fs_load_all_true_glob0_block47": len(c2.blocks),
        "fs_n_normal_true_fatal_lr": hex(c3a.fatal_lr),
        "fs_n_normal_false_block47": len(c3b.blocks),
        "fs_n_normal_false_normal_writes": len(c3b.normal_writes),
        "fs_load_all_true_glob1_block47": len(c4.blocks),
        "fs_custom_location_format": c5.snprintf_formats[0],
        "source1_customer_usage_exit": c6.hit_usage,
        "source1_internal_load_all_false_block47": len(c7.blocks),
        "all_cases_power_requests": sum(
            len(c.power_calls) for c in (c1, c2, c3a, c3b, c4, c5, c6, c7)
        ),
    }


def audit():
    return {
        "target": "Mac16,1 / J604 / 26D5036l",
        "mode": "read-only static & isolated synthetic Unicorn replay",
        "kernelcache": audit_kernelcache(),
        "firmware_and_dt": audit_devicetree_dcp_iboot(),
        "loader_slices": audit_loader_slices(),
        "synthetic_replay": audit_replay(),
        "verdict": {
            "reduced_security_sealed_ssv": "NO-GO",
            "permissive_security_unsealed_ssv": "GO_CONDITIONAL",
        },
    }


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    print(json.dumps(audit(), indent=2))
