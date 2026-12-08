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

    FontMetrics {
        id: progressFont
        font.pixelSize: Math.round(11 * pane.textScale)
    }

    readonly property var quotaColumns: {
        let value = 0
        let reset = 0
        for (const provider of pane.providers) {
            for (const row of provider.rows) {
                if (row.used === undefined)
                    continue
                value = Math.max(value, Math.ceil(progressFont.advanceWidth(row.display)))
                if (pane.appearance.showCountdowns && row.countdown && row.countdown !== "—")
                    reset = Math.max(reset, Math.ceil(progressFont.advanceWidth(row.countdown)))
            }
        }
        return {value, reset}
    }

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

    component ProgressRow: GridLayout {
        id: meter
        required property var modelData
        required property real cardWidth
        readonly property bool quota: modelData.used !== undefined
        readonly property bool hasBar: typeof modelData.used === "number"
        readonly property bool stacked: cardWidth < Math.max(215 * pane.textScale,
            (pane.quotaColumns.value + pane.quotaColumns.reset + 48 * pane.textScale + 18) / 0.73)
        objectName: "progressRow"
        Layout.fillWidth: true
        columns: 4
        columnSpacing: 6
        rowSpacing: 2

        Caption {
            Layout.row: 0
            Layout.column: 0
            Layout.columnSpan: meter.stacked || !meter.hasBar ? 2 : 1
            Layout.minimumWidth: 0
            Layout.fillWidth: true
            objectName: "progressLabel"
            text: meter.modelData.name
            Accessible.name: text
                + (meter.modelData.freshness === "stale" ? " (stale)" : "")
                + (meter.modelData.detail ? ", " + meter.modelData.detail : "")
        }

        Item {
            visible: meter.hasBar
            Layout.row: meter.stacked ? 1 : 0
            Layout.column: meter.stacked ? 0 : 1
            Layout.columnSpan: meter.stacked ? 4 : 1
            Layout.fillWidth: meter.stacked
            Layout.preferredWidth: meter.stacked ? 0 : Math.round(meter.cardWidth * 0.27)
            implicitHeight: pane.appearance.barThickness
            UsageBar {
                objectName: "progressBar"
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
            Layout.minimumWidth: meter.quota ? pane.quotaColumns.value : implicitWidth
            Layout.preferredWidth: Layout.minimumWidth
            Layout.maximumWidth: Layout.minimumWidth
            objectName: "progressValue"
            wrapMode: Text.NoWrap
            horizontalAlignment: Text.AlignRight
            text: meter.modelData.display
            color: pane.ink
            Accessible.name: meter.modelData.shows_remaining && typeof meter.modelData.used === "number"
                             ? text + " remaining" : text
        }

        Caption {
            Layout.row: 0
            Layout.column: 3
            visible: pane.appearance.showCountdowns && meter.quota && pane.quotaColumns.reset > 0
            Layout.minimumWidth: pane.quotaColumns.reset
            Layout.preferredWidth: Layout.minimumWidth
            Layout.maximumWidth: Layout.minimumWidth
            horizontalAlignment: Text.AlignRight
            wrapMode: Text.NoWrap
            text: meter.modelData.countdown === "—" ? "" : meter.modelData.countdown
            Accessible.name: text ? "Resets in " + text : ""
        }

        Caption {
            objectName: "progressBalance"
            visible: !!meter.modelData.balance_text
            Layout.row: meter.stacked ? 2 : 1
            Layout.column: 0
            Layout.columnSpan: 4
            Layout.fillWidth: true
            wrapMode: Text.NoWrap
            horizontalAlignment: Text.AlignRight
            text: meter.modelData.balance_text || ""
        }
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

                Caption {
                    visible: pane.demo || pane.paused
                    Layout.fillWidth: true
                    text: pane.demo ? "Demo data" : "Paused"
                }

                Caption {
                    visible: pane.providers.length === 0
                    Layout.fillWidth: true
                    text: pane.errorText || "No cached usage. Open TST Pulse to refresh."
                }

                GridLayout {
                    id: cards
                    Layout.fillWidth: true
                    uniformCellWidths: true
                    columns: content.width >= 560 * pane.textScale && pane.providers.length > 1 ? 2 : 1
                    columnSpacing: pane.appearance.cardSpacing
                    rowSpacing: pane.appearance.cardSpacing

                    Repeater {
                        model: pane.providers

                        Control {
                            id: card
                            objectName: "providerCard"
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

                                    Rectangle {
                                        visible: pane.appearance.showStatus
                                        implicitWidth: 6
                                        implicitHeight: width
                                        radius: width / 2
                                        color: pane.statusColor(card.modelData)
                                        Accessible.role: Accessible.StaticText
                                        Accessible.name: card.modelData.health
                                            + (card.modelData.freshness === "stale" ? ", stale readings" : "")
                                    }

                                    Caption {
                                        Layout.fillWidth: true
                                        text: card.modelData.name
                                        color: pane.ink
                                        font.pixelSize: Math.round(13 * pane.textScale)
                                        font.weight: Font.DemiBold
                                        Accessible.name: text + (card.modelData.connection_detail
                                                                  ? ", " + card.modelData.connection_detail : "")
                                    }

                                    Caption {
                                        visible: pane.appearance.showPrices && typeof card.modelData.price === "number"
                                        text: visible ? "$" + card.modelData.price + "/mo" : ""
                                    }
                                }

                                Repeater {
                                    model: card.modelData.rows

                                    ProgressRow { cardWidth: card.availableWidth }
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
