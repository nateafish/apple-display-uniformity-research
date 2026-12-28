"""J604 26D5036l. A mode reply orders work, but does not measure BLM.

Use matched local images and one synthetic DCP object per case. iBoot is
inspected statically. Only the two known reply handlers, gate operations
and selected timing logic run on emulated RAM. No remote or device I/O.
"""
import hashlib
import json
import struct

import unicorn as uc

from bcal_boot_order_static import (IBOOT_DIGEST, SERVICE, cfg, dcp_file, dispatch, long_resources,
                                    mandatory, mode_request, reachable, slot, verify)
from bcal_iboot_vendor_static import reply
from j604_bcal_gate import D, L, T1, T2, THREAD
from j604_first_pipe import ACTIVE, TIME, timings
from j604_first_replay import Pipe
from j604_first_serial import BASE, REGISTRY, REPLY, SERVICE_OBJ, STATE, bind, start
from j604_ucal_panel import Lab

WIDTH, HEIGHT = SERVICE_OBJ-0x1764, SERVICE_OBJ-0x1760


def iboot():
    ib = dcp_file("*/boot/*/usr/standalone/firmware/iBoot.img4", expected_size=3108104, macho=False)
    assert hashlib.sha256(ib).hexdigest() == IBOOT_DIGEST
    long_resources(ib)
    reply(ib)
    verify(ib, {
        0x10098C: 'movk x8, #0x40, lsl #32', 0x100990: 'stp x8, x27, [sp, #0xa0]',
        0x100A2C: 'cbnz w0, #0x100b80', 0x100B84: 'b #0x100b08',
        0x100A68: 'mov x8, #0x18', 0x100A6C: 'movk x8, #0x10, lsl #32',
        0x100A70: 'stp x8, x26, [sp, #0x1c8]', 0x100AF0: 'bl #0x1271d4',
        0x100AF4: 'cbz w0, #0x100b14', 0x100B0C: 'mov w0, #0',
        0x100B10: 'b #0x100b48', 0x100B28: 'ldrh w8, [x26, #0xc]',
        0x100B2C: 'strh w8, [x9, #0xd0]', 0x100B30: 'ldrh w8, [x26, #0xe]',
        0x100B34: 'strh w8, [x9, #0xd2]', 0x100B44: 'mov w0, #1',
        0x100B4C: 'bl #0x101464', 0x100B60: 'bl #0x101630', 0x100B68: 'retab',
        0x198D40: 'tbz w0, #0, #0x199274', 0x198D70: 'bl #0x100890',
        0x1008CC: 'ldrh w11, [x0, #0xd0]', 0x1008E0: 'ldrh w9, [x0, #0xd2]',
        0x198D78: 'cbz w25, #0x199284', 0x198D80: 'cbz w20, #0x199284',
    })
    g = cfg(ib, 0x1008FC, 0x100B90)
    mandatory(g, 0x1008FC, 0x100B44, 0x100988, 0x100A28, 0x100A2C, 0x100A68,
              0x100AF0, 0x100AF4, 0x100B2C, 0x100B34)
    for failure in (0x100B80, 0x100AF8):
        mandatory(g, failure, 0x100B68, 0x100B0C)
        assert not reachable(g, failure, 0x100B44)
    assert not reachable(g, 0x100B80, 0x100AF0)


def check(d):
    dispatch(d)
    mode_request(d)
    slot(d, SERVICE, 0x138, 0x281474, 0x2C78)
    slot(d, SERVICE, 0x130, 0x2814E4, 0x655A)
    addr = 0x3392C8+struct.unpack_from('<i', d, 0x33981C+4*24)[0]
    if addr == 0x3392D4:
        addr = 0x3392F4+struct.unpack_from('<i', d, 0x3398A0+4*24)[0]
    assert addr == 0x339770
    verify(d, {
        0x339418: 'b #0x3397cc', 0x3397CC: 'mov w22, w0', 0x3397D0: 'b #0x3391a0',
        0x3391D4: 'mov w2, w22', 0x3391F0: 'blraa x9, x17',
        0x339774: 'add x2, x21, #8', 0x339778: 'bl #0x1b3ce8',
        0x33977C: 'mov w8, #0x10', 0x339804: 'cmp w0, #0', 0x339808: 'csel w22, wzr, w26, ne',
        0x1B3DC4: 'casa x11, x10, [x20]', 0x1B3E00: 'bl #0x1b3e70',
        0x1B3E2C: 'casl x10, x8, [x20]', 0x1B3E5C: 'bl #0x38c6b8',
        0x1B3EB4: 'blraa x8, x16', 0x1B3EE0: 'blraa x8, x17',
        0x27F4EC: 'cbnz w8, #0x27f734', 0x27F738: 'mov w0, wzr',
        0x1B119C: 'blraa x9, x17', 0x1B11A0: 'mov w21, wzr', 0x1B1488: 'mov w0, w21',
    })
    reply_path = cfg(d, 0x33917C, 0x339818)
    mandatory(reply_path, 0x339414, 0x3391F0, 0x3397CC, 0x3391A0, 0x3391D4)
    mandatory(reply_path, 0x339778, 0x3391F0, 0x339804, 0x339808, 0x3391D4)
    mandatory(cfg(d, 0x1B3CE8, 0x1B3E70), 0x1B3CE8, 0x1B3E2C,
              0x1B3DC4, 0x1B3DFC, 0x1B3E00, 0x1B3E10)
    assert WIDTH == D+0x4304 and HEIGHT == D+0x4308


