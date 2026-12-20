"""Locate the destination of the 2800-word PCC2D calibration option.

Only dyld_info disassembly and Unicorn RAM. No display connection, calibration
client, power request, hardware access, or external payload file.
"""

import json
import plistlib
import struct
import subprocess

from bcal_isolation import (
    DATA,
    META,
    OBJ,
    OUTPUT,
    STACK,
    STREAM,
    get,
    machine,
    put,
    run,
)
from pza_inputs import PERM, PROFILE, at, check, md, segs, string, validate
from pza_m3 import CODE, RAM, reg, uc

FB = "/System/Library/PrivateFrameworks/IOMobileFramebuffer.framework/Versions/A/IOMobileFramebuffer"
WS = "/System/Library/PrivateFrameworks/SkyLight.framework/Versions/A/Resources/WindowServer"
LED = 0x504000
N = 2800


def user_path():
    def dump(option):
        return subprocess.check_output(["/usr/bin/dyld_info", option, FB], text=True)

    check("F3A2E509-2787-3BDA-87B0-90E19D4A5287" in dump("-uuid"), "framework build")
    asm = {}
    labels = {}
    name = None
    for ln in dump("-disassemble").splitlines():
        if ln.startswith("_") and ln.endswith(":"):
            name = ln[:-1]
        elif ln.startswith("0x"):
            a, cmd = ln.split(None, 1)
            a = int(a, 16)
            if name is not None:
                labels[name] = a
                name = None
            asm[a] = " ".join(cmd.split(";")[0].split())
    start = labels["_IOMobileFramebufferCalibrationToolboxCommand"]

    def ins(a):
        return asm[start + a - 0xCCBEE0]

    for p, t in [
        (0xCCC578, "mov w8, #0x2bc0"),
        (0xCCC57C, "cmp x24, x8"),
        (0xCCC5DC, "ldr x8, [x20, #0xf58]"),
        (0xCCC5EC, "mov w1, #0x16"),
        (0xCCC5F0, "mov w3, #0x28"),
        (0xCCC5FC, "blraaz x8"),
        (0xCCC400, "mov w3, #0x1"),
        (0xCCC430, "b _UserCalibration_SetCalibrationData"),
        (0xCCC24C, "bl _UserCalibration_ReadEAN"),
        (0xCCC670, "mov w3, #0x0"),
        (0xCCC674, "bl _UserCalibration_SetCalibrationData"),
        (0xCCC7C8, "mov w3, #0x1"),
        (0xCCC7CC, "bl _UserCalibration_SetCalibrationData"),
        (0xCCC7DC, "bl _UserCalibration_WriteEAN"),
        (0xCCCBE0, "ldr x8, [x20, #0xe20]"),
        (0xCCCBEC, "mov w1, #0x0"),
        (0xCCCC30, "bl _parser_setcallbacks"),
        (0xCCCC38, "mov w1, #0x1"),
        (0xCCCC3C, "bl _parser_set_parse_all"),
        (0xCCCC80, "bl _parser_process_adcl_data"),
        (0xCCCCA4, "ldr x8, [x20, #0xe20]"),
        (0xCCCCB0, "mov w1, #0x1"),
        (0xCCBE6C, "ldr x8, [x0, #0xf58]"),
        (0xC9C964, "mov w8, #0x1c7b"),
        (0xC9C970, "cmp w8, #0x1"),
        (0xC9CD68, "mov w0, #0x2f"),
        (0xC9CD6C, "mov w2, #0x120"),
    ]:
        check(ins(p) == t, hex(p))
    check(
        "#0xf58" in asm[labels["_IOMobileFramebufferSetBlock"] + 4]
        and "#0xe20" in asm[labels["_IOMobileFramebufferRequestPowerChange"] + 4],
        "callback slots",
    )
    base = min(seg[0] for seg in segs)
    ent = plistlib.loads(
        subprocess.check_output(
            ["/usr/bin/codesign", "-d", "--entitlements", "-", "--xml", WS],
            stderr=subprocess.DEVNULL,
        )
    )
    check(ent.get(PERM) is True and ent.get(PROFILE) == "windowserver", "WS profile")
    allowed = {22: [], 24: [], 47: []}
    for i in range(5):
        row = 0x862E680 + 16 * i
        length = at(row + 8, "I")[0]
        check(0 < length < 100, "profile length")
        ids = at(base + at(row, "I")[0], f"{length}I")
        for k, profiles in allowed.items():
            if k in ids:
                profiles.append(string(base + at(0x862E648 + 8 * i, "I")[0]))
    check(
        allowed == {22: ["windowserver"], 24: [], 47: ["iomfb_fdr_loader"]},
        "allowed blocks",
    )
    desc = {}
    for k in (22, 24, 47):
        p = base + at(0x8632A20 + 16 * k, "I")[0]
        desc[k] = [hex(p & 0xFFFFFFFF), *at(p, "IHH")]
    check(
        desc[22] == ["0x7b1bbb0", 1, 16, 24] and desc[47] == ["0x7b1bbf0", 1, 272, 268],
        "AP descriptors",
    )
    return {
        "toolbox_payload_bytes": N * 4,
        "toolbox_direct_block": 22,
        "block_descriptors": desc,
        "adcl_bcal_block": 47,
        "windowserver_signed_profile": ent[PROFILE],
        "release_block_profiles": allowed,
        "toolbox_adcl_calls": [
            {"source": "input", "power_request": True, "direct_write_ean": False},
            {"source": "read_ean", "power_request": False, "direct_write_ean": False},
            {"source": "input", "power_request": True, "direct_write_ean": True},
        ],
    }


