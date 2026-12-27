"""J604 26D5036l. Check two off paths and the receiver's activity snapshot.
Inputs stay local. No display actions or hardware calls.
"""
from collections import defaultdict
from datetime import datetime
import json
from pathlib import Path
import sys

from bcal_lifetimes_static import (
    MAIN, SECONDARY, cfg, mandatory, reachable, slot, timings, verify,
)
from j604_blm_repower import (
    ALLOC, DATA, META, N, OBJ, SIZE, STACK, WORK, X, get, make_pair, put, receive,
    run, simulation, state,
)
from j604_usercal_order import load_images


def check_paths(d):
    timings(d)
    slot(d, MAIN, 0xbc0, 0x3073dc, 0x88db)
    slot(d, MAIN, 0x1018, 0x304d70, 0x7a16)
    slot(d, SECONDARY, 0x3c8, 0x300a74, 0xcfbb)
    assert d.startswith(b'IOMFB: power on -> off vmaod', 0x838976)
    assert d.startswith(b'Wait for one frame after alpm disable', 0x8387a6)
    verify(d, {
        0x290624: 'add x3, x3, #0x976', 0x290634: 'bl #0x30938',
        0x290658: 'blraa x8, x16', 0x31ebdc: 'mov x17, #0xbc8',
        0x31ebec: 'blraa x8, x16', 0x31ebf0: 'cbz w0, #0x31ed38',
        0x31ecf8: 'mov x17, #0x1018', 0x304d84: 'ldr x0, [x0, #0x3d98]',
        0x3073cc: 'mov w8, #0x3f6c', 0x3073d4: 'ldrb w0, [x8]',
        0x3073dc: 'mov w8, #0x3f6c', 0x3073e4: 'strb w1, [x8]',
        0x290818: 'mov x17, #0xbc8', 0x290828: 'blraa x8, x16',
        0x29082c: 'tbnz w0, #0, #0x290af8', 0x290a18: 'add x3, x3, #0x7a6',
        0x290a24: 'bl #0x30938', 0x290a54: 'b.ne #0x2916fc',
        0x29172c: 'b.ne #0x290a58', 0x291738: 'b #0x291700',
        0x290b8c: 'mov w1, wzr', 0x290b90: 'bl #0x27f8e8',
        0x27f908: 'mov w20, w1', 0x27f918: 'cbz w1, #0x27facc',
        0x27fad4: 'mov w2, w20', 0x27fae8: 'mov x17, #0x4d0',
        0x27faf8: 'blraa x8, x16', 0x262cbc: 'mov x17, #0x3c8',
        0x262cd4: 'cbz x0, #0x262d24', 0x300a88: 'ldr x0, [x0, #0x3d88]',
        0x2ca648: 'bl #0x30938', 0x2ca64c: 'strb w19, [x20, #0xc1]',
        0x2ca6ec: 'cbz w0, #0x2ca944', 0x2ca70c: 'ldrb w8, [x19, #0xc1]',
        0x2ca75c: 'mov w2, wzr', 0x2ca760: 'bl #0x2cb150',
        0x2cb168: 'add x8, x0, #0x27, lsl #12', 0x2cb16c: 'add x8, x8, #0xf7e',
        0x2cb174: 'tbz w8, #0, #0x2cb180', 0x2cb17c: 'b #0x2cb32c',
        0x2cb180: 'mov w19, w2', 0x2cb18c: 'cbz w2, #0x2cb21c',
        0x2cb328: 'strb w19, [x20, #0xc0]',
        0x2d7c5c: 'ldrb w9, [x0, #0xc0]', 0x2d7c68: 'strb wzr, [x0, #0x1d0]',
        0x2d7c6c: 'tbnz w9, #0, #0x2d7f28',
    })
    g = cfg(d, 0x290610, 0x29173c)
    mandatory(g, 0x290634, 0x290a24, 0x290658, 0x290828, 0x29082c)
    assert not reachable(g, 0x290af8, 0x290a24)
    mandatory(g, 0x290a24, 0x290c4c, 0x290b8c, 0x290b90)
    assert reachable(g, 0x290af8, 0x290b90, omit=0x290a24)
    early = cfg(d, 0x31e888, 0x31ed78)
    mandatory(early, 0x31e888, 0x31ed34, 0x31ebec, 0x31ebf0, 0x31ed14)
    assert not reachable(early, 0x31ed38, 0x31ed34)
    assert reachable(early, 0x31e888, 0x31ed5c, omit=0x31ed34)
    off = cfg(d, 0x2cb150, 0x2cb344)
    mandatory(off, 0x2cb21c, 0x2cb340, 0x2cb328)
    assert not reachable(off, 0x2cb178, 0x2cb328)


