"""Mac16,1 26D5036l. Offline DCP lifetime, M3 staging, optional archived log.
No driver calls, guest, controller execution or device writes.
"""
from datetime import datetime
import json
from pathlib import Path
import struct
import sys

import bcal_hibernate_static as host
from bcal_boot_order_static import BLM, DISPLAY, MAIN, DCP_PARTS, calls, slot
from bcal_registration_static import code_refs
from j604_blm_repower import (
    OBJ, META, STACK, X, WORK, SIZE, BANK, LENGTH, STATS, get, put, run, state,
    simulation, make_pair, cycle, power_cycle, measure, stats, dcp_file,
)
from pza_timing_override import verify


def release_path(d):
    kc = host.boot_image()
    symbols, regions = host.inspect(kc)
    assert symbols[0xae63e24].endswith('IOMobileFramebufferAP4freeEv')
    assert symbols[0xae7a114].endswith('IOMobileFramebufferAP11free_signalEv')
    host.verify(kc, {
        0xae63f50: 'bl #0xae7a114', 0xae7a13c: 'mov w1, #0x3530',
        0xae7a140: 'movk w1, #0x4134, lsl #16', 0xae7a15c: 'braa x16, x17',
        0xae7a19c: 'mov w1, #0x3531', 0xae7a1a0: 'movk w1, #0x4134, lsl #16',
    })
    # Direct calls in four host display code sections only.
    refs = []
    for lo, hi in regions:
        for p in range(lo, hi, 4):
            w, = struct.unpack_from('<I', kc, p-host.BASE)
            if w & 0x7c000000 == 0x14000000:
                if p+4*(((w & 0x3ffffff)^0x2000000)-0x2000000) == 0xae7a114:
                    refs.append(p)
    assert refs == [0xae63f50]
    m = simulation()
    for name, dest in ((b'A450', 0x1f8f04), (b'A451', 0x1f8dc4)):
        # Only choose the function in the local lookup table.
        run(m, 0x1f1648, 0x1f1ea0, x0=int.from_bytes(name, 'big'))
        assert m.reg_read(X+16) & 0xffffffff == dest
    slot(d, DISPLAY, 0x18, 0x29acfc, 0xb58d)
    slot(d, MAIN, 0x20, 0x334170, 0xd022)
    slot(d, BLM, 8, 0x2d8d64, 0x46ab)
    slot(d, BLM, 0x148, 0x2c77cc, 0x32ac)
    direct, tags = calls(d, DCP_PARTS, [0x2c79c0, 0x2c7944, 0x2c8214], [0xd022])
    assert direct == {0x2c79c0: [0x2c7940, 0x2c83b8], 0x2c7944: [0x2c78e0, 0x2d8e78],
                      0x2c8214: [0x2c81e8, 0x2cf3b8]}
    assert tags[0xd022] == [0x28edec, 0x29ad2c]
    assert not any(code_refs(d, list(direct)).values())
    verify(d, {
        0x1f8f30: 'ldr x16, [x0, #-0x10]!', 0x1f8f40: 'ldr x8, [x16, #0x18]!',
        0x1f8f44: 'movk x16, #0xb58d, lsl #48', 0x1f8f48: 'blraa x8, x16',
        0x28ed78: 'tbz w0, #0, #0x28edd0', 0x28edf4: 'str xzr, [x19, #0x6330]',
        0x29ad10: 'ldr x0, [x0, #0x6330]', 0x29ad28: 'ldr x8, [x16, #0x20]!',
        0x29ad30: 'blraa x8, x16', 0x29ad34: 'str xzr, [x19, #0x6330]',
        0x33417c: 'bl #0x33418c', 0x334530: 'mov w24, #0x29',
        0x33454c: 'ldr x8, [x16, #8]!', 0x334554: 'blraa x8, x16',
        0x334558: 'str xzr, [x23, x22, lsl #3]', 0x2d8d70: 'bl #0x2d8d80',
        0x2d8e78: 'bl #0x2c7944', 0x2c79bc: 'b #0x57c0',
        0x2ca648: 'bl #0x30938', 0x2ca64c: 'strb w19, [x20, #0xc1]',
        0x290634: 'bl #0x30938', 0x290658: 'blraa x8, x16',
        0x2c8294: 'ldrb w8, [x0, #0x1d0]', 0x2c83b8: 'bl #0x2c79c0',
        0x2c7a90: 'bl #0x30938', 0x2b1d60: 'bl #0x1a3ca8',
    })


