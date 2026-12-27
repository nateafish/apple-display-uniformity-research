"""Cross-check named H16G timing fields against their DCP address/value pairs.

Read-only static comparison. Does not run the host driver or access a device.
"""
import argparse
from hashlib import sha256
from pathlib import Path
from struct import unpack_from

import j604_lec_host_names as host
from j604_lec_m4_pair import source
from j604_lec_m3_control import STAGED, dcp_file
from pza_external import apple_member, normalized
from pza_timing_override import code, spans

CONFIG = ("blm_array_config", "staggering_grp_config", "wr_dma_ltr_config",
          "wr_af_cfg", "wdma_bwr", "spi_fto_dsb_cfg", "num_reset_cycles", "wait_for_idle")
OFFSETS = (0x6b4014, *range(0x6b4034, 0x6b4054, 4), 0x6b4940, 0x6b4958,
           0x6b495c, 0x6b54e0, 0x6b7f04, 0x6b7f08)
PATHS = {
    "": ((0x33E2BC, 0x33E460), (0x359F70, 0x35A114)),
    "SFM2": ((0x249D94, 0x24A7DC), (0x24A7EC, 0x24B234)),
    "SFM3": ((0x24B250, 0x24BC28), (0x24BC28, 0x24C5FC)),
}


def symbol_rows(image):
    module, = (p for n, p in host.components(image) if n == "AppleMobileDispH16G-DCP")
    rows = list(host.symbols(image, module))
    sections = [unpack_from("<4Q", image, p+24) for kind, p, _ in host.commands(image)
                if kind == 25]

    def location(addr, n):
        off, = [pos+addr-low for low, _, pos, size in sections if low <= addr and addr+n <= low+size]
        return off

    def function(addr, count):
        size = count*4
        off = location(addr, size)
        seq = list(host.A64.disasm_lite(bytes(image[off:off+size]), addr))
        assert len(seq) == count
        return [f"{op} {args}".strip() for _, _, op, args in seq]

    def words(addr, count):
        return unpack_from(f"<{count}I", image, location(addr, 4*count))

    return rows, function, words


def fields(image, variant):
    rows, function, words = symbol_rows(image)
    key = "DispTarget604"+variant+"62die_"
    marker = "adispregs_pcc_pcc_blm"
    by_name = {n.split(marker)[1]: a for n, a in rows if key in n and marker in n}
    assert len(by_name) == (4 if variant else 11)

    def symbol(label):
        s, = (a for n, a in by_name.items() if n.endswith("_"+label+"_tunableE"))
        return s

    def writer(scope, count):
        addr = by_name[scope+"14write_tunablesEP14tunable_writerj"]
        return addr, function(addr, count)

    def load(body, i, label):
        addr = symbol(label)
        assert body[i] == f"adrp x8, #{addr & ~4095:#x}"
        assert body[i+1] == f"ldr w2, [x8, #{addr & 4095:#x}]"
        return words(addr, 1)[0]

    def calls(body, indices):
        assert [i for i, op in enumerate(body) if op.startswith(("blraa ", "braa "))] == indices

    base, cfg = writer("9blmConfig", 44 if variant else 109)
    _, root = writer("", 2 if variant else 45)
    if variant:
        assert root[1] == f"b #{base:#x}"
        assert cfg[8:10] == ["add w8, w1, #0x6b4, lsl #12", "add w20, w8, #0x14"]
        assert cfg[19] == "mov x1, x20"
        calls(cfg, [21, 34])
        index, target, counter, table, first = 22, 20, 23, 24, 10
    else:
        assert root[5] == "mov x19, x1" and root[7] == f"bl #{base:#x}"
        assert cfg[8] == "mov x20, x1"
        assert cfg[10:13] == ["mov w23, #0x4014", "movk w23, #0x6b, lsl #16",
                              "add w21, w1, w23"]
        assert cfg[22] == "mov x1, x21"
        calls(cfg, [24, 37, 51, 66, 81, 108])
        index, target, counter, table, first = 24, 21, 25, 26, 13
    array = load(cfg, first, CONFIG[0])
    start = symbol(CONFIG[1])
    i = first+12
    assert cfg[i:i+6] == [f"mov x{index}, #0", f"add w{target}, w{target}, #0x20",
                         f"mov w{counter}, #8", f"adrp x{table}, #{start & ~4095:#x}",
                         f"add x{table}, x{table}, #{start & 4095:#x}",
                         f"ldr w2, [x{table}, x{index}, lsl #2]"]
    assert cfg[i+10] == f"mov x1, x{target}"
    assert cfg[i+13:i+17] == [f"add x{index}, x{index}, #1", f"add w{target}, w{target}, #4",
                              f"subs x{counter}, x{counter}, #1", f"b.ne #{base+4*(i+5):#x}"]
    data = [array, *words(start, 8)]
    if variant:
        return list(zip(OFFSETS[:9], data, strict=True))
    assert cfg[42] == "add w21, w23, w20"
    for j, a, b in ((2, 43, 48), (3, 52, 63), (4, 67, 78)):
        assert cfg[b] == f"add w1, w21, #{OFFSETS[j+7]-OFFSETS[0]:#x}"
        data.append(load(cfg, a, CONFIG[j]))
    assert cfg[94:96] == ["add w8, w20, #0x6b5, lsl #12", "add w1, w8, #0x4e0"]
    data.append(load(cfg, 83, CONFIG[5]))
    assert root[8:10] == ["add w8, w19, #0x6b7, lsl #12", "add w19, w8, #0xf04"]
    assert root[18] == "mov x1, x19" and root[34] == "add w1, w19, #4"
    calls(root, [20, 44])
    data.extend([load(root, 10, CONFIG[6]), load(root, 22, CONFIG[7])])
    _, reset = writer("19blmM3ExtResetEngine", 42)
    assert reset[6:8] == ["add w8, w1, #0x6b7, lsl #12", "add w20, w8, #0xf04"]
    assert reset[15] == "mov x1, x20" and reset[31] == "add w1, w20, #4"
    assert [load(reset, i, k) for i, k in zip((8, 19), CONFIG[6:])] == data[-2:]
    return list(zip(OFFSETS, data, strict=True))


