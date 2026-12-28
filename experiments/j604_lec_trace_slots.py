"""Distinguish three M4 paths: observer slots, register trace, frame trace.

Inspect the property names and direct registrations in decoded public files.
Invoke only the short property callbacks against a private RAM fixture and
stop before the frame logger. No host services, real settings or trace data.
"""

import argparse
from collections import Counter
from functools import lru_cache
from itertools import product
from pathlib import Path
from struct import unpack_from

from bcal_isolation import OBJ, STACK, X, arm, put, run, uc
from j604_lec_ah_windows import EARLY, LATE, image
from j604_lec_dimension_calls import address, call, records, row
from j604_lec_property_handlers import INSERT, direct_ids, edges
from j604_lec_property_versions import M4, names
from j604_lec_stream_flow import instructions, num, span

# Property number, direct registration site, common insertion routine.
OLD = {
    "24B2083-t8132.dcp": (85, 0x249b0c, 0x1ae14c),
    "MBP-24B2083-t604xdcp.im4p": (85, 0x21ef0c, 0x19e5f8),
    "iPad16-21F84-t8132dcp.im4p": (83, 0x2564c8, 0x1be604),
}


@lru_cache(maxsize=64)
def decode(word):
    return row(word, 0)[1:3]


def slots(raw):
    prefix, code = span(raw)
    marks, methods = [], []
    for i, word in enumerate(memoryview(code).cast("I")):
        if word & ~31 == 0xf2e00000 | (0x2017 << 5):
            marks.append(4*i)
        if word & ~31 == 0xf2e00000 | (0xf4c9 << 5):
            methods.append(4*i)
    assert len(methods)-len(marks) == int(prefix != 25)
    for a, b in zip(marks, methods[-len(marks):], strict=True):
        assert 12 <= b-a <= 84
        op, source = decode(code[a+8:a+12])
        jump, dest = decode(code[b+4:b+8])
        assert op == "ldr" and source[1:] == ["[r16]"]
        assert jump in ("braa", "blraa") and source[0] == dest[0]

    # One aligned method label also appears inside a different small
    # object table. Distinguish its third slot from the first-slot calls.
    ((loc, pointer),) = records(raw[prefix:], 0xf4c9).items()
    # iPad DNUB uses distinct origins for code offsets and the data table.
    bias, delta = (0x23000, 0x6b000) if prefix == 25 else (0, 0)
    pc = pointer+bias
    assert [row(code, p+bias)[1] for p in unpack_from_pair(raw, prefix+loc-16)] == ["ret", "b"]
    assert address(code, pc+28, 4)+0x10+delta == loc-16
    assert row(code, pc+0x14)[3] == "w0, #0x10"
    assert row(code, pc+0x24)[3] == "x16, x16, #0x10"
    assert row(code, pc+0x34)[3] == "x8, [x19, #8]"
    assert row(code, pc+0x38)[3] == "x16, x8, [x0]"
    return len(marks)


def unpack_from_pair(raw, pc):
    return unpack_from("<I", raw, pc)[0], unpack_from("<I", raw, pc+8)[0]


def identify(name, raw):
    code = span(raw)[1]
    table = names(raw, 110)
    ident = table.index(b"RuntimeProperty::registerTraceEnable")
    assert table[ident+1] == b"RuntimeProperty::frameInfoTraceEnable"
    if name in OLD:
        expected, site, insertion = OLD[name]
        assert ident == expected
        direct, incoming = edges(code, len(code))
        assert len(direct[insertion]) == 3
        ctor = direct[insertion][0]-0x80
        handlers = []
        for j, p in enumerate((site, site+44)):
            assert call(code, p) == ctor
            assert row(code, p-16)[3] == f"w1, #{ident+j:#x}"
            assert row(code, p-12)[3] == "w2, #0"
            assert row(code, p-24)[3] == "x3, x16"
            assert row(code, p-36)[1] == "adr"
            assert all(q not in incoming for q in range(p-32, p+4, 4))
            handlers.append(num(row(code, p-36)[2][1]))
        return ident, handlers[0], handlers[1], 0

    assert ident == 99
    insertion = INSERT[name] if name in INSERT else M4[name][0]
    ids, _ = direct_ids(raw, insertion, "604x" in name, int(name == "26B123"))
    assert ident not in ids
    ((_, p),) = ids[ident+1]
    assert row(code, p-20)[3] == "x3, x16"
    return ident, None, address(code, p-32, 4), len({p for group in ids.values() for _, p in group})

def callbacks(name, raw, stub, frame):
    code = span(raw)[1]
    machine = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    machine.ctl_set_cpu_model(arm.UC_CPU_ARM64_MAX)
    machine.mem_map(0, (len(code)+4095) & ~4095, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    machine.mem_write(0, code)
    machine.mem_map(OBJ, STACK-OBJ+4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    events = []
    machine.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE,
                     lambda m, k, a, n, *_: events.append((k, a, n)))
    if stub is not None:
        assert [(op, args) for _, op, _, args in instructions(code, stub, stub+8)] == [
            ("mov", "w0, #0"), ("ret", "")]
    if name in OLD:
        parent = 0x80
        stream, buffer = (0x53b0, 0x5578) if name.startswith("iPad") else (0x5470, 0x5648)
    else:
        parent = 0x90
        stream, buffer = (0x5f38, 0x6170) if name == "26B123" else (0x6380, 0x65b8)
    instance, data, kind = OBJ+0x1000, OBJ+0x9000, OBJ+0xa000
    put(machine, OBJ+parent, "Q", instance)
    regs = dict(x0=OBJ, x1=data, x2=kind, sp=STACK)
    tag = frame+(44 if stub is not None else 36)
    assert row(code, tag)[1] == "b"
    read = uc.UC_MEM_READ
    counts = Counter()
    for phase, present, value in product((0, 1, 2), range(2), range(256)):
        put(machine, data+64, "B", value)
        put(machine, kind, "I", phase)
        put(machine, instance+stream, "Q", OBJ+0xb000 if present else 0)
        if stub is not None:
            events.clear()
            run(machine, stub, stub+4, **regs)
            assert machine.reg_read(X) == 0 and not events
            counts["stub"] += 1
        events.clear()
        end = tag+8 if phase != 1 else tag if present else tag+20
        run(machine, frame, end, **regs)
        expect = [(read, kind, 4)]
        if phase != 1:
            assert machine.reg_read(X) == 0
        else:
            expect += [(read, OBJ+parent, 8), (read, instance+stream, 8)]
            if present:
                expect.append((read, data+64, 1))
                assert machine.reg_read(X) == instance+buffer
                assert machine.reg_read(X+1) == (int(value != 0) if stub is not None else value)
                counts["transfer"] += 1
            else:
                assert machine.reg_read(X) == 0x80000104
        assert events == expect
        counts["frame"] += 1
    return counts


def audit(modern):
    assert set(modern) == set(EARLY) | set(LATE)
    total = Counter()
    for name, raw in modern.items():
        n = slots(raw)
        number, stub, frame, calls = identify(name, raw)
        counts = callbacks(name, raw, stub, frame)
        total.update(counts)
        total.update(slots=n, registrations=calls)
        print(name, "IDs", number, number+1, "observer labels", n, "frame handler", hex(frame))
    assert total == {"stub": 4608, "frame": 15360, "transfer": 2560,
                     "slots": 6197, "registrations": 1295}
    print("Synthetic handler paths.", dict(total), "No physical trace or firmware calls.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--files", type=Path)
    args = parser.parse_args()
    audit({name: image(name, args.files) for name in (*EARLY, *LATE)})
