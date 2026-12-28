"""J604 26D5036l. Does the first read protect the later BCAL receiver?

One synthetic DCP display, pipeline, user-gain object and BLM per case.
Assume an existing valid, prepacked factory table. Follow selected mode,
timing, block 100 and block 47 instructions. Substitute anonymous RAM for
the bus, host service replies and peripheral work. No device I/O.
"""
import json
import struct

import unicorn as uc
from unicorn.arm64_const import UC_ARM64_REG_PC

from j604_bcal_gate_outcomes import REJECT
from j604_first_pipe import (ACTIVE, BLM, BUS, P, RAM, S, USER, configuration, controller,
                             created, map_pages, target, timings)
from j604_loader_power import CTRL, LIMIT, OUT
from j604_ucal_neutral import Children
from j604_ucal_panel import Lab, SIZE, expected_blocks
from j604_ucal_restore import DSP, Gain, P as GAIN_PIPE, Restore


class PipeGain(Gain):
    # Keep scratch pushes outside even the padding guarded by the PRC test.
    stack = S+0x8000

    def __init__(self, m):
        # Reuse the FW read/write handlers. The standalone Gain fixture's
        # default address is inside the BLM on this larger shared layout.
        assert P == GAIN_PIPE and DSP == S and USER+0x1000 < BLM
        assert self.stack-0x1000 > BLM+0x30000
        self.s, self.buf = m, USER+0x800
        m.go(0x3237C8, 0x3237F4, x0=USER, x19=P)
        m.go(0x323810, 0x323814)
        m.go(0x32387C, 0x323888)
        assert m.get(P+0x1C8) == USER and m.get(USER+8) == P and m.get(USER+0x18) == 1


def normal(m, on_pending=None):
    assert target(m) and m.get(P+0x3F61, 'B') == 1
    m.go(0x30BA04, 0x30BA28)
    caller = m.cpu.context_save()
    if on_pending:
        on_pending()
        m.cpu.context_restore(caller)
    # Deferred request handled while the caller waits. Model successful
    # APT and other callbacks. Follow both intermediate mode stores.
    m.go(0x30F4AC, 0x30F52C, x0=P, x1=BUS, sp=S-0x200)
    assert m.reg(2) == 12981 and m.reg(21) == 4 and m.get(P+0x3EB8, 'i') == -1
    m.go(0x30F54C, 0x30BBA0)
    m.go(0x30BBA4, 0x30BD78)
    m.go(0x30BD8C, 0x30C408)
    assert m.reg(8) == 0x21 and m.reg(26) == 1
    m.go(0x30C408, 0x30BD78)
    assert m.get(P+0x3EB0, 'I') == 1 and m.get(BUS+8, 'I') == 1 << 24
    m.go(0x30BD8C, 0x30BE04)
    assert m.reg(8) == 0x14 and m.reg(26) == 4
    m.go(0x30BE64, 0x30BE8C)
    assert m.get(BUS+8, 'I') == 0
    m.go(0x30C71C, 0x30C728)
    m.cpu.context_restore(caller)
    m.go(0x30BA4C, 0x30BAD4)
    m.go(0x30BAD8, 0x30BAE0)
    assert m.get(P+0x3EB0, 'I') == 4 and m.get(P+0x3F61, 'B') == 0


