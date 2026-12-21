"""Trace J604 display diagnostics without opening a device connection."""

import json
import re
import struct
import subprocess

from pza_inputs import at, check, im, md, segs, validate, where
from pza_switch_paths import op, u32

FRAMEBUFFER = "/System/Library/PrivateFrameworks/IOMobileFramebuffer.framework/IOMobileFramebuffer"
KERNEL_BASE = min(v for v, *_ in segs) & 0xFFFFFFFF


def verify(read, expected):
    for pc, text in expected.items():
        check(read(pc) == text, f"{pc:#x}: {text}")
    return {hex(pc): text for pc, text in expected.items()}


def user_routes():
    assembly = subprocess.check_output(
        ["dyld_info", "-disassemble", FRAMEBUFFER], text=True
    )
    labels, text = {}, {}
    label = None
    for line in assembly.splitlines():
        if line.startswith("_") and line.endswith(":"):
            label = line[:-1]
        elif match := re.match(r"^(0x[0-9a-f]+)\s+(.+)", line, re.IGNORECASE):
            pc = int(match[1], 16)
            text[pc] = " ".join(match[2].split(";")[0].split())
            if label is not None:
                labels[label] = pc
                label = None
    # Confirm each dispatch field points at the kernel-backed implementation.
    out = {}
    for name, slot, reg, selector in (
        ("GetDebugTraces", 0xF20, 2, None),
        ("EnableDebugTracing", 0xF28, 2, None),
        ("EnableVBLTraces", 0xF30, 2, None),
        ("printDisplayRegs", 0xEC8, 1, 0x1A),
        ("SetDebugFlags", 0xE50, 4, 0xF),
        ("SetBrightnessCorrection", 0xE40, 2, 0x32),
    ):
        prefix = "_IOMobileFrameBuffer" if slot >= 0xEC8 else "_IOMobileFramebuffer"
        target = labels["_kern_" + name]
        verify(text.get, {labels[prefix + name] + 4: f"ldr x{reg}, [x0, #{slot:#x}]"})
        installed = False
        for pc, instruction in text.items():
            if instruction != f"str x16, [x0, #{slot:#x}]":
                continue
            page = re.fullmatch(r"adrp x16, (-?\d+)", text.get(pc - 12, ""))
            low = re.fullmatch(r"add x16, x16, #(.+)", text.get(pc - 8, ""))
            if page and low:
                destination = (
                    ((pc - 12) & ~0xFFF) + int(page[1]) * 4096 + int(low[1], 0)
                )
                installed |= destination == target
        check(installed, name + " initializer")
        if selector is None:
            verify(
                text.get,
                {
                    target: "mov w0, #0x2c7",
                    target + 4: "movk w0, #0xe000, lsl #16",
                    target + 8: "ret",
                },
            )
            out[name] = {"status": "0xe00002c7"}
        else:
            check(
                f"mov w1, #{selector:#x}"
                in [text[target + i] for i in range(0, 96, 4)],
                name + " selector",
            )
            out[name] = {"selector": hex(selector)}
    return out


def kernel_op(pc):
    off = where(pc)
    _, _, mnemonic, args = next(md.disasm_lite(im[off : off + 4], pc))
    return f"{mnemonic} {args}".strip()


def host_routes():
    for selector, handler in ((0x1A, 0xAE996D0), (0xF, 0xAE9923C), (0x32, 0xAE9948C)):
        check(
            at(0x862E6D0 + 40 * selector, "I")[0] + KERNEL_BASE == handler,
            "external dispatch",
        )
    for slot, handler in ((0xAD0, 0xAE7CC00), (0x8F0, 0xAE712B8), (0x9D0, 0xAE7B584)):
        check(
            at(0x8628480 + slot, "I")[0] + KERNEL_BASE == handler,
            "AP framebuffer methods",
        )
    check(at(0x827F270, "I")[0] + KERNEL_BASE == 0xAE7B584, "shim brightness thunk")
    return verify(
        kernel_op,
        {
            0xAE98060: "add x3, x3, #0x6d0",
            0xAE996F4: "mov x17, #0xad0",
            0xAE7CC28: "mov w1, #0x3035",
            0xAE7CC2C: "movk w1, #0x4135, lsl #16",
            0xAE7CC34: "mov w3, #0",
            0xAE7CC3C: "mov w5, #0",
            0xAE9927C: "mov x17, #0x8f0",
            0xAE7136C: "str w8, [x0, #0x378]",
            0xAE71378: "bl #0xae7d364",
            0xAE7D39C: "mov w1, #0x3139",
            0xAE7D3A0: "movk w1, #0x4135, lsl #16",
            0xAE7D3A4: "mov w3, #4",
            0xAE994F4: "mov x17, #0x9d0",
            0xAE7B5C8: "mov w1, #0x3738",
            0xAE7B5CC: "movk w1, #0x4134, lsl #16",
            0xAE7B5D0: "mov w3, #4",
        },
    )


def firmware_routes():
    d = validate()[4096:]
    handlers = {}
    for tag, table, anchor, handler in (
        ("A505", 0x1F1F70, 0x1F1888, 0x1F4BB4),
        ("A519", 0x1F1F98, 0x1F178C, 0x1F3D80),
        ("A478", 0x1F1EF8, 0x1F1858, 0x1F6CD0),
    ):
        thunk = anchor + struct.unpack_from("<i", d, table + 4 * int(tag[-1]))[0]
        verify(
            lambda p: op(d, p),
            {
                thunk: f"adrp x16, #{handler & ~4095:#x}",
                thunk + 4: f"add x16, x16, #{handler & 4095:#x}",
            },
        )
        handlers[tag] = hex(handler)
    for slot in (0x870258, 0x8A27F0):
        check(
            struct.unpack_from("<II", d, slot) == (0x1E39AC, 0x80116CD4), "print vtable"
        )
    check(
        struct.unpack_from("<II", d, 0x8A24A8) == (0x2977E8, 0x801115D0),
        "brightness vtable",
    )
    prop = u32(d, 0x870510 + 8 * 19)
    check(d[prop:].startswith(b"brightnessCorrectionB\0"), "scalar property")
    return {
        "dispatch": handlers,
        "brightness_property": "brightnessCorrectionB",
        "routes": verify(
            lambda p: op(d, p),
            {
                0x1F4BF4: "cmp w9, #1",
                0x1F4C50: "bl #0x1eec8c",
                0x1EEC94: "ldr w8, [x8]",
                0x1EECAC: "mov x17, #0x610",
                0x1EECB8: "movk x16, #0x6cd4, lsl #48",
                0x1E39AC: "ret",
                0x1F3DE8: "mov w9, #0x59f0",
                0x1F3DF4: "str w8, [x9]",
                0x1F3E20: "mov w10, #0x59f0",
                0x1F3E2C: "str w8, [x9]",
                0x1E32E4: "mov w8, #0x59f0",
                0x1E3308: "ldr w8, [x8]",
                0x1E330C: "ldr w9, [x19, #0x474]",
                0x1F6CE8: "cmp w3, #4",
                0x1F6D84: "mov x17, #0x2c8",
                0x2977F0: "mov w1, #0x13",
                0x297800: "b #0x1ac138",
                0x266474: "mov w2, #0x10000",
            },
        ),
    }


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "framework": user_routes(),
                "kernel": host_routes(),
                "dcp": firmware_routes(),
            },
            indent=2,
        )
    )
