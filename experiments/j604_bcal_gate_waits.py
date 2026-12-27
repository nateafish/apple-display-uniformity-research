"""J604 26D5036l. Which waits in power-off drop the display lock?

Run short instruction ranges with synthetic objects only. No display commands,
live state, scheduling or time measurements. Two logical threads are advanced
in a specified order, with an explicit pause at the scheduler boundary.
"""
import json

from bcal_hibernate_static import boot_image, verify as host_verify
from bcal_boot_order_static import MAIN, SECONDARY, reachable
from j604_bcal_gate import (
    BLOCK, POWER, D, G, P, L, THREAD, T1, T2, DISPLAY, Lab, cfg, check_dispatch,
    check_display, check_lock, image, mandatory, slot, verify,
)
from j604_bcal_off_frame import check_paths


def check_request(d):
    # The normal API branch, conditional on its worker actually issuing A535.
    # See j604_macos_power_order.host_order for dispatch and asynchronous calls.
    host_verify(boot_image(), {
        0xae9711c: 'mov x2, #0', 0x9b309d0: 'mov x23, x2',
        0x9b30bc4: 'mov x2, x23', 0x9b30bc8: 'bl #0x9b3ff1c',
        0xae6a380: 'mov x3, x2', 0xae6a39c: 'mov x1, x16',
        0xae6a14c: 'mov x19, x2', 0xae6a2fc: 'mov x5, x19',
        0xae7824c: 'mov x19, x2', 0xae78278: 'mov x4, x19',
        0xae78328: 'mov x21, x3', 0xae78458: 'cmp x21, #0',
        0xae7845c: 'cset w2, ne', 0xae78470: 'mov x5, x2',
        0xae78478: 'bl #0xae7dd04', 0xae7dd3c: 'strb w2, [sp, #0x18]',
        0xae7dd50: 'strb w5, [sp, #0x1a]', 0xae7dd74: 'add x2, sp, #0x10',
    })
    slot(d, SECONDARY, 0x4b0, 0x25d680, 0x28af)
    slot(d, MAIN, 0x620, 0x262640, 0xad12)
    slot(d, MAIN, 0xbc8, 0x3073cc, 0xa6f1)
    slot(d, DISPLAY, 0xb10, 0x28c6cc, 0x8a2b)
    slot(d, DISPLAY, 0xb18, 0x28c6b0, 0xcbdf)
    verify(d, {
        0x1f275c: 'ldrb w5, [x2, #0xa]', 0x1edd48: 'mov w23, w5',
        0x1edd70: 'strb w23, [sp, #0xe]', 0x1eddcc: 'add x4, sp, #0xd',
        0x1ecea8: 'strh w8, [sp, #0x1c]', 0x1ececc: 'strb w8, [sp, #0x1e]',
        0x1ecf18: 'mov w2, wzr', 0x1ecf1c: 'add x1, sp, #0xc',
        0x28f258: 'ldr x22, [x19, #0x2768]', 0x28f25c: 'mov w20, w2',
        0x28f264: 'mov x21, x1', 0x28f2ac: 'mov x17, #0x4b0',
        0x25d680: 'mov w0, wzr', 0x25d684: 'ret',
        0x28f340: 'mov x27, x21', 0x28f344: 'mov w21, #0x59f5',
        0x28f384: 'str w20, [sp, #0x50]', 0x28f390: 'bl #0x291af4',
        0x28f39c: 'add x8, x19, x21', 0x28f3a4: 'str x8, [sp, #0x68]',
        0x28f3c4: 'ldrb w8, [x27, #0x12]', 0x28f3c8: 'mov x21, x27',
        0x28f61c: 'ldrb w8, [x21, #0x11]', 0x28f624: 'cmp w8, #1',
        0x28f630: 'ldrb w8, [x8, #0xef]', 0x28f63c: 'ldr x8, [x19, #0x4288]',
        0x28f644: 'ldr w9, [x8, #0x4ac]', 0x28f64c: 'b.gt #0x28f734',
        0x28f734: 'ldr x8, [x19, #0x4288]', 0x28f738: 'cbz x8, #0x28f86c',
        0x28f77c: 'mov x17, #0x620', 0x262640: 'mov w0, wzr', 0x262644: 'ret',
        0x28f7a8: 'mov x17, #0xbc8', 0x28f7bc: 'cbz w0, #0x28f82c',
        0x28f828: 'bl #0x1e70d4', 0x28f868: 'cbnz x8, #0x28f768',
        0x291624: 'ldr w8, [sp, #0x50]', 0x291638: 'mov x17, #0xb10',
        0x291648: 'blraa x8, x16', 0x28c6f0: 'str w9, [x8, #0x368]',
        0x28c700: 'mov x17, #0xb18', 0x28c734: 'b #0x2cb9c',
    })
    assert d.startswith(b'IOMFB: %s: info: wait for pending swap', 0x8387fd)
    # Only fix the known method result and request flags. Leave swap, power
    # and completion state unconstrained. Graph reachability is an upper bound.
    q = cfg(d,0x28f218,0x291af4)
    for pc, dst in [(0x28f2c8,0x28f30c),(0x28f388,0x28f38c),
                    (0x28f3d0,0x28f538),(0x28f628,0x28f62c),(0x291628,0x29162c)]:
        assert dst in q[pc] and len(q[pc]) == 2
        q[pc] = {dst}
    mandatory(q,0x28f218,0x290634,0x28f390,0x28f3d0,0x28f628,0x28f734,0x28f86c)
    assert not reachable(q,0x28f218,0x28f52c)
    for pc in (0x28f6a4,0x28f860):
        assert reachable(q,0x28f218,pc) and reachable(q,pc,0x290634)
        assert reachable(q,0x28f218,0x290634,omit=pc)
        assert not reachable(q,0x290634,pc)
    mandatory(q,0x28f73c,0x28f86c,0x28f860)
    mandatory(q,0x290634,0x29164c,0x291648)


