"""J604 WPC vs BLM. Offline by default. --read appends one fixed get and narrow log counts."""

import argparse
import ctypes as ct
import json
import re
import struct
import subprocess
from datetime import datetime

from bcal_isolation import (
    DATA,
    META,
    OBJ,
    STACK,
    STREAM,
    X,
    arm,
    check,
    get,
    machine,
    put,
    run,
    uc,
)
from lac_read import Reader, validate
from pza_controls import live

GRID = META + 0x38000
TC = META + 0x31000
KEYS = {
    43: "uniformity2D",
    160: "PCCEnable",
    173: "BypassPCC2DLed",
    176: "DisablePCC2DBrc",
    196: "ModeBlm",
}
PC = arm.UC_ARM64_REG_PC


def names(d):
    for i, name in KEYS.items():
        p = struct.unpack_from("<I", d, 0x870E78 + (i - 301) * 8)[0]
        check(d[p : p + len(name) + 1] == name.encode() + b"\0", "unexpected property")
    check(struct.unpack_from("<II", d, 0x399238) == (0, 1), "block 20 arg count")


def control(m):
    # The constructor shares an object between the pipeline slot and WPC.
    put(m, META + 0xE0, "Q", GRID)
    run(m, 0x251940, 0x251948, x0=OBJ + 0x30, x1=GRID)
    check(get(m, OBJ + 0xC0, "Q") == (GRID,), "WPC object")
    rows = []
    for valid in (0, 1):
        put(m, GRID + 8, "B", valid)
        for requested in (1, 0, 1):
            put(m, DATA + 0x40, "B", requested)
            run(m, 0x269044, 0x5F00, x0=META, x1=DATA, lr=0x5F00)
            check(
                m.reg_read(X) == 0
                and get(m, GRID + 8, "B") == (valid + requested * 2,),
                "43 callback",
            )
            # Other WPC terms absent. Capture the real call arguments. No stream or device.
            put(m, OBJ + 0x104, "I", 0xFFFFFFFF)
            run(m, 0x255598, 0x2555D8, sp=STACK, x24=OBJ, x20=STREAM, x21=0)
            addr = m.reg_read(X + 1)
            word = get(m, m.reg_read(X + 2), "I")[0]
            check(
                (addr, m.reg_read(X + 3), word)
                == (0x900004, 1, 0x21 * valid * requested),
                "WPC register",
            )
            # Additional case starts just after independent terms were evaluated.
            m.ctl_flush_tb()
            run(m, 0x252FF4, 0x25304C, sp=STACK, x19=OBJ, x20=DATA + 128, x21=16, x22=1)
            combined = m.reg_read(X + 8) | m.reg_read(X + 9)
            check(combined == 0x1D + 32 * valid * requested, "other WPC terms")
            rows.append([valid, requested, hex(word), hex(combined)])
    return {
        "stream_offset": hex(addr),
        "columns": ["valid", "requested", "alone", "with_other_terms_0x1d"],
        "rows": rows,
    }


def grid_get(m):
    # V1 fixed and V2 buffered getters. Stop on error before logging. No mapped device buffers.
    put(m, GRID + 0x18, "I", 64)
    put(m, GRID + 8, "B", 3)
    tests = []
    for length in (0, 3 * 64 * 64 * 4, 3 * 64 * 64 * 256):
        m.mem_write(DATA, b"\0" * 4048)
        put(m, DATA + 0x5F4, "I", 64)
        stop = 0x2734F8 if length == 49152 else 0x2A233C
        run(m, 0x27327C, stop, sp=STACK, x0=META, x1=DATA, x2=0, x3=0, x4=0, x5=length)
        if stop == 0x2734F8:
            check(m.reg_read(X) == 0x80000001, "size guard")
            capacity = None
        else:
            capacity = m.reg_read(X + 8)
            check(
                m.reg_read(X + 22) == 64 and capacity == (18 if not length else 0),
                "grid guard",
            )
        tests.append(
            {
                "synthetic_length": length,
                "max_edge_at_comparison": capacity,
                "stop": hex(stop),
            }
        )
    return tests


def tc2d(m):
    # Observe property arguments. All getters, setters and logging are outside the emulator.
    put(m, TC + 8, "Q", META)
    put(m, META, "Q", TC + 0x400)
    put(m, STREAM, "Q", TC)
    calls = []

    def stub(u, pc, sz, ctx):
        if pc in (0x2764E8, 0x276524, 0x27655C, 0x2765D4, 0x276610, 0x27664C):
            u.reg_write(X, STREAM)
        elif pc in (0x2764FC, 0x276534, 0x27656C, 0x2765E8, 0x276620, 0x27665C):
            calls.append([KEYS[u.reg_read(X + 1)], u.reg_read(X + 2)])
            u.reg_write(X, 0)
        else:
            return
        u.reg_write(PC, pc + 4)

    h = m.hook_add(uc.UC_HOOK_CODE, stub, begin=0x276478, end=0x276660)
    rows = {}
    for n, expected in (
        (1, [(196, 0), (173, 0), (176, 0), (160, 1)]),
        (2, [(196, 0), (173, 1), (176, 1)]),
    ):
        calls.clear()
        put(m, DATA, "I", n)
        run(m, 0x276478, 0x276664, sp=STACK, x20=DATA, x21=TC)
        check(calls == [[KEYS[i], v] for i, v in expected], "TC2D lowered properties")
        rows[str(n)] = calls.copy()
    m.hook_del(h)
    return rows


def read_status():
    props = live(KEYS.values())
    reader = (
        Reader()
    )  # confirms active primary via the same LAC status read as lac_read
    b = ct.create_string_buffer(4048)
    start = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    status = reader._get(reader._fb, 20, b, len(b), None, 0)
    result = {"properties": props, "get20": hex(status)}
    if not status:
        result["version"] = struct.unpack_from("<I", b.raw)[0]
        result["flag0"] = b.raw[8] & 1
    else:
        p = subprocess.run(
            [
                "/usr/bin/log",
                "show",
                "--info",
                "--start",
                start,
                "--predicate",
                'eventMessage CONTAINS[c] "Uniformity Compensator get" AND eventMessage CONTAINS[c] "grid_size too big"',
            ],
            capture_output=True,
            timeout=25,
        )
        result["log_query_ok"] = p.returncode == 0
        result["edge_over_capacity"] = [
            [int(a), int(b)]
            for a, b in re.findall(rb"grid_size too big \((\d+) > (\d+)\)", p.stdout)
        ]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--read", action="store_true")
    args = parser.parse_args()
    names(validate()[4096:])
    m = machine(
        extra_code=(
            (0x251000, 0x3000),
            (0x255000, 4096),
            (0x269000, 4096),
            (0x273000, 4096),
            (0x276000, 4096),
            (0x2A2000, 4096),
        )
    )
    report = {
        "model": "Mac16,1",
        "build": "26D5036g",
        "wpc": control(m),
        "get20_offline": grid_get(m),
        "tc2d_requests_offline": tc2d(m),
    }
    if args.read:
        report["live"] = read_status()
    print(json.dumps(report, indent=2))
