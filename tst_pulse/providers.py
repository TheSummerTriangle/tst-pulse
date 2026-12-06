"""Provider declarations and ordered, enabled configuration."""
from collections.abc import Callable
from dataclasses import dataclass

from . import additional, claude, codex, opencode
from .model import COOLDOWN, POLL, Snapshot


@dataclass(frozen=True)
class Provider:
    name: str
    source: str
    kind: str
    authentication: str
    fetch: Callable[[dict], Snapshot]
    windows: tuple[str, ...] = ()
    metrics: tuple[tuple[str, str, str], ...] = ()
    price: int | None = None
    accent: str = "blue"
    cli: str | None = None
    poll: int = POLL
    cooldown: int = COOLDOWN
    transport: str = "HTTPS GET"
    verification: str = "live verified"
    unavailable_metrics: tuple[str, ...] = ()


PROVIDERS = {
    "codex": Provider("Codex", "Codex app-server · ChatGPT", "subscription", "ChatGPT login in Codex",
                      codex.fetch, windows=("Five-hour", "Weekly"), price=20, cli="codex", transport="CLI stdio"),
    "claude": Provider("Claude Code", "Claude Code /usage", "subscription", "Personal Claude login and trusted workspace",
                       claude.fetch, windows=("Five-hour", "Weekly"), price=20, accent="peach",
                       cli="claude", transport="CLI PTY"),
    "go": Provider("OpenCode Go", "OpenCode Go usage API", "subscription", "Existing OpenCode Go key",
                   opencode.fetch, windows=("Five-hour", "Weekly", "Monthly"), price=10, accent="green", cli="opencode",
                   unavailable_metrics=("Free-model quota",)),
    "openrouter": Provider("OpenRouter", "OpenRouter key API", "metered", "OPENROUTER_API_KEY", additional.openrouter,
                           metrics=(("Monthly key usage", "usd", "spend"), ("Key budget left", "usd", "budget")),
                           verification="live verification pending"),
    "router-credits": Provider("OpenRouter Credits", "OpenRouter credits API", "prepaid", "OPENROUTER_MANAGEMENT_KEY",
                               additional.openrouter_credits, metrics=(("Credits available", "usd", "balance"),),
                               verification="live verification pending"),
    "copilot": Provider("GitHub Copilot", "GitHub personal Copilot billing", "metered",
                        "TST_PULSE_COPILOT_TOKEN · Plan: read", additional.copilot,
                        metrics=(("AI credits used", "credits", "count"), ("Monthly billed usage", "usd", "spend")),
                        accent="mauve", poll=900, cli="gh", verification="live verification pending"),
    "local": Provider("Local Inference", "Local aggregate counters", "local", "Local state file", additional.local_usage,
                      metrics=(("Input tokens", "tokens", "count"), ("Output tokens", "tokens", "count"),
                               ("Requests", "requests", "count")), accent="teal", transport="Local file",
                      verification="fixture verified"),
}
DEFAULTS = ("codex", "claude", "go")
DEFERRED_CLIS = {"Gemini CLI": "gemini"}


def configured(settings):
    stored = settings.get("providers")
    if not isinstance(stored, list):
        return [{"id": key, "enabled": True} for key in DEFAULTS]
    records = {}
    for row in stored:
        if isinstance(row, dict) and isinstance(row.get("id"), str) and row["id"] in PROVIDERS:
            records.setdefault(row["id"], {"id": row["id"], "enabled": row.get("enabled") is True})
    return list(records.values())


def changed_providers(settings, action, key):
    entries = configured(settings)
    index = next((i for i, row in enumerate(entries) if row["id"] == key), None)
    if action == "add" and index is None and key in PROVIDERS:
        entries.append({"id": key, "enabled": True})
    elif index is not None:
        if action == "remove":
            entries.pop(index)
        elif action in ("enable", "disable"):
            entries[index]["enabled"] = action == "enable"
        elif action in ("up", "down"):
            target = index + (-1 if action == "up" else 1)
            if 0 <= target < len(entries):
                entries[index], entries[target] = entries[target], entries[index]
    return entries
