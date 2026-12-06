import os
from pathlib import Path
import sys

from PySide6.QtCore import QObject, Property, QTimer, QUrl, Qt, Signal, Slot
from PySide6.QtGui import QFont, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import storage
from .model import PROVIDERS, label, latest_update, usage_color

UI = Path(__file__).parent / "ui"


class Controller(QObject):
    changed = Signal()
    noticeChanged = Signal()
    pinnedChanged = Signal()

    def __init__(self, engine):
        super().__init__()
        self.engine = engine
        self.data = []
        self.message = ""
        self.on_top = bool(engine.settings.get("pinned", False))
        self.window = None
        self.timer = QTimer(self, interval=1000)
        self.timer.timeout.connect(self.tick)
        self.notice_timer = QTimer(self, interval=4500, singleShot=True)
        self.notice_timer.timeout.connect(lambda: self.set_notice(""))
        self.tick()
        self.timer.start()

    @Property("QVariantList", notify=changed)
    def providers(self):
        return self.data

    @Property(str, notify=changed)
    def updated(self):
        return latest_update(self.data)

    @Property(bool, constant=True)
    def demo(self):
        return self.engine.demo

    @Property(str, notify=noticeChanged)
    def notice(self):
        return self.message

    @Property(bool, notify=pinnedChanged)
    def pinned(self):
        return self.on_top

    def tick(self):
        self.engine.refresh()
        if self.window is not None and not self.window.isVisible():
            return
        self.update_view()

    def update_view(self):
        views = self.engine.views()
        for view in views:
            view["status"], view["tone"] = label(view)
            for row in view["windows"]:
                row["value"] = f'{row["used"]:g}%' if row["used"] is not None else "—"
                row["color"] = usage_color(row["used"])
                if row["freshness"] == "stale":
                    row["color"] = "#f9e2af"
        if self.data != views:
            self.data = views
            self.changed.emit()

    def set_notice(self, message):
        self.message = message
        self.noticeChanged.emit()
        if message:
            self.notice_timer.start()

    @Slot()
    def refresh(self):
        if self.demo:
            self.set_notice("Demo data")
        else:
            started = self.engine.refresh(manual=True)
            self.set_notice("Refresh requested" if started else "Refresh in progress or cooling down")
        self.update_view()

    @Slot()
    def togglePinned(self):
        self.on_top = not self.on_top
        self.pinnedChanged.emit()
        self.save()

    @Slot(float, float, float)
    def savePrices(self, codex, claude, go):
        prices = dict(zip(PROVIDERS, (round(codex, 2), round(claude, 2), round(go, 2))))
        if all(0 <= price <= 9999 for price in prices.values()):
            self.engine.settings["prices"] = prices
            self.save()
            self.update_view()

    def save(self):
        if self.demo or self.window is None:
            return
        window = self.window
        geometry = {axis: getattr(window, axis)() for axis in ("x", "y", "width", "height")}
        try:
            storage.update_config(window=geometry, pinned=self.pinned, prices=self.engine.settings.get("prices", {}))
        except OSError:
            self.set_notice("Could not save settings")


def restore(window, settings, app):
    saved = settings.get("window")
    if not isinstance(saved, dict):
        return
    values = [saved.get(key) for key in ("x", "y", "width", "height")]
    if not all(type(value) is int and abs(value) < 100_000 for value in values):
        return
    x, y, width, height = values
    for screen in app.screens():
        available = screen.availableGeometry()
        if available.contains(x + 25, y + 25):
            window.setGeometry(x, y, min(width, available.width()), min(height, available.height()))
            return


def run(engine):
    # Qt's Wayland toplevel protocol leaves absolute positioning to the compositor.
    if os.environ.get("DISPLAY") and "QT_QPA_PLATFORM" not in os.environ:
        os.environ["QT_QPA_PLATFORM"] = "xcb"
    os.environ.setdefault("QT_QUICK_BACKEND", "software")
    app = QApplication([sys.argv[0], "-name", "tst-pulse"])
    app.setApplicationName("TST Pulse")
    app.setDesktopFileName("tst-pulse")
    app.setQuitOnLastWindowClosed(False)
    app.setFont(QFont("JetBrains Mono", 10))
    icon = QIcon(str(UI / "tst-pulse.svg"))
    app.setWindowIcon(icon)

    controller = Controller(engine)
    qml = QQmlApplicationEngine()
    qml.rootContext().setContextProperty("pulse", controller)
    qml.load(QUrl.fromLocalFile(str(UI / "Main.qml")))
    if not qml.rootObjects():
        return 1

    window = qml.rootObjects()[0]
    controller.window = window
    restore(window, engine.settings, app)
    tray = QSystemTrayIcon(icon, app)
    tray.setToolTip("TST Pulse · Demo" if engine.demo else "TST Pulse")
    menu = QMenu()

    def toggle_window():
        if window.isVisible():
            controller.save()
            window.hide()
        else:
            controller.update_view()
            window.show()
            window.raise_()
            window.requestActivate()

    menu.addAction("Show / hide", toggle_window)
    menu.addAction("Refresh", controller.refresh)
    pin = menu.addAction("Always on top", controller.togglePinned)
    pin.setCheckable(True)
    pin.setChecked(controller.pinned)
    controller.pinnedChanged.connect(lambda: pin.setChecked(controller.pinned))
    menu.addSeparator()
    menu.addAction("Quit", app.quit)
    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: toggle_window() if reason == QSystemTrayIcon.Trigger else None)
    tray_available = QSystemTrayIcon.isSystemTrayAvailable()
    if tray_available:
        tray.show()
    window.setProperty("closeToTray", tray_available)
    window.closing.connect(lambda _event: controller.save())
    if not tray_available:
        app.setQuitOnLastWindowClosed(True)
    app.aboutToQuit.connect(controller.save)
    window.show()
    result = app.exec()
    tray.hide()
    return result
