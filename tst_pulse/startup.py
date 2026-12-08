import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from . import storage


def autostart_path():
    return storage.xdg("XDG_CONFIG_HOME", "~/.config") / "autostart" / "tst-pulse.desktop"


def autostart_enabled():
    try:
        return "Hidden=true" not in autostart_path().read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return False


def set_autostart(enabled, *, default=False):
    path = autostart_path()
    launcher = Path.home() / ".local/bin/tst-pulse"
    command = str(launcher).replace("%", "%%")
    command = "".join("\\" + char if char in '\\"$`' else char for char in command)
    command = command.replace("\\", "\\\\")
    header = "[Desktop Entry]\nType=Application\nName=TST Pulse\n"
    legacy = header + f'Exec="{command}" --tray\nTerminal=false\n'
    manual = header + f"Exec={launcher} --tray\nTerminal=false\n"
    entry = legacy + "StartupNotify=false\n"
    disabled = entry + "Hidden=true\n"

    with storage.lock(storage.config_path().parent / "autostart.lock"):
        if path.is_symlink():
            raise OSError(f"Custom autostart entry at {path}")
        try:
            current = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            current = None
        except UnicodeError as error:
            raise OSError(f"Custom autostart entry at {path}") from error
        if default and current is not None and "Hidden=true" in current.splitlines():
            return False
        if current is not None:
            # Recognize equivalent hand-written entries without replacing custom keys.
            lines = current.splitlines()
            if not lines or lines[0] != "[Desktop Entry]" or sorted(lines[1:]) not in (
                sorted(candidate.splitlines()[1:])
                for candidate in (legacy, manual, manual + "StartupNotify=false\n", entry, disabled)
            ):
                raise OSError(f"Custom autostart entry at {path}")
        if enabled and not os.access(launcher, os.X_OK):
            raise OSError("Run ./install.sh to install the TST Pulse launcher first.")
        desired = entry if enabled else disabled
        if current != desired:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, temporary = tempfile.mkstemp(dir=path.parent)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as file:
                    file.write(desired)
                os.replace(temporary, path)
            finally:
                Path(temporary).unlink(missing_ok=True)
        return enabled


def setup_widget_monitor():
    if not set_autostart(True, default=True):
        return
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return
    launcher = Path.home() / ".local/bin/tst-pulse"
    unit = "tst-pulse-monitor.service"
    if shutil.which("systemctl"):
        systemctl = ["systemctl", "--user"]
        result = subprocess.run(
            [*systemctl, "show", unit, "-p", "ActiveState", "-p", "Transient", "-p", "ExecStart"],
            capture_output=True, text=True, timeout=5,
        )
        properties = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
        if properties.get("ActiveState") in ("active", "activating", "reloading", "deactivating"):
            expected = f"{{ path={launcher} ; argv[]={launcher} --tray ;"
            if properties.get("Transient") != "yes" or not properties.get("ExecStart", "").startswith(expected):
                raise OSError(f"Custom user service {unit} is running. Review it before starting the widget monitor.")
            subprocess.run([*systemctl, "stop", unit], check=True, timeout=45)
    subprocess.Popen([str(launcher), "--tray"], start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
