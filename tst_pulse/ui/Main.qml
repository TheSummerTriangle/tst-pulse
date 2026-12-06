import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: window
    title: pulse.demo ? "TST Pulse · Demo" : "TST Pulse"
    width: 480
    height: 625
    minimumWidth: 330
    minimumHeight: 390
    color: base
    font.family: "JetBrains Mono"
    flags: Qt.Window | (pulse.pinned ? Qt.WindowStaysOnTopHint : 0)
    property bool closeToTray: false
    onClosing: function(event) {
        if (closeToTray) {
            event.accepted = false
            hide()
        }
    }

    readonly property color base: "#1e1e2e"
    readonly property color mantle: "#181825"
    readonly property color surface: "#313244"
    readonly property color border: "#38394c"
    readonly property color ink: "#cdd6f4"
    readonly property color muted: "#a6adc8"
    readonly property color overlay: "#6c7086"
    readonly property color blue: "#89b4fa"
    readonly property bool compact: width < 405

    component ActionButton: Button {
        id: control
        property bool active: false
        implicitHeight: 32
        leftPadding: 9
        rightPadding: 9
        topPadding: 4
        bottomPadding: 4
        font.pixelSize: 12
        font.weight: Font.Medium
        contentItem: Text {
            text: control.text
            font: control.font
            color: control.active || control.hovered ? window.blue : window.ink
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle {
            radius: 7
            color: control.down || control.active ? window.surface : window.mantle
            border.color: control.visualFocus || control.active ? window.blue : window.border
        }
    }

    Shortcut { sequence: "Ctrl+R"; onActivated: pulse.refresh() }
    Shortcut { sequence: "Ctrl+,"; onActivated: settings.open() }
    Shortcut { sequence: "Ctrl+Q"; onActivated: Qt.quit() }

    header: Rectangle {
        height: 90
        color: window.mantle
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: window.border }
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: window.compact ? 14 : 20
            anchors.rightMargin: window.compact ? 14 : 20
            spacing: 10
            Image {
                source: "tst-pulse.svg"
                sourceSize.width: 96
                sourceSize.height: 96
                Layout.preferredWidth: 46
                Layout.preferredHeight: 46
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 4
                Text {
                    text: "TST RESEARCH"
                    color: window.blue
                    font.pixelSize: 9
                    font.weight: Font.DemiBold
                    font.letterSpacing: 1.7
                }
                Text {
                    text: "TST Pulse"
                    color: window.ink
                    font.pixelSize: window.compact ? 20 : 25
                    font.weight: Font.DemiBold
                    font.letterSpacing: -0.7
                }
            }
            ActionButton {
                text: window.compact ? "↻" : "↻ Refresh"
                Accessible.name: "Refresh usage"
                onClicked: pulse.refresh()
            }
            ActionButton {
                text: "Pin"
                active: pulse.pinned
                Accessible.name: "Always on top"
                Accessible.description: pulse.pinned ? "On" : "Off"
                onClicked: pulse.togglePinned()
            }
            ActionButton {
                text: "⚙"
                Accessible.name: "Settings"
                onClicked: settings.open()
            }
        }
    }

    footer: Rectangle {
        color: window.mantle
        height: 46
        Rectangle { width: parent.width; height: 1; color: window.border }
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: window.compact ? 14 : 20
            anchors.rightMargin: window.compact ? 14 : 20
            spacing: 10
            Text {
                text: (pulse.demo ? "DEMO  ·  " : "") + "Updated " + pulse.updated
                color: pulse.demo ? window.blue : window.muted
                font.pixelSize: 11
            }
            Text {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignRight
                elide: Text.ElideRight
                text: pulse.notice || "Used  /  Resets in"
                color: pulse.notice ? window.blue : window.muted
                font.pixelSize: 11
            }
        }
    }

    ScrollView {
        id: scroll
        anchors.fill: parent
        contentWidth: availableWidth
        clip: true
        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

        ColumnLayout {
            width: scroll.availableWidth
            spacing: 10
            Item { Layout.preferredHeight: 6 }

            Repeater {
                model: pulse.providers.length

                delegate: Rectangle {
                    id: card
                    required property int index
                    readonly property var provider: pulse.providers[index]
                    Layout.fillWidth: true
                    Layout.leftMargin: window.compact ? 12 : 18
                    Layout.rightMargin: window.compact ? 12 : 18
                    implicitHeight: cardContent.implicitHeight + 24
                    color: window.mantle
                    border.color: window.border
                    radius: 11

                    ColumnLayout {
                        id: cardContent
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.margins: 12
                        spacing: 6

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8
                            Rectangle {
                                Layout.preferredWidth: 4
                                Layout.preferredHeight: 19
                                radius: 2
                                color: card.provider.accent
                            }
                            Text {
                                Layout.fillWidth: true
                                text: card.provider.name
                                elide: Text.ElideRight
                                color: window.ink
                                font.pixelSize: 16
                                font.weight: Font.DemiBold
                            }
                            RowLayout {
                                spacing: 6
                                Rectangle {
                                    Layout.preferredWidth: 6
                                    Layout.preferredHeight: 6
                                    radius: 3
                                    color: card.provider.tone
                                }
                                Text {
                                    text: card.provider.status
                                    color: card.provider.tone
                                    font.pixelSize: 11
                                }
                            }
                        }

                        Text {
                            Layout.fillWidth: true
                            Layout.leftMargin: 12
                            Layout.bottomMargin: 3
                            text: (card.provider.account ? card.provider.account + "  ·  " : "")
                                  + "$" + card.provider.price + "/mo"
                            color: window.muted
                            font.pixelSize: 11
                            elide: Text.ElideRight
                        }

                        Rectangle { Layout.fillWidth: true; height: 1; color: window.border }

                        Repeater {
                            model: card.provider.windows.length
                            delegate: RowLayout {
                                id: meter
                                required property int index
                                readonly property var usage: card.provider.windows[index]
                                Layout.fillWidth: true
                                Layout.preferredHeight: nameLabel.implicitHeight > 19 ? nameLabel.implicitHeight + 2 : 19
                                spacing: window.compact ? 6 : 10
                                Text {
                                    id: nameLabel
                                    Layout.preferredWidth: window.compact ? 90 : 128
                                    text: meter.usage.name + (meter.usage.freshness === "stale" ? " *" : "")
                                    color: window.ink
                                    wrapMode: Text.Wrap
                                    font.pixelSize: 11
                                }
                                Rectangle {
                                    Layout.fillWidth: true
                                    Layout.minimumWidth: 20
                                    height: 5
                                    radius: 2.5
                                    color: window.surface
                                    Rectangle {
                                        width: parent.width * (meter.usage.used === null ? 0 : meter.usage.used / 100)
                                        height: parent.height
                                        radius: parent.radius
                                        color: meter.usage.color
                                    }
                                }
                                Text {
                                    Layout.preferredWidth: 45
                                    horizontalAlignment: Text.AlignRight
                                    text: meter.usage.value
                                    color: meter.usage.used === null ? window.muted : meter.usage.color
                                    font.pixelSize: 12
                                    font.weight: Font.DemiBold
                                }
                                Text {
                                    Layout.preferredWidth: 69
                                    horizontalAlignment: Text.AlignRight
                                    text: meter.usage.countdown
                                    color: window.muted
                                    font.pixelSize: 11
                                }
                            }
                        }

                        Text {
                            Layout.fillWidth: true
                            visible: text.length > 0
                            text: card.provider.error || (card.provider.windows.some(row => row.freshness === "stale")
                                                         ? "* Last known usage" : "")
                            color: card.provider.error ? "#f38ba8" : "#f9e2af"
                            wrapMode: Text.Wrap
                            font.pixelSize: 11
                        }
                    }
                }
            }

            Item { Layout.preferredHeight: 6 }
        }
    }

    Popup {
        id: settings
        anchors.centerIn: Overlay.overlay
        width: Math.min(350, window.width - 30)
        modal: true
        padding: 17
        background: Rectangle { color: window.mantle; radius: 10; border.color: window.border }
        onAboutToShow: {
            codexPrice.text = pulse.providers[0].price
            claudePrice.text = pulse.providers[1].price
            goPrice.text = pulse.providers[2].price
        }

        component PriceField: TextField {
            Layout.preferredWidth: 84
            color: window.ink
            selectByMouse: true
            validator: DoubleValidator { bottom: 0; top: 9999; decimals: 2; locale: "C"; notation: DoubleValidator.StandardNotation }
            background: Rectangle { color: window.surface; radius: 6 }
            font.pixelSize: 12
        }
        component PriceLabel: Text {
            Layout.fillWidth: true
            color: window.ink
            font.pixelSize: 12
        }
        contentItem: ColumnLayout {
            spacing: 11
            Text { text: "Monthly prices · USD"; color: window.blue; font.pixelSize: 15; font.weight: Font.DemiBold }
            RowLayout { PriceLabel { text: "Codex" } PriceField { id: codexPrice; Accessible.name: "Codex price" } }
            RowLayout { PriceLabel { text: "Claude Code" } PriceField { id: claudePrice; Accessible.name: "Claude Code price" } }
            RowLayout { PriceLabel { text: "OpenCode Go" } PriceField { id: goPrice; Accessible.name: "OpenCode Go price" } }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                ActionButton { text: "Cancel"; onClicked: settings.close() }
                ActionButton {
                    text: "Save"
                    active: true
                    enabled: codexPrice.acceptableInput && claudePrice.acceptableInput && goPrice.acceptableInput
                    opacity: enabled ? 1 : 0.45
                    onClicked: {
                        pulse.savePrices(Number(codexPrice.text), Number(claudePrice.text), Number(goPrice.text))
                        settings.close()
                    }
                }
            }
        }
    }
}
