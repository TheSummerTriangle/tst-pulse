from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timezone
import sqlite3
import time

from . import storage
from .additional import OPENROUTER_ALLOWANCE, OPENROUTER_FREE_WINDOW, OPENROUTER_SPEND
from .history import History, history_path, retention
from .model import METRIC_KINDS, UNITS, ProviderError, amount, countdown, metric_text, percentage, timestamp
from .providers import DEFAULTS, PROVIDERS, changed_providers, definition, enabled_providers, identity, valid_id
from .intelligence import assess, forecast, recommend
from .theme import meter_tone, palette

FETCHERS = {key: provider.fetch for key, provider in PROVIDERS.items()}
DEMO_NOW = 1_735_732_800
STATE_VERSION = 2


def iso(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat() if value else None


def due(state, manual, key="codex"):
    attempted = timestamp(state.get("attempted_at")) or 0
    if identity(key) == "openrouter" and state.get("error_code") == "not_authenticated":
        return 0
    if attempted > time.time() + 60 and state.get("error_code") != "rate_limited":
        return 0
    if state.get("error_code"):
        return timestamp(state.get("retry_at")) or 0
    provider = definition(key)
    return attempted + (provider.cooldown if manual else provider.poll)


def measurements(state, section):
    data = state.get(section)
    return {name: row for name, row in data.items() if isinstance(row, dict)} if isinstance(data, dict) else {}


def refresh_provider(key, root, manual, settings, history=None, config=None, force=False):
    path = root / f"{key}.json"
    provider = definition(key)
    with storage.lock(root / f"{key}.lock", blocking=False) as acquired:
        if not acquired:
            return
        if config is not None:
            settings = storage.read(config)
            if key not in enabled_providers(settings):
                return
        state = storage.read(path)
        if settings.get("paused") or (key == "claude" and not settings.get("claude_native_private")):
            return
        if not force and time.time() < due(state, manual, key):
            return
        attempted_at = time.time()
        try:
            snapshot = FETCHERS[identity(key)](settings | {"_account_alias": key.partition(":")[2]})
            if not (any(row.used is not None for row in snapshot.windows)
                    or any(row.value is not None for row in snapshot.metrics)):
                raise ProviderError("parse_error", "The provider returned no readable usage measurements.")
        except ProviderError as error:
            code, message, retry = error.code, str(error), error.retry_after
        except OSError:
            code, message, retry = "connection_error", "The provider connection could not be opened.", 0
        else:
            now = time.time()
            previous = measurements(state, "windows")
            windows = {name: row for name, row in previous.items() if name in provider.windows}
            metrics = {}
            for row in snapshot.windows:
                if row.used is not None:
                    windows[row.name] = {"used": row.used, "reset_at": row.reset_at, "updated_at": now}
                elif row.name in previous and percentage(previous[row.name].get("used")) is not None:
                    windows[row.name] = previous[row.name]
                else:
                    windows[row.name] = {"reset_at": row.reset_at}
            old_metrics = measurements(state, "metrics")
            for row in snapshot.metrics:
                saved = old_metrics.get(row.name, {})
                if (row.value is None and saved.get("unit") == row.unit
                        and amount(saved.get("value"), signed=row.kind == "balance") is not None):
                    metrics[row.name] = saved
                else:
                    metrics[row.name] = {
                        "value": row.value, "unit": row.unit, "kind": row.kind, "reset_at": row.reset_at,
                        "updated_at": now if row.value is not None else None,
                    }
                    for field in ("consumed", "capacity"):
                        value = getattr(row, field)
                        if value is not None:
                            metrics[row.name][field] = value
            state = {"version": STATE_VERSION, "attempted_at": attempted_at, "updated_at": now, "windows": windows,
                     "metrics": metrics, "account": snapshot.account, "available": snapshot.available,
                     "reported": [row.name for row in snapshot.windows if row.used is not None]
                     + [row.name for row in snapshot.metrics if row.value is not None]}
            storage.write(path, state)
            if history:
                policy = storage.read(config) if config is not None else settings
                if key not in enabled_providers(policy):
                    return
                try:
                    history.record(key, snapshot, now, retention(policy), policy.get("notifications", True) is True)
                except (OSError, sqlite3.Error):
                    return "Local history could not be updated."
            return
        old_failures = state.get("failures")
        failures = min(10, old_failures + 1) if type(old_failures) is int and old_failures > 0 else 1
        backoff = min(3600, provider.poll * 2 ** (failures - 1))
        state.update(version=STATE_VERSION, attempted_at=attempted_at, error_code=code, error=message, failures=failures,
                     retry_at=time.time() + max(backoff, retry))
        storage.write(path, state)


def demo_states():
    samples = {"codex": (54, 44), "claude": (31, 78, 66), "go": (47, 100, 50)}
    states = {}
    for key, values in samples.items():
        names = PROVIDERS[key].windows + (("Weekly · Sonnet",) if key == "claude" else ())
        windows = {name: {"used": value, "reset_at": DEMO_NOW + seconds, "updated_at": DEMO_NOW}
                   for name, value, seconds in zip(names, values, (10980, 311500, 396000 if key == "claude" else 1155600))}
        states[key] = {"updated_at": DEMO_NOW, "windows": windows, "reported": list(windows),
                       "account": {"codex": "ChatGPT Plus", "claude": "Pro", "go": "Go"}[key]}
    return states


def provider_view(key, state, now, price, *, demo=False, refreshing=False, colors=None):
    provider = definition(key)
    colors = colors or palette({})
    successful = timestamp(state.get("updated_at"))
    error_code = state.get("error_code")
    error = state.get("error")
    source = "Demo data" if demo else provider.source
    reported = state.get("reported") if isinstance(state.get("reported"), list) else []
    connection = "demo" if demo else state.get("connection") or error_code or ("connected" if successful else "unchecked")

    def fields(name, row, value):
        update = timestamp(row.get("updated_at"))
        reset = timestamp(row.get("reset_at"))
        if value is None or update is None:
            freshness = "unavailable"
        elif demo:
            freshness = "demo"
        elif error_code or name not in reported or now - update >= (1800 if connection == "manual" else provider.poll + 30) or now < update - 60 or (reset and reset <= now):
            freshness = "stale"
        else:
            freshness = "live"
        return {
            "name": name, "provider": provider.name, "reset_at": iso(reset), "countdown": countdown(reset, now),
            "last_success": iso(update), "freshness": freshness, "connection": connection, "source": source, "error": error,
        }

    windows = []
    data = measurements(state, "windows")
    for name in dict.fromkeys((*provider.windows, *data)):
        row = data.get(name, {})
        used = percentage(row.get("used"))
        display = fields(name, row, used)
        windows.append(display | {
            "used": used, "remaining": None if used is None else 100 - used, "unit": "percent",
            "value": used, "display": f"{used:g}%" if used is not None else "—",
            "color": colors["yellow" if display["freshness"] == "stale" else meter_tone(used)],
        })

    metrics = []
    data = measurements(state, "metrics")
    if identity(key) == "openrouter":
        data = {name: row for name, row in data.items() if name in (OPENROUTER_ALLOWANCE, OPENROUTER_SPEND)}
    if not data:
        data = {name: {"unit": unit, "kind": kind} for name, unit, kind in provider.metrics}
    for name, row in data.items():
        unit, kind = row.get("unit"), row.get("kind")
        if unit not in UNITS or kind not in METRIC_KINDS:
            continue
        value = amount(row.get("value"), signed=kind == "balance")
        display = fields(name, row, value)
        metrics.append(display | {"value": value, "unit": unit, "kind": kind, "display": metric_text(value, unit),
                                  "color": colors["yellow" if display["freshness"] == "stale" else "blue"]}
                       | {field: amount(row[field]) for field in ("consumed", "capacity") if field in row})

    freshness = "demo" if demo else next(
        (level for level in ("live", "stale") if any(row["freshness"] == level for row in windows + metrics)), "unavailable"
    )
    return {
        "id": key, "name": provider.name, "price": price, "accent": colors[provider.accent], "kind": provider.kind,
        "source": source, "account": state.get("account"), "freshness": freshness, "connection": connection,
        "verification": provider.verification, "error": error, "available": state.get("available"), "last_success": iso(successful),
        "refreshing": refreshing, "windows": windows, "metrics": metrics,
        "unavailable_metrics": list(provider.unavailable_metrics),
    }


def subscription_total(views):
    return round(sum(view["price"] for view in views if view["kind"] == "subscription" and view["price"] is not None), 2)


class Engine:
    def __init__(self, *, demo=False, root=None):
        self.demo = demo
        self.root = None if demo else (root or storage.cache_path())
        self.config = None if demo else storage.config_path()
        self.config_mtime = self.modified(self.config)
        self.settings = {} if demo else storage.read(self.config)
        self.history = None if demo else History(history_path() if root is None else root / "history.sqlite3")
        self.workers = None if demo else ThreadPoolExecutor(max_workers=3)
        self.pending = {}
        self.next_check = {}
        self.cached = {}
        self.storage_errors = set()
        self.history_error = ""
        self.forecast_cache = {}
        self.last_wall = time.time()
        self.last_clock = time.monotonic()
        self.demo_states = demo_states() if demo else {}

    @staticmethod
    def modified(path):
        if path is not None:
            try:
                return path.stat().st_mtime_ns
            except OSError:
                pass
        return None

    def reload(self):
        modified = self.modified(self.config)
        if not self.demo and modified != self.config_mtime:
            self.settings = storage.read(self.config)
            self.config_mtime = modified
            return True
        return False

    def configure(self, **changes):
        if self.demo:
            return
        storage.update_config(schema_version=STATE_VERSION, **changes)
        self.reload()

    def change_provider(self, action, key):
        if self.demo:
            return
        with storage.lock(self.config.with_suffix(".lock")):
            settings = storage.read(self.config)
            settings["providers"] = changed_providers(settings, action, key)
            settings["schema_version"] = STATE_VERSION
            storage.write(self.config, settings)
        self.reload()

    def enabled(self):
        return enabled_providers(self.settings)

    def clear_cache(self):
        if self.demo:
            return
        for path in self.root.glob("*.json"):
            if valid_id(path.stem):
                with storage.lock(path.with_suffix(".lock")):
                    path.unlink(missing_ok=True)
        self.configure(claude_manual=None)
        self.cached.clear()
        self.forecast_cache.clear()

    def state(self, key):
        if key == "claude" and not self.demo and not self.settings.get("claude_native_private"):
            manual = self.settings.get("claude_manual")
            return manual if isinstance(manual, dict) else {
                "error": "Open Claude Code /usage and enter a manual snapshot in Settings."
            }
        if self.demo:
            return self.demo_states[key]
        path = self.root / f"{key}.json"
        modified = self.modified(path)
        if key not in self.cached or self.cached[key][0] != modified:
            self.cached[key] = modified, storage.read(path)
        return self.cached[key][1]

    def collect(self):
        for key, future in list(self.pending.items()):
            if not future.done():
                continue
            try:
                error = future.result()
                if error:
                    self.history_error = error
            except (OSError, ValueError, TypeError, KeyError):
                self.storage_errors.add(key)
                self.next_check[key] = time.time() + definition(key).poll
            else:
                self.storage_errors.discard(key)
            del self.pending[key]

    def refresh(self, *, manual=False):
        if self.demo:
            return False
        self.reload()
        self.collect()
        now = time.time()
        monotonic = time.monotonic()
        if abs((now - self.last_wall) - (monotonic - self.last_clock)) > 60:
            self.next_check.clear()
            self.forecast_cache.clear()
        self.last_wall, self.last_clock = now, monotonic
        if self.settings.get("paused"):
            return False
        started = False
        for key in self.enabled():
            if key == "claude" and not self.settings.get("claude_native_private"):
                continue
            if key in self.pending or now < self.next_check.get(key, 0):
                continue
            if now >= due(self.state(key), manual, key):
                self.pending[key] = self.workers.submit(
                    refresh_provider, key, self.root, manual, self.settings, self.history, self.config
                )
                self.next_check[key] = now + 2
                started = True
        return started

    def refresh_key(self, key, *, manual=True, force=False):
        if self.demo:
            return False
        self.reload()
        self.collect()
        if key not in self.enabled() or key in self.pending:
            return False
        if not force and time.time() < due(self.state(key), manual, key):
            return False
        self.pending[key] = self.workers.submit(
            refresh_provider, key, self.root, manual, self.settings, self.history, self.config, force
        )
        self.next_check[key] = time.time() + 2
        return True

    def wait(self):
        wait(tuple(self.pending.values()))
        self.collect()

    def views(self, now=None, *, forecasts=True):
        now = (DEMO_NOW if self.demo else time.time()) if now is None else now
        prices = self.settings.get("prices", {})
        if not isinstance(prices, dict):
            prices = {}
        colors = palette(self.settings)
        views = []
        for key in DEFAULTS if self.demo else self.enabled():
            provider = definition(key)
            state = self.state(key)
            if key in self.storage_errors:
                state = state | {"error_code": "local_error", "error": "Could not update the local cache."}
            price = amount(prices.get(key))
            if provider.price is None or price is None or price > 9999:
                price = provider.price
            view = provider_view(key, state, now, price, demo=self.demo, colors=colors,
                                 refreshing=key in self.pending and not self.pending[key].done())
            alias = key.partition(":")[2]
            private = bool(self.settings.get("privacy"))
            if alias and not private:
                view["name"] += f" · {alias}"
            if private:
                view["account"] = None
            if key == "claude" and not self.demo and not self.settings.get("claude_native_private"):
                view.update(verification="manual snapshot", source="Manual Claude /usage snapshot")
                for row in view["windows"]:
                    row["source"] = view["source"]
            budgets = self.settings.get("budgets")
            budget = budgets.get(key) if isinstance(budgets, dict) else None
            view["health"], view["reason"] = assess(view, now, budget)
            if forecasts:
                self.add_forecasts(view, state, now)
            for row in view["windows"]:
                reset = row["reset_at"]
                if reset and self.settings.get("absolute_reset") and not self.demo:
                    row["countdown"] = datetime.fromisoformat(reset).astimezone().strftime("%m/%d %H:%M")
                row["fill"] = row["remaining"] if self.settings.get("remaining") else row["used"]
                if identity(key) == "openrouter" and row["name"] == OPENROUTER_FREE_WINDOW:
                    row["fill"] = row["used"]
                    if row["remaining"] is not None:
                        row["display"] = f'{row["remaining"]:.0f}% left'
                elif self.settings.get("remaining") and row["remaining"] is not None:
                    percent_format = ".0f" if key == "antigravity" else "g"
                    row["display"] = f'{row["remaining"]:{percent_format}}% left'
                elif key == "antigravity" and row["used"] is not None:
                    row["display"] = f'{row["used"]:.0f}%'
                if key == "antigravity" and row["name"].startswith("Weekly · "):
                    row["name"] = "Weekly"
            views.append(view)
        return views

    def add_forecasts(self, view, state, now):
        key = view["id"]
        if not self.history or not view["windows"] or view["freshness"] != "live":
            return
        updated = state.get("updated_at")
        cached = self.forecast_cache.get(key)
        if cached is None or cached[0] != updated:
            try:
                cached = (updated, self.history.forecast_points(key, now))
            except (OSError, sqlite3.Error):
                return
            self.forecast_cache[key] = cached
        for row in view["windows"]:
            if row["freshness"] != "live" or not row["reset_at"]:
                continue
            reset = datetime.fromisoformat(row["reset_at"]).timestamp()
            eta = forecast(cached[1].get(row["name"], []), row["used"], now, reset)
            if eta is not None:
                row["estimate"] = countdown(now + eta, now)

    def recommendation(self, views):
        return recommend(views, self.settings.get("preferred"))

    def save_manual(self, session, weekly, session_reset=None, weekly_reset=None):
        now = time.time()
        rows = {name: {"used": percentage(value), "updated_at": now, "reset_at": timestamp(reset)}
                for name, value, reset in (("Five-hour", session, session_reset), ("Weekly", weekly, weekly_reset))
                if percentage(value) is not None}
        self.configure(claude_manual={"connection": "manual", "updated_at": now,
                                     "windows": rows, "reported": list(rows)})

    def close(self):
        if self.workers:
            self.workers.shutdown(wait=True, cancel_futures=True)
