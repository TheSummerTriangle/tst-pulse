from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import http.client
import json
import os
import re
import urllib.error
import urllib.request

from .model import ProviderError, Snapshot, Usage, percentage, timestamp
from .storage import read, xdg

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
        entry = read(xdg("XDG_DATA_HOME", "~/.local/share") / "opencode" / "auth.json").get("opencode-go")
        if isinstance(entry, dict) and entry.get("type") == "api":
            key = entry.get("key")
    if not isinstance(key, str) or not re.fullmatch(r"[!-~]{1,1024}", key):
        raise ProviderError("not_authenticated", "Connect OpenCode Go in OpenCode or set OPENCODE_GO_API_KEY.")
    return key


def retry_delay(value, now=None):
    if not value:
        return 0
    try:
        return max(0, int(value))
    except ValueError:
        try:
            date = parsedate_to_datetime(value)
            return max(0, (date - (now or datetime.now(timezone.utc))).total_seconds())
        except (ValueError, TypeError, OverflowError):
            return 0


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch(_settings):
    request = urllib.request.Request(URL, headers={
        "Authorization": f"Bearer {api_key()}",
        "Accept": "application/json",
        "User-Agent": "TST-Pulse/0.1.0",
    })
    try:
        opener = urllib.request.build_opener(NoRedirect())
        with opener.open(request, timeout=8) as response:
            data = json.loads(response.read(65537))
    except urllib.error.HTTPError as error:
        with error:
            wait = retry_delay(error.headers.get("Retry-After"))
            code, message = {
                401: ("not_authenticated", "OpenCode Go rejected the key. Reconnect OpenCode Go."),
                403: ("forbidden", "OpenCode Go denied this request (403). Check the Go entitlement and network access."),
                429: ("rate_limited", "OpenCode Go rate-limited the usage request."),
            }.get(error.code, ("api_error", f"OpenCode Go usage request failed (HTTP {error.code})."))
            raise ProviderError(code, message, wait) from None
    except (ValueError, UnicodeError):
        raise ProviderError("parse_error", "OpenCode Go returned malformed usage JSON.") from None
    except TimeoutError:
        raise ProviderError("timeout", "OpenCode Go usage request timed out.") from None
    except (urllib.error.URLError, OSError, http.client.HTTPException) as error:
        if isinstance(getattr(error, "reason", None), TimeoutError):
            raise ProviderError("timeout", "OpenCode Go usage request timed out.") from None
        raise ProviderError("network_error", "Could not reach the OpenCode Go usage endpoint.") from None
    if not isinstance(data, dict):
        raise ProviderError("parse_error", "OpenCode Go usage response has an unexpected shape.")
    return Snapshot(normalize(data), "Go")
