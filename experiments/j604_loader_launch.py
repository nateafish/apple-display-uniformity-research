"""Offline J604 launch selection and UserCal lifetime. No system loader or I/O to displays."""
import json
from pathlib import Path
import sys

import unicorn as uc
import unicorn.arm64_const as a

from bcal_loader_sources_static import launch, slices, table, word
from factory_bcal import local_record, payload, split_adcl
from j604_loader_cycle import DISPLAY, STACK, Replay, assets, user_layout

FB_UUID = "f3a2e509-2787-3bda-87b0-90e19d4a5287"

USER = 0x450E0
ARGV = 0x110000


class Launch(Replay):
    """Use the installed main routine, with only simulated services and file contents."""
    def __init__(self, code, factory, generic, user_stream, *, initial, change=None,
                 load_all=False, block_error=0):
        super().__init__(code, factory, generic, user_stream, user=initial,
                         load_all=load_all, block_error=block_error)
        self.change = change
        self.observed = []
        self.names = []
        self.primary = 0
        self.handlers = 0
        self.selections = []
        u = self.u
        # Discard Replay's preset global state. main builds it from the model
        # name, installed table and the two actual launch plist arguments.
        u.mem_write(0x48000, bytes(0x80))
        self.put(0x45920, 0x112018)  # simulated CF allocator
        for i in range(len(table(code))):
            p = 0x44070 + i*80
            self.put(p, word(code, p))
        for i, item in enumerate((b'/usr/bin/IOMFB_FDR_Loader', b'--launchd_boot')):
            ptr = ARGV + 0x100*(i+1)
            self.put(ARGV + i*8, ptr)
            u.mem_write(ptr, item + b'\0')
        u.reg_write(a.UC_ARM64_REG_X0, 2)
        u.reg_write(a.UC_ARM64_REG_X1, ARGV)
        u.reg_write(a.UC_ARM64_REG_SP, STACK-0x1C310)
        u.reg_write(a.UC_ARM64_REG_FP, STACK+0x70)
        for addr in (0x1A5C, 0x1B7C, 0x1BEC, 0x1DB4, 0x1E68, 0x34E4, 0x7C80, 0x7D64):
            u.hook_add(uc.UC_HOOK_CODE, self.track, begin=addr, end=addr)

    def track(self, u, pc, size, data):
        if pc == 0x1A5C:     # external stack probing, stack already mapped
            u.reg_write(a.UC_ARM64_REG_PC, pc+4)
        elif pc == 0x7C80:
            self.primary += 1
            assert self.get(0x48074, 1) == 7
            assert self.get(0x4800C, 4) == 3 and self.get(0x48000) == DISPLAY
            assert [(self.get(0x48010+16*i, 4), self.get(0x48014+16*i, 4))
                    for i in range(3)] == [(2, 1), (3, 1), (4, 32)]
        elif pc == 0x7D64:
            raise AssertionError('second instance opened despite modeled absence')
        elif pc == 0x1E68:
            self.selections.append((self.get(0x48050, 4), self.get(0x48074, 1) >> 3 & 1))
        if self.change and pc == self.change[0]:
            self.props[USER] = self.change[1]
            self.change = None

    def stub(self, u, pc, size, data):
        x, y, z = (u.reg_read(a.UC_ARM64_REG_X0+i) for i in range(3))
        lr = u.reg_read(a.UC_ARM64_REG_LR)

        def string(addr, n=128):
            return bytes(u.mem_read(addr, n)).split(b'\0', 1)[0]

        r = 0
        if pc == 0x36370:  # XPC event registration
            assert string(x) == b'com.apple.iokit.matching' and z == 0x44020
            self.handlers += 1
        elif pc == 0x36300:  # sysctlbyname
            assert string(x) == b'hw.targettype' and self.get(z) == 128
            u.mem_write(y, b'J604\0')
            self.put(z, 5)
        elif pc == 0x362F0:  # strncmp
            assert 0 < z < 128
            first, second = string(x, z), string(y, z)
            r = ((first > second) - (first < second)) & 0xFFFFFFFF
        elif pc == 0x36290:
            r = 0
        elif pc == 0x35E00:  # GetMainDisplay
            assert lr == 0x7C5C
            self.put(x, DISPLAY)
        elif pc == 0x35DA0:
            assert lr == 0x7CD4 and z == 0x600
            self.names.append(string(y))
            r = y
        elif pc == 0x35E20:  # OpenByName: the observed secondary lookup failed
            assert string(x) == b'primary-1'
            self.put(y, 0)
            r = 0xE00002BC
        else:
            if pc in (0xA38, 0xA90) and y == USER:
                assert lr == 0x1B7C
                self.observed.append(self.props[y])
            return super().stub(u, pc, size, data)
        u.reg_write(a.UC_ARM64_REG_X0, r)
        u.reg_write(a.UC_ARM64_REG_PC, lr)

    def run(self):
        self.u.emu_start(0x75A0, 0x7DF4, count=50_000_000, timeout=12_000_000)
        assert self.u.reg_read(a.UC_ARM64_REG_PC) == 0x7DF4
        assert self.u.reg_read(a.UC_ARM64_REG_X0) == 0
        assert self.names == [b'primary-1'] and self.primary == self.handlers == 1
        assert self.change is None and len(self.observed) == 1
        assert self.get(0x48074, 1) == 7 and self.props[0x45140]
        return self.events


