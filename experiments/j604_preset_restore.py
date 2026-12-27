"""Check the display preset callback chain on 26D5036l. Static files only.

Bounds are specific to the installed arm64e shared cache. No live framework
calls, client connections, user settings, calibration records or device I/O.
"""
import json
from pathlib import Path
import struct
import subprocess

import capstone

from bcal_preset_led_static import host_preset

LIB = '/System/Library'
SKY = LIB + '/PrivateFrameworks/SkyLight.framework/Versions/A/SkyLight'
PD = LIB + '/PrivateFrameworks/ProDisplayLibrary.framework/Versions/A/ProDisplayLibrary'
CA = LIB + '/Frameworks/QuartzCore.framework/Versions/A/QuartzCore'
FB = LIB + '/PrivateFrameworks/IOMobileFramebuffer.framework/Versions/A/IOMobileFramebuffer'
FOLDER = Path('/System/Volumes/Preboot/Cryptexes/OS/System/Library/dyld')
BASE = 0x180000000


def info(*args):
    return subprocess.check_output(['/usr/bin/dyld_info', '-arch', 'arm64e', *args], text=True)


class Images:
    """Resolve named display methods and the few inter-image stubs between them."""
    def __init__(self):
        for f, uuid in [(SKY, '3E253C07-1F7F-337C-87ED-FD6470DE0BD9'),
                        (PD, 'FFCE9227-1233-3B23-ACC8-72CDDC14EC36'),
                        (CA, 'D8F5E025-C50D-3305-904A-4C7A9BA102AA'),
                        (FB, 'F3A2E509-2787-3BDA-87B0-90E19D4A5287')]:
            assert info('-uuid', f).strip().endswith(uuid)
        self.maps = []
        self.md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
        for path in FOLDER.glob('dyld_shared_cache_arm64e*'):
            with path.open('rb') as stream:
                header = stream.read(4096)
            if not header.startswith(b'dyld_v1  arm64e'):
                continue
            off, count = struct.unpack_from('<II', header, 16)
            assert 0 < count <= 32 and off + count*32 <= len(header)
            for i in range(count):
                start, size, fileoff = struct.unpack_from('<QQQ', header, off + i*32)
                self.maps.append((start, start+size, path, fileoff))
        assert min(row[0] for row in self.maps) == BASE

    def read(self, addr, n):
        assert 0 < n < 65536
        for low, high, path, off in self.maps:
            if low <= addr and addr+n <= high:
                with path.open('rb') as f:
                    f.seek(off+addr-low)
                    result = f.read(n)
                assert len(result) == n
                return result
        raise ValueError(f'unmapped display address {addr:#x}')

    def ptr(self, addr):
        # On-disk target relative to the start of this cache.
        return BASE + (int.from_bytes(self.read(addr, 8), 'little') & ((1 << 34)-1))

    def instructions(self, start, end):
        code = {i.address: (i.mnemonic + ' ' + i.op_str).strip()
                for i in self.md.disasm(self.read(start, end-start), start)}
        assert len(code)*4 == end-start
        return code

    def check(self, expected):
        for pc, op in expected.items():
            got = self.instructions(pc, pc+4)[pc]
            assert got == op, (hex(pc), got, op)

    def label(self, image, addr, name):
        lines = info('-lookup_va', hex(addr), image).strip().splitlines()
        pc, sym = lines[-1].split(maxsplit=1)
        assert int(pc, 16) == addr and name in sym, (hex(addr), name)

    def stub(self, pc):
        ops = list(self.instructions(pc, pc+16).values())
        assert ops[0].startswith('adrp x17, #') and ops[1].startswith('add x17, x17, #')
        assert ops[2:] == ['ldr x16, [x17]', 'braa x16, x17']
        return self.ptr(sum(int(x.split('#')[1], 0) for x in ops[:2]))

    def table(self, addr, targets):
        for offset, entry in targets.items():
            assert self.ptr(addr+offset) == entry, (hex(addr), hex(offset))

    def returns(self, start, end, *, fallthrough=(), avoid=(), tails=(), noreturn=()):
        """Intra-function ordinary returns only. Calls are assumed to return.

        fallthrough marks conditional branches whose fall-through is stipulated.
        Ignore traps and exception tails. Do not equate reachability with a run.
        """
        ops = self.instructions(start, end)
        todo, seen, result = [start], set(), set()
        while todo:
            pc = todo.pop()
            if pc in avoid or pc in seen or pc in noreturn or pc == end:
                continue
            seen.add(pc)
            op = ops[pc]
            if op in ('ret', 'retab') or pc in tails:
                result.add(pc)
                continue
            if op.startswith(('brk ', 'braa ')):
                continue
            if op.startswith(('b ', 'b.', 'cb', 'tb')):
                if pc not in fallthrough:
                    target = int(op.split('#')[-1], 0)
                    assert start <= target < end, (hex(pc), op)
                    todo.append(target)
                if op.startswith('b '):
                    continue
            assert not op.startswith(('br ', 'braaz ', 'udf '))
            todo.append(pc+4)
        return result


