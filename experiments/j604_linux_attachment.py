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
    check(m.reg_read(X+11)+0x384 == 0xB2D384, "service byte address")
    if host:
        run(m, 0x1DB938, 0x1DBA18, x8=0x3AB028)
        check((m.reg_read(X+2), m.reg_read(X+3)) == (0, 0), "expected no attachment")
    else:
        run(m, 0x1DB938, 0x1DBAF8, x8=0x3AB028)
        check((m.reg_read(X), m.reg_read(X+1)) == get(m, incoming+84+272, "Q")+(CAPACITY,),
              "expected mapping request")


def mapped_control(r, samples, pad):
    # Follow the descriptor and memory view constructors. Test indirect
    # methods separately using the pinned file offsets. Omit class accounting,
    # reference counting and the external mapping/cache services.
    m = r.m
    requested = m.reg_read(X), m.reg_read(X+1)
    known = set(r.live)

    def target(offset):
        check(m.reg_read(X+8) & 0xFFFFFFFF == offset, "unexpected method")

    run(m, 0x1DBAF8, 0x25468C)
    run(m, 0x254690, 0x1DBB3C)
    target(0x253F10)
    run(m, 0x253F10, 0x253F44)
    check(m.reg_read(X) == 0, "descriptor status")
    run(m, 0x1DBB40, 0x1DBB6C)
    target(0x253F88)
    run(m, 0x253F88, 0x253AC4, lr=0x1DBB70)
    target(0x253D00)
    run(m, 0x253AD4, 0x2F408)
    check((m.reg_read(X), m.reg_read(X+1)) == requested and requested[1] == CAPACITY,
          "reference and extent at map boundary")
    check([n for p, n in r.live.items() if p not in known] == [64, 72], "wrapper allocations")
    # This is the sole hypothetical map result. No real translation attempted.
    m.mem_write(STORAGE, samples + bytes([pad])*(CAPACITY-SIZE))
    run(m, 0x253B54, 0x253FF4, x0=STORAGE)
    target(0x203394)
    run(m, 0x253FF8, 0x1DB8A8)
    target(0x253CF0)
    run(m, 0x253CF0, 0x253CF4)
    run(m, 0x1DB8AC, 0x1DB8CC)
    target(0x253CE0)
    run(m, 0x253CE0, 0x253CE4)
    run(m, 0x1DB8D0, 0x1DB8F4)
    check((m.reg_read(X), m.reg_read(X+1)) == (STORAGE, CAPACITY), "map accessors")
    run(m, 0x1DB8F8, 0x1DBA18)


def service_flags(d):
    # Read the initial byte and the address/value of the startup store, stopping
    # before it. Neither represents a live state or models an entire service start.
    m = Receiver(d).m
    run(m, 0x1EFFEC, 0x1F0814, x0=int.from_bytes(b"A451", "big"))
    check(m.reg_read(X+16) & 0xFFFFFFFF == 0x1F7500, "start signal")
    verify(d, {
        0x1F75B0: "bl #0x1ecf40", 0x1ECF5C: "ldr x8, [x16, #0x38]!",
        0x1ECF64: "blraa x8, x16", 0x2961E0: "strb w9, [x8, #0x384]",
        0x1DB938: "ldrb w12, [x11, #0x384]", 0x253B50: "bl #0x2f408",
        0x253B54: "str x0, [x19, #0x30]", 0x253CF0: "ldr x0, [x0, #0x30]",
        0x253CE0: "ldr x0, [x0, #0x20]",
    })
    check(get(m, 0x89CC20+0x38, "I") == (0x2961AC,), "AP startup method")
    put(m, CONTEXT+0x5EE8, "Q", HANDLE)
    run(m, 0x2961AC, 0x2961E0, x0=CONTEXT, sp=STACK)
    address, value = m.reg_read(X+8)+0x384, m.reg_read(X+9) & 255
    check(address == 0xB2D384 and value == 1, "startup store")
    initial, = get(m, address, "B")
    check(initial == 0, "initial byte")
    return initial, value


def setter(r, attachment, desc=DATA+84):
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
    args = tuple(m.reg_read(X+i) for i in range(6))
    check(args[0:2] == (OBJ, desc) and args[3] == 0 and args[4:] == attachment,
          "setter attachments")
    result = r.call(0x2D37BC, *args)
    return result, r.call(0x1DD138, result)


