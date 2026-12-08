import os
from pathlib import Path
import signal
import sys
import sqlite3
import time

from PySide6.QtCore import QObject, Property, QTimer, QUrl, Qt, Signal, Slot
from PySide6.QtGui import QFont, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import additional, credentials, storage
from .engine import subscription_total
from .history import retention
from .model import ProviderError, label, latest_update, metric_text
from .process import executable
from .providers import PROVIDERS, configured, definition, identity, valid_id
from .presentation import provider_cards
from .startup import autostart_enabled, set_autostart
from .theme import PALETTES, palette

UI = Path(__file__).parent / "ui"
DASHBOARD_TITLES = ("Full", "Compact", "Hidden")


class Controller(QObject):
    changed = Signal()
    noticeChanged = Signal()
    pinnedChanged = Signal()
    settingsChanged = Signal()

    def __init__(self, engine, *, start_hidden=False):
        super().__init__()
        self.engine = engine
        self.data = []
        self.message = ""
        self.on_top = bool(engine.settings.get("pinned", False))
        self.window = None
        self.first_run = (not engine.demo and not engine.config.exists()
                          and not any(engine.root.glob("*.json")))
        self.start_hidden = start_hidden
        self.tray = None
        self.next_notice = 0
        self.last_history_error = ""
        self.current_theme = palette(engine.settings)
        self.provider_catalog = self.catalog()
        if self.engine.history:
            try:
                self.engine.history.prune(retention(self.engine.settings))
            except (OSError, sqlite3.Error):
                self.engine.history_error = "Local history could not be pruned."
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
        return "12:00 UTC" if self.demo else latest_update(self.data)

    @Property(bool, constant=True)
    def demo(self):
        return self.engine.demo

    @Property(str, notify=noticeChanged)
    def notice(self):
        return self.message

    @Property(bool, notify=pinnedChanged)
    def pinned(self):
        return self.on_top

    @Property(str, notify=changed)
    def subscriptionTotal(self):
        return f"${subscription_total(self.data):g}/mo"

    @Property("QVariantMap", notify=settingsChanged)
    def colors(self):
        return self.current_theme

    @Property("QStringList", constant=True)
    def themes(self):
        return list(PALETTES)

    @Property(str, notify=settingsChanged)
    def themeName(self):
        return next(name for name, colors in PALETTES.items() if colors == self.current_theme)

    @Property(str, notify=settingsChanged)
    def dashboardTitle(self):
        mode = self.engine.settings.get("dashboard_title")
        return mode if mode in DASHBOARD_TITLES else "Full"

    @Slot(str)
    def setDashboardTitle(self, mode):
        if self.demo or mode not in DASHBOARD_TITLES:
            return
        try:
            self.engine.configure(dashboard_title=mode)
        except OSError:
            self.set_notice("Could not save dashboard title preference")
        self.sync_settings()

    @Property(int, notify=settingsChanged)
    def retentionDays(self):
        return retention(self.engine.settings)

    @Property(bool, notify=settingsChanged)
    def notifications(self):
        return self.engine.settings.get("notifications", True) is True

    def catalog(self):
        entries = configured(self.engine.settings)
        if self.demo:
            return []
        order = {row["id"]: index for index, row in enumerate(entries)}
        enabled = {row["id"]: row["enabled"] for row in entries}
        prices = self.engine.settings.get("prices")
        prices = prices if isinstance(prices, dict) else {}
        rows = []
        for key in dict.fromkeys((*PROVIDERS, *order)):
            provider = definition(key)
            available = provider.transport
            detected = False
            if provider.cli:
                try:
                    _, location = executable(provider.cli, self.engine.settings)
                    available += " · " + location
                    detected = True
                except ProviderError:
                    available += f" · {provider.cli} unavailable"
            price = prices.get(key)
            if type(price) not in (float, int) or not 0 <= price <= 9999:
                price = provider.price
            rows.append({"id": key, "name": provider.name + (f" · {key.partition(':')[2]}" if ":" in key and not self.engine.settings.get("privacy") else ""),
                         "detected": detected, "kind": provider.kind, "enabled": enabled.get(key, False),
                         "added": key in order, "index": order.get(key, len(order)), "price": price,
                         "auth": provider.authentication, "transport": available,
                         "verification": provider.verification,
                         "unavailable_metrics": list(provider.unavailable_metrics)})
        return sorted(rows, key=lambda row: row["index"])

    @Property("QVariantList", notify=settingsChanged)
    def catalogRows(self):
        return self.provider_catalog

    def tick(self):
        previous = self.engine.settings
        if not self.first_run or self.start_hidden:
            self.engine.refresh()
        if previous is not self.engine.settings:
            self.sync_settings()
        self.deliver_notices()
        if self.engine.history_error != self.last_history_error:
            self.last_history_error = self.engine.history_error
            self.set_notice(self.last_history_error)
        if self.window is None or self.window.isVisible():
            self.update_view()

    def deliver_notices(self):
        now = time.monotonic()
        if self.tray is None or self.engine.settings.get("paused") or not self.notifications or now < self.next_notice:
            return
        self.next_notice = now + 10
        try:
            rows = self.engine.history.take_notices(self.engine.enabled())
        except (OSError, sqlite3.Error):
            self.engine.history_error = "Local notifications could not be read."
            return
        if rows:
            labels = {}
            for key, name, event in rows:
                labels.setdefault((key, name), []).append("reset" if event == "reset" else event + "%")
            lines = [f"{definition(key).name} · {name}: {', '.join(events)}"
                     for (key, name), events in labels.items()]
            self.tray.showMessage("TST Pulse", "\n".join(lines), QSystemTrayIcon.Information, 7500)

    def sync_settings(self):
        self.current_theme = palette(self.engine.settings)
        self.provider_catalog = self.catalog()
        self.settingsChanged.emit()

    def update_view(self):
        views = list(provider_cards(self.engine.views(), self.current_theme))
        for view in views:
            view["status"], view["tone"] = label(view, self.current_theme)
        if self.data != views:
            self.data = views
            self.changed.emit()

    @Property(bool, notify=settingsChanged)
    def firstRun(self):
        return self.first_run

    @Property("QVariantMap", notify=settingsChanged)
    def options(self):
        opts = {name: bool(self.engine.settings.get(name)) for name in
                ("privacy", "paused", "remaining", "absolute_reset", "comfortable")}
        return opts | {
            "autostart": not self.demo and autostart_enabled(),
            "background_monitoring": bool(self.engine.settings.get("background_monitoring", True)),
        }

    @Property(str, notify=changed)
    def recommendation(self):
        return self.engine.recommendation(self.data)

    @Slot("QVariantList")
    def finishOnboarding(self, keys):
        self.engine.configure(providers=[{"id": key, "enabled": True} for key in keys if valid_id(key)])
        self.first_run = False
        self.sync_settings()
        self.tick()

    @Slot(str)
    def toggleOption(self, name):
        if self.demo or name not in self.options:
            return
        try:
            if name == "autostart":
                set_autostart(not self.options[name])
            else:
                self.engine.configure(**{name: not self.options[name]})
            self.sync_settings()
            self.update_view()
        except OSError:
            self.settingsChanged.emit()
            self.set_notice("Could not save preference")

    @Slot(str)
    def prefer(self, key):
        if valid_id(key) and not self.demo:
            self.engine.configure(preferred=key)
            self.changed.emit()
            self.set_notice("Preferred provider saved")

    @Slot(str, float)
    def budget(self, key, usd):
        if valid_id(key) and not self.demo and 0 <= usd <= 1000000:
            previous = self.engine.settings.get("budgets")
            self.engine.configure(budgets=(previous if isinstance(previous, dict) else {}) | {key: usd})
            self.update_view()

    @Slot(str, str)
    def addAccount(self, base, alias):
        key = base + ":" + alias
        if alias and valid_id(key) and not self.demo:
            self.providerAction("add", key)
        else:
            self.set_notice("Use a lowercase alias, such as work")

    @Slot(str, str, str, str)
    def manualClaude(self, session, weekly, session_reset, weekly_reset):
        if self.demo:
            return
        try:
            values = [float(value) if value.strip() else None for value in (session, weekly)]
            from .model import timestamp
            resets = [timestamp(value.strip()) if value.strip() else None for value in (session_reset, weekly_reset)]
            if (not any(value is not None for value in values)
                    or any(value is not None and not 0 <= value <= 100 for value in values)
                    or any(raw.strip() and not value for raw, value in zip((session_reset, weekly_reset), resets))):
                raise ValueError
            self.engine.save_manual(*values, *resets)
            self.update_view()
            self.set_notice("Claude snapshot saved")
        except (ValueError, OSError):
            self.set_notice("Enter valid percentages and ISO reset times")

    @Slot()
    def clearCache(self):
        if not self.demo:
            self.engine.clear_cache()
            self.update_view()
            self.set_notice("Usage cache cleared")

    @Slot(str, str)
    def providerAction(self, action, key):
        if self.demo or not valid_id(key):
            return
        try:
            self.engine.change_provider(action, key)
        except OSError:
            self.set_notice("Could not save provider settings")
            return
        self.sync_settings()
        self.tick()

    @Slot(str, str, result=str)
    def saveManagementKey(self, key, value):
        if self.demo or not valid_id(key) or identity(key) != "openrouter":
            return "Management key is unavailable."
        settings = {"_account_alias": key.partition(":")[2]}
        try:
            self.engine.wait()
            credentials.save_management_key(value.strip(), settings)
            self.engine.reload()
            self.engine.refresh_key("router-credits" + key[len("openrouter"):], force=True)
            self.engine.wait()
            self.sync_settings()
            self.update_view()
        except ProviderError as error:
            return str(error)
        except OSError:
            return "The management API key could not be saved."
        return "Management key saved · Credits refreshed."

    @Slot(str, result=str)
    def removeManagementKey(self, key):
        if self.demo or not valid_id(key) or identity(key) != "openrouter":
            return "Management key is unavailable."
        try:
            credentials.remove_management_key({"_account_alias": key.partition(":")[2]})
            self.engine.reload()
            self.sync_settings()
            self.update_view()
        except OSError:
            return "The management API key could not be removed."
        return "Management key removed."

    @Slot(str, str, result=str)
    def testManagementKey(self, key, value):
        if self.demo or not valid_id(key) or identity(key) != "openrouter":
            return "Management key is unavailable."
        settings = {"_account_alias": key.partition(":")[2]}
        try:
            candidate = value.strip() or credentials.management_key(settings)
            if not candidate:
                return "Enter a management API key."
            snapshot = additional.openrouter_credits_with_key(candidate)
        except ProviderError as error:
            return str(error)
        balance = next((row.value for row in snapshot.metrics if row.name == additional.OPENROUTER_BALANCE), None)
        if balance is None:
            return "Connection successful."
        return f"Connection successful · {metric_text(balance, 'usd')} available."

    @Slot(str, float)
    def savePrice(self, key, price):
        if self.demo or not valid_id(key) or definition(key).price is None or not 0 <= price <= 9999:
            return
        try:
            path = self.engine.config
            with storage.lock(path.with_suffix(".lock")):
                settings = storage.read(path)
                prices = settings.get("prices")
                prices = prices if isinstance(prices, dict) else {}
                settings.update(prices=prices | {key: round(price, 2)})
                storage.write(path, settings)
            self.engine.reload()
        except OSError:
            self.set_notice("Could not save monthly price")
            return
        self.sync_settings()
        self.update_view()

    @Slot(str, int, bool)
    def savePreferences(self, theme, days, notifications):
        if self.demo or theme not in PALETTES or not 0 <= days <= 365:
            return
        try:
            self.engine.configure(theme=theme, retention_days=days, notifications=notifications)
            self.engine.history.prune(days)
        except (OSError, sqlite3.Error):
            self.set_notice("Could not update local preferences")
        self.sync_settings()
        self.update_view()

    @Slot()
    def clearHistory(self):
        if self.engine.history:
            try:
                self.engine.history.clear()
            except (OSError, sqlite3.Error):
                self.set_notice("Could not clear local history")
            else:
                self.set_notice("Local history cleared")

    @Slot(str, int, result="QVariantList")
    def history(self, key, days):
        if self.demo or key not in self.engine.enabled() or days not in (1, 7, 30):
            return []
        try:
            rows = self.engine.history.series(key, days)
        except (OSError, sqlite3.Error):
            self.set_notice("Could not read local history")
            return []
        for row in rows:
            value = row["points"][-1][1]
            row["last"] = f"{value:g}%" if row["unit"] == "percent" else metric_text(value, row["unit"])
        return rows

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

    @Slot()
    def save(self):
        if self.demo or self.first_run or self.window is None:
            return
        window = self.window
        geometry = {axis: getattr(window, axis)() for axis in ("x", "y", "width", "height")}
        try:
            storage.update_config(window=geometry, pinned=self.pinned)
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


