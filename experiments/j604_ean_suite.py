"""J604 macOS 26D5036l. Recheck calibration, EAN and the next power cycle.

Use the local installed images, registry and existing panel reference. No
log collection, display commands, storage service or production calibration.
The two isolated BCAL controls start at the common parser. They are not
simulated successes of the UCAL integrity or storage checks.
"""
import json
from pathlib import Path
import subprocess
import sys

import j604_loader_suite

HERE = Path(__file__).resolve().parent
CHECKS = "status date producer routes reader versions finish gain observe maps blocks".split()


def compare(data, cycle):
    assert set(data) == set(CHECKS) and len(data) == 11
    assert cycle['checks'] == 34 and cycle['physical_local_dimming'] is None
    status, date, writer, route, reader, versions, finish, gain, observe, maps, blocks = (
        data[k] for k in CHECKS)
    assert status['record'] == 'UCAL'
    assert status['live_storage_operations'] == date['storage_calls'] == 0
    assert not (writer['framework']['storage_io'] or finish['real_storage_access']
                or gain['live_storage_access'] or 'observed' in observe)
    assert set(status['simulated_replies']) == {'arm64e', 'arm64e.x1'}
    saved = writer['framework']
    for arch, results in status['simulated_replies'].items():
        assert sum(results.values()) == 9
        assert date['slices'][arch]['response_bytes'] == 8 and date['slices'][arch]['uses_nonzero_date']
        app, ri = writer['slices'][arch], reader['static'][arch]
        assert app['commit_input'] == 'encoder buffer' and app['optional_file'] == 'output'
        assert app['version'] == 5 and app['ordinary_integrity'] == ri['body_check'] == 'MD5'
        assert app['capacity'] == saved['copy_length'] == reader['ordinary_reads'] == 113284
        assert saved['aligned_request'] == reader['ordinary_reads']+reader['rounded_unused'] == 114688
        assert versions['slices'][arch]['item_version'] == 1
        assert finish['slices'][arch]['power_sites'] == 2
    calls = route['framework']
    assert calls['direct_EAN_write_sites'] == 1
    assert calls['j604']['COMMIT'] == 'apply_then_save_on_success' and saved['same_input_at_save']
    assert cycle['save_block47'] == saved['block47'] == gain['successful_restore_block47'] == 0
    assert blocks['user_block47'] == 0 and blocks['identical_in_fixture']
    assert blocks['measured_user_payload'] is None and blocks['physical_dimming'] is None
    assert blocks['compared_per_route'] == saved['ordinary_block_count'] == 75
    assert not gain['successful_restore_power_calls']
    assert observe['mapping']['zero_length'] == observe['mapping']['query_error'] == observe['mapping']['body_error']
    assert reader['offline_cases'] == 96 and finish['offline_cases'] == 24
    assert reader['actual_EAN'] is None and reader['actual_DCP'] is None
    assert not versions['user_v5_with_bcal_tested'] and versions['storage_acceptance'] is None
    cases = {(x['input'], x['complete_selection']): x for x in versions['cases']}
    rows = {(x['input'], x['user'], x['load_all']): x for x in reader['stable_flags']}
    for enabled in (False, True):
        standard, single = cases['standard', enabled], cases['B', enabled]
        assert standard['records'] == blocks['prc_parameter_pairs']+2 == 74
        assert standard['calls47'] == 0 and single['calls47'] == int(enabled)
        assert standard['header'] == reader['static']['arm64e']['v5_header_words']*4
        assert all(rows['standard', u, enabled]['source4_calls'] == saved['ordinary_block_count']
                   for u in (False, True))
        assert rows['standard', True, enabled]['parser_47_sources'] == [2]
        assert rows['isolated_B', True, enabled]['parser_47_sources'] == [2, 4]
        assert rows['standard', False, enabled]['parser_47_sources'] == ([2] if enabled else [])
    assert cycle['usercal_reload_block47'] == [[2, 'success']]
    assert cycle['ordinary_session_if_factory_accepted'][1] == ['reload', 'A']
    assert cycle['hypothetical_last_B'][1] == ['reload', 'B']
    for case, outcome in finish['usercal'].items():
        assert outcome['later_set_blocks'] == 0 and outcome['restore_normal_mode']
        assert outcome['power_requests'] == ([0] if case == 'integrity_error'
                                              else rows['standard', True, False]['power'])
    g = maps['geometry']
    assert versions['changed_pairs'] == cycle['different_zone_words'] == 2*g['cells'] == 4032
    before, after = g['differing_pairs_per_column_before_after']
    assert before[:2] == after[:2] and before[2:] == [g['near_pairs']]*4 and after[2:] == [0]*4
    assert g['optical_test'] is None and finish['physical_power_state'] is None
    return dict(checks=len(data)+cycle['checks'], status='offline checks passed',
                ordinary_user_records=cases['standard', True]['records'],
                ordinary_user_setblock=saved['ordinary_block_count'],
                ordinary_user_block47=saved['block47'], reload_if_factory_accepted='A',
                at_common_parser_only_if_last_B_accepted_and_repacked='B',
                changed_offsets=versions['changed_offsets'], changed_zone_words=versions['changed_pairs'],
                live_usercal_exit=None, user_storage_acceptance=None, physical_local_dimming=None)


def run():
    data = {}
    for i, name in enumerate(CHECKS, 1):
        path = HERE/f'j604_ean_{name}.py'
        print(f'[{i:02}/{len(CHECKS)}] {path.stem}', file=sys.stderr, flush=True)
        result = subprocess.run([sys.executable, '-B', str(path)], cwd=HERE.parent, check=True,
                                stdout=subprocess.PIPE, text=True)
        data[name] = json.loads(result.stdout)
    return compare(data, j604_loader_suite.run())


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Use python -B j604_ean_suite.py with assertions enabled, no arguments')
    print(json.dumps(run(), indent=2))
