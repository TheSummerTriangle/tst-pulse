import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "Appearance.js" as Appearance

Item {
    id: pane

    property var providers: []
    property var colors: ({})
    property var appearance: Appearance.preset("Minimal")
    property bool demo: false
    property bool paused: false
    property bool panel: false
    property string errorText: ""
    property string recommendation: ""
    property string updated: ""

    readonly property color ink: colors.text || "#cdd6f4"
    readonly property color muted: colors.muted || "#a6adc8"
    readonly property color blue: colors.blue || "#89b4fa"
    readonly property real textScale: appearance.textScale / 100
    readonly property int inset: panel || appearance.outerOpacity > 0 || appearance.outerBorder ? 8 : 0
    readonly property int contentHeight: Math.ceil(content.implicitHeight + 2 * inset)

    function statusColor(provider) {
        if (provider.health === "Exhausted" || provider.health === "Disconnected")
            return colors.red || "#f38ba8"
        if (provider.freshness === "stale" || provider.health === "Reset soon"
                || provider.health === "Approaching limit")
            return colors.yellow || "#f9e2af"
        if (provider.health === "Available")
            return colors.green || "#a6e3a1"
        return muted
    }

    component Caption: Text {
        color: pane.muted
        font.pixelSize: Math.round(11 * pane.textScale)
        wrapMode: Text.Wrap
        Accessible.role: Accessible.StaticText
        Accessible.name: text
    }

    Item {
        anchors.fill: parent
        opacity: pane.appearance.widgetOpacity / 100

        Rectangle {
            objectName: "outerSurface"
            anchors.fill: parent
            visible: pane.appearance.outerOpacity > 0 || pane.appearance.outerBorder
            color: Qt.alpha(pane.colors.base || "#1e1e2e", pane.appearance.outerOpacity / 100)
            radius: pane.appearance.cardRadius
            border.width: pane.appearance.outerBorder ? 1 : 0
            border.color: pane.colors.border || "#38394c"
        }

        ScrollView {
            id: scroll
            anchors.fill: parent
            anchors.margins: pane.inset
            clip: true
            contentWidth: availableWidth
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
            ScrollBar.vertical.policy: contentHeight > availableHeight ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff

            ColumnLayout {
                id: content
                width: Math.floor(scroll.availableWidth)
                spacing: pane.appearance.cardSpacing

                RowLayout {
                    visible: pane.appearance.titleMode !== 0 || pane.demo || pane.paused
                    Layout.fillWidth: true
                    spacing: 8

                    Caption {
                        visible: pane.appearance.titleMode !== 0
                        text: "TST Pulse"
                        color: pane.ink
                        font.pixelSize: Math.round((pane.appearance.titleMode === 2 ? 18 : 13) * pane.textScale)
                        font.weight: Font.DemiBold
                        Layout.fillWidth: true
                    }
                    Caption {
                        visible: pane.demo || pane.paused
                        text: pane.demo ? "Demo data" : "Paused"
                    }
                }

                Caption {
                    visible: pane.providers.length === 0
                    Layout.fillWidth: true
                    text: pane.errorText || "No cached usage. Open TST Pulse to refresh."
                }

                GridLayout {
                    id: cards
                    Layout.fillWidth: true
                    columns: content.width >= 560 * pane.textScale && pane.providers.length > 1 ? 2 : 1
                    columnSpacing: pane.appearance.cardSpacing
                    rowSpacing: pane.appearance.cardSpacing

                    Repeater {
                        model: pane.providers

                        Control {
                            id: card
                            required property var modelData
                            Layout.fillWidth: true
                            Layout.preferredWidth: 1
                            Layout.alignment: Qt.AlignTop
                            padding: pane.appearance.cardPadding

                            background: Rectangle {
                                objectName: "cardSurface"
                                visible: pane.appearance.cardOpacity > 0 || pane.appearance.cardBorders
                                color: Qt.alpha(pane.colors.mantle || "#181825", pane.appearance.cardOpacity / 100)
                                radius: pane.appearance.cardRadius
                                border.width: pane.appearance.cardBorders ? 1 : 0
                                border.color: Qt.alpha(pane.colors.muted || "#a6adc8", 0.35)
                            }

                            contentItem: ColumnLayout {
                                spacing: 4

                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 6

                                    Rectangle {
                                        visible: pane.appearance.showStatus
                                        implicitWidth: 6
                                        implicitHeight: width
                                        radius: width / 2
                                        color: pane.statusColor(card.modelData)
                                        Accessible.role: Accessible.StaticText
                                        Accessible.name: card.modelData.health
                                            + (card.modelData.freshness === "stale" ? ", stale readings" : "")
                                        HoverHandler { id: statusHover }
                                        ToolTip.visible: statusHover.hovered
                                        ToolTip.text: Accessible.name
                                    }

                                    Caption {
                                        Layout.fillWidth: true
                                        text: card.modelData.name
                                        color: pane.ink
                                        font.pixelSize: Math.round(13 * pane.textScale)
                                        font.weight: Font.DemiBold
                                    }

                                    Caption {
                                        visible: pane.appearance.showPrices && typeof card.modelData.price === "number"
                                        text: visible ? "$" + card.modelData.price + "/mo" : ""
                                    }
                                }

                                Repeater {
                                    model: card.modelData.rows

                                    GridLayout {
                                        id: meter
                                        required property var modelData
                                        readonly property bool hasBar: typeof modelData.used === "number"
                                        readonly property bool stacked: width < 215 * pane.textScale
                                        Layout.fillWidth: true
                                        columns: 4
                                        columnSpacing: 6
                                        rowSpacing: 2

                                        Caption {
                                            Layout.row: 0
                                            Layout.column: 0
                                            Layout.fillWidth: true
                                            text: meter.modelData.name + (meter.modelData.freshness === "stale" ? "*" : "")
                                        }

                                        Item {
                                            visible: !meter.stacked || meter.hasBar
                                            Layout.row: meter.stacked ? 1 : 0
                                            Layout.column: meter.stacked ? 0 : 1
                                            Layout.columnSpan: meter.stacked ? 4 : 1
                                            Layout.fillWidth: meter.stacked
                                            Layout.preferredWidth: meter.stacked ? 0 : Math.round(meter.width * 0.27)
                                            implicitHeight: pane.appearance.barThickness
                                            Rectangle {
                                                visible: meter.hasBar
                                                anchors.fill: parent
                                                radius: height / 2
                                                color: pane.colors.surface || "#313244"
                                                Rectangle {
                                                    height: parent.height
                                                    width: parent.width * (meter.modelData.fill ?? meter.modelData.used ?? 0) / 100
                                                    radius: Math.min(height, width) / 2
                                                    color: pane.colors[meter.modelData.tone] || meter.modelData.color
                                                }
                                            }
                                        }

                                        Caption {
                                            Layout.row: 0
                                            Layout.column: 2
                                            Layout.minimumWidth: Math.round(33 * pane.textScale)
                                            Layout.maximumWidth: meter.width * 0.32
                                            horizontalAlignment: Text.AlignRight
                                            text: meter.modelData.display
                                            color: pane.ink
                                        }

                                        Caption {
                                            Layout.row: 0
                                            Layout.column: 3
                                            visible: pane.appearance.showCountdowns
                                            Layout.preferredWidth: Math.round(48 * pane.textScale)
                                            horizontalAlignment: Text.AlignRight
                                            text: meter.modelData.countdown === "—" ? "" : meter.modelData.countdown
                                            Accessible.name: text ? "Resets in " + text : ""
                                        }
                                    }
                                }

                                Caption {
                                    visible: !!card.modelData.note
                                    Layout.fillWidth: true
                                    text: card.modelData.note + " unavailable"
                                }
                            }
                        }
                    }
                }

                Caption {
                    visible: pane.appearance.showRecommendation && pane.providers.length > 0 && !!pane.recommendation
                    Layout.fillWidth: true
                    color: pane.blue
                    text: pane.recommendation
                }
                Caption {
                    visible: pane.appearance.showUpdated && !!pane.updated
                    Layout.fillWidth: true
                    text: "Updated " + pane.updated
                }
            }
        }
    }
}
