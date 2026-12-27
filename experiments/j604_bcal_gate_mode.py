"""J604 26D5036l. Resolve two display waits inside set_run_mode_safe.

Only selected instructions, synthetic state and optional local kernel log
records. No hardware access, register polling, power commands or wire data.
"""
from collections import defaultdict
from datetime import datetime
import json
from pathlib import Path
import sys

from bcal_boot_order_static import DCP_PARTS, DISPLAY, MAIN, SECONDARY, calls, cfg, mandatory, slot
from bcal_stream_phases_static import fields, targets, tagged_slots
from j604_bcal_gate import (
    BLOCK, POWER, D, G, L, P, THREAD, T1, T2, Lab, image, verify,
)
from j604_bcal_gate_waits import BLM, PAGES, S, suspend
from j604_bcal_off_frame import check_paths


def check(d):
    fields(d)
    targets(d)
    check_paths(d)
    for table,off,fn,tag in [
        (MAIN,0x40,0x31e888,0x3679),(DISPLAY,0x588,0x29489c,0x7853),
        (DISPLAY,0x9c0,0x28ce20,0xcb42),(MAIN,0x870,0x261a14,0x8ddc),
        (SECONDARY,0xe0,0x301b88,0x7c6b),(MAIN,0xad8,0x26048c,0x269e),
        (SECONDARY,0x748,0x2fe054,0x614e),(MAIN,0x7b0,0x30f5c4,0xdc72),
        (MAIN,0x7b8,0x30f4ac,0x3c99),(0x878578,0x10,0x27cb90,0x150f),
        (0x89db78,0,0x333d38,0xfa1d),(DISPLAY,0x8c8,0x28e634,0xb749),
    ]:
        slot(d,table,off,fn,tag)
    assert calls(d,DCP_PARTS,(),(0x3c99,))[1][0x3c99] == [0x294a58,0x335ffc]
    for p,s in [
        (0x842a86,b'set_run_mode_safe'),(0x842a98,b'%s: no need to defer: %u -> %u'),
        (0x842ab8,b'%s: deferring: %u -> %u'),(0x8429d2,b'%s: initiating deferred run mode change:'),
        (0x837c5f,b'%s: request mode change: Auto'),(0x837cb1,b'%s: disabling M3'),
    ]:
        assert d.startswith(s,p)
    verify(d,{
        0x31e910:'mov w2, #1',0x31e914:'bl #0x30b714',
        0x31ea74:'mov w2, wzr',0x31ea78:'bl #0x30b714',
        0x30b738:'ldr x8, [x0, #0x90]',0x30b744:'ldr x21, [x8, #0x2768]',
        0x30b798:'ldrb w8, [x25, #0xf61]',0x30b7e4:'bl #0x27d724',
        0x30b810:'ldr w24, [x20, #0x3eb0]',0x30b82c:'strb w8, [x25, #0xf61]',
        0x30b870:'bl #0x30938',0x30b9ec:'add x3, x3, #0xab8',
        0x30ba00:'bl #0x30938',0x30ba0c:'b.ne #0x30ba18',
        0x30ba38:'mov x17, #0x588',0x30ba48:'blraa x8, x16',
        0x30ba4c:'ldr w8, [x20, #0x3eb0]',0x30ba54:'b.eq #0x30bab4',
        0x30ba8c:'bl #0x27d724',0x30bab0:'b.ne #0x30ba24',
        0x294908:'blraa x8, x17',0x29490c:'cbz w0, #0x29492c',
        0x294950:'mov x17, #0x7b0',0x294964:'cbz w0, #0x294aa4',
        0x294968:'ldr x1, [x19, #0x4288]',0x29496c:'cbz x1, #0x294a34',
        0x294a4c:'mov x17, #0x7b8',0x294a5c:'blraa x8, x16',
        0x335ff0:'mov x17, #0x7b8',0x336000:'blraa x8, x16',
        0x30f52c:'bl #0x30938',0x30f55c:'cbz w0, #0x30f584',0x30f58c:'bl #0x2cb9c',
        0x30bf5c:'cmp w8, #0x41',0x30c058:'ldr x19, [x22, #0x3ed0]',
        0x30c060:'ldr x23, [x22, #0x3ec0]',0x30c08c:'bl #0x30938',
        0x30c0b8:'tbnz w0, #0, #0x30c0f4',0x30c0bc:'ldr x0, [x19, #0x10]',
        0x30c0c0:'add x8, x23, #0x10',0x30c0d0:'csel x3, xzr, x8, eq',
        0x30c0e4:'mov w1, #1',0x30c0ec:'blraa x9, x16',0x30c11c:'bl #0x30938',
        0x30c71c:'str w26, [x22, #0x3eb0]',0x30cad8:'adrp x16, #0x878000',
        0x30cadc:'add x16, x16, #0x568',0x30cae0:'add x16, x16, #0x10',
        0x30caf4:'mov x23, x0',0x30caf8:'stp x16, xzr, [x0]',
        0x30cb98:'str x22, [x19, #0x3ed0]',0x30cb9c:'stp x23, x8, [x22, #0x10]',
        0x27cbc4:'mov x19, x3',0x27cbcc:'mov w20, w1',
        0x27cc6c:'bl #0x2d580',0x27cd04:'bl #0x2d580',0x27cd28:'bl #0x2d580',
        0x27cdf0:'mov x0, x19',0x27cdf4:'mov w1, w20',0x27ce28:'braa x2, x16',
        0x333b68:'adrp x16, #0x89d000',0x333b6c:'add x16, x16, #0xb18',
        0x333b70:'add x16, x16, #0x60',0x333b84:'str x16, [x0, #0x10]',
        0x333d64:'ldr x8, [x8, #0x2768]',0x333d88:'casa x11, x10, [x19]',
        0x333dc4:'bl #0x333e2c',0x333dd8:'b.ne #0x333dfc',
        0x333df0:'casl x10, x8, [x19]',0x333f0c:'bl #0x2d580',
    })
    mandatory(cfg(d,0x31e888,0x31ed78),0x31e888,0x31ed34,0x31e914,0x31ea78)
    g = cfg(d,0x30b714,0x30bb4c)
    mandatory(g,0x30ba00,0x30ba8c,0x30ba0c,0x30ba48,0x30ba4c,0x30ba54)
    mandatory(cfg(d,0x30f4ac,0x30f5c4),0x30f52c,0x30f58c,0x30f558)
    seq = cfg(d,0x28f218,0x291af4)
    assert {p for p in seq if 0x28f86c in seq[p]} == {0x28f628,0x28f738,0x28f868}
    verify(d,{0x28f734:'ldr x8, [x19, #0x4288]',0x28f738:'cbz x8, #0x28f86c',
              0x28f864:'ldr x8, [x19, #0x4288]',0x28f868:'cbnz x8, #0x28f768'})
    # Timer delays are distinct from the explicit display sleep functions.
    assert set(tagged_slots(d,0x150f).values()) == {0x27cb90}


