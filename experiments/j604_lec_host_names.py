"""Check display field names and parameter descriptors on the two M4 Mac families.

Uses digest-checked restore images in memory. Only --apple downloads the
two archive members. No driver execution, display access or device data.
"""
import argparse
import ctypes as ct
from hashlib import sha256
from pathlib import Path
import re
from struct import unpack_from

from blm_zone_status import staged_kernel
from j604_linux_lus_check import TOOLS
from pza_external import apple_member
from pza_switch_paths import A64

URL = "https://updates.cdn-apple.com/"+TOOLS["BUILDS"]["26D5036g"][0]
# Offsets in the public 26D5036g archive. Compressed member and decoded image
# hashes are for public release material and do not identify a device.
SPECS = {
    "mac16g": (26893578592, 33891254, 33946919, "0xf5fe5894",
               "aedcc4ca6c2b26bfd4a9eb6f110f30cbd6e360dc74f023495dfa4e55094bc027",
               "2ba4969bf5e4f176a2ad6c29c8953466e3356a677ec08cca2dbe28fec2b416fc"),
    "mac16j": (26927469902, 33788363, 33840742, "0xff03c298",
               "4956d9d07686105b8824931eaac251f80857da9c5658dcb55854e93191114c61",
               "79bc5aa55287d444e1a6dbd75a01ecc3e35b87c354ee4eadc28d1d3bc613ccab"),
}
SELECT = {
    20: ("2D_Uniformity", (2, 1528, 1536)),
    22: ("PCC2D_DATA", (1, 16, 24)),
    24: ("PCC2D_LED_DATA", (1, 16, 24)),
    47: ("BCAL_Data", (1, 272, 268)),
    49: ("BLM_AH_Log", (1, 16, 12)),
    58: ("POWER_LOG_DATA", (1, 16, 8)),
    59: ("LAH_Data", (1, 12, 8)),
    60: ("LAC_Data", (1, 12, 8)),
    64: ("BLM_Zone_Current", (1, 12, 8)),
    71: ("LTS_SUMMED_BACKLIGHT_POWER", (1, 16, 8)),
}


def fetch(key):
    start, length, size, crc, pin, _ = SPECS[key]
    data = apple_member(dict(url=URL, range_start=start, compression=8, length=length,
                             size=size, crc32=crc, raw_sha256=pin))
    return expand(data, key)


def expand(data, key):
    if sha256(data).hexdigest() == SPECS[key][-1]:
        return data
    return decode_member(data, *SPECS[key][-2:])


def decode_member(data, before, after):
    assert sha256(data).hexdigest() == before
    start, end = data.index(b"bvx2"), data.rindex(b"bvx$")+4
    out = ct.create_string_buffer(128000000)
    decode = ct.CDLL("/usr/lib/libcompression.dylib").compression_decode_buffer
    decode.restype = ct.c_size_t
    decode.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_size_t,
                       ct.c_void_p, ct.c_int]
    n = decode(out, len(out), data[start:end], end-start, None, 0x801)
    image = memoryview(out).cast("B")[:n]
    assert sha256(image).hexdigest() == after
    return image


def commands(image, offset=0):
    p = offset+32
    for _ in range(unpack_from("<I", image, offset+16)[0]):
        kind, n = unpack_from("<II", image, p)
        yield kind, p, n
        p += n


def components(image, pattern=None):
    match = pattern or re.compile(r"AppleMobileDisp|AppleDCP|IO(MobileGraphics|Graphics|Framebuffer|Display)"
                       r"|AppleDisplay|[Bb]acklight|TCON|DCPDisplay|DCPAV")
    for kind, p, n in commands(image):
        if kind == 0x80000035:
            offset, idx = unpack_from("<QI", image, p+16)
            name = bytes(image[p+idx:p+n]).split(b"\0")[0].decode("ascii")
            if match.search(name):
                yield name.split(".")[-1], offset


def symbols(image, offset):
    for kind, p, _ in commands(image, offset):
        if kind != 2:
            continue
        start, count, strings, size = unpack_from("<4I", image, p+8)
        for i in range(count):
            idx, addr = unpack_from("<I4xQ", image, start+16*i)
            assert idx < size
            name = bytes(image[strings+idx:strings+min(idx+1024, size)])
            assert b"\0" in name
            yield name.split(b"\0", 1)[0].decode("ascii"), addr


def descs(image, names):
    segments = [unpack_from("<4Q", image, p+24) for k, p, _ in commands(image) if k == 0x19]
    origin = min(v for v, _, _, l in segments if l)

    def at(addr, size):
        offset, = [f+addr-v for v, _, f, n in segments if v <= addr and addr+size <= v+n]
        return bytes(image[offset:offset+size])

    address, = [v for n, v in names if "17get_map_buf_descs" in n]
    table, = [v for n, v in names if "PBTBlockHandlerGeneric5descs" in n]
    body = {p-address: (o, r) for p, _, o, r in A64.disasm_lite(at(address, 0x70), address)}
    assert body[0x18] == ("cmp", "w0, #0xbf") and body[0x1C][0] == "b.lo"
    assert body[0x44] == ("ubfiz", "x8, x0, #4, #0x20")
    assert body[0x48] == ("adrp", f"x9, #{table & ~4095:#x}")
    assert body[0x4C] == ("add", f"x9, x9, #{table & 4095:#x}")
    assert body[0x64] == ("ldr", "q0, [x10]")
    layout = {v-origin: (n.split("PBT_")[1].removesuffix("_Descs"), v)
              for n, v in names if "PBT_" in n}
    assert len(layout) == 46
    entries = {}
    for index in range(191):
        relative, _, count = unpack_from("<III", at(table+16*index, 16))
        if not relative and not count:
            continue
        label, dest = layout[relative]
        assert 1 <= count <= 4
        triples = tuple(unpack_from("<IHH", at(dest+8*j, 8)) for j in range(count))
        entries[index] = (label, triples)
    assert len(entries) == 46 and sum(len(d) for _, d in entries.values()) == 51
    assert all(entries[i] == (label, (triple,)) for i, (label, triple) in SELECT.items())
    return entries


