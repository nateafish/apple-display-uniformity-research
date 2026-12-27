"""Check UserCal object existence, command 2 and preset restore on 26D5036l.

Staged J604 images, isolated branch replay and optional local NDJSON files.
No AFT gain or other calibration values, timestamps or identifiers are emitted.
"""
from collections import defaultdict
import hashlib
import json
import sys

import unicorn as uc
import unicorn.arm64_const as arm

from bcal_boot_order_static import (
    DCP_PARTS, DISPLAY, IBOOT_DIGEST, MAIN, calls, cfg, dcp_file, mandatory, slot, verify, word,
)
from bcal_display_roles_static import role_fields
from bcal_lifetimes_static import startup
from bcal_registration_static import code_refs
from j604_loader_launch import FB_UUID, read_log
from j604_loader_signal import D, P, PENDING, SP, USER, Signal, image
from j604_native_loader import installed

GAIN = '[DCP:ipeDCP_H16GSC.cpp:11109] UserCal: calling get_aft_gain'
RT = '85b5bc68-6183-3589-931a-29482df03f63'
TARGETS = 0x87F0C0


def checks(d):
    ib = dcp_file('*/boot/*/usr/standalone/firmware/iBoot.img4', expected_size=3108104, macho=False)
    assert hashlib.sha256(ib).hexdigest() == IBOOT_DIGEST
    role = role_fields(ib)[0]
    startup(d)
    for table, off, pc, tag in [
        (MAIN, 0x11D0, 0x3033CC, 0x71DD), (MAIN, 0x550, 0x315FE0, 0xEDD0),
        (MAIN, 0x1190, 0x303538, 0x9AE0), (MAIN, 0x518, 0x262900, 0x83CD),
        (0x86B490, 0x130, 0x180404, 0xF03F), (0x8787E0, 0, 0x2A3340, 0x6D69),
        (DISPLAY, 0x468, 0x296F2C, 0xC1D2), (MAIN, 0x6D8, 0x261D9C, 0x4760),
        (MAIN, 0x20, 0x334170, 0xD022),
    ]:
        slot(d, table, off, pc, tag)
    direct, tags = calls(d, DCP_PARTS, [0x275AF8, 0x2A3340, 0x33418C],
                         [0x6D69, 0x30F3, 0xD022, 0x71DD])
    assert direct == {0x275AF8: [0x296F38, 0x32FF18], 0x2A3340: [],
                      0x33418C: [0x33417C, 0x334BB0]}
    assert tags == {0x6D69: [0x275D8C, 0x2762D0], 0x30F3: [0x275D80, 0x2762C4, 0x3237E0],
                    0xD022: [0x28EDEC, 0x29AD2C], 0x71DD: [0x3237B4]}
    assert not any(code_refs(d, list(direct)).values())
    verify(d, {
        0x3033E8: 'mov x17, #0x550', 0x3033F4: 'movk x16, #0xedd0, lsl #48',
        0x316004: 'mov x17, #0x1190', 0x316030: 'mov x17, #0x518',
        0x303560: 'mov x17, #0x130', 0x30356C: 'movk x16, #0xf03f, lsl #48',
        0x3237A8: 'mov x17, #0x11d0', 0x3237BC: 'cbz w0, #0x323888',
        0x3237C0: 'mov w0, #0x28', 0x3237C4: 'bl #0x2ae54', 0x3237C8: 'cbz x0, #0x326848',
        0x3237D0: 'adrp x16, #0x878000', 0x3237D4: 'add x16, x16, #0x7d0',
        0x3237D8: 'add x16, x16, #0x10', 0x3237F0: 'str x16, [x0]',
        0x323810: 'str x19, [x24, #8]', 0x323880: 'str x8, [x24, #0x18]',
        0x323884: 'str x24, [x19, #0x1c8]', 0x334A20: 'ldr x0, [x19, #0x1c8]',
        0x334A2C: 'bl #0x2b144', 0x334A34: 'str xzr, [x19, #0x1c8]',
        0x296F34: 'ldr x0, [x8, #0x1c8]', 0x296F38: 'b #0x275af8',
        0x275D88: 'ldr x8, [x16]', 0x275D90: 'blraa x8, x16',
        0x2762CC: 'ldr x8, [x16]', 0x2762D4: 'blraa x8, x16',
        0x2A3340: 'str w1, [x0, #0x18]', 0x32FF10: 'ldr x0, [x19, #0x1c8]',
        0x32FF18: 'bl #0x275af8', 0x32FEE4: 'movk x16, #0x4760, lsl #48',
        0x325E6C: 'adrp x16, #0x32c000', 0x325E70: 'add x16, x16, #0xac8',
        0x325E80: 'add x16, x16, #0xa18', 0x325E8C: 'mov x4, x19',
        0x325E90: 'mov w1, #0x64', 0x325E98: 'bl #0x326f24', 0x325EA4: 'bl #0x1dc618',
        0x32CA34: 'ldr x8, [x0, #0x1c8]', 0x32CAA8: 'str s8, [x20, #0x1c]',
        0x32CAE0: 'ldr x8, [x0, #0x1c8]', 0x32CAE8: 'cbz x8, #0x32cb60',
        0x32CAF0: 'adrp x1, #0x840000', 0x32CAF4: 'adrp x3, #0x846000',
        0x32CAFC: 'add x1, x1, #0x601', 0x32CB00: 'add x3, x3, #0x24d', 0x32CB08: 'mov w2, #0x2b65',
        0x32CB0C: 'bl #0x30938', 0x32CB18: 'ldr s0, [x8, #0x1c]',
    })
    assert d.startswith(b'UPPipeDCP_H16GSC.cpp\0', 0x840601)
    assert d.startswith(b'UserCal: calling get_aft_gain\n\0', 0x84624D)
    assert d.count(b'UserCal: calling get_aft_gain\n\0') == 1
    mandatory(cfg(d, 0x32CAC8, 0x32CB78), 0x32CAC8, 0x32CB0C, 0x32CAE0, 0x32CAE8)
    return role


