"""Private credential storage for optional OpenRouter management access."""
from functools import lru_cache
import re
import shutil
import subprocess

try:
    import dbus
except ImportError:
    dbus = None

from . import http, storage
from .model import ProviderError

SERVICE = "org.tstpulse.monitor"
APP = "tst-pulse"
WALLET_FOLDER = "tst-pulse"
STORE_ENTRY = "openrouter-management"
_cached = {}


def _account(settings=None):
    alias = (settings or {}).get("_account_alias")
    return STORE_ENTRY + (":" + alias if isinstance(alias, str) and alias else "")


def _fallback_path():
    return storage.xdg("XDG_STATE_HOME", "~/.local/state") / "tst-pulse" / "credentials.json"


def _run(args, *, input_text=None, timeout=6):
    return subprocess.run(args, input=input_text, text=True, capture_output=True, timeout=timeout)


def _secret_tool_get(account):
    result = _run(["secret-tool", "lookup", "service", SERVICE, "account", account])
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def _secret_tool_set(account, key):
    result = _run(["secret-tool", "store", "--label", "TST Pulse OpenRouter management key",
                   "service", SERVICE, "account", account], input_text=key)
    return result.returncode == 0


def _secret_tool_remove(account):
    result = _run(["secret-tool", "clear", "service", SERVICE, "account", account])
    return result.returncode == 0


@lru_cache(maxsize=1)
def _wallet_name():
    if not shutil.which("gdbus"):
        return "kdewallet"
    result = _run(["gdbus", "call", "--session", "--dest", "org.kde.kwalletd6",
                   "--object-path", "/modules/kwalletd6", "--method", "org.kde.KWallet.localWallet"])
    match = re.search(r"'([^']+)'", result.stdout) if result.returncode == 0 else None
    return match[1] if match else "kdewallet"


def _kwallet_interface():
    if dbus is None:
        return None
    try:
        bus = dbus.SessionBus()
        return dbus.Interface(bus.get_object("org.kde.kwalletd6", "/modules/kwalletd6"), "org.kde.KWallet")
    except Exception:
        return None


def _kwallet_open(interface):
    handle = int(interface.open(_wallet_name(), dbus.Int64(0), APP))
    if not interface.hasFolder(handle, WALLET_FOLDER, APP):
        interface.createFolder(handle, WALLET_FOLDER, APP)
    return handle


def _kwallet_dbus_get(account):
    interface = _kwallet_interface()
    if interface is None:
        return None
    try:
        handle = int(interface.open(_wallet_name(), dbus.Int64(0), APP))
        try:
            if not interface.hasEntry(handle, WALLET_FOLDER, account, APP):
                return None
            value = str(interface.readPassword(handle, WALLET_FOLDER, account, APP))
            return value or None
        finally:
            interface.close(handle, False, APP)
    except Exception:
        return None


def _kwallet_dbus_set(account, key):
    interface = _kwallet_interface()
    if interface is None:
        return False
    try:
        handle = _kwallet_open(interface)
        try:
            interface.writePassword(handle, WALLET_FOLDER, account, key, APP)
            interface.sync(handle, APP)
            return True
        finally:
            interface.close(handle, False, APP)
    except Exception:
        return False


def _kwallet_dbus_remove(account):
    interface = _kwallet_interface()
    if interface is None:
        return False
    try:
        handle = int(interface.open(_wallet_name(), dbus.Int64(0), APP))
        try:
            if not interface.hasEntry(handle, WALLET_FOLDER, account, APP):
                return True
            interface.removeEntry(handle, WALLET_FOLDER, account, APP)
            interface.sync(handle, APP)
            return True
        finally:
            interface.close(handle, False, APP)
    except Exception:
        return False


def _kwallet_get(account):
    if not shutil.which("kwallet-query"):
        return None
    result = _run(["kwallet-query", "-r", account, "-f", WALLET_FOLDER, _wallet_name()])
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def _kwallet_set(account, key):
    if not shutil.which("kwallet-query"):
        return False
    result = _run(["kwallet-query", "-w", account, "-f", WALLET_FOLDER, _wallet_name()], input_text=key)
    return result.returncode == 0


