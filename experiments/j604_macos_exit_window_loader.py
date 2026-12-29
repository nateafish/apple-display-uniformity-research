"""J604 26D5036l, loader path after power-off, before its first block 47.

Execute the installed arm64e slice inside Unicorn. Only synthetic CF objects,
factory prefix and API returns. Never open a registry service or read a panel.
"""
import json
import struct

import unicorn as uc
import unicorn.arm64_const as arm

from bcal_loader_sources_static import launch, literal, slices
from j604_loader_cycle import Replay, STREAM, DISPLAY
from j604_loader_framework import Framework, Images, IO
from test_j604_afkv2 import sample

ALLOCATOR, OPTIONS, INSTANCE, LOCAL = (0x114000+n*16 for n in range(4))
SIZE = 1528040


def make_data():
    raw = bytearray(sample(1))
    struct.pack_into('<I', raw, 8, SIZE//4)
    return bytes(raw)+bytes(SIZE-len(raw))


class First(Replay):
    def __init__(self, code, *, all_blocks=False, normal=True, observe=None, data=None):
        if data is None:
            data = make_data()
        super().__init__(code, data, [], load_all=all_blocks, index=0)
        self.initial = normal
        self.observe = observe
        self.props[0x45140] = normal
        self.put(0x45920, ALLOCATOR)
        self.data = data
        self.raw = self.alloc(len(data))
        self.u.mem_write(self.raw, data)
        self.calls = []
        self.reads = []
        self.boundaries = []
        self.copy_count = 0
        self.count = 0
        self.running = False
        self.u.hook_add(uc.UC_HOOK_CODE, self.block)

    def block(self, u, pc, size, _):
        if pc == 0x1BEC:
            self.running = True
        if not self.running:
            return
        if pc == 0xB08:
            u.emu_stop()  # absent required key, stop before fatal logging
            return
        if pc in (0x1BEC, 0x38C4, 0x3910, 0x4620, 0xD054, 0xD458, 0xD45C, 0x8510):
            self.boundaries.append((pc, self.count))
        if pc == 0xD458:
            self.copy_start = u.reg_read(arm.UC_ARM64_REG_X1)
            assert u.reg_read(arm.UC_ARM64_REG_X2) == 2016*6
        if pc == 0x14CD4 and hasattr(self, 'copy_start'):
            assert u.reg_read(arm.UC_ARM64_REG_X1) == self.copy_start
            self.copy_count += 1
            if self.copy_count == 6048 and self.observe:
                self.observe('half_copy', self)
        if pc == 0xD45C:
            assert self.copy_count == 2016*6
        if pc < 0x35C60 and pc != 0x383C:
            self.count += 1

    def stub(self, u, pc, size, _):
        x, y, z, w = (u.reg_read(arm.UC_ARM64_REG_X0+i) for i in range(4))
        lr = u.reg_read(arm.UC_ARM64_REG_LR)
        if self.running:
            self.calls.append((pc, lr))
        if self.observe and pc == 0x35E30:
            self.observe('power', self)
        if pc == 0x3910:
            assert self.get(0x48050, 4) == 2 and self.get(0x48054, 4) == 1
            return  # continue in the factory-source branch, not Replay.source
        if pc == 0x35E40:
            assert (x, y, w, lr) == (DISPLAY, 47, 288, 0x8560)
            self.header = bytes(u.mem_read(z, w))
            self.attachment = bytes(u.mem_read(self.get(z+0x110), self.get(z+0x10C, 4)))
            if self.observe:
                self.observe('block', self)
            u.emu_stop()
            return
        if pc == 0xA90 and self.running:
            assert y == 0x45120
            return
        if pc == 0x35E60:
            assert x == 1 and y == 0x45120 and not w
            if self.observe:
                self.observe('property', self)
            r = {True: 0x112010, False: 0x112008, None: 0}[self.props[y]]
        elif pc == 0x35DC0:
            assert lr == 0xAF8 and x == 0x45120
            r = 0
        elif pc == 0x35CF0:
            assert x in (0x112008, 0x112010)
            r = int(x == 0x112010)
        elif pc == 0x35C80:
            r = 0
        elif pc == 0x35D20:
            r = OPTIONS
        elif pc == 0x35D40:
            assert (x, y, z) == (OPTIONS, 0x451C0, 0x112010)
            r = 0
        elif pc == 0x35C90:
            assert x == 0x451E0
            r = INSTANCE
        elif pc == 0x35CA0:
            assert (x, y, z) == (0x451E0, INSTANCE, OPTIONS)
            if self.observe:
                self.observe('factory', self)
            r = LOCAL
        elif pc in (0x35D00, 0x35D10):
            assert x == LOCAL
            r = self.raw if pc == 0x35D00 else len(self.data)
        elif pc == 0x35C70:
            assert not x
            r = 0
        elif pc == 0x36190:
            self.cursor = x
            assert self.get(x) == self.raw and self.get(x+8) == self.raw+SIZE
            assert y & 0xFFFFFFFF == 0x8B60 and (z, w) == (0, 0)
            self.pos = 0
            r = STREAM
        elif pc == 0x36170:
            self.reads.append(z)
            return super().stub(u, pc, size, _)
        else:
            return super().stub(u, pc, size, _)
        u.reg_write(arm.UC_ARM64_REG_X0, r)
        u.reg_write(arm.UC_ARM64_REG_PC, lr)

    def run(self):
        self.u.emu_start(0x1A78, 0x3538, count=2000000)
        pc = self.u.reg_read(arm.UC_ARM64_REG_PC)
        prior = [('normal', 0)] if self.initial else []
        assert self.events == prior + [('power', 0)]
        if self.props[0x45120] is None:
            assert pc == 0xB08 and not hasattr(self, 'cursor') and not hasattr(self, 'header')
            return
        assert pc == 0x35E40
        assert [p for p, _ in self.calls] == [
            0x36280, 0x383C, 0xA90, 0x35E60, 0x35CF0, 0x35D80, 0x3910, 0x383C,
            0x35C80, 0x35D20, 0x35D40, 0x35C90, 0x35CA0, 0x35D10, 0x35C70,
            0x35D00, 0x35D10, 0x36200, 0x36190, 0x35D80, 0x35D80, 0x35D80,
            *([0x36170]*6), 0x36200, 0x36170, 0x361E0, 0x35E40]
        assert self.reads == [4]*6+[24424] and self.pos == 24448
        assert len(self.attachment) == 32768
        assert self.attachment[:24192] == self.data[255:24447]
        assert [p for p, _ in self.boundaries] == [
            0x1BEC, 0x38C4, 0x3910, 0x4620, 0xD054, 0xD458, 0xD45C, 0x8510]
        counts = dict(self.boundaries)
        assert counts[0xD45C]-counts[0xD458] == 145159
        assert self.count == 147430-int(self.props[0x45120])


def check(v, code):
    launch()
    assert literal(code, 0x451F0) == b'ADCL'
    for pc, name in ((0x184F08698, '_IORegistryEntryCreateCFProperty'),
                     (0x184F086AC, '_IORegistryEntrySearchCFProperty'),
                     (0x184FA8F78, '_io_registry_entry_get_property'),
                     (0x184F088DC, '_io_registry_entry_get_property_bin'),
                     (0x184FAB018, '_io_registry_entry_get_property_recursively'),
                     (0x184FACF5C, '_io_registry_entry_get_property_bin_buf')):
        v.label(IO, pc, name)
    v.check({0x184F086A8: 'b #0x184f086ac', 0x184F08738: 'bl #0x184fa8f78',
             0x184F08778: 'bl #0x184f088dc', 0x184F087E4: 'bl #0x184fab018',
             0x184F08808: 'bl #0x184facf5c'})


def audit():
    code = dict(slices())['arm64e']
    v = Images()
    check(v, code)
    totals = []
    for normal in (False, True):
        for full in (False, True, None):
            q = First(code, normal=normal, all_blocks=full)
            q.run()
            if full is None:
                continue
            totals.append(q.count)
            for analytics in (False, True):
                fw = Framework(v, analytics=analytics)
                fw.check('power', 0, 0)
                fw.check('block', 47, 0, q.header)
                assert fw.calls[-2:] == [('power', 0), ('block', 47, 288)]
    return dict(loader_counts=totals, missing_key_stops=2, framework_trials=8,
                stream_bytes=24448, copied_words=12096, live_order=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
