"""Offline regression for the J604 v5 UCAL study, pinned macOS 26D5036l.

The scripts use local installed images, registry metadata and the panel
reference. No raw calibration output, log collection, calibration service,
storage service or screen commands. Run with no arguments and assertions on.
"""
import json
from pathlib import Path
import subprocess
import sys

import j604_ean_suite

HERE = Path(__file__).resolve().parent
CHECKS = 'v5 read order panel prc again restore cycle aftg neutral grid default'.split()


def compare(data, old):
    assert set(data) == set(CHECKS) and old['checks'] == 45
    encoding, reader, order, panel, prc, again, restore, cycle, aftg, neutral, grid, default = (
        data[k] for k in CHECKS)
    assert encoding['cases'] == 5 and encoding['in_memory'] and not encoding['exported_records']
    assert not encoding['cal_app_allocates_mixed'] and encoding['live_storage_acceptance'] is None
    assert encoding['standard_bytes'] == neutral['stock_writer_bytes'] == 113284
    assert encoding['mixed_bytes'] == neutral['mixed_bytes'] == 137720
    assert neutral['stock_children'] == old['ordinary_user_records'] == 74
    assert encoding['mixed_bytes']-encoding['standard_bytes'] == encoding['single_bytes']-36 == 24436
    assert encoding['changed_offsets'] == old['changed_offsets'] == 8038
    assert reader['loader_cases'] == 240 and reader['integrity_rejections'] == encoding['cases']
    assert not reader['device_io'] and reader['live_result'] is None
    calls = reader['simulated_usercal']
    assert calls['ordinary']['user_block47'] == old['ordinary_user_block47'] == 0
    assert calls['ordinary']['user_calls'] == old['ordinary_user_setblock'] == 75
    assert order['final_bcal'] == 'B' and order['final_47_in_mixed_cases'] == 0
    assert order['mixed_positions'] == sum(order['ordinal_of_user_47'].values()) == 75
    assert order['other_user_calls_unchanged'] == calls['ordinary']['user_calls']
    assert order['min_later_calls'] == prc['calls_per_round'] == 73
    assert prc['tables_per_round'] == neutral['reencoded_prc'] == 72
    assert not prc['prc_accesses_blm'] and not prc['prc_accesses_output']
    assert panel['off_order'] == neutral['off_order'] == prc['off_order'] == cycle['off_order']
    assert panel['writes'] == neutral['config_writes'] == 48012 and panel['next_frame'] == 336
    assert panel['consumed_per_accepted_block'] == grid['grid_cells']*12 == 24192
    assert (old['changed_zone_words'] == encoding['changed_zone_words'] == panel['changed_words']
            == neutral['changed_words'] == grid['bcal_changed_words'] == 2*grid['grid_cells'] == 4032)
    for k in 'AB':
        combined = calls['ordinary_plus_'+k]
        single = calls['only_'+k]
        assert combined['user_calls'] == neutral['mixed_user_calls'] == 76
        assert combined['later_blocks'] == 73 and combined['last_call'] == 3
        assert combined['user_block47'] == single['user_block47'] == single['user_calls'] == 1
        assert single['last_call'] == 47 and single['later_blocks'] == 0
        for name, length in [('only_'+k, 'single_bytes'), ('ordinary_plus_'+k, 'mixed_bytes')]:
            used, left = reader['aligned_consumed_unused'][name]
            assert used == encoding[length] and left == -used % 4096
        row = panel['packed_valid']['mixed_'+k]
        assert row == panel['packed_valid']['only_'+k] == prc['packed_valid'][k] == [k, k, None]
        assert neutral['packed'][k] == row*len(neutral['modes'])
        assert [x[1] for x in cycle['series']['mixed_'+k]] == row
    assert neutral['packed']['ordinary'] == panel['packed_valid']['ordinary']*2
    assert cycle['series']['ordinary'][0][1] == old['reload_if_factory_accepted'] == 'A'
    assert again['same_blm_no_sender'] == 'BBBB' and again['deferred']['first_packed'] == 'A'
    assert again['before_pack']['property_event'] == 'A' and again['after_pack_active']['valid'] is False
    assert not restore['after_B']['zero']['valid'] and restore['after_B']['nonzero']['valid']
    assert restore['per_item_rejections'] == restore['success_despite_reject'] == 8
    assert cycle['gain_query_relative_to_reload']['before_factory_zero_after'] == ['B', 'B', None]
    assert aftg['normal_sessions'] == 10 and aftg['gain_queries'] == 30
    assert aftg['valid_packed'] == ['B']*3 and aftg['repeated_47_in_queries'] == 0
    assert grid['m3_trials'] == grid['static_replays']*len(grid['m3_jobs']) == 96
    assert grid['physical_zone_response'] is None and neutral['actual_screen'] is None
    assert cycle['storage_acceptance'] is None and panel['measured_dynamic_dimming'] is None
    assert default['scenarios'] == 12 and default['matching_properties']['ADCLLoadAll'] is False
    assert default['matching_properties']['IOMFBLaunchFDRUserCal'] is None
    assert default['loader_block47'] == default['mixed_gain_query_47'] == 0
    assert default['mixed_user_calls']+1 == neutral['mixed_user_calls']
    assert default['next_valid']['mixed_B'] == {k: [k]*2 for k in 'AB'}
    assert default['real_boot_properties'] is None
    return dict(status='passed', build='26D5036l', checks=old['checks']+len(data),
                previous_checks=old['checks'], new_checks=len(data), layouts=encoding['cases'],
                last_user_BCAL='B', blocks_after_BCAL=order['min_later_calls'],
                positions=order['mixed_positions'], loader_cases=reader['loader_cases'],
                normal_gain_queries=aftg['gain_queries'], user_calls=neutral['mixed_user_calls'],
                grid_cells=grid['grid_cells'], changed_words=neutral['changed_words'],
                m3_trials=grid['m3_trials'], snapshot_loader_47=default['loader_block47'],
                snapshot_user_calls=default['mixed_user_calls'], exported_records=0, actual_storage=None,
                live_transition_order=None, measured_local_dimming=None)


def run():
    data = {}
    for i, name in enumerate(CHECKS, 1):
        path = HERE/f'j604_ucal_{name}.py'
        print(f'[{i:02}/{len(CHECKS)}] {path.stem}', file=sys.stderr, flush=True)
        result = subprocess.run([sys.executable, '-B', str(path)], check=True,
                                cwd=HERE.parent, stdout=subprocess.PIPE, text=True)
        data[name] = json.loads(result.stdout)
    return compare(data, j604_ean_suite.run())


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(run(), indent=2))
