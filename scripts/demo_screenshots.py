#!/usr/bin/env python3
"""Render deterministic demo screenshots from the actual desktop and terminal views."""
import io
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"


def main():
    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtGui import QFont
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtWidgets import QApplication
    from rich.console import Console
    from rich.terminal_theme import TerminalTheme

    from tst_pulse.desktop import Controller, UI
    from tst_pulse.engine import Engine
    from tst_pulse.presentation import export
    from tst_pulse.terminal import dashboard
    from tst_pulse.theme import palette

    docs = ROOT / "docs"
    docs.mkdir(exist_ok=True)
    engine = Engine(demo=True)
    colors = palette({})
    console = Console(record=True, width=81, force_terminal=True, color_system="truecolor",
                      no_color=False, file=io.StringIO())
    console.print(dashboard(engine.views(), 81, demo=True, interactive=True, colors=colors,
                            recommendation=engine.recommendation(engine.views())))
    terminal_theme = TerminalTheme((24, 24, 37), (205, 214, 244), [(0, 0, 0)] * 8)
    svg = console.export_svg(title="TST Pulse Terminal · Demo", theme=terminal_theme, unique_id="tst-pulse-demo")
    svg = re.sub(r"@font-face\s*\{[^}]*\}", "", svg)
    svg = svg.replace("Fira Code", "JetBrains Mono")
    (docs / "terminal-demo.svg").write_text("\n".join(line.rstrip() for line in svg.splitlines()) + "\n", encoding="utf-8")

    app = QApplication([])
    app.setFont(QFont("JetBrains Mono", 10))
    controller = Controller(engine)
    qml = QQmlApplicationEngine()
    controller.setParent(qml)
    qml.rootContext().setContextProperty("pulse", controller)
    qml.load(QUrl.fromLocalFile(str(UI / "Main.qml")))
    if not qml.rootObjects():
        return 1
    window = qml.rootObjects()[0]
    controller.window = window
    window.show()

    widget = QQmlApplicationEngine()
    widget.rootContext().setContextProperty("demoProviders", export(engine)["providers"])
    widget.loadData(b"""
        import QtQuick
        import QtQuick.Window
        Window {
            visible: true; width: 380; height: 455; color: "#1e1e2e"
            PulseMeters { anchors.fill: parent; demo: true; providers: demoProviders }
        }
    """, QUrl.fromLocalFile(str(ROOT / "plasma/contents/ui/Preview.qml")))
    if not widget.rootObjects():
        return 1

    def capture():
        ok = True
        for target, filename in ((window, "desktop-demo.png"), (widget.rootObjects()[0], "widget-demo.png")):
            image = target.grabWindow() if isinstance(target, QQuickWindow) else target.screen().grabWindow(target.winId())
            ok &= not image.isNull() and image.save(str(docs / filename))
        app.exit(0 if ok else 1)

    QTimer.singleShot(350, capture)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
