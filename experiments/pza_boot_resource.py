"""Trace the staged J604 iBoot -> DCP display resource with synthetic addresses only.
No boot variables, real calibration input, device calls, live mappings or files written.
"""

import hashlib
import json
import struct

import unicorn as uc
from bcal_direction import dcp_file
from bcal_isolation import DATA, META, OBJ, STACK, STREAM, X, get, machine, put, run
from factory_bcal import check
from lac_read import validate

KEY = int.from_bytes(b"ADCL", "big")
TABLE = 0x2EE028
SLOT = OBJ + 0x860 + 6 * 32
FLAG = OBJ + 0x16FAC
ADDRESS = 0x12340000  # opaque placeholder; never mapped, dereferenced or sent
LENGTH = 4096


def payloads():
    a, b = [
        dcp_file(name, expected_size=3108104, macho=False)
        for name in (
            "*/restore/Firmware/all_flash/iBoot.j604.RELEASE.im4p",
            "*/boot/*/usr/standalone/firmware/iBoot.img4",
        )
    ]
    check(
        a == b
        and hashlib.sha256(a).hexdigest()
        == "f65c3531c4ebd077727b7fd64da6044c41eff2e55f4b4b69d46d58492dffbeac",
        "unsupported iBoot",
    )
    d = validate()[4096:]
    check(
        d[0x846D6E:].startswith(b"setLongResourceRequest\0")
        and d[0x8451A1:].startswith(b"IOMFB: ADCL already set!"),
        "DCP strings",
    )
    base = struct.unpack_from("<Q", a, 0x380)[0]
    key = struct.unpack_from("<Q", a, 0x2EF0D8 + 24)[0] - base
    check(a[key:].startswith(b"coverglass-serial-number\0"), "identifier field name")
    return a, d


def prepare(image):
    m = machine(extra_code=((0x1AF000, 8192), (0x339000, 4096), (0x2FF000, 4096)))
    for page, n in ((0xFF000, 8192), (0x197000, 0x5000)):
        m.mem_map(page, n, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.mem_write(page, image[page : page + n])
    m.mem_map(0x36C000, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    return m


def send(m, profile, mode):
    # Use the profile selected by the caller. Model the copy, query and storage externally.
    m.mem_write(STACK + 0x120, profile)
    m.ctl_flush_tb()
    if not profile[0x540]:
        run(m, 0x19824C, 0x198358, sp=STACK)
        return "no query"
    run(m, 0x19824C, 0x198290, sp=STACK)
    check(m.reg_read(X) == KEY and m.reg_read(X + 5) == STACK + 0xDC, "length query")
    if mode == "missing":
        run(m, 0x198294, 0x198358, x0=0)
        return "no descriptor"
    run(m, 0x198294, 0x198298, x0=1)
    put(m, STACK + 0xDC, "I", LENGTH)
    run(m, 0x198300, 0x19831C)
    check(m.reg_read(X) == KEY and m.reg_read(X + 5) == LENGTH, "read type and size")
    if mode == "short":
        run(m, 0x198320, 0x19850C, x0=LENGTH - 1)
        return "length error"
    put(m, 0x36C718, "QQ", ADDRESS, LENGTH)
    for off, val in ((0x70, STREAM + 24), (0xA8, STREAM + 48), (0x80, 1)):
        put(m, STACK + off, "Q", val)
    run(m, 0x198320, 0x198358, x0=LENGTH, x24=0, x27=STREAM + 24)
    check(
        get(m, STREAM + 24, "IIQQ") == (1, 7, ADDRESS, LENGTH)
        and m.reg_read(X + 24) == 1,
        "long resource",
    )
    # iBoot header construction; represent its two memcpy calls by the same storage.
    put(m, STACK - 0x58, "Q", 0)
    run(m, 0xFFFA0, 0xFFFA8, x28=24)
    run(m, 0xFFFC4, 0xFFFE0, x0=STREAM, x29=STACK, x19=1)
    check(get(m, STREAM, "IIQII") == (31, 320, 0, 6, 1), "header")
    return "ADCL resource 7"


def dispatch(m):
    run(m, 0x3392A0, 0x339650, x19=META, x23=STREAM)
    run(m, 0x339AE8, 0x339B38, x19=320, x23=STREAM)
    run(m, 0x339B58, 0x339BF0, x22=DATA)
    check(get(m, DATA, "IIQI") == (1, 7, ADDRESS, LENGTH), "short descriptor")
    run(m, 0x1AF248, 0x1AF9EC, sp=STACK, x1=OBJ, x2=DATA, x3=1)
    check(
        [m.reg_read(X + i) for i in range(3)] == [ADDRESS, LENGTH, 0x700]
        and get(m, SLOT, "B") == (1,),
        "ADCL selection",
    )
    # Stop before mapping. Resume only at the ordinary release of the transient slot.
    run(m, 0x1AFACC, 0x1AFEA4)
    check(get(m, SLOT, "B") == (0,), "slot release")


def accept(m, answer):
    m.ctl_flush_tb()
    if get(m, FLAG, "B") == (1,):
        run(m, 0x2FF888, 0x2FF8E0, sp=STACK, x0=OBJ)
        check(m.reg_read(X + 3) == 0x8451A1, "already set")
        return "already set"
    put(m, OBJ + 0x158, "Q", META)
    run(m, 0x2FF888, 0x2FF8F4, sp=STACK, x0=OBJ)
    check(m.reg_read(X + 22) == FLAG, "ADCL flag")
    run(m, 0x2FF970, 0x2FF98C, x0=0, x20=LENGTH, x21=ADDRESS)
    check(
        [m.reg_read(X + i) for i in range(3)] == [META, ADDRESS, LENGTH], "whole parser"
    )
    # Inject only the hypothetical result of the entire ADCL parser. No BCAL.
    run(m, 0x2FF990, 0x2FF9CC, x0=answer)
    run(m, 0x2FF9D0, 0x2FF9D4)
    check(get(m, FLAG, "B") == (answer,), "flag updated")
    return "whole parser returned " + str(answer)


def main():
    a, d = payloads()
    rows = [a[TABLE + i * 0x550 : TABLE + (i + 1) * 0x550] for i in range(3)]
    flags = [r[0x540] for r in rows]
    check(
        flags == [1, 0, 0] and rows[0].startswith(b"lCPDprimary-calibration-matrix"),
        "profile",
    )
    check(
        0x3392C8 + struct.unpack_from("<33i", d, 0x33981C)[31] == 0x339650,
        "request dispatch",
    )
    check(
        0x1AF2D8 + struct.unpack_from("<17i", d, 0x1B0068)[7 - 3] == 0x1AF404,
        "resource dispatch",
    )
    m = prepare(a)
    cases = [
        send(m, r, mode)
        for r, mode in (
            (rows[1], "off"),
            (rows[2], "off"),
            (rows[0], "missing"),
            (rows[0], "short"),
            (rows[0], "ok"),
        )
    ]
    seq = []
    for answer in (0, 1, None):
        dispatch(m)
        seq.append(accept(m, answer))
    check(
        seq == ["whole parser returned 0", "whole parser returned 1", "already set"],
        "sequence",
    )
    print(
        json.dumps(
            dict(
                profile_adcl_flags=flags,
                simulated_cases=cases,
                request=31,
                resource=7,
                descriptor_bytes=[24, 20],
                same_simulated_display=seq,
                hardware_io=False,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
