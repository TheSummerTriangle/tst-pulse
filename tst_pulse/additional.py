"""Documented billing endpoints and an opt-in local aggregate source."""
from datetime import datetime, timezone
import time
import re

from . import http, storage
from .model import Metric, ProviderError, Snapshot, amount

OPENROUTER_KEY = "https://openrouter.ai/api/v1/key"
OPENROUTER_CREDITS = "https://openrouter.ai/api/v1/credits"
GITHUB = "https://api.github.com"
GITHUB_HEADERS = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2026-03-10"}


def payload_data(payload):
    data = payload.get("data")
    if not isinstance(data, dict):
        raise ProviderError("parse_error", "The billing response had no usable summary.")
    return data


def openrouter(_settings):
    key = http.authorized_key("OPENROUTER_API_KEY", _settings)
    data = payload_data(http.get(OPENROUTER_KEY, key, "OpenRouter"))
    return Snapshot([], metrics=(
        Metric("Monthly key usage", amount(data.get("usage_monthly")), "usd", "spend"),
        Metric("Key budget left", amount(data.get("limit_remaining")), "usd", "budget"),
    ))


def openrouter_credits(_settings):
    key = http.authorized_key("OPENROUTER_MANAGEMENT_KEY", _settings)
    data = payload_data(http.get(OPENROUTER_CREDITS, key, "OpenRouter credits"))
    purchased, used = amount(data.get("total_credits")), amount(data.get("total_usage"))
    balance = max(0, purchased - used) if purchased is not None and used is not None else None
    return Snapshot([], metrics=(Metric("Credits available", balance, "usd", "balance"),))


def copilot_metrics(payload, *, report="ai_credit"):
    rows = payload.get("usageItems")
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ProviderError("parse_error", "GitHub Copilot returned an invalid report.")
    credits = report == "ai_credit"
    unit = "credits" if credits else "requests"
    api_unit = "ai-credits" if credits else "requests"
    relevant = [row for row in rows if row.get("unitType") == api_unit
                and row.get("product") in ("Copilot AI Credits", "Copilot")]
    if rows and not relevant:
        raise ProviderError("parse_error", "GitHub returned an unexpected Copilot billing unit.")
    def total(field):
        values = [amount(row.get(field)) for row in relevant]
        return sum(values) if all(value is not None for value in values) else None

    return (
        Metric("AI credits used" if credits else "Premium requests", total("grossQuantity"), unit, "count"),
        Metric("Monthly billed usage", total("netAmount"), "usd", "spend"),
    )


def copilot(settings):
    key = http.authorized_key("TST_PULSE_COPILOT_TOKEN", settings)
    report = "premium_request" if settings.get("copilot_report") == "premium" else "ai_credit"
    user = http.get(f"{GITHUB}/user", key, "GitHub", headers=GITHUB_HEADERS, size=32768)
    login = user.get("login")
    if not isinstance(login, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9-]{0,38}", login):
        raise ProviderError("parse_error", "GitHub did not confirm an authenticated account.")
    now = datetime.now(timezone.utc)
    query = f"year={now.year}&month={now.month}"
    url = f"{GITHUB}/users/{login}/settings/billing/{report}/usage?{query}"
    data = http.get(url, key, "GitHub Copilot", headers=GITHUB_HEADERS, size=1_048_576,
                    auth_hint="Check Plan: read and direct individual Copilot billing.")
    return Snapshot([], metrics=copilot_metrics(data, report=report))


def local_usage_path():
    return storage.xdg("XDG_STATE_HOME", "~/.local/state") / "tst-pulse" / "local-usage.json"


def local_usage(_settings):
    try:
        path = local_usage_path()
        data = storage.read_bounded(path, 4096)
        age = time.time() - path.stat().st_mtime
        if not isinstance(data, dict):
            raise ValueError
    except FileNotFoundError:
        raise ProviderError("not_configured", "Add your aggregate counters to the local-usage.json state file.") from None
    except (OSError, ValueError):
        raise ProviderError("parse_error", "The local usage file could not be read.") from None
    return Snapshot([], available=data.get("available") is True and 0 <= age <= 600, metrics=(
        Metric("Input tokens", amount(data.get("input_tokens")), "tokens", "count"),
        Metric("Output tokens", amount(data.get("output_tokens")), "tokens", "count"),
        Metric("Requests", amount(data.get("requests")), "requests", "count"),
    ))


def deepseek(_settings):
    key = http.authorized_key("DEEPSEEK_API_KEY", _settings)
    data = http.get("https://api.deepseek.com/user/balance", key, "DeepSeek")
    balances = data.get("balance_infos")
    if not isinstance(balances, list) or type(data.get("is_available")) is not bool:
        raise ProviderError("parse_error", "DeepSeek returned an invalid balance report.")
    metrics = []
    for row in balances:
        if not isinstance(row, dict) or row.get("currency") not in ("USD", "CNY"):
            continue
        try:
            value = amount(float(row["total_balance"]))
        except (ValueError, TypeError, KeyError):
            value = None
        currency = row["currency"]
        metrics.append(Metric(f"Balance · {currency}", value, currency.lower(), "balance"))
    return Snapshot([], metrics=tuple(metrics), available=data["is_available"])
