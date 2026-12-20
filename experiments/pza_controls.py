"""J604 26D5036g: read live feature flags, replay BLM callbacks in Unicorn RAM only."""

import ctypes as c
import json
import re
import struct
import subprocess
from pathlib import Path

from bcal_postpack import (
    BANK,
    CTRL,
    END,
    LIMIT,
    META,
    OBJ,
    OUTPUT,
    PC,
    SIZE,
    SLOTS,
    STACK,
    WORK,
    N,
    X,
    banks,
    check,
    configure,
    fixture,
    get,
    put,
    registry,
    run,
    scalar,
    uc,
)
from capstone import CS_ARCH_ARM64, CS_MODE_ARM, Cs
from lac_read import validate


def live(names):
    (product,) = registry("-p", "IODeviceTree", "-r", "-d", "1", "-n", "product")
    panel = product["coverglass-serial-number"].decode()
    (fb,) = [
        s
        for s in registry("-r", "-d", "1", "-c", "IOMobileFramebuffer")
        if s.get("IOMFBSupports2DBL") is True
        and panel
        and panel in s.get("Panel_ID", "")
    ]
    result = {}
    for name in names:
        v = fb.get(name)
        result[name] = (
            v if isinstance(v, int) else ("other" if name in fb else "absent")
        )
    return result


def loader():
    # Do not launch the loader. Resolve fixed CFString slots in both slices.
    path = "/usr/bin/IOMFB_FDR_Loader"
    fat = Path(path).read_bytes()
    check(struct.unpack_from(">II", fat) == (0xCAFEBABE, 2), "loader fat header")
    sites = {}
    for idx, arch in enumerate(("arm64e", "arm64e.x1")):
        off, length = struct.unpack_from(">II", fat, 16 + 20 * idx)
        data = fat[off : off + length]
        for slot, name in [
            (0x45100, b"IOMFBCalDataCustomLocation"),
            (0x45180, b"IOMFBCalIdxOverride"),
            (0x451A0, b"color-accuracy-index"),
        ]:
            ptr = struct.unpack_from("<I", data, slot + 16)[0]
            check(data[ptr : ptr + len(name) + 1] == name + b"\0", "loader key")
        asm = subprocess.check_output(["otool", "-arch", arch, "-tvV", path], text=True)
        lines = asm.splitlines()
        j = next(
            i for i, l in enumerate(lines) if "_os_variant_has_internal_content" in l
        )
        check(
            "cbz\tw0," in lines[j + 5]
            and "cmp\tw8, #0x69" in lines[j + 8]
            and int(lines[j + 5].split(", ")[1], 16) > int(lines[j + 8].split()[0], 16)
            and 'literal pool for: ""' in lines[j - 1],
            "option branch",
        )
        k = next(
            i
            for i, l in enumerate(lines)
            if "/AppleInternal/System/Library/Display/" in l
        )
        check(
            "/System/Library/Display/%s/%d-*" in lines[k - 2]
            and "csel\tx2, x9, x8, ne" in lines[k + 1]
            and all(
                f"#0x{a:x} ; Objc cfstring" in lines[k - b]
                for a, b in [(0x100, 23), (0x180, 17), (0x1A0, 9)]
            ),
            "directory selection",
        )
        sites[arch] = {
            "variant_call": lines[j].split()[0],
            "directory_select": lines[k + 1].split()[0],
        }
    variant = c.CDLL(None).os_variant_has_internal_content
    variant.argtypes, variant.restype = [c.c_char_p], c.c_bool
    return {"current_process_internal_content": variant(b""), "inspected": sites}


