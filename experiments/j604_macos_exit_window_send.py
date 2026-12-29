"""J604 26D5036l. Compare two ordinary, fresh display messages on the host.

Only pinned files and anonymous Unicorn memory. Model the send and the
reply as successful, with an optional synthetic payload and no endpoint/device I/O.
"""
from itertools import product
import json

import unicorn as uc
import unicorn.arm64_const as arm

import bcal_hibernate_static as kc
from j604_bcal_gate import Lab, D, image
from j604_macos_loader_channels import AP, HS, BUF, IN, host_start

COMMON, ENDPOINT = D+0x40000, D+0x42000
EMPTY = (0, 0, 0)
TAGS = {'A535': (16, 8, 0x1F26A8), 'A491': (0x106C, 4, 0x1F5B58)}


def check(k):
    for table, off, target, tag in (
        (0x7F3BCD8, 0x1E8, 0xC548624, 0xF9FF),
        (0x7F3BCD8, 0x200, 0xC5483F0, 0x6DB9),
        (0x7F3B760, 0x198, 0xC543F40, 0x1BA6),
        (0x7F3B760, 0x1A0, 0xC543E98, 0x3946),
        (0x7F3B760, 0x1B0, 0xC543CA8, 0xA662),
        (0x7F3B760, 0x158, 0xC5445A8, 0xF09),
        (0x8A6CB18, 0x1E8, 0xB7809A4, 0xAB08)):
        kc.pointer(k, table+off, target, tag)
    kc.verify(k, {
        0xAE7E6F8: 'str x0, [x19, #0x90]', 0xAE7EE4C: 'ldr x8, [x19, #0x90]',
        0xAE7EE50: 'str x8, [x19, #0x240]', 0xAE7EE54: 'ldr x8, [x19, #0x160]',
        0xAE7EE58: 'str x8, [x19, #0x248]', 0xAE7E3AC: 'blraa x9, x17',
        0xAE7E3F8: 'ldr x0, [x8, #0x58]', 0xAE7E450: 'blraa x9, x17',
        0xAE80754: 'blraa x8, x16', 0xAE800D0: 'blraa x8, x16',
        0xAE80F48: 'str wzr, [x19, #0x60]!', 0xC5486A4: 'blraa x8, x16',
        0xC548714: 'blraa x8, x17', 0xC548784: 'blraa x8, x16',
        0xC543D38: 'str wzr, [x22, #0x20]', 0xC543D3C: 'str xzr, [x22, #0x18]',
        0xC543D50: 'bl #0xbd30de0', 0xBD30E94: 'casl w2, wzr, [x9]',
    })


def slot(i):
    return AP+0x78+i*0x68


