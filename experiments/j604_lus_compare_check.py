"""J604 offline. Use public inputs, original read callbacks and synthetic BCAL.
No device, driver, logfile, per-panel input or persistent data.
"""
import argparse
import json
from pathlib import Path
import sys
from zlib import crc32

import j604_dual_reload as dual
from bcal_isolation import DATA, OBJ, N, SIZE, WORK, get, put, uc
from j604_linux_output_reload import SHIFT, STATS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"))
import j604_lus_compare as pair


def saved(block, key, data):
    return dict(block=block, key=list(key), data=data.hex(), ret=0, status=0)


def capture(t, fill):
    """Watch only the inner callbacks. No synthetic results for block 47/70."""
    m = t.m
    watch = [(WORK, SIZE), (dual.VALID, 1), (OBJ+0xb0, 4), (dual.sources.CACHE, 124)]
    for delta in (0, SHIFT):
        watch.extend([(start+delta, length) for start, length in (
            (STATS, 140), (dual.GAIN, 40*N), (dual.OFFSET, 12*N), (dual.CONTROL, 4))])
    records, hits, hooks = [], [], []
    slots = set()

    def read_storage(cpu, op, addr, width, value, start):
        slots.add((start, (addr-start)//68))

    def access(cpu, op, addr, width, value, _):
        hits.append((op, addr, width))

    def fetch(block, key):
        result = t.get_block(block, key, fill)
        full = bytes(m.mem_read(DATA, 76 if block == 55 else 68))
        assert pair.body(block, key, full) == result
        records.append(saved(block, key, full))
        return result

    put(m, dual.ACTIVE, "B", 1)
    old = bytes(m.mem_read(OBJ, 0x30000))
    storage = {p: bytes(m.mem_read(p, n)) for p, n in t.live.items()}
    assert len(t.live) == 2 and set(t.live.values()) == {130*68}
    try:
        for addr, size in t.live.items():
            hooks.append(m.hook_add(uc.UC_HOOK_MEM_READ, read_storage, addr,
                                    begin=addr, end=addr+size-1))
        for addr, size in watch:
            hooks.append(m.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE,
                                    access, begin=addr, end=addr+size-1))
        m.ctl_flush_tb()
        for g in (0, 2):
            header = fetch(55, (g,))
            for k in pair.keys(header, g):
                fetch(54, k)
    finally:
        for h in hooks:
            m.hook_del(h)
        m.ctl_flush_tb()
    assert slots == {(p, i) for p in t.live for i in range(130)}
    assert len(records) == 262 and not hits
    assert m.mem_read(OBJ, 0x30000) == old
    assert {p: bytes(m.mem_read(p, n)) for p, n in t.live.items()} == storage
    put(m, dual.ACTIVE, "B", 0)
    return dict(blocks=records)


def board_snapshot(ref):
    return dict(blocks=[saved(54, k, data) if type(k) is tuple else saved(55, (k,), data)
                        for k, data in ref.items()])


def summary(snapshot):
    # Private test encoding only. No assumptions about an external CRC seed.
    _, table = pair.parse(snapshot)
    groups = []
    for g in pair.GROUPS:
        head = table[g,]
        rows = [table[k] for k in pair.keys(head, g)]
        whole = head + b"".join(rows)
        assert len(whole) == 5014 and len(set(rows)) == 17
        groups.append(dict(group=g, rows=130, crc32=f"{crc32(whole):08x}"))
    return dict(groups=groups)


def reject(sample):
    try:
        pair.parse(sample)
    except pair.Invalid:
        return
    raise AssertionError("bad snapshot accepted")


def adversarial(before):
    seq = before["blocks"]
    assert pair.compare(before, dict(blocks=seq[::-1]))["equal"]
    _, table = pair.parse(before)
    assert table[0,] == table[2,]
    assert all(table[k] != table[(*k[:3], 2)] for k in pair.keys(table[0,], 0))
    assert sum(map(len, table.values())) == 10028
    mutated = lost = 0
    for i, row in enumerate(seq):
        trial = seq.copy()
        trial[i] = trial[(i+1) % len(seq)]
        reject(dict(blocks=trial))
        lost += 1
        if row["block"] != 54:
            continue
        # Change just the final byte of the meaningful payload.
        data = bytearray.fromhex(row["data"])
        data[37] ^= 1
        trial[i] = dict(row, data=data.hex())
        result = pair.compare(before, dict(blocks=trial))
        assert not result["equal"]
        assert [g["changed_rows"] for g in result["groups"]] == (
            [1, 0] if row["key"][-1] == 0 else [0, 1])
        mutated += 1
    assert (mutated, lost) == (260, 262)
    swapped = [dict(r, key=r["key"][:-1]+[2-r["key"][-1]]) for r in seq]
    assert [g["changed_rows"] for g in pair.compare(before, dict(blocks=swapped))["groups"]] == [130, 130]
    for field, value in (("key", [0, 0, 0, 1]), ("block", 47), ("ret", -1), ("status", 8),
                         ("data", "00"*68), ("data", "00"*38), ("status", False)):
        reject(dict(blocks=[seq[0], dict(seq[1], **{field: value}), *seq[2:]]))
    reject(dict(blocks=seq[:-1]))
    reject(dict(blocks=seq+[seq[0]]))
    grouped = summary(before)
    left, right = grouped["groups"]
    for bad in ([left], [left, left], [left, dict(right, rows=129)], [dict(left, crc32="x"), right]):
        reject(dict(groups=bad))
    changed = dict(right, crc32=f"{int(right['crc32'], 16)^1:08x}")
    result = pair.compare(grouped, dict(groups=[changed, left]))
    assert result["method"] == "group_crc32" and not result["equal"]
    assert "changed_rows" not in json.dumps(result)
    print("PASS. 260 one-row changes, 262 replacements, swapped groups and invalid responses rejected.")


def replay(primary, vendor, other):
    board, ref = dual.inputs(primary, vendor, other)
    base = board_snapshot(ref)
    mini = dual.balanced()
    a, b = (dual.isolated(primary[4096:], data) for data in (mini, dual.subset(mini, 15)))
    assert a[:3] == b[:3] and a[3] != b[3]
    pairs = 0
    for raw, shift in ((primary, 0), (other, dual.sources.D)):
        for group in (0, 2):
            for update in (a, b):
                t = dual.new_display(raw[4096:], shift, group, board, ref, a)
                before = capture(t, 0x5a)
                old_stats = get(t.m, STATS, "35I")
                old_offsets = bytes(t.m.mem_read(dual.OFFSET, 12*N))
                t.power_off()
                t.set_block(update)
                t.static()
                t.zone_bytes(update[3])
                t.prepare()
                after = capture(t, 0xa5)
                stats = get(t.m, STATS, "35I")
                offsets = bytes(t.m.mem_read(dual.OFFSET, 12*N))
                assert [i for i in range(35) if stats[i] != old_stats[i]] == ([] if update is a else [0, 1])
                assert any(old_offsets) and offsets == (old_offsets if update is a else bytes(12*N))
                assert before != after  # opposite padding
                for first, last in ((base, before), (before, after), (after, base)):
                    result = pair.compare(first, last)
                    assert result["equal"] and result["method"] == "by_key"
                    assert pair.compare(summary(first), summary(last))["equal"]
                if not pairs:
                    adversarial(before)
                pairs += 1
    assert pairs == 8
    print("PASS. 8 pairs x 524 software queries. Both configurations and all 260 rows match.")
    print("No callback access to watched BCAL, selector, control, statistics or zone data.")
    print("Uniform LUS readback with two different sets of written statistics and offsets.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    cli = argparse.ArgumentParser(description=__doc__)
    src = cli.add_mutually_exclusive_group(required=True)
    src.add_argument("--apple", action="store_true")
    src.add_argument("--files", type=Path)
    args = cli.parse_args()
    replay(*dual.files(args.files))
