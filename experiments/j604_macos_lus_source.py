"""J604, 26D5036l. Where can 260 LUS requests originate on the Mac?

Run only instruction fragments under emulation. All source, display, storage
and power boundaries are models. No system loader is launched, no per-screen
record is opened and no calibration data or task identifiers are emitted.
"""
import argparse
from collections import Counter
from hashlib import sha256, sha384
from pathlib import Path
import struct

import unicorn as uc
import unicorn.arm64_const as arm

from factory_bcal import split_adcl
from j604_calibrator_toolbox import B, BUF, FB, SP, TMP, Images
from j604_linux_lus_log import RECONVERTED
from j604_linux_prc_check import fixture
import j604_loader_cycle as cycle
import j604_loader_save as save
import j604_macos_lus_replay as read
from j604_macos_lus_replay import dual

ADCL, VDCL, END = B+0x1ca4, 0x1b6c9aa18, B+0x1c1c
CONFIG, ROW = 0x1b6c9bbbc, 0x1b6c9bcdc
CALLBACKS = {CONFIG: 55, ROW: 54, 0x1b6c9d714: 48, 0x1b6cd3fb4: 70, 0x1b6c9cd78: 47}


def verify(v):
    for addr, name in ((ADCL, '_parser_process_adcl_data'), (VDCL, 'process_vdcl_data'),
                       (0x1b6c9c2f4, 'cleanup'), (B+0xcb9c, '_UserCalibration_SetCalibrationData')):
        v.label(FB, addr, name)
    v.check({
        B+0xcbfc: 'bl #0x1b6cc1bd4', B+0xcc30: 'bl #0x1b6cc1c54',
        B+0xcc38: 'mov w1, #1', B+0xcc3c: 'bl #0x1b6cc1c90',
        B+0xcc80: 'bl #0x1b6cc1ca4', B+0xcc94: 'bl #0x1b6cc1c38',
        0x1b6c9c050: 'bl #0x1b6c9c08c', 0x1b6c9c05c: 'bl #0x1b6c9c180',
        0x1b6c9c064: 'bl #0x1b6c9c2f4',
        **{pc: 'blraaz x9' if pc == CONFIG else 'blraaz x8' for pc in CALLBACKS},
    })


def record(u, n, ptr, size, args, count):
    assert (size, count) == {47: (288, 0), 48: (372, 0), 70: (124, 0),
                             54: (68, 4), 55: (76, 1)}[n]
    body = bytes(u.mem_read(ptr, size))
    key = struct.unpack(f"<{count}I", u.mem_read(args, 4*count)) if count else ()
    data = b''
    if n == 47:
        length, address, zones = struct.unpack_from("<IQI", body, 0x10c)
        assert (length, zones) == (32768, 2016)
        data = bytes(u.mem_read(address, 24192))
    return n, key, body, data


class Framework(save.Save):
    """Pin the two parser entries and observe argument tuples before each callback."""

    def __init__(self, v):
        super().__init__(v, b'\0')
        self.out = []
        for addr in CALLBACKS:
            self.u.hook_add(uc.UC_HOOK_CODE, self.capture, begin=addr, end=addr)
        self.parser = self.call(B+0x1bd4)
        self.call(B+0x1c54, self.parser, 1, B+0x4424)

    def capture(self, u, pc, size, context):
        assert self.x(0) == CALLBACKS[pc] and self.x(5) == 0
        self.out.append(record(u, *(self.x(i) for i in range(5))))
        u.reg_write(arm.UC_ARM64_REG_X0, 1)  # accepted for the source-only experiment
        u.reg_write(arm.UC_ARM64_REG_PC, pc+4)

    def boundary(self, u, pc, size, context):
        if pc != B+0x4424:
            return super().boundary(u, pc, size, context)
        # These parser callbacks have the property as the first argument.
        result = {0x1e647e6e8: 0, 0x1e647e6c8: 1}[self.x(0)]
        u.reg_write(arm.UC_ARM64_REG_X0, result)
        u.reg_write(arm.UC_ARM64_REG_PC, u.reg_read(arm.UC_ARM64_REG_LR))

    def call(self, pc, *args):
        u = self.u
        assert u.reg_read(arm.UC_ARM64_REG_SP) == SP
        for i, x in enumerate(args):
            u.reg_write(arm.UC_ARM64_REG_X0+i, x)
        u.reg_write(arm.UC_ARM64_REG_LR, END)
        u.emu_start(pc, END, count=2_000_000, timeout=4_000_000)
        assert u.reg_read(arm.UC_ARM64_REG_PC) == END
        assert u.reg_read(arm.UC_ARM64_REG_SP) == SP
        return self.x(0)

    def feed(self, entry, raw, full):
        assert entry in (ADCL, VDCL) and 0 < len(raw) <= TMP-BUF
        self.out = []
        self.call(B+0x1c90, self.parser, int(full))
        self.u.mem_write(BUF, raw)
        assert self.call(entry, self.parser, BUF, len(raw), 0) == 1
        return self.out


