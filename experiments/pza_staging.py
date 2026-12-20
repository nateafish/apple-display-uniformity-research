"""Compare two BCAL receives separated by the static BLM pass in one emulated object.
Private RAM only. No requests, settings, program patch, or exported panel data.
"""

import json

import numpy as np
from bcal_isolation import (
    META,
    OBJ,
    OUTPUT,
    SIZE,
    STACK,
    STREAM,
    WORK,
    X,
    arm,
    bcal,
    check,
    f32,
    get,
    local_record,
    payload,
    put,
    receive,
    run,
    split_adcl,
    uc,
)
from bcal_postpack import CTRL, END, LIMIT, PC, SLOTS, banks, fixture, scalar
from lac_read import validate
from pza_blts import defaults
from pza_telemetry import SHARED, setup, target_number


def actors(m, d):
    setup(m, d)
    target = target_number(d)
    for page in (0x400000, 0x3FF000):
        m.mem_map(page, 0x1000, uc.UC_PROT_READ)
        m.mem_write(page, d[page : page + 0x1000])
    terms, tables = defaults(m, target)

    def stub(cpu, a, size, data):
        dest, res = data
        if a == 0x2CCBC8:
            sp = cpu.reg_read(arm.UC_ARM64_REG_SP)
            put(cpu, sp + 0x34, "3I", *reversed(terms))
            for o, arr in zip((0x1E0, 0xC8, 0x80), tables):
                put(cpu, sp + o, f"{len(arr)}I", *arr)
        if res is not None:
            cpu.reg_write(X, res)
        cpu.reg_write(PC, dest)

    for a, dest, res in (
        # Timings/clock calls and BLM eligibility in the timing wrapper.
        (0x2CA6E8, 0x2CA6EC, 1),
        (0x2CA798, 0x2CA7C0, 0),
        (0x2CA7D0, 0x2CA7FC, 0),
        (0x2CA808, 0x2CA82C, 3),
        (0x2CA8C0, 0x2CA8F0, 0),
        (0x2CA8F4, 0x2CA920, 0),
        # MCPU services and policy results. No physical power operations.
        (0x2CB190, 0x2CB1E4, 0),
        (0x2CB27C, 0x2CB280, 1),
        (0x2CB2F8, 0x2CB324, 0),
        (0x2CB234, 0x2CB258, 0),
        # Display class queries, option lookups, and target selection.
        (0x2CB8B8, 0x2CB8DC, 0),
        (0x2CB8EC, 0x2CB920, 0),
        (0x2CB938, 0x2CB960, 0),
        (0x2CB97C, 0x2CB980, 0),
        (0x2CB9FC, 0x2CBA30, 1),
        (0x2CBA48, 0x2CBA4C, 0),
        (0x2CBA80, 0x2CBAA4, 0),
        (0x2CC934, 0x2CC95C, target),
        (0x2CCA68, 0x2CCA94, 0),
        (0x2CCAE0, 0x2CCB08, 1),
        (0x2CCB14, 0x2CCB3C, STREAM),
        (0x2CCBC8, 0x2CCC80, None),
        (0x2CD214, 0x2CD23C, target),
        (0x2CD2A8, 0x2CD2D0, 1),
        (0x2CD838, 0x2CD83C, 0),
        (0x2CE328, 0x2CE32C, 0),
        (0x2CDC24, 0x2CDC28, 0),
        (0x2CDCB4, 0x2CDCB8, 0),
        (0x2CDD3C, 0x2CDD40, 0),
    ):
        m.hook_add(uc.UC_HOOK_CODE, stub, (dest, res), begin=a, end=a)
    m.ctl_flush_tb()


def run_stage(m, entry, enable=0):
    run(m, entry, END, x0=OBJ, x1=STREAM, x2=enable, lr=END, sp=STACK)


