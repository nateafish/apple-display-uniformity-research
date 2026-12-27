"""J604 26B123 output-only comparison. Private simulated RAM only.

The DCP instructions and the calibration source remain unchanged. The Python
array stands in for a hypothetical destination, never an actual device. No
display, kernel or firmware operations. No sample values written to disk.
"""
import argparse
from hashlib import sha256, sha384
from pathlib import Path
from struct import pack_into, unpack_from

import numpy as np
import unicorn as uc

from bcal_isolation import (
    BANK, GROUPS, LENGTH, META, N, OBJ, OUTPUT, SIZE, STACK, STREAM, WORK,
    expected, get, put, run,
)
from j604_adcl_audit import compare, read_blob
from j604_linux_lus_check import REFERENCE, VENDOR, apple, check, verify
from j604_linux_statistics import SHARED, capacity, isolated, pending, statistics
from j604_lus_isolation import control, readback, receiver_state
from j604_lus_replay import PC, Parser, fixture

OFFSET = 0x4800
MASK = 0x1FFF1FFF
DATA = {OFFSET + 12*i + col for i in range(N) for col in (0, 4)}
PAD = {OFFSET + 12*i + 8 for i in range(N)}


class Destination:
    """Fictional output port backed solely by a private bytearray."""

    def __init__(self, m, *, bank=BANK):
        self.buffer = bytearray([0xA5])*LENGTH
        self.trace = []
        self.reads = []
        self.zero = False
        m.mmio_map(bank, LENGTH, self.read, None, self.write, None)

    def read(self, cpu, offset, size, _):
        self.reads.append((offset, size))
        return int.from_bytes(self.buffer[offset:offset+size], "little")

    def write(self, cpu, offset, size, value, _):
        check(size == 4 and offset % 4 == 0, "unexpected stream access")
        self.trace.append((offset, value))
        if offset in DATA:
            check(cpu.reg_read(PC) == 0x2C5420 and not value & ~MASK, "data layout")
            if self.zero:
                value &= ~MASK
        if offset in PAD:
            check(cpu.reg_read(PC) == 0x2C54C8 and value == 0, "padding layout")
        pack_into("<I", self.buffer, offset, value)


