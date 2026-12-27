"""Recheck the J604 loader and display cycle on the pinned local macOS.

Reads installed images, local display reference and registry. No calibration,
power requests, display connection, log collection, file creation or upload.
Keep local samples and individual program output out of the report.
"""
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
CHECKS = """
j604_calibrator_records j604_calibration_blocks bcal_loader_sources_static
j604_calibrator_finish j604_calibrator_toolbox j604_calibrator_restore
j604_preset_identity j604_preset_restore j604_preset_wake
j604_loader_session j604_loader_signal j604_loader_service
j604_usercal_order j604_macos_power_order j604_bcal_gate
j604_bcal_gate_mode j604_bcal_gate_outcomes j604_bcal_gate_preflight
j604_bcal_gate_tail j604_bcal_gate_waits j604_bcal_off_frame j604_bcal_stream_gates
bcal_postpack j604_blm_repower j604_loader_cycle j604_loader_launch
j604_loader_last j604_loader_power j604_loader_relay j604_loader_save
j604_loader_framework j604_loader_reopen j604_loader_sequence j604_loader_observe
""".split()
TEXT_OUTPUT = {'j604_usercal_order', 'j604_macos_power_order', 'j604_bcal_off_frame'}


def compare(data):
    """Cross-check independent stages. Never infer a successful physical write."""
    records = data['j604_calibrator_records']
    assert len(records) == 2
    assert {r['slice'] for r in records} == {r['slice'] for r in data['j604_calibrator_finish']}
    for r in records:
        n = r['record_bytes']
        assert n['ADCL']+n['UPCl']+72*n[' PRC']+n['AFTG'] == r['buffer_capacity_non_oled']
        assert not r['direct_set_block_reference_in_main']
    assert data['j604_bcal_gate']['same_display_and_gate']
    probes = data['j604_bcal_gate_preflight']
    assert (probes['0']['free'], probes['1']['free']) == ('read_inactive', 'read_active')
    defaults = data['j604_loader_signal']['default_exit']['d103_from_staged_states']
    assert defaults == data['j604_loader_sequence']['states_before_restore'] == [2, 3]
    exit_paths = data['j604_preset_wake']['request3_branches_out_of_four']
    assert {int(k) for k, v in exit_paths.items() if v} == set(defaults)
    save, service = data['j604_loader_save'], data['j604_loader_service']
    cases = data['j604_loader_cycle']['cases']
    assert len(cases['ordinary']['block47']) == service['snapshot_replay_block47'] == 0
    normal = cases['user_v5_fixture']
    assert len(normal['block47']) == service['usercal_replay_block47'] == 1
    assert normal['block47'] == data['j604_loader_launch']['simulated']['present']['block47']
    assert normal['setblock_by_source'][-1] == save['normal_user_calls'] == 75
    assert save['normal_user_block47'] == 0
    frame, relay = data['j604_loader_framework'], data['j604_loader_relay']
    assert frame['bcal_header'] == data['j604_calibration_blocks']['process_bcal']['argument_bytes']
    assert max(frame['calls_between_if_user_B']) == relay['non_bcal_calls_between']
    assert relay['isolated_inputs_matching_user_record_check'] == 0
    gate, repower = data['j604_bcal_gate_outcomes'], data['j604_blm_repower']
    power, last = data['j604_loader_power'], data['j604_loader_last']
    assert (power['changed_samples'] == last['changed_samples'] == gate['changed_offsets']
            == repower['nonzero_offsets_removed'] == relay['original_changed_offsets'])
    assert (power['different_words'] == last['changed_words'] == gate['different_packed_words']
            == repower['changed_zone_words'] == relay['different_words'] == 2*gate['zones'])
    assert power['changed_stats'] == repower['changed_stats_indices']
    assert last['pack_writes'] == repower['pack_writes']
    seq = data['j604_loader_sequence']['scenarios']
    pack = {(r['last_source'], r['off']): r['packed_valid'] for r in relay['cases']}
    for key, source, off in [('typical', 'ordinary_user_types', 'before_factory'),
                             ('still_active', 'ordinary_user_types', 'after_factory'),
                             ('B_after_A', 'isolated_B', 'before_factory'),
                             ('B_after_rejection', 'isolated_B', 'after_factory'),
                             ('both_rejected', 'isolated_B', 'after_sources')]:
        assert seq[key]['packed'][1] == ['reload', pack[source, off]]
    assert seq['typical']['packed'][0] == ['save', 'B']
    assert seq['typical']['loader_runs'][0]['source_results'] == normal['block47']
    assert seq['second_full_session']['packed'][-2:] == [['save', 'B'], ['reload', 'A']]
    assert seq['independent_A_before_pack']['packed'][1] == ['reload', 'A']
    assert seq['independent_A_while_active']['packed'][-1][1] is None
    assert data['j604_loader_observe'] == {
        'totals': {}, 'boots': [], 'verified_payload': None, 'live_backlight_state': None}
    return dict(checks=len(data), status='offline checks passed', live_usercal_observed=None,
                save_block47=save['normal_user_block47'], usercal_reload_block47=normal['block47'],
                ordinary_session_if_factory_accepted=seq['typical']['packed'],
                hypothetical_last_B=seq['B_after_rejection']['packed'],
                different_zone_words=power['different_words'], physical_local_dimming=None)


def run():
    # Run sequentially so each test releases its images and emulated memory.
    assert len(set(CHECKS)) == len(CHECKS) == 34
    data = {}
    for i, name in enumerate(CHECKS, 1):
        args = [sys.executable, '-B', str(HERE/(name+'.py'))]
        if name == 'j604_loader_observe':
            args.append('/dev/null')  # built-in tests and site validation only
        print(f'[{i:02}/{len(CHECKS)}] {name}', file=sys.stderr, flush=True)
        result = subprocess.run(args, cwd=HERE.parent, stdout=subprocess.PIPE, text=True, check=True)
        assert result.stdout.strip(), name
        data[name] = True if name in TEXT_OUTPUT else json.loads(result.stdout)
    return compare(data)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Use python -B j604_loader_suite.py with assertions enabled, no arguments')
    print(json.dumps(run(), indent=2))
