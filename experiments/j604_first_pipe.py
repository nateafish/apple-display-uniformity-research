"""J604 26D5036l: link the timing gate, BLM and gain on one synthetic pipe.

Use the manufacturer's instruction slices for the selected paths. Omit IPC,
work scheduling, hardware and unobserved callback details. Firmware resources
reside only in emulator RAM. No assertions here identify historical RAM.
"""
from itertools import product
import json

import unicorn as uc

from bcal_boot_order_static import DISPLAY, MAIN, SECONDARY, cfg, mandatory, reachable, slot, verify
from bcal_display_roles_static import gate
from bcal_receipt_conditions_static import Sources, intersect
from bcal_system_type_static import construction, pcc
from j604_bcal_gate import D, P, image
from j604_bcal_gate_tail import BLM, BOX, BUS, HAL, Q0, Q1, RAM, S
from j604_first_latch import ACTIVE, check as latch, enable
from j604_first_timings import TIME, deferral

MODE = BLM+0x27F7D
USER = D+0x37000


def check(d):
    gate(d)
    pcc(d)
    construction(d)
    latch(d)
    slot(d, DISPLAY, 0x8B0, 0x28E640, 0x12C6)
    slot(d, MAIN, 0x4D0, 0x316294, 0x280F)
    slot(d, SECONDARY, 0x3C8, 0x300A74, 0xCFBB)
    slot(d, SECONDARY, 0x168, 0x3019B8, 0x336E)
    slot(d, SECONDARY, 0x7C8, 0x2FDB50, 0x6B9A)
    verify(d, {
        0x27F914: 'strb w1, [x24, #0x14]', 0x27FAF8: 'blraa x8, x16',
        0x3162D8: 'mov w21, w2', 0x3162F8: 'tbnz w21, #0, #0x316338',
        0x3164A8: 'mov w2, w21', 0x3164AC: 'bl #0x2629d0',
        0x28E640: 'ldr x0, [x0, #0x6090]', 0x262A28: 'mov w9, #0x4775',
        0x262A3C: 'b.ne #0x262a44', 0x262A40: 'cbz x22, #0x262de4',
        0x262D64: 'blraa x8, x16', 0x262D70: 'mov w22, w0',
        0x262D90: 'cbz x0, #0x262de4', 0x262D94: 'cbz w21, #0x262de4',
        0x262DC0: 'mov w2, #1', 0x262DE0: 'blraa x8, x16', 0x262DE8: 'mov w0, w22',
        0x32106C: 'add x10, x0, #0x27, lsl #12', 0x321094: 'add x10, x10, #0xf7d',
        0x3210D4: 'mov w9, #1', 0x3210D8: 'strh w9, [x10]',
        0x3210EC: 'str x0, [x19, #0x3d98]', 0x300A88: 'ldr x0, [x0, #0x3d88]',
        0x300A90: 'bl #0x2c68c0', 0x300A94: 'cbz w0, #0x300aa0',
        0x2D813C: 'ldrb w8, [x0, #0xc0]', 0x2D817C: 'cmp w8, #2',
        0x2D81BC: 'strb w10, [x9, #0xf7e]', 0x2D81C4: 'bl #0x30938',
    })
    src = Sources(d)
    changes = [pc for pc, n, bases in list(src.stores())+list(src.bulk()) for b in bases
               if b.kind == 'in' and b.reg == 'x0' and intersect(0x27F7E, 0x27F7F, b, n)]
    assert changes == [0x2D81BC]
    t = cfg(d, 0x27F8E8, 0x27FF24)
    for exit_pc in (0x27FE64, 0x27FF20, 0x27FD3C, 0x27FEAC):
        mandatory(t, 0x27F8E8, exit_pc, 0x27F914, 0x27FAF8)
    main = cfg(d, 0x316294, 0x3164F0)
    # w21 retains the Boolean input. Only the disable leg calls 0x316308.
    main[0x3162F8].remove(0x3162FC)
    mandatory(main, 0x316294, 0x3164EC, 0x3164AC)
    assert not reachable(main, 0x316294, 0x316308)
    path = cfg(d, 0x2629D0, 0x262E00)
    mandatory(path, 0x262A44, 0x262DE4, 0x262D64, 0x262D70, 0x262D8C, 0x262D90)
    assert reachable(path, 0x262A40, 0x262DE4, omit=0x262D64)
    mandatory(path, 0x262D98, 0x262DE4, 0x262DB4, 0x262DE0)


