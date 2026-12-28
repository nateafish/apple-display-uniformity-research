"""26B123 LUS stream to two J604 LCD M3 fragments with synthetic page labels.

This is an explicit copy between private simulators, not a model of timing,
physical DMA, bus routing or hardware latching. No display or system requests.
"""
import argparse
from collections import Counter
from hashlib import sha256, sha384
from itertools import product
from pathlib import Path
from struct import pack, unpack_from

from j604_lec_lcd_family import CODE, RAM, STACK, STAGED, j604, layout, register, uc
from j604_lec_lus_pages import DESC, REFERENCE, VENDOR, OFFSETS, Pages, apple, labels

SRC, DST, TASK = (RAM+i for i in (0x8000, 0x9000, 0x7800))
TABLE = RAM+0x29a4
PORT, STROBE, LENGTH = 0x406b4010, 0x416b5544, 0x416b5648
GATE, QUEUE, TIME = 0x40298058, 0x40148024, 0x40195014
PRESET = 0x11103c
# Offsets in the compact LCD program, excluding its vector-table gap.
# First literal load of RAM, external gate, cached use, end, index error,
# tail call after queue, return from queue.
SITES = {
    REFERENCE: (0x31fe, 0x365a, 0x41fa, 0x42f0, 0x46a4, 0x6140, 0x42a4),
    STAGED: (0x31f2, 0x3686, 0x4152, 0x4244, 0x46c8, 0x6168, 0x41fa),
}


def selected(index, mode, flag, state):
    value = {1: 4, 2: 8}.get(index, index) if not mode & 0xfd else index
    if value < 2:
        return value, None
    i = value-2
    second = int(flag != 0 and state != 3)
    return value, min(12, (2*i+second if i < 4 else 4+i) & 255)


