"""Read-only provider endpoints with bounded responses and fixed diagnostics."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import http.client
import json
import os
import re
import urllib.error
import urllib.request

from .model import ProviderError


def environment_key(variable, settings=None):
    alias = (settings or {}).get("_account_alias")
    if alias:
        variable += "_" + alias.upper().replace("-", "_")
    return os.environ.get(variable)


def valid_key(key):
    return isinstance(key, str) and re.fullmatch(r"[!-~]{1,1024}", key) is not None


def authorized_key(variable, settings=None):
    alias = (settings or {}).get("_account_alias")
    key = environment_key(variable, settings)
    if not valid_key(key):
        raise ProviderError("not_authenticated", "Supply the account-specific key through the environment."
                            if alias else f"Supply an authorized key through {variable}.")
    return key


def retry_delay(value, now=None):
    if not value:
        return 0
    try:
        return max(0, min(int(value), 31_536_000))
    except ValueError:
        try:
            date = parsedate_to_datetime(value)
            return max(0, (date - (now or datetime.now(timezone.utc))).total_seconds())
        except (ValueError, TypeError, OverflowError):
            return 0


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def get(url, key, provider, *, headers=None, size=131072, auth_hint="Check the authorized key or entitlement.",
        rejected_key_code="not_authenticated"):
    from . import __version__
    request = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {key}", "Accept": "application/json",
        "User-Agent": f"TST-Pulse/{__version__}", **(headers or {}),
    }, method="GET")
    try:
        opener = urllib.request.build_opener(NoRedirect())
        with opener.open(request, timeout=8) as response:
            raw = response.read(size + 1)
        if len(raw) > size:
            raise ValueError
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError
        return data
    except urllib.error.HTTPError as error:
        with error:
            wait = retry_delay(error.headers.get("Retry-After"))
            limited = error.code == 429 or (error.code == 403 and error.headers.get("X-RateLimit-Remaining") == "0")
            if limited:
                wait = max(wait, retry_delay(error.headers.get("X-RateLimit-Reset-After")))
                reset = error.headers.get("X-RateLimit-Reset", "")
                if reset.isascii() and reset.isdecimal() and len(reset) <= 12:
                    wait = max(wait, int(reset) - datetime.now(timezone.utc).timestamp())
                raise ProviderError("rate_limited", f"{provider} rate-limited the usage read.", wait) from None
            code = {401: rejected_key_code, 403: "forbidden", 404: "not_found"}.get(error.code, "api_error")
            hint = f" {auth_hint}" if code != "api_error" else ""
            raise ProviderError(code, f"{provider} usage request failed (HTTP {error.code}).{hint}", wait) from None
    except ValueError:
        raise ProviderError("parse_error", f"{provider} returned malformed usage data.") from None
    except (TimeoutError, urllib.error.URLError, OSError, http.client.HTTPException) as error:
        if isinstance(error, TimeoutError) or isinstance(getattr(error, "reason", None), TimeoutError):
            raise ProviderError("timeout", f"{provider} usage request timed out.") from None
        raise ProviderError("network_error", f"Could not reach the {provider} usage endpoint.") from None
