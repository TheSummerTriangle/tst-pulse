from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import signal
import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .model import ProviderError, Snapshot, Usage, percentage
from .process import child_env, command, executable
from .storage import config_path, private_dir

HEADINGS = {"session": "Five-hour", "week": "Weekly", "month": "Monthly", "day": "Daily"}
HEADING = re.compile(r"^Current (session|week|month|day)(?:\s*\(([^)]{1,45})\))?$", re.I)
USED = re.compile(r"\b(\d{1,3}(?:\.\d+)?)\s*%\s*used\b", re.I)
RESET = re.compile(
    r"^Resets\s+(?:(?P<month>[A-Za-z]{3,9})\s+(?P<day>\d{1,2}),?\s+)?"
    r"(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?\s*(?P<period>am|pm)?"
    r"(?:\s*\((?P<zone>[\w/+-]+)\))?$", re.I,
)
MONTHS = ("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec").lower().split()


def reset_time(line, now):
    match = RESET.fullmatch(line.strip())
    if not match:
        return None
    parts = match.groupdict()
    zone = parts["zone"]
    try:
        tz = ZoneInfo(zone) if zone else None
    except (ZoneInfoNotFoundError, ValueError):
        return None
    local = datetime.fromtimestamp(now, tz)
    hour, minute = int(parts["hour"]), int(parts["minute"] or 0)
    if parts["period"]:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + 12 * (parts["period"].lower() == "pm")
    try:
        if parts["month"]:
            month = MONTHS.index(parts["month"][:3].lower()) + 1
            dates = [datetime(year, month, int(parts["day"]), hour, minute, tzinfo=tz)
                     for year in (local.year, local.year + 1)]
        else:
            start = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
            dates = [start, start + timedelta(days=1)]
    except ValueError:
        return None
    candidates = sorted({d.replace(fold=fold).timestamp() for d in dates for fold in (0, 1)})
    return next((value for value in candidates if value >= now - 60), None)


def normalize(lines, now):
    windows = {}
    current = None
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if heading := HEADING.fullmatch(line):
            period, detail = heading.groups()
            current = HEADINGS[period.lower()]
            if detail and detail.lower() != "all models":
                if not re.fullmatch(r"[\w .+\-]{1,45}", detail):
                    current = None
                    continue
                current += f" · {detail}"
            windows[current] = Usage(current, None, None)
        elif current and (match := USED.search(line)):
            windows[current] = Usage(current, percentage(float(match[1])), windows[current].reset_at)
        elif current and line.lower().startswith("resets"):
            windows[current] = Usage(current, windows[current].used, reset_time(line, now))
            current = None
        else:
            current = None
    return list(windows.values())


def panel_error(panel):
    if re.search(r"trust\s+this\s+folder|quick\s+safety\s+check", panel, re.I):
        return ProviderError("workspace_trust", "Trust the dedicated workspace in Claude Code. See tst-pulse --claude-workspace.")
    if re.search(r"\b429\b|too many requests|rate limit exceeded", panel, re.I):
        return ProviderError("rate_limited", "Claude Code reported rate limiting in /usage.")
    if re.search(r"\b401\b|not logged in|authentication required|please run /login", panel, re.I):
        return ProviderError("not_authenticated", "Sign in with a Claude subscription using claude auth login.")
    if re.search(r"unknown (slash )?command.*?/usage|unrecognized (option|command)", panel, re.I):
        return ProviderError("unsupported_version", "Update Claude Code for safe native /usage support.")
    if re.search(r"couldn.t load usage data|failed to (load|fetch) usage|error (fetching|loading) usage|\bHTTP (403|5\d\d)\b", panel, re.I):
        return ProviderError("api_error", "Claude Code /usage could not load plan data. Check /usage directly in Claude Code.")
    return None


