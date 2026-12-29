"""J604 26D5036l. Can macOS deliver BCAL in the wake HPD gap before BLM M3 loads?

Replay the real wake split observed in 26D5036l logs (power_on skips
enable_timings_gated when VideoInterfaceIOAV is not yet plugged, releases the
display lock with BLM active=0, and hotPlug_notify later enables timings).
Compare ordinary, mixed (gain=1.0 vs gain=0.0), and BCAL-only ADCL v5 records
across boot, wake HPD gaps, 08:32-style silent wakes, and active-BLM preset
switches on one persistent display, pipe, BLM, UserCal, and register bank.

No real UCAL, service, DCP, M3, power change, or optical measurement.
"""
import json
import struct
import sys

import unicorn as uc
from unicorn.arm64_const import UC_ARM64_REG_PC, UC_ARM64_REG_S10, UC_ARM64_REG_X0

from bcal_boot_order_static import DISPLAY, MAIN, SECONDARY, cfg, mandatory, reachable, slot, verify
from bcal_isolation import N, SIZE
from bcal_postpack import CTRL as WORD, LIMIT, SLOTS
from j604_bcal_gate import L
from j604_bcal_gate_outcomes import REJECT, STACK as CONFIG_SP, WORK
from j604_calibrator_toolbox import BUF, Fragment, SP
from j604_first_pipe import timings
from j604_first_replay import normal
from j604_loader_power import OUT, STATS, stats
from j604_loader_service import ACTIVE as PROP_ACTIVE, ALL as PROP_ALL, CUSTOM as PROP_CUSTOM, NORMAL as PROP_NORMAL, USER as PROP_USER
from j604_stopped_hard import (ACTIVE, BLM, BUS, CTRL, D, DEVICE, HAL, HARD, Lab, MODE, P,
                               SOFT, T1, THREAD, TIME, USER, check as hard_check, complete,
                               power, probe, ready, reply, stop)
from j604_stopped_pack import pack, read_coverage, restart, start
from j604_ucal_aftg import bits
from j604_ucal_cycle import State
from j604_ucal_default import Normal
from j604_ucal_neutral import Children
from j604_ucal_panel import expected_blocks
from j604_ucal_restore import B as FRAMEWORK, Restore, checks as restore_checks
from j604_ucal_v5 import MIXED, SINGLE


