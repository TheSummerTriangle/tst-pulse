import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: pane
    property var providers: []
    property var colors: ({})
    property bool demo: false
    property bool paused: false
    property string errorText: ""
    color: (pane.colors.base || "#1e1e2e")
    radius: 10
    ScrollView {
        id: scroll
        anchors.fill: parent
        anchors.margins: 11
        contentWidth: availableWidth
        clip: true
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
        ColumnLayout {
            width: scroll.availableWidth
            spacing: 8
            Text {
                text: "✦  TST Pulse" + (pane.demo ? "  ·  DEMO" : pane.paused ? "  ·  Paused" : "")
                font.family: "JetBrains Mono"; font.pixelSize: 17; font.bold: true; color: (pane.colors.blue || "#89b4fa")
            }
            Text {
                visible: pane.providers.length === 0
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                text: pane.errorText || "No cached usage. Open TST Pulse to refresh."
                color: (pane.colors.muted || "#a6adc8")
            }
            Repeater {
                model: pane.providers
                Rectangle {
                    id: card
                    required property var modelData
                    Layout.fillWidth: true
                    height: rows.implicitHeight + 14
                    color: (pane.colors.mantle || "#181825")
                    border.color: (pane.colors.border || "#38394c")
                    radius: 8
                    ColumnLayout {
                        id: rows
                        anchors.fill: parent
                        anchors.margins: 7
                        spacing: 5
                        Text {
                            Layout.fillWidth: true
                            text: card.modelData.name + "  ·  " + card.modelData.health
                                  + (card.modelData.freshness === "stale" ? "  ·  Stale" : "")
                            wrapMode: Text.Wrap
                            color: card.modelData.accent; font.pixelSize: 13; font.bold: true
                        }
                        Repeater {
                            model: card.modelData.rows
                            RowLayout {
                                id: meter
                                required property var modelData
                                Layout.fillWidth: true
                                spacing: 5
                                Text {
                                    Layout.preferredWidth: 99
                                    wrapMode: Text.Wrap
                                    text: meter.modelData.name
                                    color: (pane.colors.text || "#cdd6f4"); font.pixelSize: 10
                                }
                                Rectangle {
                                    Layout.fillWidth: true
                                    height: 4; radius: 2
                                    color: typeof meter.modelData.used === "number" ? (pane.colors.surface || "#313244") : "transparent"
                                    Rectangle {
                                        height: parent.height; radius: 2
                                        width: parent.width * (typeof meter.modelData.used === "number" ? (meter.modelData.fill === undefined ? meter.modelData.used : meter.modelData.fill) / 100 : 0)
                                        color: meter.modelData.color
                                    }
                                }
                                Text { text: meter.modelData.display; color: (pane.colors.text || "#cdd6f4"); font.pixelSize: 11 }
                                Text {
                                    visible: meter.modelData.countdown !== "—"
                                    text: meter.modelData.countdown
                                    color: (pane.colors.muted || "#a6adc8"); font.pixelSize: 10
                                }
                            }
                        }
                        Text {
                            visible: card.modelData.note.length > 0
                            Layout.fillWidth: true
                            wrapMode: Text.Wrap
                            text: card.modelData.note + " unavailable"
                            color: (pane.colors.muted || "#a6adc8"); font.pixelSize: 10
                        }
                    }
                }
            }
        }
    }
}
