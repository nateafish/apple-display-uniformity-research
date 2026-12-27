"""Offline J604 v5 source-4 reads on the installed 26D5036l loader.

The service is an in-memory test double. Execute the loader's own size
decision, body copy, integrity comparison, stream reader and dispatch in
Unicorn. No device, storage service, exported records or loader process.
The source-2 and source-3 fixtures still start at their parser boundary.
"""
import ctypes
import json
import sys
from itertools import product

import unicorn.arm64_const as reg

from bcal_loader_sources_static import launch, slices
from j604_ean_reader import reader
from j604_loader_cycle import STREAM
from j604_loader_service import Properties, ACTIVE, ALL, CUSTOM, NORMAL, USER
from j604_ucal_v5 import Cases, HEAD, SINGLE, MIXED, SIZE


def commoncrypto(body):
    """Check the encoder's Python result with the macOS standard implementation."""
    fn = ctypes.CDLL('/usr/lib/libSystem.B.dylib').CC_MD5
    fn.argtypes = (ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p)
    fn.restype = ctypes.c_void_p
    result = ctypes.create_string_buffer(16)
    assert fn(body, len(body), result) == ctypes.addressof(result)
    return result.raw


class MemorySource:
    """Mixin for the two existing launch replays. Only source 4 changes."""
    def prepare(self, record, aligned=False):
        assert len(record) in (SIZE, SINGLE, MIXED)
        self.length = len(record)
        self.slot = record+bytes((-len(record)) % 4096 if aligned else 0)
        self.path, self.reads4 = [], []
        self.cookie = self.inbuf = None
        self.closed = None
        # Two read-only globals normally supplied by the process environment.
        self.put(0x45918, 0x113000)
        self.put(0x459C8, 0x113008)
        self.put(0x113000, 0)
        self.put(0x113008, 1)

    def source(self, s):
        if s != 4:
            return super().source(s)
        key = self.get(0x48054, 4)
        assert key == 32 and not self.path
        selected = self.get(self.get(0x48068)+0x1C7B, 1)
        self.events.append(('source', s, key, 0, selected))
        self.path.append('source4')
        # Stay at the installed source switch. The older isolated controls
        # instead started after the body check.

    def stub(self, u, pc, size, data):
        if self.get(0x48050, 4) != 4:
            return super().stub(u, pc, size, data)
        x, y, z, w, extra = [u.reg_read(reg.UC_ARM64_REG_X0+i) for i in range(5)]
        lr = u.reg_read(reg.UC_ARM64_REG_LR)
        result = 0
        # In-process simulation only. These dummy tokens never leave Unicorn.
        if pc == 0x35EC0:
            assert lr == 0x39F0
            result = 11
        elif pc == 0x35EB0:
            assert lr == 0x3A04 and y == 11
            result = 12
        elif pc == 0x35ED0:
            assert x == 12 and lr == 0x3A28
            self.put(w, 13, 4)
        elif pc == 0x35E50:
            assert x == 12 and lr == 0x3A34
        elif pc == 0x35DF0:
            assert lr == 0x3C94 and x == 13 and self.get(z) == int.from_bytes(b'UCAL', 'big')
            self.put(extra, len(self.slot))
            self.path.append('size')
        elif pc == 0x35DE0:
            assert lr == 0x3D08 and x == 13 and self.get(z+16) == len(self.slot)
            self.inbuf = self.get(z+8)
            assert self.inbuf == u.reg_read(reg.UC_ARM64_REG_X19)
            u.mem_write(self.inbuf, self.slot)
            self.path.append('body')
        elif pc == 0x36190:
            assert lr == 0x8B3C and self.get(x) == self.inbuf and self.get(x+8) == self.inbuf+len(self.slot)
            self.cookie = x
            self.path.append('stream')
            result = STREAM
        elif pc == 0x35CD0:
            assert lr == 0x4188
            self.ctx = x
            result = 1
        elif pc == 0x35CE0:
            assert lr == 0x4198 and self.ctx == x and z == self.length-HEAD
            body = bytes(u.mem_read(y, z))
            assert body == self.slot[HEAD:self.length]
            self.checksum = commoncrypto(body)
            self.path.append('computed')
            result = 1
        elif pc == 0x35CC0:
            assert lr == 0x41A4 and y == self.ctx
            u.mem_write(x, self.checksum)
            result = 1
        elif pc == 0x35EA0:
            assert x == 13 and lr == 0x4200
            self.path.append('closed_service')
        elif pc == 0x36170:
            # Unbuffered libc model. The loader's own read callback moves the
            # cursor and copies from its verified buffer, not the Python input.
            assert w == STREAM and y == 1 and self.path[-1] == 'closed_service'
            assert self.get(self.cookie)-self.inbuf == sum(self.reads4)
            assert sum(self.reads4)+z <= self.length
            self.reads4.append(z)
            u.reg_write(reg.UC_ARM64_REG_X0, self.cookie)
            u.reg_write(reg.UC_ARM64_REG_X1, x)
            u.reg_write(reg.UC_ARM64_REG_PC, 0x8B60)
            return
        elif pc == 0x36130:
            assert x == STREAM
            cursor, end = self.get(self.cookie), self.get(self.cookie+8)
            self.closed = (cursor-self.inbuf, end-cursor)
            assert cursor-self.inbuf == sum(self.reads4) == self.length
            assert u.mem_read(self.inbuf, len(self.slot)) == self.slot
            self.path.append('closed_stream')
        else:
            if pc == 0x383C and lr in (0x41B0, 0x41E8):
                self.path.append('checking' if lr == 0x41B0 else 'passed')
            if pc == 0x35E40:
                assert 'passed' in self.path
            return super().stub(u, pc, size, data)
        u.reg_write(reg.UC_ARM64_REG_X0, result)
        u.reg_write(reg.UC_ARM64_REG_PC, lr)

    def verified(self):
        assert self.path == ['source4', 'size', 'body', 'stream', 'computed', 'checking',
                             'passed', 'closed_service', 'closed_stream']
        assert self.closed == (self.length, len(self.slot)-self.length)
        return [e[2] for e in self.events if e[:2] == ("block", 4)]


