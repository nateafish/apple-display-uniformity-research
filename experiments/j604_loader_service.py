"""Match a J604 main service and replay property handling from local images.

Only read selected flags from registry snapshots. Service tokens are synthetic.
No live service open, property changes, loader process, calibration or panel commands.
"""
from itertools import permutations, product
import json

import unicorn as uc
import unicorn.arm64_const as reg

from bcal_loader_sources_static import literal, slices
from factory_bcal import local_record, payload, registry
from j604_loader_launch import Launch, USER, DISPLAY, assets
from j604_preset_restore import FB, Images

ROOT = 0x1B6C99000
COUNT, TABLE = 0x1EE32A8D0, 0x1EE32A8D8
MAIN, OUT = 0x100000, 0x101000
CUSTOM, ALL, NORMAL, ACTIVE = 0x45100, 0x45120, 0x45140, 0x45160
KEYS = {USER: 'IOMFBLaunchFDRUserCal', CUSTOM: 'IOMFBCalDataCustomLocation',
        ALL: 'ADCLLoadAll', NORMAL: 'NormalModeEnable', ACTIVE: 'NormalModeActive'}
IOKIT = '/System/Library/Frameworks/IOKit.framework/Versions/A/IOKit'


def services():
    # No serial numbers, names or service IDs exported. Match the panel by
    # the property used in the existing factory record test.
    (product_entry,) = registry('-p', 'IODeviceTree', '-r', '-n', 'product', '-d', '1')
    panel = product_entry['coverglass-serial-number'].decode('ascii')
    assert panel
    rows = []
    for item in registry('-r', '-c', 'IOMobileFramebuffer', '-d', '1'):
        assert item['IOClass'] == 'IOMobileFramebufferShim'
        fields = ('dfr', 'AppleTV', 'external', 'primary', 'IOMFBSupports2DBL', *KEYS.values())
        selected = {k: item.get(k) for k in fields}
        assert all(x is None or type(x) in (bool, int) for x in selected.values())
        selected['panel_match'] = panel in item.get('Panel_ID', '')
        rows.append(selected)
    assert len(rows) == 3
    assert sum(r['panel_match'] and r['IOMFBSupports2DBL'] is True for r in rows) == 1
    return rows


def framework(v):
    for offset, name in {
        0x35828: '_iomfb_populate_all_display_infos',
        0x358E4: '___iomfb_populate_all_display_infos_block_invoke',
        0x362C0: '_iomfb_match_callback',
        0x2CA5C: '_isServicingExternal', 0x29004: '_isServicingInternalSecondary',
        0x31E08: '_IOMobileFramebufferGetMainDisplay', 0x31B64: '_iomfb_get_display',
        0x2B8CC: '_IOMobileFramebufferOpen', 0x310C0: '_IOMobileFramebufferGetServiceObject',
    }.items():
        v.label(FB, ROOT+offset, name)
    for addr, name in [(0x1B811C780, '_IOIteratorNext'), (0x1B811C820, '_IOServiceOpen'),
                       (0x1B8133730, '_IORegistryEntrySearchCFProperty')]:
        v.label(IOKIT, v.stub(addr), name)
    for key, offset in [('dfr', 0xE88), ('AppleTV', 0xEA8), ('external', 0xE48), ('primary', 0xA48)]:
        assert v.read(v.ptr(0x1E647E000+offset+16), len(key)+1) == key.encode()+b'\0'
    assert v.ptr(0x1E647E598) == ROOT+0x358E4
    v.check({ROOT+k: op for k, op in {
        0x36318: 'add x20, x20, #0x2c7', 0x36324: 'mov w9, #0xa0',
        0x36330: 'add x9, x9, #0x8d8', 0x3633C: 'bl #0x1b811c780',
        0x36344: 'mov x26, x0', 0x36350: 'add x2, x2, #0xe88',
        0x3635C: 'bl #0x1b8133730', 0x36370: 'cset w27, ne',
        0x36394: 'add x2, x2, #0xea8', 0x363A0: 'bl #0x1b8133730',
        0x363BC: 'cbz w28, #0x1b6ccf3c8', 0x363C0: 'mov w20, #0',
        0x363CC: 'bl #0x1b6cc5a5c', 0x363E0: 'bl #0x1b6cc2004',
        0x2CA84: 'add x2, x2, #0xe48', 0x2CA8C: 'bl #0x1b8133730',
        0x2CAB0: 'mov w20, #0', 0x29018: 'str wzr, [x1]',
        0x29034: 'add x2, x2, #0xa48', 0x2903C: 'bl #0x1b8133730',
        0x29064: 'cset w0, ne', 0x31E1C: 'bl #0x1b6cce828',
        0x31E90: 'b #0x1b6ccab64', 0x31B80: 'ldr w0, [x0, #0x14]',
        0x31B94: 'mov x3, x19', 0x31B98: 'bl #0x1b6cc48cc',
        0x2B900: 'mov x20, x0', 0x2B910: 'str w20, [x0, #0x10]',
        0x2B924: 'bl #0x1b811c820', 0x310C4: 'ldr w0, [x0, #0x10]',
    }.items()})
    assert v.read(0x1B6CDF2C7, 10) == b'IOService\0'


