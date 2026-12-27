"""Separate empty UCAL, positive integrity markers and last logged API result.

26D5036l, pinned executable and optional exported loader messages. Simulate
only the size-query result and the early return. No EAN, record creation,
service connection, system loader execution, personal data or event export.
"""
from collections import Counter, defaultdict
import json
import re
import subprocess
import sys

import unicorn as uc
import unicorn.arm64_const as reg

from bcal_loader_sources_static import LOADER, slices, table
from j604_loader_launch import FB_UUID, read_log
from j604_native_loader import SOURCE, installed

STACK = 0x120000
SIZE_FAIL = 'Get EANSize failed ret 0x%x'
READ_FAIL = 'EAN read failed: 0x%X'
FETCH = 'fetching signed bundle from FDR'


def verify(d, arch):
    """Confirm the only two direct predecessors of the size diagnostic."""
    assert table(d)[b'J604'][-1] == (4, 32)
    shift = 0xD4 if arch.endswith('.x1') else 0
    dis = subprocess.check_output(['otool', '-arch', arch, '-tvV', str(LOADER)], text=True)
    ops = {int(s[:16], 16)-0x100000000: ' '.join(s[16:].split())
           for s in dis.splitlines() if s.startswith('00000001')}

    def target(p):
        return hex(0x100000000+p-shift)

    for addr, op in {
        0x3920: 'cmp w8, #0x4', 0x3924: 'b.eq '+target(0x39C0),
        0x39D4: FETCH, 0x39DC: 'cmp w19, #0x20', 0x39E8: '"AppleNVMeEAN"',
        0x3A04: 'cbz w0, '+target(0x3BEC), 0x3A24: '_IOServiceOpen',
        0x3A34: 'cbz w20, '+target(0x3C58),
        0x3C58: 'mov w21, #0x414c', 0x3C5C: 'movk w21, #0x5543, lsl #16',
        0x3C78: 'stp x21, xzr', 0x3C80: 'add x4, sp, #0x78',
        0x3C90: '_IOConnectCallScalarMethod', 0x3C94: 'mov x20, x0',
        0x3C98: 'cbnz w0, '+target(0x3F00), 0x3C9C: 'ldr x8, [sp, #0x78]',
        0x3CA0: 'cbz x8, '+target(0x3F00), 0x3CAC: 'Get EANSize 0x%llx',
        0x3CC8: '_malloc_type_malloc', 0x3D04: '_IOConnectCallMethod',
        0x3D0C: 'cbz w0, '+target(0x40E4), 0x3D1C: 'Read EAN failed ret',
        0x3F00: 'str x20, [sp]', 0x3F08: SIZE_FAIL,
        0x3F10: 'mov x19, #0x0', 0x3F14: 'mov x25, #0x0',
        0x411C: 'ADCL version is %x', 0x4138: 'md5 data size is %llx',
        0x41A8: 'IOMFB: Checking MD5', 0x41E0: 'IOMFB: MD5 checksum passed',
        0x41FC: '_IOServiceClose', 0x4200: 'cbz x25, '+target(0x4214),
        0x4220: 'str x20, [sp]', 0x4228: READ_FAIL,
        0x4230: 'mov w0, #0x0', 0x4238: 'str xzr, [x8, #0x88]',
        0x423C: 'b '+target(0x6228),
    }.items():
        assert op in ops[addr-shift], (arch, hex(addr), ops[addr-shift])
    assert '_vsyslog' in ops[0xC68] and '_vsyslog' in ops[0xB78]
    assert '_vsyslog' in ops[0x38AC-shift]
    assert [p+shift for p, op in ops.items() if op.endswith(' '+target(0x3F00))] == [0x3C98, 0x3CA0]
    assert sum(SIZE_FAIL in op for op in ops.values()) == 1
    return shift