class Read(MemorySource, Properties):
    def __init__(self, code, factory, record, *, user=True, flags=(False,)*3, aligned=False):
        super().__init__(code, factory, {USER: user, ALL: False, CUSTOM: None, NORMAL: True,
                                         ACTIVE: True}, schedule=flags)
        self.prepare(record, aligned)


def expected_blocks(table, only, selected, position=74):
    delayed = [5]+[3]*72
    if only:
        return [47] if selected else []
    front = [99, 100]
    if table and selected:
        front.insert(0 if not position else 1 if position < 74 else 2, 47)
    return front+delayed


def audit():
    launch()
    images = dict(slices())
    for arch, data in images.items():
        reader(data, arch)
    ref, code = Cases(), images['arm64e']
    count = controls = 0
    sizes, examples = {}, {}
    for key, only in ((None, False), ('A', True), ('B', True), ('A', False), ('B', False)):
        data = ref.case(key, only=only)
        name = ('only_' if only else 'ordinary_plus_')+key if key else 'ordinary'
        for initial, flags, aligned in product((None, False, True), product((False, True), repeat=3),
                                               (False, True)):
            r = Read(code, ref.factory, data, user=initial, flags=flags, aligned=aligned)
            power, status, fatal = r.play()
            assert fatal is None and power == ([0, 1] if initial else [])
            assert tuple(value for k, value, _ in r.reads if k == ALL) == flags
            first, last = bool(initial or flags[0]), bool(initial or flags[2])
            calls = r.verified()
            assert calls == expected_blocks(key, only, last)
            wanted = ([(2, 'A')] if first else [])+([(4, key)] if key and last else [])
            assert status == [(src, 'success') for src, _ in wanted]
            assert r.samples == [ref.pair[label][255:-1] for _, label in wanted]
            if initial:
                assert r.events[-2:] == [('power', 1), ('normal', 1)]
            if initial and not any(flags):
                if aligned:
                    sizes[name] = list(r.closed)
                else:
                    examples[name] = dict(user_calls=len(calls), user_block47=calls.count(47),
                                          later_blocks=len(calls)-calls.index(47)-1 if 47 in calls else None,
                                          last_call=calls[-1], reads=len(r.reads4))
            count += 1
        # Integrity-negative fixture: a damaged local copy must stop before
        # *any* source-4 parsing or application. Never write the damaged object.
        fault = bytearray(data)
        fault[HEAD+64] ^= 1
        r = Read(code, ref.factory, bytes(fault))
        assert r.play() == ([0], [(2, 'success')], 0x64F4)
        assert r.path[-2:] == ['computed', 'checking'] and not r.reads4 and not r.closed
        assert not any(e[:2] == ('block', 4) for e in r.events)
        controls += 1
    assert count == 240 and controls == 5
    return dict(loader_cases=count, integrity_rejections=controls, aligned_consumed_unused=sizes,
                simulated_usercal=examples, service='memory model', device_io=0, live_result=None)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
