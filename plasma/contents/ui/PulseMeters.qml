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
    readonly property real widgetScale: appearance.widgetScale / 100
    readonly property real textScale: appearance.textScale / 100
    readonly property bool showOuterSurface: !appearance.transparentBackground
                                             && (appearance.outerOpacity > 0 || appearance.outerBorder)
    readonly property int inset: panel || showOuterSurface ? 8 : 0
    readonly property int contentHeight: Math.ceil((content.implicitHeight + 2 * inset) * widgetScale)

    component Caption: Text {
        color: pane.muted
        font.pixelSize: Math.round(11 * pane.textScale)
        wrapMode: Text.Wrap
        Accessible.role: Accessible.StaticText
        Accessible.name: text
    }

    Item {
        width: pane.width / pane.widgetScale
        height: pane.height / pane.widgetScale
        scale: pane.widgetScale
        transformOrigin: Item.TopLeft
        opacity: pane.appearance.widgetOpacity / 100
        layer.enabled: opacity > 0 && opacity < 1

        Rectangle {
            objectName: "outerSurface"
            anchors.fill: parent
            visible: pane.showOuterSurface
            color: Qt.alpha(pane.colors.base || "#1e1e2e", pane.appearance.outerOpacity / 100)
            radius: pane.appearance.cardRadius
            border.width: pane.appearance.outerBorder ? 1 : 0
            border.color: pane.colors.border || "#38394c"
        }

        Flickable {
            id: scroll
            objectName: "usageScroll"
            anchors.fill: parent
            anchors.margins: pane.inset
            clip: true
            contentWidth: width
            contentHeight: content.implicitHeight
            flickableDirection: Flickable.VerticalFlick
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar { id: scrollbar }

            ColumnLayout {
                id: content
                // Reserve the scrollbar gutter at every height so appearance and wrapping stay stable.
                width: Math.max(0, Math.floor(scroll.width - scrollbar.implicitWidth))
                spacing: pane.appearance.cardSpacing

                Caption {
                    visible: pane.demo || pane.paused
                    Layout.fillWidth: true
                    text: pane.demo && pane.paused ? "Demo data (paused)" : pane.demo ? "Demo data" : "Paused"
                }

                Caption {
                    visible: pane.providers.length === 0
                    Layout.fillWidth: true
                    text: pane.errorText || "No cached usage. Open TST Pulse to refresh."
                }

                GridLayout {
                    id: cards
                    visible: pane.providers.length > 0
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
                            Layout.minimumWidth: 0
                            Layout.preferredWidth: 1
                            Layout.alignment: Qt.AlignTop
                            padding: pane.appearance.cardPadding

                            background: Rectangle {
                                objectName: "cardSurface"
                                visible: !pane.appearance.transparentBackground
                                         && (pane.appearance.cardOpacity > 0 || pane.appearance.cardBorders)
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

                                    Caption {
                                        Layout.fillWidth: true
                                        text: card.modelData.name
                                        color: pane.ink
                                        font.pixelSize: Math.round(13 * pane.textScale)
                                        font.weight: Font.DemiBold
                                    }

                                    Caption {
                                        visible: pane.appearance.showStatus
                                        Layout.maximumWidth: Math.floor(card.availableWidth * 0.45)
                                        horizontalAlignment: Text.AlignRight
                                        color: pane.colors[card.modelData.status_tone] || card.modelData.status_color
                                        text: card.modelData.status
                                        Accessible.name: card.modelData.connection_detail || text
                                        HoverHandler { id: statusHover }
                                        ToolTip.visible: statusHover.hovered && !!card.modelData.connection_detail
                                        ToolTip.text: card.modelData.connection_detail || ""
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
                                            Layout.columnSpan: meter.stacked || !meter.hasBar ? 2 : 1
                                            Layout.fillWidth: true
                                            Layout.minimumWidth: 0
                                            text: meter.modelData.name + (meter.modelData.freshness === "stale" ? " (stale)" : "")
                                            Accessible.name: text
                                                + (meter.modelData.detail ? ", " + meter.modelData.detail : "")
                                            HoverHandler { id: meterHover }
                                            ToolTip.visible: meterHover.hovered && !!meter.modelData.detail
                                            ToolTip.text: meter.modelData.detail || ""
                                        }

                                        Item {
                                            visible: meter.hasBar
                                            Layout.row: meter.stacked ? 1 : 0
                                            Layout.column: meter.stacked ? 0 : 1
                                            Layout.columnSpan: meter.stacked ? 4 : 1
                                            Layout.fillWidth: true
                                            Layout.preferredWidth: Math.round(60 * pane.textScale)
                                            implicitHeight: pane.appearance.barThickness
                                            UsageBar {
                                                visible: meter.hasBar
                                                anchors.fill: parent
                                                color: pane.colors.surface || "#313244"
                                                percent: meter.modelData.fill ?? meter.modelData.used ?? 0
                                                fillColor: pane.colors[meter.modelData.tone] || meter.modelData.color
                                            }
                                        }

                                        Caption {
                                            Layout.row: 0
                                            Layout.column: 2
                                            wrapMode: Text.NoWrap
                                            horizontalAlignment: Text.AlignRight
                                            text: meter.modelData.display
                                            color: pane.ink
                                        }

                                        Caption {
                                            Layout.row: 0
                                            Layout.column: 3
                                            visible: pane.appearance.showCountdowns && text.length > 0
                                            horizontalAlignment: Text.AlignRight
                                            text: meter.modelData.reset_period
                                                  || (meter.modelData.countdown === "—" ? "" : meter.modelData.countdown)
                                            Accessible.name: meter.modelData.reset_period ? "Resets " + text.toLowerCase()
                                                                                           : (text ? "Resets in " + text : "")
                                        }
                                    }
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