def scan_static_proofs(d):
    """Exhaustive instruction & call-site proofs on staged 26D5036l DCP."""
    slot(d, DISPLAY, 0xA30, 0x27F4B4, 0xB415)
    slot(d, SECONDARY, 0x3B8, 0x300AB8, 0x3DB9)
    verify(d, {
        # power_on skips enable_timings_gated (0x290350) when VideoInterfaceIOAV+0x58 == 0
        0x2902F8: 'ldr x0, [x19, #0x6120]',
        0x29030C: 'ldr x8, [x16, #0x58]!',
        0x290314: 'blraa x8, x16',
        0x290318: 'cbz w0, #0x29037c',
        0x290350: 'bl #0x27f8e8',
        0x2903A0: 'blraa x8, x16',
        # hotPlug_notify helper (0x285888) calls DISPLAY+0xa30 (0x27f4b4) -> enable_timings_gated
        0x2859C0: 'mov x17, #0xa30',
        0x2859D0: 'blraa x8, x16',
        0x27F4F0: 'ldr x0, [x19, #0x6120]',
        0x27F504: 'ldr x8, [x16, #0x58]!',
        0x27F50C: 'blraa x8, x16',
        0x27F510: 'cbz w0, #0x27f674',
        0x27F540: 'ldr w8, [x20, #8]',
        0x27F544: 'cbz w8, #0x27f5ec',
        0x27F5C4: 'bl #0x27f8e8',
        # UserCal aft_gain writers: only set_aft_gain (0x32caa8) and factory reset req 4 (0x275c24)
        0x275BA8: 'cmp w20, #4',
        0x275C24: 'str wzr, [x19, #0x1c]',
        0x32CAA8: 'str s8, [x20, #0x1c]',
    })
    # Exhaustive call-site scan across DCP text (0x100000..0x450000):
    # 1. UPBlock::static_config (+0x40, PAC 0x4e2c) -> ONLY 0x333264 (UPPipeDCP_H16GSC::power_on)
    # 2. BLM::full_refresh (+0x120, PAC 0x714c) -> ONLY 0x2ff870 (display-data-adcl) & 0x2ffabc (res 7)
    # 3. BLM zone packer (0x2c8da0) -> ONLY 0x2cf474 (static_config) & 0x2c81f4 (full_refresh)
    # 4. enable_timings_gated (0x27f8e8) -> ONLY 4 direct callers
    static_sites, refresh_sites, packer_sites, timing_sites = [], [], [], []
    for off in range(0x100000, 0x450000, 4):
        w = struct.unpack_from('<I', d, off)[0]
        if (w & 0xFFFFFFE0) == (0xF2E00000 | (0x4E2C << 5)):
            static_sites.append(off)
        elif (w & 0xFFFFFFE0) == (0xF2E00000 | (0x714C << 5)):
            refresh_sites.append(off)
        elif (w & 0xFC000000) in (0x94000000, 0x14000000):
            imm = w & 0x03FFFFFF
            if imm & 0x02000000:
                imm -= 0x04000000
            dst = off + imm * 4
            if dst == 0x2C8DA0:
                packer_sites.append(off)
            elif dst == 0x27F8E8:
                timing_sites.append(off)
    assert static_sites == [0x333264]
    assert refresh_sites == [0x2FF870, 0x2FFABC]
    assert packer_sites == [0x2C81F4, 0x2CF474]
    assert timing_sites == [0x27F5C4, 0x290350, 0x290B90, 0x2916B0]
    # Prove 0x290318 -> 0x29037c cannot reach 0x290350 (enable_timings_gated)
    g = cfg(d, 0x2902F8, 0x290430)
    assert not reachable(g, 0x29037C, 0x290350)
    mandatory(g, 0x2902F8, 0x29037C, 0x290314, 0x290318)
    # Prove 0x27f4b4 -> 0x27f5c4 requires both is_plugged (0x27f50c) and controller on (0x27f540)
    h = cfg(d, 0x27F4B4, 0x27F680)
    mandatory(h, 0x27F4B4, 0x27F5C4, 0x27F50C, 0x27F510, 0x27F540, 0x27F544)
    return dict(
        static_config_callers=[hex(x) for x in static_sites],
        full_refresh_callers=[hex(x) for x in refresh_sites],
        packer_callers=[hex(x) for x in packer_sites],
        enable_timings_callers=[hex(x) for x in timing_sites],
    )


def verify_skylight_zero_gain(v):
    """Emulate installed SkyLight 0x182acaa64..0x182acab48 for returned gain 0.0 vs error."""
    v.check({
        0x182ACAA64: 'mov x21, x0',
        0x182ACAA7C: 'fmov s11, #1.00000000',
        0x182ACAAA4: 'ldr s0, [sp, #0x18]',
        0x182ACAAA8: 'fmov s10, #1.00000000',
        0x182ACAAAC: 'fcmp s0, #0.0',
        0x182ACAAB0: 'b.eq #0x182acab40',
        0x182ACAB38: 'fmov s10, #1.00000000',
        0x182ACAB48: 'str s10, [x19, #0xf60]',
    })
    # Case 1: command succeeded (w21=1), CFData returned 4 bytes of float 0.0
    t = Fragment(v, 0x182ACAA40)
    obj = BUF + 0x200
    t.put(SP + 0x40, BUF + 0x100)  # non-null CFData placeholder
    t.put(SP + 0x18, 0.0, 'f')
    t.put(obj + 0xF60, -1.0, 'f')
    t.run(0x182ACAAA4, 0x182ACAB40, x19=obj, x20=0, x21=1)
    assert t.u.reg_read(UC_ARM64_REG_PC) == 0x182ACAB40
    # Skip release call at 0x182acab44 and execute the store at 0x182acab48
    t.run(0x182ACAB48, 0x182ACAB4C, x19=obj)
    assert t.get(obj + 0xF60, 'f') == 1.0
    # Case 2: command failed (w21=0), falls back to 1.0 via error path
    t2 = Fragment(v, 0x182ACAA40)
    t2.put(SP + 0x40, 0)
    t2.put(obj + 0xF60, -1.0, 'f')
    t2.run(0x182ACAA64, 0x182ACAB20, x0=0, x19=obj)
    assert t2.u.reg_read(UC_ARM64_REG_PC) == 0x182ACAB20
    t2.run(0x182ACAB38, 0x182ACAB3C, x19=obj)
    assert struct.unpack('<f', struct.pack('<I', t2.u.reg_read(UC_ARM64_REG_S10) & 0xFFFFFFFF))[0] == 1.0
    t2.run(0x182ACAB48, 0x182ACAB4C, x19=obj)
    assert t2.get(obj + 0xF60, 'f') == 1.0
    return dict(zero_gain_maps_to=1.0, zero_gain_skips_error_log=True, error_fallback=1.0)


