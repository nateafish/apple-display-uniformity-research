"""Follow a synthetic LAS request across the 2 -> 1 -> 2 scheduler path.

M3 code and private RAM only. No real standby, requests, DMA or device reads.
The vector calls are separate inputs, not consequences of the mask values.
"""
from hashlib import sha256
from itertools import product

from bcal_isolation import get, uc
from j604_lec_las_queue import CADENCE, TEST_VALUE, descriptor
from j604_lec_m3_control import CTRL, PORT, RAM, image
from j604_lec_packet_lanes import Lane, PACKETS
from j604_lec_writeback_rows import REFERENCE, main

CMD, MODE, SLOT = RAM+0xc34, RAM+0x8418, RAM+0x8618
LAS, FLAG, Q = RAM+0x6794, RAM+0x6df4, RAM+0x68d0
SAVE, MASK = PACKETS+0x1c000, PORT+0x1c
STATS = 0x710000
NORMAL = (1 << 19) | (1 << 8)
SNAPSHOT = (2, 1, 2, 0, 1, 0, 32768, 32768)
POINTS = ("ready", "queued", "started", "done", "retry")


def trial(o, desc, h, w, split, bits, point, log):
    m = o.cpu

    def one(p):
        return get(m, p, "I")[0]

    def mode(request):
        o.put(CMD, NORMAL | (request << 11) | (1 << 18 if request == 2 else 0))
        o.go(0x63ce)
        assert one(CTRL) & 60 == bits << 2
        return one(MODE)

    # The full opener below also runs through prepare's earlier stop PC.
    m.ctl_flush_tb()
    o.prepare(bits, 1, split, geometry=(h, w), tail=(0x450000,)*6)
    m.mem_write(SAVE, bytes(32))
    log.clear()
    # Supply the group-ready state, the single-packet mode and LAS only.
    o.put(CMD, NORMAL | (2 << 11))
    o.put(MODE, 2)
    o.put(RAM+0xc40, 0xf000f0, 0, 0, 5)
    o.put(CADENCE, 120)
    o.put(PORT+0x960, *desc)
    o.go(0x18a6)
    assert one(MASK) == 0xc00000
    o.go(0x5352)
    assert get(m, SLOT, "6I") == (0, 0x102695, 0, 0x103d11, 0, 0)
    for _ in range(2):
        o.go(0x3212, 0x327c, r8=CADENCE, r9=o.mapper)
    assert (one(LAS), one(FLAG)) == (1, 1)
    o.go(0x63ce)
    assert (one(LAS), one(FLAG)) == (2, 0)
    assert mode(1) == 2 and not log
    if point != "ready":
        # Defer the actual transition request until the selected boundary.
        o.put(CMD, NORMAL | (2 << 11))
    o.interrupt(147)
    if point != "ready":
        o.go(0x63ce)
        assert one(MODE) == 2 and one(LAS) == 3 and not log
    if point in ("started", "done", "retry"):
        o.interrupt(73)
        assert get(m, PORT+0x944, "5I") == (STATS, *desc)
        assert get(m, PORT+0x166c, "3I") == (2*h*w, 2*w, h)
        if point in ("done", "retry"):
            o.interrupt(148 if point == "done" else 150)
            assert one(PORT+0x18) == (1 << (22 if point == "done" else 23))

    assert mode(1) == 1
    assert log == [(uc.UC_MEM_WRITE, SAVE+4*i, 4) for i in range(8)]
    assert get(m, SAVE, "8I") == SNAPSHOT
    assert get(m, SLOT, "6I") == (0,)*6 and one(MASK) == 0
    hi, lo, stride, size = desc
    assert get(m, Q, "10I") == (
        0, STATS//4, h*w, w, h, hi, lo//128, stride//128, size//128, 0x103da5)
    done = int(point == "done")
    assert get(m, Q+0x190, "5I") == (1-done, done, 1, 0, int(point == "started"))
    assert (one(LAS), one(FLAG)) == (1 if done else 3, 4 if point == "retry" else 0)
    queue = bytes(m.mem_read(Q, 0x1a1))
    log.clear()
    assert mode(2) == 1 and not log  # ready input is still zero
    m.mem_write(RAM+0x8413, bytes([1]))
    assert mode(2) == 2
    assert log == [(uc.UC_MEM_READ, SAVE+4*i, 4) for i in range(8)]
    assert m.mem_read(Q, len(queue)) == queue
    assert one(MASK) == 0x601c7ffa and one(MASK) & 0xc00000 == 0

    # Explicit event inputs only. A queued item and a delivered interrupt
    # cannot be equated. In the retry case supply an idle engine separately.
    if not done:
        if point != "started":
            if point == "retry":
                o.put(PORT+0x93c, 0)
            o.interrupt(73)
        assert get(m, PORT+0x944, "5I") == (STATS, *desc)
        count = one(RAM+0x414)
        o.interrupt(148)
        assert one(FLAG) == 3
        o.go(0x63ce)
        assert one(RAM+0x414) == count+1
    assert get(m, Q+0x190, "3I") == (0, 1, 1)
    assert (one(LAS), one(FLAG)) == (1, 0)
    assert one(CTRL) & 60 == bits << 2
    assert log == [(uc.UC_MEM_READ, SAVE+4*i, 4) for i in range(8)]
    # Contrast the separate queue initialization fragment with warm resume.
    m.mem_write(Q, queue)
    o.go(0x18a6)
    assert m.mem_read(Q, len(queue)) == bytes(len(queue))
    assert one(MASK) == 0x601c7ffa | 0xc00000


def audit(raw):
    name = "26B123" if sha256(raw).hexdigest() == REFERENCE else "26D5036l"
    emit = descriptor(name, raw[4096:])
    lane = Lane(raw, image(raw))
    log = []
    for base, size in ((0x40710000, 8192), (0x50000000, 4096), (0x50004000, 4096),
                       (0x50020000, 4096), (0xe000e000, 4096)):
        lane.cpu.mem_map(base, size, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    lane.cpu.hook_add(uc.UC_HOOK_MEM_WRITE | uc.UC_HOOK_MEM_READ,
                      lambda m, k, p, n, v, ctx: log.append((k, p, n)),
                      begin=0x40710000, end=0x40711fff)
    for h, w, split in ((36, 56, 20), (36, 56, 24), (40, 64, 22), (40, 64, 27)):
        desc = emit(h, w, TEST_VALUE)
        for bits, phase in product(range(16), POINTS):
            trial(lane, desc, h, w, split, bits, phase, log)
        # Test the numbers only. Does not alias two hardware address spaces.
        delta = SAVE-0x40000000-(STATS+2*h*w)
        assert delta == (64 if w == 56 else -1024)
    print(name, "320 transitions, 256 pending. Identical 8-word saves. Separate synthetic events.")


if __name__ == "__main__":
    main(audit)