def audit():
    launch()
    code = dict(slices())['arm64e']
    assert code[0x36874:0x3687C] == b'primary\0'
    assert code[0x36974:0x3697E] == b'primary-1\0'
    factory = payload(local_record()[0])
    fixture = user_layout(split_adcl(factory))
    generic = assets(143)

    def case(start, observed, change=None, *, all_records=False, error=0, with_user=False):
        sim = Launch(code, factory, generic, fixture if with_user else None, initial=start,
                     change=change, load_all=all_records, block_error=error)
        events = sim.run()
        assert sim.observed == [observed]
        assert sim.selections == [(s, int(observed)) for s in (2, 3, 3, 3, 4)]
        assert sim.props[USER] == (change[1] if change else start)
        power = [v for k, v, *_ in events if k == 'power']
        assert power == ([0, 1] if observed else [])
        expected = observed or all_records
        assert sim.samples == ([factory[255:24447]] if expected else [])
        assert sim.results == ([(2, 'failure' if error else 'success')] if expected else [])
        blocks = [e for e in events if e[0] == 'block']
        assert [e for e in blocks if e[2] == 47] == ([('block', 2, 47, 288)] if expected else [])
        if expected:
            assert blocks[0][2] == 47
        return {'sampled_user': observed, 'requests': power, 'block47': sim.results}

    cases = {
        'absent': case(False, False),
        'present': case(True, True),
        'clear_before_primary': case(True, False, (0x7C80, False)),
        'set_before_primary': case(False, True, (0x7C80, True)),
        'clear_at_read_return': case(True, True, (0x1B7C, False)),
        'clear_after_down_return': case(True, True, (0x1BEC, False)),
        'clear_at_full_selection': case(True, True, (0x1DB4, False)),
        'clear_at_stream_start': case(True, True, (0x1E68, False)),
        'clear_at_up_request': case(True, True, (0x34E4, False)),
        'set_at_read_return': case(False, False, (0x1B7C, True)),
        'clear_early_independent_load_all': case(True, False, (0x7C80, False), all_records=True),
        'late_clear_v5_and_refusal': case(True, True, (0x1B7C, False),
                                           error=0xE00002C7, with_user=True),
    }
    return cases