def build_records(lab):
    """Build ordinary (gain=1), mixed A/B (gain=1 & gain=0), and BCAL-only A/B v5 records."""
    base = Children(lab.cases).records()
    ref = lab.cases
    # Construct gain=0.0 versions of mixed A and B using the same installed encoder instructions
    parts_gain1 = [c for _, _, c in __import__('j604_ucal_v5').entries(base[None])]
    assert parts_gain1[-1][:4] == b'GTFA' and struct.unpack_from('<f', parts_gain1[-1], 12)[0] == 1.0
    parts_gain0 = parts_gain1[:-1] + [parts_gain1[-1][:12] + struct.pack('<f', 0.0)]
    prev = ref.ordinary
    try:
        ref.ordinary = parts_gain0
        mixed_zero = {k: ref.case(k) for k in 'AB'}
        single = {k: ref.case(k, only=True) for k in 'AB'}
    finally:
        ref.ordinary = prev
    assert all(len(v) == MIXED for v in mixed_zero.values())
    assert all(len(v) == SINGLE for v in single.values())
    return dict(
        ordinary=base[None],
        mixed1_A=base['A'], mixed1_B=base['B'],
        mixed0_A=mixed_zero['A'], mixed0_B=mixed_zero['B'],
        single_A=single['A'], single_B=single['B'],
    )