def result_trace(code, shift, status, length):
    """Start *after* a synthetic size reply. Stop before any body operation."""
    u = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    u.mem_map(0, 0x44000, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    u.mem_write(0, code[:0x44000])
    u.mem_map(0x48000, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    u.mem_map(STACK, 4096, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    u.reg_write(reg.UC_ARM64_REG_SP, STACK)
    u.reg_write(reg.UC_ARM64_REG_X0, status)
    u.mem_write(STACK+0x78, length.to_bytes(8, 'little'))
    u.mem_write(0x48088, bytes([1])*8)
    events = []

    def boundary(u, pc, size, _):
        if pc+shift == 0x41FC:
            events.append('close')
        else:
            ptr = u.reg_read(reg.UC_ARM64_REG_X0)
            msg = bytes(u.mem_read(ptr, 80)).split(b'\0')[0].decode().strip()
            val = int.from_bytes(u.mem_read(STACK, 8), 'little')
            events.append((msg, val))
        u.reg_write(reg.UC_ARM64_REG_X0, 0)
        u.reg_write(reg.UC_ARM64_REG_PC, pc+4)

    for p in (0x3CB0, 0x3F0C, 0x41FC, 0x422C):
        u.hook_add(uc.UC_HOOK_CODE, boundary, begin=p-shift, end=p-shift)
    end = (0x6228 if status or not length else 0x3CB4)-shift
    u.emu_start(0x3C94-shift, end, count=48)
    assert u.reg_read(reg.UC_ARM64_REG_PC) == end
    if status or not length:
        assert events == [(SIZE_FAIL, status), 'close', (READ_FAIL, status)]
        assert u.reg_read(reg.UC_ARM64_REG_X0) == 0 and u.mem_read(0x48088, 8) == bytes(8)
        return 'query_error' if status else 'zero_size'
    assert events == [('Get EANSize  0x%llx', length)]
    return 'size_reported'


def classify(rows, image):
    """Require a single complete primary source sequence and an unambiguous pair.

    A zero in the final error alone is not a measurement of the returned size.
    """
    groups = defaultdict(set)
    for r in rows:
        if (r.get('processImageUUID') or '').lower() != image:
            continue
        key = tuple(r.get(k) for k in ('bootUUID', 'processID'))
        tid = r.get('threadID')
        t = r.get('machTimestamp')
        if not all(key) or not tid or type(t) is not int:
            continue
        sender = (r.get('senderImageUUID') or '').lower()
        pc, msg = r.get('senderProgramCounter'), (r.get('eventMessage') or '').strip()
        label = None
        if sender == FB_UUID and pc == 0x364A4 and msg.endswith(': primary'):
            label = 'primary'
        elif sender == FB_UUID and pc == 0x31B1C and msg.endswith('Name = primary-1'):
            label = 'secondary_missing' if 'found=0 ' in msg else 'secondary'
        elif sender == image and pc == 0x38B0:
            hit = SOURCE.search(msg)
            if hit:
                row = tuple(int(v, 0) for v in hit.groups())
                label = {(3, 0, 2, 1): 'factory', (3, 1, 3, 1): 'system',
                         (3, 2, 4, 32): 'user'}.get(row, 'other')
            elif msg == FETCH:
                label = 'fetch'
            elif msg in ('UserCal: powering down', 'UserCal: powering up'):
                label = msg.rsplit(' ', 1)[1]
            elif re.fullmatch(r'Get EANSize\s+0x0*[1-9a-f][0-9a-f]*', msg, re.I):
                label = 'size_positive'
            elif re.fullmatch(r'IOMFB: ADCL version is\s+[0-9a-f]+', msg, re.I):
                label = 'version'
            elif re.fullmatch(r'IOMFB: md5 data size is\s+[0-9a-f]+', msg, re.I):
                label = 'body_length'
            elif msg == 'IOMFB: Checking MD5':
                label = 'checking'
            elif msg == 'IOMFB: MD5 checksum passed':
                label = 'integrity_passed'
            elif msg.startswith(('Get EANSize', 'IOMFB: ADCL version', 'IOMFB: Checking MD5',
                                 'IOMFB: MD5 checksum passed', 'IOServiceOpen on AppleNVMeEAN',
                                 "Couldn't find AppleNVMeEAN", 'Num Sources')):
                label = 'other'
        elif sender == image and pc == 0xC6C:
            if re.fullmatch('Get EANSize failed ret 0x0+', msg):
                label = 'size_zero_result'
            elif re.fullmatch('EAN read failed: 0x0+', msg):
                label = 'read_zero_result'
            elif 'EAN' in msg or 'MD5 mismatch' in msg:
                label = 'other'
        elif sender == image and pc == 0xB7C:
            label = 'integrity_error' if msg.startswith('ean_open: MD5 mismatch') else 'other'
        elif sender == image and pc == 0xD4C4:
            label = {'Parser i: set BCAL data succeeded': 'bcal_ok',
                     'Parser e: set BCAL data failed': 'bcal_failed'}.get(msg, 'bcal_unknown')
        if label:
            groups[key].add((t, tid, label))
    ok, unknown, passed, failed = [], 0, Counter(), 0
    for group, items in groups.items():
        order = [name for _, _, name in sorted(items)]
        if 'user' not in order:
            continue
        # A factory BCAL is a separate event. It can precede the system source.
        start = order.index('user')
        anchors = [k for k in order[:start] if k != 'fetch' and not k.startswith('bcal_')]
        workers = {tid for _, tid, k in items if k != 'primary'}
        cycle = anchors == ['primary', 'down', 'factory', 'system']
        if (len(workers) != 1 or len(items) != len({t for t, _, _ in items})
                or order[:(3 if cycle else 2)] != (['primary', 'down', 'factory']
                                                    if cycle else ['primary', 'factory'])
                or (not cycle and anchors != ['primary', 'factory', 'system'])):
            unknown += 1
            continue
        tail = (['up'] if cycle else []) + ['secondary_missing']
        body = order[start:len(order)-len(tail)]
        verified = ['user', 'fetch', 'size_positive', 'version', 'body_length', 'checking',
                    'integrity_passed']
        if order[start:] == verified[:-1] + ['integrity_error']:
            # Fatal reporting exits this process. Do not require a second
            # display lookup or interpret the absence of "up" as screen state.
            failed += 1
        elif order[-len(tail):] != tail:
            unknown += 1
        elif body == ['user', 'fetch', 'size_zero_result', 'read_zero_result']:
            ok.append(group)
        elif (body[:len(verified)] == verified
              and all(k in ('bcal_ok', 'bcal_failed') for k in body[len(verified):])):
            # Last observed callback, not firmware acceptance or payload identity.
            scope = 'before_up' if cycle else 'without_power_markers'
            final = body[-1] if len(body) > len(verified) else 'no_bcal_marker'
            passed[scope+'_'+final] += 1
        else:
            unknown += 1
    return dict(boots_with_zero_size=len({b for b, _ in ok}), zero_size_runs=len(ok),
                complete_checked_runs=dict(sorted(passed.items())), integrity_error_runs=failed,
                user_source_groups_unresolved=unknown, current_record_size=None)


def controls():
    markers = [(FB_UUID, 0x364A4, 'match: primary')]
    for i, (src, key) in enumerate([(2, 1), (3, 1), (4, 32)]):
        markers.append(('test', 0x38B0, f'Num Sources 3 Curr[ {i} ] ->Source {src:#x} keys {key:#x}'))
    markers += [('test', 0x38B0, FETCH), ('test', 0xC6C, SIZE_FAIL % 0),
                ('test', 0xC6C, READ_FAIL % 0),
                (FB_UUID, 0x31B1C, 'Framebuffer found=0 Name = primary-1')]
    rows = [dict(bootUUID='boot', processID=2, threadID=8, processImageUUID='test', senderImageUUID=s,
                 senderProgramCounter=p, eventMessage=m, machTimestamp=i+1) for i, (s, p, m) in enumerate(markers)]
    def check(seq):
        return classify(seq, 'test')['zero_size_runs']

    assert check(rows) == check(reversed(rows)) == check(rows+rows) == 1
    assert check([dict(rows[0], threadID=42)]+rows[1:]) == 1
    for n in range(len(rows)):
        assert not check(rows[:n]+rows[n+1:])
    for patch in [dict(senderImageUUID='wrong'), dict(processImageUUID='wrong'), dict(threadID=9),
                  dict(bootUUID='second'), dict(processID=3), dict(senderProgramCounter=0),
                  dict(machTimestamp=7), dict(machTimestamp=9), dict(eventMessage=SIZE_FAIL % 1)]:
        assert not check(rows[:5]+[dict(rows[5], **patch)]+rows[6:])
    for msg, pc in [('Get EANSize  0x100', 0x38B0), ('Read EAN failed ret 0x2', 0xC6C),
                    ('set BCAL data succeeded', 0xD4C4)]:
        assert not check(rows+[dict(rows[6], senderProgramCounter=pc, eventMessage=msg)])
    # These are synthetic log strings only, not records or measured events.
    def info(msg):
        return dict(rows[4], eventMessage=msg)

    good = dict(info('Parser i: set BCAL data succeeded'), senderProgramCounter=0xD4C4)
    bad = dict(good, eventMessage='Parser e: set BCAL data failed')
    down, up = [info('UserCal: powering '+d) for d in ('down', 'up')]
    pre = [rows[0], down, rows[1], good, *rows[2:5]]
    positive = [info(x) for x in ('Get EANSize  0x1c000', 'IOMFB: ADCL version is  50000',
                                  'IOMFB: md5 data size is  1ba60', 'IOMFB: Checking MD5',
                                  'IOMFB: MD5 checksum passed')]

    def trace(entries):
        ordered = [dict(event, machTimestamp=i+1) for i, event in enumerate(entries)]
        return classify(reversed(ordered+ordered), 'test')

    for end, expected in (([], 'no_bcal_marker'), ([good], 'bcal_ok'),
                          ([bad, good], 'bcal_ok'), ([good, bad], 'bcal_failed')):
        out = trace(pre+positive+end+[up, rows[-1]])
        assert not out['zero_size_runs']
        assert out['complete_checked_runs'] == {'before_up_'+expected: 1}
    assert trace([rows[0], *pre[2:], *positive, good, rows[-1]])['complete_checked_runs'] == {
        'without_power_markers_bcal_ok': 1}
    assert trace(pre+rows[5:7]+[up, rows[-1]])['zero_size_runs'] == 1
    error = dict(info('ean_open: MD5 mismatch'), senderProgramCounter=0xB7C)
    assert trace(pre+positive[:-1]+[error])['integrity_error_runs'] == 1
    for seq in (pre+positive[:-2]+[error], pre+positive+[error, good, up, rows[-1]],
                pre+positive[:-1]+[error, up, rows[-1]]):
        out = trace(seq)
        assert out['user_source_groups_unresolved'] == 1
        assert not out['integrity_error_runs'] and not out['complete_checked_runs']
    for idx in range(len(positive)):
        incomplete = pre+positive[:idx]+positive[idx+1:]+[good, up, rows[-1]]
        assert not trace(incomplete)['complete_checked_runs']
    for tail in ([up, good], [good], [dict(good, threadID=2), up],
                 [good, rows[6], up], [dict(good, eventMessage='unknown'), up]):
        assert not trace(pre+positive+tail+[rows[-1]])['complete_checked_runs']


def audit():
    controls()
    results = {}
    for arch, code in slices():
        shift = verify(code, arch)
        totals = Counter(result_trace(code, shift, status, length)
                         for status in (0, 1, 0xE00002C7) for length in (0, 36, 113284))
        assert totals == {'query_error': 6, 'zero_size': 1, 'size_reported': 2}
        results[arch] = dict(totals)
    return dict(record='UCAL', simulated_replies=results, live_storage_operations=0)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    report = audit()
    if sys.argv[1:]:
        report['retained'] = classify(read_log(sys.argv[1:]), installed())
    print(json.dumps(report, indent=2))
