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
    svg = console.export_svg(title="TST Pulse Terminal (Demo)", theme=terminal_theme, unique_id="tst-pulse-demo")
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

    app.setFont(QFont("Noto Sans", 10))
    widget = QQmlApplicationEngine()
    widget.rootContext().setContextProperty("demoData", export(engine))
    widget.loadData(b"""
        import QtQuick
        import QtQuick.Window
        import "Appearance.js" as Appearance
        Window {
            id: preview
            property string preset: "Minimal"
            property bool light: false
            visible: true
            width: 360
            height: meters.contentHeight + 44
            Rectangle {
                anchors.fill: parent
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: preview.light ? "#dce4ec" : "#141b2e" }
                    GradientStop { position: 1; color: preview.light ? "#f1e3dd" : "#363354" }
                }
            }
            PulseMeters {
                id: meters
                anchors.fill: parent
                anchors.margins: 22
                appearance: Appearance.preset(preview.preset)
                colors: demoData.palettes[preview.light ? "Latte" : "Mocha"]
                demo: true
                providers: demoData.providers
            }
        }
    """, QUrl.fromLocalFile(str(ROOT / "plasma/contents/ui/Preview.qml")))
    if not widget.rootObjects():
        return 1

    preview = widget.rootObjects()[0]
    captures = iter((preset, light) for preset in ("Minimal", "Glass", "Floating", "Classic")
                    for light in (False, True))

    def save_image(target, filename):
        image = target.grabWindow() if isinstance(target, QQuickWindow) else target.screen().grabWindow(target.winId())
        return image.save(str(docs / filename))

    def capture_widget():
        try:
            preset, light = next(captures)
        except StopIteration:
            app.exit(0)
            return
        preview.setProperty("preset", preset)
        preview.setProperty("light", light)
        filename = f"widget-{preset.lower()}-{'light' if light else 'dark'}.png"
        if preset == "Minimal" and not light:
            filename = "widget-demo.png"

        def save():
            if save_image(preview, filename):
                capture_widget()
            else:
                app.exit(1)

        QTimer.singleShot(80, save)

    def capture():
        if save_image(window, "desktop-demo.png"):
            capture_widget()
        else:
            app.exit(1)

    QTimer.singleShot(250, capture)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
