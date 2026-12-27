"""Which fields survive the BLM's eight-word group save and reload?

Pinned software in private RAM. Event inputs have no implied order on a panel.
This tests a RAM snapshot, not persistent storage, a power cycle or a live IRQ.
"""
import argparse
from hashlib import sha256
from itertools import product
from pathlib import Path
from struct import unpack_from

from bcal_isolation import get
from j604_lec_m3_control import (
    CACHE, CODE, CTRL, MAPPER, PORT, RAM, STACK, VERSIONS, apple, check,
    dcp_file, image, uc,
)
from j604_lec_mapper_lts import DEFAULTS, FIELDS, Handoff, one

SAVED = 0x40711000
# Vector numbers, converted to compact text offsets. No external interrupt.
CALLS = {75: 0x5B48, 76: 0x5B72, 103: 0x5ED0, 104: 0x5EEC, 144: 0x5E7C}
BEFORE = (104, 103)
SEQUENCES = (
    ((),                         (0, 2, 0, 1), False),
    ((104,),                     None,          False),
    ((144, 75, 104),             (0, 2, 0, 1), True),
    (BEFORE + (144, 104),        (1, 2, 1, 2), False),
    (BEFORE + (144, 76, 104),    (1, 2, 1, 2), False),
    (BEFORE + (144, 75, 104),    (0, 2, 1, 1), True),
)


class Groups(Handoff):
    def __init__(self, raw):
        super().__init__(raw)
        b = image(raw)
        for vector, pc in CALLS.items():
            assert unpack_from("<I", b, 4*vector)[0] == CODE+pc+0x2D
        self.m.mem_map(SAVED, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        self.accesses = []
        self.m.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, self.saved,
                        begin=SAVED, end=SAVED+4095)
        self.m.ctl_flush_tb()

    def saved(self, cpu, kind, a, n, value, _):
        assert n == 4
        self.accesses.append((kind, a-SAVED))

    def start(self, bits, split, single, resume, sample):
        self.m.mem_write(PORT, bytes(0x4000))
        self.init(bits, (0,)*35, 1, 1, split)
        self.put(RAM+0xC34, (single << 19) | (resume << 18) | (1 << 9) | (1 << 15))
        for o, v in zip(FIELDS, DEFAULTS):
            self.put(RAM+o, v)
        self.put(0x40298040, sample << 12)
        self.accesses.clear()
        self.run(0x26DE, 0x2802, r0=RAM+0x8404, sp=STACK)
        self.run(0x5376, 0x3584, r4=RAM+0x8404, r5=RAM, sp=STACK)
        self.run(0x3584, 0x35C4)
        expected = [(uc.UC_MEM_READ, i) for i in range(0, 32, 4)] if resume else []
        assert self.accesses == expected
        assert get(self.m, MAPPER+0x1CC, "II") == (sample, sample)
        assert get(self.m, CACHE+0xA, "HH") == (0, split)
        assert get(self.m, CACHE+0x1A, "HH") == (split-1, 35)
        assert get(self.m, CTRL, "I") == (0x11000 | bits << 2,)

    def fields(self):
        return get(self.m, MAPPER+0x4C, "HH") + get(self.m, MAPPER+0x7C, "HH")

    def save(self, bits, split, single, case):
        vectors, expected, switch = case
        self.m.mem_write(SAVED, bytes([0xA5])*32)
        self.start(bits, split, single, False, 0x123)
        self.put(0x40298040, 0x456 << 12)
        self.writes.clear()
        for v in vectors:
            self.call(CALLS[v])
        i, mode, j, mode2 = expected or (1, 2, 0, 1+single)
        assert self.fields() == (i, mode, j, mode2)
        assert get(self.m, MAPPER+0x1CC, "II") == (0x123, 0x456 if switch else 0x123)
        assert not self.accesses
        self.run(0x2C58, 0x2CD8, sp=STACK)
        assert self.accesses == [(uc.UC_MEM_WRITE, i) for i in range(0, 32, 4)]
        assert get(self.m, CTRL, "I") == (0x11000 | bits << 2,)
        assert not any(a == 0x10 for a, _ in self.writes)
        values = get(self.m, SAVED, "8I")
        assert values == (2, 1, mode, i, mode2, j, 0x8000, 0x8000)
        return values

    def resume(self, values, bits, split, single):
        self.start(bits, split, single, True, 0x789)
        _, _, mode, i, mode2, j, _, _ = values
        assert self.fields() == (i, mode, j, mode2)
        self.writes.clear()
        self.run(0x1B1A, 0xE3E, r0=MAPPER, r1=1, sp=STACK)
        trace = self.take(bits)
        assert one(trace, 0x70) == (i << 4 | mode)
        assert one(trace, 0x74) == (j << 4 | mode2)
        assert one(trace, 0x200) == (3 if single else 0x1003)
        assert one(trace, 0x204) == (3 + 112*split if single else 3)
        assert get(self.m, CTRL, "I")[0] & 60 == bits << 2
        return trace


def audit(raw):
    key = sha256(raw).hexdigest()
    check(__debug__ and key in VERSIONS, "pinned J604 build and assertions required")
    g = Groups(raw)
    snapshots, submitted = {}, {}
    for single, split, n, bits in product(range(2), (20, 24), range(len(SEQUENCES)), range(16)):
        values = g.save(bits, split, single, SEQUENCES[n])
        assert values == snapshots.setdefault((single, n), values)
        # Same saved words. The register, RAM and geometry are initialized anew.
        for new_split in (20, 24):
            trace = g.resume(values, bits ^ 15, new_split, single)
            assert trace == submitted.setdefault((single, values, new_split), trace)
    for single in (0, 1):
        assert snapshots[single, 0] == snapshots[single, 2]
        assert snapshots[single, 3] == snapshots[single, 4] != snapshots[single, 5]
    print(VERSIONS[key][0], "384 saves, 768 simulated reloads followed by Mapper launches.")
    print("Group fields restored. Row geometry and CTRL nibble follow their new inputs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--staged", action="store_true")
    group.add_argument("--apple", action="store_true")
    group.add_argument("--file", type=Path)
    args = parser.parse_args()
    if args.apple:
        audit(apple()[0])
    else:
        audit(args.file.read_bytes() if args.file else
              dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4"))
