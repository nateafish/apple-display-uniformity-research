#!/usr/bin/env python3
"""Read only a fixed allowlist of scalar display registry properties."""
import json
import plistlib
import subprocess

keys = ("uniformity2D", "calibrationType", "IOMFBBrightnessCompensationEnable")
raw = subprocess.check_output(
    ["/usr/sbin/ioreg", "-r", "-a", "-d", "1", "-c", "IOMobileFramebuffer"],
    timeout=15,
)
nodes = plistlib.loads(raw)
print(json.dumps(
    [{key: node[key] if type(node.get(key)) in (bool, int) else None
      for key in keys} for node in nodes], indent=2))
