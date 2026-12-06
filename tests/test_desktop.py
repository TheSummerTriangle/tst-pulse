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
from PySide6.QtCore import QCoreApplication, QEvent, QMetaObject, QObject, QUrl, Qt
from PySide6.QtQml import QQmlApplicationEngine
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
    engine.wait()
    controller.tick()
    assert controller.providers[0]["metrics"][2]["display"] == "4 req"

    qml.rootContext().setContextProperty("pulse", controller)
    qml.load(QUrl.fromLocalFile(str(UI / "Main.qml")))
    window = qml.rootObjects()[0]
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
    for theme in ("Mocha", "Macchiato", "Frappé", "Latte"):
        controller.savePreferences(theme, 7, False)
        app.processEvents()
        assert controller.themeName == theme and controller.retentionDays == 7 and not controller.notifications
    assert controller.dashboardTitle == "Full"
    for title in ("Compact", "Hidden"):
        controller.setDashboardTitle(title)
        app.processEvents()
        assert controller.dashboardTitle == storage.read(engine.config)["dashboard_title"] == title
        assert window.title() == "TST Pulse" and not window.flags() & Qt.FramelessWindowHint
    controller.togglePinned()
    assert window.flags() & Qt.WindowStaysOnTopHint
finally:
    qml.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    engine.close()
'''
