"""26B123 J604 stream +0x18 and property registration. Public decoded DCP only.

Static inspection, no display access or firmware execution. Scope: direct
instructions and aligned table entries, not arbitrary aliases or side effects.
"""
import argparse
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import struct

import capstone as cs
from bcal_boot_order_static import cfg, mandatory
from j604_blm_builds import REFERENCE
from pza_timing_override import code, verify

END = 0x38820C


def scan(d):
    md = cs.Cs(cs.CS_ARCH_ARM64, cs.CS_MODE_ARM)
    md.skipdata = True
    branches, tags = defaultdict(list), defaultdict(list)
    for pc, _, op, args in md.disasm_lite(d[:END], 0):
        if op in ("b", "bl", "tbz", "tbnz", "cbz", "cbnz") or op.startswith("b."):
            branches[int(args.split("#")[-1], 0)].append(pc)
        if args.endswith(", #0x5f38]") and op.startswith(("st", "ld")):
            tags[op[:2]].append(pc)
        if op == "movk" and args.endswith(", #0x2017, lsl #48"):
            tags["observer"].append(pc)
        if op == "movk" and args.endswith(", #0xf4c9, lsl #48"):
            tags["method"].append(pc)
    return branches, tags


def registration(d, incoming):
    # Cross-check the two names, boolean type table and all direct constructor calls.
    for k, name in [(99, b"registerTraceEnable"), (100, b"frameInfoTraceEnable")]:
        addr = struct.unpack_from("<I", d, 0x86B460 + 8*k)[0]
        assert d.startswith(b"RuntimeProperty::" + name + b"\0", addr)
        assert 0x1ED9E0 + struct.unpack_from("<i", d, 0x1EDA40 + 4*k)[0] == 0x1ED9F0
    assert incoming[0x1DC0B0] == [0x1A2214, 0x1A22F8, 0x21C3BC]
    assert incoming[0x208D1C] == [0x20920C, 0x223690]
    verify(d, {
        0x1ED9C8: "mov w8, wzr", 0x1ED9D8: "add x17, x17, #0xa40",
        0x1ED9DC: "ldrsw x16, [x17, x16, lsl #2]", 0x1ED9F4: "mov w0, w8",
        0x1EE04C: "adrp x8, #0x86b000", 0x1EE050: "add x8, x8, #0x460",
        0x1EE054: "ldr x0, [x8, w19, uxtw #3]",
        0x1A2168: "mov w21, w1", 0x1A2178: "strh w21, [x0, #0x18]",
        0x1A21AC: "str x22, [x0, #0x48]", 0x1A224C: "mov w21, w1",
        0x1A225C: "strh w21, [x0, #0x18]", 0x1A2290: "str x22, [x0, #0x48]",
        0x21C310: "mov w21, w1", 0x21C320: "strh w21, [x0, #0x18]",
        0x21C354: "str x22, [x0, #0x48]", 0x1DC108: "ldrh w0, [x19, #0x18]",
        0x1DC15C: "str x19, [x8, x9, lsl #3]", 0x208D60: "ldrh w20, [x19, #0x2c]",
        0x2091F4: "mov w8, #0x42", 0x2091FC: "strh w8, [x19, #0x2c]",
        0x223678: "mov w8, #0x46", 0x223680: "strh w8, [x19, #0x2c]",
        0x2303BC: "mov w21, #0x118", 0x2303C4: "mov w21, #0x117",
        # Property 100 checks for a stream, then passes a different object.
        0x280018: "adrp x16, #0x271000", 0x28001C: "add x16, x16, #0x230",
        0x280024: "mov x3, x16", 0x280034: "mov w1, #0x64", 0x280038: "bl #0x1a2130",
        0x27123C: "ldr x2, [x0, #0x90]", 0x271240: "ldr x8, [x2, #0x5f38]",
        0x271244: "cbz x8, #0x271260", 0x271248: "ldrb w1, [x1, #0x40]",
        0x27124C: "mov w8, #0x6170", 0x271250: "add x0, x2, x8",
        0x271254: "b #0x1dbd84", 0x1DBDA4: "mov x19, x0",
        0x1DBDCC: "mov w0, #0x8000", 0x1DBDD0: "movk w0, #2, lsl #16",
        0x1DBDD4: "bl #0x2ad74", 0x1DBDE4: "stp x0, x8, [x19, #0x10]",
        0x1DBFAC: "adrp x8, #0x824000", 0x1DBFC0: "add x8, x8, #0xcab",
        0x1DBF40: "add w8, w2, w2, lsl #2", 0x1DBF48: "lsl w1, w8, #5",
        0x1DBF58: "bl #0x29b540",
        0x1DBEE8: "add x11, x12, #0xa0", 0x1DBEEC: "str x11, [x19, #0x20]",
    })
    assert d.startswith(b"bool IOMFB::FrameInfoBuffer::upload_trace(void *)\0", 0x824CAB)
    computed = {0x208DB8: ("w1, w20", [66, 70]), 0x2205D8: ("w1, wzr", [0]),
                0x23040C: ("w1, w21", [279, 280])}
    md = cs.Cs(cs.CS_ARCH_ARM64, cs.CS_MODE_ARM)
    md.detail = True
    observed, frame = set(), []
    for entry, count in [(0x1A2130, 104), (0x21C2E0, 55), (0x1A221C, 35)]:
        assert len(incoming[entry]) == count
        for pc in incoming[entry]:
            assert code(d, pc, pc+4)[pc][0] in ("b", "bl")
            for ins in reversed(list(md.disasm(d[pc-80:pc], pc-80))):
                assert ins.mnemonic not in ("bl", "b", "blraa", "blraaz", "blr", "braa",
                                            "ret", "retab", "pacibsp")
                if not {ins.reg_name(r) for r in ins.regs_access()[1]} & {"w1", "x1"}:
                    continue
                assert all(ins.address <= edge < pc for j in range(ins.address+4, pc+4, 4)
                           for edge in incoming.get(j, ()))
                assert ins.mnemonic == "mov"
                if pc in computed:
                    arg, ids = computed[pc]
                    assert ins.op_str == arg
                    observed.add(pc)
                else:
                    assert ins.op_str.startswith(("w1, #", "x1, #"))
                    ids = [int(ins.op_str.split("#")[-1], 0)]
                assert 99 not in ids
                if 100 in ids:
                    frame.append(pc)
                break
            else:
                raise AssertionError(hex(pc))
    assert observed == set(computed) and frame == [0x280038]
    print("194 direct registrations: none for 99, one frame-info registration for 100")