def result():
    d = validate()[4096:]
    m, base, _ = fixture(stream_capacity=0x900000)
    actors(m, d)
    pkg = payload(local_record()[0])
    (body,) = split_adcl(pkg)[b"BCAL"]
    _, pos = bcal(body)
    check(pkg[24 : 24 + len(body)] == body, "first record")
    block = pkg[12 : 24 + len(body)]
    samples = body[pos : pos + SIZE]
    check(samples == base[WORK - OBJ : WORK - OBJ + SIZE], "BCAL selection")
    start = pos + 12
    m.mem_write(OBJ, base)
    put(m, OBJ + 0xB8, "Q", META + 0x600)
    put(m, OBJ + 0x78, "II", 10000000, 10000000)
    run(m, 0x2D0724, 0x2D085C, x19=OBJ, x21=OBJ + 0x2485C, sp=STACK)
    orig = bytes(m.mem_read(OBJ, len(base)))
    # Remove the baseline record from the initial fixture, including validity.
    blank = bytearray(orig)
    blank[0xC4:0x1D1] = bytes(0x1D1 - 0xC4)
    blank[0x20] &= ~2
    blank[WORK - OBJ : WORK - OBJ + SIZE] = bytes(SIZE)
    events = []

    def log(cpu, a, addr, n, val, data):
        check(n == 4 and not addr % 4, "alignment")
        events.append((addr - OUTPUT, val & 0xFFFFFFFF))

    m.hook_add(uc.UC_HOOK_MEM_WRITE, log, begin=OUTPUT, end=OUTPUT + 0x7B6000)

    def holding():
        return get(m, OBJ + 0xC0, "B")[0], get(m, OBJ + 0x20, "I")[0]

    def record(zero):
        check(not holding()[0], "inactive receiver only")
        data = bytes(SIZE) if zero else samples
        before = bytes(m.mem_read(OBJ, len(orig)))
        events.clear()
        state = receive(m, block[:start] + data + block[start + SIZE :], data)
        check(not events, "unexpected register writes on receive")
        wanted = bytearray(before)
        wanted[0xC4:0x1D1] = orig[0xC4:0x1D1]
        wanted[WORK - OBJ : WORK - OBJ + SIZE] = data
        wanted[0x20] |= 2
        check(
            state == wanted and get(m, META + 0x28, "I")[0] == SHARED,
            "record changed other fields",
        )

    def step(pc, en=0):
        events.clear()
        run_stage(m, pc, en)
        check(
            scalar(m, LIMIT) == 20646 and scalar(m, CTRL) == 0x1103C, "global controls"
        )
        return list(events)

    def packed():
        return int(sum(np.count_nonzero(np.frombuffer(a, "<u4")) for a in banks(m)))

    def stage():
        trace = step(0x2CF178)
        check(
            [p for p, v in trace if p in SLOTS]
            and sorted(p for p, v in trace if p in SLOTS) == sorted(SLOTS),
            "all PZA destinations written once",
        )
        return [p for p, v in trace], [v for p, v in trace if p not in SLOTS]

    mean = []

    def at_mean(cpu, pc, n, data):
        mean.append(f32(cpu, 2) * 16384)

    m.hook_add(uc.UC_HOOK_CODE, at_mean, begin=0x2CCF8C, end=0x2CCF8C)

    def active():
        mean.clear()
        trace = step(0x2CA6A4, 1)
        check(
            holding()[0] == 1 and not any(p in SLOTS for p, v in trace),
            "activation writes",
        )
        stats = get(m, OUTPUT + SHARED + 0x6334, "35I")
        check(
            set(range(SHARED + 0x6334, SHARED + 0x6334 + 140, 4)).issubset(
                p for p, v in trace
            ),
            "statistics",
        )
        check(len(mean) == 1, "missing mean")
        return trace, stats

    # The original reference is already loaded. Each scenario below starts empty.
    first = stage()
    factory = banks(m)
    original_power, stats = active()
    check(packed() == 6048, "initial spatial words")
    cases = {}
    for name, zero, after in [
        ("factory", False, None),
        ("only_zero", True, None),
        ("two_original", False, False),
        ("undo_before_static", True, "early"),
        ("stage_zero_then_restore_source", True, False),
        ("stage_original_then_zero_source", False, True),
        ("restore_then_reprogram", True, "reprogram"),
        ("restore_then_full_config", True, "full"),
        ("restore_then_skipped_static", True, "skip"),
    ]:
        m.mem_write(OBJ, bytes(blank))
        check(
            holding() == (0, 0) and not get(m, OBJ + 0x1D0, "B")[0],
            "start inactive without BCAL",
        )
        record(zero)
        if after == "early":
            record(False)
        check(stage() == first, "static writes or ordering changed")
        if after is not None and after != "early":
            record(after is True)
        if after in ("reprogram", "skip", "full"):
            check(
                packed() == 0 and holding() == (0, 2),
                "state before extra configuration",
            )
            if after == "reprogram":
                check(
                    stage() == first and banks(m) == factory and holding() == (0, 0),
                    "immediate reprogram",
                )
            elif after == "full":
                follow = step(0x2C81D0)
                check(
                    banks(m) == factory
                    and {p for p, v in follow if p in SLOTS} == SLOTS,
                    "full reprogram",
                )
            else:
                follow = step(0x2CF178, 1)
                check(
                    not any(p in SLOTS for p, v in follow) and holding() == (0, 2),
                    "skip",
                )
        count = packed()
        source = bytes(m.mem_read(WORK, SIZE))
        check(source in (samples, bytes(SIZE)), "source")
        check(
            count
            == (0 if zero and after not in ("reprogram", "full", "early") else 6048),
            "wrong destination content",
        )

        tr, b = active()
        # Only look at the sampled module's ordinary logging/updates pass.
        before = holding()
        frame = step(0x2D82E4)
        check(not frame and count == packed() and holding() == before, "frame update")
        check(get(m, OBJ + 0x2C4D0, "B") == (0,), "BLTS changed")
        check([p for p, v in tr] == [p for p, v in original_power], "enable order")
        changed = [p for (p, v), (q, x) in zip(tr, original_power) if v != x]
        check(
            changed
            == ([] if source == samples else [SHARED + 0x6334, SHARED + 0x6338]),
            f"unexpected changes: {changed}",
        )
        cases[name] = dict(
            nonzero_packed=count,
            factory_samples_in_RAM=source == samples,
            mean=mean[0],
            ABC=b[:3],
            changed_on_activation=len(changed),
            activation_pending=before[1],
            unchanged_after_update=True,
        )
        if name == "stage_zero_then_restore_source":
            check(
                count == 0
                and source == samples
                and b == stats
                and tr == original_power
                and before == (1, 2),
                "staging",
            )
            # Next inactive static pass: use existing pending bit. No third receive.
            step(0x2CB150, 0)
            check(holding() == (0, 2), "inactive")
            check(
                stage() == first and banks(m) == factory and holding() == (0, 0),
                "restore",
            )
            again, c = active()
            check(again == original_power and c == stats, "enable after restore")
            cases[name].update(after_next_static=packed(), restored_both_banks=True)
    return dict(
        host="Mac16,1 / J604 / macOS 27.4 (26D5036g)",
        scope="Unicorn RAM only, externally ordered method calls",
        control="0x1103c",
        limit=20646,
        nonzone_static_writes=len(first[1]),
        zone_static_writes=len(SLOTS),
        activation_writes=len(original_power),
        statistics_words=len(stats),
        cases=cases,
    )


if __name__ == "__main__":
    print(json.dumps(result(), indent=2))