def pcc_update(image):
    # AppleARMPlatform is separate from the 12 display components below.
    module, = (offset for name, offset in components(image, re.compile(r"\.AppleARMPlatform$")))
    names = list(symbols(image, module))
    origin, = (unpack_from("<Q", image, p+24)[0] for k, p, _ in commands(image)
               if k == 25 and unpack_from("<Q", image, p+40)[0] == 0)
    assert not re.search(rb"pcc-table|pcc-ramp-time", image)

    def body(label, count):
        addr, = (v for n, v in names if label in n)
        size = min(v for _, v in names if v > addr)-addr
        assert size == count*4 and addr >= origin
        ops = [(op, args) for _, _, op, args in A64.disasm_lite(
            bytes(image[addr-origin:addr-origin+size]), addr)]
        assert len(ops) == count
        return ops

    action = body("17AppleARMBacklight20callPlatformFunction", 108)
    assert action[75:79] == [("mov", "w8, #0x4355"), ("movk", "w8, #0x5043, lsl #16"),
                              ("ldr", "w9, [x0, #4]"), ("cmp", "w9, w8")]
    call = body("34AppleARMBacklightPCCUpdateFunction12callFunction", 28)
    assert call[9] == ("mov", "x19, x3") and call[23] == ("str", "w8, [x19]")
    assert call[16] == ("mov", "x17, #0x880")
    direct = body("17AppleARMBacklight15handlePCCUpdateEii", 68)
    assert direct[10] == ("sxtw", "x2, w20") and direct[13] == ("sxtw", "x3, w19")
    gated = body("17AppleARMBacklight20handlePCCUpdateGatedEiiPi", 341)
    assert gated[9] == ("mov", "x19, x3")
    assert [i for i, (op, arg) in enumerate(gated) if op.startswith("str") and "[x19" in arg] == [332]
    assert gated[332] == ("str", "w8, [x19]")

    def string(i):
        (m, src), (n, add) = gated[i:i+2]
        reg, addr = src.split(", #")
        assert m == "adrp" and n == "add" and add.startswith(f"{reg}, {reg}, #")
        pos = int(addr, 16)+int(add.split("#")[1], 16)-origin
        assert 0 <= pos < len(image)-128
        return bytes(image[pos:pos+128]).split(b"\0", 1)[0]

    assert b"pccOut" in string(36) and b"scalar" in string(36)
    assert [string(i) for i in (109, 172, 237)] == [b"pcc-brightness", b"dpb-factor", b"brightness-nits"]
    return tuple(op for code in (action, call, direct, gated) for op, _ in code)


def audit(image, key):
    assert sha256(image).hexdigest() == SPECS[key][-1]
    groups = {k: list(symbols(image, p)) for k, p in components(image)}
    names = [n for g in groups.values() for n, _ in g]
    assert len(groups) == 12
    assert len(names) == (23489 if key == "mac16g" else 21313)
    blm = [n for n in names if "blm" in n.lower()]
    assert [n for n in names if "bcal" in n.lower()] == ["__ZL25IOMFB_PBT_BCAL_Data_Descs"]
    pattern = re.compile(r"pza|(?<![a-z])lec(?![a-z])|pwm|current_?offset|current_?gain", re.I)
    assert not [n for n in names if pattern.search(n)]
    bypass = [n for n in names if re.search(r"(?:pcc|blm).*bypass", n, re.I)]
    assert all("pcc_ltm_accels_common_if_vector" in n for n in bypass)
    assert (len(blm), len(bypass)) == ((41, 8) if key == "mac16g" else (2, 0))
    labels = {n.split("pcc_blm_blm_config_")[1].removesuffix("_tunableE")
              for n in names if "pcc_blm_blm_config_" in n}
    expected = {"wdma_bwr", "wr_af_cfg", "spi_fto_dsb_cfg", "blm_array_config",
                "wr_dma_ltr_config", "staggering_grp_config"}
    assert labels == (expected if key == "mac16g" else set())
    result = descs(image, groups["IOMobileGraphicsFamily"])
    print(key, len(names), "symbols in 12 modules,", len(blm), "BLM names.",
          len(result), "mapped types, 51 layout triples")
    return result, pcc_update(image)


def main():
    if not __debug__:
        raise ValueError("use assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--staged", action="store_true", help="local mac16g only")
    source.add_argument("--files", type=Path, help="folder of the two kernelcache.release.mac16* members")
    source.add_argument("--apple", action="store_true", help="fetch two public members in RAM")
    args = parser.parse_args()
    if args.staged:
        audit(staged_kernel(), "mac16g")
        return
    results = []
    for key in SPECS:
        image = fetch(key) if args.apple else expand(
            (args.files / ("kernelcache.release."+key)).read_bytes(), key)
        results.append(audit(image, key))
        del image
    assert results[0] == results[1]
    print("Indexed layouts and PCCU mnemonic sequences match across both families.")


if __name__ == "__main__":
    main()
