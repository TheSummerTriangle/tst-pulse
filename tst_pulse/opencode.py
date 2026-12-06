import os
import re

from . import http
from .model import ProviderError, Snapshot, Usage, percentage, timestamp
from .storage import read_bounded, xdg

URL = "https://opencode.ai/inference/go/v1/usage"
WINDOWS = {"rolling": "Five-hour", "weekly": "Weekly", "monthly": "Monthly"}


def normalize(payload):
    usage = payload.get("usage")
    if not isinstance(usage, dict):
        raise ProviderError("parse_error", "OpenCode Go response has no usage meters.")
    windows = []
    for key, name in WINDOWS.items():
        value = usage.get(key)
        if isinstance(value, dict):
            windows.append(Usage(name, percentage(value.get("percent")), timestamp(value.get("resetsAt"))))
    return windows


def api_key():
    key = os.environ.get("OPENCODE_GO_API_KEY")
    if not key:
        path = xdg("XDG_DATA_HOME", "~/.local/share") / "opencode" / "auth.json"
        try:
            data = read_bounded(path, 131072, private=True)
        except PermissionError:
            raise ProviderError("store_permissions", "Use a private OpenCode credential store or OPENCODE_GO_API_KEY.") from None
        except (OSError, ValueError):
            data = {}
        entry = data.get("opencode-go") if isinstance(data, dict) else None
        if isinstance(entry, dict) and entry.get("type") == "api":
            key = entry.get("key")
    if not isinstance(key, str) or not re.fullmatch(r"[!-~]{1,1024}", key):
        raise ProviderError("not_authenticated", "Connect OpenCode Go in OpenCode or set OPENCODE_GO_API_KEY.")
    return key


def fetch(_settings):
    payload = http.get(URL, api_key(), "OpenCode Go", size=65536,
                       auth_hint="Check the Go key and subscription entitlement.")
    return Snapshot(normalize(payload), "Go")