def restore(m):
    # Saved preset is restored only if the prior restoration allowed it.
    m.check({
        0x182B0D848: 'bl #0x182ad6bf0',
        0x182AD6CD8: 'mov w20, #1', 0x182AD6CFC: 'mov w20, #0',
        0x182AD6F20: 'cbz w20, #0x182ad6f64', 0x182AD6F24: 'ldrb w8, [x19, #0xf58]',
        0x182AD6F28: 'tbz w8, #0, #0x182ad7114', 0x182AD6F2C: 'ldr w1, [x19, #0xe28]',
        0x182AD6F30: 'add x0, x19, #0xc50', 0x182AD6F34: 'bl #0x182908578',
        0x18290858C: 'mov x21, x1', 0x18290859C: 'bl #0x182bd4a0c',
        0x1829085A0: 'cmp x21, x0', 0x1829085A4: 'b.hs #0x1829085e8',
        0x1829085B0: 'mov x0, x21', 0x1829085B4: 'bl #0x182bd4a78',
        0x1829085B8: 'tbz w0, #0, #0x1829085e8', 0x1829085BC: 'ldr x0, [x19, #0x98]',
        0x1829085C0: 'cbz x0, #0x1829085fc', 0x1829085D4: 'ldr x8, [x16, #0x30]!',
        0x1829085DC: 'blraa x8, x16', 0x1829085E0: 'mov w0, #1', 0x1829085E8: 'mov w0, #0',
        0x182BD4C80: 'mov w0, #0', 0x182BD4CE0: 'cbz w0, #0x182bd4d1c',
        0x182BD4D04: 'str x22, [x8]', 0x182BD4D0C: 'mov w0, #1',
        0x182BD4D24: 'bl #0x188078300', 0x182BD4D28: 'cbz x21, #0x182bd4ce4',
    })
    m.label(PD, m.stub(0x188078300), '18updateActivePreset')
    # Distinguish the Internal and SDP functions. Both capture the same
    # display callback, but their boolean arguments differ. The third
    # (neither predicate true) returns without invoking it.
    for addr, flag in ((0x1E02214E8, '8Internal'), (0x1E02214E0, '3SDP')):
        m.label(PD, m.ptr(addr), 'PresetControlInterfaceO' + flag)
    m.label(PD, m.stub(0x188078360), 'presetControlInterface')
    m.check({
        0x182AC7800: 'stp x16, x21, [sp, #0xb0]', 0x182AC78C4: 'add x4, sp, #0xb0',
        0x182AC78DC: 'bl #0x1829068c8', 0x182AC78E0: 'add x0, x21, #0xc50',
        0x182AC78E4: 'add x1, sp, #0xd0', 0x182AC78E8: 'bl #0x182907fac',
        0x182906904: 'mov x22, x4', 0x182906914: 'mov x28, x0',
        0x182906958: 'str xzr, [x27, #0xc0]!', 0x18290695C: 'sub x9, x27, #0x40',
        0x182906968: 'stp x8, x9, [sp, #0x18]',
        0x182906EA0: 'bl #0x182bd42e8', 0x182906EA4: 'tbz w0, #0, #0x182906ed4',
        0x182BD42E8: 'adrp x0, #0x1e0221000', 0x182BD42EC: 'ldr x0, [x0, #0x4e8]',
        0x182BD42F4: 'adrp x0, #0x1e0221000', 0x182BD42F8: 'ldr x0, [x0, #0x4e0]',
        0x182BD4400: 'bl #0x188078360', 0x182BD4470: 'bl #0x188078720',
        0x182906EDC: 'bl #0x182bd42f4', 0x182906EE0: 'tbz w0, #0, #0x182906f10',
        0x182906EAC: 'mov x1, x22', 0x182906EE8: 'mov x1, x22',
        0x182907020: 'ldr x1, [sp, #0x20]', 0x182907024: 'bl #0x18290e8bc',
        0x182907110: 'ldr x1, [sp, #0x20]', 0x182907114: 'bl #0x18290e8bc',
        0x182907FEC: 'add x0, x20, #0x80', 0x182907FF0: 'add x1, x19, #0x80',
        0x18290E83C: 'ldr x0, [x0, #0x20]', 0x18290E840: 'mov w1, #1',
        0x18290E844: 'b #0x18290e848', 0x18290EC40: 'ldr x0, [x0, #0x20]',
        0x18290EC44: 'mov w1, #0', 0x18290EC48: 'b #0x18290e848',
        0x18290ED80: 'ret', 0x18290E868: 'strb w1, [sp, #7]',
        0x18290E880: 'ldr x8, [x16, #0x30]!', 0x18290E88C: 'blraa x8, x16',
    })
    for base, dst in [(0x1E227F888, 0x18290E83C), (0x1E227F8D0, 0x18290EC40),
                      (0x1E227F960, 0x18290ED80), (0x1E2288B90, 0x182B14230)]:
        m.table(base, {0x30: dst})
    m.label(PD, m.stub(0x188078720), 'PresetControlInterfaceO2ee')
    m.check({
        0x182BD42F0: 'b #0x182bd4300', 0x182BD42FC: 'b #0x182bd4300',
        0x182AC77E8: 'adrp x16, #0x1e2288000', 0x182AC77EC: 'add x16, x16, #0xb80',
        0x182AC77F0: 'add x16, x16, #0x10', 0x182AC78C0: 'add x0, sp, #0xd0',
        0x182906F14: 'adrp x16, #0x1e227f000', 0x182906F18: 'add x16, x16, #0x950',
        0x182906F38: 'ldr x1, [sp, #0x20]', 0x182906F3C: 'bl #0x18290e8bc',
        0x182906FB0: 'adrp x16, #0x1e227f000', 0x182906FB4: 'add x16, x16, #0x878',
        0x18290709C: 'adrp x16, #0x1e227f000', 0x1829070A0: 'add x16, x16, #0x8c0',
        0x182907FBC: 'mov x19, x1', 0x182907FC0: 'mov x20, x0',
        0x182907FF4: 'bl #0x18290eee4',
    })
    for pc, name in [(0x182AD6BF0, 'calibration_end'), (0x182908578, 'set_active_preset'),
                     (0x182AC76D8, 'update_preset_support'), (0x18290E8BC, 'swap'),
                     (0x18290EEE4, 'IFvvEEaS'), (0x1E2288B80, 'update_preset_support')]:
        m.label(SKY, pc, name)
    # After the update succeeds with a populated callback there is no
    # second comparison of old and new indices in the C++ adapter.
    path = m.instructions(0x1829085C4, 0x1829085DC)
    assert all(op.split()[0] in ('ldr', 'mov', 'movk', 'autda') for op in path.values())