def _kwallet_remove(account):
    if not shutil.which("gdbus"):
        return _kwallet_set(account, "")
    common = ["gdbus", "call", "--session", "--dest", "org.kde.kwalletd6",
              "--object-path", "/modules/kwalletd6", "--method"]
    opened = _run([*common, "org.kde.KWallet.open", _wallet_name(), "0", APP])
    match = re.search(r"\((\d+),\)", opened.stdout) if opened.returncode == 0 else None
    if not match:
        return _kwallet_set(account, "")
    handle = match[1]
    removed = _run([*common, "org.kde.KWallet.removeEntry", handle, WALLET_FOLDER, account, APP])
    _run([*common, "org.kde.KWallet.close", handle, "false", APP])
    return removed.returncode == 0


def _fallback_get(account):
    try:
        data = storage.read_bounded(_fallback_path(), 65536, private=True)
    except (FileNotFoundError, PermissionError, OSError, ValueError):
        return None
    value = data.get(account)
    return value if isinstance(value, str) and value else None


def _fallback_set(account, key):
    path = _fallback_path()
    with storage.lock(path.with_suffix(".lock")):
        try:
            data = storage.read_bounded(path, 65536, private=True)
        except (FileNotFoundError, PermissionError, OSError, ValueError):
            data = {}
        data[account] = key
        storage.write(path, data)
        path.chmod(0o600)


def _fallback_remove(account):
    path = _fallback_path()
    with storage.lock(path.with_suffix(".lock")):
        try:
            data = storage.read_bounded(path, 65536, private=True)
        except (FileNotFoundError, PermissionError, OSError, ValueError):
            return
        data.pop(account, None)
        if data:
            storage.write(path, data)
            path.chmod(0o600)
        else:
            path.unlink(missing_ok=True)


def stored_management_key(settings=None):
    account = _account(settings)
    if account in _cached:
        return _cached[account]
    for get in (_secret_tool_get, _kwallet_dbus_get, _kwallet_get, _fallback_get):
        try:
            if value := get(account):
                _cached[account] = value
                return value
        except (OSError, subprocess.SubprocessError, UnicodeError):
            continue
    _cached[account] = None
    return None


def management_key(settings=None):
    environment = http.environment_key("OPENROUTER_MANAGEMENT_KEY", settings)
    return environment or stored_management_key(settings)


def has_management_key(settings=None):
    return bool(management_key(settings))


def save_management_key(key, settings=None):
    if not http.valid_key(key):
        raise ProviderError("invalid_credentials", "The management API key has an invalid format.")
    account = _account(settings)
    stored = False
    try:
        if shutil.which("secret-tool") and _secret_tool_set(account, key):
            stored = True
        elif _kwallet_dbus_set(account, key):
            stored = True
        elif _kwallet_set(account, key):
            stored = True
    except (OSError, subprocess.SubprocessError, UnicodeError):
        pass
    if not stored:
        try:
            _fallback_set(account, key)
        except (OSError, ValueError) as fallback:
            raise ProviderError("store_error", "The management API key could not be saved.") from fallback
    else:
        try:
            _fallback_remove(account)
        except (OSError, ValueError):
            pass
    _cached[account] = key


def remove_management_key(settings=None):
    account = _account(settings)
    removed = False
    try:
        if shutil.which("secret-tool"):
            removed = _secret_tool_remove(account) or removed
        if not removed:
            removed = _kwallet_dbus_remove(account)
        if not removed and shutil.which("kwallet-query"):
            removed = _kwallet_remove(account)
    except (OSError, subprocess.SubprocessError, UnicodeError):
        pass
    try:
        _fallback_remove(account)
    except (OSError, ValueError):
        pass
    _cached.pop(account, None)
    return removed
