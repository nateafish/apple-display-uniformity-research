"""J604 26D5036l. What does the AP wait for between off and on?

Offline only. Execute pinned host code fragments in a private address space.
Keep the API request, the kernel power state and DCP reset status distinct.
Use synthetic objects and model allocation, Expert success and mapping. Stop
at a kernel wait or RPC boundary. No hardware or real transport is used.
"""
from collections import Counter
import json
import struct
import sys

import unicorn as uc
import unicorn.arm64_const as arm

from bcal_hibernate_static import BASE, inspect, pointer, stub, verify
from bcal_isolation import run
from j604_bcal_gate import Lab as Fragments
from j604_first_gain_gate import host as check_gain
from j604_ucal_panel import Lab

AP = 0x1800000
PM, LINK, SERVICE, EXPERT, BLOCK, PACKET, TASK, SHADOW, SP = (
    AP+i for i in (0x10000, 0x11000, 0x12000, 0x13000, 0x14000, 0x16000, 0x19000, 0x1A000, 0x1F000))
STATE, COUNT, RESET, SOFT = PM+0x40, PM+0x48, AP+0x7E88, AP+0x37C
TABLE, DESC = 0x8632A20, 0x7B1BBF0
LINK_CALL, MAP_CALL = 'link', 'map'


def check(k):
    check_gain(k)
    sym, _ = inspect(k)
    for pc, name in {
        0x9B26FB8: 'set_power_callback', 0xAE87B20: 'set_kernel_power_assert',
        0xAE87950: 'set_device_power', 0xAE88120: 'wait_for_kernel_power',
        0xAE8732C: 'wait_for_dcp_expert', 0x934B75C: 'setPowerAssertion',
        0xAE87E0C: 'pre_set_power_state', 0xAE87FC8: 'post_set_power_state',
        0xAE948A0: 'get_map_buf_descs', DESC: 'BCAL_Data_Descs',
        0xAE77E88: 'is_dcp_reset_in_progress', 0xAE86628: 'wait_for_service',
    }.items():
        assert name in sym[pc]
    for site, target in [(0x9B4033C, 0xAE87B20), (0x9B404BC, 0xAE8689C),
                         (0xAE8EC94, 0xAE948A0), (0xAE8EC84, 0xAE924FC)]:
        stub(k, site, target)
    for pos, target, tag in (
            (0x862AC50, 0xAE862E4, 0x0D4D), (0x862AED8, 0xAE87E0C, 0x6387),
            (0x862AEE0, 0xAE87FC8, 0x68E5), (0x862AEF0, 0xAE88120, 0x80F0),
            (0x80A8F38, 0x934B080, 0xD279), (0x80A8F40, 0x934B75C, 0x5DD8),
            (0x827A598+0xD30, 0xAE7BFE0, 0x130F), (0x8628470+0x828, 0xAE69FD0, 0x699E)):
        pointer(k, pos, target, tag)
    assert k.startswith(b'set_block: pbt=%u rejected, DCP reset in progress', 0x7B0A169-BASE)
    assert k.startswith(b'map_block_buf: pbt=%u set_kernel_power_assert failed', 0x7B09FA8-BASE)
    pointer(k, TABLE+47*16, DESC)
    assert struct.unpack_from('<Q', k, TABLE+47*16+8-BASE) == (1,)
    assert struct.unpack_from('<IHH', k, DESC-BASE) == (1, 0x110, 0x10C)
    assert not any(k[TABLE+100*16-BASE:TABLE+101*16-BASE])
    verify(k, {
        0x9B26CE0: 'add x21, x19, #8, lsl #12', 0x9B26DF0: 'mov x17, #0xd507',
        0x9B26E24: 'movk x16, #0xd4d, lsl #48', 0x9B26FC8: 'b #0x9b4033c',
        0xAE868D8: 'bl #0xae86628', 0xAE86930: 'blraa x8, x17',
        0xAE8694C: 'bl #0xae7fccc', 0xAE86960: 'blraa x8, x17',
        0xAE6601C: 'bl #0xae87b20', 0xAE663F0: 'b #0xae87b20',
        0xAE6A2D0: 'bl #0xae87b20', 0xAE6A078: 'bl #0xae7dd04',
        0x9B29510: 'blraa x9, x17', 0x9B29544: 'blraa x8, x17',
        0x9B29578: 'blraa x8, x16', 0x9B29600: 'movk x16, #0x6387, lsl #48',
        0x9B297BC: 'movk x16, #0x68e5, lsl #48',
        0xAE87B44: 'bl #0xae8732c', 0xAE87BF8: 'b #0xae87950',
        0xAE8799C: 'movk x16, #0x80f0, lsl #48', 0xAE879A8: 'cbz w0, #0xae879bc',
        0xAE879E0: 'blraa x8, x16', 0xAE87A14: 'blraa x8, x16',
        0xAE8816C: 'bl #0xae8e554', 0xAE87F58: 'bl #0xae8e574',
    })