def callback(m):
    # The stored boolean also controls further work *after* the commit.
    m.label(SKY, 0x1E2286ED8, 'SLCADisplay')
    m.table(0x1E2286EE8, {0x1A8: 0x182B11054, 0x620: 0x182B11708})
    for addr, text in [(0x182B11054, 'is_builtin'), (0x182B11708, 'supports_secure_indicators'),
                       (0x182ACC738, 'get_remaining_minimum_on_time'),
                       (0x182ADB2C8, 'wait_for_mot_to_expire'), (0x182732698, 'reschedule_callback'),
                       (0x182ADB40C, 'preset_update_mot_callback'), (0x182AC9838, 'apply_preset_update'),
                       (0x182AC7ABC, 'update_active_preset'), (0x182908B44, 'get_active_preset')]:
        m.label(SKY, addr, text)
    m.check({
        0x182B14244: 'ldrb w20, [x1]', 0x182B14248: 'ldr x19, [x0, #8]',
        0x182B14260: 'mov x17, #0x1a8', 0x182B14278: 'cbz w0, #0x182b142c8',
        0x182B1428C: 'mov x17, #0x620', 0x182B142A4: 'cbz w0, #0x182b142c8',
        0x182B142A8: 'bl #0x182acc738', 0x182B142AC: 'fcmp d0, #0.0',
        0x182B142B0: 'b.ls #0x182b142c8', 0x182B142C0: 'b.ne #0x182b142f0',
        0x182B142C4: 'bl #0x182adb2c8', 0x182B142EC: 'b #0x182ac9838',
        0x182B142F4: 'orr w8, w20, #0x100', 0x182B142F8: 'strh w8, [x19, #0xb50]',
        0x182B1430C: 'adrp x16, #0x182adb000', 0x182B14310: 'add x16, x16, #0x40c',
        0x182B14348: 'b #0x182732698', 0x182ADB428: 'bl #0x182acc738',
        0x182ADB430: 'b.le #0x182adb488', 0x182ADB484: 'b #0x182732698',
        0x182ADB488: 'ldrb w8, [x19, #0xb51]', 0x182ADB48C: 'tbz w8, #0, #0x182adb4a0',
        0x182ADB494: 'strb wzr, [x19, #0xb51]', 0x182ADB498: 'ldrb w9, [x19, #0xb4c]',
        0x182ADB49C: 'tbz w9, #0, #0x182adb4b0', 0x182ADB4AC: 'retab',
        0x182ADB4D4: 'b #0x182ac9838', 0x182AC98B4: 'bl #0x182ac7abc',
        0x182AC7B00: 'bl #0x182908b44', 0x182AC7B04: 'add x24, x23, #0xd18',
        0x182AC98B8: 'ldr x8, [x19, #0xd18]', 0x182AC98BC: 'cbz x8, #0x182acaa1c',
        0x182ACA490: 'mov x17, #0x1a8', 0x182ACA4A8: 'cbz w0, #0x182aca4b8',
        0x182ACA4B0: 'bl #0x18807d000', 0x182ACA4B4: 'tbnz w0, #0, #0x182aca4c0',
        0x182ACA4B8: 'ldr x0, [x19, #0x408]', 0x182ACA4BC: 'bl #0x188018490',
        0x188018490: 'adrp x1, #0x1f54b9000', 0x188018494: 'add x1, x1, #0xce0',
        0x188018498: 'b #0x188000800',
    })
    assert m.read(0x1F54B9CE0, 13) == b'commitPreset\0'
    m.label('/usr/lib/system/libsystem_darwin.dylib', m.stub(0x18807D000), '_os_variant_is_basesystem')
    m.label('/usr/lib/objc/libobjcMsgSend.dylib', 0x188000800, '_objc_msgSend')
    m.label('/usr/lib/system/libsystem_c.dylib', m.stub(0x188068140), '___stack_chk_fail')
    m.label('/usr/lib/system/libunwind.dylib', m.stub(0x188068090), '__Unwind_Resume')
    m.label(SKY, 0x182ACAF50, 'user_adjustment_update')
    m.check({0x182ACABA0: 'b #0x182acaf50', 0x182ACADF8: 'bl #0x188068140',
             0x182ACAF4C: 'bl #0x188068090'})
    # Account for the tail call on one boolean branch as well as the retab.
    # The other two exits lead to stack failure and exception unwinding.
    def normal_exits(conditions, skip_commit=False):
        return m.returns(0x182AC9838, 0x182ACAF50, fallthrough=conditions,
                         tails=(0x182ACABA0,), noreturn=(0x182ACADF8, 0x182ACAF4C),
                         avoid=(0x182ACA4BC,) if skip_commit else ())
    normal = {0x182AC98BC, 0x182ACA4B4}
    both = {0x182ACABA0, 0x182ACABE4}
    assert normal_exits(normal) == both
    assert not normal_exits(normal, True)
    for missing in normal:
        assert normal_exits(normal-{missing}, True) == both


