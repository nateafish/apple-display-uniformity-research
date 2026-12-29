"""J604 26D5036l: interleave a preset's D106 with one loader property copy.

Synthetic services, sources and schedules. No matching, live registry access,
driver calls, hardware operations, or recording of device data or timings.
"""
import json

import unicorn as uc
import unicorn.arm64_const as arm

import bcal_hibernate_static as kc
import j604_macos_exit_window_chain as chain
import j604_macos_exit_window_preset as preset
from bcal_loader_sources_static import slices
from j604_bcal_gate import image, Lab, D
from j604_loader_service import Properties, USER, ALL, CUSTOM, NORMAL, ACTIVE
from j604_loader_signal import USER_KEY, check_host

SERVICE, STACK = D+0x40000, D+0x70000


class Callbacks(Lab):
    def __init__(self, d, k):
        super().__init__(d)
        for page in (0x9B28000, 0x9B3C000):
            self.cpu.mem_map(page, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            self.cpu.mem_write(page, k[page-kc.BASE:page-kc.BASE+4096])
        self.cpu.mem_map(0x827F000, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        self.put(0x827F718, D+0x1000)
        self.put(D+0x1000, SERVICE+0x90)
        self.put(D+0x38, 0, 'I')

    def publish(self):
        # Assume an internal service, successful publication and registration.
        self.go(0x9B3C108, 0x9B28AC8, x0=D, sp=STACK)
        assert self.reg(19) == SERVICE
        self.go(0x9B28AF4, 0x9B28B14, x0=0)
        self.go(0x9B28B24, 0x9B28B38)
        assert (self.reg(0), self.reg(1), self.reg(2)) == (SERVICE, 0x76A2E1D, 1)
        self.go(0x9B28B68, 0x9B28B70)
        assert (self.reg(0), self.reg(1)) == (SERVICE, 0)
        return {USER: True, CUSTOM: None, NORMAL: True, ACTIVE: True, ALL: False}

    def remove(self, payload, props):
        assert len(payload) == 64 and props[USER] is True
        self.cpu.mem_write(D+0x3000, payload)
        self.go(0x9B3C400, 0x9B3C494, x0=D, x1=D+0x2000, x2=D+0x3000,
                x3=len(payload), sp=STACK)
        self.go(0x9B3C4A4, 0x9B3C4AC)
        assert self.reg(0) == SERVICE
        assert self.cpu.mem_read(self.reg(1), len(USER_KEY)+1) == USER_KEY+b'\0'
        # Supply the effect of removeProperty in the synthetic service only.
        props[USER] = None


class Trace(Properties):
    header = attachment = observe = None

    def stub(self, u, pc, size, data):
        if pc == 0x35CF0 and self.reads[-1][0] == USER:
            assert u.reg_read(arm.UC_ARM64_REG_LR) == 0xA68
            assert u.reg_read(arm.UC_ARM64_REG_X0) == 0x112010
            self.converted = True
        if pc == 0x35E30 and not u.reg_read(arm.UC_ARM64_REG_X1) and self.observe:
            self.observe('power', self)
        if pc == 0x35E40 and u.reg_read(arm.UC_ARM64_REG_X1) == 47:
            assert self.header is None and self.get(0x48050, 4) == 2
            ptr = u.reg_read(arm.UC_ARM64_REG_X2)
            self.header = bytes(u.mem_read(ptr, 288))
            self.attachment = bytes(u.mem_read(self.get(ptr+0x110), 32768))
            if self.observe:
                self.observe('block', self)
        return super().stub(u, pc, size, data)


def factory():
    # Keep the first BCAL in a synthetic single-block container.
    data = bytearray(chain.synthetic()[:24448])
    data[8:12] = (len(data)//4).to_bytes(4, 'little')
    return bytes(data)


def sample(d, k, code, cut, *, load_all=False, observe=None):
    issued, payload = preset.run(d, int(cut is not None), 0)
    assert issued and (payload is None) == (cut is None)
    cb = Callbacks(d, k)
    props = cb.publish()
    props[ALL] = load_all
    sim = Trace(code, factory(), props)
    sim.observe = observe
    sim.converted = False
    removed = []

    def interrupt(u, pc, size, data):
        if pc == 0xA58 and u.reg_read(arm.UC_ARM64_REG_X1) != USER:
            return
        if pc == 0xA5C:
            if sim.reads[-1][0] != USER:
                return
            assert u.reg_read(arm.UC_ARM64_REG_X0) == 0x112010
        cb.remove(payload, sim.props)
        removed.append(pc)

    if cut is not None:
        sim.u.hook_add(uc.UC_HOOK_CODE, interrupt, begin=cut, end=cut)
    power, results, failure = sim.play()
    assert removed == ([] if cut is None else [cut])
    early = cut in (0x7C80, 0xA58)
    selected = not early or load_all
    assert not failure and sim.converted == (not early)
    assert [r for r in sim.reads if r[0] == USER] == [(USER, None if early else True, 0xA5C)]
    assert sum(key == ALL for key, _, _ in sim.reads) == 3
    assert power == ([] if early else [0, 1])
    assert sim.events[0] == ('normal', 0) and sim.events[-1] == ('normal', 1)
    first = 1 if early else 2
    assert sim.events[first] == ('source', 2, 1, 0, int(selected))
    if selected:
        # The loader sees a modeled success; DCP acceptance is tested separately.
        assert sim.events[first+1] == ('block', 2, 47, 288)
        assert sim.samples == [factory()[255:24447]]
        assert sim.attachment[:24192] == sim.samples[0]
        assert results == [(2, 'success')]
    else:
        assert not results and sim.header is sim.attachment is None
        assert not any(ev[0] == 'block' and ev[2] == 47 for ev in sim.events)
        assert any(ev[:2] == ('block', 3) for ev in sim.events)
    return sim


def audit():
    d, k = image(), kc.boot_image()
    code, v = dict(slices())['arm64e'], chain.loader.Images()
    check_host()
    preset.check(d)
    chain.loader.check(v, code)
    chain.host.check(k)
    chain.send.check(k)
    chain.receive.check(d)
    chain.pre.check(d)
    assert k.startswith(USER_KEY+b'\0', 0x76A2E1D-kc.BASE)
    kc.verify(k, {0x9B28B18: 'mov x17, #0x298', 0x9B28B30: 'mov w2, #1',
                  0x9B3C4C0: 'mov w0, #0'})
    cases = {}
    for cut in (0x7C80, 0xA58):
        sim = sample(d, k, code, cut)
        assert sim.header is None
        cases[hex(cut)] = 'no_loader_power_or_factory_47'

    for cut in (0xA5C, 0x1B7C, None):
        def replay(observe):
            return sample(d, k, code, cut, observe=observe)

        outcomes = {}
        for schedule, expected in (('power', ('A535', 'accepted')),
                                   ('late', ('A491', 'rejected'))):
            out = chain.outbound(d, k, code, v, schedule, replay=replay)
            assert out[1][chain.TABLE][0x54:0x174] == out[0].header
            outcomes[schedule] = chain.result(out, d)
            assert outcomes[schedule] == expected
        cases[hex(cut) if cut else 'no_preset_D106'] = outcomes

    # The independent all-sources switch does not issue the loader's off.
    sim = sample(d, k, code, 0xA58, load_all=True)
    fw = chain.loader.Framework(v, analytics=True)
    fw.check('block', 47, 0, sim.header)
    m = chain.host.QueueHost(k)
    try:
        m.request('write', sim.header)
    except chain.host.AtTransport:
        assert m.trace[-1] == ('rpc', 'A491', 47)
    else:
        raise AssertionError('Expected 47 at the simulated transport')
    assert not m.get(chain.host.PENDING, 'I')
    return dict(removal_at=cases, load_all_control='factory_47_without_loader_off',
                live_property_order=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
