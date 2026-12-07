"""Read model-group quotas from the official Antigravity CLI."""

import json
import re
import tempfile

from .model import ProviderError, Snapshot, Usage, timestamp
from .process import child_env, command, executable

WINDOWS = {"5h": "Five-hour", "weekly": "Weekly"}
GROUP_NAMES = {"gemini models": "Gemini", "claude and gpt models": "Claude / GPT"}
MIN_VERSION = (1, 5, 22)


def quota_error(message):
    if re.search(r"\b(?:sign in|unauthenticated|not authenticated|401)\b", message, re.I):
        return ProviderError("not_authenticated", "Open agy and sign in to Antigravity.")
    if re.search(r"\b(?:429|too many requests)\b", message, re.I):
        return ProviderError("rate_limited", "Antigravity rate-limited the quota check.")
    return ProviderError("api_error", "Antigravity could not read quota. Check agy usage --json.")


def normalize(payload):
    if not isinstance(payload, dict):
        raise ProviderError("parse_error", "Antigravity returned an invalid quota response.")
    if payload.get("status") != "SUCCESS":
        message = payload.get("response")
        raise quota_error(message if isinstance(message, str) else "")
    result = payload.get("command")
    data = result.get("data") if isinstance(result, dict) and result.get("name") == "usage" else None
    groups = data.get("groups") if isinstance(data, dict) else None
    turns = payload.get("num_turns")
    if not isinstance(groups, list) or type(turns) is not int or turns != 0:
        raise ProviderError("parse_error", "Antigravity returned an invalid quota response.")

    windows = {}
    bucket_ids = set()
    for group in groups:
        if not isinstance(group, dict) or not isinstance(group.get("buckets"), list):
            continue
        label = group.get("name", "")
        if not isinstance(label, str) or not re.fullmatch(r"[\w .()/+&\-]{1,50}", label):
            continue
        label = GROUP_NAMES.get(label.casefold(), label)
        for period, window in WINDOWS.items():
            for bucket in group["buckets"]:
                if not isinstance(bucket, dict) or bucket.get("window") != period or bucket.get("disabled") is True:
                    continue
                key = bucket.get("id")
                if not isinstance(key, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", key) or key in bucket_ids:
                    continue
                fraction = bucket.get("remaining_fraction")
                used = round((1 - fraction) * 100, 4) if type(fraction) in (int, float) and 0 <= fraction <= 1 else None
                name = f"{label} · {window}"
                if name in windows:
                    name = f"{name} ({key})"
                windows[name] = Usage(name, used, timestamp(bucket.get("reset_time")))
                bucket_ids.add(key)
    if not any(row.used is not None for row in windows.values()):
        raise ProviderError("no_usage", "Antigravity reported no model quota for this login.")
    return list(windows.values())


def fetch(settings):
    path, _ = executable("agy", settings)
    env = child_env(path)
    with tempfile.TemporaryDirectory(prefix="pulse-agy-") as cwd:
        code, output = command([path, "--version"], env=env, cwd=cwd)
        version = re.fullmatch(r"v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})", output.strip())
        if code or version is None or tuple(map(int, version.groups())) < MIN_VERSION:
            raise ProviderError("unsupported_version", "Update Antigravity CLI to 1.5.22 or later.")
        code, output = command([path, "usage", "--json"], env=env, cwd=cwd, timeout=12, include_errors=True)
    if code:
        raise quota_error(output)
    try:
        if len(output) > 262144:
            raise ValueError
        payload = json.loads(output)
    except (ValueError, RecursionError):
        raise ProviderError("parse_error", "Antigravity returned unreadable quota data.") from None
    return Snapshot(normalize(payload))
