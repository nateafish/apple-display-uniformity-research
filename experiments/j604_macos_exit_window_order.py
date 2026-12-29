"""26D5036l J604, offline. NormalModeEnable and SetBlock are separate calls.

Inspect installed files. Execute DCP fragments on anonymous allocations in
Unicorn. No live service, property access, per-panel samples or device I/O.
"""
import json
import struct
import subprocess

import unicorn as uc
from unicorn.arm64_const import UC_ARM64_REG_PC

import bcal_hibernate_static as k
from bcal_boot_order_static import DISPLAY, MAIN, slot, verify
from bcal_loader_sources_static import LOADER, launch, literal, slices
from j604_bcal_gate import D, P, M, G, L, THREAD, T1, T2, POWER, Lab, image
from j604_macos_exit_window import begin, PENDING, FRAME, HEAD
from j604_preset_restore import Images, LIB

SP = D+0x6A000
OBJ, MAN, BUCKET, PROP = (D+p for p in (0x48000, 0x49000, 0x4A000, 0x4B000))
REG, CLOSURE, BODY = D+0x42000, D+0x43000, D+0x45000
ID = 124


def host():
    launch()
    b = dict(slices())['arm64e']
    assert [literal(b, i) for i in (0x450F0, 0x45150, 0x45170)] == [
        b'IOMFBLaunchFDRUserCal', b'NormalModeEnable', b'NormalModeActive']
    asm = subprocess.check_output(['/usr/bin/otool', '-arch', 'arm64e', '-tvV', str(LOADER)], text=True)
    ops = {int(s[:16], 16)-0x100000000: ' '.join(s[16:].split())
           for s in asm.splitlines() if s.startswith('00000001')}
    for pc, text in {
        0x1B74: 'add x1, x1, #0xe0', 0xAB8: '_IORegistryEntryCreateCFProperty',
        0xABC: 'cbz x0, 0x100000aec', 0xB04: 'bl 0x100000b08',
        0x1B78: 'bl 0x100000a38', 0x1B8C: 'orr w8, w8, #0x8',
        0x1B9C: 'add x1, x1, #0x140', 0x1BA0: 'bl 0x100000a90',
        0x1BA4: 'cbz w0, 0x100001bc4', 0x1BB4: 'tbz w8, #0x0, 0x100003794',
        0x1BBC: 'mov w1, #0x0', 0x1BC0: 'bl 0x1000037c8', 0x1BCC: 'tbz w8, #0x3, 0x100001bec',
        0x1BE8: '_IOMobileFramebufferRequestPowerChange', 0x37F0: '_kCFBooleanFalse',
        0x3800: 'add x1, x1, #0x140', 0x3804: '_IORegistryEntrySetCFProperty',
        0x380C: 'cbz w0, 0x100003824', 0x3814: 'add x1, x1, #0x160',
        0x381C: 'bl 0x100000a90', 0x3820: 'cbnz w0, 0x100003830', 0x382C: 'retab',
        0x3838: 'bl 0x100000b08', 0xB90: 'symbol stub for: _exit',
    }.items():
        assert text in ops[pc], (hex(pc), ops[pc])
    v = Images()
    io = LIB+'/Frameworks/IOKit.framework/Versions/A/IOKit'
    v.label(io, 0x184F15598, '_IORegistryEntrySetCFProperty')
    v.label(io, 0x184F15620, '_IORegistryEntrySetCFProperties')
    v.label(io, 0x184F156B8, '_io_registry_entry_set_properties')
    v.check({0x184F155F0: 'bl #0x184f15620', 0x184F1567C: 'bl #0x184f156b8',
             0x184F1575C: 'bl #0x188084c00'})
    # Assume the dictionary is delivered to the same Shim and accepted.
    b = k.boot_image()
    syms, _ = k.inspect(b)
    assert 'IOMobileFramebufferShim13setProperties' in syms[0x9B35F98]
    assert 'UnifiedPipeline213applyProperty' in syms[0x9B12BBC]
    assert 'DCPLink3rpc' in syms[0xAE8689C]
    k.pointer(b, 0x827C898+0x320, 0x9B35F98, 0x7C85)
    k.pointer(b, 0x827C898+0xE60, 0x9B12BBC, 0xC66C)
    k.pointer(b, 0x827DAA0+16+0x1B0, 0x9B38AA0, 0xC58B)
    k.pointer(b, 0x86310F8+ID*8, 0x7B17B9F)
    assert b.startswith(b'NormalModeEnable\0', 0x7B17B9F-k.BASE)
    for pc, target in ((0x9B403DC, 0xAE9ADA8), (0x9B403EC, 0xAE9A754),
                       (0x9B4039C, 0xAE9AD08), (0x9B404BC, 0xAE8689C)):
        k.stub(b, pc, target)
    # Type switch: 124 selects zero (OSBoolean), outside idle and tile cases.
    assert 0xAE9A7C0 + struct.unpack_from('<i', b, 0xAE9A7F8-k.BASE+ID*4)[0] == 0xAE9A7D4
    k.verify(b, {
        0xAE9AED8: 'b #0xae9ad80', 0xAE9AD8C: 'adrp x8, #0x8631000',
        0xAE9AD90: 'add x8, x8, #0xf8', 0xAE9AD94: 'ldr x0, [x8, w0, uxtw #3]',
        0xAE9A7A4: 'mov w8, #0', 0xAE9A7D8: 'mov x0, x8',
        0x9B35FB4: 'bl #0x9b275c0', 0x9B27694: 'bl #0x9b403dc',
        0x9B276FC: 'bl #0x9b403ec', 0x9B2770C: 'cbz w0, #0x9b27754',
        0x9B27784: 'blraa x8, x16', 0x9B27788: 'mov x27, x0',
        0x9B277A0: 'mov x17, #0x1b0', 0x9B277B4: 'movk x16, #0xc58b, lsl #48',
        0x9B38AD0: 'bl #0x9b4039c', 0xAE9AD0C: 'sub w8, w0, #0x144',
        0xAE9AD10: 'cmp w8, #0xc', 0xAE9AD14: 'cset w0, lo',
        0x9B38AD4: 'cbz w0, #0x9b38b50', 0x9B38B50: 'cmp w21, #2',
        0x9B38B58: 'cmp w21, #4', 0x9B38B60: 'cmp w21, #3',
        0x9B38B64: 'b.ne #0x9b38bd0', 0x9B38BD0: 'mov w0, #0',
        0x9B277BC: 'cbnz w0, #0x9b27854', 0x9B277C8: 'mov x17, #0xe60',
        0x9B277D8: 'mov x1, x24', 0x9B277DC: 'mov x2, x27',
        0x9B277E0: 'movk x16, #0xc66c, lsl #48', 0x9B277E4: 'blraa x8, x16',
        0x9B12BD4: 'stp w8, w1, [sp, #4]', 0x9B12BD8: 'str w2, [sp, #0xc]',
        0x9B12BE8: 'add x2, sp, #8', 0x9B12BEC: 'add x4, sp, #4',
        0x9B12BF0: 'mov w1, #0x3532', 0x9B12BF4: 'movk w1, #0x4133, lsl #16',
        0x9B12BF8: 'mov w3, #8', 0x9B12BFC: 'mov w5, #4',
        0x9B12C04: 'bl #0x9b404bc', 0x9B12C08: 'ldr w0, [sp, #4]',
    })


