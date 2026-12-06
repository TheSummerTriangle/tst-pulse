#!/usr/bin/env bash
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
if [[ ${1:-} == --remove ]]; then
    kpackagetool6 --type Plasma/Applet --remove org.tstpulse.monitor
else
    if kpackagetool6 --type Plasma/Applet --show org.tstpulse.monitor >/dev/null 2>&1; then
        kpackagetool6 --type Plasma/Applet --upgrade "$here"
    else
        kpackagetool6 --type Plasma/Applet --install "$here"
    fi
fi
