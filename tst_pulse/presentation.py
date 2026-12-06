"""UI preferences and deliberately narrow exports."""
import os
from pathlib import Path
import tempfile

from .providers import identity
from .theme import palette


def export(engine, *, diagnostics=False):
    views = engine.views(forecasts=False)
    if diagnostics:
        from . import __version__
        return {"version": __version__, "providers": [
            {"provider": identity(view["id"]), "connection": view["connection"],
             "freshness": view["freshness"], "verification": view["verification"]}
            for view in views
        ]}
    fields = ("name", "used", "remaining", "display", "reset_at", "countdown", "color", "fill", "freshness", "estimate")
    return {"demo": engine.demo, "colors": palette(engine.settings), "paused": bool(engine.settings.get("paused")), "providers": [
        {"name": view["name"], "health": view["health"], "freshness": view["freshness"], "accent": view["accent"],
         "note": " · ".join(view["unavailable_metrics"]),
         "rows": [{key: row[key] for key in fields if key in row}
                  for row in view["windows"] + view["metrics"]]}
        for view in views
    ]}


def autostart_path():
    from .storage import xdg
    return xdg("XDG_CONFIG_HOME", "~/.config") / "autostart" / "tst-pulse.desktop"


def set_autostart(enabled):
    path = autostart_path()
    if not enabled:
        path.unlink(missing_ok=True)
        return
    launcher = Path.home() / ".local/bin/tst-pulse"
    if not launcher.is_file():
        raise OSError("Install the launcher first")
    command = str(launcher).replace("%", "%%")
    command = "".join("\\" + char if char in '\\"$`' else char for char in command)
    command = command.replace("\\", "\\\\")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write(f'[Desktop Entry]\nType=Application\nName=TST Pulse\nExec="{command}" --tray\nTerminal=false\n')
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)