def stage(m, d, index):
    # Replay the two descriptor lists in private RAM. Resolve image-relative
    # offsets locally. Stop before the stream write and never run M3 code.
    total, table, count = struct.unpack_from('<QQQ', d, 0x879eb8+24*index)
    table &= 0xffffffff
    assert (total, table, count) == [(0x8550, 0x879fb8, 6), (0x9088, 0x87a018, 3)][index]
    stub, dst = META+0x800, META+0x2000
    put(m, stub+8, 'QI', table, count)
    m.mem_write(dst, b'\xa5'*total)
    expected = bytearray()
    for i in range(count):
        src, size = struct.unpack_from('<QI', d, table+16*i)
        src &= 0xffffffff
        expected.extend(d[src:src+size] if src else bytes(size))
    assert len(expected) == total
    # Normalize the local descriptor pointers in a separate scratch copy.
    for i in range(count):
        src, size = struct.unpack_from('<QI', d, table+16*i)
        put(m, stub+0x100+16*i, 'QI', src & 0xffffffff, size)
    put(m, stub+8, 'Q', stub+0x100)
    put(m, stub+0x400+0x10, 'Q', stub)
    run(m, 0x2b1cd4, 0x2b1d34, x8=stub, x21=0, x28=stub, x23=dst, sp=STACK, x19=stub+0x400)
    assert m.reg_read(X+24) == dst+total and bytes(m.mem_read(dst, total)) == expected
    return total


def lts_message(m):
    # Reconstruct the numeric diagnostic arguments, stopping before the logger.
    put(m, OBJ+0x2c3d0, 'Q', 0x12340000)
    put(m, OBJ+0x2c3e8, 'B', 1)
    run(m, 0x2c7a04, 0x2c7a18, x0=1, x19=OBJ)
    run(m, 0x2c7a48, 0x2c7a90, sp=STACK)
    return get(m, STACK+8, 'QQQQQ')


def replay(d):
    for blob in make_pair():
        m = simulation()
        target = cycle(m, blob)
        # Quiesce callback, skipping only the diagnostic output.
        put(m, META+0x600, 'II', 0x11, 0xf)
        before = bytes(m.mem_read(OBJ, 0x2c8c8))
        run(m, 0x2ca600, 0x2ca62c, x1=META+0x5f8, x0=OBJ)
        run(m, 0x2ca64c, 0x2ca694)
        after = bytes(m.mem_read(OBJ, len(before)))
        assert after == before[:0xc1]+b'\1'+before[0xc2:]
        # LTS descriptor and allocation success are synthetic. No address from a log.
        run(m, 0x2c7814, 0x2c7848, x19=OBJ, x0=1)
        assert get(m, OBJ+0x2c3e0, 'II') == (0x2500, 0x100)
        args = lts_message(m)
        assert args == (0x12340000, 0x12340000, 0, 0x2500, 0x100)
        power_cycle(m, target)
        snap = [bytes(m.mem_read(a, n)) for a, n in ((OBJ, 0x2c8c8), (BANK, LENGTH), (STATS, 140))]
        for i in range(2):
            assert measure(m, lambda: stage(m, d, i)) == (0, [])
        assert snap == [bytes(m.mem_read(a, n)) for a, n in ((OBJ, 0x2c8c8), (BANK, LENGTH), (STATS, 140))]
        assert measure(m, lambda: stats(m)) == target[2:]
        assert bytes(m.mem_read(WORK, SIZE)) == blob[255:-1]
        state(m, 0)
        # Skip the external deallocation, execute the destructor's local reset.
        run(m, 0x2c7954, 0x2c7974, x0=OBJ)
        run(m, 0x2c79ac, 0x2c79b4)
        assert get(m, OBJ+0x2c3e8, 'B') == (1,)
        assert m.reg_read(X) == OBJ+0x2c3b0 and m.reg_read(X+1) == 0x1a0
        run(m, 0x57c0, 0x2c79c0, lr=0x2c79c0)
        assert bytes(m.mem_read(OBJ+0x2c3b0, 0x1a0)) == bytes(0x1a0)
        run(m, 0x2c7a04, 0x2c7ba8, x0=1, x19=OBJ)


        # A new allocation at the same address can generate identical logs.
        run(m, 0x2d856c, 0x2d8578, x19=OBJ, sp=STACK)
        state(m, 0, valid=False)
        run(m, 0x2c7814, 0x2c7848, x19=OBJ, x0=1)
        assert lts_message(m) == args
        state(m, 0, valid=False)


