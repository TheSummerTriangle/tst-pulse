#!/usr/bin/env bash
set -euo pipefail

if [[ $# -gt 1 || ( $# -eq 1 && $1 != --purge ) ]]; then
    printf 'Usage: %s [--purge]\n' "$0" >&2
    exit 2
fi
data_home=${XDG_DATA_HOME:-"$HOME/.local/share"}
config_home=${XDG_CONFIG_HOME:-"$HOME/.config"}
cache_home=${XDG_CACHE_HOME:-"$HOME/.cache"}
state_home=${XDG_STATE_HOME:-"$HOME/.local/state"}
[[ $data_home = /* ]] || data_home="$HOME/.local/share"
[[ $config_home = /* ]] || config_home="$HOME/.config"
[[ $cache_home = /* ]] || cache_home="$HOME/.cache"
[[ $state_home = /* ]] || state_home="$HOME/.local/state"
rm -f -- "$config_home/autostart/tst-pulse.desktop" "$HOME/.local/bin/tst-pulse" "$data_home/applications/tst-pulse.desktop" \
    "$data_home/icons/hicolor/scalable/apps/tst-pulse.svg"
rm -rf -- "$data_home/tst-pulse"
if [[ ${1:-} == --purge ]]; then
    rm -rf -- "$config_home/tst-pulse" "$cache_home/tst-pulse"
    rm -f -- "$state_home/tst-pulse/history.sqlite3" "$state_home/tst-pulse/history.sqlite3-journal" \
        "$state_home/tst-pulse/history.sqlite3-wal" "$state_home/tst-pulse/history.sqlite3-shm"
    rmdir -- "$state_home/tst-pulse" 2>/dev/null || true
fi
if command -v kbuildsycoca6 >/dev/null 2>&1; then
    kbuildsycoca6 --noincremental >/dev/null 2>&1 || true
fi
printf 'Removed TST Pulse.\n'
