"""J604 26D5036l. Compare host block headers, BCAL validity and LCD page choice.

Run with Python -B and the existing repository dependencies. Uses Lab's local
read-only firmware, framework and factory inputs. All request scheduling, BLM
state, address mappings, and LCD page contents are in private simulation RAM.
Only the sampled control word crosses to the separate LCD emulator. No display
or storage writes, physical timing, actual LUS row recovery or optical test.
"""
from argparse import Namespace
from itertools import product
import json
from struct import iter_unpack
import sys

from unicorn import UC_HOOK_MEM_WRITE
from unicorn.arm64_const import UC_ARM64_REG_X1

from j604_lec_lcd_step import DESC, LCD, OFFSETS, labels
from j604_lec_register_sources import sources
from j604_stopped_loader import Children, Cycle, Lab, LIMIT, OUT, REJECT, SIZE, WORD, ready
from j604_stopped_pack import BLM, SLOTS


class Capture(Cycle):
    """Observe the framework boundary using the same convention as stopped_wait."""

    def __init__(self, lab, record, phase):
        pipe, gain = ready(lab)
        super().__init__(lab, record, pipe, gain, phase)
        self.packets = []

    def stub(self, u, pc, size, data):
        key = u.reg_read(UC_ARM64_REG_X1)
        super().stub(u, pc, size, data)
        if pc == 0x35E40:
            self.packets.append((self.get(0x48050, 4), key, bytes(self.fw.header),
                                 tuple(self.fw.extra)))


def validity_writes(panel, action):
    """Keep both zero and one writes, even when the old and new flags agree."""
    flag = BLM + 0x1D0
    writes = []

    def watch(cpu, kind, addr, size, value, data):
        if addr <= flag < addr + size:
            writes.append((value >> (8 * (flag - addr))) & 255)

    hook = panel.cpu.hook_add(UC_HOOK_MEM_WRITE, watch, begin=BLM, end=BLM + 0x2FFFF)
    try:
        return action(), writes
    finally:
        panel.cpu.hook_del(hook)


def host(lab):
    records = Children(lab.cases).records()
    expected = {
        'normal_launch': (),
        'before_A': (True, True),
        'after_100': (False, True),
        'after_user_47': (False, False),
    }
    payloads, summary = {}, []
    for phase, accepted in expected.items():
        pair = []
        for key in 'AB':
            cycle = Capture(lab, records[key], phase)
            events, flags = validity_writes(cycle.panel, cycle.run)
            packets = cycle.packets
            assert [(s, k, len(h)) for s, k, h, _ in packets] == [
                event[1:] for event in events if event[0] == 'block']
            assert len(packets) == (173 if accepted else 169)
            assert not any(k in (54, 55) for _, k, _, _ in packets)
            positions = [i for i, (_, k, _, _) in enumerate(packets, 1) if k == 47]
            assert positions == ([1, 100] if accepted else [])
            assert len(cycle.prc.calls) == 146 and len(cycle.prc.live) == 72
            assert flags == [x for ok in accepted for x in ([0, 1] if ok else [0])]
            assert [r[1] for r in cycle.panel.receipts] == [
                0 if ok else REJECT for ok in accepted]
            if accepted:
                assert [r[0] for r in cycle.frames] == [2, 4]
                assert cycle.frames[0][1:] == lab.reference
                attachment = cycle.frames[-1][1:]
                assert payloads.setdefault(key, attachment) == attachment
                assert cycle.output == (key if accepted[-1] else None)
                assert cycle.panel.valid == accepted[-1]
            else:
                assert not cycle.frames and cycle.panel.valid and cycle.panel.current == 'A'
            pair.append(cycle)
        a, b = pair
        assert a.packets == b.packets and a.prc.calls == b.prc.calls
        changed = []
        if accepted and accepted[-1]:
            assert len(a.stats) == len(b.stats) == 35
            changed = [i for i, (x, y) in enumerate(zip(a.stats, b.stats, strict=True)) if x != y]
            assert changed == [0, 1]
        else:
            assert a.stats is b.stats is None
        summary.append(dict(phase=phase, blocks=len(a.packets), block47_positions=positions,
                            validity_writes=flags, changed_stats=changed if changed else None))
    (ha, a), (hb, b) = payloads['A'], payloads['B']
    assert ha == hb and len(ha) == 288
    assert len(a) == len(b) == 32768 and a[SIZE:] == b[SIZE:]
    changed = 0
    for x, y in zip(iter_unpack('<6h', a[:SIZE]), iter_unpack('<6h', b[:SIZE]), strict=True):
        assert x[:2] == y[:2] and y[2:] == (0, 0, 0, 0)
        changed += sum(v != 0 for v in x[2:])
    assert changed > 0
    return payloads, dict(pairs=summary, identical_headers_and_scalars=True,
                          identical_prc=True, host_blocks_54_55=0, changed_samples=changed)


