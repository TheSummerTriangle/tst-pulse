from dataclasses import dataclass
from datetime import datetime
import math

POLL = 300
COOLDOWN = 30
FRESH_FOR = 330


class ProviderError(Exception):
    def __init__(self, code, message, retry_after=0):
        super().__init__(message)
        self.code = code
        self.retry_after = retry_after


@dataclass(frozen=True)
class Usage:
    name: str
    used: float | None
    reset_at: float | None


UNITS = ("usd", "cny", "credits", "tokens", "requests")
METRIC_KINDS = ("spend", "balance", "budget", "count")


@dataclass(frozen=True)
class Metric:
    name: str
    value: float | None
    unit: str
    kind: str
    reset_at: float | None = None
    consumed: float | None = None
    capacity: float | None = None


@dataclass(frozen=True)
class Snapshot:
    windows: list[Usage]
    account: str | None = None
    metrics: tuple[Metric, ...] = ()
    available: bool | None = None


def amount(value, *, signed=False):
    if type(value) in (float, int) and (-1e15 if signed else 0) <= value <= 1e15:
        return value
    return None


def metric_text(value, unit):
    if value is None:
        return "—"
    if unit == "usd":
        if value < 0:
            return f"-${abs(value):,.2f}" if value <= -0.01 else ">-$0.01"
        return f"${value:,.2f}" if value >= 0.01 or value == 0 else "<$0.01"
    if unit == "cny":
        return f"¥{value:,.2f}"
    suffix = {"tokens": "tok", "requests": "req", "credits": "cr"}[unit]
    return f"{value:,.2f}".rstrip("0").rstrip(".") + " " + suffix


def percentage(value):
    if type(value) in (float, int) and 0 <= value <= 100:
        return value
    return None


def consumed_percent(used, capacity):
    return 100 * min(used, capacity) / capacity if used is not None and capacity else None


def timestamp(value):
    if isinstance(value, str):
        try:
            date = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
            value = date.timestamp() if date.tzinfo else None
        except (ValueError, OverflowError, OSError):
            return None
    if type(value) in (int, float) and 0 < value < 253402300799:
        return value
    return None


def countdown(reset_at, now):
    if reset_at is None:
        return "—"
    seconds = math.ceil(reset_at - now)
    if seconds <= 0:
        return "Reset due"
    if seconds >= 86400:
        return f"{seconds // 86400}d {seconds % 86400 // 3600:02}h"
    if seconds >= 3600:
        return f"{seconds // 3600}h {seconds % 3600 // 60:02}m"
    return f"{seconds // 60}m {seconds % 60:02}s"


def latest_update(views):
    value = max((row["last_success"] for row in views if row["last_success"]), default=None)
    if value:
        return datetime.fromisoformat(value).astimezone().strftime("%H:%M:%S")
    return "—"


def label(view, colors):
    health = view["health"]
    if health in ("Exhausted", "Disconnected"):
        return health, colors["red"]
    if health in ("Approaching limit", "Reset soon"):
        return health, colors["yellow"]
    if view["refreshing"]:
        return "Refreshing", colors["blue"]
    if view["connection"] == "manual" and view["freshness"] == "live":
        return "Snapshot", colors["blue"]
    name, tone = {
        "live": ("Live", "green"),
        "stale": ("Stale", "yellow"),
        "unavailable": ("Unavailable", "red"),
        "demo": ("Available", "green") if health == "Available" else ("Usage reported", "blue"),
    }[view["freshness"]]
    return name, colors[tone]
