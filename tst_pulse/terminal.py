import os
import select
import sys
import termios
import tty

from rich.console import Console, Group
from rich.constrain import Constrain
from rich.live import Live
from rich.table import Table
from rich.text import Text

from .engine import subscription_total
from .model import label, latest_update, metric_text
from .theme import palette


def dashboard(views, width, *, demo=False, interactive=False, notice="", colors=None, recommendation=""):
    colors = colors or palette({})
    width = min(width, 94)
    compact = width < 48
    bar_width = 8 if width < 45 else min(30, max(10, width - 42))
    blue, ink, muted = (colors[name] for name in ("blue", "text", "muted"))
    title = Text.assemble(("TST Pulse", f"bold {ink}"), ("  Demo data" if demo else "", blue))
    sections = [title]
    if recommendation:
        sections.append(Text(recommendation, muted))
    for view in views:
        status, tone = label(view, colors)
        caption = Text.assemble((view["name"], f'bold {view["accent"]}'), (f"  {status}", tone))
        cells = Table.grid(expand=True, padding=(0, 1))
        cells.add_column(ratio=1, style=ink)
        if width >= 36:
            cells.add_column(no_wrap=True)
        cells.add_column(width=9, justify="right", no_wrap=True, style=ink)
        cells.add_column(width=10, justify="right", no_wrap=True, style=muted)
        for window in view["windows"]:
            used = window["fill"]
            filled = round(bar_width * used / 100) if used is not None else 0
            bar = Text("━" * filled, window["color"]) + Text("━" * (bar_width - filled), colors["surface"])
            value = window["display"]
            name = window["name"] + (" (stale)" if window["freshness"] == "stale" else "")
            if window.get("estimate"):
                name += " (est. " + window["estimate"] + ")"
            reset = "" if window["countdown"] == "—" else window["countdown"]
            if width < 36:
                cells.add_row(Text(name), value, reset)
                if used is not None:
                    cells.add_row(bar, "", "")
            else:
                cells.add_row(Text(name), bar if used is not None else "", value, reset)
        sections.extend((Text(), caption))
        if view["account"]:
            sections.append(Text(view["account"], muted))
        if view["windows"]:
            sections.append(cells)
        if view["metrics"]:
            metrics = Table.grid(expand=True, padding=(0, 1))
            metrics.add_column(ratio=1, style=ink)
            metrics.add_column(justify="right", no_wrap=True)
            for row in view["metrics"]:
                name = row["name"] + (" (stale)" if row["freshness"] == "stale" else "")
                metrics.add_row(Text(name), Text(row["display"], row["color"]))
            sections.append(metrics)
        if view["error"]:
            sections.append(Text(view["error"], colors["red"]))
    if not views:
        sections.append(Text("No enabled providers. Use --providers to list available integrations.", muted))
    footer = [f"${subscription_total(views):g}/mo subscriptions"] if views else []
    if not demo:
        updated = latest_update(views)
        if updated != "—":
            footer.insert(0, f"Updated {updated}")
    if notice:
        footer.append(notice)
    if interactive:
        footer.append("r refresh   p pause   q quit")
    if footer:
        sections.extend((Text(), Text(("\n" if compact else "    ").join(footer), muted)))
    return Constrain(Group(*sections), width)


def show(engine, interactive=False):
    console = Console()
    if not interactive or not (sys.stdin.isatty() and sys.stdout.isatty()):
        engine.refresh()
        engine.wait()
        views = engine.views()
        console.print(dashboard(views, console.width, demo=engine.demo, colors=palette(engine.settings),
                                recommendation=engine.recommendation(views)))
        return
    fd = sys.stdin.fileno()
    previous = termios.tcgetattr(fd)
    notice = ""
    try:
        tty.setcbreak(fd)
        with Live(console=console, auto_refresh=False, screen=True) as live:
            previous_draw = None
            while True:
                engine.refresh()
                draw = engine.views(), console.width, notice or ("Paused" if engine.settings.get("paused") else engine.history_error), palette(engine.settings)
                if draw != previous_draw:
                    views, width, message, colors = draw
                    live.update(dashboard(views, width, demo=engine.demo, interactive=True,
                                          notice=message, colors=colors, recommendation=engine.recommendation(views)), refresh=True)
                    previous_draw = draw
                ready, _, _ = select.select([fd], [], [], 1)
                if ready:
                    key = os.read(fd, 1).lower()
                    if key in (b"q", b"\x04", b""):
                        return
                    if key == b"p" and not engine.demo:
                        engine.configure(paused=not engine.settings.get("paused"))
                        notice = ""
                    if key == b"r":
                        if engine.demo:
                            notice = "Demo"
                        elif engine.refresh(manual=True):
                            notice = "Refresh requested"
                        else:
                            notice = "Refresh in progress or cooling down"
    except KeyboardInterrupt:
        pass
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, previous)


def sparkline(points, peak, width):
    levels = "▁▂▃▄▅▆▇█"
    bars = [" "] * width
    for x, value in points:
        column = min(width - 1, int(x * (width - 1)))
        bars[column] = levels[round(7 * value / peak)] if peak else levels[0]
    return "".join(bars)


def show_history(engine, days):
    console = Console()
    colors = palette(engine.settings)
    period = {1: "24 hours", 7: "Seven days", 30: "Thirty days"}[days]
    console.print(Text(f"TST Pulse usage history ({period.lower()})" + ("  Demo data" if engine.demo else ""), colors["blue"]))
    if engine.demo:
        console.print("Demo snapshots are excluded from history.")
        return
    for view in engine.views():
        series = engine.history.series(view["id"], days)
        console.print(Text(view["name"], view["accent"]))
        for row in series:
            ceiling = 100 if row["unit"] == "percent" else row["peak"]
            value = row["points"][-1][1]
            display = f"{value:g}%" if row["unit"] == "percent" else metric_text(value, row["unit"])
            print_row = Text.assemble((row["name"] + "  ", colors["text"]),
                                      (sparkline(row["points"], ceiling, 25), colors["blue"]),
                                      ("  " + display, colors["muted"]))
            console.print(print_row)
        if not series:
            console.print(Text("No samples in this period", colors["muted"]))
