"""Locate the endpoints of the J604 BLM diagnostic cases. Unicorn RAM only.

No host connection, IOKit, panel, or bus. Stop before any transfer. No live
messages or files in a firmware/driver format are created.
"""

import json
import struct

from bcal_isolation import (
    DATA,
    META,
    OBJ,
    OUTPUT,
    STREAM,
    check,
    get,
    machine,
    put,
    run,
    uc,
)
from bcal_isolation import STACK as DCP_STACK
from pza_m3 import CODE, RAM, STACK, image, validate


def channel(d):
    check(
        d[0x83CD6A:].startswith(
            b"virtual bool BLMDiagsMailboxChannel::send_cmd_async_gated"
        ),
        "channel",
    )
    check(struct.unpack_from("<I", d, 0x8A0B00 + 0x48)[0] == 0x2AC6C8, "channel slot")
    m = machine(extra_code=((0x2AC000, 4096),))
    m.mem_map(OUTPUT + 0x1000, 4096, 3)
    put(m, OBJ + 0x10, "QQ", STREAM, META)
    put(m, OBJ + 0x60, "Q", META)
    put(m, STREAM, "Q", OUTPUT)
    results = []
    for i in range(8):
        # Placeholder fields. Stop after descriptor staging, before the scheduler.
        put(m, DATA, "III", i, 0, 1)
        put(m, OUTPUT + 0x169C, "III", 0, 0, 0)
        run(
            m,
            0x2AC6CC,
            0x2AC8BC if i == 7 else 0x2ACABC,
            x0=OBJ,
            x1=DATA,
            sp=DCP_STACK - 0x2000,
        )
        payload = bytes(m.mem_read(OUTPUT + 0x169C, 12))
        check(payload[0] == (i + 3 if i < 7 else 0), "diagnostic case")
        if i < 7:
            results.append(payload)
    return results


def endpoint(blob, payload):
    from unicorn import arm_const as reg

    m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
    m.mem_map(CODE, 0x9000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(CODE, blob)
    m.mem_map(RAM, 0x12000, 3)
    m.mem_map(0x50020000, 4096, 3)
    # No BLM config or table addresses mapped. A reference to them would fail.
    m.mem_write(RAM + 0x169C, payload)
    put(m, 0x50020810, "I", payload[0])
    m.reg_write(reg.UC_ARM_REG_SP, STACK)
    m.reg_write(reg.UC_ARM_REG_R5, 0x50020100)
    m.emu_start(0x100551, 0x100696, count=100)
    check(m.reg_read(reg.UC_ARM_REG_PC) == 0x100696, "diagnostic dispatch")
    q = get(m, RAM + 0x683C, "I")[0]
    result = {"mailbox_case": payload[0], "worker": q}
    if not q:
        check(get(m, RAM + 0x6830, "I")[0] == 9, "wake acknowledgement")
        result["destination"] = "wake_ack"
        return result
    visited = []

    def stop(cpu, p, n, user):
        if p in (0x1010C4, 0x10129A, 0x10131A, 0x101440, 0x101770, 0x1016E4):
            visited.append(hex(p))
        if p in (0x10112E, 0x101726, 0x101788):
            cpu.emu_stop()

    m.hook_add(uc.UC_HOOK_CODE, stop)
    m.reg_write(reg.UC_ARM_REG_SP, STACK)
    m.emu_start(0x100749, 0x108880, count=250)
    pc = m.reg_read(reg.UC_ARM_REG_PC)
    check(
        len(visited) == 1 and pc in (0x10112E, 0x101726, 0x101788), "transfer boundary"
    )
    result.update(
        leaf=visited[0], destination="BCON_SPI" if pc == 0x10112E else "Lume_port"
    )
    return result


def main():
    d = validate()
    blob = image(d)
    print(json.dumps([endpoint(blob, p) for p in channel(d[4096:])], indent=2))


if __name__ == "__main__":
    main()
