#!/usr/bin/env bash
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
if [[ $# -gt 1 || ( $# == 1 && $1 != --no-autostart && $1 != --remove ) ]]; then
    printf 'Usage: %s [--no-autostart | --remove]\n' "$0" >&2
    exit 2
fi
if [[ ${1:-} == --remove ]]; then
    exec kpackagetool6 --type Plasma/Applet --remove org.tstpulse.monitor
fi
launcher="$HOME/.local/bin/tst-pulse"
if [[ ${1:-} != --no-autostart && ! -x $launcher ]]; then
    printf 'Run ./install.sh to install TST Pulse first.\n' >&2
    exit 1
fi
if kpackagetool6 --type Plasma/Applet --show org.tstpulse.monitor >/dev/null 2>&1; then
    kpackagetool6 --type Plasma/Applet --upgrade "$here"
else
    kpackagetool6 --type Plasma/Applet --install "$here"
fi
if [[ ${1:-} != --no-autostart ]]; then
    "$launcher" --setup-widget-monitor
fi
