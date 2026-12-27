"""26D5036l APT mode 4→2 and BLM off use separate M3 objects.

Pinned firmware in Unicorn. The bus and all other data are anonymous emulated
RAM. No register values, live service calls, files or transactions are emitted.
Only model the selected mode decisions, resource binding and two successful
HAL calls. Do not assume there is no other concurrent activity.
"""
import json
import sys

import unicorn as uc

from bcal_isolation import run
from j604_bcal_gate import D, P, cfg, image, mandatory, slot, verify
from j604_bcal_gate_tail import BLM, BUS, HAL, RAM, S, Tail, check as tail_check

APT, TSQ = D+0x41000, D+0x42000


def check(d):
    tail_check(d)
    for p, s in [(0x83CC83, b'APT\0'), (0x83D77F, b'BLM\0'),
                 (0x83CBEF, b'APTMxHal_v1.cpp\0'), (0x837B78, b'UPTSQManager.cpp\0'),
                 (0x837CB1, b'%s: disabling M3'), (0x83D62C, b'IOMFB: load %s M3'),
                 (0x8431B1, b'%s: requesting transtition to %s mode'),
                 (0x8431D8, b'normal\0'), (0x8431DF, b'auto\0')]:
        assert d.startswith(s, p)
    for table in [0x879410, 0x879EF8]:
        slot(d, table, 0x28, 0x2B1ED4, 0x3884)
        slot(d, table, 0xB8, 0x2B1838, 0x88B0)
    verify(d, {
        0x31004C: 'bl #0x1ac064', 0x310064: 'csel w25, w9, w8, ne',
        0x310078: 'mov w22, w0', 0x310188: 'str w25, [x19, #0x3eb4]',
        0x3101F8: 'mov w2, #0x36e4', 0x310210: 'bl #0x30b714',
        0x30B828: 'str w19, [x20, #0x3eb8]', 0x30B9EC: 'add x3, x3, #0xab8',
        0x30F558: 'bl #0x30bb4c', 0x30BD90: 'orr w8, w26, w8, lsl #4',
        0x30BF5C: 'cmp w8, #0x41', 0x30C058: 'ldr x19, [x22, #0x3ed0]',
        0x30C0EC: 'blraa x9, x16', 0x30C10C: 'mov w2, #0xa2', 0x30C11C: 'bl #0x30938',
        0x30C120: 'ldr x0, [x19, #0x18]', 0x30C140: 'ldr x8, [x16, #0x28]!',
        0x30C144: 'movk x16, #0x3884, lsl #48', 0x30C148: 'blraa x8, x16',
        0x30C71C: 'str w26, [x22, #0x3eb0]', 0x30C724: 'b.ne #0x30bce0',
        0x333BC4: 'bl #0x2ac38c', 0x333BC8: 'str x0, [x19, #0x3f20]',
        0x325710: 'bl #0x2ac38c', 0x325714: 'str x0, [x19, #0x3f20]',
        0x30CB94: 'ldr x8, [x19, #0x3f20]', 0x30CB9C: 'stp x23, x8, [x22, #0x10]',
        0x2AC3C0: 'adrp x16, #0x879000', 0x2AC3C4: 'add x16, x16, #0x400',
        0x2AC3C8: 'add x16, x16, #0x10', 0x2AC404: 'str x16, [x0]',
        0x2AC4A0: 'bl #0x2b2024', 0x2B2EBC: 'bl #0x2b2024',
        0x2B2050: 'stur q1, [x0, #8]', 0x2B1CA0: 'ldr x9, [x19, #8]',
        0x2B1CC0: 'add x3, x3, #0x62c', 0x2B1CC8: 'str x9, [sp]',
        0x2B1CCC: 'bl #0x30938',
    })
    mandatory(cfg(d, 0x30BB4C, 0x30C964), 0x30C11C, 0x30C174, 0x30C120, 0x30C148)


def resources(m, variant):
    # Supply a successful allocation. Keep the address token from the
    # constructor opaque. Never call a virtual method through that token.
    m.go(0x2AC3B0, 0x2AC3D4, x0=APT, x20=variant, sp=S)
    assert m.reg(16) == 0x879410
    m.go(0x2AC3D8, {2: 0x2AC480, 3: 0x2AC434, 4: 0x2AC458}[variant])
    m.go({2: 0x2AC484, 3: 0x2AC438, 4: 0x2AC45C}[variant], 0x2B2074)
    assert m.get(APT+8) == 0x83CC83 and m.get(HAL+8) == 0x83D77F
    assert m.get(APT+0x18, 'I') != m.get(HAL+0x18, 'I')
    for site in (0x333BC8, 0x325714):
        m.go(site, site+4, x0=APT, x19=P)
        m.go(0x30CB94, 0x30CBA0, x19=P, x22=TSQ, x23=0)
        assert m.get(P+0x3ED0) == TSQ and m.get(TSQ+0x18) == APT
        assert m.get(P+0x3F30) == HAL and m.get(BLM+0x68) == HAL


