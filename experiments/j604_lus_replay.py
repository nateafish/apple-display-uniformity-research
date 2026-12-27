"""Private-RAM J604 26B123 replay. No display, IPC, firmware boot or file output."""
import argparse
from collections import Counter
from hashlib import sha256, sha384
from pathlib import Path
import struct

import unicorn as uc
from unicorn import arm64_const as arm

from bcal_isolation import X, get, put, run, OBJ, META, DATA, STACK, SIZE, N, WORK
from j604_linux_lus_check import REFERENCE, VENDOR, apple, static_checks, groups, check, verify
from j604_linux_prc_check import synthetic_pair
from j604_linux_lus_log import DUPLICATE, RECONVERTED
from j604_adcl_audit import compare, read_blob

END = 0x1000
PC = arm.UC_ARM64_REG_PC


class Sandbox:
    def __init__(self, d):
        m = self.m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        m.ctl_set_cpu_model(arm.UC_CPU_ARM64_MAX)
        m.mem_map(0, len(d), uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.mem_write(0, d)
        m.mem_map(OBJ, 0x400000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        self.heap = OBJ + 0x100000
        self.live = {}
        self.logs = Counter()
        self.failures = []
        for pc in (0x2AD74, 0x2B064, 0x30858):
            self.at(pc, self.external)

    def at(self, pc, callback):
        self.m.hook_add(uc.UC_HOOK_CODE, callback, begin=pc, end=pc)

    def external(self, m, pc, size, _):
        arg = m.reg_read(X)
        if pc == 0x2AD74:
            check(0 < arg <= 0x10000, "allocation size")
            self.live[self.heap] = arg
            m.reg_write(X, self.heap)
            self.heap += (arg + 15) & ~15
            check(self.heap < OBJ + 0x400000, "scratch space")
        elif pc == 0x2B064:
            if arg:
                check(arg in self.live, "free")
                m.mem_write(arg, bytes(self.live.pop(arg)))
        else:
            fmt = m.reg_read(X+3)
            self.logs[fmt] += 1
            if fmt in (0x823EE3, 0x839E4C):
                skip = 8 if fmt == 0x839E4C else 0
                self.failures.append(get(m, m.reg_read(arm.UC_ARM64_REG_SP)+skip, "3Q"))
        m.reg_write(PC, m.reg_read(arm.UC_ARM64_REG_LR))

    def call(self, entry, *args):
        run(self.m, entry, END, sp=STACK, lr=END,
            **{f"x{i}": value for i, value in enumerate(args)})
        return self.m.reg_read(X)


class Parser(Sandbox):
    def __init__(self, d, *, alss=False, acss=False):
        super().__init__(d)
        self.features = {0x83E126: int(alss), 0x83E134: int(acss)}
        put(self.m, META, "Q", END)
        self.requests = []
        self.receiver = Receiver(d)
        for pc in (0x1C43A0, 0x1C462C, 0x1C517C):
            self.at(pc, self.feature)
        for pc in (0x1B6584, 0x1B60A8, 0x1B61D0, 0x1B6CD0, 0x1BA360):
            self.at(pc, self.dispatch)

    def feature(self, m, pc, size, _):
        m.reg_write(X, self.features[m.reg_read(X)])
        m.reg_write(PC, pc+4)

    def dispatch(self, m, pc, size, _):
        block, payload, length, addr, count = (m.reg_read(X+i) for i in range(5))
        check((length, count) == {47: (288, 0), 55: (76, 1), 54: (68, 4),
                                  48: (372, 0), 70: (124, 0)}[block],
              "request shape")
        params = get(m, addr, f"{count}I") if count else ()
        samples = b""
        if block == 47:
            capacity, pointer, zones = get(m, payload+0x10C, "IQI")
            check(capacity == self.live[pointer] == 32768 and zones == N, "attachment")
            samples = bytes(m.mem_read(pointer, SIZE))
        self.requests.append((block, params, bytes(m.mem_read(payload, length)), samples))
        m.reg_write(X, int(self.receiver.accept(*self.requests[-1])))
        m.reg_write(PC, pc+4)

    def load_rows(self, vendor):
        pos = 23+12
        while pos < len(vendor):
            tag, _, words = struct.unpack_from("<4sII", vendor, pos)
            if tag == b"PSLB":
                self.m.mem_write(DATA, vendor[pos:pos+4*words])
                check(self.call(0x1B56D0, META, DATA+12, 4*words-12, DATA) == 1, "BLSP")
            pos += 4*words
        check(len(self.live) == 260, "row list")

    def vendor_pass(self):
        check(self.call(0x1B5E68, META) and get(self.m, META+0x28, "H")[0] & 4, "indices")
        check(self.call(0x1B601C, META) == 1, "config")
        self.call(0x1B6124, META)

    def entire_vendor(self, vendor):
        # Start after the outer object supplied its bytes and length. Stop
        # before the service callbacks. The input has no nested VEND cases.
        self.m.mem_write(DATA, vendor[23:])
        put(self.m, STACK-1024+0x24, "I", 0)
        run(self.m, 0x2FAE48, 0x2FB1E4, sp=STACK-1024, x20=META, x22=DATA, x0=len(vendor)-23)
        check(len(self.live) == 260, "vendor list not retained at end of dispatch")

    def parse(self, mini):
        self.m.mem_write(DATA, mini)
        result = self.call(0x1C33DC, META, DATA, len(mini))
        check(not self.live and get(self.m, META+0x1768, "3Q") == (0, 0, 0), "cleanup")
        return result


class Receiver(Sandbox):
    def __init__(self, d):
        super().__init__(d)
        self.reject = Counter()
        put(self.m, OBJ+0x2485C, "II", 36, 56)
        put(self.m, OBJ+0x2486C, "I", 2800)
        # Empty display observer. Stop at the call boundary for notifications.
        put(self.m, OBJ+8, "Q", META)
        put(self.m, META, "Q", META+0x1000)
        for pc in (0x2D2F54, 0x2D2F80):
            self.at(pc, lambda m, pc, *_: m.reg_write(PC, pc+4))
        for pc in (0x2C6074, 0x2C6080):
            self.at(pc, self.compare_key)

        self.at(0x2CDED0, self.blts_feature)

    def blts_feature(self, m, pc, size, _):
        # Model a display supporting the BLTS input for this positive control.
        m.reg_write(X, 1)
        m.reg_write(PC, pc+4)

    def compare_key(self, m, pc, size, _):
        i = 1 if pc == 0x2C6074 else 2
        if m.reg_read(X+i) >= m.reg_read(X+8):
            self.reject[i] += 1

    def accept(self, block, params, payload, samples):
        m = self.m
        m.mem_write(DATA, payload)
        extra = DATA+0x1000
        if block == 47:
            # Model successful attachment mapping in the receiver's own RAM.
            m.mem_write(extra, samples+bytes(32768-SIZE))
            status = self.call(0x2D37BC, OBJ, DATA, 0, 0, extra, 32768)
            check(status == 0 and get(m, OBJ+0x1D0, "B") == (1,)
                  and m.mem_read(WORK, SIZE) == samples, "BCAL receive")
            return True
        if block in (48, 70):
            status = self.call({48: 0x2D11E8, 70: 0x2CDE88}[block], OBJ, DATA, 0, 0, 0, 0)
            check(status == 0, "BLAH or BLTS receiver")
            return True
        # Model the dispatcher's expansion of parameter words into slots.
        put(m, extra, f"{len(params)}Q", *params)
        status = self.call({55: 0x2D23D0, 54: 0x2D2D3C}[block], OBJ, DATA, extra, len(params))
        check(status == 0 or (block == 54 and status == 0x80000001), "unexpected status")
        return status == 0

    def filled(self, expected):
        for g in (0, 2):
            shape = get(self.m, OBJ+0x348+72*g+0x3E, "4HB")
            ptr, n = get(self.m, OBJ+0x420+32*g+16, "QQ")
            check(shape == (10, 9, 2, 4, int(expected)) and n == 130 and self.live[ptr] == n*68,
                  "group status")
            check(all(get(self.m, ptr+68*i+64, "B") == (int(expected),) for i in range(n)),
                  "row flags")


def fixture():
    # Increasing synthetic knots for the three receiver checks; no panel values.
    fields = struct.pack("<H3s3s2H29H", 20646, b"\1", b"\1", 20646, 1, *range(1, 30))
    return tuple(m[:24]+fields+m[24+len(fields):] for m in synthetic_pair())


def study(d, vendor, pair):
    diff = compare(*pair)
    check(diff["left"]["kind"] == diff["right"]["kind"] == "BCAL-only"
          and diff["identical_prefix_and_pad"] and diff["identical_s1_s2"]
          and not diff["left"]["all_offsets_zero"] and diff["right"]["all_offsets_zero"],
          "expected mini A/B with only S3-S6 zeroed")
    lus = [55]*2 + [54]*260
    batches = []
    for label, mini in zip("AB", pair):
        p = Parser(d)
        p.parse(mini)
        check([r[0] for r in p.requests] == [47] and not p.receiver.live, "empty parser")
        p = Parser(d)
        p.load_rows(vendor)
        p.vendor_pass()
        check([r[0] for r in p.requests] == lus and not p.receiver.reject
              and p.logs[0x823F0F] == 1, "initial LUS")
        p.receiver.filled(True)
        first = list(p.requests)
        # Repeat the already valid rows WITHOUT the two configuration calls.
        # This produces the same error count, with valid keys and full groups.
        duplicates = [p.receiver.accept(*req) for req in first[2:]]
        check(duplicates == [False]*260 and not p.receiver.reject
              and p.receiver.failures == [r[1][:3] for r in first[2:]]
              and Counter(p.receiver.failures) == DUPLICATE, "duplicate control")
        p.receiver.filled(True)
        p = Parser(d)
        p.entire_vendor(vendor)
        check([r[0] for r in p.requests] == [48, 70]+lus and p.requests[2:] == first,
              "full vendor input changed first-pass LUS")
        p.receiver.filled(True)
        p.requests.clear()
        p.logs.clear()
        check(p.parse(mini) == 1, "normal aggregate status")
        check([r[0] for r in p.requests] == [47]+lus and p.requests[0][3] == mini[255:-1],
              "unexpected deferred calls")
        check(p.logs == {0x82192F: 1, 0x823EB9: 2, 0x823EE3: 260, 0x8218C0: 1}
              and p.receiver.logs == {0x839E4C: 260}, "diagnostics")
        check(p.receiver.reject == {1: 80, 2: 180}
              and all(r[1][1] == 10 for r in p.requests[3:]), "invalid keys")
        check(first[:2] == p.requests[1:3] and
              all(x[2] == y[2] and x[1][:3] != y[1][:3] and x[1][3] == y[1][3]
                  for x, y in zip(first[2:], p.requests[3:])), "changed row payload or group")
        check(p.failures == p.receiver.failures == [r[1][:3] for r in p.requests[3:]]
              and Counter(p.failures) == RECONVERTED, "log arguments")
        p.receiver.filled(False)
        batches.append(p.requests[1:])
        p.requests.clear()
        p.parse(mini)
        check([r[0] for r in p.requests] == [47], "post-cleanup requests")
        p.receiver.filled(False)
        # Control: the very same 55 and 54 inputs captured BEFORE reindexing.
        check(all(p.receiver.accept(*req) for req in first), "first-pass control")
        p.receiver.filled(True)
        print(f"{label}: empty 47 only; full vendor 48/70 + 260/260; retained 47 OK, 55 OK x2, "
              "54 failed x260 (80+180); after cleanup 47 only, still 0/260")
    check(batches[0] == batches[1], "LUS depended on BCAL values")
    print("PASS: aggregate status 1 despite failures; row-only duplicates preserved full groups")
    print("PASS: same LUS batches for A/B; original first-pass LUS control filled 260/260")


def audit(raw, vendor, saved=None):
    check(sha256(raw).hexdigest() == REFERENCE and sha384(vendor).hexdigest() == VENDOR,
          "expected public J604 26B123 assets")
    d = raw[4096:]
    static_checks(d)
    groups(vendor)
    verify(d, {
        0x1B61F4: "stp x9, x8, [sp, #8]", 0x1B61F8: "str x10, [sp]",
        0x2D2E0C: "stp x22, x23, [sp, #0x10]", 0x2D2E10: "stp x8, x21, [sp]",
        0x2FAE48: "ldr w26, [sp, #0x24]", 0x2FB004: "bl #0x1b56d0",
        0x2CB910: "mov w8, #0x30", 0x2CB980: "adrp x16, #0x2d1000",
        0x2CB984: "add x16, x16, #0x1e8", 0x2CBDE0: "mov w8, #0x46",
        0x2CBE50: "adrp x16, #0x2cd000", 0x2CBE54: "add x16, x16, #0xe88",
        0x2FB1C0: "bl #0x1b5e68", 0x2FB1D4: "bl #0x1b601c", 0x2FB1E0: "bl #0x1b6124",
        0x1C35D8: "bl #0x1b56d0", 0x1C521C: "bl #0x1c5b98", 0x1B6584: "blraaz x8",
        0x2C6074: "cmp w1, w8", 0x2C6078: "b.hs #0x2c60a4",
        0x2C6080: "cmp w2, w8", 0x2C6084: "b.hs #0x2c60a4",
    })
    print("Synthetic controls")
    study(d, vendor, fixture())
    if saved:
        print("Local A/B (aggregate only)")
        study(d, vendor, tuple(read_blob(saved / name)
                               for name in ("A-original.adcl", "B-s3-s6-zero.adcl")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true", help="read public Apple ranges into memory")
    source.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN_IM4P"))
    parser.add_argument("--pair", type=Path, help="existing private mini A/B directory, read only")
    args = parser.parse_args()
    public = apple() if args.apple else tuple(p.read_bytes() for p in args.files)
    audit(*public, args.pair)
