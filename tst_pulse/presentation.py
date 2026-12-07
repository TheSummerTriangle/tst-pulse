"""UI preferences and deliberately narrow exports."""
import os
from pathlib import Path
import tempfile

from .additional import OPENROUTER_ALLOWANCE, OPENROUTER_BALANCE, OPENROUTER_FREE_WINDOW, OPENROUTER_SPEND
from .model import consumed_percent, label, latest_update, metric_text
from .providers import definition, identity
from .theme import PALETTES, meter_tone, palette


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


def remaining_row(row, name, used, detail):
    remaining = None if used is None else 100 - used
    return row | {
        "name": name, "used": used, "fill": used, "remaining": remaining,
        "display": "—" if remaining is None else f"{remaining:.0f}%",
        "detail": "\n".join(detail), "shows_remaining": True,
    }


def openrouter_rows(regular, credits, colors):
    rows = []
    if regular:
        daily = next(row for row in regular["windows"] if row["name"] == OPENROUTER_FREE_WINDOW)
        metrics = {row["name"]: row for row in regular["metrics"] if row["value"] is not None}
        allowance, spending = metrics.get(OPENROUTER_ALLOWANCE), metrics.get(OPENROUTER_SPEND)
        detail = []
        used = daily["used"]
        if allowance:
            consumed = allowance.get("consumed")
            if consumed is not None:
                detail.append(f'{metric_text(consumed, "requests")} used of {allowance["display"]}')
            else:
                detail.append(f'Daily allowance {allowance["display"]}')
            if allowance["value"] == 0:
                used = None
        if spending:
            detail.append(f'Daily key spending {spending["display"]}')
        rows.append(remaining_row(daily, "Daily", used, detail))
    if credits:
        balance = next((row for row in credits["metrics"] if row["name"] == OPENROUTER_BALANCE
                        and row["freshness"] in ("live", "demo")), None)
        if balance and balance.get("consumed") is not None and balance.get("capacity") is not None:
            used = consumed_percent(balance["consumed"], balance["capacity"])
            detail = [
                f'{metric_text(balance["consumed"], "usd")} used of {metric_text(balance["capacity"], "usd")}',
                f'Credit balance {balance["display"]}',
            ]
            rows.append(remaining_row(balance | {"color": colors[meter_tone(used)]}, "Credits", used, detail))
    return rows


def provider_cards(views, colors):
    by_id = {view["id"]: view for view in views}
    for view in views:
        provider_id, _, alias = view["id"].partition(":")
        suffix = f":{alias}" if alias else ""
        if provider_id == "openrouter":
            credits = by_id.get("router-credits" + suffix)
            details = [OPENROUTER_STATUS.get(view["connection"], "")]
            if credits and (error := OPENROUTER_STATUS.get(credits["connection"])):
                details.append(f"Credits: {error}")
            yield view | {"windows": openrouter_rows(view, credits, colors), "metrics": [],
                          "connection_detail": "\n".join(filter(None, details))}
        elif provider_id == "router-credits":
            if "openrouter" + suffix in by_id:
                continue
            yield view | {"windows": openrouter_rows(None, view, colors), "metrics": [],
                          "connection_detail": OPENROUTER_STATUS.get(view["connection"], "")}
        else:
            yield view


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
    fields = ("name", "used", "remaining", "display", "reset_at", "countdown", "color", "fill", "freshness", "estimate",
              "detail", "shows_remaining")
    colors = palette(engine.settings)
    tones = {color: tone for tone, color in colors.items()}
    providers = []
    for view in provider_cards(views, colors):
        rows = [{key: row[key] for key in fields if key in row} | {"tone": tones[row["color"]]}
                for row in view["windows"] + view["metrics"]]
        status, status_color = label(view, colors)
        providers.append({
            "name": view["name"], "health": view["health"], "freshness": view["freshness"],
            "accent": view["accent"], "accent_tone": definition(view["id"]).accent, "price": view["price"],
            "status": status, "status_color": status_color, "status_tone": tones[status_color],
            "connection_detail": view.get("connection_detail", ""),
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