def controls(d):
    # Registration calls with a constant property ID and direct callback or null.
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    result = {}
    start = 0x2CF970
    recent = []
    for at, _, op, args in md.disasm_lite(d[start:0x2D09B0], start):
        if op == "bl" and args in ("#0x1a31b0", "#0x21dbfc"):
            seq = " ".join(recent[-10:])
            i = int(re.findall(r"mov w1, #(0x[0-9a-f]+)", seq)[-1], 16)
            ptr = struct.unpack_from("<I", d, 0x870E78 + (i - 301) * 8)[0]
            name = d[ptr : d.index(b"\0", ptr)].decode()
            handler = None
            if "mov x3, xzr" not in seq:
                page, off = re.findall(
                    r"adrp x16, #(0x\w+) add x16, x16, #(0x\w+)", seq
                )[-1]
                check("mov x3, x16" in seq, "callback argument")
                handler = int(page, 16) + int(off, 16)
            result[i] = {
                "name": name,
                "site": hex(at),
                "callback": hex(handler) if handler else None,
            }
            recent.clear()
        else:
            recent.append(op + " " + args)
    check(
        set(result)
        == {196, 198, 199, 200, 201, 202, 203, 204, 206, 207, 245, 246, 247},
        "registration set",
    )
    return result


def boot_controls(d, m, state, baseline):
    """Feed DCP-produced mode bits to the corresponding Thumb branch in private RAM."""
    from pza_m3 import CODE, RAM, image, reg
    from pza_m3 import STACK as MSP

    blob = image(b"\0" * 4096 + d)
    mc = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    mc.mem_map(CODE, 0x9000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    mc.mem_write(CODE, blob)
    mc.mem_map(RAM, 0x12000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)

    def intercept(cpu, at, size, events):
        events.append(hex(at))
        cpu.reg_write(reg.UC_ARM_REG_R0, 1)
        cpu.reg_write(reg.UC_ARM_REG_PC, cpu.reg_read(reg.UC_ARM_REG_LR))

    events = []
    for fn in (0x10583A, 0x1058CC):
        mc.hook_add(uc.UC_HOOK_CODE, intercept, events, begin=fn, end=fn)
    m.mem_map(0x2CB000, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(0x2CB000, d[0x2CB000:0x2CC000])
    port = META + 0x36200
    ext = META + 0x38000
    m.mem_write(OBJ, state)
    put(m, OBJ + 0x346, "B", 1)
    put(m, OBJ + 0xF9A, "B", 1)
    # BLM resource loaded by 0x2b2e50. See pza_split.py for the descriptor replay.
    m.mem_map(OUTPUT + 0x7A4000, 0x5000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    put(m, META + 0x28, "I", 0x7A4000)
    check(banks(m) == baseline[3], "required preloaded tables")
    examples = []
    count = 0
    # Insert results at the two property getter returns. Force bit 18 off;
    # leave unrelated mode bits at their default or synthetic zero.
    from itertools import product

    for disable, pg, ah, limit, nibble in product(
        range(2), range(2), range(3), range(3), range(16)
    ):
        put(m, OBJ + 0xA0, "B", (0, 2, 6)[ah])
        put(m, OBJ + 0xA2, "B", limit)
        put(m, OUTPUT + CTRL, "I", nibble << 2)
        run(
            m,
            0x2CB920,
            0x2CB930,
            x0=disable,
            sp=STACK,
            x19=port,
            x20=OBJ,
            x21=OBJ + 0x27F7D,
            x24=ext,
        )
        run(m, 0x2CB96C, 0x2CB97C)
        run(m, 0x2CB9BC, 0x2CB9C0)
        run(m, 0x2CBA30, 0x2CBA48, x0=pg)
        run(m, 0x2CBA70, 0x2CBA80)
        run(m, 0x2CBAF4, 0x2CBC04)
        word = scalar(m, 0x7A4C34)
        want = (
            1
            | (3 * (1 - disable) << 16)
            | (pg << 21)
            | (1 << 19)
            | (1 << 15)
            | (1 << 12)
            | (1 << 10)
            | (0, 8, 24)[ah]
            | (0, 2, 6)[limit]
        )
        check(word == want, f"mailbox packing {word:x} expected {want:x}")
        check(
            scalar(m, CTRL) == nibble << 2
            and scalar(m, LIMIT) == 20646
            and banks(m) == baseline[3],
            "unexpected output change",
        )
        mc.mem_write(RAM + 0xC34, struct.pack("<I", word))
        mc.reg_write(reg.UC_ARM_REG_SP, MSP)
        mc.reg_write(reg.UC_ARM_REG_R5, RAM)
        mc.reg_write(reg.UC_ARM_REG_R8, 0)
        events.clear()
        mc.emu_start(0x105A1F, 0x105AB4, count=100)
        check(
            mc.reg_read(reg.UC_ARM_REG_PC) == 0x105AB4
            and events == ([] if disable else ["0x10583a", "0x1058cc"]),
            "M3 branch",
        )
        if (pg, ah, limit, nibble) == (1, 2, 1, 15):
            examples.append(
                {
                    "disable": disable,
                    "synthetic_control": hex(word),
                    "calls": list(events),
                }
            )
        count += 1
    put(m, META + 0x28, "I", 0)
    # Separate branch controls, deliberately not attributed to a property.
    independent = []
    for alternate, bits in product(range(2), range(4)):
        mc.mem_write(RAM + 0xC34, struct.pack("<I", (alternate << 18) | (bits << 16)))
        mc.reg_write(reg.UC_ARM_REG_R5, RAM)
        events.clear()
        end = 0x105A7E if alternate else 0x105AB4
        mc.emu_start(0x105A1F, end, count=100)
        expected = (
            []
            if alternate
            else [hex(pc) for flag, pc in [(2, 0x10583A), (1, 0x1058CC)] if bits & flag]
        )
        check(
            mc.reg_read(reg.UC_ARM_REG_PC) == end and events == expected,
            "isolated selector",
        )
        independent.append([alternate, bits, list(events)])
    return {"cases": count, "examples": examples, "branch_controls": independent}


def brightness_handler(d, m):
    # Inspect resolved method slots and replay only flag operations. No indirect
    # calls into peripheral objects, firmware service, or display client.
    for ptr, target in [
        (0x8A0970, 0x207C14),
        (0x8A0978, 0x207BF8),
        (0x875348, 0x251528),
        (0x875358, 0x2514C8),
    ]:
        check(struct.unpack_from("<I", d, ptr)[0] == target, "method target")
    for base in (0x207000, 0x251000):
        m.mem_map(base, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.mem_write(base, d[base : base + 4096])
    handler, owner = META + 0x39000, META + 0x3A000
    outcomes = []
    for enabled in [0, 1]:
        put(m, handler + 0x10, "B", 2)
        put(m, handler + 0x68, "B", enabled)
        put(m, owner + 0x20, "I", 0)
        for request in [1, 0, 0, 1]:
            run(m, 0x207BF8, END, x0=handler, lr=END)
            before = m.reg_read(X)
            run(m, 0x207C4C, 0x207C5C, x19=handler, x21=request)
            if not (m.reg_read(X + 9) & 1):
                run(m, 0x207C60, 0x207C84)
            run(m, 0x207BF8, END, x0=handler, lr=END)
            after = m.reg_read(X)
            check(after == (enabled & request), "effective value")
            if before != after:
                run(m, 0x2514C8, 0x2514E0, x0=owner + 0x88)
            flags = get(m, owner + 0x20, "I")[0]
            check(flags == (0x440 if before != after else 0), "WPC flags")
            outcomes.append([enabled, request, after, hex(flags)])
            put(m, owner + 0x20, "I", 0)
    return outcomes


def replay(d, props):
    m, state, _ = fixture()
    check(
        props[206]["callback"] is None and props[207]["callback"] is None,
        "getter-only sites",
    )
    check(get(m, OBJ + 0x1D0, "B") == (1,), "valid input")

    # Peripheral/firmware services are not executed. Supply a private stream
    # for the counter reset and standby field. Stop before any standby RPC.
    def stub(cpu, at, size, pair):
        resume, value = pair
        if value is not None:
            cpu.reg_write(X, value)
        cpu.reg_write(PC, resume)

    arg, meta, port = META + 0x36000, META + 0x36100, META + 0x36200
    for start, resume, val in [
        (0x2D8164, 0x2D8168, None),
        (0x2D81C4, 0x2D81C8, None),
        (0x2D0BC0, 0x2D0BE8, port),
        (0x2D09DC, 0x2D09E0, 1),
        (0x2D09F0, 0x2D0A18, port),
    ]:
        m.hook_add(uc.UC_HOOK_CODE, stub, (resume, val), begin=start, end=start)
    put(m, port, "QIIQQ", OUTPUT, 0, 0, 0, 0)
    put(m, meta, "I", 1)

    def outputs(copy):
        m.mem_write(BANK, bytes(0x6C000))
        tr, _ = configure(m, copy, mode=copy[0xA0])
        check(sum(p in SLOTS for p, v in tr) == N * 13, "did not repack")
        return (scalar(m, CTRL) & 60, scalar(m, LIMIT), scalar(m, 0x6B44C8), banks(m))

    baseline = outputs(state)
    check(baseline[:3] == (60, 20646, 0x20104), "original config")
    blank = bytearray(state)
    blank[WORK - OBJ : WORK - OBJ + SIZE] = bytes(SIZE)
    neutral = outputs(bytes(blank))
    check(
        neutral[:3] == baseline[:3]
        and all(not any(a) for a in neutral[3])
        and all(a != b for a, b in zip(baseline[3], neutral[3])),
        "positive control",
    )
    tests = []
    for i, values in {
        196: [0, 1, 2],
        198: [0, 220],
        199: [0, 1],
        200: [0, 1, 2],
        201: [0, 1, 2],
        202: [0, 1],
        203: [0, 1],
        204: [0, 1],
        245: [0, 1],
        246: [0, 1],
        247: [0, 1],
    }.items():
        for active in [0, 1] if i == 196 else [1]:
            for value in values:
                m.mem_write(OBJ, state)
                put(m, OBJ + 0x20, "I", 0)
                put(m, OBJ + 0xC0, "B", active)
                put(m, OBJ + 0x346, "B", 1)
                put(m, OBJ + 0xA0, "B", 6)
                put(m, arg + 64, "I", value)
                put(m, META + 0x28, "I", 0)
                put(m, OUTPUT + 0xC34, "I", 0x800)
                put(m, OUTPUT + 0x1048, "I", 7)
                before = bytes(m.mem_read(OBJ, 0x30000))
                stores = []

                def record(cpu, access, addr, size, val, ctx, stores=stores):
                    stores.append((hex(addr - OUTPUT), val))

                hook = m.hook_add(
                    uc.UC_HOOK_MEM_WRITE, record, begin=OUTPUT, end=OUTPUT + 0x71FFFF
                )
                stop = 0x2D0A94 if i == 247 else END
                run(
                    m,
                    int(props[i]["callback"], 16),
                    stop,
                    x0=OBJ,
                    x1=arg,
                    x2=meta,
                    sp=STACK,
                    lr=END,
                )
                m.hook_del(hook)
                status = m.reg_read(X) & 0xFFFFFFFF if stop == END else None
                check(
                    status
                    == (None if i == 247 else 0x8000000A if i == 196 and active else 0),
                    "return",
                )
                after = bytes(m.mem_read(OBJ, 0x30000))
                diffs = {
                    hex(n): b for n, (a, b) in enumerate(zip(before, after)) if a != b
                }
                check(
                    not after[0x20] & 2
                    and before[0xC4:0x1D1] == after[0xC4:0x1D1]
                    and before[0xF9C : 0xF9C + SIZE] == after[0xF9C : 0xF9C + SIZE],
                    "BCAL object",
                )
                check(
                    all(p in ("0xc34", "0x1048") for p, v in stores),
                    "extra stream write",
                )
                check(outputs(after) == baseline, "PZA outputs changed")
                tests.append(
                    {
                        "key": i,
                        "active": active,
                        "value": value,
                        "changed_bytes": diffs,
                        "stream": stores,
                        "status": hex(status) if status is not None else "partial",
                    }
                )
    check(outputs(state) == baseline, "repeatability")
    return {
        "tests": tests,
        "boot": boot_controls(d, m, state, baseline),
        "brightness": brightness_handler(d, m),
        "same_mask": 60,
        "same_limit": 20646,
        "same_counts": 0x20104,
        "same_bank_words": N * 13,
        "both_banks_changed_when_zeroed": True,
    }


def main():
    d = validate()[4096:]
    props = controls(d)
    keys = [v["name"] for v in props.values()] + [
        "IOMFBCalDataCustomLocation",
        "IOMFBCalIdxOverride",
        "IOMFBBrightnessCompensationEnable",
        "calibrationType",
        "IOMFBSupports2DBL",
    ]
    info = {
        "live": live(keys),
        "loader": loader(),
        "registration": props,
        "replay": replay(d, props),
    }
    print(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
