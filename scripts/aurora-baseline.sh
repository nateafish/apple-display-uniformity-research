#!/usr/bin/env bash
# Read the current Linux boot. Do not suspend, change brightness or enable tracing.
set -eu
umask 077
export LC_ALL=C
case "${1:-}" in
    boot|display|wake) phase=$1 ;;
    *) echo 'Usage: bash scripts/aurora-baseline.sh boot|display|wake' >&2; exit 2 ;;
esac
if [[ $(uname -s) != Linux || $EUID -eq 0 ]]; then
    echo 'Run in Linux as your normal desktop user, without sudo.' >&2
    exit 2
fi
dt=/sys/firmware/devicetree/base
if [[ ! -r "$dt/compatible" ]] || ! tr '\0' '\n' < "$dt/compatible" | grep -Fxq 'apple,j604'; then
    echo 'Cannot confirm apple,j604 in the device tree. Check the model before collecting.' >&2
    exit 2
fi
root="$HOME/aurora-j604-local"
mkdir -p "$root"
out=$(mktemp -d "$root/$(date -u +%Y%m%dT%H%M%SZ)-$phase.XXXXXX")
printf 'Local results: %s\n' "$out"
{
    date -u +%FT%TZ
    printf 'phase=%s\n' "$phase"
    uname -srm
    printf 'session=%s desktop=%s\n' "${XDG_SESSION_TYPE:-unknown}" "${XDG_CURRENT_DESKTOP:-unknown}"
    tr '\0' '\n' < "$dt/compatible"
    if command -v pacman >/dev/null; then
        pacman -Q | grep -E '^(linux(-[^ ]+)?|aurora[^ ]*|gnome-shell|mutter|mesa) ' || true
    fi
    for f in /sys/power/{state,mem_sleep} /sys/class/drm/card*-*/{status,enabled} \
             /sys/class/backlight/*/{brightness,actual_brightness,max_brightness}; do
        [[ -r "$f" ]] || continue
        printf '%s ' "$f"
        cat "$f" || echo unavailable
    done
} > "$out/system.txt"
# Local-only boot identifier: avoid mixing logs across reboots.
cat /proc/sys/kernel/random/boot_id > "$out/boot-id.txt"
if journalctl -k -b 0 -o short-monotonic --no-hostname --no-pager > "$out/kernel.log" 2>"$out/journal-errors.txt" \
   && grep -qE '^[[:space:]]*\[' "$out/kernel.log"; then
    grep -Ei 'j604-wake|apple[-_ ]?dcp|dcp|iomfb|rtkit|backlight|prc|bcal|adcl|suspend|resume|PM:|A119|A451|A534|A550|D572|D598' \
         "$out/kernel.log" > "$out/display.log" || true
    printf 'Kernel lines: %s, display/power matches: %s\n' "$(wc -l < "$out/kernel.log")" "$(wc -l < "$out/display.log")"
    [[ ! -s "$out/journal-errors.txt" ]] || echo 'Check journal-errors.txt for restricted or incomplete logs.' >&2
else
    echo 'Kernel journal unavailable or empty. Keep system.txt. See AURORA.md for the read-only fallback.' >&2
    exit 1
fi
