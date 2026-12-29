"""Read-only static audit and offline Unicorn replay of the J604 LAC / LAH / BICS path.

Build-pinned to local Mac16,1 (J604, M4, macOS 27.4 / 26D5036l) binaries on disk:
  - /usr/libexec/IOMFB_bics_daemon (arm64e slice + LaunchDaemon plist + entitlements)
  - Staged kernelcache in Preboot (IOMobileFramebufferUserClient block/parameter gates)
  - Staged DCP.img4 and iBoot.img4 in Preboot (LACSProcessor, BLM LAC packing, M3 Thumb)

No live IOKit calls, no process/daemon mutations, no writes to display blocks or
/System/Volumes/Hardware, and no panel serials or per-panel data are read or emitted.
"""

import hashlib
import json
import math
import plistlib
import struct
import subprocess
from pathlib import Path

import numpy as np
import unicorn as uc
import unicorn.arm64_const as arm64
import unicorn.arm_const as arm32
from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs

from bcal_direction import dcp_file
from bcal_hibernate_static import BASE as KC_BASE, KC, boot_image, inspect as inspect_kc
from pza_m3 import CODE as M3_CODE, image as m3_image

BICS_BIN = Path("/usr/libexec/IOMFB_bics_daemon")
BICS_PLIST = Path("/System/Library/LaunchDaemons/com.apple.iomfb_bics_daemon.plist")

DCP_DIGEST = "2b9a8266d6d3865d407020b47f3f878a4b2b000bcef7cef462d625691ad2aff8"
N_ZONES = 36 * 56  # 2016
FAKE_PANEL_ID = b"SYNTH_PANEL_ID_001"  # 18 bytes, synthetic only


def ror32(val: int, bits: int) -> int:
    val &= 0xFFFFFFFF
    return ((val >> bits) | (val << (32 - bits))) & 0xFFFFFFFF


def lacs_checksum(buf: bytes) -> int:
    """Exact 32-bit rotate-15 XOR checksum used by IOMFB_bics_daemon and DCP deploy_lac."""
    assert len(buf) % 4 == 0
    acc = 0
    for (w,) in struct.iter_unpack("<I", buf):
        acc = (ror32(acc, 15) ^ w) & 0xFFFFFFFF
    return acc


def pack_lacs_v1(elem_width: int, payload: bytes, *, b1: int = 1, b2: int = 12, panel_id: bytes = FAKE_PANEL_ID) -> bytes:
    """Pack a version-1 LAH (elem_width=8) or LAC (elem_width=2) record with trailing checksum."""
    assert len(payload) % elem_width == 0
    count = len(payload) // elem_width
    hdr = struct.pack("<IHHIBB", 1, elem_width, count, len(panel_id), b2, b1)
    assert len(hdr) == 14
    body = hdr + panel_id + payload
    pad = (-len(body)) % 4
    body += b"\x00" * pad
    return body + struct.pack("<I", lacs_checksum(body))


