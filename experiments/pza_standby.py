"""J604 standby request, M3 decision and two DCP callbacks in private Unicorn RAM.
Only live operations are allowlisted property reads and local file reads.
"""

import json

from bcal_isolation import META, OBJ, OUTPUT, STACK, STREAM, X, check, get, put, run, uc
from bcal_postpack import CTRL, END, PC, banks, scalar
from pza_controls import controls, live
from pza_current_only import OFF, SHARED, Bench, count, validate
from pza_m3 import CODE, PORT, RAM, image, reg
from pza_m3 import CTRL as MC
from pza_m3 import STACK as TS

CMD = SHARED + 0xC34
ARG, OPT = META + 0x36000, META + 0x36100


class Controller:
    def __init__(self, blob, m):
        self.c = c = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
        c.mem_map(CODE, 0x9000, 5)
        c.mem_write(CODE, blob)
        c.mem_map(RAM, 0x12000, 3)
        c.mem_map(PORT, 0x30000, 3)
        c.mem_write(PORT, bytes(m.mem_read(OUTPUT + 0x6B4000, 0x30000)))
        put(c, RAM + 0x8418, "I", 2)
        self.writes = []
        self.events = []

        def direct(cpu, access, addr, n, value, ctx):
            self.writes.append(addr - PORT)

        def skip(cpu, pc, n, ctx):
            cpu.reg_write(reg.UC_ARM_REG_PC, (pc + n) | 1)

        def send(cpu, pc, n, ctx):
            self.events.append(
                tuple(cpu.reg_read(reg.UC_ARM_REG_R0 + i) for i in range(3))
            )
            cpu.reg_write(reg.UC_ARM_REG_PC, cpu.reg_read(reg.UC_ARM_REG_LR) | 1)

        c.hook_add(uc.UC_HOOK_MEM_WRITE, direct, begin=PORT, end=PORT + 0x2FFFF)
        # Only direct state machine / transition operations, not peripheral services.
        for site in (0x1056DA, 0x1056DE, 0x1056E2, 0x1056FC, 0x105714, 0x10574C):
            c.hook_add(uc.UC_HOOK_CODE, skip, begin=site, end=site)
        c.hook_add(uc.UC_HOOK_CODE, send, begin=0x107010, end=0x107010)

    def request(self, command, ready=1, busy=0):
        self.events.clear()
        self.writes.clear()
        c = self.c
        put(c, RAM + 0x8413, "B", ready)
        put(c, RAM + 0xC34, "I", command)
        c.reg_write(reg.UC_ARM_REG_SP, TS)
        c.reg_write(reg.UC_ARM_REG_R9, RAM)
        c.reg_write(reg.UC_ARM_REG_R4, busy)
        before = get(c, MC, "I")[0]
        c.emu_start(0x1064B5, 0x106518, count=300)
        check(c.reg_read(reg.UC_ARM_REG_PC) == 0x106518, "M3 stop")
        state = get(c, RAM + 0x8418, "I")[0]
        after = get(c, MC, "I")[0]
        check((before ^ after) in (0, 4096), "unexpected control changes")
        return {
            "state": state,
            "ctrl": hex(after),
            "direct_writes": [hex(p) for p in self.writes],
            "events": list(self.events),
        }