def request(m, mode):
    active = m.get(P+0x3EB0, 'I')
    # Property 124, followed by the log path of the APT callback.
    m.go(0x310058, 0x310070, x0=int(mode == 4), x19=P)
    assert m.reg(25) == mode
    m.go(0x310078, 0x31007C)
    m.go(0x310184, 0x310194)
    m.go(0x3101C0, 0x310200, sp=S)
    assert m.get(S+8) == (0x8431D8 if mode == 4 else 0x8431DF)
    m.go(0x310204, 0x310210)
    assert (m.reg(0), m.reg(2)) == (P, mode)
    m.go(0x30B810, 0x30B9D4, x19=m.reg(2), x20=P, x25=P+0x3000)
    m.go(0x30B9D8, 0x30BA00)
    assert m.reg(24) == active and m.get(P+0x3EB8, 'I') == mode
    assert (m.reg(2), m.get(S+8), m.get(S+16)) == (13066, active, mode)
    # Assume the deferred work runs normally. Skip tracing and callbacks.
    m.go(0x30F4AC, 0x30F52C, x0=P, x1=BUS, sp=S-0x100)
    assert m.reg(2) == 12981 and m.reg(21) == mode
    m.go(0x30F54C, 0x30F558)
    assert [m.reg(i) for i in range(3)] == [P, BUS, mode]
    m.go(0x30BB74, 0x30BBA0, sp=S-0x400)
    m.go(0x30BBA4, 0x30BD78)
    return active


def exercise(d, variant):
    m = Tail(d)
    for p in (0x30B000, 0x30C000, 0x30F000, 0x310000, 0x333000):
        m.cpu.mem_map(p, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.cpu.mem_write(p, d[p:p+4096])
    resources(m, variant)
    stores = []
    m.cpu.hook_add(uc.UC_HOOK_MEM_WRITE, lambda u, k, p, n, v, _: stores.append((p, n)),
                   begin=RAM, end=RAM+0x900000-1)
    m.put(P+0x3EB0, 4, 'I')
    m.put(P+0x3EB4, 4, 'I')
    assert request(m, 2) == 4
    m.go(0x30BD8C, 0x30BF64)
    assert m.reg(8) == 0x41 and m.reg(26) == 1
    # Follow the successful mode-change branch to UPTSQManager line 162.
    m.go(0x30C058, 0x30C08C)
    assert m.reg(19) == TSQ
    m.go(0x30C0F0, 0x30C11C, x0=0)
    assert (m.reg(1), m.reg(2), m.reg(3)) == (0x837B78, 162, 0x837CB1)
    m.go(0x30C120, 0x30C13C)
    assert [m.reg(i) for i in range(4)] == [APT, BUS, 0, 0]
    m.go(0x2B1ED4, 0x2B1F60, lr=0x30C14C)
    m.go(0x2B1F68, 0x2B1F78)
    m.cpu.ctl_flush_tb()
    run(m.cpu, 0x2B1838, 0x30C14C, lr=0x2B1F7C)
    apt_stores = set(stores)
    assert apt_stores and m.get(APT+0x48, 'I') == 0
    m.go(0x30C238, 0x30C244)
    assert m.get(BUS+8, 'I') == 1 << 24
    m.go(0x30C71C, 0x30BD78)
    m.go(0x30BD8C, 0x30C414)
    assert m.reg(8) == 0x12
    m.go(0x30C414, 0x30C728)
    assert m.get(P+0x3EB0, 'I') == 2 and m.get(BUS+8, 'I') == 0
    assert not any(p in (BLM+0xC0, BLM+0xC1) for p, _ in m.writes)
    assert m.get(BLM+0xC0, 'B') == m.get(BLM+0x1D0, 'B') == 1
    assert request(m, 4) == 2
    m.go(0x30BD8C, 0x30C408)
    assert m.reg(8) == 0x21
    m.go(0x30C408, 0x30BD78)
    m.go(0x30BD8C, 0x30BE04)
    assert m.reg(8) == 0x14 and m.get(BUS+8, 'I') == 1 << 24
    m.go(0x30BE64, 0x30BE8C)
    assert m.get(BUS+8, 'I') == 0
    # Treat the reverse power-up as successful. Do not run real M3 code.
    m.go(0x30C71C, 0x30C728)
    assert m.get(P+0x3EB0, 'I') == 4 and m.get(BLM+0xC0, 'B') == 1
    stores.clear()
    m.shutdown('normal')
    assert m.get(BLM+0xC0, 'B') == 0
    assert [(p-BLM, v) for p, v in m.writes if p in (BLM+0xC0, BLM+0xC1)] == [(0xC1, 1), (0xC0, 0)]
    blm_stores = set(stores)
    assert blm_stores
    def touched(ranges):
        return {p+i for p, n in ranges for i in range(n)}
    assert touched(apt_stores).isdisjoint(touched(blm_stores))
    return [len(apt_stores), len(blm_stores)]


def audit():
    d = image()
    check(d)
    counts = [exercise(d, kind) for kind in (2, 3, 4)]
    assert counts[0] == counts[1] == counts[2]
    return dict(resource_variants=3, request_modes=[4, 2, 4], modeled_steps=[4, 1, 2, 1, 4],
                M3_target='APT', unique_scratch_writes_APT_BLM=counts[0], overlapping_bytes=0,
                blm_active_after_APT_call=1, blm_active_after_separate_shutdown=0,
                unmodeled_callbacks=True, observed_BLM_activity_bit=None)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
