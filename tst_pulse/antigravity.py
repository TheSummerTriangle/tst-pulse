"""Read Antigravity subscription quota through its native CLI."""
import json
import re
from tempfile import TemporaryDirectory

from .model import ProviderError, Snapshot, Usage, timestamp
from .process import child_env, command, executable


def parse_usage(payload):
    report = payload.get("command") if isinstance(payload, dict) and payload.get("status") == "SUCCESS" else None
    data = report.get("data") if isinstance(report, dict) and report.get("name") == "usage" else None
    groups = data.get("groups") if isinstance(data, dict) else None
    if not isinstance(groups, list):
        raise ProviderError("parse_error", "Antigravity returned an invalid quota report.")

    windows = {}
    for group in groups:
        if not isinstance(group, dict):
            continue
        label, buckets = group.get("name"), group.get("buckets")
        if not (isinstance(label, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 .&+()/-]{0,63}", label)
                and isinstance(buckets, list)):
            continue
        for bucket in buckets:
            if not isinstance(bucket, dict):
                continue
            name, remaining = bucket.get("name"), bucket.get("remaining_fraction")
            if not (isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 -]{0,47}", name)
                    and type(remaining) in (int, float) and 0 <= remaining <= 1):
                continue
            window = name.removesuffix(" Limit Remaining") + " · " + label
            used = round(100 * (1 - remaining), 8)
            windows[window] = Usage(window, used, timestamp(bucket.get("reset_time")))
    if not windows:
        raise ProviderError("quota_unavailable", "Antigravity did not report subscription quota for this account.")
    return Snapshot(list(windows.values()))


def fetch(settings):
    path, _ = executable("agy", settings)
    with TemporaryDirectory(prefix="pulse-antigravity-") as cwd:
        code, output = command([path, "usage", "--json"], env=child_env(path), cwd=cwd, timeout=12)
    if code:
        raise ProviderError("connection_error", "Check that you are signed in to Antigravity CLI 1.5.22 or later.")
    try:
        payload = json.loads(output)
    except (ValueError, RecursionError):
        raise ProviderError("parse_error", "Antigravity returned an invalid quota report.") from None
    return parse_usage(payload)
