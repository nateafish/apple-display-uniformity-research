#!/usr/bin/env python3
"""Compare public BuildManifest display metadata. Prints no digests or device identifiers beyond board model."""
import argparse
import pathlib
import plistlib

p = argparse.ArgumentParser()
p.add_argument("manifest", type=pathlib.Path)
p.add_argument("board", nargs="+", help="exact board class, for example j604ap")
a = p.parse_args()
with a.manifest.open("rb") as f:
    data = plistlib.load(f)
print("Build:", data.get("ProductBuildVersion", "unknown"))
flags = ("IsLoadedByiBoot", "IsLoadedByiBootStage1", "IsFUDFirmware", "IsFTAB")
groups = {}
found = set()
for ident in data.get("BuildIdentities", []):
    b = ident.get("Info", {}).get("DeviceClass", "").lower()
    m = ident.get("Manifest", {})
    if b not in {x.lower() for x in a.board} or "DCP" not in m:
        continue
    found.add(b)
    for k, v in sorted(m.items()):
        if k not in ("DCP", "Ap,DCP2", "Ap,DisplayVendorCalibration") and not k.startswith("Baobab,"):
            continue
        h = v.get("Info", {})
        d = v.get("Digest")
        group = "-"
        if isinstance(d, bytes) and d:
            key = (k, d)
            group = f"{groups.setdefault(key, len(groups) + 1)}/{len(d)}B"
        print(b, k, pathlib.PurePosixPath(h.get("Path", "")).name, group, *(h.get(x, "-") for x in flags))
missing = {x.lower() for x in a.board} - found
if missing:
    print("Not observed with full DCP field:", ", ".join(sorted(missing)))