def registered(d, initial=1, m=None):
    pages = (0x1AC, 0x276, 0x28E, 0x19F, 0x1A0, 0x1A3, 0x1DD, 0x267, 0x268, 0x283, 0x289, 0x2A2,
             0x5, 0x2CF, 0x2D8, 0x32, 0x2C, 0x386, 0x385, 0x1DF, 0x1E8, 0x280, 0x28F, 0x294, 0x295, 0x296, 0x30B,
             0x30F, 0x310, 0x260, 0x261, 0x301, 0x28C)
    if m is None:
        m = Lab(d, (p << 12 for p in pages))
    else:
        for page in pages:
            p = page << 12
            if not any(lo <= p <= hi for lo, hi, _ in m.cpu.mem_regions()):
                m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
                m.cpu.mem_write(p, d[p:p+4096])
    m.go(0x19FFD8, 0x1A0A44, x23=int.from_bytes(b'A352', 'big'))
    assert m.reg(16) == 0x2A2084
    for table, off, entry, tag in (
        (DISPLAY, 0xA08, 0x28CCF4, 0x9DCD), (MAIN, 0x810, 0x261AEC, 0xBE3B),
        (MAIN, 0xA28, 0x2767C4, 0xBEEE), (DISPLAY, 0x8C8, 0x28E634, 0xB749),
        (MAIN, 0x750, 0x30FFEC, 0x640A), (MAIN, 0xA30, 0x2606A4, 0xB85B),
        (DISPLAY, 0x530, 0x2960F0, 0xFC49)):
        slot(d, table, off, entry, tag)
    slot(d, DISPLAY, 0x6B8, 0x289A80, 0x79AB)
    slot(d, 0x878718, 0x10, 0x1DD768, 0xFE75)
    slot(d, 0x89DB90, 0x10, 0x1A354C, 0x996)
    verify(d, {0x2A211C: 'ldr x0, [x10, x9]', 0x2A2124: 'ldr x16, [x0, #-0x10]!',
               0x2A2128: 'ldp w1, w2, [x2]', 0x2A2138: 'mov x17, #0x6b8',
               0x2A2144: 'movk x16, #0x79ab, lsl #48', 0x2A2148: 'blraa x8, x16',
               0x2A214C: 'bl #0x1de370', 0x2A2150: 'str w0, [x20]'})
    m.put(D+0x6330, P)
    m.put(D+0x6560, OBJ)
    m.put(HEAD+8, HEAD)
    m.go(0x283658, 0x283668, x19=D)
    m.go(0x28366C, 0x283690, x0=MAN)
    m.go(0x2836A0, 0x2836A8)
    m.go(0x2836AC, 0x2836BC, x0=BUCKET)
    m.go(0x2836C0, 0x2836D8)
    m.go(0x1DD768, 0x1DD76C)
    m.go(0x2667AC, 0x2667B0, x19=P)
    m.go(0x267614, 0x1A31EC, x0=initial, sp=SP)
    m.go(0x1A31F0, 0x1A3234, x0=PROP)
    m.go(0x1A3270, 0x1DD39C)
    assert m.get(PROP+8) == P and m.get(PROP+0x28) == MAN
    assert m.get(PROP+0x40, 'B') == initial and m.get(PROP+0x48) == 0x268400
    return m


