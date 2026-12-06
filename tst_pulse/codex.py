import json
import os
import tempfile
import re
import select
import subprocess
import time

from . import __version__
from .model import ProviderError, Snapshot, Usage, percentage, timestamp
from .process import child_env, executable, process

WINDOW_NAMES = {300: "Five-hour", 10080: "Weekly", 43200: "Monthly"}
PLAN_NAMES = {"free", "plus", "pro", "team", "business", "enterprise", "edu", "go"}


def normalize(result):
    primary = result.get("rateLimits")
    buckets = result.get("rateLimitsByLimitId")
    windows = {}
    if not isinstance(buckets, dict):
        buckets = {}
    if isinstance(primary, dict):
        key = primary.get("limitId")
        buckets = {**buckets, key if isinstance(key, str) else "codex": primary}
    for key, bucket in buckets.items():
        if not isinstance(bucket, dict):
            continue
        main = key == "codex"
        label = bucket.get("limitName") or bucket.get("normalModelSlug") or key
        if not main and not (isinstance(label, str) and re.fullmatch(r"[\w .()/+\-]{1,60}", label)):
            continue
        for variant, default in (("primary", "Five-hour"), ("secondary", "Weekly")):
            window = bucket.get(variant)
            if not isinstance(window, dict):
                continue
            duration = window.get("windowDurationMins")
            name = WINDOW_NAMES.get(duration, f"{duration} min") if type(duration) is int and duration > 0 else default
            if not main:
                name = f"{name} · {label}"
            windows[name] = Usage(name, percentage(window.get("usedPercent")), timestamp(window.get("resetsAt")))
    return list(windows.values())


def account_plan(response):
    account = response.get("account")
    if not isinstance(account, dict):
        raise ProviderError("not_authenticated", "Sign in with ChatGPT using codex login.")
    if account.get("type") != "chatgpt":
        raise ProviderError("wrong_account", "Codex is using another login type. Run codex login with ChatGPT.")
    plan = account.get("planType")
    return f"ChatGPT {plan.title()}" if isinstance(plan, str) and plan in PLAN_NAMES else "ChatGPT"


class Rpc:
    def __init__(self, child):
        self.child = child
        self.deadline = time.monotonic() + 12
        self.buffer = bytearray()
        self.sequence = 0

    def send(self, message):
        try:
            self.child.stdin.write(json.dumps(message).encode() + b"\n")
            self.child.stdin.flush()
        except BrokenPipeError:
            raise ProviderError("connection_error", "Could not connect to Codex app-server.") from None

    def call(self, method, params):
        self.sequence += 1
        self.send({"id": self.sequence, "method": method, "params": params})
        while (remaining := self.deadline - time.monotonic()) > 0:
            if b"\n" not in self.buffer:
                stream = self.child.stdout
                ready, _, _ = select.select([stream], [], [], remaining)
                if not ready:
                    break
                data = os.read(stream.fileno(), 65536)
                if not data:
                    raise ProviderError("connection_error", "Codex app-server ended before replying.")
                self.buffer.extend(data)
                if len(self.buffer) > 2_000_000:
                    raise ProviderError("parse_error", "Codex app-server response exceeded the size limit.")
                continue
            line, _, self.buffer = self.buffer.partition(b"\n")
            try:
                value = json.loads(line)
            except (ValueError, UnicodeError):
                raise ProviderError("parse_error", "Codex app-server returned malformed JSON.") from None
            if not isinstance(value, dict) or value.get("id") != self.sequence:
                continue
            error = value.get("error")
            if isinstance(error, dict):
                message = str(error.get("message", "")).lower()
                if error.get("code") == -32601:
                    raise ProviderError("unsupported_version", "Update Codex to a version with app-server usage support.")
                if re.search(r"\b429\b|too many requests", message):
                    raise ProviderError("rate_limited", "Codex rate-limited the usage read.")
                if re.search(r"\b401\b|unauthorized|not logged in", message):
                    raise ProviderError("not_authenticated", "Sign in again using codex login.")
                raise ProviderError("api_error", "Codex app-server could not read subscription usage.")
            result = value.get("result")
            if not isinstance(result, dict):
                raise ProviderError("parse_error", "Codex app-server returned an invalid result.")
            return result
        raise ProviderError("timeout", "Codex app-server did not respond in time.")


def fetch(settings):
    path, _ = executable("codex", settings)
    env = child_env(path)
    env.pop("CODEX_CI", None)
    # Force first-party routing for this subprocess only.
    args = [path, "-c", 'model_provider="openai"', "-c", 'chatgpt_base_url="https://chatgpt.com/backend-api/"',
            "-c", "analytics.enabled=false", "-c", 'otel.exporter="none"',
            "-c", 'otel.trace_exporter="none"', "-c", 'otel.metrics_exporter="none"',
            "--disable", "plugins", "--disable", "hooks", "app-server", "--listen", "stdio://"]
    with tempfile.TemporaryDirectory(prefix="pulse-codex-") as cwd, process(
        args, env=env, cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as child:
        rpc = Rpc(child)
        rpc.call("initialize", {"clientInfo": {"name": "tst-pulse", "version": __version__}})
        rpc.send({"method": "initialized"})
        plan = account_plan(rpc.call("account/read", {"refreshToken": False}))
        return Snapshot(normalize(rpc.call("account/rateLimits/read", {})), plan)