def check_waits(d):
    verify(d, {
        0x28ed8c: 'movi d0, #0xffffffff00000000', 0x28ed98: 'str d0, [x19, #0x6368]',
        0x291b18: 'ldr x21, [x0, #0x2768]', 0x291b2c: 'b.eq #0x291b9c',
        0x291b48: 'mov w23, #0x6364', 0x291b74: 'bl #0x32c54',
        0x291b98: 'b.ne #0x291b50', 0x291ba4: 'str w8, [x20, #0x374]',
        0x28f528: 'mov x0, x22', 0x28f52c: 'bl #0x27d724',
        0x28f65c: 'mov w25, #0x6370', 0x28f6a0: 'mov x0, x22',
        0x28f6a4: 'bl #0x27d724', 0x28f764: 'mov w20, #0x6370',
        0x28f85c: 'mov x0, x22', 0x28f860: 'bl #0x27d724',
        0x27d744: 'mov x21, x0', 0x27d754: 'mov x22, x1',
        0x27d7a4: 'bl #0x32cc4', 0x32c90: 'bl #0x385cac',
        0x32d40: 'bl #0x385cac', 0x385cb0: 'b #0x32920',
        0x32934: 'str wzr, [x0, #0x10]', 0x2c9c0: 'casl x10, x8, [x0]',
        0x32ca4: 'bl #0x382188', 0x32d54: 'bl #0x382188',
        0x32ca8: 'bl #0x385c3c', 0x32d60: 'bl #0x385c3c',
        0x385c40: 'b #0x2caf8', 0x2cb60: 'casa x11, x10, [x0]',
        0x32cb0: 'str w21, [x19, #0x10]', 0x32d64: 'str w21, [x19, #0x10]',
        # Separate loop allocated by the child stored at P+0x80.
        0x325400: 'bl #0x200ec4', 0x325404: 'str x0, [x19, #0x80]',
        0x200f40: 'bl #0x1ff984', 0x1ff998: 'mov x19, x0',
        0x1ffaf0: 'bl #0x27d68c', 0x1ffaf4: 'str x0, [x19, #0xe8]',
        0x27d6b8: 'bl #0x2ae54', 0x27d700: 'bl #0x27d26c',
        0x1ffb74: 'bl #0x27d7c0', 0x1ffb80: 'str x0, [x19, #0xf0]',
        0x1ffb88: 'bl #0x27d57c', 0x31e8d0: 'mov x19, x0',
        0x31eb28: 'ldr x21, [x19, #0x80]', 0x31eb58: 'casa x11, x10, [x22]',
        0x31eb94: 'bl #0x200f88', 0x200fb4: 'bl #0x32c54',
        0x31ebbc: 'casl x10, x8, [x22]',
        # A delay with a timer but no corresponding explicit gate unwind.
        0x291734: 'bl #0x2d580', 0x2ca718: 'bl #0x2d580',
        0x2d5bc: 'bl #0x2cd8c', 0x2d5c8: 'bl #0x2e49c',
        0x2d5cc: 'bl #0x380d28', 0x380d34: 'b #0x2cd8c',
    })
    for start, limit, drop, wait, take, restore in (
        (0x32c54,0x32cc4,0x32c90,0x32ca4,0x32ca8,0x32cb0),
        (0x32cc4,0x32d8c,0x32d40,0x32d54,0x32d60,0x32d64),
    ):
        mandatory(cfg(d,start,limit),start,limit-4,drop,wait,take,restore)