def mode_call(m, blocked=False, rc=0, defer=False, switch=None):
    m.put(THREAD, T2)
    m.go(0x289A80, 0x1DD9C4, x0=D, x1=ID, x2=0, sp=SP)
    m.go(0x1A354C, 0x1A3550)
    m.go(0x1DD9D4, 0x1A3894 if blocked else 0x1A37EC)
    if blocked:
        assert m.reg(0) == L+8 and m.state() == (T1, 2)
        assert m.get(PROP+0x40, 'B') == 1
        return
    assert m.state() == (T2, 1)
    m.go(0x1A37EC, 0x1A38F4)
    assert (m.reg(0), m.reg(1), m.reg(8)) == (P, PROP, 0x268400)
    assert m.get(m.reg(2), 'I') == 1 and not m.get(PROP+0x40, 'B')
    if defer:
        return deferred(m)
    if switch is not None:
        saved = m.cpu.context_save()
        deferred(m, switch=switch)
        m.cpu.context_restore(saved)
    # Supply the callback result. No observer list.
    m.go(0x1A38F8, 0x1A3944, x0=rc)
    assert m.get(PROP+0x40, 'B') == int(bool(rc))
    m.go(0x1A37F0, 0x1A3824)
    assert m.state() == (0, 0) and m.reg(20) == rc


def drop(m, thread, depth, channel):
    assert (m.reg(0), m.reg(1)) == (G, channel) and m.state() == (thread, depth)
    m.go(0x27D794, 0x27D7A4, x21=G, x22=channel)
    assert (m.reg(0), m.reg(1)) == (L, channel)
    m.go(0x32CC4, 0x32D30, sp=D+0x67000)
    m.go(0x32D40, 0x32D54)
    assert m.state() == (0, 0) and m.reg(21) == depth
    return m.cpu.context_save()


