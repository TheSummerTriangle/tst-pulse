"""Provider declarations and ordered, enabled configuration."""
from collections.abc import Callable
from dataclasses import dataclass
import re

from . import additional, antigravity, codex, http, opencode
from .model import COOLDOWN, POLL, Snapshot


@dataclass(frozen=True)
class Provider:
    name: str
    source: str
    kind: str
    authentication: str
    fetch: Callable[[dict], Snapshot] | None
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
    "claude": Provider("Claude Code", "Manual Claude /usage snapshot", "subscription", "Enter readings from /usage",
                       None, windows=("Five-hour", "Weekly"), price=20, accent="peach",
                       cli="claude", transport="Manual entry", verification="manual snapshot"),
    "go": Provider("OpenCode Go", "OpenCode Go usage API", "subscription", "Existing OpenCode Go key",
                   opencode.fetch, windows=("Five-hour", "Weekly", "Monthly"), price=10, accent="green", cli="opencode",
                   unavailable_metrics=("Free-model quota",)),
    "antigravity": Provider("Google Antigravity", "Antigravity CLI model quotas", "subscription",
                           "Sign in using Antigravity CLI 1.5.22 or later", antigravity.fetch,
                           accent="teal", cli="agy", transport="CLI quota read",
                           verification="fixture tested · live pending"),
    "openrouter": Provider("OpenRouter", "OpenRouter key API", "metered", "OpenCode or OPENROUTER_API_KEY",
                           additional.openrouter, windows=(additional.OPENROUTER_FREE_WINDOW,),
                           metrics=((additional.OPENROUTER_ALLOWANCE, "requests", "count"),)),
    "router-credits": Provider("OpenRouter Credits", "OpenRouter credits API", "prepaid", "Optional OPENROUTER_MANAGEMENT_KEY",
                               additional.openrouter_credits, metrics=((additional.OPENROUTER_BALANCE, "usd", "balance"),),
                               verification="fixture tested · live pending"),
    "copilot": Provider("GitHub Copilot", "GitHub personal Copilot billing", "metered",
                        "TST_PULSE_COPILOT_TOKEN · Plan: read", additional.copilot,
                        metrics=(("AI credits used", "credits", "count"), ("Monthly billed usage", "usd", "spend")),
                        accent="mauve", poll=900, cli="gh", verification="fixture tested · live pending"),
    "deepseek": Provider("DeepSeek API", "DeepSeek balance API", "prepaid", "DEEPSEEK_API_KEY",
                         additional.deepseek, metrics=(("Balance · USD", "usd", "balance"),),
                         verification="fixture tested · live pending"),
    "local": Provider("Local Inference", "Local aggregate counters", "local", "Local state file", additional.local_usage,
                      metrics=(("Input tokens", "tokens", "count"), ("Output tokens", "tokens", "count"),
                               ("Requests", "requests", "count")), accent="teal", transport="Local file",
                      verification="fixture verified"),
}
MULTI_ACCOUNT = {"openrouter", "router-credits", "copilot", "deepseek"}


def identity(key):
    return key.partition(":")[0]


def valid_id(key):
    if not isinstance(key, str):
        return False
    base, separator, alias = key.partition(":")
    return base in PROVIDERS and (not separator or (
        base in MULTI_ACCOUNT and bool(re.fullmatch(r"[a-z][a-z0-9-]{0,23}", alias))
    ))


def definition(key):
    return PROVIDERS[identity(key)]


DEFAULTS = ("codex", "claude", "go")
DEFERRED_CLIS = {"Gemini CLI": "gemini"}


def configured(settings, *, include_optional=True):
    stored = settings.get("providers")
    if isinstance(stored, list):
        records = {}
        for row in stored:
            if isinstance(row, dict) and valid_id(row.get("id")):
                records.setdefault(row["id"], {"id": row["id"], "enabled": row.get("enabled") is True})
    else:
        records = {key: {"id": key, "enabled": True} for key in DEFAULTS}
    if include_optional:
        for key, row in tuple(records.items()):
            if identity(key) == "openrouter" and row["enabled"] and has_management_key(key):
                credits = "router-credits" + key[len("openrouter"):]
                records.setdefault(credits, {"id": credits, "enabled": True})
    return list(records.values())


def has_management_key(key):
    return bool(http.environment_key("OPENROUTER_MANAGEMENT_KEY", {"_account_alias": key.partition(":")[2]}))


def enabled_providers(settings):
    return [row["id"] for row in configured(settings)
            if row["enabled"] and (identity(row["id"]) != "router-credits" or has_management_key(row["id"]))]


def changed_providers(settings, action, key):
    entries = configured(settings, include_optional=False)
    index = next((i for i, row in enumerate(entries) if row["id"] == key), None)
    if index is None and identity(key) == "router-credits":
        optional = next((row for row in configured(settings) if row["id"] == key), None)
        if optional is not None:
            index = len(entries)
            entries.append(optional)
    if action == "add" and index is None and valid_id(key):
        entries.append({"id": key, "enabled": True})
    elif index is not None:
        if action == "remove" and identity(key) == "router-credits":
            regular = "openrouter" + key[len("router-credits"):]
            entries.pop(index)
            # An explicit opt-out is needed when the regular card would add credits again.
            if any(row["id"] == regular and row["enabled"] for row in entries):
                entries.insert(index, {"id": key, "enabled": False})
        elif action == "remove":
            entries.pop(index)
        elif action in ("enable", "disable"):
            entries[index]["enabled"] = action == "enable"
        elif action in ("up", "down"):
            target = index + (-1 if action == "up" else 1)
            if 0 <= target < len(entries):
                entries[index], entries[target] = entries[target], entries[index]
    return entries