def argument(dcp, pc):
    # Read the literal actually placed in the value argument, not the offset.
    ops = [(op, s) for op, s in code(dcp, pc-24, pc).values() if s.startswith("w2,")]
    assert len(ops) in (1, 2) and ops[0][0] == "mov"
    v = int(ops[0][1].split("#")[1], 0)
    if len(ops) == 2:
        assert ops[1][0] == "movk" and ops[1][1].endswith(", lsl #16")
        v |= int(ops[1][1].split("#")[1].split(",")[0], 0) << 16
    return v


def firmware(dcp, first, last, variant):
    refs = [(p, a, n) for p, a, n in spans(dcp, first, last) if 0x6b4000 <= a < 0x6e1840]
    ((p, base, one), (q, table, count), *tail) = refs
    assert (base, one, table, count) == (OFFSETS[0], 1, OFFSETS[1], 8)
    assert q == p+52 and len(tail) == (0 if variant else 6)
    reg, index = (23, 22) if variant else (24, 23)
    body = code(dcp, p+4, q)
    assert body[p+8][0] == "adrp" and body[p+8][1].startswith(f"x{reg}, #")
    assert body[p+16][0] == "add" and body[p+16][1].startswith(f"x{reg}, x{reg}, #")
    assert body[p+28] == ("ldr", f"w2, [x{reg}, x{index}, lsl #2]")
    start = sum(int(body[p+t][1].split("#")[1], 0) for t in (8, 16))
    entries = [(base, argument(dcp, p))]
    entries.extend((table+4*i, v) for i, v in enumerate(unpack_from("<8I", dcp, start)))
    assert all(n == 1 for _, _, n in tail)
    return entries+[(addr, argument(dcp, site)) for site, addr, _ in tail]


def audit(kernel, raw):
    assert sha256(kernel).hexdigest() == host.SPECS["mac16g"][-1]
    assert sha256(raw).hexdigest() == STAGED
    dcp = raw[4096:]
    data = {}
    for variant, paths in PATHS.items():
        target = fields(kernel, variant)
        for a, b in paths:
            assert firmware(dcp, a, b, variant) == target
        data[variant] = dict(target)
        assert not set(data[variant]) & {0x6b4010, 0x6b8800, 0x6c0b40}
        print(variant or "base", len(target), "named words, both DCP writers match")
    assert data["SFM2"] == dict(list(data[""].items())[:9])
    assert [a for a, v in data["SFM2"].items() if data["SFM3"][a] != v] == [0x6b4034, 0x6b4038]
    for k, ref in (("SFM2", 20), ("SFM3", 24)):
        v = data[k]
        assert v[0x6b4014] == 2 << 24
        assert v[0x6b4034] == (ref-1) << 16 and v[0x6b4038] == 35 << 16 | ref
    assert list(data[""].values())[9:] == [0x180384, 2, 0x10101, 0x2204010, 10, 1]


def main():
    if not __debug__:
        raise ValueError("use assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true", help="existing J604 files only")
    group.add_argument("--files", nargs=2, type=Path, metavar=("KERNEL", "DCP"))
    group.add_argument("--apple", action="store_true", help="public mac16g and t8132dcp members in RAM")
    args = parser.parse_args()
    if args.staged:
        audit(host.staged_kernel(), dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4"))
    elif args.apple:
        audit(host.fetch("mac16g"), normalized(apple_member(source("t8132dcp.im4p"))))
    else:
        kernel, raw = (p.read_bytes() for p in args.files)
        if sha256(raw).hexdigest() != STAGED:
            assert sha256(raw).hexdigest() == source("t8132dcp.im4p")["raw_sha256"]
            raw = normalized(raw)
        audit(host.expand(kernel, "mac16g"), raw)


if __name__ == "__main__":
    main()
