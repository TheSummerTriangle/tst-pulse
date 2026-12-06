"""UI preferences and deliberately narrow exports."""
import os
from pathlib import Path
import tempfile

from .model import label, latest_update
from .providers import definition, identity
from .theme import PALETTES, palette


def export(engine, *, diagnostics=False):
    views = engine.views(forecasts=False)
    if diagnostics:
        from . import __version__
        return {"version": __version__, "providers": [
            {"provider": identity(view["id"]), "connection": view["connection"],
             "freshness": view["freshness"], "verification": view["verification"],
             "unavailable_metrics": view["unavailable_metrics"]}
            for view in views
        ]}
    fields = ("name", "used", "remaining", "display", "reset_at", "countdown", "color", "fill", "freshness", "estimate")
    colors = palette(engine.settings)
    tones = {color: tone for tone, color in colors.items()}
    providers = []
    for view in views:
        status, status_color = label(view, colors)
        providers.append({
            "name": view["name"], "health": view["health"], "freshness": view["freshness"],
            "accent": view["accent"], "accent_tone": definition(view["id"]).accent, "price": view["price"],
            "status": status, "status_color": status_color, "status_tone": tones[status_color],
            "rows": [{key: row[key] for key in fields if key in row} | {"tone": tones[row["color"]]}
                     for row in view["windows"] + view["metrics"]],
        })
    return {
        "demo": engine.demo, "colors": colors, "palettes": PALETTES,
        "paused": bool(engine.settings.get("paused")),
        "updated": "12:00 UTC" if engine.demo else latest_update(views),
        "recommendation": engine.recommendation(views),
        "providers": providers,
    }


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
