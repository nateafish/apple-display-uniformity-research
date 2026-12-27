"""Resolve H16G tunable-writer argument expressions in static disassembly.

Only tracks relative offsets and source symbol addresses. No execution of
kernel instructions, driver calls, live reads or register accesses.
"""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
from struct import unpack_from

import j604_lec_host_names as host
from j604_lec_named_writers import OFFSETS

SUFFIX = "14write_tunablesEP14tunable_writerj"
# Arg 1 = relative destination + caller-supplied base. Arg 2 = a load
# from the named constant or an element of that constant's array.


def project(seq, all_writers, bias):
    constants = {"1": bias, "zr": 0}
    pairs, children, other = [], [], []
    value_at = None
    condition = None

    def val(x):
        if x.startswith("#"):
            return int(x[1:], 0)
        return constants.get(x[1:])

    def sum_terms(args):
        if len(args) == 1:
            return val(args[0])  # load from [x8] with no displacement
        left, right = val(args[0]), val(args[1])
        if len(args) > 2:
            assert len(args) == 3 and args[2] in ("lsl #2", "lsl #12")
            if right is not None:
                right <<= int(args[2][5:])
        return left+right if left is not None and right is not None else None

    # Only the counted loops affect the sequence of these arguments.
    i = steps = 0
    while i < len(seq):
        steps += 1
        assert steps < 2000000
        pc, op, arg = seq[i]
        i += 1
        args = arg.split(", ")
        dst = args[0][1:]
        if op in ("mov", "adrp"):
            constants[dst] = val(args[1])
        elif op == "movk":
            old = val(args[0])
            assert args[2] in ("lsl #16", "lsl #48")
            shift = int(args[2][5:])
            if old is not None:
                constants[dst] = (old & ~(65535 << shift)) | val(args[1]) << shift
        elif op == "add" and args[0] != "sp":
            constants[dst] = sum_terms(args[1:])
        elif op == "mul":
            constants[dst] = val(args[1])*val(args[2])
        elif op == "ldr":
            if args[0] == "w2":
                assert value_at is None
                value_at = sum_terms(arg[5:-1].split(", "))
                assert value_at is not None
            constants.pop(dst, None)
        elif op == "ldp":
            for reg in args[:2]:
                constants.pop(reg[1:], None)
        elif op == "subs":
            assert args[-1] == "#1"
            condition = val(args[1])-1
            constants[dst] = condition
        elif op == "cmp" and seq[i][1] == "b.ne":
            assert len(args) == 2 or args[2:] == ["lsl #12"]
            condition = val(args[0])-(val(args[1]) << (12 if len(args) == 3 else 0))
        elif op == "b.ne":
            assert condition is not None
            back = val(arg)
            assert seq[0][0] <= back < pc
            if condition:
                i = (back-seq[0][0])//4
            condition = None
        elif op in ("blraa", "braa", "bl", "b"):
            if op in ("blraa", "braa"):
                assert value_at is not None and val("w1") is not None
                pairs.append((pc, val("w1"), value_at))
                value_at = None
            elif val(arg) in all_writers:
                children.append((pc, val(arg), val("w1")))
            else:
                other.append((pc, val(arg), val("x0")))
            for j in range(19):
                constants.pop(str(j), None)
        else:
            assert op in ("bti", "stp", "str", "pacibsp", "autibsp", "autda", "xpacd",
                          "retab", "tbz", "b.eq", "cmp", "brk", "eor", "add", "sub")
    assert value_at is None and condition is None
    return pairs, children, other


def programs(image, early=False):
    module, = (p for n, p in host.components(image) if n == "AppleMobileDispH16G-DCP")
    rows = list(host.symbols(image, module))
    addresses = sorted({a for _, a in rows})
    next_addr = dict(zip(addresses, addresses[1:]))
    segments = [unpack_from("<4Q", image, p+24) for kind, p, _ in host.commands(image)
                if kind == 25]

    def view(addr, n):
        j, = [off+addr-low for low, _, off, size in segments if low <= addr and addr+n <= low+size]
        return bytes(image[j:j+n])

    writers = {}
    for name, addr in rows:
        if "write_tunables" not in name:
            continue
        assert addr not in writers and name.endswith(SUFFIX)
        size = next_addr[addr]-addr
        seq = [(p, op, arg) for p, _, op, arg in host.A64.disasm_lite(view(addr, size), addr)]
        assert len(seq)*4 == size and seq[-1][1] in ("b", "braa", "retab")
        assert seq[0][1] == "bti" or (early and seq[0][1] == "pacibsp")
        assert all(op == "ldr" for _, op, arg in seq if arg.startswith(("w2,", "x2,")))
        writers[addr] = (name, seq)
    return writers, {a: n for n, a in rows if n.endswith("tunableE")}, view


