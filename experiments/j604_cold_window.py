"""Where WindowServer gets the off/on strings during J604 boot on 26D5036l.

Emulate log arguments on two independent display objects. No hardware object
or live call. New allocation, locks, notifications and the time at which
the process marks a transition complete are supplied by the test.
"""
from collections import defaultdict
import json
import struct
import sys
import uuid

from j604_calibrator_toolbox import CA, OB, SP, Fragment, Images, info
from j604_cold_edges import SET
from j604_cold_observe import ON, REQUEST, collect, images, ms_per_tick, read_log, session

OFF, ONP, TABLE = 0x18E416BD2, 0x18E416BD6, 0x1E088EF18
BEGIN = 'Server::set_display_state display_id=1 seed=0 current_state=off target_state=off new_target_state=on'
QUEUED = 'Server::set_display_state display_id=1 seed=0 current_state=off target_state=on result=queued'
ROW = {(0x364A94, BEGIN): 'start', (0x3F00B8, SET): 'set', (0x3EFA68, REQUEST): 'request',
       (0x364D74, QUEUED): 'queued', (0x3BC414, ON): 'on'}


def mappings(v):
    v.label(CA, 0x18E176F2C, 'DisplayC2')
    v.label(CA, 0x18E0E62F8, 'new_shmem')
    v.label(CA, 0x18E32E8F0, 'Server17set_display_state')
    v.label(CA, 0x18E3B996C, 'set_display_state_locked')
    v.label(CA, 0x18E386078, 'complete_display_state_transition')
    for p in (0x1E2D4B5F8, 0x1E2D5DFD8):
        v.table(p, {0x920: 0x18E3B996C})
    assert v.read(OFF, 7) == b'off\0on\0' and v.ptr(TABLE) == ONP
    # Match the cached library to the on-disk export list before looking up
    # the allocation call. No process or Mach memory is accessed.
    lib = '/usr/lib/system/libsystem_kernel.dylib'
    base = 0x180548000
    assert lib.encode()+b'\0' in v.read(base, 0x4000)
    p, uuids = base+32, []
    for _ in range(struct.unpack('<I', v.read(base+16, 4))[0]):
        kind, size = struct.unpack('<II', v.read(p, 8))
        if kind == 27:
            uuids.append(str(uuid.UUID(bytes=v.read(p+8, 16))))
        p += size
    assert uuids == [info('-uuid', lib).split()[-1].lower()]
    offset, = (int(s.split()[0], 16) for s in info('-exports', lib).splitlines()
               if s.endswith('  _vm_allocate'))
    assert v.stub(0x190105F90) == base+offset
    v.check({
        0x18E177118: 'bl #0x18e0e62f8', 0x18E0E6318: 'mov x19, x0',
        0x18E0E6354: 'add x1, sp, #8', 0x18E0E6364: 'bl #0x190105f90',
        0x18E0E636C: 'ldr x21, [sp, #8]', 0x18E0E642C: 'stp x19, x21, [x0, #0x10]',
        0x18E32EA90: 'bl #0x1900f1b80', 0x18E32ED70: 'bl #0x1900f1b80',
        0x18E32EE48: 'stlrb w23, [x8]', 0x18E32EE78: 'ldr x9, [x16, #0x920]',
        0x18E32EE84: 'blraa x9, x17', 0x18E3B9A64: 'bl #0x1900f1b80',
        0x18E3860A4: 'mov x21, x1', 0x18E386388: 'stlrb w21, [x26]',
        0x18E386410: 'bl #0x1900f1b80',
    })


