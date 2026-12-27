"""Fixed in-memory ADCL v5 interoperability cases for J604 on 26D5036l.

Exercise the installed arm64e header, length and finalization instructions
in Unicorn. Only the lab supplies the child list and an exact-sized scratch
area. No launching the Calibrator, no EAN container/service, no persistence
and no data export. UPCl and AFTG are placeholders, not meter readings.
"""
import hashlib
import json
import struct
import sys

import unicorn as uc
import unicorn.arm64_const as reg

from factory_bcal import local_record, payload, split_adcl
from j604_bcal_pair import make_pair, compare
from j604_calibrator_records import PROGRAM
from j604_ean_date import application_images
from j604_ean_producer import SIZE, producer
from j604_loader_cycle import user_layout

STAMP = 978307200  # 2001-01-01 UTC, fixed test time, not a calibration date
HEAD, CHILD = 36, 24436
SINGLE, MIXED = HEAD+CHILD, SIZE+CHILD
ENC, END, SP, OBJ, DATA = 0x6D00C, 0x6F000, 0x208000, 0x210000, 0x220000


def verify_app():
    """Verify the installed encoder constants before running any fragment."""
    for arch, ops, owners in application_images():
        info = producer(arch, ops, owners)
        assert info['capacity'] == SIZE and info['version'] == 5
        base = ENC if arch == 'arm64e' else 0x6C0F4
        for off, s in {
            0x118: 'cmp x9, #0x23', 0x178: 'str w8, [x10, #0x8]',
            0x204: 'ldr w8, [x19, #0x18]', 0x208: 'subs w20, w8, #0x24',
            0x2D0: 'add x1, x21, #0x24', 0x2EC: 'stur q0, [x21, #0x14]',
            0x310: 'stur x8, [x19, #0xc]', 0x33C: 'str w8, [x9, #0x8]',
        }.items():
            assert s in ops[base+off], (arch, off, ops[base+off])
    fat = PROGRAM.read_bytes()
    assert struct.unpack_from('>II', fat) == (0xCAFEBABE, 2)
    cpu, sub, start, n, _ = struct.unpack_from('>IIIII', fat, 8)
    assert (cpu, sub) == (0x100000C, 0x80000002)
    return fat[start:start+n]


def entries(raw):
    """Independently walk a complete in-memory v5 test object."""
    tag, version, words, stamp, checksum = struct.unpack_from('<4sIIQ16s', raw)
    assert (tag, version, words*4, stamp) == (b'LCDA', 5 << 16, len(raw), STAMP)
    assert hashlib.md5(raw[HEAD:], usedforsecurity=False).digest() == checksum
    p, found = HEAD, []
    while p < len(raw):
        tag, ver, n = struct.unpack_from('<4sII', raw, p)
        end = p+4*n
        assert n >= 3 and end <= len(raw)
        found.append((tag[::-1], ver, raw[p:end]))
        p = end
    assert p == len(raw)
    return found