def quartz(m):
    m.label(CA, 0x1E2D5A908, 'IOMFBServer')
    m.label(CA, 0x18E0F8614, 'IOMFBServer8run_loop')
    m.label(CA, 0x18E3B1CCC, 'IOMFBDisplay10set_preset')
    m.table(0x1E2D5A918, {0x190: 0x18E0F8614})
    for start, kind in [(0x1E2D4B5F8, 'AppleInternalDisplay'), (0x1E2D5DFD8, 'IOMFBDisplay')]:
        m.label(CA, start-16, kind)
        m.table(start, {0x558: 0x18E3B1CCC})
    m.check({
        0x18E30D514: 'ldr x19, [x8, #0x40]', 0x18E30D528: 'mov x17, #0x190',
        0x18E30D53C: 'blraa x8, x16', 0x18E0F8614: 'ldr x0, [x0, #0x4a8]',
        0x18E30D540: 'cbz x0, #0x18e30d594', 0x18E30D554: 'ldr x0, [x19, #0x58]',
        0x18E30D568: 'mov x17, #0x558', 0x18E30D590: 'braa x1, x16',
        0x18E30D59C: 'retab', 0x18E3B1E74: 'ldr x0, [x19, #0x64f8]',
        0x18E3B1E78: 'add x1, sp, #0x30', 0x18E3B1E7C: 'bl #0x190115f10',
    })
    # Confirm the Objective-C implementation, not just the selector string.
    listing = info('-disassemble', CA)
    assert '-[CAWindowServerDisplay commitPreset]:\n0x18E30D500 ' in listing
    span = (0x18E3B1CCC, 0x18E3B1F1C)
    assert m.returns(*span) == {0x18E3B1F14}
    assert not m.returns(*span, avoid=(0x18E3B1E7C,))
    m.label(FB, m.stub(0x190115F10), '_IOMobileFramebufferSetPreset')
    assert m.stub(0x1900F1AD0) == m.stub(0x188068140)
    assert host_preset() == {'selector': 62, 'bytes': 56}


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    images = Images()
    restore(images)
    callback(images)
    quartz(images)
    print(json.dumps({'static_only': True, 'callback_bool': {'Internal': True, 'SDP': False},
                      'deferred_update_possible': True, 'commit_with_preset_and_non_base_system': True,
                      'set_preset_block': 62, 'bytes': 56, 'live_exit_observed': None}))