def observed_instances(rows, image):
    """Keep display identity and result markers inside one process and boot.

    A missing marker is never interpreted as a successful submission. A new
    source scan after a secondary lookup must not be attributed to primary.
    """
    from collections import defaultdict
    from datetime import datetime
    from j604_native_loader import SOURCE

    groups = defaultdict(set)
    for row in rows:
        if ((row.get('processImageUUID') or '').lower() != image or
                not row.get('bootUUID') or not row.get('processID')):
            continue
        sender = (row.get('senderImageUUID') or '').lower()
        pc = row.get('senderProgramCounter')
        msg = (row.get('eventMessage') or '').strip().lower()
        marker = None
        if sender == FB_UUID:
            if pc == 0x364A4 and msg.endswith(': primary'):
                marker = 'primary'
            elif pc == 0x31B1C and msg.endswith('name = primary-1'):
                marker = 'secondary_missing' if 'found=0 ' in msg else 'secondary_lookup'
        elif sender == image:
            if pc == 0x38B0:
                hit = SOURCE.search(msg)
                if hit:
                    row_id = tuple(int(v, 0) for v in hit.groups())
                    marker = {(3, 0, 2, 1): 'factory', (3, 1, 3, 1): 'system',
                              (3, 2, 4, 32): 'user'}.get(row_id, 'other')
                elif 'num sources' in msg:
                    marker = 'other'
                elif 'usercal: powering down' in msg:
                    marker = 'down'
                elif 'usercal: powering up' in msg:
                    marker = 'up'
            elif pc == 0xC6C and 'ean read failed' in msg:
                marker = 'ean_error'
            elif pc == 0xD4C4:
                marker = ('bcal_success' if 'set bcal data succeeded' in msg else
                          'bcal_failure' if 'set bcal data failed' in msg else 'bcal_unknown')
        if marker:
            try:
                stamp = datetime.fromisoformat(row.get('timestamp') or '')
            except (TypeError, ValueError):
                stamp = None
            groups[row['bootUUID'], row['processID']].add(
                (row.get('machTimestamp'), stamp, marker))

    return [user_sources(group) for group in groups.values()]


def user_sources(group):
    """Resolve per-source results only inside a complete, unambiguous run.

    No source for a missing record, no inference about payload or hardware.
    Use one clock throughout. Exact duplicates from overlapping exports merge.
    """
    use_ticks = all(type(tick) is int for tick, _, _ in group)
    if not use_ticks and (any(tick is not None or stamp is None for tick, stamp, _ in group)
                          or len({stamp.tzinfo is None for _, stamp, _ in group}) != 1):
        return dict(markers=None, user_cycle_with_factory_api_success=False,
                    user_cycle_results_by_source=None, last_logged_bcal=None)
    markers = sorted({(tick if use_ticks else stamp, key) for tick, stamp, key in group})
    times = [t for t, _ in markers]
    order = [key for _, key in markers]
    result = dict(markers=order, user_cycle_with_factory_api_success=False,
                  user_cycle_results_by_source=None, last_logged_bcal=None)
    if len(times) != len(set(times)):
        return result
    anchors = ['primary', 'down', 'factory', 'system', 'user', 'up']
    if [k for k in order if not k.startswith('bcal_') and k not in
            ('ean_error', 'secondary_missing')] != anchors:
        return result
    if 'secondary_missing' in order and (order[-1] != 'secondary_missing' or
                                         order.count('secondary_missing') != 1):
        return result
    if 'ean_error' in order and (order.count('ean_error') != 1 or not
            order.index('user') < order.index('ean_error') < order.index('up')):
        return result
    sources = {k: [] for k in ('factory', 'system', 'user')}
    last, current = None, None
    for k in order:
        if k in sources:
            current = k
        elif k == 'up':
            current = None
        elif k.startswith('bcal_'):
            if current is None or (current == 'user' and 'ean_error' in order):
                return result
            value = k.removeprefix('bcal_')
            sources[current].append(value)
            last = dict(source=current, result=value)
    result.update(user_cycle_results_by_source=sources, last_logged_bcal=last,
                  user_cycle_with_factory_api_success=(
                      sources == {'factory': ['success'], 'system': [], 'user': []}))
    return result