class Loader(cycle.Replay):
    """The standalone loader has its own parser and an independent memory space."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.out = []

    def stub(self, u, pc, size, context):
        if pc == 0x35e40:
            args = [u.reg_read(arm.UC_ARM64_REG_X0+i) for i in range(1, 6)]
            if args[0] in CALLBACKS.values():
                self.out.append((self.get(0x48050, 4), record(u, *args)))
        super().stub(u, pc, size, context)

def cases(v, primary, vendor, newer):
    assert sha256(primary).hexdigest() == dual.REFERENCE
    assert sha384(vendor).hexdigest() == dual.VENDOR and newer == vendor
    p = dual.Parser(primary[4096:])
    p.entire_vendor(vendor)
    good = list(p.requests)
    assert [b[0] for b in good] == [48, 70, 55, 55]+[54]*260
    raw = newer[23:]
    assert raw[:4] == b'LCDA' and len(raw) == 13960
    mini = dual.balanced()
    p.requests.clear()
    assert p.parse(mini) == 1
    bad = p.requests[1:]
    assert [b[0] for b in p.requests] == [47, 55, 55]+[54]*260
    assert bad[:2] == good[2:4]
    assert all(a[1] != b[1] and a[2:] == b[2:]
               for a, b in zip(good[4:], bad[2:], strict=True))
    assert Counter(b[1][:3] for b in bad[2:]) == RECONVERTED
    assert len({b[1] for b in bad[2:]}) == 22
    for entry in (ADCL, VDCL):
        assert Framework(v).feed(entry, raw, False) == []
        for full in (False, True):
            for test in (mini, dual.subset(mini, 15)):
                q = Framework(v)
                assert q.feed(entry, raw, True) == good
                again = q.feed(ADCL, test, full)
                if full:
                    assert again[0][:2] == (47, ()) and again[0][3] == test[255:24447]
                assert again[int(full):] == (bad if entry == VDCL else [])
                assert not q.feed(ADCL, test, False)  # ADCL cleanup now completed
    print("PASS. Both framework entries reproduce 264 board callbacks in full mode.")
    print("Only the VDCL-first shared object re-sends two configs and 260 re-indexed rows.")
    return good, bad


def loading(v, newer, good):
    raw = newer[23:]
    mini = dual.balanced()
    # Generated PRC fields and a v5-shaped user stream. Neither is a stored user record.
    user_record = cycle.user_layout(split_adcl(fixture(mini)))
    assert len(user_record) == 113284
    assert cycle.system_inputs() == 9
    loader = dict(cycle.slices())['arm64e']
    generic = cycle.assets(143)
    for user, all_blocks in ((False, False), (True, False), (False, True), (True, True)):
        for initial in (mini, raw):
            t = Loader(loader, initial, generic, user_record, user=user, load_all=all_blocks)
            events = t.run()
            blocks = [(s, n) for _, s, n, _ in (x for x in events if x[0] == 'block')]
            assert Counter(n for s, n in blocks if s == 3) == {69: 1, 8: 3, 28: 1, 27: 16}
            assert Counter(n for s, n in blocks if s == 4) == {99: 1, 100: 1, 5: 1, 3: 72}
            assert all(s == 2 for s, _ in t.out)
            if not (user or all_blocks):
                assert t.out == []
            elif initial == mini:
                assert len(t.out) == 1 and t.out[0][1][0] == 47
                assert t.out[0][1][3] == mini[255:24447]
            else:
                assert [item for _, item in t.out] == good
    # Substitute the outer sources in both orders, leaving system files between them.
    for initial, last in ((raw, mini), (mini, raw)):
        t = Loader(loader, initial, generic, last, user=True)
        t.run()
        source, other = (2, 4) if initial == raw else (4, 2)
        assert [row for s, row in t.out if s == source] == good
        only, = [row for s, row in t.out if s == other]
        assert only[0] == 47 and only[3] == mini[255:24447]
    # Save command segment with its normal parser creation and destruction.
    for initial, expected in ((mini, [47]), (raw, [r[0] for r in good]),
                              (user_record, [99, 100, 5]+[3]*72)):
        t = save.Save(v, initial)
        assert t.play() == 0
        assert [e[1] for e in t.events if e[0] == 'block'] == expected
    print("PASS. Loader 10 cases and save 3 cases. Only the supplied board stream sends LUS.")


def arguments(description=__doc__):
    if not __debug__:
        raise ValueError('enable assertions')
    parser = argparse.ArgumentParser(description=description)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--files', type=Path, help="Directory of three pinned public inputs")
    group.add_argument('--apple', action='store_true', help="Read pinned archive members into memory")
    return parser.parse_args().files


if __name__ == '__main__':
    folder = arguments()
    v = Images()
    verify(v)
    primary, vendor, newer = read.inputs(folder)
    good, _ = cases(v, primary, vendor, newer)
    loading(v, newer, good)