def pty_usage(path, cwd, env):
    import pexpect
    import pyte

    # The only submitted text is the native slash command. A trust dialog aborts the read.
    args = ["--safe-mode", "--strict-mcp-config", "--setting-sources", "", "--permission-mode", "plan",
            "--settings", '{"disableAllHooks":true,"disableClaudeAiConnectors":true}']
    child = pexpect.spawn(path, args, cwd=str(cwd), env=env, dimensions=(52, 120),
                          encoding="utf-8", codec_errors="replace", timeout=1)
    screen = pyte.Screen(120, 52)
    stream = pyte.Stream(screen)
    deadline = time.monotonic() + 15
    typed = False
    submitted = False
    stable_since = time.monotonic()
    last_windows = []
    saw_usage_panel = False
    try:
        while (remaining := deadline - time.monotonic()) > 0:
            try:
                stream.feed(child.read_nonblocking(65536, min(0.25, remaining)))
            except pexpect.TIMEOUT:
                pass
            except pexpect.EOF:
                raise ProviderError("connection_error", "Claude Code exited before returning usage.") from None
            lines = [line.strip() for line in screen.display]
            panel = "\n".join(lines)
            if error := panel_error(panel):
                raise error
            if not submitted:
                if not typed and "❯" in lines:
                    child.send("/usage")
                    typed = True
                if typed and any(re.match(r"^(?:❯\s*)?/usage\s{2,}\S", line) for line in lines):
                    child.send("\r")
                    submitted = True
                continue
            saw_usage_panel |= bool(re.search(r"Current session|Current week|Loading usage|Refreshing usage", panel, re.I))
            if not saw_usage_panel or re.search(r"(Loading|Refreshing) usage", panel, re.I):
                last_windows = []
                continue
            windows = normalize(lines, time.time())
            if windows != last_windows:
                last_windows = windows
                stable_since = time.monotonic()
            if any(window.used is not None for window in windows) and time.monotonic() - stable_since >= 0.75:
                return windows
        if typed and not submitted:
            raise ProviderError("unsupported_version", "Claude Code did not advertise the native /usage command.")
        if saw_usage_panel and not re.search(r"(Loading|Refreshing) usage", panel, re.I):
            raise ProviderError("parse_error", "Claude Code opened /usage but its subscription meters could not be read.")
        raise ProviderError("timeout", "Claude Code /usage did not respond. Check the CLI startup and /usage in a terminal.")
    finally:
        try:
            os.killpg(child.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            child.close(force=True)
        finally:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


def workspace():
    path = config_path().parent / "claude-workspace"
    private_dir(path)
    return path


def managed_policy_present():
    if "microsoft" in os.uname().release.lower():
        return True
    roots = (Path("/etc/claude-code"), Path("/usr/share/claude-code"))
    for root in roots:
        try:
            if any(child.name.startswith("managed-") for child in root.iterdir()):
                return True
        except FileNotFoundError:
            continue
        except OSError:
            return True
    return False


def fetch(settings):
    if managed_policy_present():
        raise ProviderError("managed_policy", "Claude has managed settings. Automated usage reads are disabled.")
    path, _ = executable("claude", settings)
    env = child_env(path)
    for key in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC",
                "CLAUDE_CODE_SIMPLE", "CLAUDE_CODE_ENABLE_TELEMETRY"):
        env.pop(key, None)
    env.update(TERM="xterm-256color", LC_ALL="C.UTF-8", DISABLE_TELEMETRY="1", DISABLE_ERROR_REPORTING="1",
               DISABLE_AUTOUPDATER="1")
    cwd = settings.get("claude_cwd")
    cwd = Path(cwd).expanduser() if isinstance(cwd, str) else workspace()
    if not cwd.is_absolute() or not cwd.is_dir():
        raise ProviderError("path_error", "Check claude_cwd in config.json.")
    exit_code, help_text = command([path, "--help"], env=env, cwd=cwd)
    if exit_code or "--safe-mode" not in help_text or "--strict-mcp-config" not in help_text:
        raise ProviderError("unsupported_version", "Update Claude Code for safe native /usage support.")
    exit_code, output = command([path, "auth", "status"], env=env, cwd=cwd)
    try:
        status = json.loads(output)
        if not isinstance(status, dict) or type(status.get("loggedIn")) is not bool:
            raise ValueError
    except (ValueError, TypeError):
        raise ProviderError("parse_error", "Claude Code auth status returned unexpected output.") from None
    if not status["loggedIn"]:
        raise ProviderError("not_authenticated", "Sign in with a Claude subscription using claude auth login.")
    if exit_code:
        raise ProviderError("api_error", "Claude Code could not confirm its authentication status.")
    if status.get("authMethod") != "claude.ai" or status.get("apiProvider") not in (None, "firstParty"):
        raise ProviderError("wrong_account", "Claude Code is using another login type. Check claude auth status.")
    plan = status.get("subscriptionType")
    if plan not in ("pro", "max", "ultra"):
        raise ProviderError("managed_policy", "Automated Claude reads require a personal Pro, Max or Ultra plan.")
    return Snapshot(pty_usage(path, cwd, env), plan.title())