class Cases:
    """Only the installed panel pair and the project's ordinary reference."""
    def __init__(self):
        if not __debug__:
            raise RuntimeError('Assertions required')
        app = verify_app()
        self.factory = payload(local_record()[0])
        self.pair = dict(zip('AB', make_pair(), strict=True))
        assert compare(self.pair['A'], self.pair['B']) == (8038, 4032)
        assert self.pair['A'][12:] == self.factory[12:24448]
        self.regular = user_layout(split_adcl(self.factory))
        assert len(self.regular) == SIZE
        self.ordinary = [self.regular[HEAD:HEAD+48]]
        self.ordinary.extend(self.regular[p:p+1572] for p in range(HEAD+48, SIZE-16, 1572))
        self.ordinary.append(self.regular[-16:])
        assert len(self.ordinary) == 74 and b''.join(self.ordinary) == self.regular[HEAD:]

        self.u = u = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        u.ctl_set_cpu_model(reg.UC_CPU_ARM64_MAX)
        u.mem_map(0x6D000, 4096, uc.UC_PROT_EXEC | uc.UC_PROT_READ)
        u.mem_write(0x6D000, app[0x6D000:0x6E000])
        u.mem_map(0xB5000, 4096, uc.UC_PROT_READ)
        u.mem_write(0xB5000, app[0xB5000:0xB6000])
        u.mem_map(0x118000, 4096, uc.UC_PROT_READ)
        u.mem_map(0x200000, 0x50000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
        u.mem_write(0x118AD8, struct.pack('<Q', OBJ+0x200))
        u.mem_write(OBJ+0x200, struct.pack('<Q', 0x12345678))
        for off in (0x2C8, 0x2D8, 0x2E4, 0x304):
            u.hook_add(uc.UC_HOOK_CODE, self.library, off, begin=ENC+off, end=ENC+off)

    def library(self, u, pc, size, off):
        x, y, z = [u.reg_read(reg.UC_ARM64_REG_X0+i) for i in range(3)]
        self.calls.append(off)
        if off == 0x2C8:
            self.ctx, self.md = x, hashlib.md5(usedforsecurity=False)
        elif off == 0x2D8:
            assert x == self.ctx and y == DATA+HEAD and z == self.length-HEAD
            self.md.update(bytes(u.mem_read(y, z)))
        elif off == 0x2E4:
            assert y == self.ctx
            u.mem_write(x, self.md.digest())
        else:
            assert off == 0x304 and x == 0
        u.reg_write(reg.UC_ARM64_REG_X0, STAMP if off == 0x304 else 1)
        u.reg_write(reg.UC_ARM64_REG_PC, pc+4)

    def call(self, off, arg=0):
        u = self.u
        for register, value in ((reg.UC_ARM64_REG_SP, SP), (reg.UC_ARM64_REG_LR, END),
                                (reg.UC_ARM64_REG_X0, OBJ), (reg.UC_ARM64_REG_X1, arg)):
            u.reg_write(register, value)
        u.emu_start(ENC+off, END, count=300)
        assert u.reg_read(reg.UC_ARM64_REG_PC) == END and u.reg_read(reg.UC_ARM64_REG_SP) == SP
        if off != 0x328:
            assert u.reg_read(reg.UC_ARM64_REG_X0) == 1

    def case(self, table=None, *, only=False, position=74):
        assert table in (None, 'A', 'B') and not (only and not table)
        assert 0 <= position <= len(self.ordinary)
        parts = [] if only else self.ordinary.copy()
        if table:
            parts.insert(0 if only else position, self.pair[table][12:])
        self.calls = []
        self.length = HEAD+sum(map(len, parts))
        assert self.length == (SINGLE if only else MIXED if table else SIZE)
        u = self.u
        u.mem_write(OBJ, bytes(0x100))
        u.mem_write(OBJ, struct.pack('<4Q', DATA, self.length, self.length, 0))
        u.mem_write(DATA, bytes(self.length)+b'end')
        self.call(0xF8)
        assert struct.unpack('<2Q', u.mem_read(OBJ+16, 16)) == (self.length-HEAD, HEAD)
        # Use the actual length accumulator on each child. The normal app does
        # not allocate this mixed layout or offer a BCAL encoder for J604.
        p = HEAD
        for part in parts:
            u.mem_write(DATA+p, part)
            self.call(0x328, len(part))
            p += len(part)
            u.mem_write(OBJ+16, struct.pack('<2Q', self.length-p, p))
        self.call(0x1C4)
        assert self.calls == [0x2C8, 0x2D8, 0x2E4, 0x304]
        assert u.mem_read(DATA+p, 3) == b'end'
        raw = bytes(u.mem_read(DATA, p))
        assert [c for _, _, c in entries(raw)] == parts
        return raw


def audit():
    ref = Cases()
    norm = ref.case()
    tags = [(k, v >> 16) for k, v, _ in entries(norm)]
    assert tags == [(b'UPCl', 1)]+[(b' PRC', 2)]*72+[(b'AFTG', 1)]
    for only in (False, True):
        a, b = [ref.case(k, only=only) for k in 'AB']
        assert a[:20] == b[:20] and a[20:36] != b[20:36]
        assert a[36:-CHILD] == b[36:-CHILD] == (b'' if only else norm[36:])
        for k, raw in zip('AB', (a, b)):
            assert entries(raw)[-1] == (b'BCAL', 1 << 16, ref.pair[k][12:])
    assert ref.case() == norm
    return dict(in_memory=True, standard_bytes=SIZE, single_bytes=SINGLE, mixed_bytes=MIXED,
                extra_bytes=CHILD, cases=5, changed_offsets=8038, changed_zone_words=4032,
                cal_app_allocates_mixed=False, exported_records=0, live_storage_acceptance=None)


if __name__ == '__main__':
    if len(sys.argv) != 1 or not __debug__:
        raise SystemExit('Use python -B j604_ucal_v5.py with no arguments and assertions enabled')
    print(json.dumps(audit(), indent=2))