def inspect_bics_daemon() -> dict:
    """Part 1: Read-only audit of IOMFB_bics_daemon plist, entitlements, paths, XPC, and checksum."""
    plist = plistlib.loads(BICS_PLIST.read_bytes())
    activity = plist["LaunchEvents"]["com.apple.xpc.activity"]["com.apple.iomfb_bics_daemon"]
    assert plist["Label"] == "com.apple.iomfb_bics_daemon"
    assert plist["RunAtLoad"] is True
    assert activity["Interval"] == 172800
    assert activity["AllowBattery"] is False
    assert set(plist["MachServices"].keys()) == {
        "com.apple.iomfb_bics_daemon.control",
        "com.apple.iomfb_bics_daemon.migration",
    }

    ent_xml = subprocess.check_output(
        ["codesign", "-d", "--entitlements", "-", "--xml", str(BICS_BIN)],
        stderr=subprocess.DEVNULL,
    )
    ents = plistlib.loads(ent_xml)
    assert ents["com.apple.private.iomfb.set-block"] is True
    assert ents["com.apple.private.iomfb.set-block-client-profile"] == "iomfb_bics_daemon"
    assert ents["com.apple.AppleNVMeEAN.allow"] is True
    assert ents["com.apple.rootless.volume.iSCHardware"] is True
    assert ents["platform-application"] is True

    raw = BICS_BIN.read_bytes()
    assert struct.unpack_from(">I", raw, 0)[0] == 0xCAFEBABE
    _, _, foff, fsize, _ = struct.unpack_from(">IIIII", raw, 8)
    macho = raw[foff : foff + fsize]
    assert macho[:4] == b"\xcf\xfa\xed\xfe"

    def read_cstr_from_ptr(raw_q: int) -> str:
        ptr = raw_q & 0xFFFFFFFF
        return macho[ptr : macho.index(b"\0", ptr)].decode("utf-8")

    # Working directory priority: /System/Volumes/Hardware/ first, fallback /private/var/iomfb_bics_daemon
    wd_fallback = read_cstr_from_ptr(struct.unpack_from("<Q", macho, 0x48460)[0])
    wd_primary = read_cstr_from_ptr(struct.unpack_from("<Q", macho, 0x48468)[0])
    assert wd_primary == "/System/Volumes/Hardware/"
    assert wd_fallback == "/private/var/iomfb_bics_daemon"

    # LACSDaemon file table at 0x100044760 copied into object +0x178
    file_names = [
        read_cstr_from_ptr(struct.unpack_from("<Q", macho, 0x44760 + i * 8)[0])
        for i in range(6)
    ]
    assert file_names == ["history", ".history", "lac", ".lac", "test_lac", ".test_lac"]

    # IODeviceTree:/defaults property check at 0x100045278 (CFString)
    cfstr_ptr = struct.unpack_from("<4Q", macho, 0x45278)[2]
    ean_prop = read_cstr_from_ptr(cfstr_ptr)
    assert ean_prop == "ean-storage-present"

    # Verify EAN FourCC immediates in upload_lah (0x1000186c0/18d9c) and upload_lac (0x1000188e0/18f7c)
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)

    def insn_at(va: int) -> str:
        off = va - 0x100000000
        ins = next(md.disasm(macho[off : off + 4], va))
        return f"{ins.mnemonic} {ins.op_str}"

    assert "mov w0, #0x4153" in insn_at(0x100018D9C) and "movk w0, #0x724c, lsl #16" in insn_at(0x100018DA0)  # 'rLAS'
    assert "mov w0, #0x4143" in insn_at(0x100018F7C) and "movk w0, #0x694c, lsl #16" in insn_at(0x100018F80)  # 'iLAC'
    assert "mov w1, #0xc" in insn_at(0x100018A5C)  # update_lac -> SetParameter(0xc)
    assert "mov w1, #0xd" in insn_at(0x100018B08)  # reset_lah -> SetParameter(0xd)

    # XPC command tables: migration (0x1000484c0 -> 5 entries), control (0x1000484e0 -> 1 entry)
    def parse_xpc_table(tbl_off: int) -> list[str]:
        raw_p, cnt = struct.unpack_from("<QI", macho, tbl_off)
        arr_off = raw_p & 0xFFFFFFFF
        return [read_cstr_from_ptr(struct.unpack_from("<Q", macho, arr_off + i * 16)[0]) for i in range(cnt)]

    mig_cmds = parse_xpc_table(0x484C0)
    ctrl_cmds = parse_xpc_table(0x484E0)
    assert mig_cmds == [
        "StartMigration",
        "FinishMigration",
        "GetMigrationState",
        "TakeDCPPowerAssertion",
        "ReleaseDCPPowerAssertion",
    ]
    assert ctrl_cmds == ["FactoryClearAllBICS"]

    # Unicorn replay of checksum routine 0x100002fe4..0x100003000
    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    m.ctl_set_cpu_model(arm64.UC_CPU_ARM64_MAX)
    m.mem_map(0x2000, 0x2000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(0x2000, macho[0x2000:0x4000])
    m.mem_map(0x100000, 0x4000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    sample = pack_lacs_v1(2, struct.pack("<2016H", *([0] * 1008 + [737] * 1008)))
    body, expected_crc = sample[:-4], struct.unpack_from("<I", sample, len(sample) - 4)[0]
    m.mem_write(0x100000, body)
    m.mem_write(0x103000, struct.pack("<I", 0))
    m.reg_write(arm64.UC_ARM64_REG_X0, 0x100000)
    m.reg_write(arm64.UC_ARM64_REG_X1, len(body) // 4)
    m.reg_write(arm64.UC_ARM64_REG_X2, 0x103000)
    m.emu_start(0x2FE4, 0x3000, count=200_000)
    emu_crc = struct.unpack("<I", m.mem_read(0x103000, 4))[0]
    assert emu_crc == expected_crc == lacs_checksum(body)

    return {
        "plist_interval_s": activity["Interval"],
        "plist_run_at_load": plist["RunAtLoad"],
        "primary_storage_dir": wd_primary,
        "fallback_storage_dir": wd_fallback,
        "lacs_file_names": file_names,
        "ean_keys": {"LAH": "rLAS", "LAC": "iLAC"},
        "ean_defaults_key": ean_prop,
        "xpc_migration_cmds": mig_cmds,
        "xpc_control_cmds": ctrl_cmds,
        "checksum_algorithm": "32-bit ror15-xor (0x100002fe4), no HMAC/signature/monotonicity",
        "checksum_unicorn_verified": True,
    }


def inspect_kernel_gates() -> dict:
    """Part 2: Read-only audit of IOMobileFramebufferUserClient s_set_block / s_set_parameter."""
    img = boot_image()
    syms, _ = inspect_kc(img)

    segs = []
    ncmds = struct.unpack_from("<I", img, 16)[0]
    q = 32
    for _ in range(ncmds):
        cmd, sz = struct.unpack_from("<II", img, q)
        if cmd == 0x19:
            vm, _, fo, fsz = struct.unpack_from("<QQQQ", img, q + 24)
            segs.append((vm - KC, vm - KC + fsz, fo))
        q += sz

    def vm2off(vm: int) -> int:
        for s, e, fo in segs:
            if s <= vm < e:
                return fo + (vm - s)
        raise KeyError(hex(vm))

    def decode_ptr(raw_q: int) -> int:
        if raw_q >> 48 == 0xFFFF:
            return raw_q - KC
        return (raw_q & 0x3FFFFFFF) + KC_BASE

    def read_cstr(vm: int) -> str:
        o = vm2off(vm)
        return img[o : img.index(b"\0", o)].decode("utf-8")

    assert syms[0xAE989F8] == "__ZN29IOMobileFramebufferUserClient11s_set_blockEPS_PvP25IOExternalMethodArguments"
    assert syms[0xAE965EC] == "__ZN29IOMobileFramebufferUserClient21isSetBlockEnumAllowedEP4taskj15IOMFBClientTypej"
    assert syms[0xAE95D70] == "__ZN29IOMobileFramebufferUserClient24detectSetBlockClientTypeEP4taskPj"
    assert syms[0xAE98F98] == "__ZN29IOMobileFramebufferUserClient15s_set_parameterEPS_PvP25IOExternalMethodArguments"

    profiles = [read_cstr(decode_ptr(struct.unpack_from("<Q", img, vm2off(0x862E648 + i * 8))[0])) for i in range(5)]
    dev_profiles = [read_cstr(decode_ptr(struct.unpack_from("<Q", img, vm2off(0x862E670 + i * 8))[0])) for i in range(2)]
    assert profiles == ["backboardd", "windowserver", "iomfb_fdr_loader", "iomfb_bics_daemon", "thermal_monitor"]
    assert dev_profiles == ["iomfb_internal_tool", "factory_toolbox"]

    allowlists = {}
    for i, name in enumerate(profiles):
        raw_p, cnt = struct.unpack_from("<QI", img, vm2off(0x862E680 + i * 16))
        p = decode_ptr(raw_p)
        blocks = list(struct.unpack_from(f"<{cnt}I", img, vm2off(p)))
        allowlists[name] = blocks

    # Verify exact membership of blocks 59, 60, 61, 63
    for blk, expected_owners in [(59, ["iomfb_bics_daemon"]), (60, ["iomfb_bics_daemon"]), (61, []), (63, [])]:
        owners = [p for p, blks in allowlists.items() if blk in blks]
        assert owners == expected_owners, f"block {blk}: {owners}"

    # Verify entitlement strings and dev/debugger gates
    assert read_cstr(0x7B12F72) == "com.apple.private.iomfb.set-block-client-profile"
    assert read_cstr(0x7B132A6) == "com.apple.private.iomfb.set-block"
    assert read_cstr(0x7B1304A) == "iomfb_set_block_debug"
    assert syms[decode_ptr(struct.unpack_from("<Q", img, vm2off(0x8635C10))[0])] == "_IOTaskHasEntitlement"
    assert syms[decode_ptr(struct.unpack_from("<Q", img, vm2off(0x86360B8))[0])] == "_kern_config_is_development"
    assert syms[decode_ptr(struct.unpack_from("<Q", img, vm2off(0x8635C50))[0])] == "_PE_i_can_has_debugger"

    return {
        "regular_profiles": profiles,
        "dev_only_profiles": dev_profiles,
        "bics_daemon_allowed_blocks": allowlists["iomfb_bics_daemon"],
        "block_59_60_profile": "iomfb_bics_daemon + com.apple.private.iomfb.set-block",
        "block_61_63_in_any_regular_profile": False,
        "debug_boot_arg_gate": "iomfb_set_block_debug requires PE_i_can_has_debugger",
    }


def replay_dcp_and_m3() -> dict:
    """Part 3: Static verification + Unicorn offline replay of DCP blocks 59/60, deploy_lac, update_lac, reset_lah, and M3."""
    raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    assert hashlib.sha256(raw).hexdigest() == DCP_DIGEST
    code = memoryview(raw)[4096:]

    # Verify iBoot tag table contains rLAS and iLAC
    ib = dcp_file("*/boot/*/usr/standalone/firmware/iBoot.img4", expected_size=3108104, macho=False)
    assert ib[0x26F938:0x26F940] == b"SALrCALi"  # 'rLAS', 'iLAC' little-endian

    # Static check: only 0x2d43e8 (block 59 SET) writes non-zero to LACS+0x20 in 0x2b0000..0x2e0000
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    strb_0x20 = [
        (ins.address, f"{ins.mnemonic} {ins.op_str}")
        for ins in md.disasm(bytes(code[0x2B0000:0x2E0000]), 0x2B0000)
        if ins.mnemonic == "strb" and "#0x20]" in ins.op_str
    ]
    assert [a for a, _ in strb_0x20] == [0x2B0DE0, 0x2D43E8, 0x2D8750]
    assert "wzr" in strb_0x20[0][1] and "w8" in strb_0x20[1][1] and "wzr" in strb_0x20[2][1]

    # Static check: iomfb_lacs_test boot-arg is gated behind 0x33b420 at 0x2d06f4
    assert code[0x83E601 : 0x83E601 + 15] == b"iomfb_lacs_test"
    gate_insns = list(md.disasm(bytes(code[0x2D06F4:0x2D0704]), 0x2D06F4))
    assert gate_insns[0].mnemonic == "bl" and gate_insns[0].op_str == "#0x33b420"
    assert gate_insns[1].mnemonic == "cbz"

    # Load J604 LACS constant block (0x3e0308 == 0x3e03b8)
    lacs_const = bytes(code[0x3E0308 : 0x3E0308 + 0x58])
    assert lacs_const == bytes(code[0x3E03B8 : 0x3E03B8 + 0x58])
    power = struct.unpack_from("<f", lacs_const, 0x10)[0]
    divisor = struct.unpack_from("<d", lacs_const, 0x18)[0]
    poly = struct.unpack_from("<7f", lacs_const, 0x20)
    max_cap = struct.unpack_from("<f", lacs_const, 0x44)[0]
    b1, b2 = struct.unpack_from("<II", lacs_const, 0x48)
    factor = struct.unpack_from("<f", lacs_const, 0x50)[0]
    assert poly == (1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    assert (max_cap, b1, b2) == (0.25, 1, 12)

    # Set up private Unicorn ARM64 sandbox with DCP code + stubbed trace/log/delegate/stream
    BLM = 0x1000000
    LACS = 0x1040000
    PIPE = 0x1050000
    STREAM = 0x1060000
    LAH_BUF = 0x1070000
    LAC_BUF = 0x1080000
    IN_BUF = 0x1090000
    DESC = 0x10A0000
    STACK = 0x10E0000
    STUBS = 0x10F0000
    MMIO = 0x2000000

    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    m.ctl_set_cpu_model(arm64.UC_CPU_ARM64_MAX)

    # Map DCP code/rodata ranges needed for LACSProcessor, BLM LAC, math helpers, and strings
    for start, size, exec_ok in [
        (0x2000, 0x5000, True),    # expf/powf/memcpy
        (0x30000, 0xA000, True),   # log/kdebug stubs
        (0x1F9000, 0x2000, True),  # allocator helper (intercepted)
        (0x2B0000, 0x2000, True),  # LACSProcessor
        (0x2C6000, 0x3000, True),  # BLM LAC hardware writers & deploy_lac / update_lac / reset_lah
        (0x2D3000, 0x2000, True),  # Block 59/60/61/63 handlers
        (0x38D000, 0x4000, True),  # libm tables/helpers
        (0x399000, 0x2000, False), # float constants
        (0x3E0000, 0x1000, False), # LACS const structs
        (0x83D000, 0x3000, False), # error format strings
    ]:
        prot = uc.UC_PROT_READ | (uc.UC_PROT_EXEC if exec_ok else 0)
        m.mem_map(start, size, prot)
        m.mem_write(start, bytes(code[start : start + size]))

    for start, size in [
        (BLM, 0x30000),
        (LACS, 0x10000),
        (PIPE, 0x4000),
        (STREAM, 0x4000),
        (LAH_BUF, 0x8000),
        (LAC_BUF, 0x4000),
        (IN_BUF, 0x10000),
        (DESC, 0x4000),
        (STACK - 0x10000, 0x20000),
        (STUBS, 0x4000),
        (MMIO + 0x6B4000, 0x30000),
    ]:
        m.mem_map(start, size, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m.mem_protect(STUBS, 0x4000, uc.UC_PROT_READ | uc.UC_PROT_WRITE | uc.UC_PROT_EXEC)

    # Tiny ARM64 ret / stub trampolines (no PAC needed when using hook interception on BL/BLRAA)
    RET_INSN = struct.pack("<I", 0xD65F03C0)
    STUB_LOG = STUBS + 0x00
    STUB_KDEBUG = STUBS + 0x10
    STUB_ALLOC = STUBS + 0x20
    STUB_PIPE_STREAM = STUBS + 0x30
    STUB_DELEGATE_ON_LAC = STUBS + 0x40
    STUB_CB_MAX_BRIGHT = STUBS + 0x50
    for s_addr in (STUB_LOG, STUB_KDEBUG, STUB_ALLOC, STUB_PIPE_STREAM, STUB_DELEGATE_ON_LAC, STUB_CB_MAX_BRIGHT):
        m.mem_write(s_addr, RET_INSN)

    events = {"logs": [], "mmio_writes": [], "delegate_calls": 0}

    # Intercept kdebug (0x389f4), log (0x30938), alloc (0x1f9da4), and PAC virtual calls
    def hook_code(cpu, addr, size, _):
        if addr == 0x389F4:
            cpu.reg_write(arm64.UC_ARM64_REG_PC, cpu.reg_read(arm64.UC_ARM64_REG_LR))
        elif addr == 0x30938:
            fmt_ptr = cpu.reg_read(arm64.UC_ARM64_REG_X3)
            if 0x83D000 <= fmt_ptr < 0x840000:
                raw_s = bytes(cpu.mem_read(fmt_ptr, 96))
                events["logs"].append(raw_s[: raw_s.find(b"\0")].decode("utf-8", "replace"))
            cpu.reg_write(arm64.UC_ARM64_REG_PC, cpu.reg_read(arm64.UC_ARM64_REG_LR))
        elif addr == 0x1F9DA4:
            # Allocate LACS gain array into LAC_BUF
            dst = cpu.reg_read(arm64.UC_ARM64_REG_X0)
            cnt = cpu.reg_read(arm64.UC_ARM64_REG_X1)
            cpu.mem_write(dst, struct.pack("<QQQQ", LAC_BUF, cnt, LAC_BUF, cnt))
            cpu.reg_write(arm64.UC_ARM64_REG_PC, cpu.reg_read(arm64.UC_ARM64_REG_LR))
        elif addr == 0x2B15CC:
            # Replace PAC virtual call [LACS+0x6d0]->vtable[1](LACS+0x5b8) with direct call to thunk 0x2c699c
            events["delegate_calls"] += 1
            cpu.reg_write(arm64.UC_ARM64_REG_LR, 0x2B15E8)
            cpu.reg_write(arm64.UC_ARM64_REG_PC, 0x2C699C)
        elif addr == 0x2C69D8:
            # Replace pipe->get_stream() virtual call in 0x2c69a4
            cpu.reg_write(arm64.UC_ARM64_REG_X0, STREAM)
            cpu.reg_write(arm64.UC_ARM64_REG_PC, 0x2C69FC)
        elif addr in (0x2C6A18, 0x2C720C):
            # Replace 0x2c6cb0 (display max bright query) with synthetic code 0x0c0000 (786432)
            cpu.reg_write(arm64.UC_ARM64_REG_X0, 0x0C0000)
            cpu.reg_write(arm64.UC_ARM64_REG_PC, addr + 4)

    def hook_mmio(cpu, access, addr, size, value, _):
        events["mmio_writes"].append((addr - MMIO, value & 0xFFFFFFFF))

    m.hook_add(uc.UC_HOOK_CODE, hook_code)
    m.hook_add(uc.UC_HOOK_MEM_WRITE, hook_mmio, begin=MMIO + 0x6B4000, end=MMIO + 0x6E3FFF)

    def reset_state(*, blm_active: int, lac_ready: int, test_mode: int, lah_merged: int):
        events["logs"].clear()
        events["mmio_writes"].clear()
        events["delegate_calls"] = 0
        m.mem_write(BLM, bytes(0x30000))
        m.mem_write(LACS, bytes(0x10000))
        m.mem_write(LAH_BUF, bytes(0x8000))
        m.mem_write(LAC_BUF, bytes(0x4000))
        m.mem_write(MMIO + 0x6B4000, bytes(0x30000))
        # BLM fields: +0x8=pipe, +0xa0=enableLAC(bit4), +0xa8=LACS, +0xc0=active, +0x1d0=bcal_valid, +0x2485c=(36,56)
        m.mem_write(BLM + 0x08, struct.pack("<Q", PIPE))
        m.mem_write(BLM + 0xA0, struct.pack("<B", 0x10))
        m.mem_write(BLM + 0xA8, struct.pack("<Q", LACS))
        m.mem_write(BLM + 0xC0, struct.pack("<B", blm_active))
        m.mem_write(BLM + 0x1D0, struct.pack("<B", 1))
        m.mem_write(BLM + 0x2485C, struct.pack("<II", 36, 56))
        # STREAM fields: +0x0=MMIO base, +0x8=read_off(0), +0xc=write_off(0), +0x18=callback(0)
        m.mem_write(STREAM, struct.pack("<QIIQ", MMIO, 0, 0, 0))
        # LACS fields
        m.mem_write(LACS + 0x00, struct.pack("<QQQQ", LAH_BUF, N_ZONES, LAH_BUF, N_ZONES))
        m.mem_write(LACS + 0x20, struct.pack("<B", lah_merged))
        m.mem_write(LACS + 0x28, struct.pack("<III", N_ZONES, 36, 56))
        # Copy J604 LACS parameter struct into LACS+0x360..0x3a4
        m.mem_write(LACS + 0x360, lacs_const[0x10:0x58])
        m.mem_write(LACS + 0x5D8, struct.pack("<II", b1, b2))
        # LACS+0x5e0: bit0=poly_valid(1), bit1=lut_ready(1), bit2=gain_map_ready
        m.mem_write(LACS + 0x5E0, struct.pack("<B", 0x03 | (0x04 if lac_ready else 0)))
        m.mem_write(LACS + 0x6C8, struct.pack("<B", test_mode))
        m.mem_write(LACS + 0x6D0, struct.pack("<Q", BLM + 0x98))
        if lac_ready:
            m.mem_write(LACS + 0x5B8, struct.pack("<QQQQ", LAC_BUF, N_ZONES, LAC_BUF, N_ZONES))

    def call_fn(start: int, **regs) -> int:
        stop = STUBS + 0x200
        m.mem_write(stop, RET_INSN)
        m.reg_write(arm64.UC_ARM64_REG_SP, STACK)
        m.reg_write(arm64.UC_ARM64_REG_LR, stop)
        for k, v in regs.items():
            m.reg_write(getattr(arm64, "UC_ARM64_REG_" + k.upper()), v)
        m.emu_start(start, stop, count=2_000_000)
        assert m.reg_read(arm64.UC_ARM64_REG_PC) == stop
        return m.reg_read(arm64.UC_ARM64_REG_X0) & 0xFFFFFFFF

    # --- Replay A: 129-entry LUT builder (0x2b1648) + headroom scalar (0x2b1798) ---
    reset_state(blm_active=1, lac_ready=0, test_mode=0, lah_merged=0)
    call_fn(0x2B1648, x0=LACS)
    lut129 = struct.unpack("<129I", m.mem_read(LACS + 0x3A8, 129 * 4))
    reg_5ac, reg_5b0, reg_5b4 = struct.unpack("<III", m.mem_read(LACS + 0x5AC, 12))
    assert all(v == 0x40000 for v in lut129), "J604 polynomial [1,0..0] must yield flat 0x40000 LUT"
    assert (reg_5ac, reg_5b0, reg_5b4) == (0x1800000, 0x7FFFF, 0x1FFFFF)

    # Check 0x2b1798 headroom scalar for g_max = 0, +9% (737/8192), +25% across brightness codes
    headroom_checks = {}
    for label, g_val in [("0pct", 0.0), ("9pct_737", 737.0 / 8192.0), ("25pct_2048", 0.25)]:
        m.mem_write(LACS + 0x5E8, struct.pack("<f", g_val))
        outs = [call_fn(0x2B1798, x0=LACS, x1=bright) for bright in (0, 0x10000, 0xC0000, 0x1FFFFF)]
        assert len(set(outs)) == 1, "Flat J604 polynomial must make headroom scalar brightness-independent"
        expected = int(math.floor((1.0 / (1.0 + g_val)) * (1 << 24) + 0.5))
        assert abs(outs[0] - expected) <= 1
        headroom_checks[label] = {"reg_u1_24": hex(outs[0]), "ratio": round(outs[0] / (1 << 24), 6)}

    # --- Replay B: Block 60 SET (0x2d3e10) -> 0x2b138c -> 0x2c69a4 ---
    # Construct synthetic 36x56 LAC table: left 28 cols = 0, right 28 cols = 737 (+9.0%), plus probes
    synth_codes = np.zeros((36, 56), dtype=np.uint16)
    synth_codes[:, 28:] = 737  # 737/8192 = +8.9966%
    synth_codes[0, 0] = 655    # +7.9956%
    synth_codes[0, 1] = 2048   # +25.0%
    synth_codes[0, 2] = 3000   # exceeds +25% cap -> must clamp to 2048
    lac_blob = pack_lacs_v1(2, synth_codes.tobytes())
    expected_codes = np.minimum(synth_codes, 2048).ravel()

    # Case B1: lac_ready=0, blm_active=1 -> MUST SUCCEED and live-write MMIO!
    reset_state(blm_active=1, lac_ready=0, test_mode=0, lah_merged=0)
    m.mem_write(IN_BUF, lac_blob)
    m.mem_write(DESC, struct.pack("<IB3xI", 1, 0, len(lac_blob)))
    ret_b1 = call_fn(0x2D3E10, x0=BLM, x1=DESC, x4=IN_BUF, x5=len(lac_blob))
    assert ret_b1 == 0 and events["delegate_calls"] == 1
    assert (m.mem_read(LACS + 0x5E0, 1)[0] & 4) == 4
    stored_b1 = np.frombuffer(m.mem_read(LAC_BUF, N_ZONES * 2), "<u2")
    assert np.array_equal(stored_b1, expected_codes)
    # Verify exact MMIO write targets (0x6e1840..0x6e27fc + control regs, ZERO BCAL writes)
    mmio_dict_b1 = dict(events["mmio_writes"])
    assert len(events["mmio_writes"]) == 1008 + 6
    assert mmio_dict_b1[0x6E1840] == (655 | (2048 << 16))
    assert mmio_dict_b1[0x6E1844] == (2048 | (0 << 16))
    assert mmio_dict_b1[0x6E1840 + 14 * 4] == (737 | (737 << 16))
    assert mmio_dict_b1[0x6B5654] == 0x1C  # (b1=1 << 4) | (b2=12)
    assert mmio_dict_b1[0x6B5534] == 1
    assert mmio_dict_b1[0x6B5548] == 0x11110001
    assert mmio_dict_b1[0x6B5660] == int(headroom_checks["25pct_2048"]["reg_u1_24"], 16)
    assert mmio_dict_b1[0x6B5DE4] == 1
    assert not any(0x6B8800 <= a < 0x6D4640 or a == 0x6B4010 for a, _ in events["mmio_writes"])

    # Case B2: lac_ready=0, blm_active=0 -> updates RAM & bit2, defers MMIO write
    reset_state(blm_active=0, lac_ready=0, test_mode=0, lah_merged=0)
    m.mem_write(IN_BUF, lac_blob)
    m.mem_write(DESC, struct.pack("<IB3xI", 1, 0, len(lac_blob)))
    ret_b2 = call_fn(0x2D3E10, x0=BLM, x1=DESC, x4=IN_BUF, x5=len(lac_blob))
    assert ret_b2 == 0 and events["delegate_calls"] == 1 and len(events["mmio_writes"]) == 0
    assert (m.mem_read(LACS + 0x5E0, 1)[0] & 4) == 4

    # Case B3: lac_ready=1, test_mode=0 -> REJECTED with 0x80000100!
    reset_state(blm_active=1, lac_ready=1, test_mode=0, lah_merged=0)
    m.mem_write(IN_BUF, lac_blob)
    m.mem_write(DESC, struct.pack("<IB3xI", 1, 0, len(lac_blob)))
    ret_b3 = call_fn(0x2D3E10, x0=BLM, x1=DESC, x4=IN_BUF, x5=len(lac_blob))
    assert ret_b3 == 0x80000100 and events["delegate_calls"] == 0 and len(events["mmio_writes"]) == 0
    assert any("setting gain map not allowed" in s for s in events["logs"])

    # Case B4: lac_ready=1, test_mode=1 -> ALLOWED
    reset_state(blm_active=1, lac_ready=1, test_mode=1, lah_merged=0)
    m.mem_write(IN_BUF, lac_blob)
    m.mem_write(DESC, struct.pack("<IB3xI", 1, 0, len(lac_blob)))
    ret_b4 = call_fn(0x2D3E10, x0=BLM, x1=DESC, x4=IN_BUF, x5=len(lac_blob))
    assert ret_b4 == 0 and events["delegate_calls"] == 1 and len(events["mmio_writes"]) == 1014

    # --- Replay C: Boot-time deploy_lac (0x2c7c5c) CRC + one-shot ---
    # Valid CRC, lac_ready=0 -> succeeds
    reset_state(blm_active=1, lac_ready=0, test_mode=0, lah_merged=0)
    m.mem_write(IN_BUF, lac_blob)
    call_fn(0x2C7C5C, x0=BLM, x1=0, x2=IN_BUF, x3=len(lac_blob))
    assert (m.mem_read(LACS + 0x5E0, 1)[0] & 4) == 4 and events["delegate_calls"] == 1
    assert np.array_equal(np.frombuffer(m.mem_read(LAC_BUF, N_ZONES * 2), "<u2"), expected_codes)

    # Corrupted CRC -> fails CRC check, bit 2 stays 0
    reset_state(blm_active=1, lac_ready=0, test_mode=0, lah_merged=0)
    bad_blob = bytearray(lac_blob)
    bad_blob[-1] ^= 0x01
    m.mem_write(IN_BUF, bytes(bad_blob))
    call_fn(0x2C7C5C, x0=BLM, x1=0, x2=IN_BUF, x3=len(bad_blob))
    assert (m.mem_read(LACS + 0x5E0, 1)[0] & 4) == 0 and events["delegate_calls"] == 0
    assert any("CRC check failed" in s for s in events["logs"])

    # --- Replay D: Block 59 SET (0x2d4220) + update_lac (0x2c7c38) + reset_lah (0x2c7bbc) ---
    # Inverse power-law for +9.0% (code 737) on right half, 0 on left half
    g_target = 737.0 / 8192.0
    h_9pct = int(round((math.log1p(g_target) ** (1.0 / power)) * divisor / factor))
    synth_lah = np.zeros((36, 56), dtype=np.uint64)
    synth_lah[:, 28:] = h_9pct
    lah_blob = pack_lacs_v1(8, synth_lah.tobytes())

    # Start with lac_ready=1 (already initialized at boot!) & blm_active=1 & lah_merged=0
    reset_state(blm_active=1, lac_ready=1, test_mode=0, lah_merged=0)
    m.mem_write(IN_BUF, lah_blob)
    m.mem_write(DESC, struct.pack("<IB3xI", 1, 0, len(lah_blob)))
    ret_d1 = call_fn(0x2D4220, x0=BLM, x1=DESC, x4=IN_BUF, x5=len(lah_blob))
    assert ret_d1 == 0 and m.mem_read(LACS + 0x20, 1)[0] == 1
    assert np.array_equal(np.frombuffer(m.mem_read(LAH_BUF, N_ZONES * 8), "<u8"), synth_lah.ravel())

    # Second Block 59 SET -> ignored ("history only allowed to be merged once")
    ret_d2 = call_fn(0x2D4220, x0=BLM, x1=DESC, x4=IN_BUF, x5=len(lah_blob))
    assert ret_d2 == 0 and any("history only allowed to be merged once" in s for s in events["logs"])
    assert np.array_equal(np.frombuffer(m.mem_read(LAH_BUF, N_ZONES * 8), "<u8"), synth_lah.ravel())

    # Call update_lac (0x2c7c38) with lac_ready=1 & blm_active=1 -> recomputes & live-writes MMIO!
    events["mmio_writes"].clear()
    events["delegate_calls"] = 0
    ret_d3 = call_fn(0x2C7C38, x0=BLM)
    assert ret_d3 == 0 and events["delegate_calls"] == 1 and len(events["mmio_writes"]) == 1014
    lac_from_lah = np.frombuffer(m.mem_read(LAC_BUF, N_ZONES * 2), "<u2").reshape(36, 56)
    assert np.all(lac_from_lah[:, :28] == 0) and np.all(lac_from_lah[:, 28:] == 737)
    mmio_dict_d3 = dict(events["mmio_writes"])
    assert mmio_dict_d3[0x6B5660] == int(headroom_checks["9pct_737"]["reg_u1_24"], 16)
    assert mmio_dict_d3[0x6B5DE4] == 1

    # Call reset_lah (0x2c7bbc) -> live-clears LAC to 0 and headroom to 1.0, keeps LACS+0x20 == 1
    events["mmio_writes"].clear()
    events["delegate_calls"] = 0
    ret_d4 = call_fn(0x2C7BBC, x0=BLM)
    assert ret_d4 == 0 and events["delegate_calls"] == 1
    assert np.all(np.frombuffer(m.mem_read(LAH_BUF, N_ZONES * 8), "<u8") == 0)
    assert np.all(np.frombuffer(m.mem_read(LAC_BUF, N_ZONES * 2), "<u2") == 0)
    assert dict(events["mmio_writes"])[0x6B5660] == 0x1000000
    assert m.mem_read(LACS + 0x20, 1)[0] == 1  # one-shot merge flag is NOT cleared by reset_lah

    # --- Replay E: write_lac_cfgs (0x2c7014) via 0x2c6f6c + M3 Thumb 0x103158..0x1031a4 ---
    reset_state(blm_active=1, lac_ready=1, test_mode=0, lah_merged=0)
    call_fn(0x2B1648, x0=LACS)  # populate 129-entry LUT + 0x5ac/5b0/5b4
    m.mem_write(LAC_BUF, np.full(N_ZONES, 737, dtype="<u2").tobytes())
    m.mem_write(LACS + 0x5E8, struct.pack("<f", g_target))
    m.mem_write(MMIO + 0x6B4010, struct.pack("<I", 0x1103C))  # BCAL bits 2..5 = 0x3c, bit 6 = 0
    events["mmio_writes"].clear()
    call_fn(0x2C6F6C, x0=BLM, x1=STREAM)
    mmio_dict_e = dict(events["mmio_writes"])
    assert mmio_dict_e[0x6B4730] == 0x1800000
    assert mmio_dict_e[0x6B4734] == 0x7FFFF
    assert all(mmio_dict_e[0x6B4738 + i * 4] == 0x40000 for i in range(129))
    assert mmio_dict_e[0x6B567C] == 0x1FFFFF
    assert mmio_dict_e[0x6B5DE4] == 0x111
    assert mmio_dict_e[0x6B4010] == 0x1107C  # ONLY bit 6 added; bits 2..5 (0x3c) preserved!

    # M3 Thumb replay: 0x103158..0x1031a4 (shadow commit + bit-6 gated copy 0x6b565c->0x6b4724, 0x6b5668->0x6b472c)
    blob = m3_image(raw)
    m3 = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    m3.mem_map(M3_CODE, 0x9000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m3.mem_write(M3_CODE, blob)
    m3.mem_map(0x10000000, 0x12000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m3.mem_map(0x406B4000, 0x2000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m3_writes = []

    def m3_hook(cpu, access, addr, size, value, _):
        m3_writes.append((addr, value & 0xFFFFFFFF))

    m3.hook_add(uc.UC_HOOK_MEM_WRITE, m3_hook, begin=0x406B4000, end=0x406B5FFF)
    m3_results = {}
    for bit6 in (0, 1):
        m3_writes.clear()
        m3.mem_write(0x406B4010, struct.pack("<I", 0x1103C | (bit6 << 6)))
        m3.mem_write(0x406B565C, struct.pack("<I", 0x0000001C))
        m3.mem_write(0x406B5668, struct.pack("<I", int(headroom_checks["9pct_737"]["reg_u1_24"], 16)))
        m3.reg_write(arm32.UC_ARM_REG_R5, 0x406B5650)
        m3.emu_start(0x103184 | 1, 0x1031A4, count=256)
        assert m3.reg_read(arm32.UC_ARM_REG_PC) == 0x1031A4
        m3_results[f"bit6_{bit6}"] = [(hex(a), hex(v)) for a, v in m3_writes]
    assert m3_results["bit6_0"] == []
    assert m3_results["bit6_1"] == [
        ("0x406b4724", "0x1c"),
        ("0x406b472c", headroom_checks["9pct_737"]["reg_u1_24"]),
    ]

    return {
        "lacs_lut129_all_0x40000": True,
        "headroom_scalar": headroom_checks,
        "block60_blm_active_when_unloaded": "SUCCEEDS (live MMIO write, 1008 LUT words + 6 regs)",
        "block60_blm_inactive_when_unloaded": "SUCCEEDS (RAM updated, MMIO deferred)",
        "block60_when_already_loaded_customer_fused": "REJECTED 0x80000100 (setting gain map not allowed)",
        "block60_when_already_loaded_test_mode": "SUCCEEDS (requires iomfb_lacs_test gated by 0x33b420)",
        "deploy_lac_crc_verified": True,
        "lah_9pct_counter": h_9pct,
        "block59_merge_once_then_update_lac_live": "SUCCEEDS even when lac_ready=1 and BLM+0xc0=1",
        "reset_lah_clears_live_but_keeps_merge_flag": True,
        "write_lac_cfgs_preserves_bcal_bits_2_5": True,
        "m3_bit6_latch": m3_results,
    }


def main() -> None:
    report = {
        "bics_daemon": inspect_bics_daemon(),
        "kernel_gates": inspect_kernel_gates(),
        "dcp_and_m3_replay": replay_dcp_and_m3(),
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
