from contextlib import contextmanager
import fcntl
import json
import os
import stat
from pathlib import Path
import tempfile


def xdg(variable, fallback):
    value = Path(os.environ.get(variable, fallback)).expanduser()
    return value if value.is_absolute() else Path(fallback).expanduser()


def config_path():
    return xdg("XDG_CONFIG_HOME", "~/.config") / "tst-pulse" / "config.json"


def cache_path():
    return xdg("XDG_CACHE_HOME", "~/.cache") / "tst-pulse"


def private_dir(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.chmod(0o700)


def read(path):
    try:
        with path.open(encoding="utf-8") as file:
            value = json.load(file)
            return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def read_bounded(path, limit, *, private=False):
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    with os.fdopen(fd, "rb") as file:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Expected a regular file")
        if private and (info.st_uid != os.getuid() or info.st_mode & 0o077):
            raise PermissionError("Expected a private file")
        raw = file.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("File exceeded limit")
    return json.loads(raw)


def write(path, data):
    private_dir(path.parent)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".pulse-")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=2, allow_nan=False)
            file.write("\n")
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


@contextmanager
def lock(path, *, blocking=True):
    private_dir(path.parent)
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        except BlockingIOError:
            yield False
        else:
            yield True
    finally:
        os.close(fd)


def update_config(**values):
    path = config_path()
    with lock(path.with_suffix(".lock")):
        write(path, read(path) | values)