def run(engine, *, start_hidden=False):
    # Qt's Wayland toplevel protocol leaves absolute positioning to the compositor.
    if os.environ.get("DISPLAY") and "QT_QPA_PLATFORM" not in os.environ:
        os.environ["QT_QPA_PLATFORM"] = "xcb"
    os.environ.setdefault("QT_QUICK_BACKEND", "software")
    QApplication.setAttribute(Qt.AA_DisableSessionManager)
    app = QApplication([sys.argv[0], "-name", "tst-pulse"])
    app.setApplicationName("TST Pulse")
    app.setDesktopFileName("tst-pulse")
    app.setFont(QFont("JetBrains Mono", 10))
    icon = QIcon(str(UI / "tst-pulse.svg"))
    app.setWindowIcon(icon)

    if engine.demo:
        return run_window(app, engine, start_hidden)

    address = str(engine.root / ".desktop.sock")
    with storage.lock(engine.root / ".desktop.lock", blocking=False) as acquired:
        if not acquired:
            if start_hidden:
                return 0
            client = QLocalSocket()
            # The first launcher may have taken the lock just before opening its socket.
            deadline = time.monotonic() + 1
            while time.monotonic() < deadline:
                client.connectToServer(address)
                if client.waitForConnected(100):
                    client.disconnectFromServer()
                    return 0
                time.sleep(0.05)
            print("Could not open the running TST Pulse window.", file=sys.stderr)
            return 1

        server = QLocalServer()
        server.setSocketOptions(QLocalServer.UserAccessOption)
        QLocalServer.removeServer(address)
        if not server.listen(address):
            print(f"Could not open the TST Pulse desktop socket: {server.errorString()}", file=sys.stderr)
            return 1
        try:
            return run_window(app, engine, start_hidden, server)
        finally:
            server.close()