U = D+0x50000
EXTRA = (*PAGES,0x30b000,0x30c000,0x30f000,0x294000,0x333000,0x380000,0x2d000,
         0x260000,0x261000,0x301000,0x2fe000)


def blocked(m,depth):
    ctx = m.cpu.context_save()
    m.enter(BLOCK,T2,blocked=True)
    assert m.state() == (T1,depth)
    m.cpu.context_restore(ctx)
    m.put(THREAD,T1)


def m3(m):
    # Simulate a successful call into the +0x10 interface. Its +0x150
    # reaches the same P stored at the allocation's +0x160.
    m.go(0x333b88,0x333b8c,x19=P,x0=U)
    m.go(0x333ba8,0x333bac,x19=P,x20=U)
    m.go(0x333d38,0x333dc4,x0=m.get(P+0x3ec0)+0x10,x1=1,sp=S-0x400)
    assert (m.reg(0),m.reg(1),m.reg(2),m.reg(24)) == (D,U,1,L)
    assert m.state() == (T1,2)
    wrapper = m.cpu.context_save()
    # Model a single poll that calls the timer. Stop at scheduling boundaries.
    m.go(0x333f04,0x333f0c,x24=0)
    m.go(0x2d580,0x2d5bc)
    assert m.reg(19) == 1000
    blocked(m,2)
    m.go(0x2d5c0,0x2d5c8)
    m.go(0x2d5cc,0x2cd8c)
    blocked(m,2)
    m.cpu.context_restore(wrapper)
    m.go(0x333dc8,0x333e10,x0=0)
    assert m.state() == (T1,1)
    blocked(m,1)


def wait(m,channel):
    assert (m.reg(0),m.reg(1)) == (G,channel)
    m.go(0x27d794,0x27d7a4,x21=G,x22=channel)
    assert (m.reg(0),m.reg(1)) == (L,channel)
    suspend(m,L,True,1)
    assert m.get(BLM+0x1d0,'B') == 0


