"""J604 26B123. Trace ordinary zero-tail semantics in private CPU memory.

Synthetic data only. No message emitter, device, host mappings or firmware boot.
The positive control ASSUMES a mapping; the real OS service is not emulated.
"""
import argparse
from hashlib import sha256
from pathlib import Path

from bcal_isolation import OBJ, WORK, STACK, DATA, META, SIZE, X, get, put, run
from j604_linux_lus_check import REFERENCE, apple, check, verify
from j604_lus_replay import Parser, Receiver, fixture

BLOCK = META+0x4000
CONTEXT = META+0x6000
HANDLE = META+0x9000
STORAGE = DATA+0x4000
CAPACITY = 32768


def inputs(d, mini):
    # Use the actual child parser; the supplied mini is always synthetic.
    p = Parser(d)
    p.parse(mini)
    (block, args, descriptor, samples), = p.requests
    check(block == 47 and args == () and len(descriptor) == 288, "descriptor")
    check(samples == mini[255:-1], "sample selection")
    return descriptor, samples


def select(r, descriptor, host):
    m = r.m
    # Dummy service table and zeroed callback context in private RAM.
    # Simulate only the public driver's zero task, index, parameters and tail.
    slot, incoming = META+0x1000, DATA
    m.mem_write(incoming, bytes(4204))
    put(m, incoming+8, "I", 47)
    m.mem_write(incoming+84, descriptor)
    put(m, incoming+4180, "Q", len(descriptor))
    put(m, 0xB2D050, "Q", CONTEXT)
    put(m, CONTEXT+0x5ED8, "Q", HANDLE)
    put(m, HANDLE+0x1E18, "Q", CONTEXT)
    put(m, 0xB2D384, "B", host)
    # No spare service scratch buffer: A119 uses the original bytes directly.
    run(m, 0x274B54, 0x1DB820, x0=slot, x1=slot, x2=incoming, x3=4204,
        x4=slot+0x200, x5=4, sp=STACK)
    check([m.reg_read(X+i) for i in range(6)] ==
          [CONTEXT, 47, 1, 0, incoming+84, 288], "callback parameters")
    # Model an already registered 47. Resolve only the pinned file-relative
    # address of the version metadata. No runtime memory descriptor is made.
    put(m, BLOCK+0x1C, "I", 47)
    run(m, 0x1DB824, 0x1DB938, x0=BLOCK)
    check(m.reg_read(X+10) == 1 and m.reg_read(X+8) & 0xFFFFFFFF == 0x3AB028,
          "metadata lookup")
    check(get(m, 0x3AB028, "IHH") == (1, 272, 268), "metadata layout")
    if host:
        run(m, 0x1DB938, 0x1DBA18, x8=0x3AB028)
        check((m.reg_read(X+2), m.reg_read(X+3)) == (0, 0), "expected no attachment")
    else:
        run(m, 0x1DB938, 0x1DBAF8, x8=0x3AB028)
        check((m.reg_read(X), m.reg_read(X+1)) == get(m, incoming+84+272, "Q")+(CAPACITY,),
              "expected mapping request")


def mapped_control(r, samples, pad):
    # Only for the module test. A hypothetical successful external mapping
    # supplies a software buffer and its extent to the two normal accessors.
    m = r.m
    view = HANDLE+0x4000
    m.mem_write(STORAGE, samples + bytes([pad])*(CAPACITY-SIZE))
    put(m, view+0x30, "Q", STORAGE)
    put(m, view+0x20, "Q", CAPACITY)
    run(m, 0x253CF0, 0x253CF4, x0=view)
    address = m.reg_read(X)
    run(m, 0x253CE0, 0x253CE4, x0=view)
    run(m, 0x1DB8D0, 0x1DB8F4, x26=address)
    check((m.reg_read(X), m.reg_read(X+1)) == (STORAGE, CAPACITY), "map accessors")
    # No cache service in the RAM fixture.
    run(m, 0x1DB8F8, 0x1DBA18)


