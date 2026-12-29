"""J604 26D5036l. Replay the first factory 47 alongside the loader's off.

Supply thread schedules, link delivery, memory services and stop completion.
No live ports, snapshots, panel data, driver calls or power changes.
"""
import json

import unicorn.arm64_const as arm

import j604_macos_exit_window_host as host
import j604_macos_exit_window_loader as loader
import j604_macos_exit_window_send as send
import j604_macos_exit_window_receive as receive
import j604_bcal_gate_preflight as pre
from j604_bcal_gate import D, M, G, L, THREAD, T1, T2, POWER, image
from j604_bcal_gate_preflight import (
    REG, ENTRY, DESC, ATTACH, ACCOUNT, REGION, MAP_LOCK, SIZE, RAM, BLM,
)
from j604_stopped_host import SHADOW, SERVICE, LINK

OFF, TABLE = 'A535', 'A491'
ACTIVE, VALID, WORK = BLM+0xC0, BLM+0x1D0, BLM+0xF9C


def synthetic():
    # The original transport fixture has a zero denominator and constant
    # arrays. Give the parser a nonzero scale and three ascending arrays
    # so the same first block also passes the idle receiver's checks.
    raw = bytearray(loader.make_data())
    raw[26] = 1
    for offset, n in ((36, 12), (60, 12), (84, 5)):
        for j in range(n):
            raw[offset+2*j] = j+1
    return bytes(raw)


def off(m):
    m.dispatch()
    m.go(0x9B27044, 0x9B2705C)
    assert m.reg(0) == LINK and not m.reg(6)
    m.go(0xAE8689C, 0xAE86644)
    m.go(0xAE86648, 0xAE86658)
    m.go(0xAE8665C, 0xAE866B8)
    m.go(0xAE868DC, 0xAE86930)
    assert (m.reg(8), m.reg(0), m.reg(1)) == (0x9B26FB8, host.AP, 1)
    m.go(0x9B26FB8, 0x9B26FC8)
    assert m.power('off_link', 1)
    m.go(0xAE86934, 0xAE8694C)


def outbound(d, k, code, v, schedule, *, replay=None):
    m = host.QueueHost(k)
    fw = loader.Framework(v, analytics=True)
    link = send.make(d, k)
    payload, packets, pending, sent = {}, {}, {}, []

    def transmit(tag):
        send.wait(link, packets[tag][0], pending.pop(tag))
        sent.append(tag)

    def submit(tag, header=None):
        if tag == OFF:
            off(m)
        else:
            m.touched.clear()
            try:
                m.request('write', header)
            except host.AtTransport:
                pass
            else:
                raise AssertionError('Expected A491 at the link boundary')
            assert m.trace[-1] == ('rpc', TABLE, 47) and not m.touched
            if schedule == 'link':
                ctx = m.cpu.context_save()
                submit(OFF)
                m.cpu.context_restore(ctx)
        assert m.reg(0) == SERVICE and m.reg(1) == int.from_bytes(tag.encode(), 'big')
        assert (m.reg(3), m.reg(5)) == send.TAGS[tag][:2]
        payload[tag] = bytes(m.cpu.mem_read(m.reg(2), m.reg(3)))
        i = len(packets)
        pending[tag], packet = send.begin(link, i, tag, payload[tag])
        packets[tag] = (i, *packet)
        if schedule != 'paused' or tag != OFF:
            transmit(tag)

    def observe(step, q):
        if step == 'power':
            fw.check('power', 0, 0)
            m.enqueue()
        if step == schedule or (step == 'half_copy' and schedule == 'paused'):
            submit(OFF)
        if step == 'block':
            fw.check('block', 47, 0, q.header)
            submit(TABLE, q.header)
            if schedule == 'late':
                assert m.get(host.PENDING, 'I') == 1
                submit(OFF)
            if schedule == 'paused':
                transmit(OFF)

    if replay is None:
        q = loader.First(code, observe=observe, data=synthetic())
        q.run()
    else:
        q = replay(observe)
    assert fw.calls[-2:] == [('power', 0), ('block', 47, 288)]
    assert m.get(host.COUNT, 'I') == 4 and not m.get(host.PENDING, 'I')
    assert all(link.get(send.slot(i)+0x60, 'I') == 1 for i in (0, 1)) and not pending
    assert payload[OFF][:13] == bytes(13) and payload[TABLE][0x54:0x174] == q.header
    assert sent == ([TABLE, OFF] if schedule in ('late', 'paused') else [OFF, TABLE])
    for tag, (i, _, _) in packets.items():
        data = bytes(link.cpu.mem_read(link.get(send.slot(i)+8)+12, len(payload[tag])))
        assert data == payload[tag]
    return q, payload, packets, sent


def deliver(m, payload):
    assert m.reg(0) == receive.RPC and m.reg(3) == len(payload)
    m.cpu.mem_write(m.reg(2), payload)
    m.put(0xB33050+48*m.get(m.reg(0)+0x38, 'I'), D+16)


