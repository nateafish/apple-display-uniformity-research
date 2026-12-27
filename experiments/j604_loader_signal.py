"""Check J604 calibration-exit signalling and the ordinary power-on ordering.

Pinned, local images only. Run short DCP fragments on synthetic state. Stop at
message calls. Transport, OS matching and scheduling are not emulated.
"""
from itertools import product
import json
import plistlib

import unicorn as uc

import bcal_hibernate_static as kernel
from bcal_boot_order_static import DISPLAY, MAIN, SECONDARY, BLM, cfg, mandatory, reachable, slot
from bcal_loader_sources_static import PLIST, USER_KEY, launch
from bcal_user_exit_static import transitions, host_cleanup
from j604_bcal_gate import Lab, D, P, image, verify

USER = D + 0x60000
SP = D + 0x70000
PENDING = 0xB33371
LINK = 0xB33384
KEY = 0x83B266


def check_order(d):
    transitions(d)
    slot(d, DISPLAY, 0x818, 0x28F218, 0x2A95)
    slot(d, MAIN, 0x30, 0x332D4C, 0xC1AA)
    slot(d, MAIN, 0xB78, 0x260278, 0xDBF6)
    slot(d, SECONDARY, 0x4B0, 0x25D680, 0x28AF)
    slot(d, BLM, 0x48, 0x2CEFBC, 0x1151)
    slot(d, BLM, 0x40, 0x2CF178, 0x4E2C)
    verify(d, {
        0x2A3340: 'str w1, [x0, #0x18]', 0x260278: 'ldr x8, [x0, #0x90]',
        0x26027C: 'mov w9, #0x5a68', 0x260288: 'csel x0, xzr, x9, eq',
        0x1A2744: 'ldrb w8, [x8, #0x384]', 0x1A274C: 'tbz w8, #0, #0x1a28f4',
        0x1A28D0: 'bl #0x19f014', 0x1A2954: 'bl #0x2a6ac',
        0x26A338: 'cmp w8, #1', 0x26A4C8: 'retab',
        0x2902D4: 'ldr x0, [x19, #0x6330]', 0x2902D8: 'ldr x1, [x19, #0x6380]',
        0x2902EC: 'ldr x8, [x16, #0x30]!', 0x2902F0: 'movk x16, #0xc1aa, lsl #48',
        0x2902F4: 'blraa x8, x16', 0x290318: 'cbz w0, #0x29037c',
        0x290344: 'tbnz w0, #0, #0x29037c', 0x29034C: 'mov w1, #1',
        0x290350: 'bl #0x27f8e8', 0x290B8C: 'mov w1, wzr', 0x290B90: 'bl #0x27f8e8',
        0x332D70: 'mov x19, x0', 0x332D74: 'mov x20, x1',
        0x333174: 'mov w8, #0x3ce8', 0x333184: 'ldr x0, [x26, x25, lsl #3]',
        0x333188: 'cbz x0, #0x3331b0', 0x3331A0: 'ldr x8, [x16, #0x48]!',
        0x3331A8: 'blraa x8, x16', 0x3331B4: 'cmp x25, #0x29',
        0x333240: 'ldr x0, [x26, x27, lsl #3]', 0x333244: 'cbz x0, #0x333270',
        0x333260: 'ldr x8, [x16, #0x40]!', 0x333268: 'blraa x8, x16',
        0x333274: 'cmp x27, #0x29', 0x2CF020: 'strb wzr, [x19, #0xc0]',
        0x2CF1A4: 'cbz w0, #0x2cf3ec', 0x2CF1A8: 'tbnz w21, #0, #0x2cf3ec',
        0x2CF3B8: 'bl #0x2c8214', 0x2CF474: 'bl #0x2c8da0',
    })
    assert d.startswith(USER_KEY+b'\0', KEY)
    assert 0x3CE8 + 8*22 == 0x3D98
    wake = cfg(d, 0x28F218, 0x291AF4)
    mandatory(wake, 0x28F218, 0x290350, 0x2902F4, 0x290318, 0x290344)
    assert reachable(wake, 0x2902F4, 0x29037C, omit=0x290350)
    assert not reachable(wake, 0x2902F4, 0x290B90)
    pipe = cfg(d, 0x332D4C, 0x333640)
    for end in (0x332F54, 0x3331A8, 0x333268):
        mandatory(pipe, 0x332D4C, end, 0x332D78)
    mandatory(pipe, 0x332D4C, 0x333268, 0x333184, 0x333234, 0x333240)
    assert reachable(pipe, 0x332D4C, 0x333628, omit=0x333268)
    assert not reachable(pipe, 0x333268, 0x332D78)
    cleanup = cfg(d, 0x269654, 0x26A4E8)
    mandatory(cleanup, 0x269654, 0x26A4C8, 0x26A2F0, 0x26A3A8)
    assert reachable(cleanup, 0x26A2F0, 0x26A4C8, omit=0x26A3A0)
    assert reachable(cleanup, 0x26A3A0, 0x26A4C8)
    pack = cfg(d, 0x2CF178, 0x2CF4B0)
    mandatory(pack, 0x2CF178, 0x2CF474, 0x2CF1A4, 0x2CF1A8, 0x2CF3B8)
    assert reachable(pack, 0x2CF178, 0x2CF404, omit=0x2CF474)


