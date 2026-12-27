"""Recheck first gain against BLM-specific markers in existing J604 exports.

No querying logs or devices. Counts apply only to messages retained by macOS.
Use the original 26D5036l images for sender matching. Reject a different or
incomplete reference pattern. The output omits identifiers and raw records.
"""
from collections import defaultdict
import json
import sys

from j604_cold_compare import EVENTS, compare
from j604_cold_observe import collect, images, label, ms_per_tick, read_log, session
from j604_loader_session import RT

MORE = {
    '[DCP:MxHal_v1.cpp:249] IOMFB: load BLM M3 DMem : size 0x9088': 'data',
    '[DCP:MMailboxHandler.cpp:220] pcc firmware: MailBox Printf is enabled in BLM Pipe Line Init': 'init',
    '[DCP:ifiedPipeline.cpp:11984] Already set to timingID: 2 colorID: 1. 3024x1964 link: 1': 'link',
    '[DCP:FramebufferDCP.cpp:4865] clamshell value is 1': 'lid',
    '[DCP:nifiedPipeline.cpp:5280] hard_power_state 1 fTimingsUpdatePowerState 1 '
    'fControllerPowerState 1 fSoftPowerState 0  newCtrlrState 0': 'off_request',
    '[DCP:nifiedPipeline.cpp:7579] IOMFB enable_backlight_gated: enable: 0': 'dark',
    '[DCP:nifiedPipeline.cpp:7579] IOMFB enable_backlight_gated: enable: 1': 'light',
    '[DCP:nifiedPipeline.cpp:5408] IOMFB: power on -> off vmaod 0 aot 0': 'off',
    **EVENTS,
}
STAGES = 'quiesce disable enable load data init blm_en blm_ltm'.split()


def dcp(r):
    if ((r.get('processImagePath') or '').split('/')[-1] == 'kernel' and
            (r.get('senderImageUUID') or '').lower() == RT and r.get('senderProgramCounter') == 0x35234):
        msg = (r.get('eventMessage') or '').strip()
        if msg.startswith('[DCP:'):
            return msg


def history(rows, ids, scale):
    early = collect(rows, ids, scale)
    controls = compare(rows, ids, scale)
    groups = defaultdict(set)
    for r in rows:
        boot, t = r.get('bootUUID'), r.get('machTimestamp')
        if boot not in early or type(t) is not int or t <= 0 or not (msg := dcp(r)):
            continue
        k = MORE.get(msg) or label(r, ids)
        if k:
            groups[boot].add((t, k))
    first, later = [], []
    for boot, group in early.items():
        ref = session(group, ids[0], scale)
        if ref is None:
            continue
        def dt(a, b):
            return round((b-a)*scale, 3)

        index = defaultdict(list)
        for t, k in sorted(groups[boot]):
            index[k].append(t)
        attach, = index['attach']
        keep, = index['keep']
        a, b = index['gain_object'][:2]
        assert attach < keep < index['lid'][0] < a < index['positive'][0] < b
        assert dt(attach, a) == ref['ms_from_attach']['gain_object1']
        assert not [(t, k) for t, k in groups[boot] if t < b and
                    k in STAGES+['off_request', 'other_power', 'dark', 'off', 'light']]
        link = [t for t in index['link'] if keep < t < a]
        assert len(link) <= 1
        item = dict(keep_to_gain_ms=dt(keep, a), link_to_gain_ms=dt(link[0], a) if link else None,
                    lid_to_gain_ms=dt(index['lid'][0], a), gain_to_positive_ms=dt(a, index['positive'][0]),
                    activity_sample_at_first_gain=None)
        first.append(item)
        if not index['quiesce']:
            continue
        assert all(len(index[k]) == 4 for k in STAGES)
        stop = index['quiesce'][0]
        assert b < index['off_request'][0] < index['dark'][0] < index['off'][0] < stop
        assert not [(t, k) for t, k in groups[boot] if t < stop and k in STAGES[1:]]
        item.update(gain_to_quiesce_ms=dt(a, stop), dark_to_quiesce_ms=dt(index['dark'][0], stop))
        for i, control in enumerate(controls['controls']):
            stages = [index[k][i] for k in STAGES]
            assert stages == sorted(set(stages))
            q, disable, enable, load, data, init, stage, ltm = stages
            end = enable+400/scale
            assert ltm < end and (i == 3 or end < index['quiesce'][i+1])
            gains = [t for t in index['gain_object'] if q <= t <= end]
            if control['type'] == 'preset':
                g, = gains
                assert dt(stage, g) == control['blm_en_to_gain_ms'] > 0
                gap = dt(ltm, g)
            else:
                assert not gains
                gap = None
            later.append(dict(type=control['type'], imem_to_dmem_ms=dt(load, data),
                              dmem_to_init_ms=dt(data, init), init_to_blm_ms=dt(init, stage),
                              blm_to_gain_ms=control.get('blm_en_to_gain_ms'), ltm_to_gain_ms=gap))
    assert len(first) == 3 and len(later) == 4
    return dict(first=sorted(first, key=lambda x: -x['keep_to_gain_ms']), controls=later)


def audit(paths):
    ids, scale = images(), ms_per_tick()
    rows = list(read_log(paths))
    result = history(rows, ids, scale)
    distinct = {k: r for r in rows if (k := MORE.get(dcp(r))) in STAGES}
    assert len(distinct) == len(STAGES)
    assert history(list(reversed(rows))+list(distinct.values()), ids, scale) == result
    # Remove every duplicate of a chosen event. Verify the matcher cannot
    # substitute a different sender, device, boot, or out-of-order copy.
    count = 0
    for kind in ('data', 'init', 'blm_en'):
        r = distinct[kind]
        subset = [x for x in rows if x.get('bootUUID') != r['bootUUID'] or
                  x.get('machTimestamp') != r['machTimestamp'] or dcp(x) != dcp(r)]
        for change in [dict(bootUUID='other'), dict(senderProgramCounter=0),
                       dict(senderImageUUID='other'), dict(processImagePath='/WindowServer'),
                       dict(eventMessage=dcp(r).replace('[DCP:', '[DCP0:')), dict(machTimestamp=round(100000/scale))]:
            try:
                history(subset + [dict(r, **change)], ids, scale)
            except AssertionError:
                count += 1
            else:
                raise AssertionError((kind, list(change)))
    return dict(**result, wrong_matches_rejected=count)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) < 2:
        raise SystemExit('Supply the boot and control exports with assertions enabled')
    print(json.dumps(audit(sys.argv[1:]), indent=2))