def audit(image):
    assert sha256(image).hexdigest() == host.SPECS["mac16g"][-1]
    writers, data, view = programs(image)
    assert len(writers) == 384 and sum(len(seq) for _, seq in writers.values()) == 35289
    assert len(data) == 1792
    unique, groups, children, diagnostics = set(), {}, [], []
    bounded = Counter()
    for name, seq in writers.values():
        pairs, calls, other = project(seq, writers, 0)
        bias = 0x1000000
        shifted, nested, extras = project(seq, writers, bias)
        assert shifted == [(pc, addr+bias, src) for pc, addr, src in pairs]
        assert calls == [(pc, addr, 0) for pc, addr, _ in calls]
        assert nested == [(pc, addr, bias) for pc, addr, _ in calls]
        assert other == extras
        children.extend(addr for _, addr, _ in calls)
        diagnostics.extend(view(fmt, 32).split(b"\0", 1)[0] for _, _, fmt in other)
        for pc, addr, src in pairs:
            assert 0 <= addr <= 0xc0800c and addr % 4 == 0
            unique.add(addr)
            groups.setdefault(pc, []).append((addr, src))
            if 0x6b4000 <= addr < 0x6e1840:
                assert "adispregs_pcc_pcc_blm" in name
                bounded[addr] += 1
    assert sorted(diagnostics) == [b"write_tunables1 %x ", b"write_tunables2 %x "]
    assert len(children) == 231 and len(set(children)) == 172
    assert len(unique) == 101748 and len(groups) == 1987
    assert sum(map(len, groups.values())) == 209036
    assert sum(len(t) > 1 for t in groups.values()) == 305
    assert sum(v == 1 for v in bounded.values()) == 4
    assert sum(bounded.values()) == 35 and set(bounded) == set(OFFSETS)
    for t in groups.values():
        assert t[0][1] in data and all(src not in data for _, src in t[1:])
        for j, ((x, y), (a, b)) in enumerate(zip(t, t[1:]), 1):
            gap = 192 if len(t) == 81*81 and j % 81 == 0 else 4
            assert (a-x, b-y) == (gap, 4)
    unused = set(data)-{t[0][1] for t in groups.values()}
    assert len(unused) == 2
    for suffix in ("brc_brc_config_control_tunableE", "2_d_conv_filter_max_led_tunableE"):
        assert sum(data[a].endswith(suffix) for a in unused) == 1
    assert 0x6b4010 not in unique and not unique.intersection(range(0x6b8800, 0x6be680, 4))
    assert not unique.intersection(range(0x6c0b40, 0x6d4640, 4))
    assert len({(x, y) for t in groups.values() for x, y in t}) == 148643
    # Distinguish upstream geometry and global copy-engine controls.
    examples = {
        "pcc_control_common_config_number_le_ds": (0x298038, 0x2438),
        "pcc_led_led_stats_config_number_zones": (0x448028, 0x2438),
        "copy_engine_blm_led_gain": (0x479904, 0x8000),
        "copy_engine_blm_sys_brightness_out_mask": (0x479928, 1),
        "power_config_blm_dma_link_gate_control": (0x14f810, 0x301),
    }
    for label, expected in examples.items():
        source, = (a for a, name in data.items() if "DispTarget604" in name
                   and "SFM" not in name and name.endswith(label+"_tunableE"))
        assert {(x, unpack_from("<I", view(y, 4))[0]) for t in groups.values()
                for x, y in t if y == source} == {expected}
    print("384 writers, 1,987 sites, 209,036 expanded arguments, 101,748 distinct relative offsets.")
    print("1,790 named sources, 231 calls preserve the tested base. 35 BLM words, 15 offsets.")


def main():
    if not __debug__:
        raise ValueError("use assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--file", type=Path, help="pinned mac16g member or its decoded image")
    group.add_argument("--apple", action="store_true", help="public mac16g member in memory")
    args = parser.parse_args()
    if args.file:
        audit(host.expand(args.file.read_bytes(), "mac16g"))
    else:
        audit(host.fetch("mac16g") if args.apple else host.staged_kernel())


if __name__ == "__main__":
    main()