def run_window(app, engine, start_hidden, server=None):
    controller = Controller(engine, start_hidden=start_hidden)
    qml = QQmlApplicationEngine()
    controller.setParent(qml)
    qml.rootContext().setContextProperty("pulse", controller)
    qml.load(QUrl.fromLocalFile(str(UI / "Main.qml")))
    if not qml.rootObjects():
        return 1

    window = qml.rootObjects()[0]
    controller.window = window
    restore(window, engine.settings, app)
    tray = QSystemTrayIcon(app.windowIcon(), app)
    tray.setToolTip("TST Pulse · Demo" if engine.demo else "TST Pulse")
    menu = QMenu()

    def sync_close_behavior():
        keep_running = controller.options["background_monitoring"] and QSystemTrayIcon.isSystemTrayAvailable()
        window.setProperty("closeToTray", keep_running)

    def show_window():
        sync_close_behavior()
        controller.update_view()
        window.show()
        window.raise_()
        window.requestActivate()

    def toggle_window():
        if window.isVisible():
            controller.save()
            window.hide()
        else:
            show_window()

    if server is not None:
        def activate():
            while server.hasPendingConnections():
                server.nextPendingConnection().deleteLater()
            show_window()

        server.newConnection.connect(activate)

    menu.addAction("Show / hide", toggle_window)
    menu.addAction("Refresh", controller.refresh)
    pin = menu.addAction("Always on top", controller.togglePinned)
    pin.setCheckable(True)
    pin.setChecked(controller.pinned)
    controller.pinnedChanged.connect(lambda: pin.setChecked(controller.pinned))
    menu.addSeparator()
    # An explicit quit must bypass the window's close-to-tray handler.
    menu.addAction("Quit", lambda: app.exit(0))
    tray.setContextMenu(menu)
    tray.activated.connect(lambda reason: toggle_window() if reason == QSystemTrayIcon.Trigger else None)
    tray.show()
    if not controller.demo and QSystemTrayIcon.supportsMessages():
        controller.tray = tray
    controller.settingsChanged.connect(sync_close_behavior)
    sync_close_behavior()
    app.aboutToQuit.connect(controller.save)
    if not start_hidden:
        window.show()

    exit_signal = None

    def request_quit(signum, _frame):
        nonlocal exit_signal
        exit_signal = signum

    def check_quit():
        if exit_signal is not None:
            app.exit(130 if exit_signal == signal.SIGINT else 0)

    # The existing Python timer gives signal handlers a turn inside Qt's event loop.
    controller.timer.timeout.connect(check_quit)
    previous = {signum: signal.signal(signum, request_quit) for signum in (signal.SIGINT, signal.SIGTERM)}
    try:
        return app.exec()
    finally:
        controller.timer.stop()
        for signum, handler in previous.items():
            signal.signal(signum, handler)
        tray.hide()
