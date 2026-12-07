import os
import io
from pathlib import Path
import subprocess
import sys
import unittest

from tst_pulse.engine import Engine
from tst_pulse.presentation import export
from tst_pulse.terminal import dashboard
from tst_pulse.theme import PALETTES
from rich.console import Console


class AppearanceTests(unittest.TestCase):
    def test_widget_export_keeps_readings_and_supplies_theme_roles(self):
        engine = Engine(demo=True)
        self.addCleanup(engine.close)
        views = engine.views(forecasts=False)
        widget = export(engine)
        self.assertEqual(widget["palettes"], PALETTES)
        self.assertEqual(widget["recommendation"], engine.recommendation(views))
        for card, view in zip(widget["providers"], views, strict=True):
            self.assertEqual(card["price"], view["price"])
            self.assertEqual(widget["colors"][card["accent_tone"]], view["accent"])
            for row, original in zip(card["rows"], view["windows"] + view["metrics"], strict=True):
                self.assertEqual(row["display"], original["display"])
                self.assertEqual(row["countdown"], original["countdown"])
                self.assertEqual(widget["colors"][row["tone"]], original["color"])
        diagnostics = export(engine, diagnostics=True)
        self.assertEqual(set(diagnostics), {"version", "providers"})
        go = next(card for card in widget["providers"] if card["name"] == "OpenCode Go")
        self.assertNotIn("note", go)
        self.assertEqual(next(row for row in diagnostics["providers"] if row["provider"] == "go")
                         ["unavailable_metrics"], ["Free-model quota"])

    def test_terminal_shows_status_without_footnotes_or_quota_notice(self):
        engine = Engine(demo=True)
        self.addCleanup(engine.close)
        views = engine.views()
        views[0]["windows"][0]["freshness"] = "stale"
        for width in (34, 81):
            output = io.StringIO()
            Console(file=output, width=width).print(dashboard(views, width, demo=True))
            rendered = output.getvalue()
            self.assertIn("stale", rendered)
            self.assertIn(views[0]["windows"][0]["display"], rendered)
            for removed in ("*", "✦", "Free-model quota"):
                self.assertNotIn(removed, rendered)

    def test_qml_presets_transparency_and_scaling(self):
        env = os.environ | {"QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software"}
        result = subprocess.run([sys.executable, "-c", SCENARIO], env=env,
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)


