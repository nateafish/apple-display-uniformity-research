"""J604 26D5036l. Compare host/DCP stream selection during D103.

Local emulation only. Compose message headers in anonymous RAM, without
copying payloads. No live services, power, property, display or device I/O.
Use the existing exit model for the display lock. Start at the Link for each
request and stop before any gated property or block handler is executed.
"""

import unicorn as uc
import unicorn.arm64_const as arm

import bcal_hibernate_static as kc
from bcal_loader_sources_static import USER_KEY, launch
from j604_bcal_gate import D, G, L, BLOCK, THREAD, T1, T2, image
from j604_macos_notify_wait import (
    RPC, POOL, TOP, D103, busy, init, slot_at, lane_at,
)

AP, ARG, HS, IN, BUF = (D+x for x in (0x54000, 0x55000, 0x56000, 0x57000, 0x5b000))
MSG, BG = D+0x47000, D+0x4e000
TAG = {'A352': (8, 4, 0x2a2084), 'A491': (0x106c, 4, 0x1f5b58)}
HOST_EXIT, HOST_OTHER = 101, 202


def host_start(m, k):
    for page in (0xae7e000, 0xae7f000, 0xae80000, 0xae81000):
        m.cpu.mem_map(page, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.cpu.mem_write(page, k[page-kc.BASE:page-kc.BASE+4096])
    m.go(0xae8101c, 0xae81020, x19=AP-0x1f0)
    assert not m.get(AP+0x70, 'I')
    m.put(AP+0x48, 64, 'I')
    for i in range(8):
        m.put(AP+0x78+i*0x68+8, BUF)
        m.put(AP+0x78+i*0x68+0x14, 0x8000, 'I')


def request(m, tag, tid, expect=None):
    a, b, _ = TAG[tag]
    opcode = int.from_bytes(tag.encode(), 'big')
    m.go(0xae7fccc, 0xae7e218, x0=AP-0x1f0, x1=opcode, x2=IN, x3=a, x4=IN+0x1200,
         x5=b, sp=HS)
    assert m.reg(19) == AP
    m.go(0xae7e338, 0xae7e34c, x0=tid)
    sp = m.cpu.reg_read(arm.UC_ARM64_REG_SP)
    m.go(0xae8034c, 0xae803d0 if expect is None else 0xae8045c, x0=sp)
    if expect is None:
        assert not m.get(m.get(sp+0x18))
        return
    i, fresh = expect
    slot = AP+0x78+i*0x68
    assert m.get(m.get(sp+0x18)) == slot and m.get(m.get(sp+0x10), 'B') == fresh
    assert m.get(slot+0x38) == tid and m.get(slot+0x60, 'I') == 1
    # Return from the host selector, omitting the service's gate wrapper.
    m.go(0xae7e3b0, 0xae7e3fc, x0=0, x19=AP, x20=sp+0x80, x29=sp+0x70)
    m.go(0xae7fe34, 0xae7fe78 if not fresh else 0xae7ff48, x0=sp)
    if not fresh:
        m.go(0xae7fea8, 0xae7ff48)  # omit nested call telemetry
    assert m.reg(1) == slot and m.reg(3) == 12+a
    m.go(0xae7ff4c, 0xae80020)
    assert m.reg(2) == a
    offset = m.reg(28)
    header = bytes(m.cpu.mem_read(BUF+offset, 12))
    assert header == opcode.to_bytes(4, 'little')+a.to_bytes(4, 'little')+b.to_bytes(4, 'little')
    # Only metadata crosses into the DCP model. No payload copy.
    m.go(0xae80024, 0xae8004c)
    m.go(0xae80050, 0xae80720)
    wire = m.reg(8)
    assert wire == (a+b+12) << 32 | offset << 16 | i << 10 | fresh << 9 | 2
    return wire, header


def dcp_start(m, first, later):
    m.put(RPC+0x4c, 1, 'B')
    # Build one record for the general callback and four workers.
    m.go(0x337644, 0x337690, x0=0)
    m.go(0x337694, 0x33769c, x0=0)
    for j in range(4):
        m.go(0x337748, 0x337790, x27=j, x21=RPC)
        m.go(0x337794, 0x3377b0, x0=0, x26=slot_at(0), x22=j+4, x28=4-j)
    for j in range(4):
        slot, lane = slot_at(j+4), lane_at(j+4)
        event = m.get(slot+0x50)
        assert event == 0xb2fd50+0x38*j
        assert m.get(event+8) == RPC and m.get(event+16) & 0xffffffff == 0x1a182c
        m.go(0x329f8, 0x32a1c, x19=lane)
        m.go(0x32b60, 0x32bf0, x19=lane, x20=event)
        # Provide distinct worker identities at startup.
        thread = T1 if j == first else T2 if j == later else D+0x6d000+0x20*j
        m.put(thread+0x10, (723 if j == first else 724 if j == later else 770+j))
        m.put(lane, thread)
        m.put(slot+0x18, MSG)
        m.put(slot+0x24, 0x8000, 'I')
    m.go(0x3377b4, 0x337860, x25=lane_at(0), x26=slot_at(0), x21=RPC)
    assert m.get(slot_at(first+4)+0x38) == 723
    if later is not None and later != first:
        assert m.get(slot_at(later+4)+0x38) == 724
    m.put(THREAD, D+0x6c000)


def dispatch(m, packet, tag, i, nested=None):
    wire, header = packet
    slot, lane = slot_at(4+i), lane_at(4+i)
    m.put(THREAD, D+0x6c000)  # message thread
    m.go(0x1a1b38, 0x1a1bfc if nested else 0x2d668, sp=BG, x0=RPC, x1=wire)
    if nested:
        assert m.reg(0) == 0 and m.get(m.get(RPC+0x58)+1, 'B') == 1
        # The general callback reads the pending message. It signals the
        # existing waiter on this lane rather than allocating a worker.
        m.go(0x1a1c58, 0x1a1c90, x0=RPC, sp=BG)
        m.put(m.reg(1), wire)
        m.go(0x1a1c94, 0x1a256c, x0=0)
        assert m.reg(0) == slot and m.get(slot+0x48) == wire
        m.go(0x1a2570, 0x1a21a0)
        assert not any(busy(m, lane))
        m.cpu.context_restore(nested)
        m.put(THREAD, T1)
        m.go(0x32ca8, 0x19fd74)
        assert busy(m, lane) == (T1, 4)
    else:
        assert m.reg(0) == lane+0x18 and m.get(slot+0x48) == wire
        m.go(0x2d680, 0x2d6f0)
        tid = m.get(lane)
        m.put(THREAD, tid)
        m.go(0x32818, 0x3286c, sp=BG, x19=lane, x20=lane+0x18, x23=lane+0x30, x25=1)
        assert m.reg(0) == RPC and m.reg(8) & 0xffffffff == 0x1a182c
        m.go(0x3286c, 0x19fd74)
        assert busy(m, lane) == (tid, 2)
    assert m.get(m.reg(0)+8) == slot
    m.go(0x19fd74, 0x19fbe8)
    offset = (wire >> 16) & 65535
    assert m.reg(0) == offset and m.reg(1) == 12
    m.cpu.mem_write(m.get(slot+0x18)+offset, header)
    m.go(0x19fde4, 0x1a08d4)
    assert m.reg(24) & 0xffffffff == TAG[tag][2]
    m.go(0x1a08d8, 0x1a0914)
    assert (m.reg(3), m.reg(5)) == TAG[tag][:2]


def wait_on_d103(m, i):
    # Assume the outer set-block dispatch reached preset exit. Run the
    # nested request on the existing channel, preserving its worker's gate.
    lane, slot = lane_at(i+4), slot_at(i+4)
    assert busy(m, lane) == (T1, 2)
    m.go(0x27628c, 0x19f014, sp=TOP)
    m.go(0x19f014, 0x1a1068)
    m.go(0x1a1068, 0x19fbe8)
    assert m.reg(19) == slot and busy(m, lane) == (T1, 3)
    m.go(0x19f634, 0x19fc58)
    assert m.get(m.get(slot+8), 'I') == D103
    m.go(0x19f80c, 0x19fd40)
    wire = m.reg(1)
    assert wire == 12 << 32 | i << 10 | 2
    m.go(0x19fd44, 0x32c54, x0=0)
    m.go(0x32c54, 0x2cd8c)
    m.go(0x32c90, 0x32ca4)
    assert m.reg(21) == 3 and not any(busy(m, lane)) and m.state() == (T1, 1)
    saved = m.cpu.context_save()
    # Host's stream UID lookup and nested call, once notified.
    ap_slot = AP+0x78+i*0x68
    m.put(ARG, AP)
    m.put(ARG+8, (wire >> 10) & 63, 'I')
    m.put(ARG+12, (wire >> 8) & 1, 'I')
    m.put(ARG+16, ARG+32)
    m.put(ARG+24, ARG+40)
    m.go(0xae81f44, 0xae81ff0, x0=ARG)
    assert m.get(ARG+40) == ap_slot and not m.get(ARG+32, 'B')
    m.put(ap_slot+0x48, wire)
    m.go(0xae80108, 0xae8089c, x19=ap_slot, x20=AP, x23=0xc3, sp=HS)
    assert m.reg(1) == ap_slot and not m.reg(2)
    return saved


def check(k):
    launch()
    names, _ = kc.inspect(k)
    kc.stub(k, 0xae8f1e4, 0xbea7278)
    assert names[0xbea7278] == '_current_thread'
    assert 'D103_callback' in names[0x9b3c100]
    assert 'rpc_nested_callee' in names[0xae8089c]
    assert k.startswith(USER_KEY+b'\0', 0x76a2e1d-kc.BASE)
    kc.verify(k, {
        0x9b3c134: 'bl #0x9b28a98', 0x9b3c138: 'mov w0, #0',
        0x9b28b24: 'adrp x1, #0x76a2000', 0x9b28b28: 'add x1, x1, #0xe1d',
        0x9b28b30: 'mov w2, #1', 0x9b28b38: 'blraa x8, x16',
        0x9b28b64: 'ldr x16, [x16, #0x5e0]', 0x9b28b6c: 'mov w1, #0',
        0x9b28b94: 'braa x16, x17', 0xae7e334: 'bl #0xae8f1e4',
        0xae7e384: 'adrp x16, #0xae80000', 0xae7e388: 'add x16, x16, #0x32c',
        0xae7e428: 'adrp x16, #0xae7f000', 0xae7e42c: 'add x16, x16, #0xe34',
        0xae80088: 'mov w23, #0xc3', 0xae80138: 'bl #0xae8089c',
        0xae7c17c: 'mov w1, #0x3931', 0xae7c180: 'movk w1, #0x4134, lsl #16',
        0xae7c188: 'mov w3, #0x106c', 0xae7c18c: 'mov w5, #4',
        0x9b12bf0: 'mov w1, #0x3532', 0x9b12bf4: 'movk w1, #0x4133, lsl #16',
        0x9b12bf8: 'mov w3, #8', 0x9b12bfc: 'mov w5, #4',
    })


def compare(k, d, tag, first, later):
    m = init(d, 1)
    m.cpu.mem_map(0x1a3000, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.cpu.mem_write(0x1a3000, d[0x1a3000:0x1a4000])
    host_start(m, k)
    dcp_start(m, first, later)
    for j in range(first):
        m.put(AP+0x78+j*0x68+0x60, 1, 'I')
    dispatch(m, request(m, 'A491', HOST_EXIT, (first, 1)), 'A491', first)
    saved = wait_on_d103(m, first)
    for j in range(4):
        if j != first:
            m.put(AP+0x78+j*0x68+0x60, int(j != later), 'I')
    if later is None:
        request(m, tag, HOST_OTHER)
        return
    same = first == later
    packet = request(m, tag, HOST_EXIT if same else HOST_OTHER, (later, int(not same)))
    dispatch(m, packet, tag, later, saved if same else None)
    # Assume successful dispatch to the same display, including property
    # lookup for 124 or registration of 47. Stop before either gated body.
    tid = m.get(THREAD)
    assert tid == (T1 if same else T2)
    if tag == 'A491':
        m.enter(BLOCK, tid, blocked=not same)
    else:
        m.put(ARG+0x28, ARG+0x100)
        m.put(ARG+0x108, G)
        m.go(0x1a3764, 0x1a37ec if same else 0x1a3894, x0=ARG, x1=0, sp=BG)
        assert m.reg(21) == L+8
    assert m.state() == (T1, 2 if same else 1)


def audit(k, d):
    check(k)
    for tag in TAG:
        for first in range(4):
            for later in (0, 1, 2, 3, None):
                compare(k, d, tag, first, later)
    print('PASS. 24 distinct workers blocked on display lock. 8 new callers wait for a slot.')
    print('8 same-thread controls reached a recursive display lock during D103.')


if __name__ == '__main__':
    if not __debug__:
        raise ValueError('enable assertions')
    audit(kc.boot_image(), image())
