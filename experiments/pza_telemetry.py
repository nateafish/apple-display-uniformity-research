"""Trace the shared PZA knee calculation into the modeled current diagnostic only."""

import json
import struct
from itertools import product

import blm_current_model as current
from bcal_isolation import (
    META,
    OBJ,
    OUTPUT,
    SIZE,
    STACK,
    STREAM,
    WORK,
    X,
    check,
    get,
    put,
    run,
    uc,
)
from bcal_postpack import fixture
from lac_read import validate
from pza_split import SHARED, layout


def tree(d, base):
    """Only the dictionary variants in this build. No general parser for untrusted data."""
    check(d[base : base + 4] == b"\xd3\0\0\0", "dictionary frame")
    items = []
    i = base + 4

    def parse():
        nonlocal i
        n = struct.unpack_from("<I", d, i)[0]
        i += 4
        tag, length = (n >> 24) & 127, n & 0xFFFFFF
        if tag == 12:
            return items[length]
        pos = len(items)
        items.append(None)
        if tag in (8, 9, 10):
            v = d[i : i + length]
            if tag == 8:
                v = v.rstrip(b"\0").decode()
            elif tag == 9:
                v = v.decode()
            i += (length + 3) & ~3
        elif tag == 11:
            v = bool(length)
        elif tag == 4:
            v = struct.unpack_from("<Q", d, i)[0]
            i += 8
        elif tag in (1, 2, 3):
            check(length < 2500, "collection size")
            v = (
                {parse(): parse() for _ in range(length)}
                if tag == 1
                else [parse() for _ in range(length)]
            )
        else:
            raise ValueError("unexpected dictionary tag")
        items[pos] = v
        return v

    x = parse()
    return i, x


def target_number(d):
    """Return the enum for the built-in 604 configuration, not a live query."""

    def word(p):
        return struct.unpack_from("<I", d, p)[0]

    (index,) = [i for i in range(12) if word(0x87F0C0 + 8 * i) == 0x734BD4]
    check(d[0x734BD4:].startswith(b"DispTarget604\0") and index == 4, "target name")
    # The name table uses zero-based indices. The object stores index+1.
    check(
        word(0x31F03C) == 0x11000509
        and word(0x31F048) == 0xB9037269
        and word(0x2EA1F0) == 0x51000408,
        "target indexing",
    )
    check(
        word(0x2D8AB0) == word(0x2D8A04) == 0x7100141F, "target 5 row/column selectors"
    )
    return index + 1


def targets(d):
    check(
        d[0x734BD4:].startswith(b"DispTarget604\0")
        and d[0x75ADE6:].startswith(b"twod-backlight\0"),
        "name links",
    )
    p = 0x8A3928
    results = []
    while p < 0x8A7684:
        q, config = tree(d, p)
        active = config["vid-link-data"]["timing"]
        if not isinstance(active, list):
            active = [active]
        (geometry,) = {(t["axis-0"]["active"], t["axis-1"]["active"]) for t in active}
        entry = {
            "offset": hex(p),
            "active": geometry,
            "timings": len(active),
            "two_dimensional": "twod-backlight" in config,
        }
        if entry["two_dimensional"]:
            entry["fields"] = sorted(config["twod-backlight"])
            check(
                p == 0x8A3928 and q - p == 0xEF8 and geometry == (3024, 1964),
                "target association",
            )
        results.append(entry)
        p = q
    check(
        p == 0x8A7684
        and len(results) == 6
        and sum(t["two_dimensional"] for t in results) == 1,
        "dictionary comparison",
    )
    return results


