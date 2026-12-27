"""Offline trace of the two BLM configuration paths, with synthetic peripherals."""

import json
import re
import struct
import subprocess

from bcal_direction import dcp_file
from bcal_isolation import (
    BANK,
    GROUPS,
    META,
    OBJ,
    OUTPUT,
    SIZE,
    STACK,
    STREAM,
    WORK,
    N,
    X,
    arm,
    bcal,
    check,
    get,
    local_record,
    machine,
    payload,
    put,
    receive,
    run,
    split_adcl,
    uc,
)
from factory_bcal import registry

CTRL, LIMIT = 0x6B4010, 0x6B42C4
SLOTS = {BANK - OUTPUT + off + 4 * i for off, stride, *_ in GROUPS for i in range(N * stride)}
END = 0x2C81D0 - 4
PC = arm.UC_ARM64_REG_PC


def fixture(*, stream_capacity=0x720000):
    record, flags = local_record(extra_flags=("enableLAC", "enableBLMSloper"))
    raw = payload(record)
    (body,) = split_adcl(raw)[b"BCAL"]
    _, pos = bcal(body)
    check(raw[24 : 24 + len(body)] == body, "expected BCAL first")
    m = machine(
        extra_code=(
            (0x1A3000, 4096),
            (0x2C6000, 8192),
            (0x2CA000, 4096),
            (0x2CF000, 4096),
            (0x3FE000, 4096),
            (0x2B1000, 4096),
            (0x2D0000, 4096),
        )
    )
    m.mem_map(0x8A3000, 4096, uc.UC_PROT_READ)  # synthetic stack guard
    for base, length in ((0x1000, 4096), (0x82000, 4096), (0x6E4000, 0x3C000)):
        m.mem_map(OUTPUT + base, length, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    state = receive(m, raw[12 : 24 + len(body)], body[pos : pos + SIZE])

    install_fixture_calls(m, stream_capacity, META)
    return m, state, flags


def install_fixture_calls(m, stream_capacity, meta):
    # Fixture boundaries in emulated RAM only. Omit external setup and answer
    # dimension, capacity, grid and feature queries with fixed test inputs.
    def answer(cpu, addr, size, data):
        resume, value = data
        if addr == 0x1A3AA8:
            cpu.reg_write(X + 22, cpu.reg_read(X + 8) + cpu.reg_read(X + 1))
            cpu.reg_write(X + 23, cpu.reg_read(X + 2))
            cpu.reg_write(X + 19, cpu.reg_read(X + 22) + 4 * cpu.reg_read(X + 3))
        if addr in (0x2CF54C, 0x2CF63C):
            sp = cpu.reg_read(arm.UC_ARM64_REG_SP)
            put(cpu, sp + 0xC, "I", 2)
            put(cpu, sp + (0x18 if addr == 0x2CF54C else 0x10), "Q", meta + 0x500)
        if value is not None:
            cpu.reg_write(X, value)
        cpu.reg_write(PC, resume)

    for start, resume, value in [
        (0x2C6CC4, 0x2C6CF8, 1),
        (0x2C6CFC, 0x2C6D28, 2),
        (0x2C83AC, 0x2C83BC, None),
        (0x2C859C, 0x2C85C4, 3024),
        (0x2C85C8, 0x2C85F0, 1964),
        (0x1A3AA8, 0x1A3AD0, stream_capacity),
        (0x2C8C9C, 0x2C8CA0, 0),
        (0x2C9A28, 0x2C9A2C, 1),
        (0x2CF1A0, 0x2CF1A4, 1),
        (0x2CF4F8, 0x2CF4FC, 1),
        (0x2CF788, 0x2CF7A4, 150),
        (0x2CF54C, 0x2CF574, 0),
        (0x2CF63C, 0x2CF65C, 0),
        (0x2CF1BC, 0x2CF1E0, 5),
        (0x2D8308, 0x2D830C, 1),
        (0x2D833C, 0x2D8340, 0),
        (0x2D844C, 0x2D8450, 0),
    ]:
        m.hook_add(uc.UC_HOOK_CODE, answer, (resume, value), begin=start, end=start)


def configuration_inputs(m, module, meta, stack, profile, mode, features):
    """Install synthetic feature and mode inputs without replacing received BCAL."""
    profile_data = meta + 0x200
    put(m, module + 0xB8, "Q", meta + 0x600)
    put(m, module + 0xA0, "B", mode)
    put(m, meta + 0x500, "II", 10, 20)
    if profile:
        put(m, module + 0x348, "II", 100, 200)
        put(m, module + 0x348 + 0x3E, "HHHHB", 2, 1, 1, 1, 1)
        put(m, module + 0x420, "QQQQ", profile_data, 2, profile_data, 2)
        put(m, profile_data, "I", profile)
        put(m, profile_data + 60, "I", 1)
        put(m, profile_data + 68 + 60, "I", 1)
        put(m, module + 0x60, "Q", meta + 0x400)
        put(m, meta + 0x410, "B", 1)
    if features is not None:
        sloper, lac, first = features
        obj = meta + 0x1000
        grid = meta + 0x2000
        put(m, module + 0xA8, "Q", obj)
        put(m, obj + 0x358, "B", 2)
        put(m, obj + 0x5E0, "B", 6)
        put(m, obj + 0x5B8 + 0x10, "QQII", grid, N, 0, 12)
        m.mem_write(grid, bytes(2 * N))
        put(m, grid, "HH", first, 2)
        for addr, enabled in [(0x2D0C70, sloper), (0x2D0C48, lac)]:
            put(m, meta + 0x700, "I", 1)
            put(m, meta + 0x840, "B", enabled)
            run(m, addr, END, sp=stack, x0=module, x1=meta + 0x800, x2=meta + 0x700, lr=END)
        check(get(m, module + 0xA0, "B") == ((sloper << 5) | (lac << 4),), "property callbacks")


def configure(
    m, state, *, pending=None, profile=0, valid=True, skip=False, entry=None, mode=0, features=None
):
    m.mem_write(OBJ, state)
    put(m, OBJ + 0x1D0, "B", int(valid))
    configuration_inputs(m, OBJ, META, STACK, profile, mode, features)
    trace = []
    reads = []

    def event(cpu, access, addr, size, value, _):
        if access == uc.UC_MEM_WRITE:
            check(size == 4 and addr % 4 == 0, "unaligned write")
            trace.append((addr - OUTPUT, value & 0xFFFFFFFF))
        else:
            reads.append(addr - OUTPUT)

    hook = m.hook_add(
        uc.UC_HOOK_MEM_WRITE | uc.UC_HOOK_MEM_READ, event, begin=OUTPUT, end=OUTPUT + 0x7A8FFF
    )
    if pending is not None:
        put(m, OBJ + 0x20, "I", pending)
    try:
        run(
            m,
            entry or (0x2C81D0 if pending is None else 0x2CF178),
            END,
            sp=STACK,
            x0=OBJ,
            x1=STREAM,
            x2=int(skip),
            lr=END,
        )
    finally:
        m.hook_del(hook)
    return trace, reads


def banks(m):
    return tuple(bytes(m.mem_read(BANK + off, 4 * N * stride)) for off, stride, *_ in GROUPS)


def scalar(m, key):
    return get(m, OUTPUT + key, "I")[0]


def feature_controls(m, state, before):
    # Verify the same build's name slots and the two boolean registrations.
    d = memoryview(dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4"))[4096:]

    def word(p):
        return struct.unpack_from("<I", d, p)[0]

    for slot, target in [
        (0x8A2AA8, 0x28E634),
        (0x8801C8, 0x304D70),
        (0x87B538, 0x2C7C5C),
        (0x87B568, 0x2C6F6C),
        (0x87B528, 0x2C81D0),
    ]:
        check(word(slot) == target, "unexpected method target")
    for k, site, handler, name in [
        (202, 0x2D0598, 0x2D0C70, b"enableBLMSloper"),
        (203, 0x2D05C0, 0x2D0C48, b"enableLAC"),
    ]:
        ptr = word(0x870E78 + 8 * (k - 301))
        check(
            bytes(d[ptr : ptr + len(name) + 1]) == name + b"\0"
            and (word(site) >> 5) & 65535 == k
            and (word(site - 24) >> 10) & 4095 == handler & 4095,
            "property association",
        )

    def trial(sloper, lac, first=1, valid=True, profile=123):
        # Reset read/modify/write targets and banks between independent cases.
        m.mem_write(BANK, bytes(0x6C000))
        tr, rd = configure(m, state, profile=profile, valid=valid, features=(sloper, lac, first))
        check(rd == [0x6B5654, 0x6B5548, 0x6B5548, CTRL], "extra reads")
        control = scalar(m, CTRL)
        check(
            control & 60 == (60 if valid else 0) and scalar(m, LIMIT) == (20646 if valid else 13860),
            "feature changed BCAL",
        )
        check((banks(m) == before if valid else not any(a in SLOTS for a, b in tr)), "feature banks")
        lac_words = [b for a, b in tr if 0x6E1840 <= a < 0x6E1840 + 2 * N]
        check(lac_words == [first | (2 << 16)] + [0] * (N // 2 - 1), "other per-zone array")
        return tr

    def difference(a, b):
        check([p for p, v in a] == [p for p, v in b], "different output sequence")
        return [(p, x ^ y) for (p, x), (_, y) in zip(a, b) if x != y]

    for valid in (True, False):
        a = trial(0, 0, valid=valid)
        for sloper, lac in [(0, 1), (1, 0), (1, 1)]:
            mask = (sloper << 20) | (lac << 6)
            check(
                difference(a, trial(sloper, lac, valid=valid)) == [(CTRL, mask)] * 2,
                "unexpected attribute influence",
            )
        check(difference(a, trial(0, 0, 3, valid)) == [(0x6E1840, 2)], "other table influence")
    check(trial(1, 0, profile=0) == trial(0, 0, profile=0), "profile gate")
    ref = trial(1, 1)
    for sample, offset in [(0, 0x6C0B40), (2, 0x6B8800)]:
        # Toggle a single low bit in a private input copy. LAC inputs fixed.
        copy = bytearray(state)
        copy[WORK - OBJ + sample * 2] ^= 1
        m.mem_write(BANK, bytes(0x6C000))
        altered, _ = configure(m, bytes(copy), profile=123, features=(1, 1, 1))
        check(difference(ref, altered) == [(offset, 1)], "BCAL / other table cross-effect")
    check(ref == trial(1, 1), "repeatability")
    # The alternate BLM method updates bit 6 in an existing control word.
    # Keep its synthetic per-zone inputs fixed, vary bit 6 and all 16 markers.
    for field in range(16):
        seed = (scalar(m, CTRL) & ~0x7C) | (field << 2)
        put(m, OUTPUT + CTRL, "I", seed)
        for lac in (1, 0):
            tr, rd = configure(m, state, entry=0x2C6F6C, features=(1, lac, 1))
            check(
                rd[0] == CTRL
                and tr[-1] == (CTRL, seed | (lac << 6))
                and scalar(m, CTRL) == seed | (lac << 6)
                and not any(a in SLOTS or a == LIMIT for a, b in tr)
                and scalar(m, LIMIT) == 20646
                and banks(m) == before,
                "alternate control method",
            )

    return {
        "configurations": 14,
        "alternate_method_on_off_pairs": 16,
        "control_bits_zero_based": {"enableLAC": 6, "enableBLMSloper": 20},
        "same_field_with_bcal_valid_or_invalid": True,
        "lac_fixture_packed_words": N // 2,
        "one_lac_input_changed_words": 1,
        "two_bcal_single_bit_trials_changed_only_expected_zone_word": True,
        "changed_bcal_words": 0,
    }


def visible(flags, original):
    # Match samples in register order with or without reserved positions.
    patterns = {}
    for name, array, (_, stride, a, b, _) in zip(("dual", "current"), original, GROUPS):
        for width, label in [(4 * stride, "full_stride"), (2 * (b - a), "compact")]:
            dense = b"".join(array[i : i + width] for i in range(0, len(array), 4 * stride))
            for at in (0, N // 2, N - 8):
                block = dense[at * width : (at + 8) * width]
                check(len(block) == width * 8 and any(block), "empty probe")
                patterns[(name, label, at)] = block
    check(len(set(patterns.values())) == 12, "ambiguous probes")

    def match(buf):
        return {key for key, block in patterns.items() if block in buf}

    for key, block in patterns.items():
        check(key in match(b"abc" + block), "unaligned fixture")
        check(key not in match(bytes([block[0] ^ 1]) + block[1:]), "corrupt fixture")

    def scan(plane):
        count = hits = keys = 0
        names = {"enableLAC": 0, "enableBLMSloper": 0}

        def walk(v):
            nonlocal count, hits, keys
            if isinstance(v, bytes) and len(v) >= 32:
                count += 1
                hits += int(bool(match(v)))
            elif isinstance(v, list):
                for item in v:
                    walk(item)
            elif isinstance(v, dict):
                for k, item in v.items():
                    if k in names:
                        names[k] += 1
                    keys += int(bool(re.search("pza|bcal|per.?zone.?adjust", k, re.IGNORECASE)))
                    walk(item)

        walk(registry("-p", plane))
        return {
            "data_ge32": count,
            "properties_matching_any_probe": hits,
            "candidate_key_names": keys,
            "other_feature_keys": names,
        }

    return {
        "properties": flags,
        "probes": len(patterns),
        "fixture_checks": 2 * len(patterns),
        "planes": {p: scan(p) for p in ("IOService", "IODeviceTree")},
        "hardware_zone_application": None,
        "hardware_bypass": None,
    }


def main():
    build = subprocess.check_output(["sw_vers", "-buildVersion"]).decode().strip()
    # Both staged DCP images have the digest checked by bcal_isolation.machine.
    check(
        build in ("26D5036g", "26D5036l")
        and subprocess.check_output(["sysctl", "-n", "hw.model"]).strip() == b"Mac16,1",
        "build or model",
    )
    m, state, flags = fixture()
    # Observe the instruction boundary after each direct store, before the
    # optional stream observer. Sentinels make even padding writes observable.
    m.mem_write(BANK, b"\xa5" * 0x30000)
    seen = set()

    def after_store(cpu, addr, size, reg):
        offset = cpu.reg_read(X + 1)
        value = cpu.reg_read(X + reg) & 0xFFFFFFFF
        check(
            cpu.reg_read(X) == 0
            and offset in SLOTS
            and offset not in seen
            and value != 0xA5A5A5A5
            and scalar(cpu, offset) == value,
            "store before callback",
        )
        seen.add(offset)

    hooks = [
        m.hook_add(uc.UC_HOOK_CODE, after_store, reg, begin=pc, end=pc)
        for pc, reg in [(0x2C9770, 21), (0x2C97F0, 21), (0x2C98B8, 22), (0x2C9960, 22)]
    ]
    original, reads = configure(m, state)
    for h in hooks:
        m.hook_del(h)
    check(seen == SLOTS, "observer coverage")
    before = banks(m)
    check(reads == [CTRL] and scalar(m, LIMIT) == 20646, "unexpected baseline")
    ctrl = scalar(m, CTRL)
    check(ctrl & 60 == 60, "control flags")
    basic, _ = configure(m, state, pending=0)
    check(original[: len(basic)] == basic, "basic prefix")
    pack = original[len(basic) :]
    zone = [a for a, b in pack if a in SLOTS]
    check(set(zone) == SLOTS and len(zone) == len(SLOTS) == 26208, "incomplete output")
    check(all(a in SLOTS for a, v in pack[-len(zone) :]), "interleaved or later writes")
    check([v for a, v in original if a == CTRL] == [ctrl, ctrl], "control sequence")
    # The profile has its own 24-bit tokens. Change one, then remove BCAL.
    first, reads = configure(m, state, profile=123)
    alt, _ = configure(m, state, profile=124)
    tail = first[len(original) :]
    check(first[: len(original)] == original and reads == [CTRL], "profile changed prefix")
    check(
        len(first) == len(alt)
        and [(a, b) for a, b in zip(first, alt) if a != b] == [((0x6E8000, 123), (0x6E8000, 124))],
        "profile token",
    )
    check([v for a, v in tail if a in (0x6B553C, 0x6B5540)] == [1, 1], "profile markers")
    default, _ = configure(m, state, profile=123, valid=False)
    check(
        default[-len(tail) :] == tail
        and not any(a in SLOTS for a, v in default)
        and scalar(m, LIMIT) == 13860
        and scalar(m, CTRL) & 60 == 0
        and banks(m) == before,
        "fallback vs retained banks",
    )
    check(configure(m, state, profile=123)[0] == first, "restore full path")
    # Test whether each pending action changes any of the packed outputs.
    prefix = configure(m, state, pending=1, profile=123)[0][: -len(basic)]
    clear = configure(m, state, pending=256, profile=123)[0][len(basic) :]
    grid = configure(m, state, pending=128, profile=123)[0][len(basic) :]
    axes = configure(m, state, pending=192, profile=123)[0][len(basic) :]
    check(clear == [(0x6E9000 + 4 * i, 0) for i in range(11200)], "clear region")
    check(axes[8:] == grid and len(grid) == 326 and len(prefix) == 10, "grid or setup")
    check(
        not {a for a, b in pack + basic} & {a for a, b in prefix + clear + axes + tail},
        "independent action overlap",
    )
    tested = 0
    for bit0 in (0, 1):
        for bit1 in (0, 2):
            for bit3 in (0, 8):
                for bits67 in (0, 64, 128, 192):
                    for bit8 in (0, 256):
                        mask = bit0 | bit1 | bit3 | bits67 | bit8
                        tr, rd = configure(m, state, pending=mask, profile=123)
                        expected = (
                            (prefix if bit0 else [])
                            + basic
                            + (clear if bit8 else [])
                            + (pack if bit1 else [])
                            + {0: [], 64: [], 128: grid, 192: axes}[bits67]
                            + (tail if bit3 else [])
                        )
                        check(
                            tr == expected
                            and rd == [CTRL]
                            and banks(m) == before
                            and get(m, OBJ + 0x20, "I")[0] == mask & 64,
                            "pending order or retention",
                        )
                        tested += 1
    check(
        configure(m, state, pending=2, skip=True) == ([], []) and get(m, OBJ + 0x20, "I") == (2,),
        "deferred gate",
    )
    # Sensitivity test only. Inject markers into anonymous RAM after original
    # output and run adjacent paths. This cannot measure hardware bit meanings.
    for field in range(16):
        marker = (ctrl & ~60) | (field << 2)
        put(m, OUTPUT + CTRL, "I", marker)
        for entry, mask, mode, arg in [
            (0x2C99E0, 0, 0, 1),
            (0x2C99E0, 0, 0, 0),
            (0x2D82E4, 0xF0, 9, 0),
            (0x2C6F6C, 0, 0, 0),
        ]:
            tr, rd = configure(m, state, pending=mask, profile=123, entry=entry, mode=mode, skip=arg)
            check(
                tr
                and not any(a in SLOTS for a, b in tr)
                and scalar(m, CTRL) == marker
                and scalar(m, LIMIT) == 20646,
                "marker lost",
            )
        check(
            configure(m, state, pending=0)[0] == basic
            and scalar(m, CTRL) == ctrl
            and banks(m) == before,
            "refresh did not regenerate control",
        )
    # In-memory counterfactual after packing. No second input to the device.
    check(configure(m, state, profile=123)[0] == first, "pre-neutral baseline")
    for off, stride, *_ in GROUPS:
        m.mem_write(BANK + off, bytes(4 * N * stride))
    neutral = banks(m)
    check(not any(any(buf) for buf in neutral), "nonzero")
    changed = sum(v != 0 for a, v in pack if a in SLOTS)
    check(changed == 6048, "unexpected changed words")
    for mask in (0, 1, 8, 128, 192, 256, 0x1C9):
        configure(m, state, pending=mask, profile=123)
        check(
            banks(m) == neutral
            and scalar(m, CTRL) == ctrl
            and scalar(m, LIMIT) == 20646
            and bytes(m.mem_read(WORK, SIZE)) == state[WORK - OBJ : WORK - OBJ + SIZE],
            "held data",
        )
    check(
        configure(m, state, pending=2, profile=123)[0] == original and banks(m) == before,
        "pending restore",
    )
    for off, stride, *_ in GROUPS:
        m.mem_write(BANK + off, bytes(4 * N * stride))
    check(banks(m) == neutral, "second neutral baseline")
    check(configure(m, state, profile=123)[0] == first and banks(m) == before, "full restore")
    features = feature_controls(m, state, before)
    print(
        json.dumps(
            {
                "model": "Mac16,1",
                "build": build,
                "emulator": uc.__version__,
                "simulated": {
                    "features": features,
                    "basic_writes": len(basic),
                    "basic_control_writes": 2,
                    "pack_writes": len(pack),
                    "final_consecutive_zone_writes": len(zone),
                    "words_visible_before_optional_callback": len(seen),
                    "postpack_writes_without_profile": len(original) - len(basic) - len(pack),
                    "separate_profile_writes": len(tail),
                    "profile_changed_words_one_token": 1,
                    "profile_tail_identical_with_invalid_bcal": True,
                    "deferred_masks_checked": tested,
                    "other_clear_words": len(clear),
                    "grid_writes": len(grid),
                    "axis_and_grid_writes": len(axes),
                    "control_patterns_preserved_by_adjacent_paths": 16,
                    "control_patterns_after_basic_refresh": 1,
                    "retained_original_on_skip": True,
                    "retained_zero_on_skip_masks": 7,
                    "postpack_zero_changed_words": changed,
                    "pending_reload_restores_banks": True,
                    "full_reload_restores_banks": True,
                },
                "live": visible(flags, before),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