def map_extra_pages(m, d):
    for pg in (0x27F000, 0x285000, 0x290000, 0x291000, 0x300000):
        if not any(lo <= pg <= hi for lo, hi, _ in m.cpu.mem_regions()):
            m.cpu.mem_map(pg, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            m.cpu.mem_write(pg, d[pg:pg + 4096])


def stats_words_unlocked_check(m):
    assert not m.active() and m.state() == (T1, 1)
    assert power(m) == (1, 1, 1, 1, 1, 2, 1, 0)
    _, touched = read_coverage(m, lambda: stats(m.cpu, obj=BLM, stream=BUS, stack=CONFIG_SP))
    expected_touched = (bytes(4) + bytes([1]) * 8) * N if m.valid else bytes(SIZE)
    assert touched == expected_touched
    return tuple(m.get(STATS + 4 * i, 'I') for i in range(35))


def power_on_unplugged(pipe, gain):
    """Real sleep/wake power_on: pack runs at 0 ms, is_plugged()==0 skips enable_timings, unlocks L."""
    m = pipe.m
    caller, host = start(pipe, gain)
    pack(m, gain)
    packed_valid = bool(m.valid)
    packed_ctrl = m.get(OUT + WORD, 'I')
    packed_limit = m.get(OUT + LIMIT, 'I')
    packed_zones = m.zones()
    # Return from pipeline->power_on (0x2902f4) to 0x2902f8.
    m.cpu.context_restore(caller)
    m.go(0x2902F8, 0x290308)
    # Model VideoInterfaceIOAV+0x58 (is_plugged) returning 0 because TCON is still booting.
    m.go(0x290318, 0x29037C, x0=0)
    assert m.cpu.reg_read(UC_ARM64_REG_PC) == 0x29037C
    # Skip the auxiliary block call at 0x2903a0/0x2903cc, finish power_on exit path (0x2903d0..0x291234).
    m.go(0x2903D0, 0x290428)
    m.go(0x2904E0, 0x2910FC)
    m.go(0x297424, 0x2974C4)
    m.go(0x291114, 0x29113C)
    m.go(0x291168, 0x2911D8)
    m.go(0x2911DC, 0x2911F8, x0=0)
    m.go(0x291228, 0x291234)
    probe(m, gain)
    complete(m, 1)
    reply(m, host, 1)
    # Lock L is now FREE, controller & device are ON, run_mode=2, TIME=0, BLM active=0!
    assert m.state() == (0, 0)
    assert power(m) == (1, 1, 1, 1, 0, 2, 0, 0)
    assert not m.active()
    return dict(valid=packed_valid, ctrl=packed_ctrl, limit=packed_limit, zones=packed_zones)


def hotplug_enable_timings(pipe, gain):
    """Real HPD arrival (~+179..+198 ms): 0x27f4b4 -> 0x27f5c4 -> enable_timings -> M3 + stats + active=1."""
    m = pipe.m
    assert m.state() == (0, 0) and not m.active()
    zones_before = m.zones()
    ctrl_before = m.get(OUT + WORD, 'I')
    limit_before = m.get(OUT + LIMIT, 'I')
    # Acquire display lock L on T1 (matching hotPlug_notify gated workloop)
    m.put(THREAD, T1)
    m.put(L + 8, T1)
    m.put(L + 16, 1, 'I')
    assert m.state() == (T1, 1)
    # Run 0x27f4b4 entry: check VideoInterfaceIOAV+0x58 (now plugged=1!) and D+0x4734 (controller=1!)
    m.go(0x27F4D4, 0x27F500, x0=D, x1=1, sp=CONFIG_SP)
    m.go(0x27F510, 0x27F528, x0=1)
    m.go(0x27F52C, 0x27F548, x0=1)
    # Reaches 0x27f5c4 -> enable_timings_gated(D, 1) -> BLM M3 load + stats + active=1
    result = []
    seq = timings(m, *pipe.config, changed=False, video=False,
                  on_stats=lambda obj: result.append(stats_words_unlocked_check(obj)))
    assert seq == ['mode1', 'imem', 'dmem', 'mode2', 'active'] and len(result) == 1
    assert m.active()
    # Release display lock L
    m.put(L + 8, 0)
    m.put(L + 16, 0, 'I')
    assert m.state() == (0, 0)
    # Prove hotPlug_notify + enable_timings NEVER repacked zones or altered CTRL/LIMIT!
    assert m.zones() == zones_before
    assert m.get(OUT + WORD, 'I') == ctrl_before
    assert m.get(OUT + LIMIT, 'I') == limit_before
    # Normal mode 4 + incremental update
    normal(m)
    writes = m.step(0x2D82E4, stream=BUS)
    assert len(writes) == 336 and not any(p in SLOTS for p, _ in writes)
    assert m.zones() == zones_before
    return result[0]


def run_gain_query(lab, pipe, raw, *, single=False, expect_gain=1.0):
    """Run IOMobileFramebuffer 0x1010005 get_aft_gain + UserCalibration_ReadEAN (if gain==0)."""
    m = pipe.m
    assert m.state() == (0, 0)
    replayer = Restore(lab, pipe.gain, m)
    outcome = replayer.query(raw, padded=True)
    assert m.state() == (0, 0)
    handled = [k for kind, k in replayer.events if kind == 'block']
    if outcome == 'direct':
        assert not handled and not replayer.seen
        return dict(outcome='direct', blocks=0, bcal=None, gain=pipe.gain.read())
    assert outcome == 'replayed'
    if single:
        assert handled == [47]
        assert len(replayer.data) == ((SINGLE + 4095) // 4096) * 4096 == 24576
    else:
        has_bcal = len(raw) == MIXED
        assert handled == expected_blocks('B' if has_bcal else None, False, True)
        assert len(replayer.data) == (139264 if has_bcal else 114688)
    assert pipe.gain.read() == expect_gain
    bcal_status = replayer.seen[0] if replayer.seen else None
    return dict(outcome='replayed', blocks=len(handled),
                bcal='accepted' if bcal_status == 0 else ('rejected' if bcal_status == REJECT else None),
                gain=pipe.gain.read())


def classify_zones(lab, packed):
    if not packed['valid']:
        assert packed['ctrl'] == 0x111040 and packed['limit'] == 13860
        return 'fallback_13860'
    assert packed['ctrl'] == 0x11107C and packed['limit'] == 20646
    for k, z in lab.zones.items():
        if packed['zones'] == z:
            return k
    raise AssertionError('Unrecognized zone bank')


def run_scenario(lab, records, stats_ref, name, rec_key, *, boot_query, expect_gain, single=False):
    pipe, gain = ready(lab)
    m = pipe.m
    map_extra_pages(m, lab.d)
    raw = records[rec_key]
    assert m.active() and m.valid and m.zones() == lab.zones['A'] and gain.read() == 0.0
    trace = {}

    # Phase 0: Cold boot active-BLM gain query (optional for clean-wake control)
    if boot_query:
        trace['boot'] = run_gain_query(lab, pipe, raw, single=single, expect_gain=expect_gain)
    else:
        trace['boot'] = dict(outcome='skipped', valid=bool(m.valid), gain=gain.read())

    # Phase 1: Sleep -> Wake #1 (unplugged power_on -> +62ms HPD-gap gain query -> +179ms hotPlug M3)
    stop(pipe, gain)
    w1_pack = power_on_unplugged(pipe, gain)
    w1_q = run_gain_query(lab, pipe, raw, single=single, expect_gain=expect_gain)
    w1_stats = hotplug_enable_timings(pipe, gain)
    trace['wake1'] = dict(
        packed=classify_zones(lab, w1_pack),
        gap_query=w1_q,
        valid_after_gap=bool(m.valid),
        stats_tag='fallback' if not m.valid else ('A' if w1_stats == stats_ref['A'] else ('B' if w1_stats == stats_ref['B'] else 'other')),
    )

    # Phase 2: Sleep -> Wake #2 (unplugged power_on -> +62ms HPD-gap gain query -> hotPlug M3)
    stop(pipe, gain)
    w2_pack = power_on_unplugged(pipe, gain)
    w2_q = run_gain_query(lab, pipe, raw, single=single, expect_gain=expect_gain)
    w2_stats = hotplug_enable_timings(pipe, gain)
    trace['wake2'] = dict(
        packed=classify_zones(lab, w2_pack),
        gap_query=w2_q,
        valid_after_gap=bool(m.valid),
        stats_tag='fallback' if not m.valid else ('A' if w2_stats == stats_ref['A'] else ('B' if w2_stats == stats_ref['B'] else 'other')),
    )

    # Phase 3: Sleep -> Wake #3 (08:32-style silent wake: NO gain query in HPD gap)
    stop(pipe, gain)
    w3_pack = power_on_unplugged(pipe, gain)
    w3_stats = hotplug_enable_timings(pipe, gain)
    trace['wake3_silent'] = dict(
        packed=classify_zones(lab, w3_pack),
        valid=bool(m.valid),
        stats_tag='fallback' if not m.valid else ('A' if w3_stats == stats_ref['A'] else ('B' if w3_stats == stats_ref['B'] else 'other')),
    )

    # Phase 4: Preset switch (HPD stays plugged -> BLM active=1 BEFORE WindowServer gain query!)
    if m.valid:
        stop(pipe, gain)
        restart(pipe, gain)
        assert m.active()
        preset_q = run_gain_query(lab, pipe, raw, single=single, expect_gain=expect_gain)
        trace['preset_active'] = dict(query=preset_q, valid_after=bool(m.valid))
    else:
        trace['preset_active'] = dict(skipped_reason='already_invalid')

    return trace


def reference_stats(lab, records):
    """Compute exact 35-word BLM stats reference for A and B on this same fixture."""
    out = {}
    for k in 'AB':
        pipe, gain = ready(lab)
        m = pipe.m
        map_extra_pages(m, lab.d)
        stop(pipe, gain)
        if k == 'B':
            q = run_gain_query(lab, pipe, records['single_B'], single=True, expect_gain=0.0)
            assert q['bcal'] == 'accepted'
        out[k] = restart(pipe, gain)
    diffs = [i for i, (a, b) in enumerate(zip(out['A'], out['B'])) if a != b]
    assert diffs == [0, 1]
    return out


def verify_ordinary_loader(lab, records):
    """Verify IOMFB_FDR_Loader ordinary boot preserves gain=0.0 and skips 47 on mixed0 & single."""
    control = restore_checks(lab.d)
    props = {PROP_ALL: False, PROP_USER: None, PROP_CUSTOM: None, PROP_NORMAL: True, PROP_ACTIVE: True}
    out = {}
    for name, expected_len, expected_pad, expected_n in (
        ('mixed0_B', MIXED, 1544, 75), ('single_B', SINGLE, 104, 0),
        ('mixed0_A', MIXED, 1544, 75), ('single_A', SINGLE, 104, 0),
    ):
        st = State(lab, control, 'A')
        st.record = records[name]
        r = Normal(st, props)
        assert r.play() == ([], [], None)
        assert r.closed == (expected_len, expected_pad)
        assert len(r.verified()) == expected_n
        assert not [e for e in r.events if e[:1] == ('block',) and e[2] == 47]
        assert st.gain.read() == 0.0
        out[name] = dict(length=expected_len, pad=expected_pad, user_blocks=expected_n, gain_after=0.0, loader_47=0)
    return out


def audit():
    lab = Lab()
    hard_check(lab)
    static_proofs = scan_static_proofs(lab.d)
    skylight = verify_skylight_zero_gain(lab.v)
    records = build_records(lab)
    loader_ordinary = verify_ordinary_loader(lab, records)
    stats_ref = reference_stats(lab, records)

    # Sanity check zone difference between A and B: S1/S2 table byte-identical,
    # S3..S6 offset table all-zero in B with exactly 4,032 differing 32-bit words.
    za, zb = lab.zones['A'], lab.zones['B']
    assert len(za) == len(zb) == 2 and za[0] == zb[0]
    assert zb[1] == bytes(len(zb[1]))
    wa = struct.unpack(f'<{len(za[1]) // 4}I', za[1])
    wb = struct.unpack(f'<{len(zb[1]) // 4}I', zb[1])
    diff_zones = sum(a != b for a, b in zip(wa, wb))
    assert diff_zones == 4032

    scenarios = {
        'ordinary_boot': run_scenario(
            lab, records, stats_ref, 'ordinary_boot', 'ordinary',
            boot_query=True, expect_gain=1.0),
        'mixed_B_gain1_boot_deadlock': run_scenario(
            lab, records, stats_ref, 'mixed_B_gain1_boot_deadlock', 'mixed1_B',
            boot_query=True, expect_gain=1.0),
        'mixed_B_gain0_boot_recover': run_scenario(
            lab, records, stats_ref, 'mixed_B_gain0_boot_recover', 'mixed0_B',
            boot_query=True, expect_gain=0.0),
        'single_B_only_boot_recover': run_scenario(
            lab, records, stats_ref, 'single_B_only_boot_recover', 'single_B',
            boot_query=True, expect_gain=0.0, single=True),
        'mixed_B_gain1_clean_wake1': run_scenario(
            lab, records, stats_ref, 'mixed_B_gain1_clean_wake1', 'mixed1_B',
            boot_query=False, expect_gain=1.0),
        'mixed_A_gain0_boot_recover': run_scenario(
            lab, records, stats_ref, 'mixed_A_gain0_boot_recover', 'mixed0_A',
            boot_query=True, expect_gain=0.0),
        'single_A_only_boot_recover': run_scenario(
            lab, records, stats_ref, 'single_A_only_boot_recover', 'single_A',
            boot_query=True, expect_gain=0.0, single=True),
        'mixed_A_gain1_clean_wake1': run_scenario(
            lab, records, stats_ref, 'mixed_A_gain1_clean_wake1', 'mixed1_A',
            boot_query=False, expect_gain=1.0),
    }

    # Explicit high-level assertions capturing the core findings
    s = scenarios
    # 1. Ordinary UCAL stays A everywhere
    assert s['ordinary_boot']['wake1']['packed'] == 'A'
    assert s['ordinary_boot']['wake2']['packed'] == 'A'
    assert s['ordinary_boot']['preset_active']['valid_after'] is True
    # 2. Hybrid B with gain=1.0 hits the boot deadlock
    assert s['mixed_B_gain1_boot_deadlock']['boot']['bcal'] == 'rejected'
    assert s['mixed_B_gain1_boot_deadlock']['wake1']['gap_query']['outcome'] == 'direct'
    assert s['mixed_B_gain1_boot_deadlock']['wake1']['packed'] == 'fallback_13860'
    assert s['mixed_B_gain1_boot_deadlock']['wake2']['packed'] == 'fallback_13860'
    # 3. Hybrid B with gain=0.0 and BCAL-only B recover in Wake #1 gap, pack B on Wake #2 & silent Wake #3,
    #    and expose the active-BLM preset-switch hazard!
    for key in ('mixed_B_gain0_boot_recover', 'single_B_only_boot_recover'):
        assert s[key]['boot']['bcal'] == 'rejected'
        assert s[key]['wake1']['packed'] == 'fallback_13860'
        assert s[key]['wake1']['gap_query']['bcal'] == 'accepted'
        assert s[key]['wake1']['stats_tag'] == 'B'
        assert s[key]['wake2']['packed'] == 'B'
        assert s[key]['wake2']['gap_query']['bcal'] == 'accepted'
        assert s[key]['wake3_silent']['packed'] == 'B'
        assert s[key]['wake3_silent']['stats_tag'] == 'B'
        assert s[key]['preset_active']['query']['bcal'] == 'rejected'
        assert s[key]['preset_active']['valid_after'] is False
    # 4. Hybrid B with gain=1.0 when gain==0 at Wake #1 accepts B, packs B on Wake #2, AND survives preset switch!
    c = s['mixed_B_gain1_clean_wake1']
    assert c['wake1']['packed'] == 'A'
    assert c['wake1']['gap_query']['bcal'] == 'accepted'
    assert c['wake1']['stats_tag'] == 'B'
    assert c['wake2']['packed'] == 'B'
    assert c['wake2']['gap_query']['outcome'] == 'direct'
    assert c['wake3_silent']['packed'] == 'B'
    assert c['preset_active']['query']['outcome'] == 'direct'
    assert c['preset_active']['valid_after'] is True
    # 5. Controls with A mirror B with A zones and A stats
    for key in ('mixed_A_gain0_boot_recover', 'single_A_only_boot_recover'):
        assert s[key]['wake1']['gap_query']['bcal'] == 'accepted'
        assert s[key]['wake1']['stats_tag'] == 'A'
        assert s[key]['wake2']['packed'] == 'A'
        assert s[key]['wake3_silent']['packed'] == 'A'
        assert s[key]['preset_active']['valid_after'] is False
    assert s['mixed_A_gain1_clean_wake1']['wake2']['packed'] == 'A'
    assert s['mixed_A_gain1_clean_wake1']['preset_active']['valid_after'] is True

    return dict(
        static_proofs=static_proofs,
        skylight_zero_gain=skylight,
        loader_ordinary_zero_gain=loader_ordinary,
        zone_diff_words=diff_zones,
        stats_diff_indices=[0, 1],
        scenarios=scenarios,
        real_ucal_written=False,
        live_optical_local_dimming=None,
    )


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