BLM, CHILD, W2, G2, S = (D+i for i in (0x40000,0x38000,0x39000,0x3a000,0x70000))
L2 = W2+0x20
PAGES = (0x32000,0x2c000,0x385000,0x386000,0x291000,0x28f000,0x28c000,
         0x28e000,0x1f2000,0x1ec000,0x1ff000,0x200000,0x31e000,0x325000,0x2cb000)


def request(m, companion):
    payload = D+0x3b000
    m.put(payload+8,companion,'B')
    m.put(payload+10,companion,'B')
    m.go(0x1f2748,0x1f276c,x2=payload)
    m.go(0x1edd44,0x1edd5c)
    outer = m.enter(POWER,T1)
    m.go(0x1ece4c,0x1ece94)
    m.go(0x1ece98,0x1ecf08)  # zero-initialized scratch in place of memset
    desc = m.reg(24)
    assert m.get(desc+0x11,'B') == 1 and m.get(desc+0x12,'B') == companion
    m.go(0x28f3c4,0x28f3d4 if companion else 0x28f538,x27=desc)
    m.go(0x28f61c,0x28f62c)
    m.leave(POWER,T1,outer)
    assert m.state() == (0,0)


def snapshot(m, active):
    assert m.get(BLM+0xc0,'B') == active
    inner = m.enter(BLOCK,T2)
    assert m.state() == (T2,1)
    # Skip dispatch. Inject only the receiver object, never a payload.
    m.go(0x2d7c4c,0x2d7f34 if active else 0x2d7c70,x0=BLM,sp=D+0x74000)
    assert m.get(BLM+0x1d0,'B') == 0
    if active:
        assert m.reg(0) == 0x8000000b
    m.leave(BLOCK,T2,inner)
    assert m.state() == (0,0)


def suspend(m, lock, timed, depth):
    if timed:
        start,register,drop,wait,take,end = 0x32cc4,0x32d30,0x32d40,0x32d54,0x32d60,0x32d88
    else:
        start,register,drop,wait,take,end = 0x32c54,0x32c8c,0x32c90,0x32ca4,0x32ca8,0x32cc0
    assert m.reg(0) == lock and m.get(lock+8) == T1
    m.go(start,register,sp=S-0x400)
    # Skip timer, wait registration and scheduler calls. Run the actual paired
    # lock operations, including depth save and restore, without a slow path.
    m.go(drop,wait)
    assert m.get(lock+8) == m.get(lock+0x10,'I') == 0 and m.reg(21) == depth
    paused = m.cpu.context_save()
    if lock == L:
        snapshot(m,1)
        if not timed:
            # Supply a prior completion while the waiter is descheduled.
            # No wake queue or return-time policy is being simulated.
            m.go(0x28c6dc,0x28c6f4,x0=D)
        else:
            m.put(D+0x4288,0)
    else:
        assert lock == L2 and m.state() == (T1,1)
        m.enter(BLOCK,T2,blocked=True)
        assert m.get(BLM+0x1d0,'B') == 1 and m.state() == (T1,1)
        m.put(CHILD+0x108,0,'I')
    m.cpu.context_restore(paused)
    m.put(THREAD,T1)
    m.go(take,end)
    assert m.get(lock+8) == T1 and m.get(lock+0x10,'I') == depth