def links(d):
    def word(a):
        return struct.unpack_from("<I", d, a)[0]

    check(
        d[0x83D783:].startswith(b"LED\0")
        and d[0x84562B:].startswith(b"iomfb_pcc2d_mode\0"),
        "mode and resource",
    )
    prop = word(0x870E78 + 8 * (124 - 301))
    check(
        d[prop:].startswith(b"NormalModeEnable\0")
        and d[0x842A86:].startswith(b"set_run_mode_safe\0"),
        "run mode",
    )
    for p, addr in [
        (0x87F1B0 + 0x750, 0x30FFEC),
        (0x880540 + 0x7C8, 0x2FDB50),
        (0x880540 + 0x3D0, 0x300A6C),
        (0x87D2B8 + 0x108, 0x2E38DC),
        (0x87A088 + 0x20, 0x2B2FF4),
    ]:
        check(word(p) == addr, "target vtable")
    for p, expected in [
        (0x267618, "x16, x16, #0x400"),
        (0x267634, "w1, #0x7c"),
        (0x2684C4, "x17, #0x750"),
        (0x310048, "w1, #0x7c"),
        (0x31005C, "w8, #2"),
        (0x310060, "w9, #4"),
        (0x310188, "w25, [x19, #0x3eb4]"),
        (0x310210, "#0x30b714"),
        (0x2EAD04, "w8, #0x16"),
        (0x2EAD24, "w8, #0x28"),
        (0x2EAD84, "x16, x16, #0x488"),
        (0x2EB4F4, "w0, #3"),
        (0x2EB568, "x9, [x16, #0x108]"),
        (0x300A6C, "x0, [x0, #0x3d90]"),
        (0x32257C, "x0, [x19, #0x3da0]"),
        (0x324F0C, "w9, [x8, #0x40]"),
        (0x2E35E0, "w1, #0xad"),
        (0x2E36BC, "w8, [x0, #0x47]"),
        (0x2E3700, "w8, [x0, #0x48]"),
        (0x2E9FA4, "#0x2e65f0"),
        (0x2E65DC, "#0x2e65f0"),
    ]:
        check(next(md.disasm_lite(d[p : p + 4], p))[3] == expected, f"link {p:x}")