def map_pages(m, d):
    pages = [0x260000, 0x262000, 0x27F000, 0x28E000, 0x296000, 0x2B1000, 0x2B2000,
             0x2C6000, 0x2CF000, 0x2D8000, 0x2FD000, 0x300000, 0x301000,
             0x303000, 0x30B000, 0x316000, 0x31E000, 0x31F000, 0x320000, 0x321000, 0x324000,
             0x32C000, 0x3E0000, 0x83D000, 0x879000, 0x8A3000]
    existing = list(m.cpu.mem_regions())
    for p in pages:
        if not any(lo <= p <= hi for lo, hi, _ in existing):
            m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            m.cpu.mem_write(p, d[p:p+4096])


def created(m, display_role, pipe_role):
    m.put(D+0x4775, display_role, 'B')
    m.put(P+0x3F63, pipe_role, 'B')
    m.go(0x26048C, 0x26049C, x0=P)
    m.go(0x31EE38, 0x31EE3C, sp=S)
    m.go(0x320868, 0x321318 if display_role or pipe_role else 0x320880,
         x0=0, x19=P, x26=P+0x3EFD)
    return not (display_role or pipe_role)


def configuration(m, twod, system, explicit):
    # Model a successful allocation and the original two-byte initialization.
    # A valid matched A or B sample bank may already be staged in this fixture.
    m.go(0x321064, 0x321070, x0=BLM)
    m.go(0x321090, 0x321098)
    m.go(0x3210D4, 0x3210DC)
    m.go(0x3210EC, 0x3210F0, x19=P)
    assert m.get(MODE, 'H') == 1
    m.go(0x2D8490, 0x2D8498, x0=BLM)
    m.go(0x2D84A4, 0x2D84A8)
    assert m.get(ACTIVE, 'H') == 0
    m.put(D+0x6B80, system, 'I')
    m.put(P+0x3F0, explicit, 'B')
    m.put(P+0x3C6C, 0, 'B')
    if twod:
        m.go(0x31F1D8, 0x31F1E4, x25=P+0x3C68)
    m.go(0x3034D8, 0x303510, x0=P)
    feature = m.reg(0)
    m.go(0x31FA48, 0x31FA78, x19=P, x22=P+0x161F8)
    m.go(0x2FDAFC, 0x2FDB04, x19=P+0x16000)
    m.go(0x2FDB50, 0x2FDB5C, x0=P+0x10)
    pcc = m.reg(0)
    assert pcc == (3 if feature and system != 2 else 1)
    m.go(0x2CF970, 0x2CF984, x0=BLM)
    if pcc == 3:
        m.go(0x2CF9B0, 0x2CF9E0, x0=pcc, sp=S)
        m.go(0x2CF9E4, 0x2CFA18, x0=0)
        m.go(0x2CFA3C, 0x2CFA48)
        assert m.reg(16) == 0x2D812C
    else:
        m.go(0x2CF9B0, 0x2CFA5C, x0=pcc)
    m.go(0x2CFA5C, 0x2CFA64)
    assert m.get(MODE, 'H') == int(pcc == 1) and m.get(BLM+0x2C3A0, 'B') == 0
    return feature, pcc


def module(m, feature):
    # Follow the secondary getter and its eligibility check. Simulate
    # the ordinary default when no nonstandard override was provided.
    m.go(0x300A74, 0x2C68E8, x0=P+0x10, sp=S)
    assert (m.reg(19), m.reg(0)) == (BLM, P+0x10)
    m.go(0x3019B8, 0x3019F0)
    assert m.reg(0) == feature
    if feature:
        m.go(0x2C6900, 0x2C6908)
        m.go(0x2C690C, 0x2C694C, x0=0)
        m.go(0x2C6950, 0x300AA4, x0=0)
    else:
        m.go(0x2C6900, 0x300AA4)
    assert m.reg(0) == (BLM if feature else 0)
    return m.reg(0)