def local_parser(d, mini):
    # Positive control: the descriptor, allocation, parser and receiver now
    # live in the SAME simulated address space. No Linux buffer is involved.
    r = Receiver(d)
    m = r.m
    put(m, 0xB2D384, "B", 1)
    put(m, META, "Q", 0x32E124)
    put(m, META+16, "Q", HANDLE)
    put(m, HANDLE+0x1E18, "Q", CONTEXT)
    run(m, 0x28B414, 0x28B430, x0=HANDLE)
    m.mem_write(DATA, mini[12:])
    run(m, 0x1B56D0, 0x1B6584, x0=META, x1=DATA+12, x2=len(mini)-24,
        x3=DATA, sp=STACK-0x2000)
    desc = m.reg_read(X+1)
    check((m.reg_read(X), m.reg_read(X+2), m.reg_read(X+4)) == (47, 288, 0),
          "child parser")
    capacity, ptr, n = get(m, desc+0x10C, "IQI")
    check(n == 2016 and r.live == {ptr: CAPACITY} and capacity == CAPACITY, "parser ownership")
    caller = m.context_save()
    # Each indirect call is a separate functional test with the register
    # outputs of the previous one. Methods are identified in the pinned image.
    run(m, 0x32E124, 0x32E1D0)
    check(m.reg_read(X+10) & 0xFFFFFFFF == 0x25EC98, "pipeline callback")
    run(m, 0x25EC98, 0x1DB820)
    put(m, BLOCK+0x1C, "I", 47)
    run(m, 0x1DB824, 0x1DB938, x0=BLOCK)
    check(m.reg_read(X+8) & 0xFFFFFFFF == 0x3AB028, "BCAL metadata")
    run(m, 0x1DB938, 0x1DBA18, x8=0x3AB028)
    check((m.reg_read(X+2), m.reg_read(X+3)) == (ptr, capacity), "internal attachment")
    result, status = setter(r, (ptr, capacity), desc)
    check(result == status == 0 and m.mem_read(WORK, SIZE) == mini[255:-1], "internal copy")
    m.context_restore(caller)
    run(m, 0x1B6588, 0x1B65D8, x0=int(result == 0))
    check(not r.live and r.logs[0x82192F] == 1 and m.mem_read(WORK, SIZE) == mini[255:-1],
          "copy must survive parser release")


def routes(d):
    # Compare host method names, the common setter and the separate ADCL
    # callback. No A491 request is prepared.
    from bcal_boot_order_static import calls

    m = Receiver(d).m
    run(m, 0x19EDCC, 0x19F830, x23=int.from_bytes(b"A119", "big"), sp=STACK)
    check(m.reg_read(X+16) & 0xFFFFFFFF == 0x274B54, "A119 tag")
    run(m, 0x1EFFEC, 0x1F0814, x0=int.from_bytes(b"A491", "big"))
    check(m.reg_read(X+16) & 0xFFFFFFFF == 0x1F42CC, "A491 tag")
    check(get(m, 0x89CC20+0x3D0, "I") == (0x293AE8,), "AP method")
    check(get(m, 0x879C30+0x648, "I") == (0x25EC98,), "ADCL callback")
    check(get(m, 0x876180+0x60, "I") == (0x2D3364,), "block setter")
    verify(d, {
        0x1F42F0: "cmp w8, #0x41b", 0x1F4438: "csel x7, x8, x9, lo",
        0x1F445C: "mov x17, #0x3d0", 0x1F4484: "blraa x11, x16",
        0x293B88: "bl #0x271d5c", 0x1F4488: "bl #0x1dd138",
        0x31F2A8: "str x0, [x19, #0x158]", 0x31F2AC: "adrp x16, #0x32e000",
        0x31F2B0: "add x16, x16, #0x124", 0x31F2B8: "str x16, [x0]",
        0x32E1AC: "mov x17, #0x648", 0x32E1D0: "blraa x10, x16",
        0x25ED48: "bl #0x1db7cc", 0x1B65D4: "bl #0x2b064",
    })
    sites, _ = calls(d, [(0, 0x38820C)], (0x271D5C,))
    check(sites[0x271D5C] == [0x274CF0, 0x293B88], "direct set calls")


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
    routes(d)
    early, started = service_flags(d)
    initial = inputs(d, fixture()[0])
    for mini in fixture():
        local_parser(d, mini)
        descriptor, samples = inputs(d, mini)
        states = []
        for host, pad in ((started, 0), (early, 0), (early, 0xA5)):
            r = Receiver(d)
            r.accept(47, (), *initial)
            select(r, descriptor, host)
            if not host:
                mapped_control(r, samples, pad)
            result = setter(r, (0, 0) if host else (STORAGE, CAPACITY))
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
    print("DCP-local parser: same allocation reached receiver; copy survived release.")
    print("No real mapping, Linux delivery, service timing or hardware tested.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true", help="read public Apple ranges into RAM")
    source.add_argument("--file", type=Path, help="decoded 26B123 DCP with 4 KiB header")
    args = parser.parse_args()
    audit(apple()[0] if args.apple else args.file.read_bytes())