def power_gate(m):
    assert m.get(THREAD) == T1
    m.go(0x1F26A8, 0x1EDD34)
    assert m.reg(0) == D and not m.reg(1) and not m.reg(2)
    # Mirror the checked clock table, supply a synthetic counter read.
    m.put(0x8A7DD0, D+0x67000)
    m.put(D+0x67018, 0x1D124)
    m.go(0x1EDD34, 0x1EDD5C)
    assert (m.reg(0), m.reg(9), m.reg(25)) == (0x8A7DD0, 0x1D124, D)
    m.go(0x1D128, 0x1D13C, x8=1)
    assert m.reg(0) == 1
    m.go(0x1EDD60, 0x1EDDD4)
    assert m.reg(20) == L+8 and m.reg(25) == L and m.state() == (T1, 1)
    return m.cpu.context_save()


def lookup(m, q, other=None):
    assert m.get(THREAD) == T2
    m.go(0x1F5B58, 0x1F5CE4)
    m.go(0x1F5CF4, 0x1F5D10)
    assert [m.reg(i) for i in (0, 2, 3, 5, 7)] == [D, 47, 0, 0, 288]
    header, aux = m.reg(6), m.reg(4)
    assert aux == header-0x44
    assert bytes(m.cpu.mem_read(header, 288)) == q.header
    sp = m.cpu.reg_read(arm.UC_ARM64_REG_SP)
    assert (m.get(sp), m.get(sp+8, 'I'), m.get(sp+12, 'B')) == (SHADOW, SIZE, 1)
    m.cpu.mem_write(RAM, q.attachment)
    # Use the same synthetic handle on both sides. Resolve the display
    # method by the slot checked in pre.check and supply successful allocs.
    m.go(0x2972CC, 0x1DC880)
    assert (m.reg(0), m.reg(1), m.reg(2)) == (M, 47, 1)
    if other is not None:
        m.go(0x1DC880, 0x27D43C)
        assert m.reg(0) == REG+8 and m.owner(REG) == (other, 1)
        assert m.get(ENTRY+8, 'I') == 2 and m.state() == (0, 0)
        return
    m.go(0x1DC880, 0x1DC96C)
    assert m.owner(REG) == (T2, 1)
    m.virtual(0x1DC96C, 0x2D7608, 0x1DC9E4)
    m.virtual(0x1DC9E4, 0x204C58, 0x1DCA7C)
    assert m.owner(REG) == (0, 0) and m.get(ENTRY+8, 'I') == 3
    assert (m.reg(0), m.reg(1), m.reg(2)) == (SHADOW, SIZE, 1)
    m.go(0x1DCA7C, 0x257DD8)
    m.go(0x257DDC, 0x1DCAB8, x0=DESC)
    assert m.reg(0) == DESC+0x30
    m.virtual(0x1DCAB8, 0x257730, 0x2577D4)
    m.go(0x2577D8, 0x25726C, x0=ATTACH)
    m.virtual(0x25726C, 0x2574A8, 0x2572F8)
    assert m.owner(ACCOUNT) == (0, 0) and m.get(0xB30C40, 'I') == 1
    assert (m.reg(0), m.reg(1), m.reg(3)) == (SHADOW, SIZE, 0x11B)
    m.go(0x2572F8, 0x2F578)
    assert m.get(MAP_LOCK) == T2 and m.reg(0) == RAM >> 12
    m.put(m.reg(1), SHADOW)
    m.go(0x2F57C, 0x25779C, x0=0x11B)
    assert not m.get(MAP_LOCK) and m.get(REGION+0x10) == 1
    m.virtual(0x25779C, 0x204C58, 0x1DCAE0)
    m.virtual(0x1DCAE0, 0x257498, 0x1DCB04)
    m.virtual(0x1DCB04, 0x257488, 0x1DCC50)
    assert (m.reg(1), m.reg(2), m.reg(3)) == (ENTRY, RAM, SIZE)
    assert m.reg(9) & 0xFFFFFFFF == 0x1DCDF4
    m.go(0x1DCDF4, 0x1DCE30)
    assert m.reg(10) & 0xFFFFFFFF == 0x2D77F4
    assert [m.reg(i) for i in range(8)] == [ENTRY, header, 288, aux, 0, G, RAM, SIZE]


def table_gate(m, active):
    assert m.get(THREAD) == T2 and m.state() == (0, 0)
    old = m.cpu.mem_read(WORK, 12*2016)
    m.go(0x2D77F4, 0x2D7C60)
    assert m.state() == (T2, 1) and m.reg(9) == active
    assert (m.reg(0), m.reg(4), m.reg(5)) == (BLM, RAM, SIZE)
    m.cpu.emu_start(0x2D7C60, 0x2D790C, count=100000)
    assert m.cpu.reg_read(arm.UC_ARM64_REG_PC) == 0x2D790C and m.state() == (T2, 1)
    m.go(0x2D790C, 0x2D7894)
    assert m.state() == (0, 0)
    assert m.reg(0) == (0x8000000B if active else 0)
    assert m.get(VALID, 'B') == 1-active
    assert m.cpu.mem_read(WORK, 12*2016) == (old if active else m.cpu.mem_read(RAM, 12*2016))
    return 'rejected' if active else 'accepted'