def setter(r, present):
    m = r.m
    # Stop before each external boundary. Use the block's registered object,
    # not a fabricated live service. Use the normal locked setter's arguments
    # without modeling synchronization, actual address translation or routing.
    put(m, CONTEXT+0x11C0, "Q", HANDLE)
    run(m, 0x1DBBBC, 0x1DBBF8)
    check(m.reg_read(X) == BLOCK and m.reg_read(X+2) == 288 and m.reg_read(X+4) == 0,
          "closure shape")
    put(m, BLOCK+0x30, "III", 0, 0, 288)
    put(m, BLOCK+0x48, "Q", 0x2D37BC)
    put(m, BLOCK+0x60, "Q", OBJ)
    put(m, HANDLE+0x10, "Q", HANDLE+0x200)
    put(m, HANDLE+0x210, "Q", HANDLE+0x300)
    check(m.reg_read(X+5) == HANDLE, "manager context")
    run(m, 0x2D3364, 0x2D3424)
    from unicorn import arm64_const as arm
    run(m, 0x2D34C8, 0x2D34E0, x1=m.reg_read(arm.UC_ARM64_REG_SP)+8)
    attachment = (STORAGE, CAPACITY) if present else (0, 0)
    args = tuple(m.reg_read(X+i) for i in range(6))
    check(args[0:2] == (OBJ, DATA+84) and args[3] == 0 and args[4:] == attachment,
          "setter attachments")
    result = r.call(0x2D37BC, *args)
    return result, r.call(0x1DD138, result)


def audit(raw):
    check(sha256(raw).hexdigest() == REFERENCE, "expected public 26B123")
    d = raw[4096:]
    verify(d, {
        0x274C60: "cmp x9, #1, lsl #12", 0x274CC0: "csel x7, x9, x10, lo",
        0x1DB99C: "tbz w12, #0, #0x1dbaf4", 0x1DB9D4: "mov x25, xzr",
        0x1DB9D8: "mov x26, xzr", 0x2961E0: "strb w9, [x8, #0x384]",
        0x274CF0: "bl #0x271d5c", 0x274CF4: "bl #0x1dd138", 0x271E14: "bl #0x1db7cc",
        0x1DB820: "bl #0x1db648", 0x1DBAF8: "bl #0x25460c",
        0x2CB634: "mov w8, #0x120", 0x2CB644: "str xzr, [x0, #0x30]",
        0x2CB648: "str w8, [x0, #0x38]", 0x2CB684: "add x16, x16, #0x7bc",
        0x2D3478: "bl #0x2d34c8", 0x2D3C74: "bl #0x59fc",
    })
    initial = inputs(d, fixture()[0])
    for mini in fixture():
        descriptor, samples = inputs(d, mini)
        states = []
        for host, pad in ((1, 0), (0, 0), (0, 0xA5)):
            r = Receiver(d)
            r.accept(47, (), *initial)
            select(r, descriptor, host)
            if not host:
                mapped_control(r, samples, pad)
            result = setter(r, not host)
            if host:
                check(result == (0x80000001, 4) and get(r.m, OBJ+0x1D0, "B") == (0,),
                      "no attachment")
            else:
                check(result == (0, 0), "conditional mapped control")
                r.m.mem_write(STORAGE, bytes([0xA5])*CAPACITY)
                check(r.m.mem_read(WORK, SIZE) == samples, "copy lifetime")
                states.append(bytes(r.m.mem_read(OBJ, 0x30000)))
        check(states[0] == states[1], "tail affected BLM state")
    print("PASS synthetic A/B, zero task and tail: service flag 1 => no attachment, status 4.")
    print("Flag 0 => map requested only. Assumed mapping: status 0, 24192 bytes retained.")
    print("No real mapping, Linux delivery, service timing or hardware tested.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true", help="read public Apple ranges into RAM")
    source.add_argument("--file", type=Path, help="decoded 26B123 DCP with 4 KiB header")
    args = parser.parse_args()
    audit(apple()[0] if args.apple else args.file.read_bytes())
