"""Does a J604 loader submission wait for the *soft* power request?

No I/O. Capture the three simulated sources at the emulated framework and
replay their packet arguments separately on the pinned AP implementation.
No scheduler, live service, DMA or transport. Exercise positive controls
against the same watched fields before replaying each complete sequence.
"""
from collections import Counter
import json

import unicorn as uc
from unicorn.arm64_const import UC_ARM64_REG_PC, UC_ARM64_REG_X1

from bcal_hibernate_static import BASE, pointer, stub, verify
from j604_stopped_host import AP, COUNT, Host, SOFT, SP, check
from j604_stopped_loader import Children, Cycle, Lab, ready, stop

GATE, QUEUED, REPLY = AP+0x148, AP+0x190, AP+0x380
PHASES = {'queued': (1, 1), 'in_flight': (0, 1), 'returned': (0, 0)}


class Stream(Cycle):
    def __init__(self, lab):
        pipe, gain = ready(lab)
        stop(pipe, gain)
        super().__init__(lab, Children(lab.cases).records()['B'], pipe, gain, 'already_off')
        self.packets = []

    def stub(self, u, pc, size, data):
        key = u.reg_read(UC_ARM64_REG_X1)
        super().stub(u, pc, size, data)
        if pc == 0x35E40:
            self.packets.append((self.get(0x48050, 4), key, self.fw.header, self.fw.extra))


def capture(lab):
    stream = Stream(lab)
    events = stream.run()
    assert stream.output == 'B'
    packets = stream.packets
    assert [e[1:] for e in events if e[0] == 'block'] == [
        (s, key, len(buf)) for s, key, buf, extra in packets]
    assert len(packets) == 173
    assert [(i, s, key) for i, (s, key, _, _) in enumerate(packets, 1)
            if key in (47, 99, 100)] == [(1, 2, 47), (98, 4, 99), (99, 4, 100), (100, 4, 47)]
    assert Counter(k for _, k, _, _ in packets[1:99]) == {
        53: 2, 5: 1, 3: 72, 69: 1, 8: 3, 28: 1, 27: 16, 99: 1, 100: 1}
    assert all(len(e) == {27: 4, 3: 5}.get(k, 0) for _, k, _, e in packets)
    return packets


def verify_code(k):
    check(k)
    for table in (0x827A598, 0x827B6F8, 0x8628480):
        pointer(k, table+0xA60, 0xAE66404, 0x769E)
    pointer(k, 0x827C898+0xA60, 0x9B34E08, 0x769E)
    stub(k, 0x9B401DC, 0xAE66404)
    verify(k, {0xAE98A8C: 'mov x17, #0xa60', 0x9B34E54: 'cmp w2, #0x3e',
               0x9B34E58: 'b.ne #0x9b34e88', 0x9B34EAC: 'bl #0x9b401dc',
               0xAE664AC: 'cmp w25, #2', 0xAE664B0: 'b.ne #0xae664e4',
               0xAE66548: 'ldr x0, [x20, #0x148]', 0xAE66574: 'bl #0xae8ed04',
               0xAE6A170: 'bl #0xae8ecd4', 0xAE78478: 'bl #0xae7dd04',
               0xAE78488: 'bl #0xae8ece4'})


class Watch(Host):
    def __init__(self, k, phase):
        super().__init__(k)
        self.transition(1, 'pre')
        self.transition(1, 'post')
        pending, reply = PHASES[phase]
        for addr, value in ((QUEUED, pending), (SOFT, 0), (REPLY, reply)):
            self.put(addr, value, 'I')
        self.accesses = []
        self.cpu.mem_map(0xAE78000, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        self.cpu.mem_write(0xAE78000, k[0xAE78000-BASE:0xAE79000-BASE])
        for start, end in ((GATE, GATE+7), (QUEUED, QUEUED+3), (SOFT, REPLY+3)):
            self.cpu.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE, self.access,
                              begin=start, end=end)
        self.go(0xAE6A128, 0xAE6A170 if pending else 0xAE6A184, x0=AP, x1=1, x2=0, sp=SP)
        assert self.accesses == [(0xAE6A15C, QUEUED)] + ([(0xAE6A164, GATE)] if pending else [])
        self.go(0xAE783E4, 0xAE783F0, x19=AP)
        assert self.accesses[-2:] == [(0xAE783E8, REPLY), (0xAE783EC, SOFT)]
        assert [self.reg(i) for i in (2, 3)] == [reply, 0]
        self.accesses.clear()

    def access(self, cpu, kind, addr, size, value, data):
        self.accesses.append((cpu.reg_read(UC_ARM64_REG_PC), addr))

    def submit(self, packets):
        trace = []
        mapped = []
        for i, (src, key, header, extra) in enumerate(packets, 1):
            self.trace.clear()
            assert self.request('write', header, block=key, extra=extra) == 'transport'
            level = int(key in (47, 53, 69, 27))
            expected = [('link', 'acquire', level+1), ('rpc', 'A491', key), ('link', 'release', level)]
            if level:
                mapped.append(i)
                expected = [('map', 'acquire', 1), *expected, ('map', 'release', 0)]
            assert self.trace == expected and not self.get(COUNT, 'I')
            trace.extend(self.trace)
            assert not self.accesses, (src, key, self.accesses)
        assert len(mapped) == 21 and mapped[0] == 1 and mapped[-1] == 100
        return trace


def audit():
    lab = Lab()
    verify_code(lab.host)
    packets = capture(lab)
    earlier = None
    for phase in PHASES:
        trace = Watch(lab.host, phase).submit(packets)
        assert earlier is None or earlier == trace
        earlier = trace
    return dict(host_phases=list(PHASES), packets_per_phase=len(packets), between_47s=98,
                attachments_between_47s=19, observed_soft_power_field_accesses=0,
                kernel_power_available=True, actual_worker_completion=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
