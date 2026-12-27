"""Passive mock of the optional 26B123 packer observer in emulated RAM.

Compare the actual arguments, earlier stores and the simulated destination.
Nothing registers a real observer or contacts a display. No data is exported.
"""
import argparse
from collections import Counter
from hashlib import sha256, sha384
from pathlib import Path
from struct import unpack_from

import unicorn as uc

from bcal_isolation import BANK, META, N, OUTPUT, STREAM, X, put
from j604_adcl_audit import read_blob
from j604_linux_lus_check import REFERENCE, VENDOR, apple, check
from j604_linux_output_only import DATA, PAD, Trial
from j604_linux_statistics import SHARED
from j604_lus_replay import PC, fixture
from pza_timing_override import code

LISTENER = META+0x6000


class Passive(Trial):
    def __init__(self, d, vendor, mini):
        super().__init__(d, vendor, mini)
        self.sites = [pc for pc, (op, _) in code(d, 0x2C4910, 0x2C5550).items() if op == "blraa"]
        check(len(self.sites) == 24, "observer call sites")
        self.m.hook_add(uc.UC_HOOK_MEM_WRITE, self.record, begin=OUTPUT, end=SHARED+0x11FFF)
        for pc in self.sites:
            self.r.at(pc, self.notify)
        self.r.at(0x2C5528, self.finish)
        self.active = False

    def record(self, cpu, kind, addr, size, value, _):
        if self.active:
            check(size == 4, "word width")
            self.stores.append((addr-OUTPUT, value & 0xFFFFFFFF))

    def notify(self, m, pc, *_):
        # Emulate only the external service boundary. The dummy service has
        # no side effects on the output, stream settings or display state.
        check(self.active and m.reg_read(X) == LISTENER, "missing mock object")
        offset, word = [m.reg_read(X+i) & 0xFFFFFFFF for i in (1, 2)]
        check(len(self.stores) == len(self.calls)+1 and self.stores[-1] == (offset, word),
              "event did not match previous store")
        pos = offset+OUTPUT-BANK
        if pos in DATA or pos in PAD:
            check(pc == (0x2C5448 if pos in DATA else 0x2C54F0), "offset/padding call")
            stored, = unpack_from("<I", self.port.buffer, pos)
            check(stored == (0 if self.port.zero else word), "word not committed to model")
            self.disagreed |= stored != word
        self.calls.append(pc)
        m.reg_write(X, self.reply)
        m.reg_write(PC, pc+4)

    def finish(self, m, *_):
        self.active = False
        put(m, STREAM+0x18, "Q", 0)

    def compare(self, zero, reply, initial):
        self.calls, self.stores = [], []
        self.disagreed = False
        self.reply = reply
        put(self.m, LISTENER, "Q", LISTENER+0x100)
        put(self.m, STREAM+0x18, "Q", LISTENER)
        self.active = True
        result = self.cycle(zero, initial=initial)
        counts = Counter(self.calls)
        check(not self.active and len(self.calls) == len(self.stores) == 26374 and
              set(counts) == set(self.sites), "coverage")
        check([counts[k] for k in self.sites[-4:]] == [N, 9*N, 2*N, N] and
              self.disagreed == zero, "zone observations")
        return result, self.stores, self.calls


def audit(raw, vendor, saved=None):
    check(sha256(raw).hexdigest() == REFERENCE and sha384(vendor).hexdigest() == VENDOR,
          "expected public 26B123")
    inputs = [fixture()[0]]
    if saved:
        inputs.append(read_blob(saved/"A-original.adcl"))
    for mini in inputs:
        d = raw[4096:]
        baseline = Trial(d, vendor, mini)
        low, high = Passive(d, vendor, mini), Passive(d, vendor, mini)
        for i, zero in enumerate((False, True, False)):
            ref = baseline.cycle(zero, initial=i == 0)
            a = low.compare(zero, 0, i == 0)
            b = high.compare(zero, 0xFFFFFFFF, i == 0)
            check(a == b and a[0] == ref, "passive reply changed the result")
        print("3 triples, 24 sites and 26374 matched stores per observed pack. "
              "Observer arguments retain source words even in the filtered model.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--apple", action="store_true")
    src.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN_IM4P"))
    p.add_argument("--pair", type=Path, help="read only A-original.adcl")
    args = p.parse_args()
    public = apple() if args.apple else tuple(p.read_bytes() for p in args.files)
    audit(*public, args.pair)