def deferred(m, *, thread=T2, depth=1, current=4, switch=None):
    # Stream present, current and target initially equal, timings enabled.
    # The exit property restore goes 2 -> 4, the loader goes 4 -> 2. Skip the
    # display status refresh, use zero in the returned byte, no other work.
    value, target = (1, 4) if current == 2 else (0, 2)
    m.put(D+0x6380, D+0x39000)
    m.put(P+0x3EB0, current, 'I')
    m.put(P+0x3EB4, current, 'I')
    m.put(D+0x6101, 1, 'B')
    m.go(0x268400, 0x268440)
    m.go(0x28CCF4, 0x28CD08)
    m.go(0x28CD0C, 0x28CD20)
    m.go(0x268458, 0x26846C)
    m.go(0x261AEC, 0x261AF0)
    m.go(0x268484, 0x268498)
    m.go(0x2767C4, 0x2767D4)
    m.go(0x28E634, 0x28E638)
    m.go(0x2684B0, 0x2684C0)
    m.go(0x2684D0, 0x2684DC)
    m.go(0x30FFEC, 0x310020)
    m.go(0x310030, 0x310040)
    m.go(0x2606A4, 0x2606A8)
    assert m.reg(0) == MAN
    m.go(0x310044, 0x1AC0D0)
    assert m.reg(0) == PROP
    m.go(0x1A354C, 0x1A3550)
    m.go(0x1AC0E0, 0x1AC12C)
    assert m.reg(0) == value
    m.go(0x310050, 0x310070)
    m.go(0x310078, 0x31007C)
    m.go(0x310090, 0x310180, x0=1)
    assert (m.reg(21), m.reg(22), m.reg(25)) == (current, value, target)
    m.go(0x310184, 0x3101A4)
    m.go(0x2960F0, 0x2960FC)
    m.go(0x3101BC, 0x310200)
    m.go(0x310204, 0x30B714)
    assert (m.reg(0), m.reg(2)) == (P, target)
    if switch is not None:
        return switch(m, target)
    m.go(0x30B714, 0x30B794)
    m.go(0x30B798, 0x30B9D4)
    m.go(0x30B9D8, 0x30BA00)
    m.go(0x30BA04, 0x30BA2C)
    assert m.reg(0) == D and m.get(P+0x3EB8, 'I') == target
    assert m.get(P+0x3F61, 'B') == 1 and m.get(PENDING) == FRAME
    caller = m.cpu.context_save()
    m.go(0x301B88, 0x301B94, x0=P+0x10)
    m.go(0x261A44, 0x261A58)
    m.go(0x26048C, 0x26049C, x0=P)
    m.go(0x28CE5C, 0x28CECC)
    m.go(0x29490C, 0x294940, x19=D)
    m.go(0x30F5C4, 0x30F5D0)
    assert m.reg(0) == 1
    m.go(0x294964, 0x2949D8)
    m.cpu.context_restore(caller)
    m.go(0x30BA4C, 0x30BA58)
    m.go(0x30BA80, 0x30BA8C)
    drop(m, thread, depth, P+0x3EB8)


def pause(m):
    # A separately selected eligible frame AFTER cleanup. T1 holds two
    # levels. No assertion that the scheduler supplied it during a real exit.
    m.enter(POWER, T1)
    m.enter(POWER, T1)
    begin(m, 3)
    m.put(SP+0x68, D+0x59F5)
    m.go(0x28F62C, 0x28F768, x19=D, sp=SP)
    m.go(0x28F7BC, 0x28F82C, x0=0)
    m.go(0x28F854, 0x28F860, x22=G)
    return drop(m, T1, 2, D+0x6370)


# Synthetic descriptor for testing receipt only. No archived samples or
# checksums. The byte patterns serve only to detect whether a copy occurred.
BLM, DATA = D+0x80000, D+0x50000
ACTIVE, VALID, WORK = BLM+0xC0, BLM+0x1D0, BLM+0xF9C
N = 36*56


