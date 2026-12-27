"""Compare direct M4 property registrations and the LEC control builder.

The only emulation here is of small DCP routines on synthetic objects in
private RAM. No property requests, system services or hardware interfaces.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import product
from pathlib import Path
from struct import unpack_from

import capstone as cs

from bcal_isolation import BANK, DATA, META, OBJ, OUTPUT, STREAM, X, get, put, run, uc
from j604_lec_address_spaces import sections
from j604_lec_m3_control import STAGED, dcp_file
from j604_lec_m4_pair import MANIFEST, SITES, apple_member, images, source
from j604_lec_property_aliases import firmware, op, pair
from j604_lus_replay import Sandbox
from pza_timing_override import code

INSERT = dict(zip(SITES, (0x1DD2E8, 0x1BE074, 0x1DCD10, 0x1BDB3C), strict=True))


def edges(d, end):
    # Direct branch destinations, including conditional edges into a
    # prospective argument assignment. No assumptions about indirect calls.
    targets = defaultdict(list)
    other = set()
    for i, x in enumerate(memoryview(d)[:end].cast("I")):
        p = 4*i
        if x >> 26 in (5, 37):
            targets[p+4*(((x & 0x3FFFFFF) ^ 0x2000000)-0x2000000)].append(p)
        elif x >> 24 == 0x54 or x >> 25 & 63 == 0x1A:
            other.add(p+4*((((x >> 5) & 0x7FFFF) ^ 0x40000)-0x40000))
        elif x >> 25 & 63 == 0x1B:
            other.add(p+4*((((x >> 5) & 0x3FFF) ^ 0x2000)-0x2000))
    return targets, other | targets.keys()


def computed(d, direct, large, call, source_reg, prior):
    def at(p):
        return op(lambda offset, size: d[offset:offset+size], p)

    if source_reg == "wzr":
        return (0,)
    if source_reg == "w21":
        a, b = 280-prior, 281-prior
        assert at(call-0x50) == ("mov", f"w21, #{b:#x}")
        assert at(call-0x48) == ("mov", f"w21, #{a:#x}")
        return (a, b)
    assert source_reg == "w20"
    if large:
        assert at(call-0x88) == ("mov", "w8, #0x46")
        assert at(call-0x84) == ("strh", "w8, [x19, #0x2c]")
        assert at(call-0x48) == ("ldrh", "w20, [x19, #0x2c]")
        return (70,)
    assert at(call-0x58) == ("ldrh", "w20, [x19, #0x2c]")
    a, b = direct[call-0x9C]
    for site, index in ((a, 66), (b, 70)):
        assert at(site-24) == ("mov", f"w8, #{index:#x}")
        assert at(site-20) == ("mov", "x0, x19")
        assert at(site-16) == ("strh", "w8, [x19, #0x2c]")
    return (66, 70)


def registrations(raw, name):
    return direct_ids(raw, INSERT[name], name.startswith("t604x"))


def direct_ids(raw, pos, large, prior=0):
    # 26B123 precedes the extra entry numbered 145 in 26C62.
    assert prior in (0, 1) and not (large and prior)
    d = raw[4096:]
    direct, incoming = edges(d, next(sections(raw))[2])
    first, second, third = direct[pos]
    bases = (first-0xE4, second-0xDC, third-0xDC)
    counts = (89, 33, 50) if large else (105-prior, 35, 55)
    decoder = cs.Cs(cs.CS_ARCH_ARM64, cs.CS_MODE_ARM)
    decoder.detail = True
    by_id, cases = defaultdict(list), Counter()
    for idx, (base, count) in enumerate(zip(bases, counts, strict=True)):
        assert len(direct[base]) == count
        for call in direct[base]:
            window = list(decoder.disasm(d[call-80:call], call-80))
            assert len(window) == 20
            for ins in reversed(window):
                assert ins.mnemonic not in ("b", "bl", "blr", "blraa", "blraaz", "ret", "retab")
                if not {"w1", "x1"} & {ins.reg_name(r) for r in ins.regs_access()[1]}:
                    continue
                assert all(p not in incoming for p in range(ins.address+4, call+4, 4))
                assert ins.mnemonic == "mov"
                reg, value = ins.op_str.split(", ")
                assert reg in ("w1", "x1")
                if value.startswith("#"):
                    ids = (int(value[1:], 0),)
                else:
                    cases[value] += 1
                    ids = computed(d, direct, large, call, value, prior)
                for i in ids:
                    by_id[i].append((idx, call))
                break
            else:
                raise AssertionError("property number not resolved")
    assert cases == {"wzr": 1, "w20": 1, "w21": 1}
    assert len(by_id) == (162 if large else 193-prior)
    assert ((197-prior) in by_id) == large
    assert all(i-prior in by_id for i in (198, 202, 203))
    assert not set(by_id) & {15, 16, 249-prior, 250-prior, 251-prior}
    return by_id, bases


def defaults(d, reg, bases, large):
    # These are the arguments on the direct registration paths,
    # not evidence about the values actually used on a given boot.
    def at(p):
        return op(lambda a, n: d[a:a+n], p)

    (kind, pc), = reg[128]
    assert kind == 0
    assert at(pc-20) == ("mov", "w2, wzr")
    assert at(pc-16) == ("mov", "x3, xzr")
    assert at(pc-4) == ("mov", "w1, #0x80")
    base = bases[2]
    assert at(base+0x2c) == ("mov", "w23, w2")
    assert at(base+0x70) == ("str", "w23, [x0, #0x40]")
    for index, default, mask in ((140, 9, 0x80), (141, 50000, 0x100)):
        assert len(reg[index]) == 1+int(large)
        for kind, pc in reg[index]:
            assert kind == 2 and at(pc-4) == ("mov", f"w2, #{default if default < 10 else hex(default)}")
            assert at(pc-8) == ("mov", f"w1, #{index:#x}")
            assert at(pc-20) == ("mov", "x3, x16")
            callback = pair(lambda a, n: d[a:a+n], pc-32, "x16")
            assert at(callback+0x34) == ("blraa", "x8, x16")
            assert at(callback+0x3c) == ("ldr", "w8, [x19, #0x20]")
            assert at(callback+0x44) == ("orr", f"w8, w8, #{mask:#x}")
            assert at(callback+0x48) == ("str", "w8, [x19, #0x20]")


def null_slot(d, reg, ctor, r):
    idx, site = reg[197][0]
    assert idx == 1 and len(reg[197]) == 1
    body = code(d, site-16, site+4)
    assert body[site-16] == ("mov", "w2, wzr")
    assert body[site-12] == ("mov", "x3, xzr")
    assert body[site-4] == ("mov", "w1, #0xc5")
    assert body[site] == ("bl", f"#{ctor:#x}")
    states = code(d, ctor, ctor+0xE0)
    for q, args in ((0x28, ("mov", "x22, x3")), (0x2c, ("mov", "w23, w2")),
                    (0x30, ("mov", "w21, w1")), (0x40, ("strh", "w21, [x0, #0x18]")),
                    (0x70, ("str", "w23, [x0, #0x40]")), (0x74, ("str", "x22, [x0, #0x48]"))):
        assert states[ctor+q] == args

    def read(addr, n):
        return d[addr:addr+n]

    assert states[ctor+0x58] == ("add", "x16, x16, #0x10")
    table = pair(read, ctor+0x50, "x16")+16
    method = unpack_from("<I", d, table+0x20)[0]
    assert op(read, method) == ("ldr", "x9, [x0, #0x48]")
    assert op(read, method+4) == ("cbz", f"x9, #{method+0x48:#x}")
    assert op(read, method+0x48) == ("mov", "w0, wzr")
    assert op(read, method+0x4c) == ("ret", "")
    for marker in (0, 1, 0x3C, 0x1103C):
        put(r.m, DATA+0x40, "I", marker)
        put(r.m, DATA+0x48, "Q", 0)
        put(r.m, META, "I", 1)
        before = bytes(r.m.mem_read(DATA, 0x50))
        assert r.call(method, DATA, META) == 0
        assert r.m.mem_read(DATA, 0x50) == before


def controls(d, shift, reg, r, prior=0):
    handlers = {}

    def read(addr, n):
        return d[addr:addr+n]

    for i in (198, 202, 203):
        (kind, pc), = reg[i-prior]
        assert kind == (2 if i == 198 else 0)
        start = pc-(28 if i == 198 else 36)
        assert op(read, start+12) == ("mov", "x3, x16")
        handlers[i] = pair(read, start, "x16")
    m = r.m
    m.mem_map(BANK, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    put(m, STREAM, "QIIQ", OUTPUT, 0, 0, 0)
    assert op(read, 0x2C8294+shift) == ("ldrb", "w8, [x0, #0x1d0]")
    assert op(read, 0x2C8560+shift) == ("str", "w21, [x9, w8, uxtw]")
    assert not any("x21" in args or "w21" in args for _, args in
                   code(d, 0x2C82E0+shift, 0x2C8534+shift).values())
    observed = Counter()
    for group, active, other, manual, apply, sloper, lac in product(
            range(3), range(2), (0, 0xCF), (0, 1, 0x3C), range(2), range(2), range(2)):
        put(m, OBJ+0x80, "I", manual ^ 0xAA)
        put(m, OBJ+0xA0, "B", other | ((1-sloper) << 5) | ((1-lac) << 4))
        put(m, OBJ+0xB0, "I", group)
        put(m, OBJ+0x1D0, "B", active)
        before = bytes(m.mem_read(OBJ, 0x200))
        for i, value in ((198, manual), (202, sloper), (203, lac)):
            put(m, DATA+0x40, "I", value)
            for event in (0, 1):
                put(m, META, "I", event)
                assert r.call(handlers[i], OBJ, DATA, META) == 0
                if not event:
                    assert m.mem_read(OBJ, 0x200) == before
            after = bytearray(before)
            if i == 198:
                after[0x80:0x84] = manual.to_bytes(4, "little")
            else:
                after[0xA0] ^= 1 << (5 if i == 202 else 4)
            assert m.mem_read(OBJ, 0x200) == after
            before = bytes(after)
        assert get(m, OBJ+0xA0, "B") == (other | (sloper << 5) | (lac << 4),)
        for present in range(2):
            for k in range(3):
                put(m, OBJ+0x38E+72*k, "B", present if group == k else 1-present)
            # First formation and final store. The omitted middle leaves
            # x21 unchanged. Supply both outcomes of the LAC predicate.
            put(m, BANK+16, "I", 0xFFFFFFFF)
            run(m, 0x2C824C+shift, 0x2C82E0+shift, x0=OBJ, x1=STREAM)
            initial = 0x11000 | 60*active | ((present & sloper) << 20)
            assert m.reg_read(X+21) == initial
            run(m, 0x2C8534+shift, 0x2C8564+shift, x0=apply, x21=initial)
            value, = get(m, BANK+16, "I")
            assert value == initial | ((apply & lac) << 6)
            observed[value] += 1
    assert len(observed) == 8 and sum(observed.values()) == 576
    return observed


def audit(decoded):
    registrations_seen, settings = {}, []
    for name, raw in decoded.items():
        assert sha256(raw).hexdigest() == source(name)["sha256"]
        labels, keys = firmware(raw, name)
        assert labels[197] == "IOMFBTestBacklightDimValue" and keys[197].endswith("_PCCNormBrightOut")
        assert [labels[i] for i in (198, 202, 203)] == ["BLMVLEDManual", "enableBLMSloper", "enableLAC"]
        reg, bases = registrations(raw, name)
        registrations_seen[name] = set(reg)
        d = raw[4096:]
        defaults(d, reg, bases, name.startswith('t604x'))
        r = Sandbox(d)
        if 197 in reg:
            null_slot(d, reg, bases[1], r)
        settings.append(controls(d, SITES[name][0], reg, r))
        print(name, len(reg), "identified numbers, 576 synthetic formations,",
              "empty callback for 197" if 197 in reg else "197 absent from direct set")
    assert settings and all(x == settings[0] for x in settings)
    if len(decoded) > 1:
        assert set(decoded) == set(SITES)
        g, j, gr, jr = (registrations_seen[k] for k in SITES)
        assert g == gr and j == jr and len(g & j) == 160
        assert j-g == {158, 197}


def main():
    if not __debug__:
        raise ValueError("use assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--file", type=Path, help="decoded 26D5036l")
    group.add_argument("--files", type=Path, help="same layout as j604_lec_m4_pair")
    group.add_argument("--apple", action="store_true", help="public 26D5036g files in RAM")
    args = parser.parse_args()
    if args.staged or args.file:
        raw = args.file.read_bytes() if args.file else dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
        assert sha256(raw).hexdigest() == STAGED
        audit({"t8132dcp.im4p": raw})
        return

    def read(spec):
        return apple_member(spec) if args.apple else (args.files / spec["member"]).read_bytes()

    audit(images(read(MANIFEST), {name: read(source(name)) for name in SITES}))


if __name__ == "__main__":
    main()
