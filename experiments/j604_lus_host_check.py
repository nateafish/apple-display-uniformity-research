"""Check Linux inventory against a temporary, synthetic device tree and ARM64 objects."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import j604_lus_host as host


def obj(path, byte):
    # A genuinely assembled relocatable object with a synthetic GNU note only.
    # Use one literal substitution so the assembler's %note stays intact.
    assembly = """.section .note.gnu.build-id,"a",%note
.balign 4
.long 4
.long 20
.long 3
.asciz "GNU"
.fill 20,1,VALUE
.text
""".replace("VALUE", str(byte))
    subprocess.run(["clang", "-target", "aarch64-unknown-linux-gnu", "-c", "-x", "assembler",
                    "-", "-o", str(path)], input=assembly.encode(), check=True)
    assert host.elf_id(path) == bytes([byte])*20


def fixture(root):
    dt, mod, boot = root/"tree", root/"module", root/"boot_id"
    dev = dt/"soc"/"display"
    dev.mkdir(parents=True)
    (dt/"compatible").write_bytes(b"apple,j604\0apple,t8132\0")
    (dev/"compatible").write_bytes(b"apple,t8132-dcp\0")
    (dev/"status").write_bytes(b"okay\0")
    for prop in ("apple,firmware-version", "apple,firmware-compat"):
        (dev/prop).write_bytes(host.VERSION)
    (dev/"apple,firmware-uuid").write_bytes(b"test-only\0")
    (dev/"apple,clock-ids").write_bytes(bytes(4))
    (dev/"apple,t8132-dcp-firmware-ready").write_bytes(bytes.fromhex("00000001"))
    (mod/"notes").mkdir(parents=True)
    (mod/"initstate").write_text("live\n")
    (mod/"notes"/".note.gnu.build-id").write_bytes(
        host.struct.pack("<III", 4, 20, 3)+b"GNU\0"+b"T"*20)
    boot.write_text("01"*16+"\n")
    lab = root/"aurora-j604-local"
    lab.mkdir()
    src = root/"src"/"drivers/gpu/drm/apple"
    src.mkdir(parents=True)
    (src/"dcp.c").write_text("j604_v5\n")
    (src/"iomfb.c").write_text("debugfs_create_file\nj604_lus\ncrc32_le\n")
    (src/"j604-v5.inc").write_text("V5_DONE\n")
    obj(lab/"appledrm.ko", 84)
    obj(src/"appledrm.ko", 85)
    (lab/"kernel.log").write_text("private-not-a-log")
    return (host.RELEASE, dt, mod, boot, root), dev, [
        ("Auto", src/"appledrm.ko"), ("Wake", lab/"appledrm.ko")]


def audit(folder):
    args, dev, candidates = fixture(folder)
    release, dt, mod, boot, home = args
    assert host.inspect(*args, candidates)["unresolved"] == "image"
    with patch.object(host, "IMAGE", hashlib.sha256(b"TEST-ONLY").hexdigest()):
        def evaluate(c=candidates, code=None):
            result = host.inspect(*args, c, home/"src")
            assert result.get("unresolved") == code
            out = json.dumps(result)
            assert all(value not in out for value in ("test-only", "private", str(home), "01"*16))
            return result

        summary = evaluate()
        assert summary["matched_candidate"] == "Wake"
        assert summary["source_hints"]["iomfb.c"]["lus"]["first"] == 2
        assert summary["material"]["src"]["v5_sources"] == 1
        assert summary["material"]["lab"]["kernel_logs"] == 1
        evaluate([], "no_build_match")
        local = host.inspect(*args, [], local=True)
        assert local["local"] == dict(v5_lus_sources=1, v5_lus_with_crc_hints=1,
                                      verified_board_files=0, checked_builds=2, skipped_files=0,
                                      copies_matching_running_build=1)
        assert local["version_label"] == "unconfirmed" and local["matched_candidate"] is None
        lab = home/"aurora-j604-local"
        (lab/"appledrm-copy.ko").symlink_to(lab/"appledrm.ko")
        (lab/"appledrm-invalid.ko").write_bytes(b"invalid")
        (lab/"J604-dven.im4p").write_bytes(b"public-board-fixture")
        with patch.object(host, "VENDOR", hashlib.sha384(b"public-board-fixture").hexdigest()):
            extra = host.inspect(*args, candidates, local=True)
            assert extra["matched_candidate"] == "Wake"
            assert extra["local"]["skipped_files"] == 2
            assert extra["local"]["verified_board_files"] == 1
            assert extra["local"]["copies_matching_running_build"] == 1
            assert all(p not in json.dumps(extra) for p in ("private", "01"*16, "fixture", str(home)))
        assert host.inspect(*args, [], local=True)["local"]["verified_board_files"] == 0
        evaluate(candidates[:1], "no_build_match")
        evaluate(candidates*2, "duplicate_label")
        evaluate(candidates+[("Resume", candidates[1][1])], "ambiguous_labels")
        assert host.inspect("7.3", *args[1:], candidates)["unresolved"] == "kernel"
        for path, value, code in (
                (dt/"compatible", b"apple,other\0", "model"),
                (dev/"status", b"disabled", "panel_count"),
                (dev/"compatible", b"apple,t8132-dcpext\0", "panel_count"),
                (dev/"apple,firmware-compat", bytes(12), "version"),
                (dev/"apple,firmware-version", bytes(12), "version"),
                (dev/"apple,clock-ids", b"", "handoff_clocks"),
                (dev/"apple,t8132-dcp-firmware-ready", bytes(4), "handoff_ready"),
                (mod/"initstate", b"coming", "module_inactive"),
                (mod/"notes"/".note.gnu.build-id", b"bad", "short_note"),
                (boot, b"bad", "boot_id")):
            prior = path.read_bytes()
            path.write_bytes(value)
            evaluate(code=code)
            path.write_bytes(prior)
        current = host.identity(mod, boot)
        with patch.object(host, "identity", side_effect=(current, (b"02"*16, *current[1:]))):
            evaluate(code="identity_changed")
        with patch.object(host, "identity", side_effect=(current, (current[0], 0, *current[2:]))):
            evaluate(code="identity_changed")
        assert evaluate() == summary
    print("PASS. AArch64 matches, wrong or ambiguous builds, tree checks, boot and reload changes.")


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        audit(Path(tmp))
