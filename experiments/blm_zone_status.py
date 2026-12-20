"""Decode block 64's refusal in a private emulator. No live requests or configuration changes."""

import ctypes as ct
import hashlib
import json
import re
import struct
import subprocess
from pathlib import Path

from bcal_isolation import DATA, META, OBJ, STACK, X, get, machine, put, run
from lac_read import check, registry, validate


def staged_kernel():
    # Only the local staged restore image. Never write an extracted kernel.
    paths = list(Path("/System/Volumes/Preboot").glob("*/restore/kernelcache.release.mac16g"))
    check(len(paths) == 1, "ambiguous restore image")
    try:
        data = paths[0].read_bytes()
    except OSError:
        raise ValueError("cannot read staged kernel") from None
    start, end = data.index(b"bvx2"), data.rindex(b"bvx$") + 4
    out = ct.create_string_buffer(127877121)
    decode = ct.CDLL("/usr/lib/libcompression.dylib").compression_decode_buffer
    decode.restype = ct.c_size_t
    decode.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_int]
    n = decode(out, len(out), data[start:end], end - start, None, 0x801)
    image = memoryview(out).cast("B")[:n]
    check(
        hashlib.sha256(image).hexdigest()
        == "2ba4969bf5e4f176a2ad6c29c8953466e3356a677ec08cca2dbe28fec2b416fc",
        "unrecognized restore image",
    )

    return image


def ap_tables():
    image = staged_kernel()
    # The descriptor group and iomfb_status_from_link table in this staged build.
    base = 0xFFFFFE0007B1BB60
    pos = 32
    for _ in range(struct.unpack_from("<I", image, 16)[0]):
        cmd, n = struct.unpack_from("<II", image, pos)
        if cmd == 0x19:
            vm, _, off, size = struct.unpack_from("<QQQQ", image, pos + 24)
            if vm <= base and base + 208 <= vm + size:
                p = off + base - vm
                table = struct.unpack_from("<18I", image, p)
                fields = [struct.unpack_from("<IHH", image, p + i) for i in (184, 192, 200)]
                check(fields == [(1, 12, 8)] * 3 and table[8] == 0xE00002E2, "unexpected fields")
                return table, fields
        pos += n
    raise ValueError("no table")


def observe():
    (prod,) = registry("-p", "IODeviceTree", "-r", "-d", "1", "-n", "product")
    ident = prod["coverglass-serial-number"].decode()
    (fb,) = [
        s
        for s in registry("-r", "-d", "1", "-c", "IOMobileFramebuffer")
        if s.get("IOMFBSupports2DBL") is True and ident and ident in s.get("Panel_ID", "")
    ]
    return {
        k: fb[k]
        for k in ("BLMAHMode", "BLMAHOutputLogEnable", "BLMAHStatsLogEnable", "BLMAHOutputFreq")
    }


def diagnostic():
    text = subprocess.check_output(
        ["xcrun", "llvm-objdump", "--macho", "--arch=arm64e", "-d", "/usr/bin/IOMFBDiagnose"], text=True
    )
    lines = text.splitlines()
    ids = []
    for i, line in enumerate(lines):
        if "symbol stub for: _IOMobileFramebufferGetBufBlock" in line:
            constants = re.findall(r"\bmov\s+w1, #(0x[0-9a-f]+)", "\n".join(lines[i - 11 : i]))
            check(constants, "review block source")
            ids.append(int(constants[-1], 16))
    check(len(ids) == 11, "unexpected tool")
    return ids


def main():
    image = validate()
    ptr = struct.unpack_from("<I", image, 0x871E78 + 8 * (200 - 301))[0]
    check(image.startswith(b"BLMAHMode\0", 4096 + ptr), "property name")
    props = observe()
    table, fields = ap_tables()
    m = machine(extra_code=((0x2D0000, 4096), (0x2D2000, 4096), (0x1DE000, 4096)))
    put(m, META, "I", 1)
    put(m, DATA + 64, "I", props["BLMAHMode"])
    put(m, OBJ + 0xC0, "B", 1)
    put(m, OBJ + 0x2485C, "II", 36, 56)
    run(m, 0x2D0B48, 0x2D0B88, x0=OBJ, x1=DATA, x2=META, sp=STACK)
    check(get(m, OBJ + 0xA0, "B")[0] & 2, "unexpected mode, do not run")

    # Stop on the early return. Synthetic stack and descriptor only, no mapped output.
    def decode(status):
        run(m, 0x1DE370, DATA, x0=status, lr=DATA)
        link = m.reg_read(X)
        check(1 <= link <= len(table), "link")
        return [hex(status), link, hex(table[link - 1])]

    cases = []
    for version, size in [(1, 16384), (1, 0), (2, 16384)]:
        put(m, DATA, "IB3xIQ", version, 1, size, 0)
        run(m, 0x2D2BE4, 0x2D2C60, x0=OBJ, x1=DATA, x5=size)
        cases.append(decode(m.reg_read(X)))
    check(cases == [["0x80000100", 9, "0xe00002e2"]] * 3, "unexpected refusal")
    print(
        json.dumps(
            {
                "properties": props,
                "descs_59_60_64": fields,
                "mode_masked": get(m, OBJ + 0xA0, "B")[0] & 6,
                "mode_cases": cases,
                "other_statuses": {
                    k: decode(v)
                    for k, v in {
                        "inactive": 0x80000007,
                        "invalid_version": 0x8000000B,
                        "bad_length": 0x8000000A,
                        "too_small": 0x80000101,
                        "timeout": 0x8000000F,
                    }.items()
                },
                "diagnose_getbufblock_ids": diagnostic(),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
