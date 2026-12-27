"""J604 26D5036l, native macOS. No power requests or calibration writes.
Verify the host call order on disk, then compare ordinary display events.
Optional NDJSON inputs stay local. Print relative durations only.
"""
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys

import unicorn as uc
import unicorn.arm64_const as arm

from bcal_hibernate_static import BASE, MD, boot_image, inspect, pointer, stub, verify
from bcal_loader_sources_static import slices, table
from bcal_boot_order_static import DIGEST, dcp_file
from pza_timing_override import verify as dcp_verify
from j604_usercal_replay import replay as parse
from j604_blm_repower import (
    simulation, make_pair, run, state, receive, get, put, OBJ, META, WORK, SIZE,
)


def stream_controls(d):
    """Only the link's stream selection arithmetic, no gate or message calls."""
    m = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
    start, busy, done = 0xae8034c, 0xae803d0, 0xae8045c
    m.mem_map(0xae80000, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
    m.mem_write(start, d[start-BASE:done-BASE])
    # Stop on the full-pool path before looking up a real wait function.
    m.hook_add(uc.UC_HOOK_CODE, lambda em, *_: em.emu_stop(), begin=busy, end=busy)
    base, args, fresh, out = 0x100000, 0x101000, 0x101100, 0x101108
    m.mem_map(base, 8192, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    results = []
    for thread in (11, 11, 22, 33, 44, 55, 22):
        put(m, args, 'QQQQ', base, thread, fresh, out)
        put(m, out, 'Q', 0)
        m.reg_write(arm.UC_ARM64_REG_X0, args)
        m.emu_start(start, done, count=256)
        pc = m.reg_read(arm.UC_ARM64_REG_PC)
        assert pc in (done, busy)
        ptr, = get(m, out, 'Q')
        flag, = get(m, fresh, 'B')
        if pc == busy:
            assert ptr == flag == 0
            results.append('full')
        else:
            slot, remainder = divmod(ptr - base - 0x78, 0x68)
            assert not remainder and get(m, ptr+0x38, 'Q') == (thread,)
            results.append([slot, flag])
    assert results == [[0,1], [0,0], [1,1], [2,1], [3,1], 'full', [1,0]]
    return results


def host_order():
    d = boot_image()
    symbols, regions = inspect(d)
    for pc, name in {
        0xae96dc4: 'request_power_change', 0x9b309a8: 'Shim16setAPIPowerState',
        0xae6a128: 'set_api_power_state_gated', 0xae6a37c: 'AP16setAPIPowerState',
        0xaea0bec: '21startThreadWithActionE', 0xaea0c54: '25startThreadWithActionSyncE',
        0xaea09d8: 'Scheduler_2go', 0xae9429c: 'Gate12commandSleep', 0xae943bc: 'Gate13commandWakeup',
        0xae7dd04: 'AP13setPowerState', 0xae6a328: 'waitForAPIPowerStateChanges',
        0x9b34e08: 'Shim9set_block', 0xae66404: 'AP9set_block',
        0xae7bfe0: 'AP13set_block_dcp', 0xae8689c: 'DCPLink3rpc',
        0xae7fccc: 'AppleDCPLinkService3rpc', 0xae7e1f0: 'rpc_caller',
        0xae80288: 'link_wait_for_ready_gated', 0xae8032c: 'link_get_stream_by_thread_id_gated',
        0xae7fe34: 'rpc_caller_gated', 0xae80f30: 'link_release_stream_gated',
    }.items():
        assert name in symbols[pc], (hex(pc), symbols[pc])
    for site, target in [(0x9b3ff1c, 0xae6a37c), (0xae8ebf4, 0xaea0bec),
                         (0xae8ed04, 0xae941f4), (0xae8ecd4, 0xae9429c),
                         (0xae8ece4, 0xae943bc), (0x9b401dc, 0xae66404),
                         (0x9b404bc, 0xae8689c)]:
        stub(d, site, target)
    shim = 0x827c898
    for off, target in [(0xac8, 0x9b309a8), (0xd30, 0xae7bfe0), (0xbf0, 0x9b27044)]:
        pointer(d, shim+off, target)
    verify(d, {
        0xae99148: 'b #0xae96dc4', 0xae97108: 'mov x17, #0xac8',
        0xae9711c: 'mov x2, #0', 0xae97148: 'braa x16, x17',
        # An ordinary path without companion tiles skips the multi-tile poll.
        0x9b30a40: 'cbnz x8, #0x9b30a4c', 0x9b30a48: 'cbz w8, #0x9b30b24',
        0x9b30b24: 'mov w28, #0', 0x9b30b28: 'b #0x9b30b90',
        0x9b30b98: 'b.ne #0x9b30bbc', 0x9b30bc8: 'bl #0x9b3ff1c',
        0x9b30bd4: 'cbz x8, #0x9b30bf0', 0x9b30bf4: 'cbz w8, #0x9b30e2c',
        0x9b30e30: 'cbnz w28, #0x9b30fbc', 0x9b30e34: 'b #0x9b30fc8',
        0x9b30ff4: 'bl #0x9b3fb4c', 0x9b3101c: 'retab',
        # Previous pending work is checked before scheduling this request.
        0xae6a390: 'add x16, x16, #0x128', 0xae6a3a8: 'b #0xae8ed04',
        0xae6a158: 'add x22, x0, #0x190', 0xae6a15c: 'ldr w8, [x22]',
        0xae6a160: 'cbz w8, #0xae6a184', 0xae6a170: 'bl #0xae8ecd4',
        0xae6a174: 'cbz w0, #0xae6a15c', 0xae6a27c: 'mov w8, #1',
        0xae6a280: 'str w8, [x21, #0x190]', 0xae6a2d8: 'adrp x16, #0xae78000',
        0xae6a2dc: 'add x16, x16, #0x234', 0xae6a304: 'bl #0xae8ebf4',
        0xae6a308: 'mov w0, #0', 0xaea0c14: 'b #0xaea09d8',
        0xae7825c: 'adrp x16, #0xae78000', 0xae78260: 'add x16, x16, #0x304',
        0xae78280: 'bl #0xae8ed04', 0xae783b8: 'add x1, x19, #0x190',
        0xae78478: 'bl #0xae7dd04', 0xae78488: 'bl #0xae8ece4',
        0xae7dd7c: 'mov w1, #0x3335', 0xae7dd80: 'movk w1, #0x4135, lsl #16',
        0xae7dd90: 'blraa x8, x16',
        # Normal mapped-block branch for block 47, separate from 62 and 2.
        0x9b34e54: 'cmp w2, #0x3e', 0x9b34e58: 'b.ne #0x9b34e88',
        0x9b34eac: 'bl #0x9b401dc', 0xae664ac: 'cmp w25, #2',
        0xae664b0: 'b.ne #0xae664e4', 0xae66500: 'bl #0xae65ec8',
        0xae66504: 'cbz w0, #0xae66580', 0xae6659c: 'mov x17, #0xd30',
        0xae665dc: 'blraa x11, x16', 0xae7c17c: 'mov w1, #0x3931',
        0xae7c180: 'movk w1, #0x4134, lsl #16', 0xae7c198: 'blraa x9, x17',
        0xae7c19c: 'ldr w0, [sp, #0x1c]', 0x9b2705c: 'b #0x9b404bc',
        0xae7dd68: 'mov x17, #0xbf0', 0xae7c170: 'ldr x9, [x16, #0xbf0]',
        0x9b27058: 'mov w6, #0', 0xae868bc: 'mov x25, x6',
        0xae868d8: 'bl #0xae86628', 0xae868e0: 'cbz w25, #0xae86924',
        0xae8694c: 'bl #0xae7fccc', 0xae7fd10: 'bl #0xae7e1f0',
        0xae7e254: 'add x16, x16, #0x288', 0xae7e334: 'bl #0xae8f1e4',
        0xae7e340: 'stp x19, x0, [sp]', 0xae7e388: 'add x16, x16, #0x32c',
        0xae7e3c4: 'stp x19, x22, [sp]', 0xae7e42c: 'add x16, x16, #0xe34',
        0xae7e4d0: 'add x16, x16, #0xf30', 0xae802a4: 'ldrb w8, [x20, #0x4c]!',
        0xae803f0: 'add x1, x23, #0x4d', 0xae80060: 'bl #0xae806ac',
        0xae800c4: 'mov x1, x19',
    })
    assert b'Done setting power state' in d[0x76a43e0-BASE:0x76a4450-BASE]
    # No direct B/BL to this particular wait routine in the four host sections.
    # This cannot rule out indirect waits or serialization in transport.
    for lo, hi in regions:
        for i,(w,) in enumerate(struct.iter_unpack('<I', d[lo-BASE:hi-BASE])):
            if w & 0x7c000000 == 0x14000000:
                assert lo+4*i+4*(((w&0x3ffffff)^0x2000000)-0x2000000) != 0xae6a328
    return stream_controls(d)


def receiver_controls():
    image = dcp_file('*/boot/*/usr/standalone/firmware/FUD/DCP.img4')
    assert sha256(image).hexdigest() == DIGEST
    dcp_verify(image[4096:], {
        0x2ca64c: 'strb w19, [x20, #0xc1]', 0x2ca708: 'mov w20, #0x28',
        0x2ca70c: 'ldrb w8, [x19, #0xc1]', 0x2ca720: 'b.ne #0x2ca70c',
        0x2ca710: 'tbnz w8, #0, #0x2ca744', 0x2ca75c: 'mov w2, wzr',
        0x2ca760: 'bl #0x2cb150', 0x2cb180: 'mov w19, w2',
        0x2cb18c: 'cbz w2, #0x2cb21c', 0x2cb274: 'b #0x2cb324',
        0x2cb328: 'strb w19, [x20, #0xc0]',
    })
    a,b = make_pair()
    code = dict(slices())['arm64e']
    for pc, expected in {
        0x1bcc: 'tbz w8, #3, #0x1bec', 0x1be4: 'mov w1, #0',
        0x1be8: 'bl #0x35e30', 0x1bec: 'adrp x0, #0x38000',
        0x34c8: 'tbz w8, #3, #0x34f0', 0x34e0: 'mov w1, #1',
        0x34e4: 'bl #0x35e30', 0x34f4: 'strb w9, [x10, #0x74]',
    }.items():
        _, _, op, args = next(MD.disasm_lite(code[pc:pc+4], pc))
        assert op+' '+args == expected, hex(pc)
    source, mask = table(code)[b'J604'][0]
    assert (source, mask) == (2,1)
    for user in (0,1):
        for all_records in (0,1):
            result = parse(code, source, a[12:], a[255:-1], user, all_records)
            assert result == ('before_callback_47_samples_identical' if user or all_records else 'skip')
    # Independent snapshots. These are not measured submission times.
    outcomes = []
    for step in range(4):
        m = simulation()
        receive(m, b[12:], b[255:-1])
        run(m, 0x2cb324, 0x2cb32c, x20=OBJ, x19=1)
        if step:
            put(m, META+0x600, 'II', 0x11, 0xf)
            run(m, 0x2ca600, 0x2ca62c, x1=META+0x5f8, x0=OBJ)
            run(m, 0x2ca64c, 0x2ca694)
            assert get(m, OBJ+0xc1, 'B') == (1,)
            state(m, 1)
        if step >= 2:
            run(m, 0x2cb324, 0x2cb32c, x20=OBJ, x19=0)
        active = step < 2
        state(m, int(active))
        assert bytes(m.mem_read(WORK, SIZE)) == b[255:-1]
        if step == 3:
            outcomes.append('no resubmission, zeroed samples valid')
            continue
        # The existing refusal helper sets the activity byte again; its value
        # has already been asserted above, independently of that helper.
        receive(m, a[12:], a[255:-1], expect_refusal=active)
        state(m, int(active), valid=not active)
        assert bytes(m.mem_read(WORK, SIZE)) == (b if active else a)[255:-1]
        outcomes.append('rejected, old bytes invalid' if active else 'accepted, factory restored')
    return outcomes


def timeline(paths):
    # Keep only internal events. Deduplicate identical inputs but never join boots.
    events = set()
    for path in paths:
        for line in Path(path).read_text().splitlines():
            if not line.startswith('{'):
                continue
            r = json.loads(line)
            if not r.get('bootUUID') or not r.get('processImagePath','').endswith('/kernel'):
                continue
            text = r.get('eventMessage','')
            v = re.match(r'disp0: Done setting power state state lock ([01]) ', text)
            tag = 'done'+v[1] if v else None
            if text.startswith('[DCP:'):
                for token,label in [('Quiescing callback','quiet'), ('load BLM M3 IMem','imem'),
                                    ('handle_stage1_enable blm_en 1 ltm_en 0','enable')]:
                    if token in text:
                        tag = label
            if tag:
                events.add((r['bootUUID'],datetime.fromisoformat(r['timestamp']),tag))
    rows = sorted(events)
    out = []
    for i,(boot,t,k) in enumerate(rows):
        if k != 'done0':
            continue
        segment = []
        for b,u,tag in rows[i+1:]:
            if b != boot or tag == 'done0':
                break
            segment.append(((u-t).total_seconds()*1000,tag))
        on = [x for x,label in segment if label=='done1']
        if not on:
            continue
        quiet = [x for x,label in segment if label=='quiet' and x<on[0]]
        end = on[1] if len(on)>1 else float('inf')
        after = [(x-on[0], label) for x,label in segment
                 if label in ('imem','enable') and on[0]<x<min(end,on[0]+1000)]
        if (len(quiet)==1 and 0<quiet[0]<1000 and
                [label for _,label in after] == ['imem','enable'] and after[0][0]<after[1][0]):
            out.append([round(x,3) for x in [quiet[0],on[0],after[0][0],after[1][0]]])
    return out


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps({'offline_stream_slot_and_new_flag': host_order()}))
    print(json.dumps({'offline': receiver_controls()}))
    if sys.argv[1:]:
        print(json.dumps({'off_to_quiet_off_to_on_on_to_imem_on_to_enable_ms': timeline(sys.argv[1:])}))
