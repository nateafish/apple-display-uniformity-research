"""J604 UCAL v5: compare independent grid values and downstream control inputs.

This is not a renderer. The grid is a synthetic LAC input, not pixel values or
LED output. Only the final control word is carried to the synthetic M3 model.
No peripheral, timing, optical, driver or calibration-service interaction.
"""
from hashlib import sha256
from itertools import product
import json
import struct
import sys

from bcal_isolation import N, run
from bcal_postpack import CTRL, END, LIMIT
from j604_bcal_gate import dcp_file
from j604_bcal_gate_outcomes import META, STACK, BLM
from j604_lec_m3_control import (CACHE, CTRL as M3CTRL, JOBS, PORT, SAVED, STAGED,
                                fixture, image, job)
from j604_loader_power import OUT
from j604_ucal_neutral import Children, Color, check_color
from j604_ucal_panel import Lab, expected_blocks
from j604_ucal_prc import paths

GRID = 0x6E1840
FEATURES = tuple(product((0, 1), repeat=2))


def grid(t, lab, table, features, reverse):
    assert t.valid and t.active()
    t.turn_off()
    sloper, lac = features
    for addr, flag in ((0x2D0C70, sloper), (0x2D0C48, lac)):
        t.put(META+0x700, 1, 'I')
        t.put(META+0x840, flag, 'B')
        run(t.cpu, addr, END, sp=STACK, x0=BLM, x1=META+0x800, x2=META+0x700, lr=END)
    assert t.get(BLM+0xA0, 'B') == (sloper << 5 | lac << 4)
    # All values fit in twelve bits. Every position changes between the two
    # schedules and destinations can be identified without any panel data.
    grid = META+0x2000
    assert t.get(t.get(BLM+0xA8)+0x5C8) == grid
    indices = range(N, 0, -1) if reverse else range(1, N+1)
    samples = struct.pack(f'<{N}H', *indices)
    t.cpu.mem_write(grid, samples)
    t.start(False)
    trace = t.static()
    assert len(trace) == 48012
    assert t.valid and t.current == t.output == table and t.zones() == lab.zones[table]
    assert t.get(OUT+LIMIT, 'I') == 20646
    ctrl = t.get(OUT+CTRL, 'I')
    assert ctrl == (0x1103C | (lac << 6) | (sloper << 20))
    assert [v for p, v in trace if p == CTRL] == [ctrl, ctrl]
    assert t.cpu.mem_read(OUT+GRID, len(samples)) == samples
    assert [(p, v) for p, v in trace if GRID <= p < GRID+2*N] == [
        (GRID+4*i, x[0]) for i, x in enumerate(struct.iter_unpack('<I', samples))]
    stats = t.enable()
    swap = t.step(0x2D82E4)
    assert len(swap) == 336 and t.active() and t.mask() == 0
    assert t.get(OUT+CTRL, 'I') == ctrl and t.cpu.mem_read(OUT+GRID, len(samples)) == samples
    return trace, ctrl, stats, swap


def downstream(raw, b, ctrl):
    # Pass only the word read back above. The memory alias and task scheduling
    # are modeled. Each task starts on a fresh simulated M3 with fixed dimensions.
    results = {}
    for name, (_, _, flags, _) in JOBS.items():
        m, put, execute = fixture(raw, b)

        def read(p):
            return int.from_bytes(m.mem_read(p, 4), 'little')

        put(M3CTRL, ctrl)
        execute(0x9E0, 0xA16, r4=CACHE, r5=M3CTRL, r6=0)
        execute(0xA16, 0xA64)
        assert read(SAVED) == ctrl and m.mem_read(CACHE+0x31, 1)[0] == (ctrl >> 20 & 1)
        job(m, put, execute, name)
        after = read(M3CTRL)
        assert after == ((ctrl & ~0x210480) | flags)
        count, second = read(PORT+0x6C), read(PORT+0x1644)
        if name == 'Mapper':
            assert count and second == (count if ctrl & (1 << 20) else 0)
        results[name] = after, count, second
    return results


def differences(a, b):
    assert [p for p, _ in a] == [p for p, _ in b]
    return [(p, x, y) for (p, x), (_, y) in zip(a, b, strict=True) if x != y]


def audit():
    lab = Lab()
    paths(lab.d)
    check_color(lab.d)
    records = Children(lab.cases).records()
    raw = dcp_file('*/boot/*/usr/standalone/firmware/FUD/DCP.img4')
    assert raw[4096:] == lab.d and sha256(raw).hexdigest() == STAGED
    b = image(raw)
    outputs, jobs = {}, {}
    for table in 'AB':
        t = lab.new('A' if table == 'B' else 'B')
        r = Color(lab, records[table], t, 'before_factory', False)
        r.run()
        assert r.verified() == expected_blocks(table, False, True) and r.traces[0][0] == table
        for features in FEATURES:
            pair = []
            for reverse in (False, True):
                trace, ctrl, stats, swap = grid(t, lab, table, features, reverse)
                pair.append(trace)
                jobs[table, features, reverse] = downstream(raw, b, ctrl)
                outputs[table, features, reverse] = trace, stats, swap
                assert r.read_gain() == 1 and len(t.receipts) == 2
            assert [p for p, _, _ in differences(*pair)] == list(range(GRID, GRID+2*N, 4))
        r.prc.check_nodes()
    for key in 'AB':
        for reverse in (False, True):
            baseline = outputs[key, (0, 0), reverse][0]
            for features in FEATURES[1:]:
                sloper, lac = features
                diff = differences(baseline, outputs[key, features, reverse][0])
                assert [(p, x ^ y) for p, x, y in diff] == [(CTRL, (lac << 6) | (sloper << 20))]*2
    for features, reverse in product(FEATURES, (False, True)):
        ta, sa, fa = outputs['A', features, reverse]
        tb, sb, fb = outputs['B', features, reverse]
        assert [(p, y) for p, _, y in differences(ta, tb)] == [
            (0x6B8800+12*i+j, 0) for i in range(N) for j in (0, 4)]
        assert [i for i, (x, y) in enumerate(zip(sa, sb, strict=True)) if x != y] == [0, 1]
        assert fa == fb and jobs['A', features, reverse] == jobs['B', features, reverse]
    return dict(static_replays=len(outputs), grid_cells=N, grid_words_changed=N//2,
                control_combinations=len(FEATURES), bcal_changed_words=2*N, m3_jobs=list(JOBS),
                m3_trials=len(JOBS)*len(jobs), source='test grid and modeled control handoff',
                pixels=None, physical_zone_response=None, led_drive=None)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
