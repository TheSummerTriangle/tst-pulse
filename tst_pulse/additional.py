"""Documented billing endpoints and an opt-in local aggregate source."""
from datetime import datetime, timedelta, timezone
import time
import re

from . import credentials, http, opencode, storage
from .model import Metric, ProviderError, Snapshot, Usage, amount, consumed_percent

OPENROUTER_KEY = "https://openrouter.ai/api/v1/key"
OPENROUTER_CREDITS = "https://openrouter.ai/api/v1/credits"
OPENROUTER_FREE_WINDOW = "Daily free requests"
OPENROUTER_ALLOWANCE = "Daily free allowance"
OPENROUTER_SPEND = "Daily key spending"
OPENROUTER_BALANCE = "Credits available"
GITHUB = "https://api.github.com"
GITHUB_HEADERS = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2026-03-10"}


def payload_data(payload):
    data = payload.get("data")
    if not isinstance(data, dict):
        raise ProviderError("parse_error", "The billing response had no usable summary.")
    return data


def next_utc_midnight(now=None):
    """Return the next 00:00 UTC, when OpenRouter resets free-model daily requests."""
    current = now if now is not None else datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    current = current.astimezone(timezone.utc)
    return (current + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)


def openrouter_key(settings, *, management=False):
    if management:
        key = credentials.management_key(settings)
        if not key:
            raise ProviderError("missing_credentials", "Add an OpenRouter Management API key in Settings.")
        if not http.valid_key(key):
            raise ProviderError("invalid_credentials", "The configured management key has an invalid format.")
        return key
    key = http.environment_key("OPENROUTER_API_KEY", settings)
    discovery = not settings.get("_account_alias")
    if not key and discovery:
        key = opencode.saved_openrouter_key()
    if not key:
        hint = "Set the account-specific key." if settings.get("_account_alias") else (
            "Connect OpenRouter in OpenCode or set OPENROUTER_API_KEY.")
        raise ProviderError("missing_credentials", hint)
    if not http.valid_key(key):
        raise ProviderError("invalid_credentials", "The configured OpenRouter key has an invalid format.")
    return key


def openrouter(settings):
    data = payload_data(http.get(
        OPENROUTER_KEY, openrouter_key(settings), "OpenRouter", rejected_key_code="invalid_credentials",
        auth_hint="Check that the regular API key is valid and authorized.",
    ))
    if data.get("is_management_key") is True or data.get("is_provisioning_key") is True:
        raise ProviderError("forbidden", "OpenRouter usage requires a regular API key.")
    quota = data.get("free_model_daily_requests")
    limit, remaining, used = (
        tuple(amount(quota.get(field)) for field in ("limit", "remaining", "used"))
        if isinstance(quota, dict) else (None, None, None)
    )
    if used is None and limit is not None and remaining is not None and remaining <= limit:
        used = limit - remaining
    used_percent = consumed_percent(used, limit)
    reset_at = next_utc_midnight().timestamp()
    metrics = [Metric(OPENROUTER_ALLOWANCE, limit, "requests", "count", consumed=used)]
    daily = amount(data.get("usage_daily"))
    if daily is not None:
        metrics.append(Metric(OPENROUTER_SPEND, daily, "usd", "spend"))
    return Snapshot([Usage(OPENROUTER_FREE_WINDOW, used_percent, reset_at)], metrics=tuple(metrics))


def openrouter_credits_with_key(key):
    if not http.valid_key(key):
        raise ProviderError("invalid_credentials", "The management API key has an invalid format.")
    data = payload_data(http.get(
        OPENROUTER_CREDITS, key, "OpenRouter credits",
        rejected_key_code="invalid_credentials", auth_hint="Check that the management key is valid and authorized.",
    ))
    purchased, used = amount(data.get("total_credits")), amount(data.get("total_usage"))
    balance = purchased - used if purchased is not None and used is not None else None
    return Snapshot([], metrics=(Metric(OPENROUTER_BALANCE, balance, "usd", "balance",
                                        consumed=used, capacity=purchased),))


def openrouter_credits(settings):
    return openrouter_credits_with_key(openrouter_key(settings, management=True))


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
