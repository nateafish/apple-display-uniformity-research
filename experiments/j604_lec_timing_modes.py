"""Relate all six J604 DCP preset streams to named host parameters.

Static evaluation of constant writer arguments only. No actual calls or
execution of firmware, service access, display requests, or device data.
"""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
from struct import unpack_from

import j604_lec_host_names as host
from j604_lec_host_generations import hierarchy, profiles
from j604_lec_m3_control import STAGED, dcp_file
from j604_lec_m4_pair import SITES, source
from j604_lec_named_writers import PATHS
from pza_external import apple_member, normalized
from pza_timing_override import code, spans

BASE = ((0x35a254, 0x35dbd8), (0x33e5a0, 0x341ee0))
TAIL = (0x24c5fc, 0x24c664)
CHILDREN = {
    0x358848: 0x358ea0, 0x358ea0: 0x359938, 0x359938: 0x359f70, 0x359f70: 0x35a114,
    0x33cc04: 0x33d25c, 0x33d25c: 0x33dcf4, 0x33dcf4: 0x33e2bc, 0x33e2bc: 0x33e460,
    0x33cb58: 0x33cc04, 0x35879c: 0x358848,
}


def extract(d, start, stop, *, children=CHILDREN, joins=None):
    seq = code(d, start, stop)
    regs, pairs = {"zr": 0}, []

    def operand(name):
        return int(name[1:], 0) if name.startswith("#") else regs.get(name[1:])

    def store(dst, value):
        if value is None:
            regs.pop(dst[1:], None)
        else:
            assert dst[0] in "xw"
            regs[dst[1:]] = value & (0xffffffff if dst.startswith("w") else 0xffffffffffffffff)

    def right(args):
        v = operand(args[0])
        if len(args) > 1:
            assert len(args) == 2 and args[1] in ("lsl #2", "lsl #12")
            if v is not None:
                v <<= int(args[1][5:])
        return v

    pc, steps, cond = start, 0, None
    while pc != stop:
        steps += 1
        assert start <= pc < stop and steps <= 600000
        op, spec = seq[pc]
        dst, *args = spec.split(", ")
        addr = pc
        pc += 4
        if op in ("mov", "adrp"):
            store(dst, operand(args[0]))
        elif op == "movk":
            assert args[1] in ("lsl #16", "lsl #48")
            shift = int(args[1][5:])
            val = operand(dst)
            if val is not None:
                store(dst, (val & ~(65535 << shift)) | operand(args[0]) << shift)
        elif op in ("add", "sub", "adds", "subs", "orr") and dst != "sp":
            x, y = operand(args[0]), right(args[1:])
            result = None if x is None or y is None else (
                x | y if op == "orr" else x-y if op.startswith("sub") else x+y)
            store(dst, result)
            if op.endswith("s"):
                cond = operand(dst)
                assert cond is not None
        elif op == "ldr":
            if dst == "w2":
                base, *delta = spec[5:-1].split(", ")
                at = operand(base)+right(delta)
                assert 0 <= at <= len(d)-4
                store(dst, unpack_from("<I", d, at)[0])
            else:
                assert dst in ("x16", "x8", "x3", "x19")
                store(dst, None)
        elif op == "ldp":
            store(dst, None)
            store(args[0], None)
        elif op == "b.ne":
            assert cond is not None and start <= operand(dst) < addr
            if cond:
                pc = operand(dst)
            cond = None
        elif op in ("blraa", "braa", "bl"):
            if op == "bl":
                callee = operand(dst)
                assert start not in children
                pairs.extend(extract(d, callee, children[callee], children=children))
            else:
                assert seq[addr-4] == ("movk", "x16, #0x9804, lsl #48")
                assert op != "braa" or pc == stop
                pairs.append((addr, regs["1"], regs["2"]))
            for i in range(19):
                regs.pop(str(i), None)
        elif op == "b":
            if joins is None:
                assert operand(dst) == TAIL[0] and pc == stop
            else:
                assert pc <= operand(dst) < stop and joins[addr] == operand(dst)
                pc = operand(dst)
        else:
            assert op in ("stp", "pacibsp", "retab", "autda", "autibsp", "add")
    assert cond is None
    return pairs


def emitted(d, start, stop, phase):
    args = extract(d, start, stop)
    refs = spans(d, start, stop)
    if phase:
        # Three branches and one fallthrough reach the same two trailing writes.
        assert stop == TAIL[0] or code(d, stop-4, stop)[stop-4] == ("b", "#0x24c5fc")
        args.extend(extract(d, *TAIL))
        refs += spans(d, *TAIL)
    assert [(pc, addr) for pc, addr, _ in args] == [
        (pc, addr+4*j) for pc, addr, n in refs for j in range(n)]
    table = {addr: v for _, addr, v in args}
    assert len(table) == len(args)
    return table


def additional(d, extra, inputs):
    assert list(extra) == [0x5d0000, 0x5d0180, 0x5d0184, *range(0x6515f4, 0x652200, 4)]
    assert list(extra.values())[:3] == [1, 0x40000, 0x10000]
    sequence = list(extra.values())[3:]
    assert len(set(sequence)) == 232
    source_bytes = d[0x796810:0x796810+771*4]
    assert list(unpack_from("<771I", source_bytes)) == sequence
    assert sha256(source_bytes).hexdigest() == "df253221bf29c64360fa3b37e356e506d2e95caa44669a7be4c208593e9eda27"
    for i, distinct in enumerate((116, 1, 117)):
        family = sequence[257*i:257*(i+1)]
        assert family == family[::-1] and len(set(family)) == distinct
        assert sorted(family[:129]) == family[:129]
    if inputs is not None:
        for _, control, raw in inputs:
            assert raw.count(source_bytes) == int(control in (0x6b4010, 0x798020, 0x6b8010, 0x870020))
        print("Compared the 771 words to", len(inputs), "DCP inputs.")


