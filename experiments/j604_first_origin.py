"""J604 26D5036l. What does the pre-gain "Already set" line establish?

Run selected DCP blocks on the same synthetic display as the gain reader.
Return values for the video interface and skipped callbacks are inputs.
The seeded timing byte is a counterfactual, not a measured power-on value.
No real device communication, saved calibration or exported logs.
"""
import json

import unicorn as uc

from bcal_boot_order_static import MAIN, cfg, mandatory, slot, start_iboot, verify
from bcal_validity_writers_static import Sources, width
from j604_bcal_gate import D, P, T1, THREAD
from j604_bcal_gate_outcomes import REJECT
from j604_first_gain_gate import Gain, Timed
from j604_first_pipe import BUS, S, TIME
from j604_first_replay import Pipe, normal
from j604_first_serial import BASE, SERVICE_OBJ
from j604_ucal_neutral import Children
from j604_ucal_panel import Lab, SIZE

FLAG, PLUG = D+0x60E4, D+0x60EA
VIDEO, TIMING, COLOR, STACK = (BASE+i for i in (0x3B00, 0x3C00, 0x3D00, 0x6000))
REGIONS = ((0x1E0000, 0x1E5F80), (0x1E6004, 0x1EF094), (0x1EF5A4, 0x1F1EA8),
           (0x27D214, 0x27F354), (0x27F390, 0x282C34), (0x283144, 0x29F998),
           (0x336DF0, 0x33744C))


def check(d):
    start_iboot(d)
    slot(d, MAIN, 0x878, 0x261A0C, 0x3012)
    verify(d, {
        0x27F4E8: 'ldar w8, [x8]', 0x27F4EC: 'cbnz w8, #0x27f734',
        0x27F4F0: 'ldr x0, [x19, #0x6120]', 0x27F504: 'ldr x8, [x16, #0x58]!',
        0x27F508: 'movk x16, #0x52fe, lsl #48', 0x27F50C: 'blraa x8, x16',
        0x27F510: 'cbz w0, #0x27f674', 0x27F5C4: 'bl #0x27f8e8',
        0x27F694: 'cbz w0, #0x27f70c', 0x27F914: 'strb w1, [x24, #0x14]',
        0x298110: 'bl #0x29871c', 0x29814C: 'tbnz w8, #0, #0x29821c',
        0x2981D0: 'bl #0x298260', 0x298778: 'bl #0x291af4',
        0x298784: 'stlr w9, [x8]', 0x298884: 'ldr x8, [x19, #0x6120]',
        0x2988A0: 'ldr x9, [x16, #0x58]!', 0x2988A4: 'movk x16, #0x52fe, lsl #48',
        0x2988A8: 'blraa x9, x16', 0x2988DC: 'bl #0x30938', 0x2988E8: 'stlr wzr, [x8]',
        0x298928: 'ldr x8, [x16, #0x878]', 0x261A0C: 'mov w0, wzr', 0x261A10: 'ret',
    })
    assert d[0x83A841:].startswith(b'Already set to timingID: %d colorID: %d. %dx%d link: %d\n\0')
    mandatory(cfg(d, 0x29871C, 0x298D24), 0x29871C, 0x2988DC, 0x298784, 0x2988A8)
    mandatory(cfg(d, 0x29871C, 0x298D24), 0x2988DC, 0x298D20, 0x2988E4, 0x2988E8)
    # Fixed displacements within seven regions. Report residual uncertainty:
    # e.g. aliases through subobjects or a dynamic index are not excluded.
    src = Sources(d, regions=REGIONS)
    assert [(p, i.op_str) for p, i in src.ins.items() if i.mnemonic == 'st2'] == [
        (0x29E47C, '{v0.2d, v1.2d}, [x13]')]
    stores = [(p, 32 if i.mnemonic == 'st2' else width(i), src.destination(i))
              for p, i in src.ins.items() if i.mnemonic.startswith('st')]
    bulk = list(src.bulk())+[(p, src.const(p, 'x2'), src.values(p, 'x0'))
                             for p, i in src.ins.items()
                             if i.mnemonic in ('bl', 'b') and i.op_str == '#0x583c']

    def fixed(q):
        return sorted((p, n) for p, n, bases in stores+bulk for b in bases
                      if n and not b.indexed and b.off <= q-D < b.off+n)

    zero = [(0x283F20, 112), (0x28E6E8, 112)]
    assert fixed(FLAG) == zero+[(p, 4) for p in (0x298554, 0x298784, 0x2988E8, 0x336FC0)]
    assert fixed(PLUG) == sorted(zero+[(0x284C08, 1)])
    assert fixed(TIME) == [(0x27F914, 1)]
    return dict(instructions=len(src.ins), stores=len(stores), bulk=len(bulk),
                indexed_stores=sum(any(b.indexed for b in bases) for _, _, bases in stores),
                unknown_lengths=sum(n is None for _, n, _ in bulk))