SCENARIO = """
from pathlib import Path
import re
from xml.etree import ElementTree

from PySide6.QtCore import QEventLoop, QObject, QTimer, QUrl
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtQml import QQmlComponent
from PySide6.QtQuick import QQuickView

from tst_pulse.engine import Engine
from tst_pulse.presentation import export

directory = Path("plasma/contents")
xml = ElementTree.parse(directory / "config/main.xml")
entries = xml.find(".//{*}group[@name='Appearance']").findall("{*}entry")
defaults = {}
for entry in entries:
    value = entry.findtext("{*}default")
    defaults[entry.attrib["name"]] = value == "true" if entry.attrib["type"] == "Bool" else int(value)
aliases = re.findall(r"property alias cfg_(\\w+):", (directory / "ui/configAppearance.qml").read_text())
assert set(aliases) == defaults.keys()

def wait(milliseconds):
    loop = QEventLoop()
    QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()

app = QGuiApplication([])
view = QQuickView()
view.setColor(QColor("#526480"))
view.engine().rootContext().setContextProperty("demoData", export(Engine(demo=True)))
component = QQmlComponent(view.engine())
component.setData(b'''
    import QtQuick
    import "Appearance.js" as Appearance
    PulseMeters {
        width: 340
        height: 390
        property string presetName: "Minimal"
        property int overall: 100
        property bool showReadings: true
        property bool transparent: false
        property int outer: 0
        property int widgetSize: 100
        property int textSize: 100
        property int defaultTheme: Appearance.defaultTheme
        appearance: Object.assign(Appearance.preset(presetName), {
            widgetOpacity: overall, transparentBackground: transparent, outerOpacity: outer,
            widgetScale: widgetSize, textScale: textSize
        })
        providers: showReadings ? demoData.providers : []
        colors: demoData.colors
        demo: true
    }
''', QUrl.fromLocalFile(str((directory / "ui/Test.qml").resolve())))
pane = component.create()
assert pane is not None, component.errors()
view.setContent(component.url(), component, pane)
view.show()
wait(70)
assert pane.property("appearance").toVariant() | {"widgetTheme": pane.property("defaultTheme")} == defaults
assert not pane.findChild(QObject, "outerSurface").property("visible")

def frame(preset, opacity=100):
    pane.setProperty("presetName", preset)
    pane.setProperty("overall", opacity)
    wait(45)
    return view.grabWindow()

minimal = frame("Minimal")
assert minimal.pixelColor(250, 40) != view.color(), "card background"
floating = frame("Floating")
assert floating.pixelColor(250, 40) == view.color(), "transparent card"
# A fully covered pixel inside the first green usage bar stays the same at either card opacity.
def green_pixel(image):
    for y in range(35, 85):
        for x in range(150, 235):
            if image.pixelColor(x, y).name() == "#a6e3a1":
                return x, y
    raise AssertionError("usage bar missing")

point = green_pixel(minimal)
assert floating.pixelColor(*point) == minimal.pixelColor(*point)
dimmed = frame("Floating", 50)
assert dimmed.pixelColor(*point) not in (floating.pixelColor(*point), view.color())
hidden = frame("Classic", 0)
blank = hidden.copy()
blank.fill(view.color())
assert hidden == blank
for name, fill, border in (("Glass", 38, True), ("Classic", 90, False)):
    frame(name)
    appearance = pane.property("appearance").toVariant()
    assert (appearance["cardOpacity"], appearance["cardBorders"]) == (fill, border)
    assert pane.property("contentHeight") <= pane.height(), name

def visual_items(item):
    yield item
    for child in item.childItems():
        yield from visual_items(child)

text = [item.property("text") for item in visual_items(pane) if item.isVisible()]
assert "TST Pulse" not in text and "Demo data" in text

pane.setProperty("outer", 100)
frame("Glass")
outer_surface = pane.findChild(QObject, "outerSurface")
card_surface = next(item for item in visual_items(pane) if item.objectName() == "cardSurface")
assert outer_surface.property("visible") and card_surface.property("visible")
pane.setProperty("transparent", True)
clear = frame("Glass")
assert not outer_surface.property("visible") and not card_surface.property("visible")
assert clear.pixelColor(250, 40) == view.color()
assert clear.pixelColor(*point) == minimal.pixelColor(*point)
pane.setProperty("transparent", False)
pane.setProperty("outer", 0)

frame("Minimal")
normal_height = pane.property("contentHeight")
pane.setProperty("widgetSize", 50)
pane.setWidth(170)
pane.setHeight(195)
scaled = frame("Minimal")
assert pane.property("contentHeight") == (normal_height + 1) // 2
assert scaled.pixelColor(125, 20) != view.color(), "card background at half scale"

pane.setWidth(90)
pane.setHeight(48)
pane.setProperty("transparent", True)
small = frame("Minimal")
assert any(small.pixelColor(x, y).name() == "#a6e3a1"
           for x in range(12, 42) for y in range(23, 47)), "usage bar at minimum size"

pane.setProperty("transparent", False)
pane.setProperty("widgetSize", 100)
pane.setHeight(390)

for width in (248, 640):
    pane.setWidth(width)
    frame("Minimal")
    assert pane.property("contentHeight") <= pane.height(), width

pane.setWidth(192)
pane.setHeight(112)
frame("Classic")
scroll = pane.findChild(QObject, "usageScroll")
assert scroll.property("contentHeight") > scroll.height()
assert scroll.property("contentWidth") == scroll.width()
scroll.setProperty("contentY", 40)
wait(70)
assert scroll.property("contentY") == 40
pane.setProperty("showReadings", False)
frame("Minimal")
assert scroll.property("contentHeight") < scroll.height()
pane.setProperty("showReadings", True)
pane.setProperty("textSize", 150)
frame("Classic")
assert scroll.property("contentHeight") > scroll.height()
assert (pane.width(), pane.height()) == (192, 112)

# Compare every track and reading in the same shared cards on the same canvas.
from PySide6.QtCore import QPointF
providers = export(Engine(demo=True))["providers"]
router = {
    "name": "OpenRouter", "health": "Available", "freshness": "live",
    "status": "Live", "status_color": "#a6e3a1", "status_tone": "green",
    "rows": [
        {"name": "Daily", "display": "67%", "used": 33, "fill": 33,
         "tone": "green", "countdown": "—", "shows_remaining": True,
         "detail": "24 req used of 73 req"},
        {"name": "Credits", "display": "56%", "used": 44, "fill": 44,
         "tone": "green", "countdown": "—", "shows_remaining": True,
         "detail": "$44.00 used of $100.00"},
    ],
}
pane.setProperty("providers", providers + [router])
for width, height, scale, text_scale, preset in (
    (340, 450, 100, 100, "Minimal"),
    (248, 450, 100, 100, "Floating"),
    (248, 680, 100, 150, "Classic"),
    (640, 280, 100, 100, "Minimal"),
    (124, 230, 50, 100, "Floating"),
):
    pane.setProperty("widgetSize", scale)
    pane.setProperty("textSize", text_scale)
    pane.setWidth(width)
    pane.setHeight(height)
    rendered = frame(preset)
    cards = [item for item in visual_items(pane) if item.objectName() == "providerCard"]
    assert len(cards) == 4
    geometry = set()
    for card in cards:
        rows = [item for item in visual_items(card) if item.objectName() == "progressRow"]
        assert len(rows) >= 2
        for row in rows:
            children = {item.objectName(): item for item in visual_items(row)}
            label, bar, reading = (children[name] for name in ("progressLabel", "progressBar", "progressValue"))
            start = bar.mapToItem(card, QPointF()).x()
            value_x = reading.mapToItem(card, QPointF()).x()
            assert bar.width() > 0
            assert reading.width() >= reading.implicitWidth() - 1
            stacked = bar.mapToItem(row, QPointF()).y() > reading.y()
            if stacked:
                assert label.x() + label.width() <= reading.x() + 1
            else:
                bar_x = bar.mapToItem(row, QPointF()).x()
                assert label.x() + label.width() <= bar_x + 1
                assert bar_x + bar.width() <= reading.x() + 1
            geometry.add((round(start), round(start + bar.width()), bar.height(), bar.property("radius"),
                          round(value_x), reading.width(), reading.property("font").pixelSize(),
                          label.property("font").pixelSize(), stacked))
    assert len(geometry) == 1, (width, geometry)
    router_rows = [item for item in visual_items(cards[-1]) if item.objectName() == "progressRow"]
    assert [item.property("text") for item in visual_items(cards[-1])
            if item.objectName() == "progressLabel"] == ["Daily", "Credits"]
    assert [bar.property("percent") for row in router_rows for bar in visual_items(row)
            if bar.objectName() == "progressBar"] == [33, 44]
"""