def test_log_matching():
    # None of these synthetic records are evidence about the physical display.
    events = [
        (FB_UUID, 0x364A4, 'display: primary'),
        ('test', 0x38B0, 'UserCal: powering down'),
        ('test', 0x38B0, 'Num Sources 3 Curr[0] ->Source 0x2 keys 0x1'),
        ('test', 0xD4C4, 'set BCAL data succeeded'),
        ('test', 0x38B0, 'Num Sources 3 Curr[1] ->Source 0x3 keys 0x1'),
        ('test', 0x38B0, 'Num Sources 3 Curr[2] ->Source 0x4 keys 0x20'),
        ('test', 0x38B0, 'UserCal: powering up'),
        (FB_UUID, 0x31B1C, 'Framebuffer found=0 return -536870212 Name = primary-1'),
    ]
    rows = [dict(bootUUID='one', processID=1, processImageUUID='test', senderImageUUID=image,
                 timestamp=f'2000-01-01T00:00:{i:02}+00:00', senderProgramCounter=pc, eventMessage=msg)
            for i, (image, pc, msg) in enumerate(events)]

    def confirmed(items):
        return any(r['user_cycle_with_factory_api_success'] for r in observed_instances(items, 'test'))

    assert confirmed(rows) and confirmed(list(reversed(rows))) and confirmed(rows+rows)
    for patch in [dict(processID=2), dict(bootUUID='two'), dict(senderImageUUID='other'),
                  dict(processImageUUID='other'), dict(senderProgramCounter=0x22A00),
                  dict(eventMessage='set BCAL data failed'), dict(eventMessage='Success ADCL:'),
                  dict(timestamp=rows[4]['timestamp']), dict(timestamp='2000-01-01T00:00:09+00:00')]:
        assert not confirmed(rows[:3] + [dict(rows[3], **patch)] + rows[4:])
    assert not confirmed(rows[:3]+rows[4:]) and not confirmed(rows[:6])
    assert not confirmed(rows + [dict(rows[3], timestamp='2000-01-01T00:00:10+00:00')])

    def classify(items):
        summary, = observed_instances(items, 'test')
        return summary

    failed = dict(rows[3], eventMessage='set BCAL data failed')
    late = dict(rows[3], timestamp='2000-01-01T00:00:05.5+00:00')
    mid = dict(rows[3], timestamp='2000-01-01T00:00:04.5+00:00')
    run = rows[:3]+[failed]+rows[4:]+[late]
    expected = {'factory': ['failure'], 'system': [], 'user': ['success']}
    assert classify(run)['user_cycle_results_by_source'] == expected
    assert classify(run)['last_logged_bcal'] == dict(source='user', result='success')
    assert classify(rows+[mid])['last_logged_bcal'] == dict(source='system', result='success')
    assert classify(rows+[dict(late, eventMessage=failed['eventMessage'])])['last_logged_bcal'] == (
        dict(source='user', result='failure'))
    assert classify(rows+[dict(late, eventMessage='<private>')])['last_logged_bcal'] == (
        dict(source='user', result='unknown'))
    assert classify(rows[:3]+rows[4:])['last_logged_bcal'] is None
    assert classify(rows+[dict(late, senderProgramCounter=0xC6C,
                               eventMessage='EAN read failed')])['user_cycle_with_factory_api_success']
    for extra in [dict(late, senderProgramCounter=0xC6C, eventMessage='EAN read failed'),
                  dict(late, timestamp=rows[4]['timestamp']),
                  dict(late, timestamp='2000-01-01T00:00:06.1+00:00'),
                  dict(late, senderProgramCounter=0x38B0, eventMessage='Num Sources unknown'),
                  dict(rows[7], eventMessage='Framebuffer found=1 Name = primary-1')]:
        assert classify(run+[extra])['user_cycle_results_by_source'] is None
    for absent in (0, 1, 2, 4, 5, 6):
        assert classify(rows[:absent]+rows[absent+1:])['user_cycle_results_by_source'] is None
    timed = [dict(r, machTimestamp=100+i, timestamp=rows[0]['timestamp']) for i, r in enumerate(rows)]
    assert confirmed(timed)
    assert confirmed([dict(r, timestamp=None) for r in timed])
    assert not confirmed(timed[:4]+rows[4:])
    assert not confirmed(rows+[dict(late, timestamp=None)])
    assert not confirmed(rows+[dict(late, timestamp='2000-01-01T00:00:05.5')])
    assert not confirmed(timed[:3]+[dict(timed[3], machTimestamp=104)]+timed[4:])
    assert classify(run+[late]) == classify(list(reversed(run)))


def read_log(paths):
    for name in paths:
        with Path(name).open() as stream:
            for line in stream:
                if line.startswith('{'):
                    yield json.loads(line)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    test_log_matching()
    report = {'simulated': audit()}
    if sys.argv[1:]:
        from j604_native_loader import installed
        report['observed'] = observed_instances(read_log(sys.argv[1:]), installed())
    print(json.dumps(report, indent=2))
