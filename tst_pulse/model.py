from dataclasses import dataclass
from datetime import datetime
import math

POLL = 300
COOLDOWN = 30
FRESH_FOR = 330


@dataclass(frozen=True)
class Provider:
    name: str
    source: str
    windows: tuple[str, ...]
    price: int
    accent: str


PROVIDERS = {
    "codex": Provider("Codex", "Codex app-server · ChatGPT", ("Five-hour", "Weekly"), 20, "#89b4fa"),
    "claude": Provider("Claude Code", "Claude Code /usage", ("Five-hour", "Weekly"), 20, "#fab387"),
    "go": Provider("OpenCode Go", "OpenCode Go usage API", ("Five-hour", "Weekly", "Monthly"), 10, "#a6e3a1"),
}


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


@dataclass(frozen=True)
class Snapshot:
    windows: list[Usage]
    account: str | None = None


def percentage(value):
    if type(value) in (float, int) and 0 <= value <= 100:
        return value
    return None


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


def usage_color(value):
    if value is None:
        return "#6c7086"
    if value >= 95:
        return "#f38ba8"
    if value >= 80:
        return "#fab387"
    if value >= 65:
        return "#f9e2af"
    return "#a6e3a1"


def latest_update(views):
    value = max((row["last_success"] for row in views if row["last_success"]), default=None)
    if value:
        return datetime.fromisoformat(value).astimezone().strftime("%H:%M:%S")
    return "—"


def label(view):
    if view["refreshing"]:
        return "Refreshing", "#89b4fa"
    return {
        "live": ("Live", "#a6e3a1"),
        "stale": ("Stale", "#f9e2af"),
        "unavailable": ("Unavailable", "#f38ba8"),
        "demo": ("Demo", "#89b4fa"),
    }[view["freshness"]]
