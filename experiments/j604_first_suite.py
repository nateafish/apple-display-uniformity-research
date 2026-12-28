"""J604 26D5036l. Run all first-gain checks without querying the live log.

No arguments: local pinned images, synthetic inputs and matching tests.
With arguments: also verify the original boot and control exports. Supply
all the NDJSONs as positional paths. The separate current-boot diagnostic
can be run by itself with a newer log; it is not a replacement for these
reference captures. No writing to devices or exporting log records.
"""
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

CHECKS = (
    'latch', 'feedback', 'timings', 'reset', 'pipe', 'replay', 'blocks',
    'attach', 'serial', 'reply', 'gain_gate', 'waits', 'mail', 'origin',
    'link', 'lid', 'repeat', 'current_check', 'history', 'current',
)
OPTIONAL = {'timings', 'reset', 'attach', 'waits', 'mail', 'lid', 'current_check'}
ARCHIVE_ONLY = {'history', 'current'}


def invoke(name, paths):
    # Isolate emulator state and release the image mappings after each case.
    script = Path(__file__).with_name(f'j604_first_{name}.py')
    args = [sys.executable, '-E', '-B', str(script)]
    if name in OPTIONAL or name in ARCHIVE_ONLY:
        args.extend(paths)
    result = subprocess.run(args, stdout=subprocess.PIPE, check=True)
    return json.loads(result.stdout)


def audit(paths=()):
    if not __debug__:
        raise SystemExit('Assertions required')
    if any(not Path(p).is_file() for p in paths):
        raise SystemExit('Expected a regular file for each capture')
    reports = {}
    for name in CHECKS:
        if not paths and name in ARCHIVE_ONLY:
            continue
        reports[name] = invoke(name, paths)
        print(f'passed {name}', file=sys.stderr, flush=True)
    blocks, repeat = reports['blocks'], reports['repeat']
    assert blocks['live_calibration'] is None and blocks['submitted_blocks'] == 1816
    assert (blocks['mixed_accepted'], blocks['mixed_rejected'], blocks['ordinary']) == (8, 8, 8)
    results = Counter()
    for case in repeat['original_and_zeroed']:
        assert case['initial_active'] == case['active_at_gain']
        assert case['blocked_during_compare'] and not case['controller_or_blm_accesses']
        results[case['initial_active'], case['status47'], case['copied']] += 2
    assert results == {(1, '0x8000000b', 0): 10, (0, '0x0', 24192): 10}
    assert reports['timings']['observed_blm_latch'] is None
    assert reports['waits']['measured_active'] is None
    assert reports['mail']['measured_at_gain'] is None
    ref = reports['current_check']['reference']
    if paths:
        assert ref['matched_boots'] == len(reports['current']) == len(reports['lid']['reference']) == 3
        assert ref['later_controls'] == len(reports['history']['controls']) == 4
        assert ref['wrong_gain_rejected'] == reports['history']['wrong_matches_rejected'] == 18
        for row in reports['current']:
            assert row['pattern'] == 'matched_attach_without_blm_marker'
            assert all(row[k] is None for k in ('activity_at_gain', 'physical_cold_start',
                                                'bcal_source', 'local_dimming'))
    return dict(checks_passed=len(reports), skipped=sorted(set(CHECKS)-reports.keys()),
                archived_reference=ref, offline_repeat_trials=repeat['trials'],
                active_rejected=results[1, '0x8000000b', 0], inactive_accepted=results[0, '0x0', 24192],
                hardware_activity_at_first_gain=None, optical_local_dimming=None)


if __name__ == '__main__':
    print(json.dumps(audit(sys.argv[1:]), indent=2))
