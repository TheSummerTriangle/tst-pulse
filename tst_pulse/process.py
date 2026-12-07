from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import signal
import subprocess

from .model import ProviderError


def executable(name, settings):
    configured = settings.get(f"{name}_executable")
    if isinstance(configured, str) and configured:
        path = Path(configured).expanduser()
        if path.is_absolute() and path.is_file() and os.access(path, os.X_OK):
            return str(path), "Configured path"
        raise ProviderError("path_error", f"Check {name}_executable in config.json.")
    if path := shutil.which(name):
        return path, "On PATH"
    home = Path.home()
    nvm = Path(os.environ.get("NVM_DIR") or home / ".nvm")
    def node_version(path):
        return tuple(int(part) for part in path.name.lstrip("v").split(".") if part.isdecimal())

    node_dirs = sorted((nvm / "versions" / "node").glob("v*"), key=node_version, reverse=True)
    for directory in [home / ".local/bin", home / "bin", *(path / "bin" for path in node_dirs)]:
        path = directory / name
        if path.is_file() and os.access(path, os.X_OK):
            return str(path), "Found outside PATH"
    raise ProviderError("missing_executable", f"Install {name} or set {name}_executable in config.json.")


def child_env(path):
    allowed = {"HOME", "USER", "LOGNAME", "PATH", "SHELL", "LANG", "TERM", "COLORTERM", "CODEX_HOME",
               "DBUS_SESSION_BUS_ADDRESS", "SSL_CERT_FILE", "SSL_CERT_DIR",
               "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR"}
    env = {key: value for key, value in os.environ.items() if key in allowed or key.startswith("LC_")}
    env["PATH"] = f"{Path(path).parent}:{env.get('PATH', os.defpath)}"
    return env


@contextmanager
def process(args, *, stderr=subprocess.DEVNULL, **kwargs):
    child = subprocess.Popen(args, start_new_session=True, stderr=stderr, **kwargs)
    try:
        yield child
    finally:
        # Kill the group even if the parent exited and a descendant inherited a pipe.
        try:
            os.killpg(child.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            child.wait(timeout=0.4)
        except subprocess.TimeoutExpired:
            pass
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        child.wait()
        for stream in (child.stdin, child.stdout, child.stderr):
            if stream is not None:
                stream.close()


def command(args, *, timeout=4, env=None, cwd=None, include_errors=False):
    stderr = subprocess.PIPE if include_errors else subprocess.DEVNULL
    try:
        with process(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=stderr, env=env, cwd=cwd) as child:
            data, errors = child.communicate(timeout=timeout)
            if child.returncode and errors:
                data += b"\n" + errors
            return child.returncode, data.decode(errors="replace")
    except subprocess.TimeoutExpired:
        raise ProviderError("timeout", "The CLI did not respond in time.") from None
    except (FileNotFoundError, PermissionError):
        raise ProviderError("path_error", "Check the CLI path and executable permissions.") from None
