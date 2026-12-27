"""Separate software callback selection from LEC bits 2..5 at completion.

Vector entry, queue state, clock and acknowledgement timing are fixtures.
Only original CPU instructions and emulated RAM. No peripheral access.
"""

import argparse
from hashlib import sha256
from itertools import product
from pathlib import Path

from bcal_isolation import get, put
from j604_lec_bits_columns import BITS, END
from j604_lec_cache_reads import observers
from j604_lec_history_queue import Completion, SENTINEL
from j604_lec_m3_control import (
    CACHE, CODE, CTRL, JOBS, MAPPER, PORT, RAM, SAVED, STACK, VERSIONS, apple,
    check, dcp_file, image, job, reg, uc,
)
from j604_lec_mapper_lts import ACTIVE

# Vector, timestamp index, acknowledgement bit, precondition, result, value.
SLOTS = {
    "PL": (83, 25, 11, 0x66C0, 0x6C5C, 2),
    "RXTC": (97, 31, 19, 0x66C0, 0x6C5C, 3),
    "Mapper": (84, 26, 12, 0x66C0, 0x6C5C, 4),
    "LTS": (84, 26, 12, 0x6760, 0x6C80, 2),
    "LAS": (147, 32, 20, 0x6794, 0x6DF4, 2),
    "AH": (86, 28, 14, 0x67C8, 0x6F40, 3),
}
READ, WRITE = uc.UC_MEM_READ, uc.UC_MEM_WRITE


class Reply(Completion):
    def __init__(self, raw):
        super().__init__(raw)
        self.m.mem_map(PORT+0x4000, 0x1D000, uc.UC_PROT_READ)
        self.m.hook_add(uc.UC_HOOK_MEM_READ, self.ack, begin=PORT+0x18, end=PORT+0x1B)
        self.m.ctl_flush_tb()

    def ack(self, cpu, kind, addr, n, value, _):
        # In these two handlers the CPU polls a bit after writing it.
        # Supply either an immediate clear or two busy reads then a clear.
        assert addr == PORT+0x18 and n == 4 and self.polls <= self.delay
        assert get(cpu, addr, "I") == (self.mask,)
        if self.polls == self.delay:
            put(cpu, addr, "I", 0)
        self.polls += 1

    def respond(self, name, parent, bits, status, delay):
        vector, event, bit, required, result, value = SLOTS[name]
        slot = RAM + 0x6888 + JOBS[name][3]*4
        q = self.m
        q.context_restore(self.ctx)
        for base, n in ((RAM, 0x12000), (PORT, 0x4000), (0x40298000, 4096)):
            q.mem_write(base, bytes(parent.mem_read(base, n)))
        if name in ("PL", "RXTC", "Mapper"):
            assert get(q, MAPPER+0x1E4, "I") == (0,)
        assert get(q, RAM+result, "I") == (0,)
        assert get(q, ACTIVE, "B") == (1,) and get(q, slot, "I")[0]
        put(q, RAM+required, "I", 2 if name == "AH" else value)
        put(q, 0x4029806C, "I", 12345)
        put(q, PORT+0x30, "I", status << 12)
        control = (get(q, CTRL, "I")[0] & ~BITS) | bits << 2
        put(q, CTRL, "I", control)
        self.polls, self.delay, self.mask = 0, delay, 1 << bit
        q.reg_write(reg.UC_ARM_REG_SP, STACK)
        q.reg_write(reg.UC_ARM_REG_LR, SENTINEL | 1)
        pc = get(q, CODE+4*vector, "I")[0]
        self.accesses.clear()
        q.emu_start(pc, SENTINEL, count=600)
        assert q.reg_read(reg.UC_ARM_REG_PC) == SENTINEL
        polls = delay + 1 if name in ("AH", "RXTC") else 0
        assert self.polls == polls
        assert (READ, slot, 4, None) in self.accesses
        assert (WRITE, RAM+result, 4, value) in self.accesses
        assert get(q, RAM+result, "I") == (value,)
        assert get(q, RAM+0x1498+event*4, "I") == (12345,)
        assert get(q, CTRL, "I") == (control,) and get(q, ACTIVE, "B") == (0,)
        assert not any(a < SAVED+4 and a+n > SAVED for _, a, n, _ in self.accesses)
        io = [e for e in self.accesses if PORT <= e[1] < PORT+END]
        assert io == [(READ, PORT+0x30, 4, None), (WRITE, PORT+0x18, 4, self.mask)] + [
            (READ, PORT+0x18, 4, None)] * polls, (name, io)
        assert ((READ, RAM+0x1698, 4, None) in self.accesses) == (status == 0)
        return tuple(self.accesses)


def audit(raw):
    key = sha256(raw).hexdigest()
    check(__debug__ and key in VERSIONS, "pinned J604 DCP and assertions")
    m, write, run, events, reset = observers(raw, image(raw))
    replies = Reply(raw)
    n = 0
    assert set(SLOTS) == set(JOBS)
    for name in JOBS:
        refs = {}
        for early in range(16):
            reset()
            control = 0x11000 | early << 2
            write(CTRL, control)
            run(0x9E0, 0xA64, r4=CACHE, r5=CTRL, r6=0)
            job(m, write, run, name)
            assert get(m, CTRL, "I")[0] & BITS == early << 2
            assert get(m, SAVED, "I") == (control,)
            delays = (0, 2) if name in ("AH", "RXTC") else (0,)
            for late, status, delay in product(range(16), range(2), delays):
                seq = replies.respond(name, m, late, status, delay)
                assert refs.setdefault((status, delay), seq) == seq
                n += 1
        assert refs[0, 0] != refs[1, 0]
        if len(refs) == 4:
            assert refs[1, 2] != refs[1, 0]
    assert n == 4096
    print(VERSIONS[key][0], "96 submissions. 4,096 simulated completions across six jobs.",
          "Only the fixed status and acknowledgement words accessed in the LEC window.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--apple", action="store_true")
    group.add_argument("--file", type=Path)
    args = parser.parse_args()
    if args.apple:
        audit(apple()[0])
    elif args.file:
        audit(args.file.read_bytes())
    else:
        audit(dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4"))