class Trial:
    def __init__(self, d, vendor, mini, *, query=capacity):
        self.vendor = vendor
        self.p = Parser(d)
        self.p.entire_vendor(vendor)
        self.r = self.p.receiver
        self.m = m = self.r.m
        put(m, OBJ+0x68, "Q", META)
        put(m, META+0x28, "I", SHARED-OUTPUT)
        put(m, STREAM, "Q", OUTPUT)
        m.mem_map(SHARED, 0x12000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        self.port = Destination(m)
        if query is not None:
            self.r.at(0x1A2A18, query)
        req = isolated(d, mini)
        check(tuple(req[2][off] for off in (0xE2, 0xF0, 0xFC)) == (4, 1, 2), "axes")
        check(self.r.accept(*req) and pending(m), "initial accepted BCAL")
        self.samples = req[3]
        self.source = bytes(m.mem_read(OBJ+0xC4, 0x1D1-0xC4))
        self.stat_reads = []
        self.source_writes = []
        m.hook_add(uc.UC_HOOK_MEM_WRITE, self.source_store, begin=WORK, end=WORK+SIZE-1)
        m.hook_add(uc.UC_HOOK_MEM_READ, self.source_read, begin=WORK, end=WORK+SIZE-1)

    def source_store(self, _m, _kind, addr, size, *_):
        self.source_writes.append((addr-WORK, size))

    def source_read(self, _m, _kind, addr, size, *_):
        self.stat_reads.append((addr-WORK, size))

    def validate(self):
        m = self.m
        check(not self.source_writes and m.mem_read(WORK, SIZE) == self.samples
              and m.mem_read(OBJ+0xC4, len(self.source)) == self.source, "BCAL source changed")
        readback(self.r, self.vendor, self.p.requests, full=True)
        control(m, True)

    def cycle(self, zero, *, initial=False):
        m, port = self.m, self.port
        port.trace.clear()
        port.reads.clear()
        port.zero = zero
        self.stat_reads.clear()
        if initial:
            check(pending(m), "missing reload")
            run(m, 0x2CAFD8, 0x2CAFF4, x8=get(m, OBJ+0x20, "I")[0],
                x19=OBJ, x20=STREAM, sp=STACK)
        else:
            # Just the call to the same packer inside full configuration.
            run(m, 0x2C3D5C, 0x2C3D68, x20=OBJ, x19=STREAM, sp=STACK)
        check(not pending(m), "pending pass")
        check(sorted(self.stat_reads) == [(i, 2) for i in range(0, SIZE, 2)], "sample coverage")
        self.stat_reads.clear()
        words = statistics(m)
        check(self.stat_reads and any(i % 12 >= 4 for i, _ in self.stat_reads),
              "statistics did not read original offsets")
        check(not port.reads and len(port.trace) == len(dict(port.trace)) == 26370,
              "bank store coverage or output feedback")
        check(DATA | PAD <= dict(port.trace).keys(), "missing zone")
        check(unpack_from("<I", port.buffer, 0x2C4) == (20646,), "full scale")
        grid = np.frombuffer(self.samples, "<i2").reshape(N, 6).copy()
        if zero:
            grid[:, 2:] = 0
        for off, stride, i, j, width in GROUPS:
            ref = expected(grid[:, i:j], width, stride)
            check(port.buffer[off:off+ref.nbytes] == ref.tobytes(), "destination contents")
        self.validate()
        return (bytes(port.buffer), words, tuple(port.trace), tuple(self.stat_reads),
                receiver_state(self.r), bytes(m.mem_read(SHARED, 0x12000)))


def study(d, vendor, pair):
    diff = compare(*pair)
    check(diff["left"]["kind"] == diff["right"]["kind"] == "BCAL-only"
          and diff["identical_prefix_and_pad"] and diff["identical_s1_s2"]
          and not diff["left"]["all_offsets_zero"] and diff["right"]["all_offsets_zero"],
          "expected original and S3-S6 zero pair")
    a = Trial(d, vendor, pair[0])
    base = a.cycle(False, initial=True)
    filtered = a.cycle(True)
    check(a.cycle(True) == filtered and a.cycle(False) == base, "repeated pack or restore")
    check(base[1:] == filtered[1:], "statistics, source reads, stores or object changed")
    check(base[0][:OFFSET] == filtered[0][:OFFSET]
          and base[0][OFFSET+SIZE:] == filtered[0][OFFSET+SIZE:]
          and any(base[0][OFFSET:OFFSET+SIZE]) and not any(filtered[0][OFFSET:OFFSET+SIZE]),
          "only the offset bank may differ")
    first = Trial(d, vendor, pair[0])
    check(first.cycle(True, initial=True) == filtered, "pending vs full")
    early = Trial(d, vendor, pair[1]).cycle(False, initial=True)
    check(early[0] == filtered[0] and [i for i, (x, y) in enumerate(zip(early[1], base[1]))
          if x != y] == [0, 1], "input-zero control")
    print("PASS original source unchanged, 8064 output fields zero, 35/35 stats, 260/260 LUS.")
    print("Both packer calls and restoration passed. Input-zero control matched bank, 33/35 stats.")


def audit(raw, vendor, saved=None):
    check(sha256(raw).hexdigest() == REFERENCE and sha384(vendor).hexdigest() == VENDOR,
          "expected public 26B123 assets")
    d = raw[4096:]
    verify(d, {0x2C3D64: "bl #0x2c4910", 0x2CAFE4: "bl #0x2c4910",
               0x2C5420: "str w22, [x11, w9, uxtw]", 0x2C54C8: "str w22, [x10, w8, uxtw]"})
    print("Synthetic pair")
    study(d, vendor, fixture())
    if saved:
        print("Local pair, aggregate only")
        study(d, vendor, tuple(read_blob(saved / name)
                               for name in ("A-original.adcl", "B-s3-s6-zero.adcl")))
    print("Simulated destination only. No Linux access to this port or optical result established.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--apple", action="store_true", help="public Apple ranges into RAM")
    src.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN_IM4P"))
    parser.add_argument("--pair", type=Path, help="existing local A/B directory, read only")
    args = parser.parse_args()
    public = apple() if args.apple else tuple(p.read_bytes() for p in args.files)
    audit(*public, args.pair)