def prepare(m, d, seed):
    for p in (0x5000, 0x283000, 0x284000, 0x297000, 0x298000, 0x336000):
        if not any(a <= p <= b for a, b, _ in m.cpu.mem_regions()):
            m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            m.cpu.mem_write(p, d[p:p+4096])
    m.put(TIME, seed, 'B')
    m.put(FLAG, 1, 'I')
    m.go(0x336FC0, 0x336FC4, x25=D+0x5A84)
    assert m.get(FLAG, 'I') == 0
    m.put(FLAG, 1, 'I')
    m.go(0x28E69C, 0x28E6A8, x19=D)
    m.go(0x28E6E8, 0x28E6EC, sp=STACK)
    assert m.get(FLAG, 'I') == 0
    m.put(FLAG, 1, 'I')
    m.go(0x28321C, 0x283244, x19=D, x23=D+0x472C, x24=D+0x6B80, x25=D+0x59F6, sp=STACK)
    m.go(0x283F14, 0x283F24, x19=D, sp=STACK)
    assert m.get(D+0x4734, 'I') == 1 and m.get(FLAG, 'I') == 0 and m.get(TIME, 'B') == seed
    m.put(D+0x6120, VIDEO)
    m.put(TIMING+0x18, TIMING)
    m.put(COLOR+0x18, COLOR)
    m.go(0x27F490, 0x27F4F0, x0=SERVICE_OBJ, x1=0, sp=STACK)
    assert m.reg(19) == D and not m.reg(8)


def same_mode(m, gain, mode=(TIMING, COLOR, 1)):
    m.go(0x284C00, 0x284C10, x20=D+0x5A84, x22=VIDEO)
    assert m.get(PLUG, 'B') == 1 and m.get(D+0x4775, 'B') == 0
    # Assume the outer mode request reached the gate, the wait completed
    # and both providers supplied existing version-matched mode objects.
    m.put(THREAD, T1)
    m.go(0x29809C, 0x298778, x19=D, x22=1, x21=2, x20=0, sp=STACK)
    m.go(0x29877C, 0x298798)
    assert m.get(FLAG, 'I') == 1
    m.go(0x2987A8, 0x2987C0, x0=mode[0])
    m.go(0x2987D0, 0x2987F0, x0=mode[1])
    m.go(0x298800, 0x29881C, x0=1)
    m.go(0x29882C, 0x298848, x0=2)
    m.go(0x298858, 0x29886C, x0=3024)
    m.go(0x298874, 0x29887C)
    m.go(0x298884, 0x29889C, x0=1964)
    assert m.reg(0) == VIDEO
    m.go(0x2988AC, 0x2988DC, x0=mode[2])
    args = [m.get(STACK-0xA0+8*i) for i in range(5)]
    assert m.reg(2) == 11984 and args == [2, 1, 3024, 1964, 1]

    def other_worker(flag):
        assert m.state() == (T1, 1) and m.get(FLAG, 'I') == flag
        ctx = m.cpu.context_save()
        gain.access(blocked=True)
        assert not gain.actions
        m.cpu.context_restore(ctx)
        m.put(THREAD, T1)

    other_worker(1)
    m.go(0x2988E0, 0x2988EC)
    assert m.get(STACK+15, 'B') == 1
    other_worker(0)
    # Omit the display callback. MAIN+0x878 returns zero for this table.
    m.go(0x29893C, 0x29821C, x0=0)
    assert m.state() == (0, 0) and m.get(FLAG, 'I') == 0 and m.reg(8) == 1
    return args


def trial(lab, raw, seed, first_link):
    pipe = Pipe(lab)
    m, gain = pipe.m, Gain(lab, pipe)
    prepare(m, lab.d, seed)
    row = dict(synthetic_timing_seed=seed, early_link=first_link)
    if first_link:
        m.go(0x27F510, 0x27F528, x0=1)
        m.go(0x27F52C, 0x27F550, x0=1)
        m.go(0x27F5BC, 0x27F5C4)
        assert (m.reg(0), m.reg(1)) == (D, 1)
        pipe.open()
    else:
        # Both early link calls return zero. Later mode providers are
        # deliberately identical to those of the normal open.
        m.go(0x27F510, 0x27F674, x0=0)
        m.go(0x27F694, 0x27F718, x0=0)
        m.go(0x27F71C, 0x27F750, x0=0)
        assert not m.reg(0) and m.get(TIME, 'B') == seed
        if not seed:
            m.put(P+0x3EB0, 2, 'I')
            m.put(P+0x3EB4, 4, 'I')
            m.go(0x30B674, 0x30B6A8, x0=P, x1=BUS, sp=S, lr=0x303940)
            m.go(0x2960F0, 0x2960FC)
            m.go(0x30B6C0, 0x30B6FC)
            assert m.reg(2) == 12947 and not m.get(P+0x3F61, 'B')
            return dict(**row, diagnostic=12947, matches_deferral=False)
        normal(m)
    args = same_mode(m, gain)
    assert m.get(TIME, 'B') == 1 and m.active() == bool(first_link)
    r = Timed(lab, gain, pipe, 'after')
    assert r.query(raw, padded=True) == 'replayed'
    assert r.seen == [REJECT if first_link else 0] and r.unlocked == ['size', 'body']
    assert gain.actions == [(k, first_link) for k in ('get', 'set', 'get')]
    n = 0 if first_link else SIZE
    assert m.receipts == [('B', r.seen[0], n, n)] and m.output == 'A'
    assert m.valid == (not first_link)
    return dict(**row, matches_deferral=True, log11984=args, timing=m.get(TIME, 'B'),
                blocked_at_flag=[1, 0], active_at_gain=gain.actions[0][1],
                status47=hex(r.seen[0]), zone_bytes=n, packed=m.output)


def audit():
    lab = Lab()
    scan = check(lab.d)
    raw = Children(lab.cases).records()['B']
    rows = [trial(lab, raw, seed, link) for seed in (0, 1) for link in (1, 0)]
    return dict(scan=scan, offline=rows)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
