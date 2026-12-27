"""Check BLM vector 90 against the two public SPI transfer flag positions.

Only private Unicorn memory. Neither the SPI controller nor LEC is modelled.
The public labels refer to drivers/spi/spi-apple.c. They are not LEC names.
"""
from collections import Counter
from itertools import product
from j604_lec_packet_lanes import (
    BLM, CTRL, LEC, PORT, READ, SPI, WRITE, Lane, get, programs, run, uc,
)
from j604_lec_register_sources import TH

SETUP = {32822: 0x1064, 32818: 0x1060, 30830: 0xFA4}
IE = SPI+0x130
IF = SPI+0x134
MASKS = (0, 1, 2, 3, 0x10, 0x11, 0x12, 0x13)
# Also set all non-0/1/4 positions as a negative control.
FLAGS = MASKS+tuple(x | 0xFFFFFFEC for x in MASKS)


def test(o, start, phase, counts):
    m, w = o.cpu, o.put
    entry = o.mapper+0x1DC+8*phase
    slot = o.base+0x68A8
    irq, = get(m, o.base+0x66BC+4*16+12, "I")
    calls, slots = [], []
    m.hook_add(uc.UC_HOOK_CODE, lambda cpu, p, n, _: calls.append(p),
               begin=irq-1, end=irq-1)
    m.hook_add(uc.UC_HOOK_MEM_READ, lambda cpu, k, p, n, v, _: slots.append(get(cpu, p, "I")[0]),
               begin=slot, end=slot+3)
    m.ctl_flush_tb()
    for bits, word in product(range(16), range(2)):
        o.prepare(bits, 0, 20, word=word)
        o.events.clear()
        o.go(start)
        assert [v for k, p, n, v in o.events if k == WRITE and p == IE] == [0x10, 0x12, 0x13]
        w(entry, 3, 3)
        o.go(o.phase[phase])
        w(PORT+0x30, 1 << 12)
        o.interrupt(84)
        o.go(o.phase[phase])
        assert get(m, entry, "II") == (5, 4)
        assert get(m, slot, "I") == (irq,)
        assert get(m, IE, "I") == (0x13,)
        saved = [(a, bytes(m.mem_read(a, n))) for a, n in o.regions[:3]+o.regions[-1:]]
        ctx = m.context_save()
        for enabled, pending in product(MASKS, FLAGS):
            m.context_restore(ctx)
            for a, blob in saved:
                m.mem_write(a, blob)
            # The previous initialization enabled 0x13. Other masks are test
            # controls in RAM. Force the FIFO pair high independently.
            w(IE, enabled, pending, 0xFFFFFFFF, 0xFFFFFFFF)
            calls.clear()
            slots.clear()
            o.events.clear()
            o.interrupt(90)
            matching = enabled & pending & 3
            active = int(bool(matching))
            assert calls == [irq-1]*active
            assert slots == ([irq, 0] if matching == 3 else [irq]*active)
            assert get(m, entry, "II") == (5, 6 if active else 4)
            assert get(m, o.base+0x68A0, "B") == (1-active,)
            assert get(m, CTRL, "I")[0] & 60 == bits << 2
            assert o.events == [
                *[(READ, IE+4*i, 4, None) for i in range(4)],
                (WRITE, SPI+8, 4, 0x400023),
                (WRITE, IF, 4, 0x13),
                (WRITE, IF+8, 4, 0x30330),
                (WRITE, PORT+0x18, 4, 1 << 18),
            ]
            counts[matching] += 1


def audit(items):
    counts, n = Counter(), 0
    for name, ctrl, raw in items:
        if ctrl != LEC:
            continue
        b, = [b for _, _, sp, _, _, b in programs(name, ctrl, raw) if sp == BLM]
        start = SETUP[len(b)]
        sites = [p for p, _, op, arg in TH.disasm_lite(b[0x3D4:], 0x3D4)
                 if op == "bl" and arg == f"#{start:#x}"]
        assert len(sites) == 1
        for phase in (0, 1):
            o = Lane(raw, b)
            o.prepare(15, 0, 20)
            test(o, start, phase, counts)
        n += 1
    assert n == {1: 1, 21: 6, 22: 7}[len(items)]
    assert counts == {i: n*512*k for i, k in enumerate((9, 3, 3, 1))}
    print(n, "BLM inputs. Common flags 0, 1, 2, 3:", dict(counts))
    print(sum(counts.values())-counts[0], "single callbacks,", counts[0], "still waiting")


if __name__ == "__main__":
    run(audit, __doc__)
