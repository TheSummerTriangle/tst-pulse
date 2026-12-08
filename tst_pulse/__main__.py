import argparse
import json
import re
from shlex import quote
import sqlite3
import subprocess
import sys

from . import __version__
from .engine import Engine, subscription_total
from .model import ProviderError
from .providers import DEFERRED_CLIS, PROVIDERS, configured, definition, valid_id
from .theme import PALETTES


def describe(engine):
    from .process import executable
    entries = {row["id"]: row["enabled"] for row in configured(engine.settings)}
    for key in dict.fromkeys((*PROVIDERS, *entries)):
        provider = definition(key)
        availability = ""
        if provider.cli:
            try:
                _, location = executable(provider.cli, engine.settings)
                availability = f" · {provider.cli}: {location.lower()}"
            except ProviderError:
                availability = f" · {provider.cli}: unavailable"
        state = ("enabled" if entries[key] else "disabled") if key in entries else "available"
        print(f"{key}  {provider.name} · {state} · {provider.kind} · {provider.transport}{availability}")
        print(f"  {provider.authentication} · {provider.verification}")


def doctor(engine):
    from .process import child_env, command, executable
    print(f"TST Pulse {__version__} · Provider diagnostics")
    for key in engine.enabled():
        provider = definition(key)
        if not provider.cli or provider.cli == "gh" or (key == "claude" and not engine.settings.get("claude_native_private")):
            continue
        try:
            path, location = executable(provider.cli, engine.settings)
            code, output = command([path, "--version"], env=child_env(path))
            match = re.search(r"\b\d+\.\d+\.\d+\b", output)
            version = match[0] if match and not code else "version unavailable"
            print(f"{provider.cli}  {version} · {location}")
        except ProviderError as err:
            print(f"{provider.cli}  {err.code} · {err}")
    for name, cli in DEFERRED_CLIS.items():
        try:
            executable(cli, engine.settings)
            state = "installed"
        except ProviderError:
            state = "not found"
        print(f"{name}  {state} · integration deferred")
    engine.refresh(manual=True)
    engine.wait()
    if engine.history_error:
        print(engine.history_error)
    for view in engine.views():
        plan = f" · {view['account']}" if view["account"] else ""
        error = f" · {view['error']}" if view["error"] else ""
        print(f"{view['name']}  {view['connection']} / {view['freshness']}{plan}{error}")
        for row in view["windows"] + view["metrics"]:
            print(f"  {row['name']}  {row['display']} · {row['reset_at'] or 'reset unavailable'}")
        for name in view["unavailable_metrics"]:
            print(f"  {name}  unavailable")


def setup_claude():
    from .claude import workspace
    path = workspace()
    print(f"Claude usage workspace: {path}")
    print("Open this directory in Claude Code and decide whether to trust it in the native prompt.")
    print(f'''cd {quote(str(path))} && claude --safe-mode --strict-mcp-config --settings '{{"disableAllHooks":true}}' ''')
    print("Then quit Claude Code and run tst-pulse --refresh. Use --use-claude-workspace to switch from a legacy path.")


