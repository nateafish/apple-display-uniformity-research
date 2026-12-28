"""M4 BLM resume checks near the LUS strobes. Status comes from synthetic RAM.

No actual bus, register reads or waits. A high-window status is deliberately
independent of the low-window value. The delay call only counts retries.
"""
import argparse
from collections import Counter
from itertools import product
from pathlib import Path

from j604_lec_ah_windows import EARLY, LATE, blms, image
from j604_lec_embedded_maps import TH
from j604_lec_packet_lanes import CODE, CTRL, GAP, READ, WRITE, Lane, get, reg, uc
from j604_lec_stream_flow import BIAS

FIRST, SECOND, REQUEST = 0x406b5544, 0x406b553c, 0x406b554c
OTHERS = (SECOND-4, SECOND+4, FIRST+4, 0x406b5648)
# A pair is (FIRST, SECOND). Sequence changes at the next read of FIRST.
PLANS = (
    ((0, 0), (0, 0)),
    ((1, 1), (0, 0), (0, 0)),
    ((0, 1), (0, 0), (0, 0)),
    ((0, 0), (1, 0), (0, 1), (0, 0)),
    ((1, 0), (0, 1), (1, 1), (0, 0), (1, 0), (0, 0)),
)


def oracle(plan):
    events = []
    rounds = delay = 0
    delay_in_round = False
    for x, y in plan:
        if not delay_in_round:
            events.append((WRITE, REQUEST, 4, 0x10100))
        events.append((READ, FIRST, 4, None))
        if not x:
            events.append((READ, SECOND, 4, None))
        delay_in_round = bool(x or y)
        delay += delay_in_round
        rounds += int(not delay_in_round)
    assert rounds == 2 and not delay_in_round
    return events, delay


class Poll(Lane):
    def __init__(self, raw, b, observer=None):
        # Start with a new engine. Lane normally installs a read hook over
        # the entire window, which can perturb the conditional second read.
        lane = Lane(raw, b)
        self.cache, self.base = lane.cache, lane.base
        self.cpu = m = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
        for lo, hi, prot in lane.cpu.mem_regions():
            m.mem_map(lo, hi+1-lo, prot)
            m.mem_write(lo, bytes(lane.cpu.mem_read(lo, hi+1-lo)))
        self.events = []
        code = list(TH.disasm_lite(b[0x3d4:], 0x3d4))
        i, = [i for i, (_, _, op, a) in enumerate(code)
              if op == "movw" and a == "r5, #0x553c"]
        assert code[i-2][2] == "bl" and code[i-1][2] == "cbz"
        self.begin = code[i-2][0]
        self.end = int(code[i-1][3].split("#")[1], 0)
        delay = self.end-16
        assert any(p == delay and op == "bl" for p, _, op, a in code[i:i+22])
        self.high = []
        ops = {self.end-p: (op, a) for p, _, op, a in code[i:i+24]}
        assert ops[36] == ("str", "r6, [r5, #0x10]")
        assert ops[32] == ("ldr", "r0, [r5, #8]")
        assert ops[26] == ("ldreq", "r0, [r5]")
        assert ops[2] == ("bne", f"#{self.end-36:#x}")
        m.mem_map((FIRST+BIAS) & ~4095, 4096, 3)
        m.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, self.upper,
                   begin=SECOND+BIAS-4, end=0x416b5fff)
        m.hook_add(uc.UC_HOOK_MEM_WRITE, self.record, begin=SECOND-4, end=0x406b5fff)
        m.hook_add(uc.UC_HOOK_CODE, self.sample, begin=CODE+GAP+self.end-32,
                   end=CODE+GAP+delay)
        if observer:
            m.hook_add(uc.UC_HOOK_MEM_READ, lambda *_: None, begin=observer, end=observer)

    def upper(self, m, k, address, *_):
        self.high.append(address)

    def sample(self, m, pc, *_):
        pos = CODE+GAP+self.end-pc
        if pos in (32, 26):
            assert m.reg_read(reg.UC_ARM_REG_R5) == SECOND
            if pos == 32:
                self.i += 1
                a, b = self.plan[self.i]
                self.put(FIRST, self.background | a)
                self.put(SECOND, self.background | b)
            self.events.append((READ, FIRST if pos == 32 else SECOND, 4, None))
        if pos == 16:
            assert m.reg_read(reg.UC_ARM_REG_R0) == 1
            self.retries += 1
            m.reg_write(reg.UC_ARM_REG_PC, pc+5)

    def test(self, bits, saved, current, bg, plan, *, probe=False):
        word = 0x11040 | bits << 2
        self.put(CTRL, word | saved << 20)
        self.go(self.cache, self.cache+0x84, r4=self.base+0x6840, r5=CTRL, r6=0)
        assert self.cpu.mem_read(self.base+0x6871, 1)[0] == saved
        self.put(CTRL, (word ^ 0x3c) | current << 20)
        self.background = bg & ~1
        self.plan, self.i, self.retries = plan, -1, 0
        for a in OTHERS:
            self.put(a, bg)
        for a in (*OTHERS, FIRST, SECOND):
            self.put(a+BIAS, bg)
        self.put(REQUEST, 0xdeadbeef)
        self.events.clear()
        self.high.clear()
        self.go(self.begin, self.end)
        last = self.cpu.reg_read(reg.UC_ARM_REG_R0)
        if probe:
            return self.i+1, last
        assert last == 0
        assert get(self.cpu, REQUEST, "I") == ((0x10100 if saved else 0xdeadbeef),)
        expected, retries = oracle(plan) if saved else ([], 0)
        assert self.events == expected, self.events
        assert self.retries == retries and not self.high
        assert self.i+1 == len(plan)*saved
        return self.retries


def audit(modern):
    assert set(modern) == set(EARLY) | set(LATE)
    counts, probes = Counter(), Counter()
    for name, raw in modern.items():
        b, = [item[-1] for item in blms(raw)]
        o = Poll(raw, b)
        for bits, old, now, bg, plan in product(range(16), range(2), range(2),
                                              (0, 0xffffffff), PLANS):
            counts["retries"] += o.test(bits, old, now, bg, plan)
            counts["runs"] += 1
            counts["double" if old else "skip"] += 1
        for address in (FIRST, SECOND):
            check = Poll(raw, b, observer=address)
            result = check.test(0, 1, 0, 0, PLANS[0], probe=True)
            assert result == (2, 0) or (address == SECOND and result == (1, 1 << 31))
            probes[hex(address), result] += 1
        print(name, hex(o.begin), hex(o.end), "complete")
    assert counts == {"runs": 6400, "double": 3200, "skip": 3200, "retries": 5120}
    print("Cached bit 20 controls the two rounds.", dict(counts))
    print("Read observer controls", uc.__version__, dict(probes))


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--files", type=Path)
    mode.add_argument("--apple", action="store_true")
    args = parser.parse_args()
    audit({name: image(name, args.files) for name in (*EARLY, *LATE)})