class Pipe:
    def __init__(self, lab):
        m = self.m = lab.new('A')
        map_pages(m, lab.d)
        for a in (0x30C000, 0x30F000, 0x323000):
            m.cpu.mem_map(a, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            m.cpu.mem_write(a, lab.d[a:a+4096])
        # Leave the PRC fixture's own anonymous allocation unmapped here.
        for a, n in ((RAM+0x40000, 0x10000), (RAM+0x6B4000, 4096),
                     (RAM+0x7A4000, 4096), (RAM+0x824000, 4096), (RAM+0x840000, 4096)):
            m.cpu.mem_map(a, n, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        self.trace = []
        for addr in (ACTIVE, BLM+0x1D0, USER+0x1C, P+0x3EB0):
            m.cpu.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, self.touch,
                           addr, begin=addr, end=addr)
        assert created(m, 0, 0)
        controller(m)
        self.config = configuration(m, 1, 0, 0)
        self.gain = PipeGain(m)
        assert not m.active() and m.valid and m.mask() == 0 and m.zones() == lab.zones['A']
        self.at_delivery = None

    def touch(self, cpu, kind, addr, size, value, key):
        pc = cpu.reg_read(UC_ARM64_REG_PC)
        if kind == uc.UC_MEM_READ:
            if pc not in (0x32CB18, 0x2D7C5C):
                return
            value = int.from_bytes(cpu.mem_read(addr, size), 'little')
        self.trace.append((pc, key, value, self.m.get(ACTIVE, 'B')))

    def open(self):
        m = self.m
        assert not m.active()
        sequence = timings(m, *self.config, changed=False, video=False)
        assert sequence == ['mode1', 'imem', 'dmem', 'mode2', 'active']
        normal(m)
        assert [v for pc, _, v, _ in self.trace if pc == 0x30C71C] == [1, 4]
        assert m.active()

    def receive(self, header, attachment):
        if self.at_delivery:
            self.at_delivery()
        return self.m.receive(header, attachment)


def run(lab, records, schedule, key):
    pipe = Pipe(lab)
    m, gain = pipe.m, pipe.gain
    raw = None if schedule == 'empty' else records[key]
    if schedule in ('normal', 'empty', 'cached', 'stop_before_receipt'):
        pipe.open()
    if schedule == 'cached':
        gain.write(struct.pack('<f', 1))
    if schedule == 'start_before_receipt':
        pipe.at_delivery = pipe.open
    if schedule == 'stop_before_receipt':
        pipe.at_delivery = m.turn_off
    if schedule == 'defer_pack':
        assert len(m.static()) == 9871 and not m.mask() and m.output == 'A'
    before = len(pipe.trace)
    first = Restore(lab, gain, pipe)
    route = first.query(raw, padded=True)
    rows = pipe.trace[before:]
    query = [row for row in rows if row[0] == 0x32CB18][0]
    check = [row for row in rows if row[0] == 0x2D7C5C]
    assert query[1:3] == (USER+0x1C, 0x3F800000 if schedule == 'cached' else 0)
    assert query[3] == (schedule in ('normal', 'empty', 'cached', 'stop_before_receipt'))
    assert m.state() == (0, 0) and m.output == 'A' and m.zones() == lab.zones['A']
    if route == 'replayed':
        assert first.events == [('block', k) for k in expected_blocks(key, False, True)]
        assert first.aggregate == [1] and first.reads == ['size', 'allocated', 'body', 'closed']
        assert [v for pc, _, v, _ in rows if pc == 0x32CAA8] == [0x3F800000]
        if key:
            assert len(raw) == 137720 and len(first.data) == 139264
            assert first.frames[0][1][:SIZE] == lab.cases.pair[key][255:-1]
            active = int(schedule in ('normal', 'start_before_receipt'))
            assert check == [(0x2D7C5C, ACTIVE, active, active)]
            assert [pc for pc, _, _, _ in rows if pc in (0x32CAA8, 0x2D7C5C, 0x2D7C68)] == [
                0x32CAA8, 0x2D7C5C, 0x2D7C68]
            assert [v for _, a, v, _ in rows if a == BLM+0x1D0] == ([0] if active else [0, 1])
            amount = 0 if active else SIZE
            assert first.seen == [REJECT if active else 0]
            assert first.per_block == [1]*74+[1-active]
            assert m.receipts == [(key, first.seen[0], amount, amount)]
            assert m.valid == (not active) and m.current == ('A' if active else key)
        else:
            assert len(raw) == 113284 and first.per_block == [1]*74
    else:
        assert route == {'empty': 'absent', 'cached': 'direct'}[schedule]
        assert first.reads == (['size', 'closed'] if raw is None else [])
        assert not first.events and not first.aggregate
    if not key or route != 'replayed':
        assert not check and not first.seen and not m.receipts and m.valid and m.current == 'A'
    on_first = m.output
    if schedule in ('early', 'defer_pack'):
        assert m.mask() == 2 and m.valid and not m.active()
        if schedule == 'early':
            packed = m.static()
        pipe.open()
        assert not m.step(0x2D82E4)
        on_first = m.output
        if schedule == 'defer_pack':
            assert m.mask() == 2 and m.output == 'A' and m.zones() == lab.zones['A']
            packed = m.static()  # explicitly schedule a pass; no claim it will happen
        assert len(packed) == 36245 and m.mask() == 0 and m.output == key
        assert m.zones() == lab.zones[key]
        m.check_controls()
    if m.active():
        m.turn_off()
    receipts = list(m.receipts)
    # A later query while actually stopped. The gain object persists here.
    second = Restore(lab, gain, pipe)
    retry = second.query(raw, padded=True)
    assert retry == ('absent' if raw is None else 'direct') and not second.events
    if retry == 'direct':
        assert not second.reads
    assert m.receipts == receipts and not m.active()
    m.start(False)
    writes = m.static()
    m.check_controls()
    assert len(writes) == (48012 if m.valid else 21639)
    assert m.get(OUT+LIMIT, 'I') == (20646 if m.valid else 13860)
    assert m.zones() == lab.zones[m.current if m.valid else 'A']
    assert m.valid == (not first.seen or first.seen == [0])
    return dict(query=query[3], receipt=check[0][2] if check else None, route=route,
                valid=m.valid, first_bank=on_first, retry=retry,
                next_packed=m.output if m.valid else None), writes, m.get(OUT+CTRL, 'I')


def audit():
    lab = Lab()
    records = Children(lab.cases).records()
    summary = {}
    for schedule, keys in [('empty', (None,)), ('cached', ('B',)), ('normal', (None, 'A', 'B')),
                           ('start_before_receipt', 'AB'), ('early', 'AB'), ('defer_pack', 'AB'),
                           ('stop_before_receipt', 'AB')]:
        runs = {k: run(lab, records, schedule, k) for k in keys}
        if 'A' in runs:
            (_, a, ctrl_a), (_, b, ctrl_b) = runs['A'], runs['B']
            assert ctrl_a == ctrl_b and [p for p, _ in a] == [p for p, _ in b]
            changed = sum(x != y for x, y in zip(a, b, strict=True))
            assert changed == (4032 if runs['B'][0]['valid'] else 0)
        for k, (out, _, _) in runs.items():
            summary[schedule+('_'+k if k else '')] = out
    assert len(summary) == 13
    return summary


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