def led_m3(d, config):
    # Keep the packed address convention of pza_m3 and pza_mapper.
    p, kind, lo = struct.unpack_from("<III", d, 0x87A148)
    q, kind2, n = struct.unpack_from("<III", d, 0x87A168)
    check(
        (p, kind, lo, q, kind2, n)
        == (0x3E8C6C, 0x400000, 0x3D4, p + lo, 0x400000, 0x7F12),
        "LED M3",
    )
    m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    m.mem_map(CODE, 0x9000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(CODE, d[p : q + n])
    m.mem_map(RAM, 0x20000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    put(m, RAM + 0xB574, "I", config)
    m.reg_write(reg.UC_ARM_REG_R0, RAM)
    m.emu_start(0x101069, 0x10114C, count=500)
    check(m.reg_read(reg.UC_ARM_REG_PC) == 0x10114C, "decode")
    flag = get(m, RAM + 0xCD74, "B")[0]
    m.emu_start(0x102019, 0x102022, count=8)
    check(m.reg_read(reg.UC_ARM_REG_PC) == 0x102022, "flag read")
    m.emu_start(0x102023, 0x10205E, count=1)
    branch = m.reg_read(reg.UC_ARM_REG_PC)
    check(branch == (0x102024 if flag else 0x102034), "LED worker")
    m.reg_write(reg.UC_ARM_REG_R11, RAM + 0xCD59)
    m.emu_start(0x101215, 0x101222, count=5)
    check(m.reg_read(reg.UC_ARM_REG_R8) == LED + 0x390C, "shared path")
    return flag, hex(branch)


def destination(d, bypass):
    m = machine(extra_code=((0x2B2000, 8192), (0x2E3000, 0x9000)))
    run(m, 0x2B2FF4, 0x2B2094, sp=STACK, x0=META, x1=0x5FA0, x2=0x5FA8, x3=0)
    check(get(m, META + 0x28, "I") == (LED,), "LED shared base")
    m.mem_map(OUTPUT + LED, 0xC000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    put(m, STREAM, "Q", OUTPUT)
    put(m, OBJ + 0x40, "I", LED)
    put(m, OBJ + 0x48, "B", bypass)
    put(m, OBJ + 0x4C, "I", 3)
    run(m, 0x2E62B0, 0x2E6310, x20=OBJ, x21=STREAM, x22=0, x23=0)
    config = get(m, OUTPUT + LED + 0xB574, "I")[0]
    values = struct.pack("<2800I", *range(1, N + 1))
    m.mem_write(DATA, values)
    # Only the conditional vtable target after mode 3 and its ordinary writeback.
    run(m, 0x2E38DC, 0x2E391C, x0=OBJ, x1=DATA, x2=N)
    pending = get(m, OBJ + 0x20, "I")[0]
    writes = []

    def record(cpu, kind, addr, n, v, ctx):
        writes.append((addr - OUTPUT, n, v))

    m.hook_add(uc.UC_HOOK_MEM_WRITE, record, begin=OUTPUT, end=OUTPUT + 0x900000)
    run(m, 0x2E65F0, 0x2E6708, x0=OBJ, x1=STREAM, sp=STACK)
    expected = [(LED + 0x390C + 4 * i, 4, i + 1) for i in range(N)] + [
        (LED + 0xB584, 4, 1)
    ]
    check(writes == (expected if bypass else []), "writeback destination")
    flag, branch = led_m3(d, config)
    check(flag == bypass and pending == 4 * bypass, "mode gate")
    return {
        "bypass": bypass,
        "pending": pending,
        "led_config": hex(config),
        "data_words": N if writes else 0,
        "data_range": [hex(writes[0][0]), hex(writes[-2][0])] if writes else None,
        "notify": hex(writes[-1][0]) if writes else None,
        "m3_branch": branch,
    }


def main():
    d = validate()[4096:]
    links(d)
    print(
        json.dumps(
            {"host": user_path(), "pcc_mode3": [destination(d, k) for k in (0, 1)]},
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
