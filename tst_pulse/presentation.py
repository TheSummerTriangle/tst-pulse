"""UI preferences and deliberately narrow exports."""
import os
from pathlib import Path
import tempfile

from .additional import OPENROUTER_ALLOWANCE, OPENROUTER_FREE_WINDOW, OPENROUTER_SPEND
from .model import label, latest_update
from .providers import definition, identity
from .theme import PALETTES, palette


OPENROUTER_STATUS = {
    "missing_credentials": "OpenRouter key missing",
    "invalid_credentials": "OpenRouter key invalid",
    "forbidden": "Insufficient OpenRouter key permissions",
    "store_permissions": "OpenCode credential store is not private",
    "network_error": "Could not reach OpenRouter",
    "timeout": "OpenRouter request timed out",
    "rate_limited": "OpenRouter rate limit reached",
    "api_error": "OpenRouter request failed",
    "parse_error": "OpenRouter returned incomplete or invalid data",
}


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
        provider_id = identity(view["id"])
        rows = [{key: row[key] for key in fields if key in row} | {"tone": tones[row["color"]]}
                for row in view["windows"] + view["metrics"]]
        if provider_id == "openrouter":
            allowance = next((row for row in view["metrics"] if row["name"] == OPENROUTER_ALLOWANCE), None)
            rows = [row for row in rows if row["name"] != OPENROUTER_ALLOWANCE]
            for row in rows:
                if row["name"] == OPENROUTER_FREE_WINDOW:
                    row.update(name="Requests", reset_period="Daily")
                    if allowance and allowance["value"] is not None:
                        row["detail"] = f'Daily allowance: {allowance["display"]}'
                elif row["name"] == OPENROUTER_SPEND:
                    row["name"] = "Spending"
        status, status_color = label(view, colors)
        providers.append({
            "name": view["name"], "health": view["health"], "freshness": view["freshness"],
            "accent": view["accent"], "accent_tone": definition(view["id"]).accent, "price": view["price"],
            "status": status, "status_color": status_color, "status_tone": tones[status_color],
            "connection_detail": OPENROUTER_STATUS.get(view["connection"], "")
            if provider_id in ("openrouter", "router-credits") else "",
            "rows": rows,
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
