"""Known ways to clear activity after a regular BLM start on J604 26D5036l.

Check staged code, emulate DCP-only timing decisions and optionally classify
retained log markers. Off-handshake messages and waits are simulated. This
does not prove that every log message was forwarded or retained.
"""
from collections import Counter, defaultdict
import json
import sys

from bcal_boot_order_static import DCP_PARTS, calls, cfg, mandatory, reachable, verify
from bcal_isolation import put
from bcal_lifetimes_static import module_lifetime, timings
from bcal_receipt_conditions_static import Sources, active_sources, intersect
from j604_bcal_gate import D, image
from j604_bcal_gate_tail import BLM, BUS, S, Tail
from j604_first_latch import ACTIVE

ACK = ACTIVE+1
MSG = D+0x37000
TIMEOUT = 'Couldnt shut down blm correctly. Bailing'
MARKS = {
    '[DCP:ck_PCC2DBlm_v5.cpp:4969] Quiescing callback': 'ack',
    '[DCP:ck_PCC2DBlm_v5.cpp:4941] '+TIMEOUT: 'timeout',
}


def check(d):
    timings(d)
    module_lifetime(d)
    src = Sources(d)
    stores = list(src.stores())
    assert active_sources(d, src, stores) == ['0x2cb328', '0x2cf020', '0x2d8494']
    hits = [(pc, n, b.off) for pc, n, bases in stores+list(src.bulk()) for b in bases
            if b.kind == 'in' and b.reg == 'x0' and intersect(0xC1, 0xC2, b, n)]
    assert hits == [(0x2CA64C, 1, 0xC1), (0x2CA8BC, 1, 0xC1), (0x2D84A4, 2, 0xC1)]
    assert d.startswith(TIMEOUT.encode(), 0x83EC19)
    assert d.startswith(b'hard_power_state %d fTimingsUpdatePowerState %d fControllerPowerState', 0x83889E)
    verify(d, {
        0x2CA648: 'bl #0x30938', 0x2CA64C: 'strb w19, [x20, #0xc1]',
        0x2D84A4: 'sturh wzr, [x19, #0xc1]', 0x2CA8BC: 'strb wzr, [x19, #0xc1]',
        0x2CA70C: 'ldrb w8, [x19, #0xc1]', 0x2CA710: 'tbnz w8, #0, #0x2ca744',
        0x2CA718: 'bl #0x2d580', 0x2CA720: 'b.ne #0x2ca70c',
        0x2CA73C: 'mov w2, #0x134d', 0x2CA740: 'bl #0x30938',
        0x2CA75C: 'mov w2, wzr', 0x2CA760: 'bl #0x2cb150',
        0x28FB00: 'add x3, x3, #0x89e', 0x28FB08: 'mov w2, #0x14a0',
        0x28FB1C: 'bl #0x30938', 0x2902F4: 'blraa x8, x16',
    })
    off = cfg(d, 0x2CA6A4, 0x2CB150)
    mandatory(off, 0x2CA6A4, 0x2CA760, 0x2CA70C, 0x2CA710, 0x2CA744)
    no_ack = {p: set(links) for p, links in off.items()}
    no_ack[0x2CA710].remove(0x2CA744)
    mandatory(no_ack, 0x2CA70C, 0x2CA760, 0x2CA718, 0x2CA740)
    assert not reachable(off, 0x2CA8BC, 0x2CA760)
    # did_power_on can also clear activity without a stop callback.
    _, tags = calls(d, DCP_PARTS, (), (0xC1AA, 0x5B9F))
    assert tags[0xC1AA] == [0x28393C, 0x2902F0]
    assert tags[0x5B9F] == [0x3238D4, 0x326C1C]
    mandatory(cfg(d, 0x28F218, 0x291AF4), 0x28F218, 0x2902F4, 0x28FB1C)