def second(m, packets, payload, tag):
    # Force a change of worker. Leave the first one's registers saved and
    # its lane held. This control does not predict the time of a switch.
    m.go(0x2D488, 0x2D4D4)
    m.go(0x1D260, 0x1D2C4)
    receive.worker(m, packets, tag, receive.BG-0x3000)
    deliver(m, payload[tag])


def stop(m, saved, skip):
    m.cpu.context_restore(saved)
    m.put(THREAD, T1)
    assert m.state() == (T1, 1)
    # Separate conditional control. Assume the off path reaches this step
    # without releasing the display and supply success for hardware work.
    m.put(BLM+0x27F7E, int(skip), 'B')
    m.go(0x2CB168, 0x2CB32C if skip else 0x2CB21C, x0=BLM, x2=0, sp=D+0x6F000)
    if not skip:
        m.go(0x2CB324, 0x2CB32C)
    assert m.get(ACTIVE, 'B') == int(skip)
    m.leave(POWER, T1, saved)
    assert m.state() == (0, 0)


def result(out, d, *, skip=False, registry_busy=False):
    q, payload, packets, sent = out
    m, first = receive.batch(d, packets, sent)
    assert first == sent[0]
    m.put(ACTIVE, 1, 'B')
    m.put(VALID, 1, 'B')
    m.put(BLM+0x2485C, 36, 'I')
    m.put(BLM+0x24860, 56, 'I')
    deliver(m, payload[first])
    if first == TABLE:
        if registry_busy:
            # Preserve the A491 worker and give an independent owner the
            # registry. Stop before simulating any wait or wake service.
            ctx = m.cpu.context_save()
            other = D+0x6B000
            m.put(THREAD, other)
            m.go(0x27D3C0, 0x27D438, x0=REG, sp=D+0x6F000)
            m.put(THREAD, T2)
            m.cpu.context_restore(ctx)
            lookup(m, q, other)
            second(m, packets, payload, OFF)
            power_gate(m)
            assert m.owner(REG) == (other, 1) and m.get(VALID, 'B') == 1
            return OFF, 'registry_busy'
        lookup(m, q)
        status = table_gate(m, 1)
        second(m, packets, payload, OFF)
        power_gate(m)
        assert not m.get(VALID, 'B')
        return first, status
    saved = power_gate(m)
    second(m, packets, payload, TABLE)
    lookup(m, q)
    before = m.cpu.context_save()
    m.go(0x2D77F4, 0x2D7950)
    assert m.reg(0) == L+8 and m.state() == (T1, 1)
    assert m.get(VALID, 'B') and m.get(ACTIVE, 'B')
    stop(m, saved, skip)
    # Repeat the same lock attempt after release. No wakeup simulated.
    m.put(THREAD, T2)
    m.cpu.context_restore(before)
    return first, table_gate(m, int(skip))


def audit():
    d, k = image(), host.kc.boot_image()
    code, v = dict(loader.slices())['arm64e'], loader.Images()
    host.check(k)
    loader.check(v, code)
    send.check(k)
    receive.check(d)
    pre.check(d)
    # A535 reads the counter before the first attempt on the display.
    for p, addr in ((0x8A7DD0, 0xB73998), (0xB73998+0x18, 0x1D124)):
        assert int.from_bytes(d[p:p+4], 'little') == addr
    receive.verify(d, {
        0x1EDD5C: 'blraaz x9', 0x1D124: 'mrs x8, cntpct_el0',
        0x1D13C: 'ret', 0x2D7D28: 'b.eq #0x2d7ef8',
        0x2D7D70: 'b.hs #0x2d7ed0', 0x2D7D98: 'b.hs #0x2d7ed0',
        0x2D7DDC: 'b.hs #0x2d7ed0',
    })
    cases = {}
    for schedule in ('power', 'property', 'factory', 'half_copy', 'block', 'link', 'late', 'paused'):
        out = outbound(d, k, code, v, schedule)
        first, status = result(out, d)
        if schedule in ('late', 'paused'):
            assert (first, status) == (TABLE, 'rejected')
            assert result(out, d, registry_busy=True) == (OFF, 'registry_busy')
        else:
            assert (first, status) == (OFF, 'accepted')
            assert result(out, d, skip=True) == (OFF, 'rejected')
        cases[schedule] = dict(first_slot=next(iter(out[2])), first_sent=out[3][0],
                               first_lock=first, table=status)
    return dict(cases=cases, skip_clear_controls=6, busy_registry_controls=2, live_order=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
