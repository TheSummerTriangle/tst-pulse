import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class DesktopSmoke(unittest.TestCase):
    def test_qml_metrics_popups_and_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = os.environ | {
                "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
                **{key: str(Path(tmp) / key) for key in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME")},
            }
            run = subprocess.run([sys.executable, "-c", SCENARIO], env=env,
                                 capture_output=True, text=True, timeout=15)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertNotIn("TypeError", run.stderr)


SCENARIO = '''
import os
import time
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QEvent, QMetaObject, QObject, QUrl, Qt
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtWidgets import QApplication

from tst_pulse import storage
from tst_pulse.additional import local_usage_path
from tst_pulse.desktop import Controller, UI
from tst_pulse.engine import Engine

storage.update_config(providers=[{"id": "local", "enabled": True}], theme="Latte")
storage.write(local_usage_path(), {"input_tokens": 4500, "output_tokens": 751, "requests": 4})
engine = Engine()
app = QApplication([])
qml = QQmlApplicationEngine()
try:
    controller = Controller(engine)
    controller.setParent(qml)
    assert any(row["name"] == "Google Antigravity" and not row["added"] for row in controller.catalogRows)
    engine.wait()
    controller.tick()
    assert controller.providers[0]["metrics"][2]["display"] == "4 req"

    qml.rootContext().setContextProperty("pulse", controller)
    qml.load(QUrl.fromLocalFile(str(UI / "Main.qml")))
    window = qml.rootObjects()[0]
    assert isinstance(window, QQuickWindow)
    window.setWidth(335)
    window.show()
    controller.window = window
    app.processEvents()
    for name in ("pulseSettings", "pulseHistory"):
        popup = window.findChild(QObject, name)
        assert QMetaObject.invokeMethod(popup, "open")
        app.processEvents()
        assert popup.property("visible")
        QMetaObject.invokeMethod(popup, "close")

    assert controller.history("local", 1)[0]["points"]
    controller.providerAction("disable", "local")
    assert controller.providers == []
    controller.providerAction("enable", "local")
    assert len(controller.providers) == 1
    controller.savePreferences("Frappé", 7, False)
    assert controller.themeName == "Frappé" and controller.retentionDays == 7 and not controller.notifications
    assert controller.dashboardTitle == "Full"
    for title in ("Compact", "Hidden"):
        controller.setDashboardTitle(title)
        app.processEvents()
        assert controller.dashboardTitle == storage.read(engine.config)["dashboard_title"] == title
        assert window.title() == "TST Pulse" and not window.flags() & Qt.FramelessWindowHint
    controller.togglePinned()
    assert window.flags() & Qt.WindowStaysOnTopHint

    # Exercise the desktop projection and the meter at the minimum and standard widths.
    os.environ.pop("OPENROUTER_MANAGEMENT_KEY", None)
    now = time.time()
    window_name = "Daily free requests"
    allowance = "Daily free allowance"
    spending = "Daily key spending"
    storage.write(engine.root / "openrouter.json", {
        "attempted_at": now, "updated_at": now, "reported": [window_name, allowance, spending],
        "windows": {window_name: {"used": 33, "updated_at": now}},
        "metrics": {
            allowance: {"value": 73, "consumed": 24, "unit": "requests", "kind": "count", "updated_at": now},
            spending: {"value": 0.21, "unit": "usd", "kind": "spend", "updated_at": now},
        },
    })
    storage.update_config(providers=[{"id": "openrouter", "enabled": True}], remaining=True)
    controller.tick()
    app.processEvents()
    card, = controller.providers
    assert card["metrics"] == []
    daily, = card["windows"]
    assert (daily["name"], daily["display"], daily["fill"]) == ("Daily", "67%", 33)
    assert daily["detail"] == "24 req used of 73 req\\nDaily key spending $0.21"

    def descendants(item):
        yield item
        for child in item.childItems():
            yield from descendants(child)

    for width in (330, 480):
        window.setWidth(width)
        app.processEvents()
        meter, = [item for item in descendants(window.contentItem()) if item.objectName() == "desktopUsageMeter"]
        items = {item.objectName(): item for item in meter.childItems()}
        track, value = items["desktopUsageTrack"], items["desktopUsageValue"]
        assert value.property("text") == "67%"
        gap = value.x() + value.width() - value.implicitWidth() - (track.x() + track.width())
        assert 10 <= gap <= 28, gap
        assert value.width() >= value.implicitWidth()

    codex_windows = ("Five-hour", "Weekly")
    storage.write(engine.root / "codex.json", {
        "attempted_at": now, "updated_at": now, "reported": list(codex_windows),
        "windows": {name: {"used": 33, "updated_at": now, "reset_at": now + 7200} for name in codex_windows},
    })
    storage.update_config(providers=[{"id": "codex", "enabled": True}], remaining=False)

    def with_estimates(view, _state, _now):
        for usage in view["windows"]:
            usage["estimate"] = "45m 00s"

    with patch.object(engine, "add_forecasts", side_effect=with_estimates):
        controller.tick()
        app.processEvents()
        assert all(row["estimate"] == "45m 00s" for row in controller.providers[0]["windows"])
        meters = [item for item in descendants(window.contentItem()) if item.objectName() == "desktopUsageMeter"]
        labels = [next(child.property("text") for child in meter.childItems()
                       if (child.property("text") or "").startswith(codex_windows)) for meter in meters]
        assert labels == list(codex_windows), labels
finally:
    qml.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    engine.close()
'''