def locations(d, decoded):
    # Find the same address-forming idiom in the four archives, not every
    # possible reference. Independently follow the source and destination.
    refs = dict(zip(SITES, (0x796810, 0x6b8fec, 0x792768, 0x6b57f4), strict=True))
    assert refs["t604xdcp.im4p"] == 0x6b8800+169*12
    needle, high = d[0x35cd60:0x35cd64], d[0x35cd68:0x35cd6c]
    total = 0
    for name, raw in decoded.items():
        assert sha256(raw).hexdigest() == source(name)["sha256"]
        z = raw[4096:]
        pos = refs[name]
        region = z[pos:pos+771*4]
        assert region == d[0x796810:0x796810+771*4] and z.count(region) == 1
        points = [m.start() for m in re.finditer(re.escape(needle), z)
                  if z[m.start()+8:m.start()+12] == high]
        assert len(points) == (4 if name.startswith("t604x") else 1)
        for pc in points:
            ops = code(z, pc, pc+16)
            page, low = ops[pc+4], ops[pc+12]
            assert page[0] == "adrp" and low[0] == "add"
            assert int(page[1].split("#")[1], 0)+int(low[1].split("#")[1], 0) == pos
            writes = extract(z, pc-4, pc+0x44)
            assert [a for _, a, _ in writes] == list(range(0x6515f4, 0x652200, 4))
            assert [v for _, _, v in writes] == list(unpack_from("<771I", z, pos))
        total += len(points)
    assert total == {1: 1, 4: 10}[len(decoded)]
    print(total, "preset loops. Different literal addresses, same 771 destinations.")


def audit(kernel, raw, inputs=None, decoded=None):
    assert sha256(kernel).hexdigest() == host.SPECS["mac16g"][-1]
    assert sha256(raw).hexdigest() == STAGED
    base, two, three = profiles(hierarchy(kernel, False))
    d = raw[4096:]
    locations(d, decoded or {"t8132dcp.im4p": raw})
    special, regular = (emitted(d, *bounds, False) for bounds in BASE)
    assert (len(special), len(regular)) == (23798, 23024)
    assert list(regular.items()) == [(addr, v) for addr, (_, _, v) in base.items()]
    assert [a for a in special if a in regular] == list(regular)
    assert list(special)[11643] == list(regular)[10869] == 0x6b4014
    delta = {a for a in regular if special[a] != regular[a]}
    assert len(delta) == 3263 and not delta.intersection(two)
    assert Counter(a >> 16 for a in delta) == {0x2a: 86, 0x46: 3174, 0x5d: 3}
    assert not any(0x6b4000 <= a < 0x6e1840 for a in delta)
    additional(d, {a: v for a, v in special.items() if a not in regular}, inputs)
    groups = Counter(base[a][0] for a in delta)
    assert len(groups) == 8
    for label, n in (("luma_mix_factor_lut", 86), ("inv_psf3_x3_coeff", 9),
                     ("filter_coeffs", 289), ("psf_normalization", 2873),
                     ("psf_normalization_center", 3), ("brc_config_control", 1),
                     ("bl_global_tgt_ratiox2_y", 1), ("bl_global_tgt_ratioz2_y", 1)):
        count, = (v for k, v in groups.items() if k.endswith("_"+label+"_tunableE"))
        assert count == n
    for phase, host_values in (("SFM2", two), ("SFM3", three)):
        for bounds in PATHS[phase]:
            data = emitted(d, *bounds, True)
            assert list(data.items()) == [(a, v) for a, (_, _, v) in host_values.items()]
            for table in (regular, special):
                changed = {a for a, v in data.items() if table[a] != v}
                assert len(changed) == (20 if phase == "SFM2" else 56)
                assert {a for a in changed if 0x6b4000 <= a < 0x6e1840} == (
                    set() if phase == "SFM2" else {0x6b4034, 0x6b4038})
    for table in (regular, special, two, three):
        assert 0x6b4010 not in table and not any(0x6b8800 <= a < 0x6e1840 for a in table)
    print("Six DCP paths. 23024 shared offsets, 3263 value changes, 774 extra words.")
    print("All four 304-word overrides match their corresponding host address/value sequence.")


def main():
    if not __debug__:
        raise ValueError("use assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    opts = parser.add_mutually_exclusive_group(required=True)
    opts.add_argument("--staged", action="store_true", help="existing J604 files only")
    opts.add_argument("--apple", action="store_true", help="public mac16g and t8132dcp in RAM")
    opts.add_argument("--files", type=Path, help="26D5036g root with kernel and Firmware/dcp")
    args = parser.parse_args()
    if args.staged:
        audit(host.staged_kernel(), dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4"))
        return
    pin = source("t8132dcp.im4p")
    raw = apple_member(pin) if args.apple else (args.files / pin["member"]).read_bytes()
    assert sha256(raw).hexdigest() == pin["raw_sha256"]
    kernel = host.fetch("mac16g") if args.apple else host.expand(
        (args.files / "kernelcache.release.mac16g").read_bytes(), "mac16g")
    audit(kernel, normalized(raw))


if __name__ == "__main__":
    main()