def display(m, base):
    server, obj, shared, state = (base+i*4096 for i in range(4))
    m.put(server+0x58, obj)
    m.put(obj+0x18, 1, 'I')
    m.run(0x18E177110, 0x18E177118)
    assert (m.x(0), m.x(1)) == (7, 2)
    # Assume a successful fresh zero-filled allocation.
    assert m.u.mem_read(state, 7) == bytes(7)
    m.run(0x18E0E642C, 0x18E0E6430, x0=shared, x19=7, x21=state)
    m.run(0x18E17711C, 0x18E177130, x0=shared, x19=obj)
    assert m.get(obj+0x3A0) == state and not m.get(state, 'H')

    def start():
        m.run(0x18E32E914, 0x18E32E924, x0=server, x1=1, x2=0)
        m.run(0x18E32E938, 0x18E32E958)
        m.run(0x18E32E9A4, 0x18E32EA90)
        assert m.get(SP+4, 'I') == 1 and m.get(SP+10, 'I') == 0
        return tuple(m.get(SP+p) for p in (16, 26, 36))

    assert start() == (OFF, OFF, ONP)
    m.run(0x18E32EAA4, 0x18E32EB2C)
    assert m.x(23) == 1 and m.x(24) == state
    m.run(0x18E32EE44, 0x18E32EE50)
    assert m.x(0) == obj and m.u.mem_read(state, 2) == bytes((0, 1))
    m.run(0x18E3B9998, 0x18E3B99A4)
    m.run(0x18E3B99CC, 0x18E3B9A64, x19=obj)
    assert (m.get(SP+4, 'I'), m.get(SP+10), m.get(SP+20)) == (1, OFF, ONP)
    # Complete in the model. Do not run the implicit power assertion,
    # device transitions or the actual hardware callback.
    m.run(0x18E3860A0, 0x18E3860B4, x0=obj, x1=1)
    m.run(0x18E386248, 0x18E38626C)
    m.run(0x18E386388, 0x18E38638C)
    m.run(0x18E3863AC, 0x18E386410)
    assert m.get(SP+4, 'I') == 1 and m.get(SP+10) == ONP
    assert start() == (ONP, ONP, ONP)
    return state


def model():
    v = Images()
    mappings(v)
    m = Fragment(v, 0x18E177000, 0x18E0E6000, 0x18E32E000, 0x18E3B9000, 0x18E386000,
                 0x18E405000, TABLE)
    m.put(TABLE, v.ptr(TABLE))
    first, second = display(m, OB), display(m, OB+0x5000)
    assert first != second and all(m.get(p, 'H') == 257 for p in (first, second))
    return dict(fresh_displays=2, initial_state='off', after_modeled_completion='on',
                prior_object_unchanged=True, physical_backlight=None)


def pair(group, ids, scale):
    if not session(group, ids[0], scale):
        return None
    seen = defaultdict(list)
    off = 0
    for (t, _, pid, tid, pc), r in group.items():
        if (r.get('processImagePath') or '').split('/')[-1] != 'WindowServer':
            continue
        if (r.get('senderImageUUID') or '').lower() != ids[1]:
            continue
        msg = r['eventMessage'].strip()
        event = ROW.get((pc, msg))
        if event:
            seen[pid].append((t, tid, event))
        if (msg.startswith('IOMFBDisplay::set_display_state display_id=1 ') and
                msg.endswith(' target_state=off') or
                msg.startswith('Server::set_display_state display_id=1 ') and
                msg.endswith(' new_target_state=off') or msg == 'Display 1 set power state 0'):
            off += 1
    if len(seen) != 2:
        return None
    times = []
    for rows in seen.values():
        rows.sort()
        if (len({row[1] for row in rows}) != 1 or
                [row[2] for row in rows] != ['start', 'set', 'request', 'queued', 'on']):
            return None
        if len({row[0] for row in rows}) != 5:
            return None
        times.append([row[0] for row in rows])
    first, second = sorted(times)
    user, = (t for t, name, *_ in group if name == 'source4')
    return dict(request_pairs=2, internal_off_messages=off,
                source4_between_reports=first[-1] < user < second[0],
                queued_to_on_us=[round((t[-1]-t[-2])*scale*1000, 2) for t in (first, second)])


def audit(paths):
    out = model()
    if paths:
        ids, scale = images(), ms_per_tick()
        extra = defaultdict(dict)

        def rows():
            for row in read_log(paths):
                t, boot, pid, tid, pc = (row.get(k) for k in
                        ('machTimestamp', 'bootUUID', 'processID', 'threadID', 'senderProgramCounter'))
                msg = (row.get('eventMessage') or '').strip()
                if (boot and pid and tid and type(t) is int and 0 < t*scale < 90000 and
                        msg.startswith(('Server::set_display_state display_id=1 ',
                                        'IOMFBDisplay::set_display_state display_id=1 ',
                                        'Display 1 set power state '))):
                    extra[boot][t, None, pid, tid, pc] = row
                yield row

        groups = collect(rows(), ids, scale)
        results = []
        for boot, events in groups.items():
            # Already-classified request/on messages must not be counted twice.
            marked = {(t, pid, tid, pc) for t, _, pid, tid, pc in events}
            more = {k: r for k, r in extra[boot].items() if (k[0], *k[2:]) not in marked}
            results.append(pair(events | more, ids, scale))
        out.update(matched=[r for r in results if r], other_or_incomplete=results.count(None))
    return out


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(sys.argv[1:]), indent=2))