def archived(path):
    # A date-bounded retrospective, not a count of all sleeps.
    rows = []
    for line in Path(path).read_text().splitlines():
        if not line.startswith('{'):
            continue
        r = json.loads(line)
        if r.get('bootUUID') and r.get('eventMessage'):
            rows.append((datetime.fromisoformat(r['timestamp']), r['bootUUID'], r['eventMessage']))
    rows.sort()
    anchors = [(t, b) for t,b,msg in rows if str(t)[:16] == '2026-12-27 16:49'
               and 'DarkWake to FullWake from Deep Idle' in msg]
    (anchor, boot), = anchors
    same = [((t-anchor).total_seconds(), msg) for t,b,msg in rows
            if b == boot and -9000 < (t-anchor).total_seconds() < 3]
    dcp = [(t,msg) for t,msg in same if msg.startswith('[DCP:')]
    def find(key, data=dcp):
        return [t for t,msg in data if key in msg]
    off, on = find('power on -> off'), find('power off -> on')
    lts = [msg.split('[set_lts_buffer] ')[1] for t,msg in dcp if '[set_lts_buffer] ' in msg]
    assert len(off) == len(on) == len(lts) == 4 and len(set(lts)) == 1
    assert 'size 0x2500 stride 0x100' in lts[0]
    assert sum(t>off[0] for t in find('Created AP Services')) == 0
    events = []
    for a,b in zip(off,on):
        def single(key):
            values = [t for t in find(key) if a<t<b+0.5]
            assert len(values) == 1
            return values[0]
        group = [a, single('Quiescing callback'), b, single('[set_lts_buffer]'),
                 single('load BLM M3 IMem : size 0x8550'), single('load BLM M3 DMem : size 0x9088'),
                 single('clearing M3 reset'), min(t for t in find('blm_en 1') if b<t<b+0.5)]
        assert group == sorted(group)
        events.append([round((t-b)*1000, 2) for t in group])
    sleep, = find('Entering Sleep state', same)
    mode, = find('PMRD: hibernateMode 0x0', same)
    dark, = find('DarkWake from Deep Idle', same)
    assert off[-1] < sleep < mode < dark < 0
    print(json.dumps(dict(
        local_log_boot_groups=len({b for t,b,msg in rows}),
        groups_with_deep_idle_and_lts=len({b for t,b,msg in rows if 'Deep Idle' in msg} &
                                         {b for t,b,msg in rows if '[set_lts_buffer]' in msg}),
        lts_distinct=len(set(lts)), off_quiesce_on_lts_imem_dmem_reset_enable_ms=events,
        sleep_to_darkwake_ms=round((dark-sleep)*1000, 2),
        sleep_to_fullwake_ms=round(-sleep*1000, 2)), indent=2))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('assertions required')
    image = dcp_file('*/boot/*/usr/standalone/firmware/FUD/DCP.img4')[4096:]
    release_path(image)
    replay(image)
    print('A450 free path, LTS teardown, both M3 staging lists and A/B samples passed')
    if len(sys.argv) > 1:
        archived(sys.argv[1])
