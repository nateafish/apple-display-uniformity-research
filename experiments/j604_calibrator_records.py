"""Check the installed calibrator's internal display record types. No app launch or display I/O."""
from collections import Counter
import ctypes
import json
from pathlib import Path
import re
import subprocess

APP = Path("/System/Library/CoreServices/Pro Display Calibrator.app")
PROGRAM = APP / "Contents/MacOS/Pro Display Calibrator"


def read(*args):
    return subprocess.check_output(args, text=True)


def require(ok, why):
    if not ok:
        raise ValueError(why)


def verify_panel():
    cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    ids, count = (ctypes.c_uint32 * 32)(), ctypes.c_uint32()
    require(cg.CGGetOnlineDisplayList(len(ids), ids, ctypes.byref(count)) == 0, "display list")
    panel, = [i for i in ids[:count.value] if cg.CGDisplayIsBuiltin(i)]
    require((cg.CGDisplayVendorNumber(panel), cg.CGDisplayModelNumber(panel)) ==
            (0x610, 0xa05e), "different panel model")
    require(read("/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string").strip() == "Apple M4",
            "different CPU")


def inspect(arch, asm, base, constants, branch, lookup, table):
    def at(off):
        return base + off

    words = {}
    for line in read("/usr/bin/otool", "-arch", arch, "-s", "__TEXT", "__const", PROGRAM).splitlines():
        fields = line.split()
        if fields and re.fullmatch(r"[a-fA-F0-9]{16}", fields[0]):
            for i, word in enumerate(fields[1:]):
                words[int(fields[0], 16) + 4*i] = int(word, 16)

    code, owner = {}, {}
    method = None
    for line in asm.splitlines():
        if line.startswith(("-[", "+[")) and line.endswith("]:"):
            method = line[:-1]
        if re.match(r"^0x[0-9A-F]+ +\S", line):
            pc, rest = line.split(maxsplit=1)
            code[int(pc, 16)] = " ".join(rest.split())
            address = int(pc, 16)
            if address >= base:
                method = None  # Anonymous C helpers follow the ObjC implementations.
            owner[address] = method

    # Match the model (not a serial) to the case in the panel lookup switch.
    slot = (0xa05e - 0xa04e) * 4
    require(code[lookup-0xb0] == "cmp w2, #0x610" and
            code[lookup-0x34] == "mov w9, #-0xa04e" and
            int(code[lookup-12].split("; ")[-1], 16) +
            int(code[lookup-8].split("#")[-1], 16) == table and
            code[lookup-4] == "ldrsw x16, [x17, x16, lsl #2]" and
            code[lookup] == "adr x17, #0" and code[table+slot] == "udf #0x60" and
            '@"J604614"' in code[lookup+0x6c] and
            "isAppleBaseM5FromBrandString" in code[lookup+0xec], "panel lookup changed")
    # Verify that the named project comparison enters the internal display path.
    require('@"J604614"' in code[branch] and "isEqualToString:" in code[branch+4],
            "changed project test")
    target = branch + 0x48
    require(code[branch+8] == f"tbnz w0, #0x0, {target:#x}", "changed project branch")
    require(all(code[p].split()[0] in ("mov", "bl") for p in range(target, target+0x40, 4))
            and "$calibrateInternal" in code[target+0x40], "changed internal path")
    internal = {s.split("$")[-1].strip('"') for pc, s in code.items()
                if owner[pc] == "-[Calibrator calibrateInternal]" and "$" in s}
    require({"allocateEncoderBuffer", "gammaCalibrationTwo", "gammaCalibrationAPT::",
             "primaryCalibrationInternal:", "autoFineTuneInternalInside:::",
             "commitInternal", "calibrationEnd"} <= internal, "changed stage calls")

    # The layout offsets below are relative to the local size selector in this build.
    require([code[at(i)] for i in range(0, 20, 4)] ==
            ["cmp w0, #0x0", "mov w8, #0xba84", "movk w8, #0x1, lsl #16",
             "mov w9, #0x224", "csel x0, x9, x8, ne"], "changed buffer capacity")
    calls = {}
    for pc, s in code.items():
        m = re.fullmatch(r"bl (0x[0-9a-f]+)", s)
        if m:
            calls.setdefault(int(m[1], 16), []).append(pc)
    def callers(dest):
        return Counter(owner[p] for p in calls[dest])
    require(callers(base) == {"-[Calibrator allocateEncoderBuffer]": 1}
            and "isOLEDDisplay" in code[calls[base][0]-8], "changed selector")

    # Check actual constant loads and stores, not just occurrences of printable tags.
    def tag(load, delta, name, version):
        pc, address = at(load), constants + delta
        reg = re.fullmatch(r"ldr d0, \[(x\d+), #(0x[0-9a-f]+)\]", code[pc])
        require(reg and code[pc-4].startswith("adrp " + reg[1] + ",") and
                int(code[pc-4].split("; ")[-1], 16) + int(reg[2], 16) == address,
                f"{name} address changed")
        require(words[address].to_bytes(4, "big").decode() == name and
                words[address+4] == version << 16 and code[pc+4].startswith("str d0,"),
                f"{name} record changed")

    tag(0x16c, 0, "ADCL", 5)
    tag(0x3a8, 16, "UPCl", 1)
    tag(0x894, 24, " PRC", 2)
    tag(0xa24, 32, "AFTG", 1)
    tag(0xe58, 48, "UBCl", 1)
    flags = {0x1ac: 1, 0x508: 16, 0x94c: 4, 0xa94: 8, 0x1004: 64}
    for off, bit in flags.items():
        dst = "x0" if off == 0x1ac else "x19"
        require(code[at(off)] == f"orr w8, w8, #{bit:#x}" and
                code[at(off+4)] == f"sturh w8, [{dst}, #0x69]", "changed record presence flag")
    commit, = [p for p in calls[at(0x1c4)] if owner[p] == "-[Calibrator commitInternal]"]
    require([code[p] for p in range(commit-16, commit-4, 4)] ==
            ["ldurh w8, [x0, #0x69]", "mov w9, #0x1d", "bics wzr, w9, w8"]
            and code[commit-4].startswith("b.ne "), "changed commit condition")
    # One additional helper is shared by the UPCl and UBCl encoders.
    require(code[at(0x14e4)] == "ldrb w8, [x19, #0x68]" and
            code[at(0x14e8)] == f"tbz w8, #0x0, {at(0x15f4):#x}" and
            code[at(0x1520)] == f"bl {at(0x344):#x}" and
            code[at(0x154c)] == f"bl {at(0xd64):#x}", "review auxiliary branch")
    paths = {
        0x344: {"primaryCalibrationInternal:": 2, "autoFineTuneInternalInside:::": 1, "primaryK11p:": 2},
        0x768: {"gammaCalibrationTwo": 2, "gammaCalibrationAPT::": 1},
        0x95c: {"autoFineTuneInternalInside:::": 1},
        0xd64: {"wprecalK11p:iteration:": 2},
    }
    for off, names in paths.items():
        expected = {f"-[Calibrator {k}]": v for k, v in names.items()}
        if off in (0x344, 0xd64):
            expected[None] = 1
        require(callers(at(off)) == expected,
                f"review direct callers at {off:#x}: {callers(at(off))}")
    sizes = [("ADCL", 0x174, 9), ("UPCl", 0x3b0, 12), (" PRC", 0x89c, 393), ("AFTG", 0xa2c, 4)]
    require(36 + 48 + 16 + 72 * 1572 == 0x1ba84, "check size accounting")
    for name, off, size in sizes:
        require(code[at(off)] in (f"mov w8, #{size:#x}", f"mov w9, #{size:#x}"),
                f"{name} word count changed")
    require(code[at(0x198c)] == "bl _SLSDisplayCalibrationToolboxCommand" and
            code[at(0x167c)] == "bl _SLSDisplayCalibrationEnd", "system handoff changed")
    return {"slice": arch, "project": "J604614", "buffer_capacity_non_oled": 0x1ba84,
            "record_bytes": {name: 4*n for name, _, n in sizes},
            "commit_required_flags": "0x1d", "UBCl_callers": ["wprecalK11p:iteration:", "OLED-only helper"],
            "direct_set_block_reference_in_main": "IOMobileFramebufferSetBlock" in asm}


if __name__ == "__main__":
    require(read("/usr/bin/sw_vers", "-buildVersion").strip() == "26D5036l", "review build")
    subprocess.run(["/usr/bin/codesign", "--verify", "--strict", "-R=anchor apple", APP], check=True)
    verify_panel()
    text = read("/usr/bin/dyld_info", "-disassemble", PROGRAM)
    a, x = text.split(" [arm64e.x1]:")
    print(json.dumps([inspect("arm64e", a, 0x10006d00c, 0x1000b5730, 0x100091390, 0x10001dea0, 0x10001e048),
                      inspect("arm64e.x1", x, 0x10006c0f4, 0x1000b4110, 0x10009014c, 0x10001db68, 0x10001dd04)], indent=2))