def main():
    parser = argparse.ArgumentParser(prog="tst-pulse", description="Local AI subscription and usage monitoring")
    display = parser.add_mutually_exclusive_group()
    display.add_argument("--tui", action="store_true", help="interactive terminal dashboard")
    display.add_argument("--once", action="store_true", help="print one terminal snapshot")
    display.add_argument("--json", action="store_true", help="print normalized usage as JSON")
    display.add_argument("--doctor", action="store_true", help="check local provider connections")
    display.add_argument("--providers", action="store_true", help="list providers and passive CLI discovery")
    display.add_argument("--history", choices=("24h", "7d", "30d"), nargs="?", const="7d", help="show local history")
    display.add_argument("--clear-history", action="store_true", help="delete all locally recorded samples")
    display.add_argument("--claude-workspace", action="store_true", help="prepare the Claude usage directory")
    display.add_argument("--use-claude-workspace", action="store_true", help="select the dedicated Claude usage directory")
    display.add_argument("--provider", nargs=2, metavar=("ACTION", "ID"), help="add, remove, enable, disable, up or down")
    display.add_argument("--theme", choices=tuple(PALETTES), help="save a Catppuccin theme")
    display.add_argument("--widget", action="store_true", help="cache-only normalized Plasma view")
    display.add_argument("--setup-widget-monitor", action="store_true", help=argparse.SUPPRESS)
    display.add_argument("--diagnostic-export", action="store_true", help="print sanitized status JSON without polling")
    display.add_argument("--clear-cache", action="store_true", help="clear usage caches without changing credentials")
    display.add_argument("--pause", choices=("on", "off"), help="pause or resume polling in running interfaces")
    display.add_argument("--privacy", choices=("on", "off"), help="hide account labels")
    display.add_argument("--private-claude", action="store_true", help="enable native Claude only for a private installation")
    display.add_argument("--manual-claude", nargs=2, type=float, metavar=("SESSION", "WEEKLY"))
    display.add_argument("--prefer", metavar="ID")
    display.add_argument("--budget", nargs=2, metavar=("ID", "USD"))
    parser.add_argument("--tray", action="store_true", help="start minimized to tray")
    parser.add_argument("--refresh", action="store_true", help="request refresh, subject to cooldown")
    parser.add_argument("--demo", action="store_true", help="use isolated sample data")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args()
    if args.demo and any((args.doctor, args.providers, args.clear_history, args.claude_workspace,
                          args.use_claude_workspace, args.provider, args.theme, args.clear_cache, args.pause,
                          args.privacy, args.private_claude, args.manual_claude, args.prefer, args.budget,
                          args.setup_widget_monitor)):
        parser.error("this operation requires live mode")
    if args.setup_widget_monitor:
        from .startup import setup_widget_monitor
        try:
            setup_widget_monitor()
        except (OSError, subprocess.SubprocessError) as error:
            print(f"Could not set up TST Pulse background monitoring. {error}", file=sys.stderr)
            return 1
        return 0
    engine = Engine(demo=args.demo)
    try:
        if args.widget or args.diagnostic_export:
            from .presentation import export
            print(json.dumps(export(engine, diagnostics=args.diagnostic_export), ensure_ascii=True))
        elif args.private_claude:
            engine.configure(claude_native_private=True)
            print("Private native Claude enabled on this installation.")
        elif args.manual_claude:
            if any(not 0 <= value <= 100 for value in args.manual_claude):
                parser.error("Claude percentages must be between 0 and 100")
            engine.save_manual(*args.manual_claude)
        elif args.clear_cache:
            engine.clear_cache()
        elif args.pause or args.privacy:
            engine.configure(**({"paused": args.pause == "on"} if args.pause else {"privacy": args.privacy == "on"}))
        elif args.prefer:
            if not valid_id(args.prefer):
                parser.error("invalid provider ID")
            engine.configure(preferred=args.prefer)
        elif args.budget:
            from .model import amount
            key, raw = args.budget
            try:
                value = amount(float(raw))
            except ValueError:
                value = None
            if not valid_id(key) or value is None:
                parser.error("provide a valid provider and a nonnegative USD budget")
            previous = engine.settings.get("budgets")
            engine.configure(budgets=(previous if isinstance(previous, dict) else {}) | {key: value})
        elif args.providers:
            describe(engine)
        elif args.provider:
            action, key = args.provider
            if action not in ("add", "remove", "enable", "disable", "up", "down") or not valid_id(key):
                parser.error("unknown provider action or ID. Use --providers to see provider IDs.")
            engine.change_provider(action, key)
            print("Provider settings saved.")
        elif args.theme:
            engine.configure(theme=args.theme)
            print(f"Theme saved · {args.theme}")
        elif args.claude_workspace or args.use_claude_workspace:
            if args.use_claude_workspace:
                engine.configure(claude_cwd=None)
            setup_claude()
        elif args.clear_history:
            engine.history.clear()
            print("Local history cleared.")
        elif args.history:
            from .terminal import show_history
            show_history(engine, {"24h": 1, "7d": 7, "30d": 30}[args.history])
        elif args.doctor:
            doctor(engine)
        else:
            if args.refresh:
                engine.refresh(manual=True)
            if args.json:
                engine.refresh()
                engine.wait()
                views = engine.views()
                recommendation = engine.recommendation(views)
                if engine.settings.get("privacy"):
                    from .providers import identity
                    for view in views:
                        view["id"] = identity(view["id"])
                print(json.dumps({"demo": args.demo, "subscription_monthly_usd": subscription_total(views),
                                  "providers": views, "recommendation": recommendation}, indent=2))
            elif args.tui or args.once or args.refresh:
                from .terminal import show
                show(engine, interactive=args.tui)
            else:
                from .desktop import run
                return run(engine, start_hidden=args.tray)
    except KeyboardInterrupt:
        return 130
    except BrokenPipeError:
        return 0
    except (OSError, sqlite3.Error):
        print("TST Pulse could not access local application storage.", file=sys.stderr)
        return 1
    finally:
        engine.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