class LCD:
    def __init__(self, raw):
        sha = sha256(raw).hexdigest()
        name, ctrl, x, b = j604(raw, staged=sha == STAGED)
        prolog, self.start, self.use, self.end, self.error, self.log, self.resume = SITES[sha]
        _, self.stop, obj, flag, src, dest, mode, literal = layout(ctrl, x, b)
        assert (obj, flag, src, dest, mode, literal) == ("r6", 0x389, 0x288, 0x60, 0x240, True)
        self.name = name
        self.queue_state = RAM+(0x6588 if sha == REFERENCE else 0x6590)
        self.cpu = cpu = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_MCLASS | uc.UC_MODE_THUMB)
        cpu.mem_map(CODE, 0x10000, 5)
        cpu.mem_write(CODE, b)
        cpu.mem_map(RAM, 0xc000, 3)
        for reg in (PORT, STROBE, GATE, QUEUE, TIME):
            cpu.mem_map(reg & ~4095, 4096, 3)
        cpu.reg_write(register("sp"), STACK)
        context = 0x3206 if sha == REFERENCE else 0x31fa
        self.call(context, context+2)
        self.ctx = cpu.reg_read(register("r5"))
        assert self.ctx == RAM+(0x4a10 if sha == REFERENCE else 0x4a18)
        cpu.reg_write(register("r6"), self.ctx)
        cpu.reg_write(register("r5"), RAM)
        self.call(prolog, prolog+4)
        assert bytes(cpu.mem_read(STACK+0x5c, 4)) == pack("<I", RAM)
        self.put(STACK+0x50, TASK)
        self.put(STACK+0x58, self.ctx)
        self.put(self.ctx+0x288, SRC)
        self.put(self.ctx+0x28c, DST)
        self.init = cpu.context_save()
        self.calls = 0
        self.io = []
        self.reads = []

        def trace(m, k, a, n, v, _):
            if a >= 0x40000000:
                self.io.append((a, v if k == uc.UC_MEM_WRITE else None))
                assert n == 4
            elif TABLE <= a < TABLE + 632:
                assert n == 4 and k == uc.UC_MEM_READ
                self.reads.append(a-TABLE)

        def tail(m, pc, *_):
            # Stop before logging, after the queue and notification stores.
            assert m.reg_read(register("lr")) == CODE+self.resume+1
            self.queued += 1
            m.reg_write(register("pc"), CODE+self.resume+1)

        cpu.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, trace)
        cpu.hook_add(uc.UC_HOOK_CODE, tail, begin=CODE+self.log, end=CODE+self.log)

    def put(self, a, v):
        self.cpu.mem_write(a, pack("<I", v))

    def call(self, a, stop):
        self.cpu.emu_start(CODE+a+1, CODE+stop, count=1500)
        assert self.cpu.reg_read(register("pc")) == CODE+stop

    def copy(self, writes):
        assert sorted(i for i, _ in writes) == list(range(0, 632, 4))
        for i, v in writes:
            self.put(TABLE+i, v)
        self.words = dict(writes)

    def step(self, ctrl, index, row=0, flag=0, state=0, mode=1, gate=1, block=0,
             last=0, previous=255, current=None):
        m = self.cpu
        self.calls += 1
        m.context_restore(self.init)
        m.mem_write(DST, b"\xa5"*128)
        m.mem_write(self.ctx+1, bytes([flag]))
        if row is None:
            row = m.mem_read(self.ctx+0x14, 1)[0]
            assert row < 10
        else:
            m.mem_write(self.ctx+0x14, bytes([row]))
        m.mem_write(self.ctx+0x389, b"\xa5")
        self.put(self.ctx+0x36c, state)
        self.put(TASK+0x40, 0)
        self.put(RAM+0x23c, block)
        self.put(RAM+0x240, mode)
        self.put(RAM+4, 0)
        self.put(RAM+0x4c, 0)
        self.put(self.queue_state+8, 0)
        self.put(self.queue_state+0x34, 0)
        self.put(SRC, index)
        m.mem_write(SRC+0x62, pack("<BxQ", previous, last))
        for a, v in ((PORT, ctrl), (GATE, gate), (TIME, 7)):
            self.put(a, v)
        m.mem_write(QUEUE, bytes(0xc0))
        self.io.clear()
        self.reads.clear()
        self.queued = 0
        self.call(self.start, self.stop)
        sample = not block & 2 and bool(gate & 1)
        active = sample and bool(ctrl >> 20 & 1)
        assert m.mem_read(self.ctx+0x389, 1)[0] == int(active)
        initial = [] if block & 2 else [(GATE, None)]
        if sample:
            initial.append((PORT, None))
        assert self.io == initial, self.io
        value, page = selected(index, mode, flag, state)
        assert m.mem_read(DST+0x60, 1)[0] == (value if active else 0xa5)
        if current is not None:
            self.put(PORT, current)
        self.call(self.use, self.error if active and page is None else self.end)
        if not active or page is None:
            assert not self.reads and not self.queued and self.io == initial
            assert m.mem_read(DST+0x61, 11) == b"\xa5"*11
            return "error" if active else "off"
        first, second, position = 8+4*page, 60+4*page, 112+4*(row*13+page)
        label = self.words[first] | self.words[second] << 32
        limit = self.words[position] & 255
        assert unpack_from("<BBxQ", m.mem_read(DST+0x61, 11)) == (page, limit, label)
        change = int(last != label)
        assert self.queued == change
        assert self.reads == [0, first, second]+[4]*change+[position]
        assert unpack_from("<I", m.mem_read(TASK+0x40, 4)) == (change << 10,)
        rest = self.io[len(initial):]
        if change:
            assert self.words[4] == DESC
            queue = [(QUEUE+4*i, v) for i in range(7) for v in (None, 0x800000)]
            queue += [(QUEUE+0x2c, label >> 32 & 1023), (QUEUE+0x28, label & 0xffffffff),
                      (QUEUE+0xb4, 1), (QUEUE+0x30, DESC | 0xc0000010), (TIME, None)]
            assert rest[:len(queue)] == queue, rest
            rest = rest[len(queue):]
        assert rest == ([(STROBE, 1), (LENGTH, (limit & 31) << 4)] if previous != limit else [])
        return page, limit, label

