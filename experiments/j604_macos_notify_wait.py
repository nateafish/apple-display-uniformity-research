"""macOS 26D5036l. Which lock is released by the D103 transport?

Run the request, slot choice, wait and acknowledgement on synthetic memory.
Supply transport availability, wakeups and an empty ack. No live endpoints,
cache operations, scheduler, nested host calls, firmware or display writes.
"""

import j604_macos_swap_queue as mq
from j604_bcal_gate import D, P, L, POWER, BLOCK, THREAD, T1, T2, image
from bcal_boot_order_static import verify
import unicorn as uc

RPC, POOL, LANES = 0xb2f6e0, 0xb2fac0, 0xb2fb50
DATA, TOP = D+0x50000, D+0x70000
D103 = int.from_bytes(b'D103', 'big')


def slot_at(i):
    return RPC+0x78+0x68*i


def lane_at(i):
    return LANES+0x40*i


def busy(m, lock):
    return m.get(lock+8) & ~3, m.get(lock+0x10, 'I')


def init(d, depth):
    m = mq.setup(d)
    for page in (0x19f, 0x1a0, 0x1a1, 0x1a2, 0x276, 0x399, 0x3ae, 0x381, 0x382, 0x38c, 0x86d):
        m.cpu.mem_map(page << 12, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.cpu.mem_write(page << 12, d[page << 12:(page+1) << 12])
    for page in (0xb2f000, 0xb33000, T1, T2):
        m.cpu.mem_map(page, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m.put(T1+0x10, 723)
    # Execute the binding stores, without starting any transport threads.
    m.go(0x337614, 0x337640, x21=0, x22=0)
    assert m.reg(0) == POOL
    m.go(0x337644, 0x337690, x0=0)
    assert m.reg(21) == RPC
    m.go(0x3376bc, 0x3376e4)
    m.go(0x3377b4, 0x337860)
    for i in range(8):
        assert m.get(slot_at(i)+0x58) == lane_at(i)
        m.put(slot_at(i)+8, DATA+i*0x400)
        m.put(slot_at(i)+0x14, 0x400, 'I')
    assert m.get(RPC+0x50) == POOL
    m.go(0x1a11e0, 0x1a1204, x19=RPC, x0=DATA)
    assert m.get(RPC+0x70, 'I') == 1
    m.put(RPC+0x48, 0x40, 'I')
    m.put(0xb33384, 1, 'B')
    for _ in range(depth):
        m.enter(POWER, T1)
    mq.begin(m, 2)
    mq.clear(m, 2, 0)
    mq.signal(m)
    return m


def inspect_wait(m, lock, channel, depth):
    assert m.state() == (T1, depth) and busy(m, lock) == (T1, 1)
    assert (m.reg(0), m.reg(1)) == (lock, channel)
    m.go(0x32c54, 0x2cd8c)
    assert (m.reg(0), m.reg(1), m.reg(2)) == (T1, 7, channel)
    # Skip scheduler bookkeeping. Execute the real release before parking.
    m.go(0x32c90, 0x32ca4)
    assert not any(busy(m, lock)) and m.reg(21) == 1
    assert m.state() == (T1, depth)
    saved = m.cpu.context_save()
    # Try these independently, with the same owner still on the display.
    mq.worker(m, depth)
    m.enter(BLOCK, T2, blocked=True)
    assert m.state() == (T1, depth)
    assert m.get(mq.HEAD) == mq.FRAME and not m.get(mq.PENDING)
    m.put(THREAD, T1)
    m.cpu.context_restore(saved)
    # Supply the wakeup. Verify the lock's reacquisition before continuing.
    m.go(0x32ca8, 0x32cc0)
    assert m.state() == (T1, depth) and busy(m, lock) == (T1, 1)


def notify(d, depth, i, reuse):
    m = init(d, depth)
    lock, slot = lane_at(i), slot_at(i)
    for n in range(8):
        # The two sets of four slots share wire indices 0..3. Owner
        # disambiguates local requests (1) from the host's requests (0).
        m.put(slot_at(n), n % 4, 'I')
        m.put(slot_at(n)+4, int(n < 4), 'I')
        m.put(slot_at(n)+0x38, 800+n)
        m.put(slot_at(n)+0x60, 1, 'I')
    if reuse:
        m.put(slot+0x38, m.get(T1+0x10))
        m.put(RPC+0x4c, 1, 'B')
    else:
        assert i < 4
    m.go(0x27628c, 0x19f014, sp=TOP, x19=P)
    assert [m.get(m.reg(0)+j*8) for j in range(6)] == [RPC, D103, 0, 0, 0, 0]
    m.go(0x19f014, 0x1a1184)
    if not reuse:
        m.go(0x1a1184, 0x32c54)
        inspect_wait(m, POOL, RPC+0x4c, depth)
        m.put(RPC+0x4c, 1, 'B')
        m.go(0x32cc0, 0x1a1068)
        m.go(0x1a1068, 0x32c54)
        inspect_wait(m, POOL, RPC+0x4d, depth)
        m.put(slot+0x60, 0, 'I')
        m.go(0x32cc0, 0x19f574)
    else:
        m.go(0x1a1184, 0x1a1068)
        m.go(0x1a1068, 0x19f574)
    assert m.get(m.reg(0)+8) == slot and busy(m, POOL) == (0, 0)
    assert busy(m, lock) == (T1, 1) and m.state() == (T1, depth)
    # Skip both cache operations and the actual endpoint send.
    m.go(0x19f574, 0x19fbe8)
    assert m.reg(1) == 12
    m.go(0x19f634, 0x19fc58)
    assert m.reg(1) == 12
    assert [m.get(m.get(slot+8)+j*4, 'I') for j in range(3)] == [D103, 0, 0]
    m.go(0x19f80c, 0x19fd40)
    wire_uid = (i % 4) << 10 | int(i < 4) << 8
    assert m.reg(0) == 0x37 and m.reg(1) == (12 << 32 | wire_uid | int(not reuse) << 9 | 2)
    m.go(0x19fd44, 0x32c54, x0=0)
    inspect_wait(m, lock, slot, depth)
    m.put(slot+0x48, 0x42, 'H')  # ordinary empty acknowledgement
    if reuse:
        m.go(0x32cc0, 0x2762a8)
    else:
        m.go(0x32cc0, 0x19f554)
        assert m.reg(0) == RPC+0x4d
        m.go(0x19f558, 0x19f560)
        assert m.reg(0) == slot+0x60
        m.go(0x19f564, 0x2762a8)
    assert not m.reg(0) and not any(busy(m, lock)) and not any(busy(m, POOL))
    assert m.get(slot+0x60, 'I') == int(reuse)
    assert m.state() == (T1, depth)
    assert m.get(mq.HEAD) == mq.FRAME and not m.get(mq.PENDING)
    assert m.get(mq.RECORD+1, 'B')
    assert mq.preset(m, 0) == 0x28f86c
    return 1 if reuse else 3


def audit(d):
    verify(d, {
        0x2762a4: 'bl #0x1a2724', 0x1a28d0: 'bl #0x19f014',
        0x337640: 'bl #0x329a0', 0x3376f8: 'bl #0x329a0', 0x337740: 'bl #0x329a0',
        0x3377e0: 'str x14, [x12, #0x58]', 0x33785c: 'str x22, [x21, #0x50]',
        0x1a11a8: 'bl #0x32c54', 0x1a10fc: 'bl #0x32c54', 0x19f888: 'bl #0x32c54',
        0x32c90: 'bl #0x385cac', 0x32934: 'str wzr, [x0, #0x10]',
        0x32ca8: 'bl #0x385c3c', 0x32cb0: 'str w21, [x19, #0x10]',
        0x19fd40: 'bl #0x2f044', 0x19f8b4: 'b.eq #0x19fa28',
        0x19f8d0: 'add x16, x16, #0xd74', 0x19f920: 'bl #0x1a1144',
    })
    total = 0
    for depth in (1, 2):
        for reuse, count in ((True, 8), (False, 4)):
            for i in range(count):
                total += notify(d, depth, i, reuse)
        # Positive control: give the same wait routine the display lock
        # itself. An event can now pass the gate and select a ready frame.
        m = init(d, depth)
        m.go(0x32c54, 0x2cd8c, sp=TOP, x0=L, x1=mq.PENDING)
        m.go(0x32c90, 0x32ca4)
        assert m.reg(21) == depth and m.state() == (0, 0)
        mq.worker(m, 0)
        mq.select(m, True, 0, 2)
        assert m.get(mq.PENDING) == mq.FRAME
    assert total == 40
    print('PASS. 24 empty D103 replies. 40 waits release transport locks only.')
    print('40 event + 40 block attempts blocked. Both display-lock controls select the frame.')


if __name__ == '__main__':
    if not __debug__:
        raise ValueError('enable assertions')
    audit(image())
