"""A simulator-only output policy for J604. This is not a device interface.
Replay stock BCAL once. Change only the two emulated current payload words
during selected reconfiguration events. No firmware edits or host writes.
"""

import json
from collections import Counter

from bcal_isolation import (
    META,
    OBJ,
    OUTPUT,
    SIZE,
    STACK,
    STREAM,
    WORK,
    N,
    X,
    check,
    put,
    run,
    uc,
)
from bcal_postpack import CTRL, LIMIT, PC, banks, configure, scalar
from pza_current_only import CURRENT, FRAME, FULL, ON, STATIC, Bench, count, diff
from pza_staging import run_stage

FIRST = min(CURRENT)
PAYLOAD = {FIRST + 12 * i + j for i in range(N) for j in (0, 4)}
IMPLEMENTED = 0x1FFF1FFF


class Trial:
    def __init__(self, *, padding=False):
        self.b = b = Bench()
        m = b.m
        m.mem_write(OBJ, b.template)
        b.record(b.factory)
        put(m, OBJ + 8, "Q", META + 0x35000)
        trace, _ = configure(
            m, bytes(m.mem_read(OBJ, 0x30000)), pending=2, profile=1, features=(1, 1, 0)
        )
        self.source = bytes(m.mem_read(OBJ + 0xC4, 0x1D1 - 0xC4))
        self.original = banks(m)
        self.raw = {p: v for p, v in trace if p in CURRENT}
        check(
            len(self.raw) == N * 3 and {p for p, v in self.raw.items() if v} == PAYLOAD,
            "payload layout",
        )
        check(scalar(m, CTRL) == 0x11107C and b.pending() == 0, "control fixture")
        self.padding = padding
        self.dual_padding = False
        self.enabled = False
        self.work = Counter()
        self.seen = []

        def before_current_store(cpu, pc, n, ctx):
            # Inspect one emulated store only. The emitter still reads the real
            # samples. Leave all reserved bits and the other bank untouched.
            offset = cpu.reg_read(X + 9)
            value = cpu.reg_read(X + 22) & 0xFFFFFFFF
            check(
                cpu.reg_read(X + 11) == OUTPUT
                and offset in PAYLOAD
                and self.raw[offset] == value,
                "pre-store value",
            )
            self.seen.append(offset)
            if self.enabled and not self.padding:
                cpu.reg_write(X + 22, value & ~IMPLEMENTED)

        m.hook_add(uc.UC_HOOK_CODE, before_current_store, begin=0x2C98B0, end=0x2C98B0)

        def group(cpu, pc, n, ctx):
            self.work[pc] += 1
            # Counterfactuals at the two loop decisions in an emulator. Do not
            # write the header, stride, input buffer, output buffer, or code.
            if pc == 0x2C982C:
                check(cpu.reg_read(X + 8) == 4, "current point count")
                if self.enabled and self.padding:
                    cpu.reg_write(X + 8, 0)
            if pc == 0x2C96E0:
                check(cpu.reg_read(X + 25) == 2, "dual points")
                if self.dual_padding:
                    # Keep the original offset of S3 for the next group.
                    cpu.reg_write(PC, 0x2C97A8)

        for pc in (
            0x2C982C,
            0x2C96E0,
            0x2C97E8,
            0x2C9958,
            0x2C9768,
            0x2C9860,
            0x2C9880,
        ):
            m.hook_add(uc.UC_HOOK_CODE, group, begin=pc, end=pc)
        m.ctl_flush_tb()
        self.execute(ON)
        self.stats = b.stats()
        check(b.active() and banks(m) == self.original, "active baseline")

    def execute(self, entry):
        b = self.b
        m = b.m
        self.seen.clear()
        self.work.clear()
        b.events.clear()
        if entry == "transition":
            # The same power-off/on prefixes as pza_power. No power or mailbox I/O.
            run(m, 0x2D81F4, 0x2D8274, x0=1, x19=OBJ, x20=STREAM, sp=STACK)
            check(b.active() and b.pending() == 0x1FB, "off prefix")
            run(m, 0x2CF008, 0x2CF02C, x19=OBJ, x0=1)
            check(not b.active() and b.pending() == 0x1FB, "wake prefix")
        else:
            run_stage(m, entry, int(entry == ON))
        check(
            scalar(m, LIMIT) == 20646 and scalar(m, CTRL) == 0x11107C,
            "shared limits and flags",
        )
        check(
            m.mem_read(OBJ + 0xC4, len(self.source)) == self.source
            and m.mem_read(WORK, SIZE) == b.factory,
            "source mutated",
        )
        check(
            not self.seen
            or (set(self.seen) == PAYLOAD and len(self.seen) == len(PAYLOAD)),
            "partial pack",
        )
        check(scalar(m, 0x6B44C8) == 0x020104, "axes")
        return list(b.events)


