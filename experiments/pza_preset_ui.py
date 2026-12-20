"""Map the read-only DisplaysExt capability and the editor toggle, no UI automation."""

import json
import re
import subprocess

PATH = "/System/Library/ExtensionKit/Extensions/DisplaysExt.appex/Contents/MacOS/DisplaysExt"


def verify(arch, getter, field, init, destroy, gate, title, read, write, serialize):
    asm = subprocess.check_output(["otool", "-arch", arch, "-tvV", PATH], text=True)
    lines = {
        int(s[:16], 16) - 0x100000000: " ".join(s[17:].split())
        for s in asm.splitlines()
        if s.startswith("0000000100")
    }

    def has(p, part):
        if part not in lines[p]:
            raise ValueError(f"review {arch} {p:x}")

    has(getter, "_SLSDisplayGetCustomPresetInfo")
    has(field, '"CustomPresetGlobalBacklight"')
    has(field + 0x24, "str w0, [sp, #0x3c]")
    has(field + 0x2FC, "ldr w8, [sp, #0x3c]")
    has(field + 0x300, "and w8, w8, #0x1")
    has(field + 0x304, "str w8, [sp, #0x4]")
    has(field + 0x360, "ldr w7, [sp, #0x4]")
    has(field + 0x364, "strb w7, [sp, #0x1e0]")
    has(field + 0x40C, "add x0, sp, #0x168")
    has(field + 0x420, "add x10, sp, #0x168")
    has(init, "add x8, x27, #0xb8")
    has(init + 0x20, "stp q1, q3, [x8, #0x70]")
    has(destroy, "add x0, x20, #0xb8")
    if lines[destroy + 4] != lines[field + 0x41C]:
        raise ValueError("validator destructor changed")
    has(gate, "ldrb w20, [x0, #0x130]")
    has(gate + 8, "cmp w20, #0x1")
    has(gate + 16, f"b.ne {0x100000000 + gate + 0x1B8:#x}")
    entry = title - 0x78
    has(gate + 0x7C, hex(0x100000000 + (entry & ~4095)))
    has(gate + 0x80, f"add x16, x16, #{entry & 4095:#x}")
    has(title - 0x1C, "EditPresetView.swift")
    label = b""
    for i in range(8):
        word = lines[title + 4 * i]
        has(title + 4 * i, f"x{i // 4}, #")
        if i % 4:
            has(title + 4 * i, f"lsl #{16 * (i % 4)}")
        label += int(re.search(r"#(0x[0-9a-f]+)", word).group(1), 16).to_bytes(
            2, "little"
        )
    if label != b"Local Dimming\x00\x00\xed":
        raise ValueError("label changed")
    has(read, "ldrb w8, [x25, #0x99]")
    has(read + 4, "eor w8, w8, #0x1")
    has(read + 8, "and w19, w8, #0x1")
    has(read + 12, "ldrb w8, [x24, #0x242]")
    has(write, "ldrb w8, [x19, #0x242]")
    has(write + 4, "mov w9, #0x1")
    has(write + 8, "bic w24, w9, w8")
    has(write + 0x78, "strb w24, [x19, #0xa9]")
    has(serialize, "ldrb w8, [x19, #0x99]")
    has(serialize + 16, '"PresetEnableGlobalBacklight"')
    return dict(
        arch=arch,
        capability_read=hex(field),
        editor_test=hex(gate),
        label=label[:13].decode(),
        load_inverse=hex(read),
        store_inverse=hex(write),
        validator_byte=hex(0x1E0 - 0x168),
        editor_byte=hex(0xB8 + 0x1E0 - 0x168),
    )


if __name__ == "__main__":
    print(
        json.dumps(
            [
                verify(
                    "arm64e",
                    0x38240,
                    0x387E8,
                    0x54CF0,
                    0xE84B8,
                    0x231B0,
                    0x28690,
                    0xE2358,
                    0xE5B00,
                    0x15A338,
                ),
                verify(
                    "arm64e.x1",
                    0x36EE0,
                    0x37488,
                    0x52C94,
                    0xE30DC,
                    0x225C8,
                    0x279B8,
                    0xDCFF8,
                    0xE0760,
                    0x15243C,
                ),
            ],
            indent=2,
        )
    )
