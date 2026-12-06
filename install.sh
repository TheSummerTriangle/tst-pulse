#!/usr/bin/env bash
set -euo pipefail
umask 077

source_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
data_home=${XDG_DATA_HOME:-"$HOME/.local/share"}
[[ $data_home = /* ]] || data_home="$HOME/.local/share"
target="$data_home/tst-pulse"
launcher="$HOME/.local/bin/tst-pulse"
python=${PYTHON:-python3}

install -d -m 700 "$target"
mkdir -p "$HOME/.local/bin" "$data_home/applications" "$data_home/icons/hicolor/scalable/apps"
if [[ ! -x "$target/venv/bin/python" ]]; then
    "$python" -m venv --system-site-packages "$target/venv"
fi

imports=(PySide6.QtCore PySide6.QtQml PySide6.QtQuick PySide6.QtWidgets rich pexpect pyte)
packages=('PySide6-Essentials>=6.6,<7' 'PySide6-Essentials>=6.6,<7' 'PySide6-Essentials>=6.6,<7'
    'PySide6-Essentials>=6.6,<7' 'rich>=13,<16' 'pexpect>=4.9,<5' 'pyte>=0.8.2,<0.9')
missing=()
declare -A seen=()
for i in "${!imports[@]}"; do
    if ! "$target/venv/bin/python" -c "import ${imports[$i]}" 2>/dev/null; then
        package=${packages[$i]}
        if [[ ! ${seen[$package]+set} ]]; then
            missing+=("$package")
            seen[$package]=1
        fi
    fi
done
if (( ${#missing[@]} )); then
    "$target/venv/bin/python" -m pip install --disable-pip-version-check "${missing[@]}"
fi

stage=$(mktemp -d "$target/.install-XXXXXX")
trap 'rm -rf -- "$stage"' EXIT
while IFS= read -r path; do
    case "$path" in
        tst_pulse/*.py|tst_pulse/ui/*.qml|tst_pulse/ui/*.svg|VERSION|README.md|CHANGELOG.md|LICENSE|PRIVACY.md|SECURITY.md|CONTRIBUTING.md|docs/desktop-demo.png|docs/terminal-demo.svg) ;;
        *) printf 'Unexpected runtime manifest path.\n' >&2; exit 1 ;;
    esac
    if [[ $path == *../* || -L "$source_dir/$path" ]]; then
        printf 'Unsafe runtime manifest entry.\n' >&2
        exit 1
    fi
    install -D -m 600 "$source_dir/$path" "$stage/$path"
done < "$source_dir/assets/runtime-files.txt"
install -d -m 700 "$target/app"
install -m 700 "$source_dir/uninstall.sh" "$target/uninstall.sh"
cp -R -- "$stage/." "$target/app/"

"$target/venv/bin/python" - "$launcher" "$target" "$source_dir/assets/tst-pulse.desktop" "$data_home/applications/tst-pulse.desktop" <<'PY'
from pathlib import Path
from shlex import quote
import sys

launcher, target, template, desktop = map(Path, sys.argv[1:])
script = "#!/bin/sh\n"
script += f"export PATH={quote(str(launcher.parent))}:$PATH\n"
script += f"cd {quote(str(target / 'app'))} || exit 1\n"
script += f"exec {quote(str(target / 'venv/bin/python'))} -m tst_pulse \"$@\"\n"
launcher.write_text(script, encoding="utf-8")
launcher.chmod(0o700)
escaped = str(launcher).replace("%", "%%")
for char in ('\\', '"', chr(36), chr(96)):
    escaped = escaped.replace(char, "\\" + char)
escaped = escaped.replace("\\", "\\\\")
desktop.write_text(template.read_text(encoding="utf-8").replace("@EXEC@", f'"{escaped}"'), encoding="utf-8")
desktop.chmod(0o644)
PY

install -m 644 "$source_dir/tst_pulse/ui/tst-pulse.svg" "$data_home/icons/hicolor/scalable/apps/tst-pulse.svg"
if command -v kbuildsycoca6 >/dev/null 2>&1; then
    kbuildsycoca6 --noincremental >/dev/null 2>&1 || true
fi
printf 'Installed TST Pulse %s\n%s\n%s\n' "$(cat "$source_dir/VERSION")" "$launcher" "$data_home/applications/tst-pulse.desktop"
