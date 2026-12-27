"""Replay J604 --launchd_boot parsing through the SetBlock call site, offline.

Only the installed loader's pinned arm64e instructions run in Unicorn. Source
acquisition, properties, display APIs, allocation and file I/O are models. No
real loader process, EAN access, calibration writes or sample output.
"""
from collections import Counter
from itertools import permutations
import json
from pathlib import Path
import struct

import unicorn as uc
import unicorn.arm64_const as a

from bcal_loader_sources_static import launch, literal, slices, system_inputs, table
from factory_bcal import bcal, local_record, payload, split_adcl

STACK, HEAP, LIMIT = 0x1F0000, 0x300000, 0x2300000
STREAM, DISPLAY, PATHS = 0x130000, 0x120000, 0x114000
ROOT = Path('/System/Library/Display/J604')
ERROR = 0xE00002C7


class Replay:
    def __init__(self, code, factory, generic, user_stream=None, *, user=True,
                 load_all=False, block_error=0, down_error=0, index=143):
        self.records = {2: [factory], 3: generic, 4: [user_stream]}
        self.index = index
        self.block_error, self.down_error = block_error, down_error
        self.events, self.samples, self.results = [], [], []
        self.warnings = Counter()
        self.heap = HEAP
        self.props = {0x450E0: user, 0x45100: False, 0x45120: load_all, 0x45140: True}
        assert [literal(code, p+16) for p in self.props] == [
            b'IOMFBLaunchFDRUserCal', b'IOMFBCalDataCustomLocation',
            b'ADCLLoadAll', b'NormalModeEnable']
        assert [literal(code, p) for p in (0x45190, 0x451B0)] == [
            b'IOMFBCalIdxOverride', b'color-accuracy-index']
        sources = table(code)[b'J604']
        self.u = u = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        u.ctl_set_cpu_model(a.UC_CPU_ARM64_MAX)
        u.mem_map(0, 0x44000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        u.mem_write(0, code[:0x44000])
        for start, length in [(0x44000, 0x24000), (0x100000, 0x100000), (HEAP, LIMIT-HEAP)]:
            u.mem_map(start, length, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        u.mem_write(0x44000, code[0x44000:0x48000])
        for addr, obj in [(0x45928, 0x112008), (0x45930, 0x112010)]:
            self.put(addr, obj)
            self.put(obj, obj)
        self.put(0x459A0, 0x112000)
        self.put(0x48000, DISPLAY)
        self.put(0x4800C, len(sources), 4)
        self.put(0x48074, 7, 1)   # launchd_boot, automatic normal-mode handling
        for i, (source, key) in enumerate(sources):
            self.put(0x48010 + 16*i, source, 4)
            self.put(0x48014 + 16*i, key, 4)
        u.reg_write(a.UC_ARM64_REG_SP, STACK)
        u.reg_write(a.UC_ARM64_REG_FP, STACK+0x11B0)
        u.hook_add(uc.UC_HOOK_CODE, self.stub, begin=0x35C60, end=0x364FF)
        for pc in (0x9D0, 0xA38, 0xA90, 0xBF8, 0x383C, 0x85B4, 0x3910):
            u.hook_add(uc.UC_HOOK_CODE, self.stub, begin=pc, end=pc)

    def get(self, p, n=8):
        return int.from_bytes(self.u.mem_read(p, n), 'little')

    def put(self, p, value, n=8):
        self.u.mem_write(p, value.to_bytes(n, 'little'))

    def alloc(self, n, align=16):
        p = (self.heap + align - 1) & -align
        assert 0 < align and not align & (align-1) and n < 0x600000 and p+n < LIMIT
        self.heap = p + n
        return p

    def source(self, s):
        # Start at the common reader after storage and any verification.
        # None models unavailable data. No system storage accessor is called.
        i = self.get(0x64198, 4) if s == 3 else 0
        key = self.get(0x48054, 4)
        full = self.get(self.get(0x48068)+0x1C7B, 1)
        self.events.append(('source', s, key, i, full))
        self.data = self.records[s][i]
        self.pos = 0
        if self.data is None:
            self.u.reg_write(a.UC_ARM64_REG_PC, 0x6224)
        else:
            self.put(0x48088, STREAM)
            self.u.reg_write(a.UC_ARM64_REG_X25, STREAM)
            self.u.reg_write(a.UC_ARM64_REG_PC, 0x4620)

    def stub(self, u, pc, size, data):
        x, y, z, w = (u.reg_read(a.UC_ARM64_REG_X0+i) for i in range(4))
        lr = u.reg_read(a.UC_ARM64_REG_LR)
        source = self.get(0x48050, 4)
        r = 0
        if pc == 0x35E10:  # GetServiceObject
            r = 1
        elif pc in (0xA38, 0xA90):
            r = int(self.props[y])
        elif pc == 0x9D0:
            assert y in (0x45180, 0x451A0, 0x453C0, 0x45400, 0x45500, 0x45520)
            r = {0x451A0: self.index, 0x45500: 1, 0x45520: 0}.get(y, z)
        elif pc == 0x35E90:
            assert x == 1 and y == 0x45140 and z in (0x112008, 0x112010)
            self.props[y] = z == 0x112010
            self.events.append(('normal', int(self.props[y])))
        elif pc == 0x35E30:  # RequestPowerChange
            assert x == DISPLAY and lr == {0: 0x1BEC, 1: 0x34E8}[y]
            self.events.append(('power', y))
            r = 0 if y else self.down_error
        elif pc == 0x35E40:  # SetBlock, intercepted before the framework
            assert x == DISPLAY and lr == 0x8560
            self.events.append(('block', source, y, w))
            if y == 47:
                assert w == 288 and self.get(z+0x118, 4) == 2016 and self.get(z+0x10C, 4) == 32768
                self.samples.append(bytes(u.mem_read(self.get(z+0x110), 24192)))
                r = self.block_error
        elif pc in (0xBF8, 0x383C, 0x362C0, 0x36310, 0x362A0):
            if pc == 0x36310 and lr == 0xD4C4:
                self.results.append((source, {0x3A753: 'success', 0x3A776: 'failure'}[y]))
            if lr in (0x8580, 0x8984):
                self.warnings[lr] += 1
        elif pc == 0x361B0:  # glob, model all names for the selected index
            self.put(w, len(self.records[3]))
            self.put(w+32, PATHS)
            for i in range(len(self.records[3])):
                self.put(PATHS+8*i, 0x115000+i*8)
        elif pc == 0x3910:
            return self.source(source)
        elif pc == 0x36170:  # fread
            assert w == STREAM and y == 1 and self.pos+z <= len(self.data)
            if z:
                u.mem_write(x, self.data[self.pos:self.pos+z])
            self.pos += z
            r = z
        elif pc == 0x36130:
            assert x == STREAM and self.pos == len(self.data)
        elif pc in (0x36070, 0x36200, 0x36050):
            r = self.alloc(x)
        elif pc == 0x361E0:
            r = self.alloc(y, x)
        elif pc == 0x361F0:
            r = self.alloc(x*y)
        elif pc == 0x36110:
            if y:
                u.mem_write(x, bytes(y))
        elif pc in (0x36230, 0x36240):
            if z:
                u.mem_write(x, bytes(u.mem_read(y, z)))
            r = x
        elif pc == 0x36250:
            if z:
                u.mem_write(x, bytes([y & 255])*z)
            r = x
        elif pc in (0x36280, 0x85B4, 0x362D0, 0x36180, 0x35D80, 0x36040, 0x361C0):
            pass  # transaction, model name/path formatting, frees
        else:
            raise ValueError(('unmodeled call', hex(pc), hex(lr)))
        u.reg_write(a.UC_ARM64_REG_X0, r)
        u.reg_write(a.UC_ARM64_REG_PC, lr)

    def run(self):
        # After stack setup to before epilogue, including normal-mode restore.
        self.u.emu_start(0x1A78, 0x3538, count=50_000_000, timeout=12_000_000)
        assert self.u.reg_read(a.UC_ARM64_REG_PC) == 0x3538
        assert self.get(0x48074, 1) == 7 and self.props[0x45140]
        assert not self.get(0x48068) and self.get(0x48098, 1) == 1
        return self.events


def user_layout(parts):
    """An in-memory parser fixture only. No EAN envelope or measured calibration.

    Use the calibrator's record sizes with blank UPCl/AFTG fields and existing
    distinct v2 PRC bodies. Repeating one blank PRC conflates its indices.
    """
    def header(tag, version, words):
        return struct.pack('<4sII', tag[::-1], version << 16, words)

    prc = b''.join(header(b' PRC', 2, 393) + body for body in parts[b' PRC'])
    assert len(prc) == 72*1572
    layout = (header(b'ADCL', 5, 113284//4) + bytes(24) +
              header(b'UPCl', 1, 12) + bytes(36) + prc + header(b'AFTG', 1, 4) + bytes(4))
    assert len(layout) == 113284
    return layout


def assets(index):
    items = [p.read_bytes() for p in sorted(ROOT.glob(f'{index}-*'))]
    assert len(items) == 3
    return items


def check_case(loader, factory, generic, user_stream=None, **kwargs):
    replay = Replay(loader, factory, generic, user_stream, **kwargs)
    events = replay.run()
    user = kwargs.get('user', True)
    full = int(user or kwargs.get('load_all', False))
    selected = factory is not None and full
    failed = bool(kwargs.get('block_error'))
    assert not failed or selected
    assert [e for e in events if e[0] == 'source'] == [
        ('source', 2, 1, 0, full), ('source', 3, 1, 0, full),
        ('source', 3, 1, 1, 0), ('source', 3, 1, 2, 0), ('source', 4, 32, 0, full)]
    expected = [('normal', 0)] + ([('power', 0)] if user else [])
    tail = ([('power', 1)] if user else []) + [('normal', 1)]
    assert events[:len(expected)] == expected and events[-len(tail):] == tail
    assert all(e[0] in ('block', 'source') for e in events[len(expected):-len(tail)])
    calls = {s: [] for s in (2, 3, 4)}
    for e in events:
        if e[0] == 'source':
            current = e[1]
        elif e[0] == 'block':
            assert e[1] == current
            calls[current].append(e[2:])
    prefix = [(47, 288), (53, 56), (53, 56)] if selected else []
    prc = [(5, 308)] + [(3, 1548)]*72
    assert calls[2] == (prefix + prc if factory is not None else [])
    assert Counter(calls[3]) == {(69, 96): 1, (8, 3108): 3, (28, 2580): 1, (27, 3488): 16}
    assert calls[4] == ([(99, 40), (100, 4)] + prc if user_stream is not None else [])
    assert replay.samples == ([factory[255:24447]] if selected else [])
    assert replay.results == ([(2, 'failure' if failed else 'success')] if selected else [])
    assert replay.warnings == ({0x8580: 1, 0x8984: 1} if failed else {})
    return {'setblock_by_source': [len(v) for v in calls.values()],
            'block47': replay.results, 'power_requests': [e[1] for e in events if e[0] == 'power']}


def audit():
    launch()
    assert system_inputs() == 9
    loader = dict(slices())['arm64e']
    factory = payload(local_record()[0])
    parts = split_adcl(factory)
    body, = parts[b'BCAL']
    _, start = bcal(body)
    assert len(factory) == 1528040 and factory[12:16] == b'LACB'
    assert factory[24:24448] == body and start+24 == 255
    fixture = user_layout(parts)
    generic = assets(143)
    cases = {
        'ordinary': dict(user=False),
        'load_all_only': dict(user=False, load_all=True),
        'user': {},
        'user_load_all': dict(load_all=True),
        'user_down_error': dict(down_error=ERROR),
        'user_block_error': dict(block_error=ERROR),
        'user_v5_fixture': dict(user_stream=fixture),
        'user_v5_block_error': dict(user_stream=fixture, block_error=ERROR),
    }
    reports = {key: check_case(loader, factory, generic, **opts) for key, opts in cases.items()}
    reports['user_factory_unavailable'] = check_case(loader, None, generic, fixture)
    checked = 0
    for index in (142, 143, 144):
        for order in permutations(assets(index)):
            assert check_case(loader, factory, order, fixture, index=index) == reports['user_v5_fixture']
            checked += 1
    assert checked == 18
    return {'model': 'arm64e, APIs simulated', 'matched_orders': checked, 'cases': reports}


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