def shutdown(m, after, skip):
    assert m.get(ACTIVE, 'B') == 1
    m.put(BLM+0x27F7E, int(skip), 'B')
    m.put(ACK, 1, 'B')
    m.go(0x2CA888, 0x2CA8C0, x0=0, x19=BLM)
    assert m.get(ACK, 'B') == 0
    waits, marks = 0, []
    m.go(0x2CA708, 0x2CA70C, x19=BLM, x21=BUS, sp=S)
    while True:
        if waits == after:
            context = m.cpu.context_save()
            put(m.cpu, MSG+8, 'III', 17, 15, 0)
            m.go(0x2CA600, 0x2CA648, x0=BLM, x1=MSG, sp=S-0x4000)
            assert (m.reg(2), m.reg(3)) == (4969, 0x83EC44)
            marks.append('ack')
            m.go(0x2CA64C, 0x2CA694)
            m.cpu.context_restore(context)
        if waits == 40:
            # The last wait already took the fall-through path. A late
            # callback can coexist with a timeout diagnostic.
            m.go(0x2CA724, 0x2CA740)
            assert (m.reg(2), m.reg(3)) == (4941, 0x83EC19)
            marks.append('timeout')
            break
        if m.get(ACK, 'B'):
            m.go(0x2CA70C, 0x2CA744)
            break
        m.go(0x2CA70C, 0x2CA718)
        assert m.reg(0) == 1000
        waits += 1
        m.go(0x2CA71C, 0x2CA724 if waits == 40 else 0x2CA70C)
        assert m.reg(20) == 40-waits and m.get(ACTIVE, 'B') == 1
    m.go(0x2CA744, 0x2CA750)
    m.go(0x2CA754, 0x2CB32C if skip else 0x2CB21C)
    assert m.get(ACTIVE, 'B') == 1
    if not skip:
        # Assume normal return of the already tested mailbox tail.
        m.go(0x2CB324, 0x2CB32C)
    assert m.get(ACTIVE, 'B') == int(skip)
    expected = (['ack'] if after is not None else [])+(['timeout'] if waits == 40 else [])
    assert marks == expected and waits == (40 if after is None else after)
    return tuple(marks)


def classify(rows):
    from j604_cold_observe import collect, images, ms_per_tick, session
    from j604_first_history import dcp
    scale, ids = ms_per_tick(), images()
    markers = defaultdict(set)
    for r in rows:
        if not (msg := dcp(r)):
            continue
        k = MARKS.get(msg)
        if msg.startswith('[DCP:nifiedPipeline.cpp:5280] hard_power_state '):
            k = 'power'
        if msg.startswith('[DCP:ck_PCC2DBlm_v5.cpp:') and ('blm firmware disable' in msg.lower()
                or 'while display is on' in msg or 'failed with' in msg):
            k = 'mode_or_error'
        if k:
            markers[r['bootUUID']].add((r['machTimestamp'], k))
    reference, control = [], []
    for boot, group in collect(rows, ids, scale).items():
        if not session(group, ids[0], scale):
            continue
        start = min(t for t, k, *_ in group if k == 'attach')
        gains = sorted(t for t, k, *_ in group if k == 'gain_object')
        before = Counter(k for t, k in markers[boot] if start <= t <= gains[0])
        assert not before
        reference.append(sum(before.values()))
        later = sorted((t, k) for t, k in markers[boot] if t > gains[0])
        if any(k == 'ack' for t, k in later):
            assert later[0][1] == 'power' and later[1][1] == 'ack'
            assert later[0][0] > gains[1]
            control = [dict(Counter(k for t, k in later))]
    assert len(reference) == 3 and len(control) == 1
    assert control[0]['ack'] == 4 and control[0].get('timeout', 0) == 0
    return dict(pre_gain_markers=reference, later_matched_boot=control[0])


def audit(paths=()):
    d = image()
    check(d)
    outcomes = Counter()
    for skip in (False, True):
        m = Tail(d)
        for after in [*range(41), None]:
            m.put(ACTIVE, 1, 'B')
            marks = shutdown(m, after, skip)
            outcomes['+'.join(marks)] += 1
    assert outcomes == {'ack': 80, 'ack+timeout': 2, 'timeout': 2}
    result = dict(simulated_cases=sum(outcomes.values()), marks=dict(outcomes))
    if paths:
        from j604_cold_observe import read_log
        result.update(classify(list(read_log(paths))))
    return result


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(sys.argv[1:]), indent=2))