def prepare(m):
    m.cpu.mem_map(BLM, 0x30000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    m.put(BLM+0x2485C, 36, 'I')
    m.put(BLM+0x24860, 56, 'I')
    m.go(0x2CFA98, 0x2CFADC, x0=REG, x19=BLM, x20=M)
    m.go(0x2CFAEC, 0x2CFB28)
    assert (m.get(REG+0x1C, 'I'), m.get(REG+0x38, 'I')) == (47, 288)
    m.put(BODY, 1, 'I')
    m.put(BODY+12, 1, 'I')
    for offset, n in ((0x18, 12), (0x30, 12), (0x48, 5)):
        for i in range(n):
            m.put(BODY+offset+2*i, i+1, 'H')
    for offset in (0xE2, 0xF0, 0xFC):
        m.put(BODY+offset, 1, 'B')
    m.put(BODY+0x10C, 16384, 'I')
    m.put(BODY+0x110, DATA)
    m.put(BODY+0x118, N, 'I')
    m.put(CLOSURE+0x20, M)
    m.put(CLOSURE+0x28, BODY)
    m.put(CLOSURE+0x30, 288)


def submit(m, marker, blocked=False):
    old = m.cpu.mem_read(WORK, 4*N)
    before = m.state()
    old_valid = m.get(VALID, 'B')
    active = m.get(ACTIVE, 'B')
    m.cpu.mem_write(DATA, bytes([marker])*(4*N))
    m.put(THREAD, T2)
    m.go(0x1DCDF4, 0x1DCE10, x0=CLOSURE, x1=REG, x2=DATA, x3=16384)
    assert m.reg(5) == G
    m.go(0x1DCE20, 0x1DCE30)
    m.go(0x2D77F4, 0x2D7950 if blocked else 0x2D7908, sp=D+0x74000)
    if blocked:
        assert m.reg(0) == L+8 and m.state() == before == (T1, 2)
        assert m.get(VALID, 'B') == old_valid and m.cpu.mem_read(WORK, 4*N) == old
        return 'waiting'
    assert m.state() == (T2, 1)
    m.go(0x2D7908, 0x2D7C5C)
    assert (m.reg(0), m.reg(1), m.reg(4), m.reg(5)) == (BLM, BODY, DATA, 16384)
    m.cpu.emu_start(0x2D7C5C, 0x2D790C, count=50000)
    assert m.cpu.reg_read(UC_ARM64_REG_PC) == 0x2D790C
    assert m.state() == (T2, 1)
    m.go(0x2D790C, 0x2D7894)
    assert m.state() == before == (0, 0)
    assert m.reg(0) == (0x8000000B if active else 0)
    assert m.get(VALID, 'B') == 1-active
    assert m.cpu.mem_read(WORK, 4*N) == (old if active else bytes([marker])*(4*N))
    return 'rejected' if active else 'accepted'


def ready(d):
    m = registered(d)
    prepare(m)
    assert submit(m, 1) == 'accepted'
    m.put(ACTIVE, 1, 'B')
    return m


def resume(m, paused):
    m.cpu.context_restore(paused)
    m.put(THREAD, T1)
    m.go(0x32D60, 0x32D88)
    assert m.state() == (T1, 2)


def order(d):
    m = ready(d)
    m.enter(POWER, T1)
    m.enter(POWER, T1)
    mode_call(m, blocked=True)
    assert m.get(VALID, 'B') == 1
    m = ready(d)
    pause(m)
    mode_call(m, defer=True)
    assert m.get(VALID, 'B') == 1 and m.state() == (0, 0)
    m = ready(d)
    pause(m)
    mode_call(m, rc=0x8000000B)
    assert m.get(PROP+0x40, 'B') == 1
    result = {}
    for normal in (False, True):
        for take in (False, True):
            m = ready(d)
            paused = pause(m)
            if normal:
                mode_call(m)
            # Supply all successful host returns, including power request.
            # No assumption that the asynchronous power job has executed.
            if take:
                resume(m, paused)
            key = ('A352_then_' if normal else '')+'47_'+('after_relock' if take else 'during_wait')
            result[key] = submit(m, 2, blocked=take)
            assert result[key] == ('waiting' if take else 'rejected')
    return result


def audit():
    host()
    d = image()
    return dict(held_A352='waiting', mode_4_to_2_wait='A352_not_returned',
                callback_error='rolled_back', order=order(d), live_receipt=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
