#!/usr/bin/env python3
"""Generate matched SDR mirror probes, without opening any app or changing settings."""
import argparse
from collections import Counter
import json
from pathlib import Path
import struct
import zlib


def png_chunk(kind, payload):
    return (struct.pack(">I", len(payload)) + kind + payload +
            struct.pack(">I", zlib.crc32(kind + payload)))


def write_png(path, w, h, pixels):
    rows = b"".join(b"\0" + pixels[y*w:(y+1)*w] for y in range(h))
    content = b"\x89PNG\r\n\x1a\n"
    content += png_chunk(b"IHDR", struct.pack(">2I5B", w, h, 8, 0, 0, 0, 0))
    content += png_chunk(b"sRGB", b"\0")
    content += png_chunk(b"IDAT", zlib.compress(rows, 6))
    content += png_chunk(b"IEND", b"")
    with path.open("xb") as out:
        out.write(content)


def rect(w, h, cx, cy, rw, rh):
    return [round((cx-rw/2)*w), round((cy-rh/2)*h),
            round((cx+rw/2)*w), round((cy+rh/2)*h)]


def mirror(box, w):
    x0, y0, x1, y1 = box
    return [w-x1, y0, w-x0, y1]


def box_values(frame, w, box):
    x0, y0, x1, y1 = box
    return b"".join(frame[y*w+x0:y*w+x1] for y in range(y0, y1))


def paint(frame, w, box, value):
    x0, y0, x1, y1 = box
    strip = bytes((value,))*(x1-x0)
    for y in range(y0, y1):
        frame[y*w+x0:y*w+x1] = strip


def generate(w, h, gray, patch):
    left_roi = rect(w, h, .412, .167, .021, .033)
    right_roi = mirror(left_roi, w)
    left_patch = rect(w, h, .337, .167, .069, .090)
    right_patch = mirror(left_patch, w)
    marks = [(rect(w, h, x, y, .009, .012), val)
             for x, y, val in ((.08,.10,32),(.92,.10,32),(.08,.90,32),(.92,.90,32),
                                (.085,.12,168))]
    baseline = bytearray(bytes((gray,))*(w*h))
    for b, level in marks:
        paint(baseline, w, b, level)
    A, B = baseline[:], baseline[:]
    paint(A, w, left_patch, patch)
    paint(B, w, right_patch, patch)
    assert Counter(A) == Counter(B), "A/B input histograms differ"
    assert A != B, "A/B must differ by patch location"
    for f in (A, B, baseline):
        for win in (left_roi, right_roi):
            values = box_values(f, w, win)
            assert values and set(values) == {gray}, "probe window changed"
        assert all(box_values(f,w,b) and set(box_values(f,w,b))=={level}
                   for b,level in marks), "registration mark changed"
    return (A, B, baseline), {
        "size_px":[w,h], "encoding":"8-bit sRGB grayscale, half-open pixel boxes",
        "background_value":gray, "patch_value":patch,
        "roi":{"left":left_roi,"right":right_roi},
        "patch":{"A":left_patch,"B":right_patch},
        "fiducials":[{"box":b,"value":level} for b,level in marks],
        "histogram_AB":dict(sorted(Counter(A).items())),
        "limits":"Equal input histograms are not equal measured output or proof of BCAL."
    }


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path, help="new directory; won't overwrite")
    p.add_argument("--width", type=int, default=3024)
    p.add_argument("--height", type=int, default=1890)
    p.add_argument("--gray", type=int, default=96)
    p.add_argument("--bright", type=int, default=192)
    a=p.parse_args()
    if not (320 <= a.width <= 7680 and 200 <= a.height <= 4320 and
            0 < a.gray < a.bright < 255):
        p.error("valid width 320–7680, height 200–4320, 0 < gray < bright < 255")
    images, meta=generate(a.width,a.height,a.gray,a.bright)
    a.output.mkdir()
    for title, pixels in zip(("A-left","B-right","C-reference"),images):
        write_png(a.output/(title+".png"),a.width,a.height,pixels)
    with (a.output/"layout.json").open("x") as out:
        out.write(json.dumps(meta,indent=2)+"\n")
    print(json.dumps(meta,ensure_ascii=False))


if __name__=="__main__":
    main()
