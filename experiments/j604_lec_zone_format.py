"""Compare only the halfword formatting loops for BLM_Zone_Current.

Input is an array of artificial big-endian labels. No request, status or
mode change, no communication with hardware. The producer is unknown.
"""
import argparse
from hashlib import sha256
from pathlib import Path
from struct import pack

import j604_lec_ah_records as ah
from bcal_isolation import X, get, put, run, uc
from j604_lec_m4_pair import SITES, source
from j604_lec_register_sources import LEC, sources
from j604_lec_t604x_presets import member
from pza_timing_override import code

# File offsets at the byte-reversal instruction, as in the AH comparison.
EXTRA = {
    "t8132dcp.im4p": 0x2d3d9c, "t604xdcp.im4p": 0x287da0,
    "t8132dcp_restore.im4p": 0x2d1124, "t604xdcp_restore.im4p": 0x2856d4,
}
CASES = {name: p for name, (_, p) in ah.SITES.items() if name != "26D5036l"} | EXTRA
BUFF, DEST, PTR, CODE = ah.BUFFER, ah.DEST, ah.PTR, ah.CODE
META = PTR+256
PAD = b"\xa5"*4096


def loop(name, raw):
    t = CASES[name]
    tablet = name.startswith("iPad16")
    new = not (tablet or "24B2083" in name)
    off = 0x16ac if tablet else 0x16b0
    ops = {p-t: (op, arg) for p, (op, arg) in code(raw, t-0x1a0, t+0x44).items()}
    # Check where the count comes from, without entering a request handler.
    i = -0x170 if new else -0x13c
    src, length = ("w8", "w9") if new else ("w21", "w8")
    assert ops[i] == ("mul", f"{src}, w8, w9")
    assert ops[i+4] == ("and", f"w22, {src}, #0xffff")
    assert ops[i+8] == ("lsl", f"{length}, w22, #1")
    assert ops[i+12] == ("add", f"{length}, {length}, #2")
    assert ops[-0xec if new else -0xe0] == ("strh", f"{src}, [x19], #2")
    assert ops[0] == ("rev", "w13, w12")
    first, last = (-0x34, 0x40) if new else (-0x28, 0x3c)
    assert ops[first] == ("subs", "w9, w22, #1")
    assert ops[last-4][0] == "b.lo"
    return raw[t+first:t+last], off


def formatter(name, raw):
    body, offset = loop(name, raw)
    cpu = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    cpu.mem_map(CODE, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    cpu.mem_write(CODE, body)
    cpu.mem_map(BUFF, 0x5000, uc.UC_PROT_READ)
    cpu.mem_map(PTR, 0x1000, uc.UC_PROT_READ)
    cpu.mem_map(DEST, 0x3000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    put(cpu, PTR+0x68, "Q", META)
    put(cpu, META+0x28, "I", 0)
    reads, writes = [], []

    def observe(m, kind, address, length, value, _):
        if kind == uc.UC_MEM_READ:
            assert length == 4
            reads.append(address-BUFF-offset)
        else:
            assert length == 2 and address == DEST+2*len(writes)
            writes.append(value & 65535)

    cpu.hook_add(uc.UC_HOOK_MEM_READ, observe, begin=BUFF, end=BUFF+0x4fff)
    cpu.hook_add(uc.UC_HOOK_MEM_WRITE, observe, begin=DEST, end=DEST+0x2fff)

    def decode(payload):
        n = len(payload)//2
        assert len(payload) == 2*n and n in (2016, 2560)
        cpu.mem_write(BUFF+offset, payload+PAD)
        cpu.mem_write(DEST, PAD*3)
        reads.clear()
        writes.clear()
        run(cpu, CODE, CODE+len(body), x8=BUFF, x10=0, x11=0, x19=DEST, x20=PTR, x22=n, x23=n)
        assert reads == list(range(0, 2*n, 4))
        assert len(writes) == n and pack(f">{n}H", *writes) == payload
        assert tuple(writes) == get(cpu, DEST, f"{n}H")
        assert cpu.mem_read(DEST+2*n, 32) == PAD[:32]
        return tuple(writes)
    return body, decode

def audit(family, decoded):
    assert set(decoded) == set(SITES)
    assert all(sha256(v).hexdigest() == source(k)["sha256"] for k, v in decoded.items())
    inputs = {n: raw for n, c, raw in family if c == LEC and n in CASES} | decoded
    assert set(inputs) == set(CASES)
    bodies = set()
    frames = words = 0
    for name, raw in inputs.items():
        body, decode = formatter(name, raw)
        bodies.add(body)
        for n in (2016, 2560):
            seen = set()
            for start in range(0, 65536, n):
                labels = tuple((start+i) & 65535 for i in range(n))
                observed = decode(pack(f">{n}H", *labels))
                assert observed == labels
                seen.update(observed)
                frames += 1
                words += n
            assert len(seen) == 65536
            # Mark the page break and late bytes independently. Test the high
            # two bits with the same low 14 bits. No headers are inserted.
            probe = tuple((73*i+5) & 0x3fff for i in range(n))
            for bit in (0x4000, 0x8000, 0xc000):
                output = decode(pack(f">{n}H", *(v | bit for v in probe)))
                assert all(a ^ b == bit for a, b in zip(probe, output, strict=True))
                frames += 1
                words += n
            pattern = pack(f">{n}H", *probe)
            payload = pattern[:4096]+bytes(v ^ 255 for v in pattern[4096:])
            output = decode(payload)
            assert [i for i, v in enumerate(output) if v != probe[i]] == list(range(2048, n))
            frames += 1
            words += n
    assert len(bodies) == 3 and frames == 670 and words == 10*(37*2016+30*2560)
    print("10 programs, 3 distinct loops,", frames, "synthetic frames,", words, "halfwords.")
    print("All codes preserved. A 4096-byte boundary affects 0 or 512 trailing words. No producer inferred.")


def main():
    if not __debug__:
        raise ValueError("use assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    opt = parser.add_mutually_exclusive_group(required=True)
    opt.add_argument("--files", type=Path, help="register suite directory")
    opt.add_argument("--apple", action="store_true", help="public family and M4 members in memory")
    args = parser.parse_args()
    args.staged = args.file = None
    audit(sources(args), {name: member(name, args.files) for name in SITES})


if __name__ == "__main__":
    main()