def audit(raw):
    if not __debug__ or sha256(raw).hexdigest() != REFERENCE:
        raise ValueError("Unmodified public 26B123 DCP and assertions required")
    d = raw[4096:]
    assert struct.unpack_from("<QQI", raw, 136) == (0, END, 4096)
    incoming, tags = scan(d)
    registration(d, incoming)
    assert tags["st"] == [0x27FC94, 0x28AEC8, 0x292744] and len(tags["ld"]) == 59
    verify(d, {
        0x27FC2C: "mov w0, #0x30", 0x27FC38: "mov x20, x0",
        0x27FC44: "stp xzr, xzr, [x20, #8]", 0x27FC48: "str xzr, [x20, #0x18]",
        0x27FC94: "str x20, [x19, #0x5f38]", 0x28AEC8: "str xzr, [x19, #0x5f38]",
        0x292744: "str xzr, [x19, #0x5f38]", 0x28AE10: "ldr x0, [x0, #0x5f38]",
        # Mode queue +0x10 and timing wrapper +8 are different fields.
        0x1A29F0: "str x20, [x19, #0x10]", 0x2CAD0C: "mov x20, x1",
        0x2CAD28: "ldr x22, [x19, #0xb8]", 0x2CAD74: "adrp x16, #0x877000",
        0x2CAD78: "add x16, x16, #0xe80", 0x2CAD7C: "add x16, x16, #0x10",
        0x2CAD8C: "stp x16, x20, [x0]", 0x2CAD90: "str x0, [x22, #8]",
        0x2A8A84: "ldr x8, [x0, #8]", 0x2A8A88: "ldr w9, [x8, #0xc]",
        0x2A8A98: "str w2, [x10, w9, uxtw]", 0x2A8A9C: "ldr x0, [x8, #0x18]",
        0x2A8AB4: "ldr x3, [x16]", 0x2A8ABC: "braa x3, x16",
        # Disambiguate a different method table with an identical method tag.
        0x193CE4: "movk x17, #0x63c9, lsl #48", 0x193CEC: "ldr x9, [x16, #0x10]!",
        0x193CF0: "movk x16, #0xf4c9, lsl #48", 0x193CF8: "str x0, [x19, #0x18]",
        0x12FB04: "mov w0, #0x10", 0x12FB0C: "adrp x16, #0x857000",
        0x12FB10: "add x16, x16, #0x9a8", 0x12FB14: "add x16, x16, #0x10",
        0x12FB1C: "movk x17, #0x63c9, lsl #48", 0x12FB28: "stp x16, x8, [x0]",
        0x2C4958: "mov x20, x1", 0x2C4E98: "str x27, [sp, #0x20]",
        0x2C5390: "ldr x27, [sp, #0x20]", 0x2C5398: "ldrb w8, [x27, #0x19e]",
        0x2C53A4: "cbz w8, #0x2c548c", 0x2C544C: "ldr x8, [sp, #0x20]",
        0x2C5450: "ldrb w9, [x8, #0x19e]", 0x2C545C: "and x9, x8, #0xff",
    })
    # Local scope only: from each explicit stream load up to its first branch,
    # return or direct use. No attempt to identify aliases beyond that point.
    uses = {}
    for pc in tags["ld"]:
        rows = code(d, pc, pc + 128)
        reg = rows[pc][1].split(",")[0]
        for at in range(pc+4, pc+128, 4):
            op, args = rows[at]
            if op.startswith(("b", "ret", "cb", "tb")):
                break
            if ("[" + reg + ",") in args or ("[" + reg + "]") in args or args.endswith(", " + reg):
                uses[at] = (op, args)
                break
        else:
            raise AssertionError(hex(pc))
    assert uses == {0x290418: ("mov", "x1, x9"), 0x290598: ("ldr", "x1, [x8, #0x10]"),
                    0x290CF8: ("ldr", "x1, [x8, #0x10]")}
    assert struct.unpack_from("<I", d, 0x877E90)[0] == 0x2A8A84
    assert [(pc, dest) for pc in range(0x388210, len(d)-7, 8)
            for dest, tag in [struct.unpack_from("<II", d, pc)]
            if tag == 0x8011F4C9] == [(0x8579B8 + 16, 0x12FAF0)]
    assert len(tags["observer"]) == 643 and len(tags["method"]) == 644
    assert tags["method"][0] == 0x193CF0
    for p, q in zip(tags["observer"], tags["method"][1:]):
        assert 12 <= q-p <= 76
        block = code(d, p, q+8)
        assert block[p+8] in [("ldr", k + ", [x16]") for k in ("x8", "x9", "x3")]
        assert block[q+4][0] in ("blraa", "braa")
    print("643 first-slot observer calls; separate +0x10 method belongs to another type")
    entry, end = 0x2C4910, 0x2C5550
    packer = code(d, entry, end)
    flow = cfg(d, entry, end)
    stores = [p for p,(op,a) in packer.items() if op == "str" and "uxtw" in a]
    calls = [p for p,(op,a) in packer.items() if op.startswith("bl")]
    assert len(stores) == len(calls) == 24
    assert stores[-4:] == [0x2C52D8, 0x2C5358, 0x2C5420, 0x2C54C8]
    assert calls[-4:] == [0x2C5300, 0x2C5380, 0x2C5448, 0x2C54F0]
    assert not any("[x20, #0x10]" in a for op,a in packer.values())
    md = cs.Cs(cs.CS_ARCH_ARM64, cs.CS_MODE_ARM)
    md.detail = True
    for store, call in zip(stores, calls):
        assert packer[store+4] == ("ldr", "x0, [x20, #0x18]")
        assert packer[call] == ("blraa", "x8, x16")
        assert call-4 in tags["method"] and call-16 in tags["observer"]
        test, = [p for p in range(store+8, call, 4) if packer[p][0] == "cbz"]
        assert packer[test][1].startswith("x0, #")
        assert int(packer[test][1].split("#")[-1], 0) > call
        mandatory(flow, entry, call, store, store+4, test)
        src = packer[store][1].split(",")[0]
        if src != "w2":
            assert ("mov", "w2, " + src) in (packer[p] for p in range(store, call, 4))
        # Follow all graph successors, including both directions of each test,
        # until x0/w0 is replaced or this function exits. Check reads first.
        todo, seen = [call+4], set()
        while todo:
            p = todo.pop()
            if p in seen:
                continue
            seen.add(p)
            ins = next(md.disasm(d[p:p+4], p))
            read, write = [{ins.reg_name(r) for r in regs} for regs in ins.regs_access()]
            assert not read.intersection({"x0", "w0"}), hex(p)
            assert not ins.mnemonic.startswith("bl")
            if not write.intersection({"x0", "w0"}):
                todo.extend(flow[p])
    print("All 24 packer calls follow the store; the packer does not consume x0/w0 results.")
    print("No claim of a callback installed on a live display or of hardware table use.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("image", type=Path)
    audit(p.parse_args().image.read_bytes())