class Session(Signal):
    def __init__(self, d, role):
        super().__init__(d)
        u = self.cpu
        for page in (0x180000, 0x261000, 0x262000, 0x275000, 0x296000, 0x303000, 0x316000,
                     0x31E000, 0x31F000, 0x323000, 0x32C000, 0x32F000, 0x334000,
                     0x734000, 0x87F000):
            u.mem_map(page, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            u.mem_write(page, d[page:page+4096])
        # Resolve only the display target string pointers used by the local lookup.
        for k in range(12):
            p = TARGETS+8*k
            self.put(p, word(d, p))
        self.put(D+0x6330, P)
        role_object = SP+0x4000
        self.put(role_object+0x98, role, 'I')
        name = SP+0x2000
        u.mem_write(name, b'DispTarget604\0')
        u.reg_write(arm.UC_ARM64_REG_X0, name)
        u.reg_write(arm.UC_ARM64_REG_X19, P)
        u.emu_start(0x31EF94, 0x31F04C, count=2000)
        assert u.reg_read(arm.UC_ARM64_REG_PC) == 0x31F04C
        assert self.get(P+0x370, 'I') == 5
        self.go(0x180404, 0x18040C, x0=role_object)
        assert self.reg(0) == 1
        self.go(0x303574, 0x303584, sp=SP)
        assert self.reg(0) == 1
        self.go(0x316018, 0x31601C)
        self.go(0x262900, 0x26290C, x0=P)
        self.go(0x316044, 0x316048, x19=P)
        assert self.reg(0) == 5
        self.go(0x3033FC, 0x303410, sp=SP)
        assert self.reg(0) == 1
        self.go(0x3237BC, 0x3237C4)
        assert self.reg(0) == 40
        # Assume allocation succeeded. Omit optional diagnostics and display callbacks.
        self.go(0x3237C8, 0x3237F4, x0=USER)
        self.go(0x323810, 0x323814, x19=P)
        self.go(0x323874, 0x323888)
        assert self.obj() == USER and self.state_value() == 1 and self.get(USER+8) == P
        assert self.get(PENDING, 'B') == 0

    def obj(self):
        return self.get(P+0x1C8)

    def state_value(self):
        return self.get(self.obj()+0x18, 'I') if self.obj() else None

    def request(self, value):
        assert value in (1, 2)
        self.go(0x296F2C, 0x296F38, x0=D, x1=value)
        assert self.reg(0) == self.obj()
        if not self.obj():
            self.go(0x275B24, 0x2762DC)
            assert self.reg(0) == 0x8000000B
            return False
        self.go(0x275B24, 0x275D7C if value == 1 else 0x2762C0)
        assert self.reg(0) == USER and self.reg(1) == value+1
        self.go(0x2A3340, 0x2A3344)
        assert self.state_value() == value+1
        return True

    def power_on_check(self):
        before = self.state_value()
        assert not self.get(PENDING, 'B')
        self.go(0x26A2F0, 0x26A3A8, x19=P)
        assert before == self.state_value()

    def gain(self):
        visible = self.obj() != 0
        self.go(0x32CAC8, 0x32CB0C if visible else 0x32CB60, x0=P, sp=SP)
        if visible:
            assert self.reg(2) == 11109 and self.reg(3) == 0x84624D
        return visible

    def restore(self):
        state = self.state_value()
        sent = state in (2, 3)
        self.go(0x261D9C, 0x261DB0 if sent else 0x261E00, x0=P)
        if sent:
            self.go(0x261DF0, 0x261DF4)
        else:
            self.go(0x261E00, 0x261E04)
        self.go(0x32FEEC, 0x32FEF0 if sent else 0x32FF1C)
        if sent:
            self.go(0x32FF10, 0x32FF18, x19=P)
            assert (self.reg(0), self.reg(1)) == (USER, 3)
            self.go(0x275B24, 0x276038)
            assert self.exit_request(state, 2, 0, 0, 0)
        return sent

    def discard(self):
        self.go(0x334A20, 0x334A2C, x19=P)
        assert self.reg(0) == USER
        self.go(0x334A30, 0x334A38)
        assert not self.obj()


def audit():
    d = image()
    role = checks(d)
    result = {}
    for path in ('complete', 'no_request2', 'no_begin', 'reset_before_request2',
                 'reset_after_request2', 'object_removed', 'ordinary'):
        s = Session(d, role)
        if path not in ('no_begin', 'ordinary'):
            assert s.request(1)
        s.power_on_check()
        if path == 'reset_before_request2':
            s.put(USER+0x18, 1, 'I')
        if path == 'object_removed':
            s.discard()
        if path not in ('no_request2', 'ordinary'):
            assert s.request(2) == (path != 'object_removed')
        if path == 'reset_after_request2':
            s.put(USER+0x18, 1, 'I')
        before = s.state_value()
        assert s.gain() == (before is not None)
        primary = s.restore()
        assert primary == (path in ('complete', 'no_request2', 'no_begin', 'reset_before_request2'))
        assert s.state_value() == (None if before is None else 1)
        assert not s.restore() and s.get(PENDING, 'B') == int(primary)
        if primary:
            assert s.cleanup(True, 0)
            assert not s.restore()
        result[path] = dict(before=before, first_d103=primary, second_d103=False)
    return result


def observed(rows):
    image_id = installed()
    groups = defaultdict(set)
    for r in rows:
        b, t = r.get('bootUUID'), r.get('machTimestamp')
        if not b or not isinstance(t, int):
            continue
        msg = r.get('eventMessage', '').strip()
        sender = (r.get('senderImageUUID') or '').lower()
        pc = r.get('senderProgramCounter')
        proc = (r.get('processImagePath') or '').split('/')[-1]
        if proc == 'kernel' and msg == GAIN and sender == RT and pc == 0x35234:
            groups[b].add((t, 'gain'))
        elif (proc == 'WindowServer' and 'IOMobileFramebufferSetPreset' in msg and
              sender == FB_UUID and pc == 0x2A45C):
            groups[b].add((t, 'preset'))
        elif (proc == 'IOMFB_FDR_Loader' and sender == image_id and pc == 0xC6C and
              'success adcl:' in msg.lower()):
            groups[b].add((t, 'adcl'))
    summary = []
    for items in groups.values():
        hits = [t for t, k in items if k == 'gain']
        if not hits:
            continue
        adcl = [t for t, k in items if k == 'adcl']
        summary.append(dict(gain_count=len(hits), adcl_count=len(adcl),
                            before_and_after=len(adcl) == 1 and min(hits) < adcl[0] < max(hits),
                            ordered_markers=[k for _, k in sorted(items)]))
    return sorted(summary, key=lambda x: x['gain_count'])


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    report = dict(offline=True, simulated=audit())
    if sys.argv[1:]:
        report['observed'] = observed(read_log(sys.argv[1:]))
    print(json.dumps(report))
