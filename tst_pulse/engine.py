from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import time

from . import claude, codex, opencode, storage
from .model import COOLDOWN, FRESH_FOR, POLL, PROVIDERS, ProviderError, countdown, percentage, timestamp

FETCHERS = {"codex": codex.fetch, "claude": claude.fetch, "go": opencode.fetch}


def iso(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat() if value else None


def due(state, manual):
    if state.get("error_code"):
        return state.get("retry_at", 0)
    return state.get("attempted_at", 0) + (COOLDOWN if manual else POLL)


def refresh_provider(key, root, manual, settings):
    path = root / f"{key}.json"
    with storage.lock(root / f"{key}.lock", blocking=False) as acquired:
        if not acquired:
            return
        state = storage.read(path)
        if time.time() < due(state, manual):
            return
        attempted_at = time.time()
        try:
            snapshot = FETCHERS[key](settings)
            if not any(row.used is not None for row in snapshot.windows):
                raise ProviderError("parse_error", "The provider returned no readable usage percentages.")
        except ProviderError as error:
            code, message, retry = error.code, str(error), error.retry_after
        except OSError:
            code, message, retry = "connection_error", "The provider connection could not be opened.", 0
        else:
            now = time.time()
            previous = state.get("windows", {})
            windows = {name: row for name, row in previous.items() if name in PROVIDERS[key].windows}
            for row in snapshot.windows:
                if row.used is not None:
                    windows[row.name] = {"used": row.used, "reset_at": row.reset_at, "updated_at": now}
                elif row.name in previous and percentage(previous[row.name].get("used")) is not None:
                    windows[row.name] = previous[row.name]
                else:
                    windows[row.name] = {"reset_at": row.reset_at}
            state = {"attempted_at": attempted_at, "updated_at": now, "windows": windows,
                     "account": snapshot.account, "reported": [row.name for row in snapshot.windows if row.used is not None]}
            storage.write(path, state)
            return
        failures = min(10, state.get("failures", 0) + 1)
        backoff = min(3600, POLL * 2 ** (failures - 1))
        state.update(attempted_at=attempted_at, error_code=code, error=message, failures=failures,
                     retry_at=time.time() + max(backoff, retry))
        storage.write(path, state)


def demo_states(now):
    samples = {"codex": (54, 44), "claude": (31, 78, 66), "go": (47, 100, 50)}
    states = {}
    for key, values in samples.items():
        names = PROVIDERS[key].windows + (("Weekly · Sonnet",) if key == "claude" else ())
        windows = {name: {"used": value, "reset_at": now + seconds, "updated_at": now}
                   for name, value, seconds in zip(names, values, (10980, 311500, 1155600))}
        state = {"updated_at": now, "windows": windows, "reported": list(windows),
                 "account": {"codex": "ChatGPT Plus", "claude": "Pro", "go": "Go"}[key]}
        states[key] = state
    return states


def provider_view(key, state, now, price, *, demo=False, refreshing=False):
    provider = PROVIDERS[key]
    successful = timestamp(state.get("updated_at"))
    error_code = state.get("error_code")
    error = state.get("error")
    source = "Demo data" if demo else provider.source
    windows = []
    data = state.get("windows", {})
    for name in dict.fromkeys((*provider.windows, *data)):
        row = data.get(name, {})
        used = percentage(row.get("used"))
        reset = timestamp(row.get("reset_at"))
        updated = timestamp(row.get("updated_at"))
        if used is None or updated is None:
            freshness = "unavailable"
        elif demo:
            freshness = "demo"
        elif error_code or name not in state.get("reported", []) or now - updated >= FRESH_FOR or (reset and reset <= now):
            freshness = "stale"
        else:
            freshness = "live"
        windows.append({
            "name": name, "provider": provider.name, "used": used,
            "remaining": None if used is None else 100 - used, "reset_at": iso(reset),
            "countdown": countdown(reset, now), "last_success": iso(updated), "freshness": freshness,
            "connection": "demo" if demo else error_code or ("connected" if successful else "unchecked"),
            "source": source, "error": error,
        })
    freshness = "demo" if demo else next(
        (level for level in ("live", "stale") if any(row["freshness"] == level for row in windows)), "unavailable"
    )
    return {
        "id": key, "name": provider.name, "price": price, "accent": provider.accent,
        "source": source, "account": state.get("account"), "freshness": freshness,
        "connection": windows[0]["connection"], "error": error, "last_success": iso(successful),
        "refreshing": refreshing, "windows": windows,
    }


class Engine:
    def __init__(self, *, demo=False, root=None):
        self.demo = demo
        self.root = None if demo else (root or storage.cache_path())
        self.settings = {} if demo else storage.read(storage.config_path())
        self.workers = None if demo else ThreadPoolExecutor(max_workers=3)
        self.pending = {}
        self.next_check = {}
        self.cached = {}
        self.storage_errors = set()
        self.demo_states = demo_states(time.time()) if demo else {}

    def state(self, key):
        if self.demo:
            return self.demo_states[key]
        path = self.root / f"{key}.json"
        try:
            modified = path.stat().st_mtime_ns
        except OSError:
            modified = None
        if key not in self.cached or self.cached[key][0] != modified:
            self.cached[key] = modified, storage.read(path)
        return self.cached[key][1]

    def refresh(self, *, manual=False):
        if self.demo:
            return False
        now = time.time()
        started = False
        for key in PROVIDERS:
            future = self.pending.get(key)
            if future and future.done():
                try:
                    future.result()
                except (OSError, ValueError, TypeError, KeyError):
                    self.storage_errors.add(key)
                    self.next_check[key] = now + POLL
                else:
                    self.storage_errors.discard(key)
                del self.pending[key]
            if key in self.pending or now < self.next_check.get(key, 0):
                continue
            if now >= due(self.state(key), manual):
                self.pending[key] = self.workers.submit(refresh_provider, key, self.root, manual, self.settings)
                self.next_check[key] = now + 2
                started = True
        return started

    def wait(self):
        for future in self.pending.values():
            try:
                future.result()
            except (OSError, ValueError, TypeError, KeyError):
                pass  # refresh() records the sanitized storage error.
        self.refresh()

    def views(self, now=None):
        now = time.time() if now is None else now
        prices = self.settings.get("prices", {})
        if not isinstance(prices, dict):
            prices = {}
        views = []
        for key, provider in PROVIDERS.items():
            state = self.state(key)
            if key in self.storage_errors:
                state = state | {"error_code": "local_error", "error": "Could not update the local cache."}
            price = prices.get(key)
            if type(price) not in (int, float) or not 0 <= price <= 9999:
                price = provider.price
            views.append(provider_view(key, state, now, price, demo=self.demo,
                                       refreshing=key in self.pending and not self.pending[key].done()))
        return views

    def close(self):
        if self.workers:
            self.workers.shutdown(wait=True, cancel_futures=True)