def check_host():
    launch()
    event = plistlib.loads(PLIST.read_bytes())['LaunchEvents'][
        'com.apple.iokit.matching']['com.apple.fdrusercal.load']
    assert event == {'IOMatchAll': True, 'IOMatchLaunchStream': True,
                     'IOPropertyMatch': {USER_KEY.decode(): True}}
    host_cleanup()
    host = kernel.boot_image()
    kernel.verify(host, {
        0x9B3C114: 'ldr w8, [x0, #0x38]', 0x9B3C12C: 'cbz x9, #0x9b3c148',
        0x9B3C130: 'sub x0, x9, #0x90', 0x9B3C134: 'bl #0x9b28a98',
        0x9B3C138: 'mov w0, #0', 0x9B28AF0: 'blraa x8, x16',
        0x9B28AF4: 'tbz w0, #0, #0x9b28b08', 0x9B28B04: 'retab',
        0x9B28B38: 'blraa x8, x16', 0x9B28B3C: 'mov x17, x19',
        0x9B28B40: 'ldr x16, [x19]', 0x9B28B64: 'ldr x16, [x16, #0x5e0]',
        0x9B28B68: 'mov x0, x19', 0x9B28B6C: 'mov w1, #0',
        0x9B28B94: 'braa x16, x17',
    })
    # The setProperty result is not consumed before X0 is assigned the service.
    rows = list(kernel.MD.disasm_lite(host[0x9B28B3C-kernel.BASE:0x9B28B68-kernel.BASE],
                                       0x9B28B3C))
    assert len(rows) == 11 and not any('w0' in a or 'x0' in a for _, _, _, a in rows)