def cached_size(m, blocked=False):
    m.put(THREAD, T2)
    m.go(0x1B3CE8, 0x1B3E5C if blocked else 0x1B3E00,
         x0=REGISTRY, x1=STATE, x2=REPLY+8, sp=BASE+0x7000)
    assert m.reg(20) == L+8
    if blocked:
        assert m.reg(0) == L+8 and m.state() == (T1, 1)
        return
    assert (m.reg(0), m.reg(1), m.reg(2)) == (D, SERVICE_OBJ, REPLY+8)
    assert m.state() == (T2, 1)
    m.go(0x1B3E70, 0x1B3E94)
    m.go(0x281474, 0x2814E0, x0=SERVICE_OBJ)
    m.go(0x1B3EB8, 0x1B3EC8)
    m.go(0x2814E4, 0x281550, x0=SERVICE_OBJ)
    m.go(0x1B3EE4, 0x1B3F0C)
    code = m.reg(0)
    m.go(0x1B3E04, 0x1B3E54)
    assert m.state() == (0, 0) and m.reg(0) == int(code == 0)
    size = struct.unpack('<2H', m.cpu.mem_read(REPLY+12, 4))
    m.go(0x33977C, 0x3391A0, x26=0xE00002BC)
    assert m.reg(22) == (0 if not code else 0xE00002BC)
    return size, code


def trial(lab, enable, cached, status):
    pipe = Pipe(lab)
    m = pipe.m
    bind(m, lab.d)
    for p in (0x1B1000, 0x1B3000, 0x339000):
        if any(a <= p <= b for a, b, _ in m.cpu.mem_regions()):
            assert m.cpu.mem_read(p, 4096) == lab.d[p:p+4096]
            continue
        m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.cpu.mem_write(p, lab.d[p:p+4096])
    # Pre-existing dimensions are an input, not inferred from the mode.
    for addr, value in zip((WIDTH, HEIGHT), cached, strict=True):
        m.put(addr, value, 'I')
    saved = start(m, 'mode', T1)
    assert m.state() == (T1, 1)
    cached_size(m, blocked=True)
    m.cpu.context_restore(saved)
    m.put(THREAD, T1)
    if not status:
        # Assume the request reaches the service method with w1=0.
        m.put(D+0x60E4, int(not enable), 'I')
        m.go(0x27F490, 0x27F4F0 if enable else 0x27F734, x0=SERVICE_OBJ, x1=0)
        if enable:
            m.put(D+0x60EB, 1, 'B')
            m.put(D+0x4734, 1, 'I')
            # Active controller, no auxiliary failures or pending changes.
            m.go(0x27F510, 0x27F550, x0=1)
            m.go(0x27F5BC, 0x27F5C4)
            assert (m.reg(0), m.reg(1)) == (D, 1)
            resume = m.cpu.context_save()
            assert timings(m, *pipe.config, changed=False, video=False)[-1] == 'active'
            m.cpu.context_restore(resume)
            # Skip calls after the selected timing work, including backlight I/O.
        m.go(0x27F734, 0x27F750)
        m.go(0x27F4A8, 0x27F4B0)
        assert not m.reg(0)
        m.go(0x1B11A0, 0x1B11A4)
        m.go(0x1B1488, 0x1B148C)
        assert not m.reg(0)
    # Other return statuses are supplied directly as error controls.
    m.cpu.context_restore(saved)
    assert m.state() == (T1, 1)
    m.go(0x33A5C8, 0x33A624, x0=status)
    assert m.state() == (0, 0)
    m.go(0x339418, 0x3391A0)
    assert m.reg(22) == (0xE00002BC if status else 0)
    assert m.get(TIME, 'B') == m.get(ACTIVE, 'B') == enable
    if status:
        return dict(mode_ok=False, dimensions=None, active=m.active())
    size, code = cached_size(m)
    assert size == tuple(v & 0xFFFF for v in cached)
    assert code == (0 if all(size) else 0x8000000A)
    assert m.active() == enable
    return dict(mode_ok=True, dimensions=size, size_ok=not code, active=m.active())


def audit():
    iboot()
    lab = Lab()
    check(lab.d)
    out = [trial(lab, on, dims, 0) for dims in
           ((3024, 1964), (65536, 1964), (3024, 65536)) for on in (False, True)]
    out.append(trial(lab, False, (3024, 1964), 0x8000000A))
    assert out[0]['size_ok'] and out[1]['size_ok'] and out[0]['active'] != out[1]['active']
    return out


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