class Host(Fragments):
    def __init__(self, k):
        self.cpu = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        self.cpu.ctl_set_cpu_model(arm.UC_CPU_ARM64_MAX)
        self.cpu.mem_map(AP, 0x20000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        for page in (0x9B26, 0x9B27, 0xAE65, 0xAE66, 0xAE6A, 0xAE7B, 0xAE7C, 0xAE7D,
                     0xAE86, 0xAE87, 0xAE88, 0xAE94, 0x934B, 0x7B1B, 0x8632, 0x8633):
            p = page << 12
            data = page in (0x7B1B, 0x8632, 0x8633)
            self.cpu.mem_map(p, 4096, uc.UC_PROT_READ | (0 if data else uc.UC_PROT_EXEC))
            self.cpu.mem_write(p, k[p-BASE:p-BASE+4096])
        # Only resolve descriptor sets used in the archived three-source trial.
        for block, p, items in [(27, 0x7B1BBC0, [(5, 24, 16), (6, 24, 16)]),
                                (47, DESC, [(1, 272, 268)]),
                                (53, 0x7B1BC08, [(1, 40, 32)]),
                                (69, 0x7B1BC48, [(1, 80, 88)])]:
            location = TABLE+block*16
            pointer(k, location, p)
            assert self.get(location+8) == len(items)
            assert [struct.unpack_from('<IHH', k, p+i*8-BASE) for i in range(len(items))] == items
            self.cpu.mem_write(location, struct.pack('<Q', p))
        self.go(0x9B26DA0, 0x9B26DAC, x0=PM, x19=AP)
        self.go(0x9B26DE4, 0x9B26DF4, x0=LINK, x19=AP, sp=SP)
        assert self.reg(16) == 0x9B26FB8
        self.go(0x9B26DF8, 0x9B26E04)
        self.go(0x9B26E20, 0x9B26E28)
        self.go(0xAE862FC, 0xAE86308)
        self.go(0xAE86320, 0xAE86330, x0=1)
        self.put(AP+0x84B0, AP+0x15000)
        self.go(0x9B26E2C, 0x9B26E48, x0=1, x19=AP, x21=AP+0x8000)
        assert self.get(AP+0x440) == self.get(AP+0x8448) == LINK
        assert self.get(LINK+0x10) == 0x9B26FB8 and self.get(LINK+0x18) == AP
        self.put(LINK+0x28, SERVICE)
        self.put(PM+0x28, AP)
        self.put(PM+0x30, EXPERT)
        self.put(EXPERT+0x238, 1, 'I')
        self.trace = []

    def transition(self, target, phase):
        """Normal nonduplicate kernel change. External transition work modeled."""
        assert target in (0, 1)
        if phase == 'pre':
            assert self.get(STATE) == 1-target
            self.go(0xAE87E28, 0xAE87E3C, x0=PM, x1=target, x2=0, x3=0)
            self.go(0xAE87EB4, 0xAE87EF8, x0=0)
            assert self.get(STATE) == 1
            self.go(0xAE87F00, 0xAE87F0C)
            assert (self.reg(0), self.reg(1)) == (PM, 1)
            self.go(0xAE87F7C, 0xAE87F88)
            self.go(0xAE87FBC, 0xAE87F58, x20=PM+0x3A)
            assert self.reg(1) == STATE
        else:
            assert phase == 'post' and self.get(STATE) and self.get(PM+0x39, 'B') == 1
            self.go(0xAE87FE4, 0xAE87FF4, x0=PM, x1=target, x2=0)
            self.go(0xAE880C8, 0xAE880D4)
            self.go(0xAE880DC, 0xAE880E4, x0=0)
            assert (self.reg(0), self.reg(1)) == (PM, 0)
            self.go(0xAE880E8, 0xAE880FC)
            assert self.get(STATE) == target and self.reg(1) == PM+0x3A

    def power(self, origin, up):
        """Model existing Expert, supported PM, normal success. No wake on our own."""
        assert (self.reg(0), self.reg(1), self.reg(2)) == (PM, up, 0)
        ctx = self.cpu.context_save()
        try:
            self.go(0xAE87B20, 0xAE87348, sp=SP-0x1000)
            self.go(0xAE8734C, 0xAE87374)
            self.go(0xAE87378, 0xAE87978)
            assert self.reg(19) == PM and self.reg(20) == up
            self.go(0xAE88120, 0xAE88140, x0=PM)
            self.go(0xAE88144, 0xAE881B0 if self.get(STATE) else 0xAE8816C)
            if not self.get(STATE):
                assert self.reg(1) == STATE
                self.trace.append((origin, 'waiting'))
                return False
            self.go(0xAE881B4, 0xAE881C4)
            assert self.reg(0) == 0 and self.reg(19) == PM and self.reg(20) == up
            self.go(0xAE879A4, 0xAE879C0)
            assert self.reg(0) == EXPERT
            self.go(0x934B080, 0x934B090)
            assert self.reg(0) == 1
            self.go(0xAE879E4, 0xAE879EC)
            self.go(0xAE87A08, 0xAE87A14)
            assert [self.reg(i) for i in range(4)] == [EXPERT, up, AP, 1]
            # Assume the Expert finishes the requested vote successfully.
            self.go(0xAE87A18, 0xAE87A8C, x0=0)
            self.trace.append((origin, 'acquire' if up else 'release', self.get(COUNT, 'I')))
            return True
        finally:
            self.cpu.context_restore(ctx)

    def request(self, op, value, *, block=None, extra=()):
        if block is None:
            assert (op, len(value)) in {('read', 4), ('write', 4), ('write', 288)}
            block = 47 if len(value) == 288 else 100
        else:
            assert op == 'write' and block in (3, 5, 8, 27, 28, 47, 53, 69, 99, 100)
        assert 4 <= len(value) <= 4096 and len(extra) <= 8
        self.cpu.mem_write(BLOCK, value)
        self.cpu.mem_write(PACKET, bytes(0x1100))
        aux = TASK+0x300 if extra else 0
        if extra:
            self.cpu.mem_write(aux, struct.pack('<'+'Q'*len(extra), *extra))
        args = dict(x0=AP, x1=TASK, x2=block, x3=0, x4=aux, x5=len(extra),
                    x6=BLOCK, x7=len(value), sp=SP)
        if op == 'read':
            self.go(0xAE66640, 0xAE6684C if self.get(RESET, 'B') else 0xAE667CC, **args)
            if self.get(RESET, 'B'):
                return self.reg(0)
            self.go(0xAE667FC, 0xAE66824)
            assert (self.reg(0), self.reg(2), self.reg(7)) == (AP, 100, 4)
            self.go(0xAE7C1DC, 0xAE7C22C)
            self.go(0xAE7C230, 0xAE7C314, x0=PACKET)
            self.go(0xAE7C330, 0xAE7C350)
            assert self.reg(1) == int.from_bytes(b'A492', 'big')
            assert self.get(self.reg(2)+8, 'I') == 100 and self.get(self.reg(2)+0x54) == 4
        else:
            self.go(0xAE66404, 0xAE6646C, **args)
            if self.get(RESET, 'B'):
                self.go(0xAE66470, 0xAE6648C)
                self.go(0xAE66490, 0xAE665F8)
                return self.reg(28)
            self.go(0xAE66470, 0xAE65F30)
            mapping = self.reg(20)
            assert mapping == SP-0x130+0x90
            self.go(0xAE948A0, 0xAE94918)
            assert self.reg(0) == 1
            # In this input set every descriptor-bearing version has an attachment.
            fields = {27: (5, 24, 16), 47: (1, 272, 268), 53: (1, 40, 32), 69: (1, 80, 88)}
            mapped = block in fields
            assert bool(self.get(TABLE+block*16+8)) == mapped
            self.go(0xAE65F34, 0xAE6601C if mapped else 0xAE65FE0)
            if mapped:
                version, at, length = fields[block]
                size = self.get(BLOCK+length, 'I')
                assert size and self.get(BLOCK, 'I') == version
                assert block != 47 or size == 32768
                assert (self.reg(26), self.get(mapping+0x28, 'I')) == (self.get(BLOCK+at), size)
                if not self.power(MAP_CALL, 1):
                    return 'waiting'
                self.go(0xAE66020, 0xAE66048, x0=0)
                assert self.get(mapping+0x2F, 'B') == 1
                # Synthetic successful allocation and mapping; use a dummy handle.
                self.go(0xAE66234, 0xAE65FE0, x0=SHADOW)
            self.go(0xAE65FE0, 0xAE66000)
            assert self.reg(0) == 0
            self.go(0xAE66504, 0xAE6658C)
            self.go(0xAE665A8, 0xAE665DC)
            assert (self.reg(0), self.reg(2), self.reg(7)) == (AP, block, len(value))
            self.go(0xAE7BFE0, 0xAE7C030)
            self.cpu.ctl_flush_tb()
            run(self.cpu, 0xAE7C034, 0xAE7C14C, x0=PACKET)
            self.go(0xAE7C174, 0xAE7C198)
            assert self.reg(1) == int.from_bytes(b'A491', 'big') and self.reg(2) == PACKET
            assert self.get(PACKET+8, 'I') == block
            assert self.get(PACKET+0x50, 'I') == len(extra)
            assert tuple(self.get(PACKET+0x10+i*8) for i in range(len(extra))) == extra
            assert bytes(self.cpu.mem_read(PACKET+0x54, len(value))) == value
            assert self.get(PACKET+0x1054) == len(value)
            assert (self.get(PACKET+0x105C), self.get(PACKET+0x1064, 'I'),
                    self.get(PACKET+0x1068, 'B')) == ((SHADOW, size, 1) if mapped else (0, 0, 0))
        self.go(0x9B27044, 0x9B2705C)
        assert self.reg(0) == LINK and not self.reg(6)
        self.go(0xAE8689C, 0xAE86644)
        self.go(0xAE86648, 0xAE86658)
        self.go(0xAE8665C, 0xAE866B8)
        self.go(0xAE868DC, 0xAE86930)
        for acquire in (1, 0):
            if not acquire:
                self.go(0xAE86950, 0xAE86960, x0=0)
            assert (self.reg(8), self.reg(0), self.reg(1)) == (0x9B26FB8, AP, acquire)
            self.go(0x9B26FB8, 0x9B26FC8)
            if not self.power(LINK_CALL, acquire):
                return 'waiting'
            if acquire:
                self.go(0xAE86934, 0xAE8694C)
                assert self.reg(0) == SERVICE
                self.trace.append(('rpc', self.reg(1).to_bytes(4, 'big').decode(), block))
                # Simulate the transport returning. Do not issue an RPC.
        if op == 'write':
            self.go(0xAE663C0, 0xAE663F0 if mapped else 0xAE663F4, x19=AP, x20=mapping)
            if mapped:
                assert self.power(MAP_CALL, 0)
        assert not self.get(COUNT, 'I')
        return 'transport'


def audit():
    lab = Lab()
    check(lab.host)
    m = Host(lab.host)
    ops = [('read', bytes(4), 100), ('write', struct.pack('<f', 1.0), 100),
           ('write', lab.reference[0], 47)]
    counts, visits = Counter(), []
    touched = []

    def access(cpu, kind, addr, size, value, userdata):
        touched.append((cpu.reg_read(arm.UC_ARM64_REG_PC), addr))

    # A host API target is different from the power manager's state.
    m.cpu.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, access, begin=SOFT, end=SOFT+3)

    def trial(label, expected):
        for soft in (0, 1):
            m.put(SOFT, soft, 'I')
            for op, buf, block in ops:
                m.trace.clear()
                status = m.request(op, buf)
                assert status == expected, (label, status)
                counts[str(expected) if type(status) is str else hex(status)] += 1
                if expected == 'waiting':
                    assert m.trace == [('map' if block == 47 else 'link', 'waiting')]
                elif expected == 'transport':
                    level = 1 if block == 47 else 0
                    expected_trace = [('link', 'acquire', level+1),
                                      ('rpc', 'A491' if op == 'write' else 'A492', block),
                                      ('link', 'release', level)]
                    if block == 47:
                        expected_trace = [('map', 'acquire', 1), *expected_trace, ('map', 'release', 0)]
                    assert m.trace == expected_trace
                else:
                    assert not m.trace
                assert m.get(SOFT, 'I') == soft and not m.get(COUNT, 'I')
        visits.append([label, m.get(STATE), expected if type(expected) is str else hex(expected)])

    m.transition(1, 'pre')
    m.transition(1, 'post')
    trial('kernel_on', 'transport')
    m.transition(0, 'pre')
    trial('pre_down', 'transport')
    m.transition(0, 'post')
    trial('kernel_off', 'waiting')
    m.transition(1, 'pre')
    trial('pre_up', 'transport')
    m.transition(1, 'post')
    trial('post_up', 'transport')
    m.put(RESET, 1, 'B')
    trial('during_reset', 0xE00002D8)
    assert not touched
    assert counts == {'transport': 24, 'waiting': 6, '0xe00002d8': 6}
    return dict(synthetic_host_cases=sum(counts.values()), cases_per_phase=6, phases=visits,
                results=counts, outer_votes={'gain': 0, 'bcal': 1}, link_votes=1,
                modeled_expert=True, measured_kernel_state=None, on_screen_delivery=None)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