def trial(dcp, staged):
    b = Bench()
    m = b.m
    b.prepare(b.zero if staged else b.factory, b.factory if staged else None)
    ctl = Controller(image(dcp), m)
    original = (banks(m), b.stats(), b.pending())
    wake = []
    labels = []

    def external(cpu, pc, n, info):
        dest, res = info
        if pc == 0x2D0ADC:
            wake.append(get(cpu, cpu.reg_read(X + 1), "I")[0])
        if pc == 0x2CE4B8:
            cpu.reg_write(X + 20, cpu.reg_read(X + 1))
            cpu.reg_write(X + 21, OBJ + 0x27F78)
        if pc == 0x2CE690:
            p = cpu.reg_read(X + 3) + 4096
            labels.append(dcp[p : p + 64].split(b"\0")[0].decode().strip())
        if res is not None:
            cpu.reg_write(X, res)
        cpu.reg_write(PC, dest)

    for pc, dest, res in (
        (0x2D09DC, 0x2D09E0, 1),
        (0x2D09F0, 0x2D0A18, STREAM),
        (0x2D0A98, 0x2D0AC0, META),
        (0x2D0ADC, 0x2D0AE0, 0),
        (0x2CE4B8, 0x2CE4EC, 3),
        (0x2CE690, 0x2CE694, 0),
        (0x2CA648, 0x2CA64C, 0),
    ):
        m.hook_add(uc.UC_HOOK_CODE, external, (dest, res), begin=pc, end=pc)
    m.ctl_flush_tb()

    def call(pc):
        run(m, pc, END, x0=OBJ, x1=ARG, x2=OPT, lr=END, sp=STACK)
        return m.reg_read(X)

    def transition(standby):
        b.events.clear()
        put(m, ARG + 64, "I", int(standby))
        put(m, OPT, "I", 1)
        check(call(0x2D09B0) == 0, "callback status")
        cmd = scalar(m, CMD)
        check(
            b.events == [(CMD, cmd)] and (cmd >> 11) & 7 == 2 - int(standby),
            "DCP request",
        )
        delayed = ctl.request(cmd, ready=int(standby), busy=int(standby))
        check(
            not delayed["direct_writes"]
            and not delayed["events"]
            and delayed["state"] == 1 + int(standby),
            "M3 guard",
        )
        r = ctl.request(cmd)
        check(
            r["events"] == [(24, 15 - int(standby), 0)]
            and r["state"] == 2 - int(standby),
            "M3 event",
        )
        check(
            r["direct_writes"] == (["0x10"] if standby else ["0x10", "0x5c", "0x58"]),
            "transition writes",
        )
        put(m, ARG + 8, "3I", *r["events"][0])
        # Exercise both consumers at their boundaries, no assumption about scheduling.
        call(0x2CA5F0)
        call(0x2CE498)
        flags = get(m, OBJ + 0xC0, "3B")
        check(
            flags == (1, 0, 1)
            and original == (banks(m), b.stats(), b.pending())
            and b.events == [(CMD, cmd)],
            "DCP response",
        )
        check(get(m, OBJ + 0x1D0, "B") == (1,) and b.active() == 1, "receiver guard")
        # Run the refusal prefix against the actual emulated flags then discard the test.
        snapshot = bytes(m.mem_read(OBJ, 0x30000))
        run(m, 0x2D7C5C, 0x2D7F28, x0=OBJ)
        status = m.reg_read(X + 8)
        after = get(m, OBJ + 0x1D0, "B")[0]
        check(status == 0x8000000B and after == 0, "guard result")
        m.mem_write(OBJ, snapshot)
        r.update(
            dcp_flags=flags,
            guard_status=hex(status),
            valid_after_refusal=after,
            callback=labels[-1],
        )
        return r

    start = scalar(m, CMD)
    check(
        (start >> 11) & 7 == 2 and get(m, OBJ + 0xC0, "3B") == (1, 0, 0),
        "initial state",
    )
    details = [transition(True), transition(False)]
    check(
        scalar(m, CMD) == start
        and get(ctl.c, MC, "I")[0] == scalar(m, CTRL)
        and wake == [6],
        "resume",
    )
    put(m, ARG + 8, "3I", 17, 15, 0)
    call(0x2CA5F0)
    alt = get(m, OBJ + 0xC0, "3B")
    check(alt == (1, 1, 1), "other event")
    b.step(OFF)
    check(not b.active(), "power-off control")
    b.record(b.factory)
    return {
        "nonzero_current": count(original[0][1]),
        "pending": original[2],
        "transitions": details,
        "wake_service_stub": wake,
        "quiesce_event_flags": alt,
        "power_off_accepts_factory": True,
    }


def result():
    dcp = validate()
    entry = controls(dcp[4096:])[247]
    check(
        entry["name"] == "BLMStandbyEnable" and entry["callback"] == "0x2d09b0",
        "property",
    )
    flags = live(
        [
            "BLMStandbyEnable",
            "BLMPowergateEnable",
            "BLMAHMode",
            "PCC2DEnable",
            "ModeBlm",
            "enableLAC",
            "enableBLMSloper",
            "IOMFBSupports2DBL",
        ]
    )
    return {
        "live": flags,
        "entry": entry,
        "simulated": {
            name: trial(dcp, f) for name, f in (("factory", False), ("staged", True))
        },
    }


if __name__ == "__main__":
    print(json.dumps(result(), indent=2))
