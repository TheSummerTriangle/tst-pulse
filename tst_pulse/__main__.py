import argparse
import json
import sys

from . import __version__
from .engine import Engine
from .model import ProviderError


def doctor(engine):
    from .process import child_env, command, executable
    print(f"TST Pulse {__version__} · Provider diagnostics")
    for name in ("codex", "claude", "opencode"):
        try:
            path, location = executable(name, engine.settings)
            code, output = command([path, "--version"], env=child_env(path))
            import re
            match = re.search(r"\b\d+\.\d+\.\d+\b", output)
            version = match[0] if match and not code else "version unavailable"
            print(f"{name}  {version}  ·  {location}  ·  {path}")
        except ProviderError as err:
            print(f"{name}  {err.code}  ·  {err}")
    engine.refresh(manual=True)
    engine.wait()
    for view in engine.views():
        plan = f" · {view['account']}" if view["account"] else ""
        error = f" · {view['error']}" if view["error"] else ""
        print(f"{view['name']}  {view['connection']} / {view['freshness']}{plan}{error}")
        for row in view["windows"]:
            used = row["used"]
            value = f"{used:g}%" if used is not None else "—"
            print(f"  {row['name']}  {value}  ·  {row['reset_at'] or 'reset unavailable'}")


def main():
    parser = argparse.ArgumentParser(prog="tst-pulse", description="Local AI subscription usage for TST Research")
    display = parser.add_mutually_exclusive_group()
    display.add_argument("--tui", action="store_true", help="interactive terminal dashboard")
    display.add_argument("--once", action="store_true", help="print one terminal snapshot")
    display.add_argument("--json", action="store_true", help="print one normalized JSON snapshot")
    display.add_argument("--doctor", action="store_true", help="check binaries and provider connections")
    parser.add_argument("--refresh", action="store_true", help="request refresh, subject to cooldown")
    parser.add_argument("--demo", action="store_true", help="use isolated sample data")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args()
    if args.demo and args.doctor:
        parser.error("--doctor requires live-mode providers")
    engine = Engine(demo=args.demo)
    try:
        if args.refresh:
            engine.refresh(manual=True)
        if args.json:
            engine.refresh()
            engine.wait()
            print(json.dumps({"demo": args.demo, "providers": engine.views()}, indent=2))
        elif args.doctor:
            doctor(engine)
        elif args.tui or args.once or args.refresh:
            from .terminal import show
            show(engine, interactive=args.tui)
        else:
            from .desktop import run
            return run(engine)
    except KeyboardInterrupt:
        return 130
    except BrokenPipeError:
        return 0
    finally:
        engine.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