def snapshots():
    # Pause a local copy of the receiver at four boundaries. Run just the
    # activity store in a separate register context. No scheduling assumptions.
    a, b = make_pair()
    outcomes = {}
    for pc in (0x2d7c5c, 0x2d7c60, 0x2d7c6c, 0x2d7f28):
        m = simulation()
        receive(m, b[12:], b[255:-1])
        run(m, 0x2cb324, 0x2cb32c, x19=1, x20=OBJ)
        state(m, 1)
        # Local allocation and descriptor parsing as in bcal_isolation.receive.
        m.mem_write(DATA, a[12:])
        put(m, META+0x18, 'QQ', DATA+12, len(a)-24)
        run(m, 0x1b7304, 0x1b75d0, sp=STACK, x0=META, x1=DATA)
        assert m.reg_read(X) == 32768
        run(m, 0x1b75d4, 0x1b7610, x0=ALLOC)
        header = m.reg_read(X+1)
        assert (m.reg_read(X), m.reg_read(X+2)) == (47,288)
        assert get(m, header+0x10c, 'IQI') == (32768, ALLOC, N)
        # The first receive used a different stop address in this translation block.
        m.ctl_flush_tb()
        run(m, 0x2d7c4c, pc, sp=STACK-4096, x0=OBJ, x1=header,
            x2=0, x3=0, x4=ALLOC, x5=32768)
        if pc != 0x2d7c5c:
            assert m.reg_read(X+9) == 1
        saved = m.context_save()
        run(m, 0x2cb324, 0x2cb32c, x19=0, x20=OBJ)
        m.context_restore(saved)
        if pc != 0x2d7f28:
            run(m, pc, 0x2d7f28)
        run(m, 0x2d7f28, 0x2d7f34)
        accepted = pc == 0x2d7c5c
        state(m, 0, valid=accepted)
        assert m.reg_read(X) == (0 if accepted else 0x8000000b)
        assert bytes(m.mem_read(WORK,SIZE)) == (a if accepted else b)[255:-1]
        outcomes[hex(pc)] = 'factory' if accepted else 'old_invalid'
    return outcomes


def traces(rows):
    events = defaultdict(set)
    for r in rows:
        if not r.get('bootUUID') or not r.get('processImagePath','').endswith('/kernel'):
            continue
        msg = r.get('eventMessage','')
        if not msg.startswith('[DCP:'):
            continue
        for marker, tag in [('power on -> off vmaod', 'off'), ('Quiescing callback', 'quiet'),
                            ('Wait for one frame after alpm disable', 'frame')]:
            if marker in msg:
                events[r['bootUUID']].add((datetime.fromisoformat(r['timestamp']), tag))
    result = []
    for group in events.values():
        ordered = sorted(group)
        for i,(t,kind) in enumerate(ordered):
            if kind != 'off':
                continue
            part = []
            for u,k in ordered[i+1:]:
                if k == 'off' or (u-t).total_seconds() >= 1:
                    break
                part.append((u,k))
            if [k for _,k in part] != ['quiet','frame']:
                continue
            a,b = (v for v,_ in part)
            if t < a < b:
                result.append([round((v-u).total_seconds()*1000,3) for u,v in ((t,a),(t,b),(a,b))])
    return result


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    check_paths(load_images()[1])
    print('activity_clear_before_pc', json.dumps(snapshots()))
    if sys.argv[1:]:
        rows = (json.loads(line) for p in sys.argv[1:] for line in Path(p).read_text().splitlines()
                if line.startswith('{'))
        print('off_quiet_off_frame_quiet_frame_ms', traces(rows))
