"""J604 26D5036l. Compare scalar size accounting with the two UCAL readers.

Run specific length arithmetic in local emulators; the storage side sees only
one integer in scratch memory. No storage directory, service calls, live
driver requests or real capacity measurements. Test records stay in RAM.
"""
import json
import sys

import unicorn as uc
import unicorn.arm64_const as arm

import bcal_hibernate_static as k
from factory_bcal import registry
from j604_loader_service import ACTIVE, ALL, CUSTOM, NORMAL, USER
from j604_ucal_capacity import DATA, PAGE, instructions, rounded
from j604_ucal_cycle import State
from j604_ucal_default import Normal
from j604_ucal_neutral import Children
from j604_ucal_panel import Lab, SIZE, expected_blocks
from j604_ucal_restore import Restore, checks
from j604_ucal_v5 import SIZE as STOCK, MIXED


def controller():
    """Check the actual parent of the published EAN node, not the APFS disk."""
    ctl, = registry('-r', '-c', 'AppleANS3CGv2Controller', '-d', '2')
    child, = [e for e in ctl['IORegistryEntryChildren'] if e.get('IOObjectClass') == 'AppleNVMeEAN']
    assert child['IORegistryEntryName'] == 'NS_03' and child['EmbeddedDeviceTypeEAN'] is True
    assert ctl['IOMinimumSegmentAlignmentByteCount'] == PAGE
    limits = []
    for direction in ('Read', 'Write'):
        n, seg, count = (ctl['IOMaximum'+key+direction]
                         for key in ('ByteCount', 'SegmentByteCount', 'SegmentCount'))
        assert n == seg*count == 1048576 and seg == PAGE
        limits.append([n, seg, count])
    assert limits[0] == limits[1]
    return limits[0]


class Length:
    """One scalar representing the length of an assumed successful match."""
    def __init__(self, d):
        self.cpu = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        for p in (0xAED2000, 0xAF05000):
            self.cpu.mem_map(p, PAGE, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            self.cpu.mem_write(p, d[p-k.BASE:p-k.BASE+PAGE])
        self.cpu.mem_map(DATA, PAGE, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        k.verify(d, {
            0xAED2394: 'mov x19, x3', 0xAED2410: 'add x13, x12, #8',
            0xAED2428: 'str w19, [x14]', 0xAED24B0: 'mov w23, w19',
            0xAED2514: 'mov x3, x23', 0xAED251C: 'bl #0xaed7418',
            0xAF05240: 'ldr w20, [x11, #8]', 0xAF0524C: 'mov x0, x20',
            0xAED2A40: 'ldr w8, [x11, #8]', 0xAED2A44: 'cmp w22, w8',
            0xAED2A48: 'b.ne #0xaed2ba0', 0xAED2A50: 'mov w3, w22', 0xAED2A60: 'bl #0xaed70a0',
        })

    def run(self, start, end, **inputs):
        for key, value in inputs.items():
            self.cpu.reg_write(getattr(arm, 'UC_ARM64_REG_'+key.upper()), value)
        self.cpu.emu_start(start, end, count=20)
        assert self.cpu.reg_read(arm.UC_ARM64_REG_PC) == end

    def assign(self, used, n):
        self.run(0xAED209C, 0xAED20A8, w20=n)
        self.run(0xAED209C, 0xAED220C, w20=used)
        self.run(0xAED2394, 0xAED2398, x3=n)
        self.run(0xAED2410, 0xAED242C, x10=DATA, x12=0)
        self.run(0xAED24B0, 0xAED24B4)
        self.run(0xAED2514, 0xAED251C)
        assert self.cpu.reg_read(arm.UC_ARM64_REG_X3) == n
        self.run(0xAF05240, 0xAF05244, x11=DATA)
        self.run(0xAF0524C, 0xAF05250)
        self.n = self.cpu.reg_read(arm.UC_ARM64_REG_X0)
        assert self.n == n
        for wrong in (used, n-PAGE, n+PAGE):
            self.run(0xAED2A40, 0xAED2BA0, w22=wrong, x11=DATA)

    def compare(self, requested):
        self.run(0xAED2A40, 0xAED2A60, w22=requested, x11=DATA)
        assert self.cpu.reg_read(arm.UC_ARM64_REG_X3) == requested == self.n


class BootReader(Normal):
    def stub(self, u, pc, size, data):
        if pc == 0x35DE0 and self.get(0x48050, 4) == 4:
            ptr = u.reg_read(arm.UC_ARM64_REG_X2)
            self.measure.compare(self.get(ptr+16))
            self.checked += 1
        super().stub(u, pc, size, data)


class GainReader(Restore):
    def memory(self, u, pc, size, off):
        if off == 0xCB10:
            self.measure.compare(self.get(self.x(2)+16))
            self.checked += 1
        super().memory(u, pc, size, off)


def audit():
    limit, segment, max_segments = controller()
    standard, mixed = rounded()
    lab = Lab()
    assert instructions(lab.host) == 524288
    length = Length(lab.host)
    control = checks(lab.d)
    props = {USER: None, ALL: False, ACTIVE: True, NORMAL: True, CUSTOM: None}
    records = Children(lab.cases).records()
    outputs = []
    for key, raw in records.items():
        used, n = (MIXED, mixed) if key else (STOCK, standard)
        assert len(raw) == used and n <= limit and n % segment == 0 and n//segment <= max_segments
        length.assign(used, n)
        # Fresh normal loader with a supplied record, no display transitions.
        st = State(lab, control, 'A')
        st.record = raw
        r = BootReader(st, props)
        r.checked, r.measure = 0, length
        assert r.play() == ([], [], None) and r.verified() == expected_blocks(key, False, False)
        assert r.checked == 1 and not r.samples and r.closed == (used, n-used)
        # Independent zero-gain control to reach the framework reader.
        st = State(lab, control, 'A')
        st.panel.turn_off()
        w = GainReader(lab, st.gain, st.panel)
        w.checked, w.measure = 0, length
        assert w.query(raw, padded=True) == 'replayed' and w.checked == 1
        assert w.data == r.slot and len(w.data) == n
        assert st.panel.receipts == ([(key, 0, SIZE, SIZE)] if key else [])
        outputs.append(dict(record=key or 'ordinary', parser_bytes=used, transfer_bytes=n,
                            page_segments=n//segment, ignored_padding=n-used))
    return dict(same_controller_read_write=[limit, segment, max_segments],
                cases=outputs, exact_requests=len(outputs)*2, wrong_read_lengths=len(outputs)*3,
                unaligned_write_lengths=len(outputs), actual_free_bytes=None, allocations_on_device=0)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