def make(d, k):
    m = Lab(d)
    host_start(m, k)
    for p in (0xC548000, 0xC546000, 0xC543000, 0xC544000, 0xC4E5000, 0xBD30000, 0xAE86000):
        m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.cpu.mem_write(p, k[p-kc.BASE:p-kc.BASE+4096])
    m.cpu.mem_map(0xCB84000, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m.put(AP+0x50, COMMON)
    m.put(AP+0x58, ENDPOINT)
    m.put(AP+0x4C, 1, 'B')
    for i in range(4):
        m.put(slot(i)+0x58, COMMON+0x200*(i+1))
        m.put(slot(i)+8, BUF+i*0x2000)
    for i in range(5):
        gate = COMMON+i*0x200
        m.put(gate+0x30, gate+0x80)
        m.put(gate+0x40, gate+0x160)
        m.put(gate+0x28, 1, 'B')
        m.put(gate+0x90, gate+0x100)
        m.put(gate+0xC0, gate+0x160)
    return m


def owner(m, gate):
    return tuple(m.get(gate+0x100+off, fmt) for off, fmt in ((8, 'I'), (0x18, 'Q'), (0x20, 'I')))


def gate_in(m, gate, thread, arg):
    assert m.reg(0) == gate and owner(m, gate) == EMPTY
    m.go(0xC548624, 0xC54868C, x1=0xAE80ED8, x2=1, x3=arg)
    assert m.reg(20) == gate+0x80
    m.go(0xC543E98, 0xC543F3C, x0=m.reg(20))
    assert owner(m, gate) == (m.get(thread+0x518, 'I'), thread, 1)
    m.go(0xC5486D0, 0xC548714, x0=0)
    assert m.reg(2) == arg
    m.go(0xAE80EE8, 0xAE80EEC)
    assert m.reg(0) == arg


def gate_out(m, gate):
    m.go(0xC548718, 0xC54876C, x0=0)
    m.go(0xC543F40, 0xC544000, x0=m.reg(20))
    assert owner(m, gate) == EMPTY
    m.go(0xC548878, 0xC548898)


def begin(m, i, tag, payload=None):
    """Stop immediately before the shared endpoint call, on a private gate."""
    thread = D+0x43000+i*0x1000
    a, b, _ = TAGS[tag]
    opcode = int.from_bytes(tag.encode(), 'big')
    m.put(thread+0x518, 73+i, 'I')
    m.cpu.reg_write(arm.UC_ARM64_REG_TPIDR_EL1, thread)
    m.go(0xAE8694C, 0xAE7E21C, sp=HS-0x2000*i, x0=AP-0x1F0,
         x1=opcode, x2=IN, x3=a, x4=IN+0x1200, x5=b)
    gate_in(m, COMMON, thread, AP)
    m.go(0xAE80288, 0xAE80328)
    assert not m.reg(0)
    gate_out(m, COMMON)
    m.go(0xAE7E278, 0xAE7E334)
    m.go(0xAE7E338, 0xAE7E350, x0=thread)
    sp = m.cpu.reg_read(arm.UC_ARM64_REG_SP)
    gate_in(m, COMMON, thread, sp)
    m.go(0xAE8032C, 0xAE80470)
    assert m.get(slot(i)+0x38) == thread and m.get(slot(i)+0x60, 'I') == 1
    gate_out(m, COMMON)
    m.go(0xAE7E3B0, 0xAE7E3FC)
    gate = m.get(slot(i)+0x58)
    gate_in(m, gate, thread, sp)
    m.go(0xAE7FE34, 0xAE7FF48)
    assert m.reg(1) == slot(i) and m.reg(3) == 12+a
    m.go(0xAE7FF4C, 0xAE80020)
    header = bytes(m.cpu.mem_read(m.get(slot(i)+8), 12))
    assert header == b''.join(x.to_bytes(4, 'little') for x in (opcode, a, b))
    if payload is not None:
        # Supply the library copy at the actual source and destination.
        assert m.reg(0) == m.get(slot(i)+8)+12 and m.reg(1) == IN
        assert m.reg(2) == a == len(payload)
        m.cpu.mem_write(IN, payload)
        m.cpu.mem_write(m.reg(0), bytes(m.cpu.mem_read(m.reg(1), a)))
    m.go(0xAE80024, 0xAE8004C)
    m.go(0xAE80050, 0xAE80728)
    m.go(0xAE80744, 0xAE80754)
    wire = m.get(m.reg(1))
    assert m.reg(0) == ENDPOINT and wire == ((a+b+12) << 32 | i << 10 | 0x202)
    assert owner(m, COMMON) == EMPTY and owner(m, gate) == (73+i, thread, 1)
    return m.cpu.context_save(), (wire, header)


def wait(m, i, ctx):
    """Supply send success and a normal wait. Keep the slot reserved."""
    m.cpu.context_restore(ctx)
    m.go(0xAE80758, 0xAE800B0, x0=0)
    gate = m.get(slot(i)+0x58)
    m.go(0xAE800C0, 0xAE800CC)
    assert (m.reg(0), m.reg(1)) == (gate, slot(i))
    m.go(0xC5483F0, 0xC548418)
    m.go(0xC5445A8, 0xC5445C0)
    assert m.reg(0) == 1
    m.go(0xC54843C, 0xC546BAC)
    assert m.reg(0) == gate+0x80
    m.go(0xC543CA8, 0xBD30E2C)
    assert m.reg(0) == slot(i)
    m.go(0xBD30E30, 0xBD30EB0, x0=0xFFFFFFFF)
    assert owner(m, gate) == owner(m, COMMON) == EMPTY
    assert m.get(slot(i)+0x60, 'I') == 1
    return m.cpu.context_save()


def finish(m, i, ctx):
    """Separate control: supply a reply, skip wake service and payload copies."""
    m.cpu.context_restore(ctx)
    gate = m.get(slot(i)+0x58)
    thread = m.get(slot(i)+0x38)
    m.put(slot(i)+0x48, 0x42 | (i << 10))
    m.go(0xBD30EB4, 0xBD30F64, x0=0)
    m.go(0xBD30F68, 0xC543D60)
    assert owner(m, gate) == (73+i, thread, 1)
    m.go(0xC543D60, 0xC543DE8)
    m.go(0xC546BD0, 0xC546C1C)
    m.go(0xAE800D4, 0xAE80188)
    m.go(0xAE8018C, 0xAE801A8)
    m.go(0xAE801AC, 0xAE7FFAC, x0=0)
    m.go(0xAE7FFB0, 0xAE80230)
    assert not m.reg(0)
    gate_out(m, gate)
    assert m.get(slot(i)+0x60, 'I') == 1
    m.go(0xAE7E454, 0xAE7E498)
    arg = m.cpu.reg_read(arm.UC_ARM64_REG_X29)-0x30
    gate_in(m, COMMON, thread, arg)
    m.go(0xAE80F30, 0xAE80F54)
    assert m.reg(0) == COMMON and not m.get(slot(i)+0x60, 'I')
    m.go(0xAE80F80, 0xAE80F90)
    assert m.reg(1) == AP+0x4D
    m.go(0xAE80FD8, 0xAE80FE4)
    gate_out(m, COMMON)


def trial(d, k, tags, preempt, reply_first):
    m = make(d, k)
    waiters = {}
    a, meta_a = begin(m, 0, tags[0])
    if not preempt:
        waiters[0] = wait(m, 0, a)
    b, meta_b = begin(m, 1, tags[1])
    waiters[1] = wait(m, 1, b)
    if preempt:
        waiters[0] = wait(m, 0, a)
    assert all(m.get(slot(i)+0x60, 'I') == 1 for i in (0, 1))
    finish(m, reply_first, waiters[reply_first])
    other = 1-reply_first
    assert m.get(slot(other)+0x60, 'I') == 1
    finish(m, other, waiters[other])
    assert all(not m.get(slot(i)+0x60, 'I') for i in (0, 1))
    return meta_a, meta_b


def audit():
    d, k = image(), kc.boot_image()
    check(k)
    for tags, preempt, reply_first in product((tuple(TAGS), tuple(reversed(TAGS))), (0, 1), (0, 1)):
        trial(d, k, tags, preempt, reply_first)
    return dict(trials=8, slots_occupied_during_wait=2, slots_after_both_replies=0,
                live_order=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
