"""Check the role of display labels in a fixed macOS TCON reporting library.

dyld_info only reads library sections. No TCON diagnostic method, system log,
display connection or real state. Run a two-instruction branch on fake words.
"""
from hashlib import sha256
import re
from struct import iter_unpack, unpack_from
import subprocess

from bcal_isolation import X, arm, uc
from j604_lec_register_sources import A64

LIB = ("/System/Library/PrivateFrameworks/"
       "AppleDisplayTCONControl.framework/Versions/A/AppleDisplayTCONControl")
CODE = "8d63349b2b10edb9c7bd0a82804faef7b6e53040f2687b16d73be251724380c6"
TEXT = "9ca0931e903a1832fb480f01f1cc13e7532015eb18d4c9591712c8b4dc29ad1a"


def report(*args):
    return subprocess.check_output(["/usr/bin/dyld_info", *args, LIB], text=True)


def section(seg, sect):
    data = report("-section_bytes", seg, sect)
    rows = re.findall(r"^(0x[\dA-Fa-f]+): ([0-9A-Fa-f ]+)", data, re.M)
    start = int(rows[0][0], 16)
    raw = bytearray()
    for addr, row in rows:
        assert int(addr, 16) == start+len(raw)
        raw.extend(bytes.fromhex(row))
    return start, bytes(raw)


def labels():
    strings, blob = section("__TEXT", "__cstring")
    cf, objects = section("__AUTH_CONST", "__cfstring")
    arrays, entries = section("__DATA_CONST", "__objc_arraydata")
    tables, dictionaries = section("__AUTH_CONST", "__objc_dictobj")
    assert sha256(blob).hexdigest() == TEXT and len(objects) == 846*32
    # Match the library's first string and check all subsequent lengths
    # at their relative offsets. Nothing here looks at runtime objects.
    delta = unpack_from("<Q", objects, 16)[0]-strings
    names = {}
    for j, (_, _, addr, length) in enumerate(iter_unpack("<QQQQ", objects)):
        p = addr-delta-strings
        assert 0 <= p <= p+length < len(blob) and blob[p+length] == 0
        names[cf+32*j] = blob[p:p+length].decode()
    _, _, n, keys, values = unpack_from("<5Q", dictionaries)
    assert n == 344 and keys-delta == arrays and values == keys+n*8

    def items(offset):
        return [names[p-delta] for p in unpack_from(f"<{n}Q", entries, offset-delta-arrays)]

    mapping = dict(zip(items(keys), items(values), strict=True))
    assert len(mapping) == n
    assert mapping["1032"] == "TCON_LOAD_BLSLOPER"
    assert mapping["1054"] == "TCON_LOAD_LUT_BL_CAL"
    assert mapping["1055"] == "TCON_LOAD_LUT_BRIGHTNESS"
    assert not any(re.search(r"(^|_)(LEC|PZA|BCAL)($|_)", v) for v in mapping.values())
    return names, tables


def audit():
    names, tables = labels()
    start, code = section("__TEXT", "__text")
    assert sha256(code).hexdigest() == CODE
    # All offsets below are relative to this library's text section.
    ops = {p-start: (o, x) for p, _, o, x in A64.disasm_lite(code, start)}
    labels_at = {}
    owner = ""
    for line in report("-disassemble").splitlines():
        if line.endswith(":"):
            owner = line
        elif line.startswith("0x"):
            labels_at[int(line.split()[0], 16)-start] = owner

    def ref(pc, register):
        (a, x), (b, y) = ops[pc], ops[pc+4]
        assert a == "adrp" and b == "add"
        assert x.startswith(register+", #") and y.startswith(f"{register}, {register}, #")
        return int(x.split("#")[1], 0) + int(y.split("#")[1], 0)

    assert "getDiagnosticDataV2" in labels_at[0x3e4]
    assert names[ref(0x3d0, "x2")] == "84_tcon_boot_logs"
    assert ops[0x3e4] == ("bl", f"#{start+0x4c0:#x}")
    assert "decodeTCONBootLog" in labels_at[0x4c0] == labels_at[0x7b0]
    assert ref(0x7b0, "x0") == tables
    assert ops[0x7b8] == ("mov", "x2, x28") and ops[0x7bc][0] == "bl"

    key, branch = 0x1d38, 0x1d70
    assert "keyInfoDict" in labels_at[key] and names[ref(key, "x2")] == "92_Sloper"
    assert ops[branch] == ("and", "w25, w0, #0xffff")
    assert ops[branch+4] == ("tbnz", f"w0, #2, #{start+0x1e08:#x}")
    for p, label, source in ((0x1d78, "TCON CMDIF", "90_USB_Backlight_Level"),
                             (0x1e08, "SDP packet", "91_SDP_Backlight_Level")):
        assert labels_at[p] == labels_at[key] == labels_at[p+0x34]
        assert names[ref(p, "x2")].endswith(label)
        assert ops[p+0x18] == ("str", "x25, [sp]")
        assert names[ref(p+0x1c, "x2")] == "\nSloper:%u"
        assert names[ref(p+0x34, "x2")] == source

    cpu = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    base = 0x100000
    cpu.mem_map(base, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    cpu.mem_write(base, code[branch:branch+8])
    for value in range(65536):
        cpu.reg_write(X, 0x98760000 | value)
        cpu.emu_start(base, base+4096, count=2)
        result = cpu.reg_read(arm.UC_ARM64_REG_PC)-base+branch
        assert result == (0x1e08 if value & 4 else 0x1d78)
        assert cpu.reg_read(X+25) == value
    print("344 TCON boot log labels. 65536 synthetic Sloper reporting branches;",
          "bit 2 selects CMDIF/SDP label paths in a separate diagnostic field.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    audit()
