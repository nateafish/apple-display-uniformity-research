"""Read-only J604 Linux preflight. No display requests, debugfs reads or power changes.

Use --candidate LABEL /path/to/appledrm.ko for each known unpacked local build.
A branch label is supplied by the investigator. Only the build ID is compared.
Use --local to count matches with unpacked copies and identify source sets.
No private paths, logs or identifying values are printed.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import stat
import struct
import sys

from j604_lus_compare import Invalid, check
from j604_lus_reference import VENDOR

RELEASE = "7.4.0-aurora22"
VERSION = struct.pack(">III", 27, 2, 0)
# SHA-256 of the uppercase public T8132 image name (display.h, 26B123).
IMAGE = "449e84da3d36568cee6c89306c4b897cdf41412cf32f86dc277e0632edc5bb61"
LABELS = ("Wake", "Resume", "Auto", "V3", "V4", "Readback", "Stock")
DT = Path("/sys/firmware/devicetree/base")
MODULE = Path("/sys/module/appledrm")
BOOT = Path("/proc/sys/kernel/random/boot_id")


def small(p, limit=4096):
    with p.open("rb") as f:
        data = f.read(limit+1)
    check(len(data) <= limit, "oversize")
    return data


def strings(p):
    return small(p).rstrip(b"\0").split(b"\0")


def panel(root):
    check(b"apple,j604" in strings(root/"compatible"), "model")
    hits = []
    for name in root.rglob("compatible"):
        if name.is_symlink() or b"apple,t8132-dcp" not in strings(name):
            continue
        path = name.parent
        if (path/"status").exists() and strings(path/"status")[0] not in (b"ok", b"okay"):
            continue
        hits.append(path)
    check(len(hits) == 1, "panel_count")
    path = hits[0]
    for name in ("apple,firmware-version", "apple,firmware-compat"):
        check(small(path/name) == VERSION, "version")
    check((path/"apple,clock-ids").stat().st_size > 0, "handoff_clocks")
    ready = path/"apple,t8132-dcp-firmware-ready"
    if ready.exists():
        check(small(ready) == struct.pack(">I", 1), "handoff_ready")
    image = small(path/"apple,firmware-uuid").rstrip(b"\0").upper()
    check(hashlib.sha256(image).hexdigest() == IMAGE, "image")
    return path


def build_note(data):
    # GNU NT_GNU_BUILD_ID. Do not return or print the full section.
    check(len(data) >= 16, "short_note")
    namesz, size, kind = struct.unpack_from("<III", data)
    check(namesz == 4 and kind == 3 and data[12:16] == b"GNU\0", "wrong_note")
    check(8 <= size <= 64 and 16+size <= len(data) <= 16+((size+3) & ~3), "note_size")
    return data[16:16+size]


def elf_id(path):
    # Only local uncompressed ELF64 AArch64 relocatable objects.
    info = path.lstat()
    check(stat.S_ISREG(info.st_mode), "candidate_file")
    with path.open("rb") as f:
        def read(offset, size):
            check(0 <= offset <= info.st_size-size and 0 < size <= 2**20, "section_size")
            f.seek(offset)
            data = f.read(size)
            check(len(data) == size, "truncated_module")
            return data
        head = read(0, 64)
        check(head.startswith(b"\x7fELF\x02\x01\x01")
              and struct.unpack_from("<HH", head, 16) == (1, 183), "need_unpacked_arm64_ko")
        pos, = struct.unpack_from("<Q", head, 40)
        stride, count, index = struct.unpack_from("<HHH", head, 58)
        check(stride == 64 and 0 < index < count <= 16384, "section_table")
        entries = list(struct.iter_unpack("<IIQQQQIIQQ", read(pos, count*stride)))
        check(entries[index][1] == 3, "string_table")
        names = read(*entries[index][4:6])
        notes = []
        for s in entries:
            if s[1] == 7 and names.startswith(b".note.gnu.build-id\0", s[0]):
                notes.append(build_note(read(*s[4:6])))
        check(len(notes) == 1, "build_note_count")
        return notes[0]


def identity(module=MODULE, boot=BOOT):
    # This tuple stays local. Inodes help notice an unload/reload of the same build.
    boot_id = small(boot).strip().lower().replace(b"-", b"")
    check(re.fullmatch(rb"[0-9a-f]{32}", boot_id), "boot_id")
    check(small(module/"initstate").strip() == b"live", "module_inactive")
    note = module/"notes"/".note.gnu.build-id"
    return (boot_id, module.stat().st_ino, note.stat().st_ino, build_note(small(note)))


def identify(candidates, current):
    matches = []
    check(len(candidates) == len({k for k, _ in candidates}), "duplicate_label")
    for label, path in candidates:
        check(label in LABELS, "unknown_label")
        if elf_id(Path(path)) == current[-1]:
            matches.append(label)
    check(len(matches) <= 1, "ambiguous_labels")
    return matches[0] if matches else None


def source_hints(path):
    path = Path(path)
    sub = path/"drivers/gpu/drm/apple"
    src = sub if sub.is_dir() else path
    check((src/"iomfb.c").is_file() and (src/"dcp.c").is_file(), "driver_source")
    hits = {}
    # Source hints never select or open a diagnostic node.
    for name in ("iomfb.c", "dcp.c", "dcp-internal.h", "iomfb_template.c", "j604-v5.inc"):
        p = src/name
        if p.is_symlink() or not p.is_file():
            continue
        lines = small(p, 4 << 20).decode("utf-8", "replace").splitlines()
        sections = {}
        for kind, pattern in (("lus", r"\blus\b|_lus|lus_"),
                              ("v5", r"j604[-_]v5|\bv5_"),
                              ("reader", r"dcpep_v27_get_block_a120|debugfs_create_file|module_param_cb"),
                              ("checksum", r"\bcrc32")):
            indices = [i for i, line in enumerate(lines, 1) if re.search(pattern, line, re.I)]
            if indices:
                sections[kind] = dict(first=indices[0], last=indices[-1], count=len(indices))
        if sections:
            hits[name] = sections
    return hits


def local_material(home, candidates=None):
    # Count files without opening logs or individual calibration material.
    out = {}
    for label, path in (("lab", home/"aurora-j604-local"), ("src", home/"src")):
        if not path.is_dir() or path.is_symlink():
            continue
        counts = dict(v5_sources=0, unpacked_display_modules=0, kernel_logs=0)
        for folder, dirs, files in os.walk(path, followlinks=False):
            depth = len(Path(folder).relative_to(path).parts)
            dirs[:] = [d for d in dirs if not d.startswith(".") and depth < 10]
            if candidates is not None:
                for name in files:
                    low = name.lower()
                    if (low == "j604-v5.inc" or low in ("j604-dven.im4p", "26b123.dven")
                            or (low.startswith("appledrm") and low.endswith(".ko"))):
                        candidates.append(Path(folder)/name)
            for item, key in (("j604-v5.inc", "v5_sources"), ("appledrm.ko", "unpacked_display_modules"),
                              ("kernel.log", "kernel_logs")):
                counts[key] += int(item in files)
        out[label] = counts
    return out


def local_checks(found):
    result = dict(v5_lus_sources=0, v5_lus_with_crc_hints=0, verified_board_files=0,
                  checked_builds=0, skipped_files=0)
    builds = []
    for p in found:
        try:
            check(stat.S_ISREG(p.lstat().st_mode), "regular_file_required")
            if p.name.lower() == "j604-v5.inc":
                hints = source_hints(p.parent)
                fields = hints.get("iomfb.c", {})
                if "lus" in fields and "reader" in fields:
                    result["v5_lus_sources"] += 1
                    result["v5_lus_with_crc_hints"] += int("checksum" in fields)
            elif p.name.lower().endswith(".ko"):
                builds.append(elf_id(p))
                result["checked_builds"] += 1
            else:
                valid = hashlib.sha384(small(p, 13983)).hexdigest() == VENDOR
                result["verified_board_files"] += int(valid)
        except (Invalid, OSError, struct.error):
            result["skipped_files"] += 1
    return result, builds


def inspect(release, root, module, boot, home, candidates, source=None, local=False):
    found = [] if local else None
    report = {"display_requests": 0, "material": local_material(home, found), "scope": "inventory_only"}
    if local:
        report["local"], builds = local_checks(found)
    if source:
        report["source_hints"] = source_hints(source)
    try:
        check(release == RELEASE, "kernel")
        path = panel(root)
        report["profile"] = "J604_26B123"
        first = identity(module, boot)
        report["running_id_available"] = True
        report["matched_candidate"] = identify(candidates, first)
        if local:
            report["local"]["copies_matching_running_build"] = builds.count(first[-1])
        check(identity(module, boot) == first and panel(root) == path, "identity_changed")
        if not local or candidates:
            check(report["matched_candidate"] is not None, "no_build_match")
        else:
            report["version_label"] = "unconfirmed"
    except Invalid as e:
        report["unresolved"] = str(e)
    except OSError:
        report["unresolved"] = "file_unavailable"
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--candidate", nargs=2, default=[], action="append", metavar=("LABEL", "MODULE"))
    cli.add_argument("--source", type=Path, help="Kernel source root or drivers/gpu/drm/apple")
    cli.add_argument("--local", action="store_true", help="Check local source, board and build copies")
    args = cli.parse_args()
    try:
        check(platform.system() == "Linux", "linux_only")
        check(os.geteuid() != 0, "use_normal_account")
        result = inspect(platform.release(), DT, MODULE, BOOT, Path.home(), args.candidate,
                         args.source, args.local)
        print(json.dumps(result, sort_keys=True))
        return 2 if "unresolved" in result else 0
    except Invalid as exc:
        print(json.dumps({"unresolved": str(exc)}))
    except (OSError, ValueError, struct.error):
        print('{"unresolved":"source_or_module_unavailable"}')
    return 2


if __name__ == "__main__":
    sys.exit(main())
