#!/bin/bash
# Default runs offline numeric checks only. Visible tests require an explicit flag.
set -eu
cd "$(dirname "$0")/.."
D=evidence/local/2026-12-20
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
case "${1:---check}" in
  --check)
    python3 experiments/check-local-pair.py "$D"
    python3 experiments/notch-tiles.py "$D/tiles.csv"
    python3 experiments/notch-map.py "$D/tiles.csv" --check "$D/map.csv"
    exit 0;;
  --preflight)
    python3 experiments/local-state.py
    xcrun clang -Wall -Wextra -Werror -framework CoreGraphics experiments/display-gainmap-capability.c -o "$tmp/cap"
    "$tmp/cap"
    xcrun swift experiments/rgb-display-preflight.swift
    xcrun clang -fobjc-arc -fblocks -Wall -Wextra -Werror -framework AppKit -framework QuartzCore experiments/own-window-rgb-probe.m -o "$tmp/own"
    "$tmp/own" --describe
    "$tmp/own" --check-detached
    exit 0;;
  --offscreen)
    for name in carenderer-gainmap-layer carenderer-rgb-zones carenderer-color-basis; do
      xcrun clang -fmodules -fobjc-arc -framework Foundation -framework QuartzCore -framework Metal \
        -framework CoreGraphics -framework CoreImage "experiments/$name.m" -o "$tmp/$name"
      "$tmp/$name"
    done
    exit 0;;
  --map|--bench|--photo)
    python3 experiments/notch-map.py "$D/tiles.csv" --write "$tmp/map.f32"
    set -- "$1" "$tmp/map.f32";;
  --own-pair|--split|--weighted|--rgb|--panels) set -- "$1";;
  *) echo "Use --check, --offscreen, --preflight or a documented window test." >&2; exit 2;;
esac
xcrun clang -fobjc-arc -fblocks -Wall -Wextra -Werror -framework AppKit -framework QuartzCore \
  -framework ScreenCaptureKit -framework CoreGraphics experiments/local-pair.m -o "$tmp/pair"
"$tmp/pair" "$@"