def receiver(lab, payloads):
    # The selected group's synthetic completion flag is the sole LUS variable.
    # This does not submit LUS configuration or rows to a parser.
    rows = []
    for key, active, full in product('AB', (False, True), (0, 1)):
        panel = lab.new('A')
        if not active:
            panel.turn_off()
        group = panel.get(BLM + 0xB0, 'I')
        complete = BLM + 0x38E + 72 * group
        assert group == 0 and panel.get(complete, 'B') == 1
        panel.put(complete, full, 'B')
        status, writes = validity_writes(panel, lambda: panel.receive(*payloads[key]))
        assert panel.get(complete, 'B') == full
        assert writes == ([0] if active else [0, 1])
        assert status == (REJECT if active else 0) and panel.valid == (not active)
        if active:
            panel.turn_off()
        panel.start(False)
        trace = panel.static()
        ctrl = panel.get(OUT + WORD, 'I')
        limit = panel.get(OUT + LIMIT, 'I')
        writes = sum(pos in SLOTS for pos, _ in trace)
        assert ctrl == (0x11040 | (full << 20) | (0 if active else 0x3C))
        assert limit == (13860 if active else 20646)
        assert writes == (0 if active else 26208)
        assert panel.zones() == lab.zones['A' if active else key]
        rows.append(dict(table=key, active=active, synthetic_group_complete=full,
                         status=hex(status), control=hex(ctrl), limit=limit, zone_writes=writes))
    assert len(rows) == 8
    return rows


def lcd_choices(lab, rows):
    # Supply independent page labels and legal test lengths. Do not use factory rows.
    (_, _, raw), = sources(Namespace(staged=True, file=None))
    assert raw[4096:] == lab.d
    lcd = LCD(raw)
    refs = labels(1)
    limits = [i % 20 for i in range(130)]
    words = ([0xA49, DESC] + [v & 0xFFFFFFFF for v in refs]
             + [v >> 32 for v in refs] + limits)
    lcd.copy([(i * 4, v) for i, v in enumerate(words)])
    used = 0
    for case in rows:
        ctrl = int(case['control'], 16)
        for i, (axis, odd) in enumerate(OFFSETS):
            for j in range(10):
                for later in (ctrl, ctrl ^ (1 << 20)):
                    got = lcd.step(ctrl, axis + 2, j, odd, current=later)
                    expected = (i, limits[13 * j + i], refs[i])
                    assert got == (expected if case['synthetic_group_complete'] else 'off')
                    used += int(got != 'off')
    assert lcd.calls == 2080 and used == 1040
    return dict(version=lcd.name, steps=lcd.calls, selected=used, skipped=lcd.calls - used,
                gate=1, block=0, late_bit20_flip_in_half=True)


def audit():
    lab = Lab()
    payloads, host_results = host(lab)
    rows = receiver(lab, payloads)
    lcd = lcd_choices(lab, rows)
    return dict(host=host_results, receiver=rows, lcd=lcd, hardware_latch=None,
                real_lus_rows=None, photometry=None, dynamic_dimming=None)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