def setup(m, d):
    layout(m, d)
    for start in (0x2CB000, 0x2CD000, 0x2D8000, 0x303000, 0x2D2000):
        # Some pages are already mapped for bcal_postpack.
        if any(a <= start <= b for a, b, _ in m.mem_regions()):
            continue
        m.mem_map(start, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
        m.mem_write(start, d[start : start + 4096])
    m.mem_map(OUTPUT + SHARED + 0x5000, 0xD000, uc.UC_PROT_READ | uc.UC_PROT_WRITE)
    for addr, expected in [
        (0x880540 + 0x638, 0x2FF040),
        (0x87F1B0 + 0x11A0, 0x3034D8),
        (0x87B620 + 0x28, 0x2D8B18),
        (0x880540 + 0x520, 0x276784),
    ]:
        check(struct.unpack_from("<I", d, addr)[0] == expected, "method resolution")
    stop = 0x2C81CC
    for flag, override, mode in product((0, 1), (0, 1), (0, 1, 2, 3)):
        put(m, META + 0x3F0, "B", override)
        put(m, META + 0x90, "Q", META + 0x10000)
        put(m, META + 0x16B80, "I", mode)
        put(m, META + 0x3C6C, "B", flag)
        run(m, 0x3034D8, stop, x0=META, lr=stop)
        check(m.reg_read(X) == (flag and (override or mode != 2)), "2D selector")


def constants(m, target):
    # Start after the target query. Supply only its return value and three output pointers.
    run(
        m,
        0x2D8B60,
        0x2D8BAC,
        x0=target,
        x21=STACK + 0x3C,
        x20=STACK + 0x38,
        x19=STACK + 0x34,
        sp=STACK,
    )
    return list(reversed(get(m, STACK + 0x34, "III")))


def coeffs(m, s, inputs, kind):
    m.mem_write(OBJ, s)
    if kind == "all_zero":
        m.mem_write(WORK, bytes(SIZE))
    if kind == "dual_zero":
        data = bytearray(m.mem_read(WORK, SIZE))
        for i in range(0, SIZE, 12):
            data[i : i + 4] = bytes(4)
        m.mem_write(WORK, bytes(data))
    if kind == "invalid":
        put(m, OBJ + 0x1D0, "B", 0)
    out = OUTPUT + SHARED + 0x6334
    m.mem_write(out, b"\xa5" * 12)
    put(m, STACK + 0x34, "III", *reversed(inputs))
    events = []

    def write(c, access, p, n, v, u):
        events.append((p - out, n))

    hook = m.hook_add(uc.UC_HOOK_MEM_WRITE, write, begin=out, end=out + 11)
    try:
        if kind == "non_2d":
            run(
                m,
                0x2CD2D4,
                0x2CD3FC,
                x20=OBJ,
                x19=STREAM,
                x28=1331,
                x21=16383,
                sp=STACK,
            )
        else:
            run(m, 0x2CCC80, 0x2CD090, x20=OBJ, x23=STREAM, sp=STACK)
    finally:
        m.hook_del(hook)
    check(events == [(0, 4), (4, 4), (8, 4)], "coefficient stores")
    return list(get(m, out, "III"))


def replay_m3(candidates):
    # Model both aligned halfwords of a device-provided input using private RAM.
    base = 0x406E9000 + 0xC000 + 0x5000
    current.m.mem_map(base, 0x1000, uc.UC_PROT_READ)

    def inputs(vals):
        current.put(0x6334, "III", *vals)
        current.put(0x6C84 + 0xFC, "I", 0x5000)

    def one(raw, high):
        data = raw.to_bytes(2, "big")
        other = (raw ^ 0xAAAA).to_bytes(2, "big")
        current.m.mem_write(base, (other + data if high else data + other))
        if raw & 0x8000:
            stop = 0x1039E8
            dest = current.reg.UC_ARM_REG_R9
        else:
            stop = 0x103A4C
            dest = current.reg.UC_ARM_REG_R5
        current.run(
            0x103918,
            stop,
            lr=current.RAM,
            r12=0x406E9000,
            r8=current.RAM + 0x6C84,
            r11=high,
            sp=current.STACK,
        )
        return current.m.reg_read(dest)

    # Only the positive, built-in target coefficients are compared here.
    results = []
    for label in ("factory", "all_zero", "invalid"):
        vals = candidates[label]
        inputs(vals)
        got = []
        for word in range(65536):
            x = one(word, word & 1)
            y = (
                ((((word & 32767) * vals[0]) >> 15) + vals[1]) >> 5
                if word & 32768
                else ((word & 16383) * vals[2]) >> 19
            )
            check(x == y, "unexpected M3 result")
            got.append(x)
        results.append(got)
    baseline = results[0]
    out = {}
    for label, obs in zip(("all_zero", "invalid"), results[1:]):
        delta = [y - x for x, y in zip(baseline, obs)]
        check(not any(delta[:32768]), "unexpected change to clear branch")
        out[label] = {
            "changed_flagged": sum(v != 0 for v in delta[32768:]),
            "delta_flagged": [min(delta[32768:]), max(delta[32768:])],
            "changed_unflagged": 0,
        }
    # Verify alignment separately by changing only the companion halfword.
    inputs(candidates["factory"])
    for word in (0, 1, 16383, 16384, 32767, 32768, 32769, 0xA000, 0xBFFF, 0xFFFF):
        check(one(word, 0) == one(word, 1) == baseline[word], "swapped halfword order")
    examples = []
    for word in [0, 8192, 16383, 32768, 40960, 49152, 65535]:
        terms = [obs[word] for obs in results]
        # A synthetic factor to expose the contribution without final scaling.
        samples = [current.sample([t] * 2, 1 << 18) for t in terms]
        check(samples == [2 * t for t in terms], "sum path")
        examples.append([hex(word), *terms])
    return {
        "words_per_set": 65536,
        "sets": len(results),
        "branches": out,
        "examples_factory_zero_invalid": examples,
    }


def main():
    d = validate()[4096:]
    m, s, _ = fixture()
    setup(m, d)
    options = {}
    for target in (4, 5):
        vals = constants(m, target)
        k = {
            kind: coeffs(m, s, vals, kind)
            for kind in ("factory", "dual_zero", "all_zero", "invalid", "non_2d")
        }
        check(
            k["factory"] == k["dual_zero"] and k["invalid"] == vals,
            "coefficient controls",
        )
        check(
            k["factory"][2] == k["all_zero"][2]
            and all(a != b for a, b in zip(k["factory"][:2], k["all_zero"][:2])),
            "knee relation",
        )
        options[target] = k
    check(options[4]["non_2d"] == options[5]["non_2d"], "alternative formula")
    result = {
        "embedded": targets(d),
        "gate_cases": 16,
        "coefficients": options,
        "terms_target": target_number(d),
        "terms": replay_m3(options[target_number(d)]),
    }
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
