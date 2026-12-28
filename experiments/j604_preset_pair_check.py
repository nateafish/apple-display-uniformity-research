"""Match preset changes within the archived J604 timeline. No device access.

The historical next_gain_ms metric scans the rest of a boot. Restrict each
comparison to one complete observed transition, report missing/ambiguous
evidence as null, and use the first BLM-on marker as a reference only.
"""
import json
from pathlib import Path
from unittest.mock import patch

import j604_preset_wake as wake

ARCHIVE = Path(__file__).resolve().parents[1]/'evidence/j604-preset-wake-26d5036l.json'


def local_pairs(timeline):
    rows = sorted((int(round(t * 100)), k) for t, k in timeline)
    result = []
    for i, (t, key) in enumerate(rows):
        if key != 'preset_call':
            continue
        window = []
        for tick, kind in rows[i+1:]:
            if kind in ('preset_call', 'sleep', 'wake', 'dark', 'full', 'attach'):
                break
            if kind == 'quiesce' and window:
                break
            if kind in ('quiesce', 'off', 'on', 'blm_on', 'gain'):
                window.append((tick, kind))
        phase = [k for _, k in window]
        gain = [s for s, k in window if k == 'gain']
        blm = [s for s, k in window if k == 'blm_on']
        unique_call = sum(s == t and k == key for s, k in rows) == 1
        if (not unique_call or phase[:3] != ['quiesce', 'off', 'on']
                or any(k not in ('gain', 'blm_on') for k in phase[3:])
                or len(gain) != 1 or len(blm) != 2 or not t < window[0][0] < window[1][0]
                < window[2][0] < blm[0] or gain[0] <= window[2][0]
                or any(s == gain[0] and k != 'gain' for s, k in rows)):
            result.append(None)
            continue
        result.append(dict(preset_to_gain_ms=(gain[0]-t)/100,
                           first_blm_to_gain_ms=(gain[0]-blm[0])/100))
    return result


def audit():
    data = json.loads(ARCHIVE.read_text())
    assert data['host'] == 'J604' and data['build'] == '26D5036l'
    timeline = data['timeline_ms']
    first, second = [p for p in timeline if p[1] == 'gain']
    expected = [dict(preset_to_gain_ms=274.29, first_blm_to_gain_ms=53.94),
                dict(preset_to_gain_ms=235.65, first_blm_to_gain_ms=16.48)]
    assert local_pairs(timeline) == local_pairs(reversed(timeline)) == expected
    missing = [p for p in timeline if p != first]
    with patch.object(wake, 'events', return_value=[('one', t/1000, k) for t, k in missing]):
        archived = [p['next_gain_ms'] for p in wake.summary([], None)[0]['preset_calls']]
    assert local_pairs(missing) == [None, expected[1]]
    assert local_pairs(p for p in timeline if p != second) == [expected[0], None]
    assert local_pairs(timeline+[first]) == [None, expected[1]]
    assert local_pairs(p for p in timeline if p[0] != 220.35) == [None, expected[1]]
    assert local_pairs(missing+[[11895.85, 'gain']]) == [None, expected[1]]
    assert local_pairs(p for p in timeline if p[1] != 'gain') == [None, None]
    return dict(observed=expected, synthetic_first_gain_removed=dict(
        whole_boot_nearest_ms=archived, per_transition=local_pairs(missing)),
        active_bit=None, bcal_contents=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