def tickets(m):
    m.go(0x28ed8c,0x28ed9c,x19=D,x22=D+0x6000)
    assert (m.get(D+0x6368,'I'),m.get(D+0x636c,'I')) == (0,0xffffffff)
    m.go(0x291b10,0x291b9c,x0=D)
    assert m.reg(22) == 0
    m.go(0x291b10,0x291b30,x0=D)
    assert m.reg(22) == 1
    m.go(0x291b68,0x291b74,x19=D,x23=0x6364)
    assert m.reg(1) == D+0x6364
    suspend(m,L,False,1)
    m.go(0x291b90,0x291b9c,x20=D+0x6000,x22=1)


def pending(m, site, depth):
    swap = D+0x3c000
    m.put(S+0x68,D+0x59f5)
    m.go(0x28f734,0x28f86c,x19=D)
    m.put(D+0x4288,swap)
    m.go(0x28f62c,0x28f734,x19=D,sp=S)  # flag zero
    m.put(D+0x5ae4,1,'B')
    m.put(swap+0x4ac,4,'I')
    m.go(0x28f62c,0x28f734,x19=D,sp=S)  # signed state above three
    m.put(swap+0x4ac,3,'I')
    m.go(0x28f62c,0x28f66c,x19=D,sp=S)
    if site == 0x28f6a4:
        m.go(0x28f698,site,x22=G)
    else:
        m.go(0x28f734,0x28f768,x19=D)
        m.go(0x28f7bc,0x28f82c,x0=0)  # P+0x3f6c is zero
        m.go(0x28f854,site,x22=G)
    assert (m.reg(0),m.reg(1)) == (G,D+0x6370)
    m.go(0x27d794,0x27d7a4,x21=m.reg(0),x22=m.reg(1))
    assert m.reg(1) == D+0x6370
    suspend(m,L,True,depth)


def child(m):
    m.go(0x325404,0x325408,x0=CHILD,x19=P)
    m.go(0x1ffaf4,0x1ffaf8,x0=W2,x19=CHILD)
    m.go(0x27d2c8,0x27d2cc,x19=W2)
    m.go(0x27d2ec,0x27d2f0)
    m.go(0x1ffb78,0x1ffb88,x19=CHILD,x0=G2)
    m.go(0x27d590,0x27d594)
    m.put(G2+0x18,CHILD)
    m.put(CHILD+0x108,1,'I')
    m.go(0x31eb28,0x31eb94,x19=P,sp=S)
    assert m.reg(27) == L2 and m.reg(1) == CHILD
    saved = m.cpu.context_save()
    m.go(0x200f88,0x200fb4)
    assert m.reg(1) == CHILD+0x108
    suspend(m,L2,False,1)
    m.cpu.context_restore(saved)
    m.go(0x31eb98,0x31ebcc)
    assert m.get(L2+8) == m.get(L2+0x10,'I') == 0 and m.state() == (T1,1)


def compare(d):
    for bit in (0,1):
        request(Lab(d,PAGES),bit)
    for case,depth in [('tickets',1),(0x28f6a4,1),(0x28f860,1),(0x28f860,2),('child',1)]:
        m = Lab(d,PAGES)
        m.put(BLM+0xc0,1,'B')
        m.put(BLM+0x1d0,1,'B')
        saved = [m.enter(POWER,T1) for _ in range(depth)]
        if case == 'tickets':
            tickets(m)
        elif case == 'child':
            child(m)
        else:
            pending(m,case,depth)
        assert m.state() == (T1,depth)
        m.enter(BLOCK,T2,blocked=True)
        m.go(0x2cb328,0x2cb32c,x20=BLM,x19=0)
        for ctx in reversed(saved):
            m.leave(POWER,T1,ctx)
        snapshot(m,0)
    return {'request_variants': 2, 'initial_ticket_wait': False,
            'queued_ticket_and_pending_swap': 'display lock released, active branch rejects',
            'depths_restored': [1,2], 'child_wait': 'display lock held',
            'after_clear_and_unlock': 'reaches header check', 'hardware_events': 0}


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    blob = image()
    for check in (check_display,check_dispatch,check_lock,check_paths,check_request,check_waits):
        check(blob)
    print(json.dumps(compare(blob)))