def transition(m,kind):
    m.put(D+0x6330,P)
    m.put(P+0x3eb0,4,'I')
    m.put(P+0x3f61,int(kind=='busy'),'B')
    m.go(0x31e908,0x31e914,x19=P,x20=0)
    m.go(0x30b714,0x30b794,sp=S)
    assert m.reg(21) == G and m.reg(19) == 1
    if kind=='busy':
        m.go(0x30b798,0x30b7b0)
        m.go(0x30b7d8,0x30b7e4)
        wait(m,P+0x3f61)
        return
    m.go(0x30b798,0x30b9d4)
    m.go(0x30b9d8,0x30ba00)
    m.go(0x30ba04,0x30ba2c)
    assert m.reg(0) == D and m.get(P+0x3eb8,'I') == 1
    assert m.get(P+0x3f61,'B') == 1
    caller = m.cpu.context_save()
    # Exercise the zero branch of the display check with synthetic flags.
    m.go(0x301b88,0x301b94,x0=P+0x10)
    m.go(0x261a44,0x261a58)
    m.go(0x26048c,0x26049c,x0=P)
    m.go(0x28ce5c,0x28cecc)
    m.go(0x29490c,0x294940,x19=D)
    m.go(0x30f5c4,0x30f5d0)
    assert m.reg(0) == 1
    if kind=='deferred':
        # Counterfactual: pointer has become non-null since the earlier drain.
        m.put(D+0x4288,D+0x3c000)
        m.go(0x294964,0x2949d8)
        m.cpu.context_restore(caller)
        m.go(0x30ba4c,0x30ba58)
        m.go(0x30ba80,0x30ba8c)
        wait(m,P+0x3eb8)
        return
    m.go(0x294964,0x294a3c)
    m.go(0x30f4ac,0x30f52c,sp=S-0x200)
    m.go(0x30f54c,0x30f558)
    assert m.reg(0) == P and m.reg(2) == 1 and m.get(P+0x3eb8,'I') == 0xffffffff
    m.go(0x30bd8c,0x30bf64,x22=P,x26=1)
    assert m.reg(8) == 0x41
    m3(m)
    # Supply a successful mode transition. Never execute a hardware method.
    m.go(0x30c71c,0x30c728,x22=P,x26=1,x21=1)
    m.cpu.context_restore(caller)
    m.go(0x30ba4c,0x30bab4)
    assert m.get(P+0x3eb0,'I') == 1 and m.get(BLM+0x1d0,'B') == 1
    blocked(m,1)


def compare(d):
    for kind in ('busy','deferred','inline'):
        m = Lab(d,EXTRA)
        m.put(BLM+0xc0,1,'B')
        m.put(BLM+0x1d0,1,'B')
        ctx = m.enter(POWER,T1)
        transition(m,kind)
        assert m.get(BLM+0xc0,'B') == 1 and m.state() == (T1,1)
        m.leave(POWER,T1,ctx)
        assert m.state() == (0,0)
    return {'busy':'drops L', 'still_deferred':'drops L',
            'inline_M3_depth':[1,2,1], 'inline_4_to_1':'bypasses both explicit waits'}


MARKS = [
    'IOMFB: power on -> off vmaod 0 aot 0',
    'set_run_mode_safe: deferring: 4 -> 1',
    'ready_for_run_mode_change(AppleRegisterStream *): initiating deferred run mode cha',
    'power_down_M3: request mode change: Auto',
    'power_down_M3: disabling M3',
    'set_run_mode_safe: no need to defer: 1 -> 0',
    'Quiescing callback',
    'Wait for one frame after alpm disable',
]


def traces(rows):
    # Consume one export. A second export can round wall time differently.
    groups = defaultdict(list)
    for row in rows:
        msg = row.get('eventMessage','')
        if not (row.get('bootUUID') and row.get('processImagePath','').endswith('/kernel')
                and msg.startswith('[DCP:')):
            continue
        for i,mark in enumerate(MARKS):
            if mark in msg:
                break
        else:
            if 'power off -> on' in msg:
                i = -1
            elif 'set_run_mode_safe:' in msg:
                i = -2
            else:
                continue
        groups[row['bootUUID']].append((datetime.fromisoformat(row['timestamp']),i))
    n,boots,out = 0,0,[]
    for group in groups.values():
        ordered = sorted(group)
        before = len(out)
        for j,(t,i) in enumerate(ordered):
            if i:
                continue
            n += 1
            seq = ordered[j:j+len(MARKS)]
            if [k for _,k in seq] != list(range(len(MARKS))):
                continue
            deltas = [round((v-t).total_seconds()*1000,3) for v,_ in seq]
            if deltas[-1] < 1000 and all(a<b for a,b in zip(deltas,deltas[1:])):
                out.append(deltas)
        boots += len(out)>before
    return {'boots_in_export':len(groups),'boots_with_sequences':boots,
            'off':n,'complete':len(out),'ms_from_off':sorted(out,key=lambda r:r[6])}


def trace_controls():
    def fake(i,boot='A'):
        return dict(eventMessage='[DCP:test] '+MARKS[i],processImagePath='/kernel',
                    bootUUID=boot,timestamp=f'2000-01-01 00:00:00.{i:03d}+0000')
    rows = [fake(i) for i in range(len(MARKS))]
    assert traces(rows)['complete'] == 1
    for invalid in (rows[:-1],rows[:-1]+[fake(7,'B')],rows[:4]+rows[3:],
                    rows[:5]+[dict(rows[5],timestamp=rows[4]['timestamp'])]+rows[6:],
                    rows[:-1]+[dict(rows[7],timestamp='2000-01-01 00:00:01.000+0000')],
                    rows[:4]+[dict(rows[4],eventMessage='[DCP:test] IOMFB: power off -> on')]+rows[4:]):
        assert traces(invalid)['complete'] == 0


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    d = image()
    check(d)
    trace_controls()
    print(json.dumps(compare(d)))
    if len(sys.argv) == 2:
        with Path(sys.argv[1]).open() as f:
            print(json.dumps(traces(json.loads(line) for line in f if line.startswith('{'))))
