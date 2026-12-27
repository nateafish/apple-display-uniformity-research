"""Cross-check J604 capacity and startup against the 57 earlier UCAL tests.

Requires the originating Mac and its 26D5036l system images. No log query.
With optional NDJSON paths, also test a previously exported reference boot
sample. A different or partial boot must be reviewed separately.
"""
import json
from pathlib import Path
import subprocess
import sys

import j604_ucal_suite

HERE = Path(__file__).resolve().parent
CHECKS = ('ucal_capacity', 'cold_forward', 'cold_lengths', 'cold_rtp', 'cold_m3',
          'cold_gain', 'cold_request', 'cold_cycle', 'cold_observe', 'cold_edges', 'cold_window')


def compare(tests, prior, logs=False):
    assert prior['checks'] == 57 and prior['status'] == 'passed' and set(tests) == set(CHECKS)
    cap, forward, lengths, rtp, m3, gain, request, cycle, observe, edge, window = (
        tests[k] for k in CHECKS)
    assert cap['build'] == prior['build'] == '26D5036l'
    assert cap['namespace_bytes'] == 128*1024*1024
    assert cap['synthetic_space_checks'] == 12 and cap['max_entries'] == 150
    assert cap['ordinary'] == forward['stock_buffer'] == 113284
    assert forward['parser_input_sizes'] == [cap['ordinary'], cap['mixed']]
    assert forward['simulated_if_parsed'] == [cap['ordinary_aligned'], cap['mixed_aligned']]
    assert forward['fits_stock_buffer'] == [True, False] and forward['shortfall'] == 24436
    assert forward['verified_app_slices'] == 2 and not forward['live_command']
    assert cap['extra_if_updating_ordinary'] == 6*4096
    assert cap['reference_margin']+cap['mixed_aligned'] == cap['ucal_size_reference'] == 524288
    assert cap['mixed_aligned'] == cap['mixed_pages']*4096 == cap['mixed']+1544 == 139264
    limit, granule, segments = lengths['same_controller_read_write']
    assert limit == granule*segments == 1048576 and granule == 4096
    assert [lengths[k] for k in ('exact_requests', 'wrong_read_lengths', 'unaligned_write_lengths')] == [6, 9, 3]
    assert sorted(r['record'] for r in lengths['cases']) == ['A', 'B', 'ordinary']
    for row in lengths['cases']:
        kind = 'ordinary' if row['record'] == 'ordinary' else 'mixed'
        assert row['parser_bytes'] == cap[kind]
        assert row['transfer_bytes'] == cap[kind+'_aligned'] == row['page_segments']*granule
        assert row['ignored_padding'] == row['transfer_bytes']-row['parser_bytes']
        for size in (row['parser_bytes'], row['transfer_bytes']):
            assert gain['parser_length_decision'][str(size)] == 'continue'
    assert gain['parser_length_decision'][str(cap['ucal_size_reference'])] == 'early_return'
    assert gain['gain_branch_cases'] == 6
    assert {gain['errors'][k] for k in ('size_zero', 'size_error', 'body_error')} == {'0xe00002f0'}
    assert rtp['property'] == 'ADCLLoadAll' and rtp['initial_only_control'] is True
    assert rtp['did_boot_with_no_later_override'] is False and rtp['queued_entries_for_301'] == 1
    assert m3['M3_target'] == 'APT' and m3['resource_variants'] == 3
    assert m3['blm_active_after_APT_call'] == 1 and m3['blm_active_after_separate_shutdown'] == 0
    assert request['loader_cases'] == 3*request['matched_prefix_groups'] == 72
    assert request['gain_trials'] == request['explicit_session_controls'] == 6
    assert request['decisions_before_look_up'] and request['gain_replay_triggers'] == 0
    assert request['active_mixed_rejections'] == request['inactive_mixed_acceptances'] == 2
    assert request['ordinary_loader_user_47'] == cycle['loader_47'] == prior['snapshot_loader_47'] == 0
    assert request['ordinary_loader_power'] == cycle['power_requests_by_ordinary_loader'] == 0
    assert cycle['simulated_orders'] == 26 and cycle['additional_grid_replays'] == 4
    for seed in 'AB':
        for key in 'AB':
            control = cycle['next_valid_configuration'][seed]['mixed_'+key]
            assert control == dict(read_active=None, read_stopped=key, no_early_body=seed, nonzero_gain=seed)
            if key != seed:
                assert cycle['delayed_first_packed_received_then_packed'][seed+key] == [[seed, key, key]]*2
    writes = cycle['stopped_comparison']
    assert writes['changed_words'] == prior['changed_words'] == 2*cycle['grid_positions'] == 4032
    assert cycle['grid_positions'] == prior['grid_cells'] == 2016
    assert writes['controls_equal'] and writes['configuration_writes'] == 48012
    assert writes['next_step_writes_equal'] == 336 and not prior['exported_records']
    assert observe['image_checks'] and edge['same_observations_for_two_activity_states']
    assert window['fresh_displays'] == 2 and window['prior_object_unchanged']
    assert window['initial_state'] == 'off' and window['after_modeled_completion'] == 'on'
    assert window['physical_backlight'] is None
    assert edge['simulated_inputs'] == 4 and not cap['storage_io'] and not lengths['allocations_on_device']
    assert all(x is None for x in (cap['actual_entry_count'], cap['actual_free_space'],
               cap['observed_storage_acceptance'], forward['storage_result'], lengths['actual_free_bytes'],
               rtp['measured_during_boot'], m3['observed_BLM_activity_bit'], request['real_startup_properties'],
               cycle['physical_dimming'], cycle['real_early_backlight_state'], cycle['real_record'],
               edge['actual_activity_at_gain'], prior['measured_local_dimming']))
    runs = controls = 0
    if logs:
        assert observe['other_or_incomplete'] == edge['other_or_incomplete'] == window['other_or_incomplete'] == 0
        runs = len(observe['matched'])
        assert runs == len(edge['matched']) and runs > 0
        for a, b, w in zip(observe['matched'], edge['matched'], window['matched'], strict=True):
            assert w['request_pairs'] == 2 and w['source4_between_reports']
            assert w['internal_off_messages'] == 0 and min(w['queued_to_on_us']) > 0
            assert a['last_error_paired'] and a['apt_order']
            assert a['source4_minus_first_positive_ms'] > 0 and a['second_on_minus_source4_ms'] > 0
            assert b['same_order'] and b['service_inactive_before_second_power_log']
            assert abs(a['source4_minus_first_on_ms']-b['first_on_to_loader_enumeration_ms']
                       -b['enumeration_to_source4_ms']) < 0.001
            assert abs(a['first_gain_to_positive_ms']-b['first_gain_to_first_positive_swap_ms']
                       -b['matched_swap_to_positive_dcp_ms']) < 0.001
        controls = observe['replay_checks']+edge['replay_checks']
        assert controls == 21*runs
    return dict(status='passed', build=cap['build'], checks=len(tests)+prior['checks'],
                earlier=prior['checks'], new=len(tests), matched_boots=runs,
                log_controls=controls, mixed_bytes=cap['mixed'], aligned=cap['mixed_aligned'],
                pages=cap['mixed_pages'], selection_trials=request['loader_cases'],
                boot_orders=cycle['simulated_orders'], ordinary_loader_BCAL=cycle['loader_47'],
                changed_grid_words=writes['changed_words'], actual_storage=None,
                physical_cold_start=None, real_blm_activity=None, measured_local_dimming=None)


def run(paths):
    tests = {}
    logpaths = [str(Path(p).resolve(strict=True)) for p in paths]
    for index, name in enumerate(CHECKS, 1):
        path = HERE/f'j604_{name}.py'
        args = logpaths if name in ('cold_observe', 'cold_edges', 'cold_window') else []
        print(f'[{index:02}/{len(CHECKS)}] {path.stem}', file=sys.stderr, flush=True)
        reply = subprocess.run([sys.executable, '-B', str(path), *args], cwd=HERE.parent,
                               check=True, stdout=subprocess.PIPE, text=True)
        tests[name] = json.loads(reply.stdout)
    return compare(tests, j604_ucal_suite.run(), bool(logpaths))


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(run(sys.argv[1:]), indent=2))