def matrix(lcd, trial):
    ctrl = trial.full()
    assert ctrl == PRESET
    first = trial.checked()
    lcd.copy(first)
    refs = labels(1)
    counts = Counter()
    steps = []
    for i, (axis, odd) in enumerate(OFFSETS):
        for row in range(10):
            expected = (i, trial.ref[13*row+i], refs[i])
            for nibble in range(16):
                word = (ctrl & ~0x3c) | nibble << 2
                got = lcd.step(word, axis+2, row, odd)
                assert got == expected
                counts[i] += 1
            for same_page, same_length in product((False, True), repeat=2):
                # Either half of the previous page can be different.
                last = refs[i] if same_page else refs[i] ^ (1 << (32*(row % 2)))
                old = expected[1] if same_length else expected[1] ^ 1
                assert lcd.step(ctrl, axis+2, row, odd, last=last, previous=old) == expected
            steps.append(expected)
    assert counts == Counter({i: 160 for i in range(13)})

    # The board has 9+4 pages. Also cover clipping and the short-index exit.
    for idx, mode, second, state in product((0, 1, 2, 3, 5, 6, 10, 11, 255),
                                           (0, 1, 2, 3), (0, 1), (0, 3)):
        lcd.step(ctrl, idx, row=9, flag=second, state=state, mode=mode)
    trial.fail()
    failed = trial.full(False)
    assert failed == ctrl ^ (1 << 20)
    assert trial.checked() == first
    # No fabricated change in table data. Only the sampled control and/or
    # the value at the use site differ across these cases.
    for nibble, gate, block in product(range(16), (0, 1), (0, 2)):
        a, b = (v & ~0x3c | nibble << 2 for v in (ctrl, failed))
        for sampled, current in ((a, a), (a, b), (b, a), (b, b)):
            got = lcd.step(sampled, 2, gate=gate, block=block, current=current)
            assert got == (steps[0] if gate and not block and sampled == a else "off")
    trial.restore()
    assert trial.full() == ctrl
    lcd.copy(trial.checked())
    for i, (axis, odd) in enumerate(OFFSETS):
        before = steps[10*i]
        result = lcd.step(ctrl, axis+2, flag=odd, last=before[2], previous=before[1])
        assert result == (i, before[1], labels(2)[i])
        assert lcd.queued and (STROBE, 1) not in lcd.io
    return steps


def audit(raw, vendor, staged=None):
    assert sha256(raw).hexdigest() == REFERENCE and sha384(vendor).hexdigest() == VENDOR
    if staged is not None:
        assert sha256(staged).hexdigest() == STAGED
    for image in (raw, staged):
        if image is None:
            continue
        lcd = LCD(image)
        for group in (0, 2):
            a, z = [matrix(lcd, Pages(raw, vendor, group, zero=k)) for k in (False, True)]
            assert a == z
        assert lcd.calls == 4*(130*20+144+256+13)
        print(lcd.name, lcd.calls, "LCD pairs, 4 x 130 x 16 switch tests, 13 pages, 2 presets.")
    print("Page request and length writes tested independently. No hardware data returned.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--apple", action="store_true")
    source.add_argument("--files", nargs=2, type=Path, metavar=("DECODED_DCP", "J604_DVEN_IM4P"))
    parser.add_argument("--staged", action="store_true")
    args = parser.parse_args()
    if args.staged:
        from j604_lec_register_sources import sources
        other, = sources(argparse.Namespace(staged=True, file=None))
        staged = other[-1]
    else:
        staged = None
    audit(*(apple() if args.apple else (p.read_bytes() for p in args.files)), staged)