class Signal(Lab):
    def __init__(self, d):
        super().__init__(d, (0x260000, 0x26A000, 0x276000, 0x29E000,
                            0x2A3000, 0x33B000, 0x83B000))
        for page in (0x9FF000, 0xB33000, 0x8A3000):
            self.cpu.mem_map(page, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        self.put(USER+8, P)
        self.put(P+0x90, D)
        self.put(LINK, 1, 'B')

    def exit_request(self, state, policy, extra, query, result, prior=False):
        """Start after the restoration callbacks, use the actual exit predicate."""
        self.put(USER+0x18, state, 'I')
        self.put(PENDING, int(prior), 'B')
        self.put(0x9FFCBF, policy)
        self.put(0x9FFD94, extra, 'B')
        self.go(0x33B430, 0x33B464, sp=SP)
        can_query = bool(self.reg(0))
        assert can_query == bool((policy & 1) or extra)
        self.go(0x2761AC, 0x2761C0 if can_query else 0x2761C8, x19=USER)
        skipped = can_query and bool(query & 1)
        if can_query:
            self.go(0x2761C4, 0x2762B4 if skipped else 0x2761C8, x0=query)
        if not skipped:
            # Omit the matrix and WPC calls, already checked statically.
            self.go(0x2761C8, 0x276204)
            assert self.reg(0) == P
            self.go(0x27628C, 0x2762A4)
            assert [self.reg(i) for i in range(5)] == [0x44313033, 0, 0, 0, 0]
            self.go(0x2762A8, 0x2762B4, x0=result)
        self.go(0x2762B4, 0x2762C0)
        self.go(0x2A3340, 0x2A3344)
        assert self.get(USER+0x18, 'I') == 1
        assert self.get(PENDING, 'B') == int(prior or not skipped)
        return not skipped

    def cleanup(self, present, result):
        self.put(P+0x1C8, USER if present else 0)
        queued = self.get(PENDING, 'B') == 1
        if not (present and queued):
            self.go(0x26A2F0, 0x26A3A8, x19=P)
            assert self.get(PENDING, 'B') == int(queued)
            return False
        self.go(0x26A2F0, 0x26A344, x19=P)
        self.go(0x260278, 0x26028C)
        self.go(0x26A368, 0x26A37C)
        assert self.reg(0) == D
        self.go(0x26A380, 0x26A384)
        self.go(0x26A394, 0x26A398)
        assert self.reg(1) == KEY
        self.go(0x29E950, 0x29EA08, sp=SP)
        assert self.reg(0) == 0x44313036 and self.reg(2) == 64
        assert self.cpu.mem_read(self.reg(1), len(USER_KEY)+1) == USER_KEY+b'\0'
        self.go(0x26A3A4, 0x26A3A8, x0=result)
        assert self.get(PENDING, 'B') == 0
        return True


def staged_baseline(d):
    """Evaluate both exit predicates with staged data, before any host changes."""
    assert d[0x9FF6DC:0x9FF6E4] == b'grAb\x00\x04\0\0'
    assert d[0x9FF6E4:0x9FFAE4] == bytes(1024)
    s = Signal(d)
    for pc in (0x5000, 0x19000, 0x1A000, 0x2C000, 0x382000, 0x384000):
        s.cpu.mem_map(pc, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        s.cpu.mem_write(pc, d[pc:pc+4096])
    s.cpu.mem_map(0xB08000, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    s.cpu.mem_write(0xB08000, bytes([1])*1024)
    s.cpu.mem_write(0x9FF000, d[0x9FF000:0xA00000])
    policy, extra = s.get(0x9FFCBF), s.get(0x9FFD94, 'B')
    assert policy == 2 and extra == 0
    # Start after service synchronization, which is not emulated.
    s.go(0x33B430, 0x33B464, sp=SP)
    assert s.reg(0) == 0
    s.go(0x2761AC, 0x2761C8)
    # Independently run the actual empty-field lookup twice, on first use
    # and after it has been cached. The staged branch above never needs it.
    assert s.get(0xB33950, 'B') == 0
    for first in (True, False):
        s.go(0x2761B0, 0x2761C0, sp=SP)
        assert (s.reg(0), s.reg(1), s.reg(2)) == (0x83B1BF, SP+28, 4)
        if first:
            s.go(0x19FC0, 0x1A3B8)
            assert s.cpu.mem_read(0xB08000, 1024) == bytes(1024)
            s.go(0x1A3B8, 0x1A040)
        else:
            s.go(0x19FC0, 0x1A040)
        assert s.get(0xB33950, 'B') == 1 and s.get(0xB33988, 'I') == 0
        assert s.reg(0) == 0
        s.go(0x2761C4, 0x2761C8)
    for state in (2, 3):
        assert s.exit_request(state, policy, extra, 0, 0)
        assert s.cleanup(True, 0)
    return dict(d103_from_staged_states=[2, 3], staged_query_required=False,
                empty_query_match=False, runtime_fields=None)


def audit():
    d = image()
    check_order(d)
    check_host()
    s = Signal(d)
    issued = removed = count = 0
    for state, flags, extra, query, status, present, reply in product(
            (2, 3), range(4), (0, 1), (0, 1), (0, 1), (False, True), (0, 1)):
        sent = s.exit_request(state, flags, extra, query, status)
        request = s.cleanup(present, reply)
        assert request == (sent and present)
        second = s.cleanup(True, reply)
        assert second == (sent and not present)
        assert s.get(PENDING, 'B') == 0
        count += 1
        issued += sent
        removed += request
    assert (count, issued, removed) == (256, 160, 80)
    # A skipped exit does not cancel a previous outstanding request.
    for state in (2, 3):
        sent = s.exit_request(state, 1, 0, 1, 0, prior=True)
        assert not sent and s.cleanup(True, 0)
        assert not s.cleanup(True, 0)
    return dict(offline=True, default_exit=staged_baseline(d), combinations=count, d103_call=issued,
                previous_pending_survives_skipped_exit=True,
                d106_first_pass=removed, d106_later_if_user_object_restored=issued-removed,
                actual_ap_delivery=None, did_launch=None, actual_block47=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
