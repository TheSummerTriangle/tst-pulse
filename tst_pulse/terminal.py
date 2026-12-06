import os
import select
import sys
import termios
import tty

from rich.console import Console, Group
from rich.constrain import Constrain
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .model import label, latest_update, usage_color

BLUE = "#89b4fa"
TEXT = "#cdd6f4"
SUBTEXT = "#a6adc8"
BASE = "#1e1e2e"
SURFACE = "#313244"


def dashboard(views, width, *, demo=False, interactive=False, notice=""):
    width = min(width, 94)
    compact = width < 48
    bar_width = 8 if width < 45 else min(30, max(10, width - 42))
    title = Text.assemble(("✦  ", BLUE), ("TST Pulse", f"bold {TEXT}"), ("  ·  DEMO" if demo else "", BLUE))
    panels = [title]
    for view in views:
        status, tone = label(view)
        caption = Text.assemble((view["name"], f'bold {view["accent"]}'), (f"  {status}", tone))
        cells = Table.grid(expand=True, padding=(0, 1))
        cells.add_column(ratio=1, style=TEXT)
        if width >= 36:
            cells.add_column(no_wrap=True)
        cells.add_column(width=5, justify="right", no_wrap=True, style=TEXT)
        cells.add_column(width=10, justify="right", no_wrap=True, style=SUBTEXT)
        for window in view["windows"]:
            used = window["used"]
            paint = usage_color(used)
            if window["freshness"] == "stale":
                paint = "#f9e2af"
            filled = round(bar_width * used / 100) if used is not None else 0
            bar = Text("━" * filled, paint) + Text("━" * (bar_width - filled), SURFACE)
            value = f"{used:g}%" if used is not None else "—"
            name = window["name"] + (" *" if window["freshness"] == "stale" else "")
            if width < 36:
                cells.add_row(Text(name), value, window["countdown"])
                cells.add_row(bar, "", "")
            else:
                cells.add_row(Text(name), bar, value, window["countdown"])
        details = f'${view["price"]:g}/mo'
        if view["account"]:
            details = f'{view["account"]}  ·  {details}'
        body = [Text(details, SUBTEXT), cells]
        if view["error"]:
            body.append(Text(view["error"], "#f38ba8"))
        panels.append(Panel(Group(*body), title=caption, title_align="left", style=f"{TEXT} on {BASE}",
                            border_style=SURFACE, padding=(0, 0 if compact else 1)))
    updated = latest_update(views)
    footer = f"Updated {updated}"
    if any(w["freshness"] == "stale" for p in views for w in p["windows"]):
        footer += "  ·  * last known"
    if interactive:
        footer += "  ·  r refresh  q quit"
    if notice:
        footer += f"  ·  {notice}"
    panels.append(Text(footer, SUBTEXT))
    return Constrain(Group(*panels), width)


def show(engine, interactive=False):
    console = Console()
    if not interactive or not (sys.stdin.isatty() and sys.stdout.isatty()):
        engine.refresh()
        engine.wait()
        console.print(dashboard(engine.views(), console.width, demo=engine.demo))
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
                draw = engine.views(), console.width, notice
                if draw != previous_draw:
                    views, width, message = draw
                    live.update(dashboard(views, width, demo=engine.demo, interactive=True, notice=message),
                                refresh=True)
                    previous_draw = draw
                ready, _, _ = select.select([fd], [], [], 1)
                if ready:
                    key = os.read(fd, 1).lower()
                    if key in (b"q", b"\x04", b""):
                        return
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