def match(v, rows):
    """Use actual table-selection operations with modeled query responses."""
    u = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    for p in (0x29000, 0x2B000, 0x31000, 0x36000):
        u.mem_map(ROOT+p, 4096, uc.UC_PROT_EXEC | uc.UC_PROT_READ)
        u.mem_write(ROOT+p, v.read(ROOT+p, 4096))
    u.mem_map(COUNT & ~4095, 8192, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    u.mem_map(MAIN, 8192, uc.UC_PROT_READ | uc.UC_PROT_WRITE)

    def run(start, stop, **inputs):
        for name, value in inputs.items():
            u.reg_write(getattr(reg, 'UC_ARM64_REG_'+name.upper()), value)
        u.emu_start(ROOT+start, ROOT+stop, count=200)
        assert u.reg_read(reg.UC_ARM64_REG_PC) == ROOT+stop
        return u.reg_read(reg.UC_ARM64_REG_X0)

    u.mem_write(COUNT, len(rows).to_bytes(4, 'little'))
    for i, row in enumerate(rows):
        token = 1+i
        assert not row['dfr'] and not row['AppleTV']
        run(0x363D0, 0x363D4, x0=int(bool(row['external'])))
        secondary = run(0x29060, 0x29068, x8=row['primary'] or 0)
        run(0x363E4, 0x363F8, x26=token, x0=secondary, x23=TABLE+i*160, x27=0)
    chosen = [i for i, row in enumerate(rows) if not row['external'] and not row['primary']]
    if not chosen:
        assert run(0x31E20, 0x31E68) == 0xE00002C0
        return None
    slot = run(0x31E20, 0x31E74)
    assert slot == TABLE+chosen[0]*160
    token = run(0x31B78, 0x31B84, x0=slot, x1=OUT)
    run(0x2B908, 0x2B914, x19=OUT, x20=token, x0=MAIN)
    assert run(0x310C0, 0x310C8, x0=MAIN) == token == 1+chosen[0]
    return rows[token-1]


class Properties(Launch):
    """Run both boolean helpers including missing-key and error branches."""
    def __init__(self, code, factory, props, *, service=True, normal_error=False, schedule=()):
        super().__init__(code, factory, assets(143), None, initial=False)
        self.props = props.copy()
        self.schedule = list(schedule)
        self.service = service
        self.normal_error = normal_error
        self.reads = []
        self.failure = None
        self.u.hook_add(uc.UC_HOOK_CODE, self.fail, begin=0xB08, end=0xB08)

    def fail(self, u, pc, size, data):
        self.failure = u.reg_read(reg.UC_ARM64_REG_LR)
        u.emu_stop()  # fatal logging path, no execution of exit or cleanup

    def stub(self, u, pc, size, data):
        x, y, z, w = [u.reg_read(reg.UC_ARM64_REG_X0+i) for i in range(4)]
        lr = u.reg_read(reg.UC_ARM64_REG_LR)
        if pc in (0xA38, 0xA90):
            # Execute these helpers rather than supplying their results.
            assert x == 1 and y in KEYS
            return
        if pc == 0x35E10:
            assert x == DISPLAY and lr == 0x1A88
            value = int(self.service)
        elif pc == 0x35E60:
            assert x == 1 and w == 0 and y in self.props
            assert lr in (0xA5C, 0xABC)
            current = self.schedule.pop(0) if y == ALL and self.schedule else self.props[y]
            self.reads.append((y, current, lr))
            value = 0 if current is None else (0x112010 if current else 0x112008)
        elif pc == 0x35CF0:
            assert x in (0x112010, 0x112008)
            value = int(x == 0x112010)
        elif pc == 0x35DC0:
            assert lr == 0xAF8 and x in KEYS
            value = 0
        elif pc == 0x35E90 and self.normal_error and z == 0x112008:
            assert x == 1 and y == NORMAL and lr == 0x3808
            value = 0xE00002C7
        else:
            return super().stub(u, pc, size, data)
        u.reg_write(reg.UC_ARM64_REG_X0, value)
        u.reg_write(reg.UC_ARM64_REG_PC, lr)

    def play(self):
        self.u.emu_start(0x75A0, 0x7DF4, count=50_000_000, timeout=12_000_000)
        assert self.u.reg_read(reg.UC_ARM64_REG_PC) == (0xB08 if self.failure else 0x7DF4)
        if not self.failure:
            assert self.u.reg_read(reg.UC_ARM64_REG_X0) == 0
            assert self.names == [b'primary-1'] and self.primary == self.handlers == 1
        return ([v for k, v, *_ in self.events if k == 'power'], self.results, self.failure)


def audit():
    v = Images()
    framework(v)
    rows = services()
    selected = match(v, rows)
    assert selected['panel_match'] and selected['IOMFBSupports2DBL'] is True
    assert sum(bool(r['external']) for r in rows) == 2
    assert all(match(v, order) is selected for order in permutations(rows))
    assert match(v, [r for r in rows if r['external']]) is None
    secondary = dict(selected, primary=1)
    assert match(v, [secondary]) is None
    assert match(v, [secondary, selected]) is selected
    factory = payload(local_record()[0])
    code = dict(slices())['arm64e']
    assert all(literal(code, k+16) == key.encode() for k, key in KEYS.items())
    current = {k: selected[key] for k, key in KEYS.items()}
    assert current[CUSTOM] is None and current[ALL] is False
    assert current[NORMAL] is True and current[ACTIVE] is True
    assert current[USER] is None

    def trial(props, expected_power, expect_block, error=None, **kwargs):
        sim = Properties(code, factory, current | props, **kwargs)
        power, results, failure = sim.play()
        assert (power, failure) == (expected_power, error)
        assert results == ([(2, 'success')] if expect_block else [])
        assert sim.samples == ([factory[255:24447]] if expect_block else [])
        if not error:
            assert [k for k, _, _ in sim.reads].count(USER) == 1
            assert [k for k, _, _ in sim.reads].count(ALL) == 3
            assert [k for k, _, _ in sim.reads].count(CUSTOM) == 1
            assert [k for k, _, _ in sim.reads].count(NORMAL) == 2
            assert not sim.schedule
        return sim

    baseline = trial({}, [], False)
    reload_case = trial({USER: True}, [0, 1], True)
    for user, all_blocks, normal in product((None, False, True), (False, True), (False, True)):
        sim = trial({USER:user, ALL:all_blocks, NORMAL:normal},
                    [0, 1] if user else [], user or all_blocks)
        assert sim.reads[:2] == [(USER, user, 0xA5C), (NORMAL, normal, 0xABC)]
    # The ALL property is read for each source. Only the first can affect
    # the complete factory record. A later true does not re-open source 2.
    for schedule in product((False, True), repeat=3):
        sim = trial({}, [], schedule[0], schedule=schedule)
        assert tuple(x for k, x, _ in sim.reads if k == ALL) == schedule
    assert not trial({USER:True}, [], False, 0x3740, service=False).reads
    trial({USER:True, NORMAL:None}, [], False, 0xB08)
    trial({USER:True, ALL:None}, [0], False, 0xB08)
    trial({USER:True}, [], False, 0x383C, normal_error=True)
    trial({USER:True, ACTIVE:None}, [], False, 0xB08, normal_error=True)
    trial({USER:True, ACTIVE:False}, [0,1], True, normal_error=True)
    return dict(snapshot_services=len(rows), entries_containing_panel_tag=sum(
        1 for row in rows if row['panel_match']), primary_matches_2dbl=True,
        permutations=6, synthetic_property_cases=26,
        snapshot_properties={KEYS[k]:v for k,v in current.items()},
        snapshot_replay_block47=len(baseline.results), usercal_replay_block47=len(reload_case.results),
        live_calibration_performed=False)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