def comparison():
    ref = Trial()
    trial = Trial()
    pad = Trial(padding=True)
    trace = []

    def event(name, pc, policy, zero_after, expect_pack):
        trial.enabled = policy
        pad.enabled = policy
        expected = ref.execute(pc)
        actual = trial.execute(pc)
        check(
            pad.execute(pc) == actual and banks(pad.b.m) == banks(trial.b.m),
            "independent outputs",
        )
        check(
            pad.b.m.mem_read(OBJ, 0x30000) == ref.b.m.mem_read(OBJ, 0x30000),
            "padding state",
        )
        if expect_pack:
            check(
                pad.work[0x2C982C] == N
                and pad.work[0x2C9958] == N * (3 if policy else 1),
                "fill count",
            )
            check(
                pad.work[0x2C9860] + pad.work[0x2C9880] == (0 if policy else 4 * N),
                "current reads",
            )
        else:
            check(not pad.work, "unexpected packing activity")
        changed = diff(expected, actual)
        want = PAYLOAD if expect_pack and policy else set()
        check(
            set(changed) == want and len(changed) == len(want), "scope of output policy"
        )
        check(
            bool(trial.seen) == expect_pack and trial.seen == ref.seen,
            "store execution",
        )
        check(trial.b.stats() == ref.b.stats() == trial.stats, "statistics")
        check(
            trial.b.m.mem_read(OBJ, 0x30000) == ref.b.m.mem_read(OBJ, 0x30000),
            "object divergence",
        )
        a, c = banks(trial.b.m)
        check(
            a == trial.original[0] and banks(ref.b.m) == trial.original,
            "factory controls",
        )
        check(
            c == (bytes(len(c)) if zero_after else trial.original[1]), "current table"
        )
        trace.append(
            {
                "event": name,
                "policy": policy,
                "writes": len(actual),
                "normal_payload_stores": len(trial.seen),
                "alternative_payload_stores": len(pad.seen),
                "alternative_zero_fills": pad.work[0x2C9958],
                "different_writes": len(changed),
                "current_nonzero": count(c),
                "pending": hex(trial.b.pending()),
                "active": trial.b.active(),
            }
        )

    def wake(stage, policy, previous):
        event(stage + "_power_prefixes", "transition", policy, previous, False)
        event(stage + "_static", STATIC, policy, policy, True)
        event(stage + "_on", ON, policy, policy, False)
        event(stage + "_update", FRAME, policy, policy, False)

    event("enable_at_frame", FRAME, True, False, False)
    event("static_without_request", STATIC, True, False, False)
    event("full_program", FULL, True, True, True)
    wake("missing_static_policy", False, True)
    event("full_again", FULL, True, True, True)
    wake("persistent", True, True)
    event("missing_full_policy", FULL, False, False, True)
    wake("reapply", True, False)
    event("full_while_enabled", FULL, True, True, True)
    event("remove_at_frame", FRAME, False, True, False)
    event("no_request_after_removal", STATIC, False, True, False)
    event("restore", FULL, False, False, True)
    wake("after_restore", False, False)
    independent = {}
    for label, dual, cur in (
        ("dual_only", True, False),
        ("both", True, True),
        ("current_only", False, True),
        ("restore", False, False),
    ):
        pad.enabled = cur
        pad.dual_padding = dual
        expected = ref.execute(FULL)
        actual = pad.execute(FULL)
        changes = diff(expected, actual)
        first, second = banks(pad.b.m)
        check(first == (bytes(len(first)) if dual else pad.original[0]), "dual option")
        check(
            second == (bytes(len(second)) if cur else pad.original[1]), "current option"
        )
        check(
            pad.b.stats() == ref.b.stats()
            and pad.b.m.mem_read(OBJ, 0x30000) == ref.b.m.mem_read(OBJ, 0x30000),
            "optional group state",
        )
        want = {
            p
            for p, v in expected
            if v
            and ((cur and p in PAYLOAD) or (dual and 0x6C0B40 <= p < 0x6C0B40 + 40 * N))
        }
        check(
            len(changes) == len(want) and set(changes) == want, "optional group scope"
        )
        independent[label] = {
            "changes": len(changes),
            "dual_nonzero": count(first),
            "current_nonzero": count(second),
            "dual_padding": pad.work[0x2C97E8],
            "current_padding": pad.work[0x2C9958],
        }
    return {
        "independent_padding": independent,
        "source_records_per_object": 1,
        "source_unchanged": True,
        "simulated_only": True,
        "control": hex(scalar(trial.b.m, CTRL)),
        "limit": scalar(trial.b.m, LIMIT),
        "unchanged_statistics": len(trial.stats),
        "axis_pair_nonzero": count(trial.original[0]),
        "events": trace,
    }


if __name__ == "__main__":
    print(json.dumps(comparison(), indent=2))