def controller(m):
    # Bind the BLM resource, side channels and an anonymous stream. The
    # active table stays at the same address as in the ADCL receiver.
    m.put(P+0x3F30, HAL)
    m.go(0x324F6C, 0x324F7C, x19=P)
    m.put(BLM+0x58, BOX)
    m.put(BUS, RAM)
    m.put(D+0x6380, BUS)
    assert m.get(BLM+0x68) == HAL
    m.go(0x2B2E50, 0x2B2094, sp=S, x0=HAL, x1=0x6B7FC8, x2=0x6B7FE8, x3=0)
    m.go(0x2B209C, 0x2B20EC, x0=Q0)
    m.go(0x2B20F0, 0x2B2154, x0=Q1)
    assert m.get(HAL+0x28, 'I') == 0x7A4000


def timings(m, feature, pcc, *, changed, video, on_stats=None):
    # Enter the standard timing request. check() separately covers both
    # exits and the common call beyond the omitted options and waits.
    m.go(0x27F904, 0x27F918, x0=D, x1=1)
    assert m.get(TIME, 'B') == 1
    m.go(0x27FACC, 0x27FAE4)
    assert (m.reg(0), m.reg(1), m.reg(2)) == (P, BUS, 1)
    m.go(0x316294, 0x3162C8, sp=S)
    m.go(0x3162D8, 0x3162F0)
    m.go(0x3162F4, 0x316318, x0=0)
    m.go(0x316330, 0x262A08, x0=0)
    assert (m.reg(0), m.reg(20), m.reg(21)) == (D, P, 1)
    m.put(D+0x6090, USER+0x180 if video else 0)
    m.go(0x28E640, 0x28E644)
    m.go(0x262A20, 0x262A44)
    # The common VFTG path is required after that point. Only its Boolean
    # result is supplied, for both the changed and unchanged cases.
    m.go(0x262D24, 0x262D2C)
    assert m.reg(0) == P+0x10
    m.go(0x262D68, 0x262D74, x0=int(changed))
    assert m.reg(22) == changed
    saved = m.cpu.context_save()
    obj = module(m, feature)
    m.cpu.context_restore(saved)
    if not obj:
        m.go(0x262D90, 0x262DE4, x0=0)
        return []
    m.go(0x262D90, 0x262DA0, x0=obj)
    assert m.reg(0) == P+0x10
    obj = module(m, feature)
    m.cpu.context_restore(saved)
    m.go(0x262DB8, 0x262DCC, x0=obj)
    assert (m.reg(0), m.reg(1), m.reg(2)) == (BLM, BUS, 1)
    return enable(m, eligible=bool(obj), pcc=pcc, on_stats=on_stats)


def target(m):
    # Apply existing target 4 via the checked display method on this pipe.
    assert m.get(P+0x3F61, 'B') == 0  # no earlier deferred request
    m.put(P+0x3EB0, 2, 'I')
    m.put(P+0x3EB4, 4, 'I')
    m.go(0x30B674, 0x30B6A8, x0=P, x1=BUS, sp=S, lr=0x303940)
    assert m.reg(0) == D
    m.go(0x2960F0, 0x2960FC)
    m.go(0x30B6C0, 0x30B714)
    return deferral(m)


def audit():
    from j604_bcal_gate_tail import Tail
    d = image()
    check(d)
    m = Tail(d)
    map_pages(m, d)
    m.put(D+0x6330, P)
    for a, b in product((0, 1), repeat=2):
        assert created(m, a, b) == (a == b == 0)
    out = []
    for twod, system, explicit in ((1, 0, 0), (1, 2, 1), (1, 2, 0), (0, 0, 0)):
        for changed, video in product((False, True), repeat=2):
            # Each case ends at a deferral. Never carry pending work into
            # a different boot or reset the flag to fake its completion.
            m = Tail(d)
            map_pages(m, d)
            m.put(D+0x6330, P)
            assert created(m, 0, 0)
            controller(m)
            feature, pcc_mode = configuration(m, twod, system, explicit)
            seq = timings(m, feature, pcc_mode, changed=changed, video=video)
            assert feature == bool(twod and (system != 2 or explicit))
            assert seq == (['mode1', 'imem', 'dmem', 'mode2', 'active'] if feature else [])
            assert target(m)
            assert m.get(ACTIVE, 'B') == feature
            if feature:
                assert not timings(m, feature, pcc_mode, changed=changed, video=video)
                assert m.get(ACTIVE, 'B') == 1
            out.append(feature)
    return dict(roles=4, first_enable=len(out), participating=sum(out),
                repeated_active=sum(out), mode_four_requests=len(out))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
