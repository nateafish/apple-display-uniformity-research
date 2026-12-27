"""J604 26D5036l, offline loader selection, result translation and retained logs.
No service requests. Inputs are private. Emit relative times and event types only.
"""
from collections import defaultdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
import struct
import sys

import unicorn as uc
import unicorn.arm64_const as arm

from bcal_boot_order_static import DIGEST, calls, dcp_file, verify
from bcal_hibernate_static import BASE, boot_image, stub, verify as host_verify
from bcal_loader_sources_static import slices
from factory_bcal import local_record, payload, split_adcl
from j604_native_loader import installed, SOURCE
from j604_usercal_replay import replay


def load_images():
    loader = dict(slices())['arm64e']
    raw = dcp_file('*/boot/*/usr/standalone/firmware/FUD/DCP.img4')
    assert hashlib.sha256(raw).hexdigest() == DIGEST
    return loader, raw[4096:]


def check_result(loader, d):
    # Normal A491 reply only. Other reasons for an error remain possible.
    host = boot_image()
    stub(host, 0xae8e6a4, 0xaea0244)
    host_verify(host, {
        0xae7c19c: 'ldr w0, [sp, #0x1c]', 0xae7c1a0: 'bl #0xae8e6a4',
        0xae7c1a4: 'mov x20, x0', 0xae7c1b8: 'mov x0, x20',
        0xae665e0: 'mov x28, x0', 0xae6661c: 'mov x0, x28',
        0x9b34eb0: 'mov x26, x0', 0x9b34ed8: 'cbnz w26, #0x9b34f00',
        0x9b34f08: 'str w26, [sp, #0x14]', 0x9b34f18: 'cbnz w26, #0x9b34f80',
        0x9b34fb4: 'ldr w8, [sp, #0x14]', 0x9b34fbc: 'csel w0, w28, w8, eq',
    })
    verify(d, {
        0x2d7c68: 'strb wzr, [x0, #0x1d0]', 0x2d7c6c: 'tbnz w9, #0, #0x2d7f28',
        0x2d7f2c: 'mov w0, w8', 0x2d7910: 'mov w20, w0', 0x2d7884: 'mov w0, w20',
        0x1dcc54: 'mov w23, w0', 0x1dcd00: 'mov w0, w23',
        0x29737c: 'mov w19, w0', 0x29739c: 'mov w0, w19',
        0x1f5d14: 'bl #0x1de370', 0x1f5d18: 'str w0, [x20]',
    })
    verify(loader, {
        0x1be8: 'bl #0x35e30', 0x1e68: 'bl #0x38c4', 0x3918: 'cmp w8, #2',
        0x391c: 'b.eq #0x3a4c', 0x3a6c: 'bl #0x383c',
        0x855c: 'bl #0x35e40', 0x8560: 'mov x24, x0', 0x8564: 'cbz w0, #0x8580',
        0x857c: 'bl #0x383c', 0x8584: 'cset w0, eq', 0x8758: 'mov w1, #0x24',
        0x8764: 'bl #0x35e40', 0x877c: 'bl #0x36320',
        0xd480: 'blraaz x8', 0xd4c0: 'bl #0x36310',
    })
    assert calls(loader, [(0x9d0, 0x35c60)], [0x36320])[0][0x36320] == [0x877c]
    # Run only local arithmetic and lookup tables. No driver, log or I/O calls.
    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    for pc, data in ((0x1de000, d[0x1de000:0x1df000]),
                     (0xaea0000, host[0xaea0000-BASE:0xaea1000-BASE]),
                     (0x7b1b000, host[0x7b1b000-BASE:0x7b1c000-BASE]),
                     (0x8000, loader[0x8000:0x9000]), (0xd000, loader[0xd000:0xe000])):
        m.mem_map(pc, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.mem_write(pc, data)

    def convert(start, value):
        stop = 0x100000
        m.reg_write(arm.UC_ARM64_REG_X30, stop)
        m.reg_write(arm.UC_ARM64_REG_W0, value)
        m.emu_start(start, stop, count=80)
        assert m.reg_read(arm.UC_ARM64_REG_PC) == stop
        return m.reg_read(arm.UC_ARM64_REG_W0)

    def result(status):
        wire = convert(0x1de370, status)
        host_status = convert(0xaea0244, wire)
        m.reg_write(arm.UC_ARM64_REG_W24, host_status)
        for pc, end in [(0x8580, 0x8588), (0xd484, 0xd4b4)]:
            m.emu_start(pc, end, count=40)
            assert m.reg_read(arm.UC_ARM64_REG_PC) == end
        msg = m.reg_read(arm.UC_ARM64_REG_X21)
        return wire, host_status, loader[msg:loader.index(b'\0',msg)].strip()

    assert result(0) == (0, 0, b'Parser i: set BCAL data succeeded')
    refused = result(0x8000000b)
    assert refused == (2, 0xe00002c7, b'Parser e: set BCAL data failed')
    return [hex(s) for s in range(0x80000001,0x80000016) if result(s) == refused]


def classify(rows, image):
    groups = defaultdict(set)
    for r in rows:
        if (not r.get('senderImagePath','').endswith('/IOMFB_FDR_Loader') or
                r.get('senderImageUUID','').lower() != image or
                not r.get('bootUUID') or not r.get('processID')):
            continue
        msg = r.get('eventMessage','').lower()
        pc = r.get('senderProgramCounter')
        src = SOURCE.search(msg)
        tag = None
        if pc == 0x38b0:
            if src:
                tag = 'factory' if tuple(int(v,0) for v in src.groups()) == (3,0,2,1) else 'other'
            elif 'usercal: powering down' in msg:
                tag = 'down'
            elif 'usercal: powering up' in msg:
                tag = 'up'
            elif 'fetching signed bundle from fdr' in msg:
                tag = 'fetch'
        elif pc == 0xc6c and 'success adcl:' in msg:
            tag = 'verified'
        elif pc == 0xd4c4:
            tag = ('accepted' if 'set bcal data succeeded' in msg else
                   'failed' if 'set bcal data failed' in msg else 'unknown_result')
        elif pc == 0x22a00:
            tag = 'prc_result'
        if tag:
            groups[r['bootUUID'],r['processID']].add((datetime.fromisoformat(r['timestamp']),tag))
    reports = []
    for events in groups.values():
        ordered = sorted(events)
        tags = [k for _,k in ordered]
        anchor = ordered[0][0]
        window = []
        if tags.count('factory') == 1:
            start = tags.index('factory')
            stop = tags.index('other',start) if 'other' in tags[start:] else len(tags)
            window = ordered[start:stop]
            anchor = ordered[start][0]
        selected = [k for _,k in window]
        delta = None
        if selected.count('fetch') == selected.count('verified') == 1:
            a, b = (window[selected.index(key)][0] for key in ('fetch','verified'))
            if b > a:
                delta = round((b-a).total_seconds()*1000, 3)
        reports.append(dict(fetch_to_verify_ms=delta,
                            source_events=selected,
                            markers_ms_from_first_source_or_first_event=[
                                [k,round((t-anchor).total_seconds()*1000,3)] for t,k in ordered
                                if k not in ('other','fetch')]))
    return reports


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    image = installed()
    loader, dcp = load_images()
    print('same_failure_in_first_21_codes', check_result(loader, dcp))
    buf = payload(local_record()[0])
    body, = split_adcl(buf)[b'BCAL']
    assert buf[12:16] == b'LACB' and buf[24:24+len(body)] == body
    assert replay(loader, 2, buf[12:24+len(body)], buf[255:24447], 1, 0) == 'before_callback_47_samples_identical'
    print('first_child_usercal_offline', 'original BCAL')
    if sys.argv[1:]:
        events = (json.loads(line) for p in sys.argv[1:] for line in Path(p).read_text().splitlines()
                  if line.startswith('{'))
        print(json.dumps(classify(events, image), indent=None))
