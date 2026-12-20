"""Compare short history intervals without a test window. Retain counts only."""

import json
import time
from datetime import UTC, datetime

import numpy as np
from lac_read import Reader

r = Reader()
start = datetime.now(UTC).isoformat(timespec="seconds")
before = r.read(60)
h = r.read(59)
notch = np.zeros_like(h, dtype=bool)
notch[0, 25:31] = True
a = h.copy()
samples = []
for _ in range(6):
    t = time.monotonic()
    time.sleep(2.3)
    b = r.read(59)
    samples.append(
        {
            "elapsed": round(time.monotonic() - t, 2),
            "unchanged_in_six": int(np.sum((a == b) & notch)),
            "unchanged_elsewhere": int(np.sum((a == b) & ~notch)),
            "decreased": int(np.sum(b < a)),
        }
    )
    a = b
r.ready()
after = r.read(60, 0x5A)
print(
    json.dumps(
        {
            "read_utc": start,
            "lac_nonzero": [int(np.count_nonzero(x)) for x in (before, after)],
            "history_increased_total": int(np.sum(a > h)),
            "samples": samples,
        },
        indent=2,
    )
)
