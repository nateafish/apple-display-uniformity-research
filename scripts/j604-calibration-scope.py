#!/usr/bin/env python3
"""Report two Apple calibration components' signed capabilities without running them."""
import json
import plistlib
import subprocess
from pathlib import Path


def inspect(path):
    subprocess.run(["/usr/bin/codesign", "--verify", "--strict", "-R=anchor apple", path],
                   check=True)
    blob = subprocess.check_output(
        ["/usr/bin/codesign", "-d", "--entitlements", "-", "--xml", path],
        stderr=subprocess.DEVNULL)
    result = {"apple_signature_verified": True,
              "iomfb_set_block": plistlib.loads(blob).get("com.apple.private.iomfb.set-block") is True}
    if path.suffix == ".app":
        info = plistlib.loads((path / "Contents/Info.plist").read_bytes())
        result["bundle_version"] = info["CFBundleVersion"]
        result["document_types_declared"] = bool(info.get("CFBundleDocumentTypes"))
    return result


if __name__ == "__main__":
    print(json.dumps({
        "build": subprocess.check_output(["/usr/bin/sw_vers", "-buildVersion"], text=True).strip(),
        "loader": inspect(Path("/usr/bin/IOMFB_FDR_Loader")),
        "calibrator": inspect(Path("/System/Library/CoreServices/Pro Display Calibrator.app")),
    }, indent=2))
