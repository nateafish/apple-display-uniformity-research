"""Check M4 LEC registers and software-visible outputs. Offline files only.

--staged reads the existing 26D5036l DCP and mac16g kernel.
--files adds the public family directory and original 26D5036g members.
No device requests, network, boot settings or per-panel data.
"""
import argparse
from collections import Counter
from hashlib import sha384
from importlib import import_module
from pathlib import Path
import plistlib
from types import SimpleNamespace

from j604_lec_board_trees import TREES
from j604_lec_columns import VENDOR
import j604_lec_host_names as host
from j604_lec_m4_pair import MANIFEST, SITES, images, source
from j604_lec_register_sources import sources
from j604_lec_t604x_presets import C62

FAMILY = ("register_sources", "embedded_maps", "packet_lanes", "ah_records", "zone_status",
          "spi_flags", "led_log", "target_dicts", "property_versions")
T8132 = "t8132dcp.im4p"


def associations(index, kernels, trees):
    # Compare the actual bytes of the bare members. Entries with a different
    # digest are reported separately even when the archive path is the same.
    entries = plistlib.loads(index)["BuildIdentities"]
    totals = Counter()
    for b, tree in trees.items():
        key = "mac16g" if b == "j604ap" else "mac16j"
        candidates = [p["Manifest"] for p in entries if p["Info"]["DeviceClass"] == b]
        assert len(candidates) == 3
        for kind, path, value in (
                ("DeviceTree", f"Firmware/all_flash/DeviceTree.{b}.im4p", tree),
                ("KernelCache", "kernelcache.release."+key, kernels[key])):
            digest = sha384(value).digest()
            for label in (kind, "Restore"+kind):
                rows = [m[label] for m in candidates if label in m]
                assert len(rows) == (2 if label == "RestoreKernelCache" else 3)
                assert all(row["Info"]["Path"] == path for row in rows)
                assert all((row["Digest"] == digest) == (label == kind) for row in rows)
                totals[label] += len(rows)
    assert totals == dict(DeviceTree=15, KernelCache=15, RestoreDeviceTree=15, RestoreKernelCache=10)
    print("Matched 30 ordinary manifest entries. 25 restore digests differ from the bare members.")


def suite(staged=False, files=None, exhaustive=False):
    if not __debug__ or not (staged or files is not None):
        raise ValueError("select local inputs and leave assertions enabled")
    completed = []

    def run(name, *args):
        print("Checking", name, flush=True)
        value = import_module("j604_lec_"+name).audit(*args)
        completed.append(name)
        return value

    inputs, visibility = [], []
    if files is not None:
        inputs = sources(SimpleNamespace(staged=False, file=None, files=files))
        vendor = (files / "26B123.dven").read_bytes()
        assert sha384(vendor).hexdigest() == VENDOR
        assert inputs[-1][0] == "26B123"
        visibility.append((inputs[-1][2], vendor))
        index = (files / MANIFEST["member"]).read_bytes()
        decoded = images(index, {k: (files / source(k)["member"]).read_bytes() for k in SITES})
        bare = {k: (files / ("kernelcache.release."+k)).read_bytes() for k in host.SPECS}
        trees = {b: (files / f"DeviceTree.{b}.im4p").read_bytes() for b in TREES}
        associations(index, bare, trees)
        kernels = {k: host.expand(v, k) for k, v in bare.items()}
        del bare
        for board, data in trees.items():
            run("board_trees", board, data)
        run("m4_pair", decoded)
        run("address_spaces", decoded)
    if staged:
        local, = sources(SimpleNamespace(staged=True, file=None))
        inputs.append(local)
        visibility.append((local[2], None))
        kernel = host.staged_kernel()
        if files is None:
            kernels, decoded = {"mac16g": kernel}, {T8132: local[2]}
        else:
            assert kernels["mac16g"] == kernel and decoded[T8132] == local[2]
        del kernel
    for name in FAMILY:
        run(name, inputs)
    host_results = [run("host_names", image, key) for key, image in kernels.items()]
    assert all(value == host_results[0] for value in host_results)
    for key, image in kernels.items():
        run("host_terms", image, key)
    run("offset_lists", inputs, decoded if files is not None else None, kernels)
    run("named_writers", kernels["mac16g"], decoded[T8132])
    run("host_writers", kernels["mac16g"])
    run("timing_modes", kernels["mac16g"], decoded[T8132], inputs, decoded)
    if files is not None:
        comparison, = [raw for n, _, raw in inputs if n == C62]
        run("t604x_presets", decoded | {C62: comparison})
        run("timing_selectors", inputs, decoded, exhaustive)
        run("zone_format", inputs, decoded)
        public, board = visibility[0]
        run("lus_selection", public, board, decoded[T8132] if staged else None, exhaustive)
    for module in ("las_history", "las_queue", "las_cadence"):
        run(module, inputs, decoded if files is not None else None)
    run("property_aliases", kernels, decoded)
    run("property_handlers", decoded)
    run("geometry_packets", decoded)
    for raw, vendor in visibility:
        run("subframes", kernels["mac16g"], raw)
        run("lts_grid", raw)
        run("joint_queue", raw, vendor)
        run("current_reports", raw, vendor)
        run("six_fields", raw, vendor)
        run("time_order", raw, vendor)
        run("bank_events", raw, vendor)
        run("packet_visibility", raw, vendor, exhaustive)
        run("matched_words", raw, vendor)
    expected = (30, 30) if files is None else (43+9*int(staged), 37)
    assert (len(completed), len(set(completed))) == expected
    print("Passed", expected[0], "calls across", expected[1], "modules.",
          len(visibility)*16128 if exhaustive else 0, "single-byte trials.")
    print("Matched-word trials assume identical labels in separate buffers. No hardware or optical test.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staged", action="store_true")
    parser.add_argument("--files", type=Path, help="offline public inputs, including original archive members")
    parser.add_argument("--exhaustive", action="store_true",
                        help="change every payload byte separately and exhaust timing inputs and LUS sums with --files")
    args = parser.parse_args()
    if not (args.staged or args.files):
        parser.error("provide --staged, --files, or both")
    suite(**vars(args))


if __name__ == "__main__":
    main()
