import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: window
    title: pulse.demo ? "TST Pulse · Demo" : "TST Pulse"
    width: 480
    height: 670
    Component.onCompleted: if (pulse.firstRun) onboarding.open()
    onVisibilityChanged: if (window.visibility === Window.Minimized && closeToTray) hide()
    minimumWidth: 330
    minimumHeight: 390
    color: base
    font.family: "JetBrains Mono"
    palette.window: mantle
    palette.base: base
    palette.button: surface
    palette.text: ink
    palette.windowText: ink
    palette.buttonText: ink
    palette.highlight: blue
    palette.highlightedText: base
    flags: Qt.Window | (pulse.pinned ? Qt.WindowStaysOnTopHint : 0)
    property bool closeToTray: false
    onClosing: function(event) {
        if (closeToTray) {
            event.accepted = false
            hide()
        }
    }

    readonly property color base: pulse.colors.base
    readonly property color mantle: pulse.colors.mantle
    readonly property color surface: pulse.colors.surface
    readonly property color border: pulse.colors.border
    readonly property color ink: pulse.colors.text
    readonly property color muted: pulse.colors.muted
    readonly property color overlay: pulse.colors.overlay
    readonly property color blue: pulse.colors.blue
    readonly property bool compact: width < 405
    readonly property bool fullHeading: pulse.dashboardTitle === "Full"

    component ActionButton: Button {
        id: control
        property bool active: false
        implicitHeight: 31
        leftPadding: window.compact ? 6 : 9
        rightPadding: window.compact ? 6 : 9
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
    Shortcut { sequence: "Ctrl+Shift+P"; onActivated: pulse.toggleOption("privacy") }
    Shortcut { sequence: "Ctrl+P"; onActivated: pulse.toggleOption("paused") }
    Shortcut { sequence: "Ctrl+H"; onActivated: history.open() }
    Shortcut { sequence: "Ctrl+Q"; onActivated: Qt.quit() }

    header: Rectangle {
        height: window.fullHeading ? (window.compact ? 64 : 75) : 43
        color: window.mantle
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: window.border }
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: window.compact ? 14 : 20
            anchors.rightMargin: window.compact ? 14 : 20
            spacing: window.compact ? 6 : 10
            Image {
                visible: window.fullHeading
                source: "tst-pulse.svg"
                sourceSize.width: 96
                sourceSize.height: 96
                Layout.preferredWidth: window.compact ? 40 : 46
                Layout.preferredHeight: window.compact ? 40 : 46
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 4
                Text {
                    visible: pulse.dashboardTitle !== "Hidden"
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                    text: "TST Pulse"
                    color: window.ink
                    font.pixelSize: window.fullHeading ? (window.compact ? 20 : 25) : 15
                    font.weight: Font.DemiBold
                    font.letterSpacing: -0.7
                }
            }
            ActionButton {
                text: pulse.options.paused ? "Paused" : (window.compact ? "↻" : "↻ Refresh")
                Accessible.name: pulse.options.paused ? "Resume monitoring" : "Refresh usage"
                onClicked: pulse.options.paused ? pulse.toggleOption("paused") : pulse.refresh()
            }
            ActionButton {
                text: "◉"
                active: pulse.options.privacy
                Accessible.name: "Toggle privacy"
                onClicked: pulse.toggleOption("privacy")
            }
            ActionButton {
                text: "Pin"
                active: pulse.pinned
                Accessible.name: "Always on top"
                Accessible.description: pulse.pinned ? "On" : "Off"
                onClicked: pulse.togglePinned()
            }
            ActionButton {
                text: "▤"
                Accessible.name: "Usage history"
                onClicked: history.open()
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
        height: 38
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
                text: pulse.notice || pulse.subscriptionTotal + " subscriptions"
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
            spacing: pulse.options.comfortable ? 14 : 10
            Text {
                Layout.fillWidth: true
                Layout.leftMargin: 18
                Layout.rightMargin: 18
                Layout.topMargin: 10
                visible: pulse.providers.length > 0
                text: pulse.options.paused ? "Monitoring paused" : pulse.recommendation
                wrapMode: Text.Wrap
                color: window.blue
                font.pixelSize: 11
            }

            Text {
                Layout.leftMargin: 20
                Layout.rightMargin: 20
                Layout.fillWidth: true
                visible: pulse.providers.length === 0
                text: "Choose a provider to start monitoring."
                color: window.muted
                font.pixelSize: 13
            }
            ActionButton {
                Layout.leftMargin: 20
                visible: pulse.providers.length === 0 && !pulse.demo
                text: "Add provider"
                onClicked: { settings.open(); settingsTab.currentIndex = 1 }
            }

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
                                    text: card.provider.status + " · " + card.provider.health
                                    color: card.provider.tone
                                    font.pixelSize: 11
                                }
                            }
                        }

                        Text {
                            Layout.fillWidth: true
                            Layout.leftMargin: 12
                            Layout.bottomMargin: 3
                            visible: text.length > 0
                            text: [card.provider.account, typeof card.provider.price === "number" ? "$" + card.provider.price + "/mo" : "",
                                   card.provider.verification !== "live verified" ? card.provider.verification : ""].filter(Boolean).join("  ·  ")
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
                                Layout.preferredHeight: Math.max(nameLabel.implicitHeight + 2, pulse.options.comfortable ? 24 : 19)
                                spacing: window.compact ? 6 : 10
                                Text {
                                    id: nameLabel
                                    Layout.preferredWidth: window.compact ? 90 : 128
                                    text: meter.usage.name + (meter.usage.freshness === "stale" ? " *" : "") + (meter.usage.estimate ? " · est. " + meter.usage.estimate : "")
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
                                        width: parent.width * (typeof meter.usage.fill === "number" ? meter.usage.fill / 100 : 0)
                                        height: parent.height
                                        radius: parent.radius
                                        color: meter.usage.color
                                    }
                                }
                                Text {
                                    Layout.preferredWidth: pulse.options.remaining ? 72 : 45
                                    horizontalAlignment: Text.AlignRight
                                    text: meter.usage.display
                                    color: typeof meter.usage.used === "number" ? meter.usage.color : window.muted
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

                        Repeater {
                            model: card.provider.metrics
                            delegate: RowLayout {
                                required property var modelData
                                Layout.fillWidth: true
                                Text {
                                    Layout.fillWidth: true
                                    text: modelData.name + (modelData.freshness === "stale" ? " *" : "")
                                    wrapMode: Text.Wrap
                                    font.pixelSize: 11
                                    color: window.ink
                                }
                                Text {
                                    text: modelData.display
                                    font.pixelSize: 12
                                    color: modelData.color
                                }
                            }
                        }

                        Text {
                            Layout.fillWidth: true
                            visible: card.provider.unavailable_metrics.length > 0
                            text: card.provider.unavailable_metrics.join(", ") + " · unavailable"
                            color: window.muted
                            font.pixelSize: 10
                            wrapMode: Text.Wrap
                        }

                        Text {
                            Layout.fillWidth: true
                            visible: text.length > 0
                            text: card.provider.error || (card.provider.windows.concat(card.provider.metrics)
                                                          .some(row => row.freshness === "stale") ? "* Last known usage" : "")
                            color: card.provider.error ? pulse.colors.red : pulse.colors.yellow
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
        objectName: "pulseSettings"
        anchors.centerIn: Overlay.overlay
        width: Math.min(445, window.width - 24)
        height: Math.min(505, window.height - 24)
        modal: true
        padding: 14
        background: Rectangle { color: window.mantle; radius: 11; border.color: window.border }
        onAboutToShow: {
            settingsTab.currentIndex = 0
            themeBox.currentIndex = Math.max(0, pulse.themes.indexOf(pulse.themeName))
            keepDays.value = pulse.retentionDays
            alerts.checked = pulse.notifications
        }

        contentItem: ColumnLayout {
            spacing: 10
            TabBar {
                id: settingsTab
                Layout.fillWidth: true
                TabButton { text: "Preferences" }
                TabButton { text: "Providers" }
                TabButton { text: "Display" }
            }

            StackLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                currentIndex: settingsTab.currentIndex

                ColumnLayout {
                    spacing: 12
                    RowLayout {
                        Layout.fillWidth: true
                        Text { Layout.fillWidth: true; text: "Theme"; color: window.ink }
                        ComboBox { id: themeBox; model: pulse.themes; enabled: !pulse.demo }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Text { Layout.fillWidth: true; text: "History retention (days)"; color: window.ink; wrapMode: Text.Wrap }
                        SpinBox { id: keepDays; from: 0; to: 365; editable: true; enabled: !pulse.demo }
                    }
                    CheckBox { id: alerts; text: "Quota and reset notifications"; enabled: !pulse.demo }
                    ActionButton {
                        text: "Clear local history"
                        enabled: !pulse.demo
                        onClicked: confirmClear.open()
                    }
                    Item { Layout.fillHeight: true }
                    RowLayout {
                        Layout.alignment: Qt.AlignRight
                        ActionButton { text: "Close"; onClicked: settings.close() }
                        ActionButton {
                            text: "Save"
                            active: true
                            enabled: !pulse.demo
                            onClicked: {
                                pulse.savePreferences(themeBox.currentText, keepDays.value, alerts.checked)
                                settings.close()
                            }
                        }
                    }
                }

                ScrollView {
                    id: providerScroll
                    clip: true
                    contentWidth: availableWidth
                    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                    ColumnLayout {
                        width: providerScroll.availableWidth
                        spacing: 8
                        ActionButton {
                            text: "Add account alias"
                            onClicked: accountSetup.open()
                        }
                        ActionButton {
                            text: "Enter Claude /usage snapshot"
                            onClicked: manualSetup.open()
                        }
                        Repeater {
                            model: pulse.catalogRows
                            delegate: Rectangle {
                                id: providerCard
                                required property var modelData
                                Layout.fillWidth: true
                                height: controls.implicitHeight + 16
                                radius: 8
                                color: window.base
                                border.color: window.border
                                ColumnLayout {
                                    id: controls
                                    anchors.left: parent.left
                                    anchors.right: parent.right
                                    anchors.top: parent.top
                                    anchors.margins: 8
                                    spacing: 5
                                    Text {
                                        Layout.fillWidth: true
                                        text: providerCard.modelData.name
                                        color: window.ink
                                        font.weight: Font.DemiBold
                                    }
                                    Text {
                                        Layout.fillWidth: true
                                        color: window.muted
                                        font.pixelSize: 10
                                        wrapMode: Text.Wrap
                                        text: providerCard.modelData.auth + " · " + providerCard.modelData.transport
                                              + (providerCard.modelData.verification !== "live verified"
                                                 ? " · " + providerCard.modelData.verification : "")
                                    }
                                    Flow {
                                        Layout.fillWidth: true
                                        spacing: 4
                                        ActionButton {
                                            visible: !providerCard.modelData.added
                                            text: "Add provider"
                                            onClicked: pulse.providerAction("add", providerCard.modelData.id)
                                        }
                                        ActionButton {
                                            visible: providerCard.modelData.added
                                            text: providerCard.modelData.enabled ? "Disable" : "Enable"
                                            onClicked: pulse.providerAction(providerCard.modelData.enabled ? "disable" : "enable",
                                                                            providerCard.modelData.id)
                                        }
                                        ActionButton {
                                            visible: providerCard.modelData.added
                                            text: "↑"
                                            Accessible.name: "Move provider up"
                                            onClicked: pulse.providerAction("up", providerCard.modelData.id)
                                        }
                                        ActionButton {
                                            visible: providerCard.modelData.added
                                            text: "↓"
                                            Accessible.name: "Move provider down"
                                            onClicked: pulse.providerAction("down", providerCard.modelData.id)
                                        }
                                        ActionButton {
                                            visible: providerCard.modelData.enabled
                                            text: "Prefer"
                                            onClicked: pulse.prefer(providerCard.modelData.id)
                                        }
                                        ActionButton {
                                            visible: providerCard.modelData.enabled && providerCard.modelData.kind === "metered"
                                            text: "Budget"
                                            onClicked: { budgetSetup.key = providerCard.modelData.id; budgetSetup.open() }
                                        }
                                        ActionButton {
                                            visible: providerCard.modelData.added
                                            text: "Remove"
                                            onClicked: pulse.providerAction("remove", providerCard.modelData.id)
                                        }
                                        TextField {
                                            visible: providerCard.modelData.added && typeof providerCard.modelData.price === "number"
                                            width: 63
                                            height: 32
                                            color: window.ink
                                            Accessible.name: providerCard.modelData.name + " monthly price in USD"
                                            text: typeof providerCard.modelData.price === "number" ? String(providerCard.modelData.price) : ""
                                            validator: DoubleValidator { bottom: 0; top: 9999; decimals: 2; locale: "C" }
                                            selectByMouse: true
                                            onEditingFinished: {
                                                if (acceptableInput && Number(text) !== providerCard.modelData.price)
                                                    pulse.savePrice(providerCard.modelData.id, Number(text))
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
                ColumnLayout {
                    RowLayout {
                        Layout.fillWidth: true
                        Text {
                            Layout.fillWidth: true
                            text: "Dashboard title"
                            color: window.ink
                            wrapMode: Text.Wrap
                        }
                        ComboBox {
                            model: ["Full", "Compact", "Hidden"]
                            currentIndex: model.indexOf(pulse.dashboardTitle)
                            enabled: !pulse.demo
                            Accessible.name: "Dashboard title"
                            onActivated: pulse.setDashboardTitle(currentText)
                        }
                    }
                    Repeater {
                        model: [
                            ["Privacy mode", "privacy"], ["Pause monitoring", "paused"],
                            ["Show remaining percentage", "remaining"], ["Show absolute reset times", "absolute_reset"],
                            ["Comfortable spacing", "comfortable"], ["Start on login", "autostart"]
                        ]
                        delegate: CheckBox {
                            required property var modelData
                            text: modelData[0]
                            checked: !!pulse.options[modelData[1]]
                            enabled: !pulse.demo
                            onClicked: pulse.toggleOption(modelData[1])
                        }
                    }
                    ActionButton { text: "Clear usage cache"; enabled: !pulse.demo; onClicked: confirmCache.open() }
                    Item { Layout.fillHeight: true }
                    ActionButton { text: "Close"; onClicked: settings.close() }
                }
            }
        }
    }

    Dialog {
        id: confirmCache
        anchors.centerIn: Overlay.overlay
        modal: true
        title: "Clear cached usage readings?"
        standardButtons: Dialog.Yes | Dialog.Cancel
        onAccepted: pulse.clearCache()
    }

    Dialog {
        id: onboarding
        anchors.centerIn: Overlay.overlay
        modal: true
        closePolicy: Popup.NoAutoClose
        width: Math.min(window.width - 24, 420)
        title: "Welcome to TST Pulse"
        property var selected: []
        contentItem: ColumnLayout {
            Text {
                Layout.fillWidth: true
                text: "Choose the services you use. Connect your account in its own app when needed."
                wrapMode: Text.Wrap
                color: window.ink
            }
            Repeater {
                model: pulse.catalogRows.filter(row => row.detected)
                delegate: CheckBox {
                    required property var modelData
                    text: modelData.name + " · " + modelData.auth
                    onToggled: onboarding.selected = checked
                        ? onboarding.selected.concat([modelData.id])
                        : onboarding.selected.filter(key => key !== modelData.id)
                }
            }
            ActionButton {
                text: onboarding.selected.length > 0 ? "Start monitoring" : "Open dashboard"
                onClicked: { pulse.finishOnboarding(onboarding.selected); onboarding.close() }
            }
        }
    }

    Dialog {
        id: budgetSetup
        anchors.centerIn: Overlay.overlay
        title: "Monthly API budget in USD"
        property string key: ""
        standardButtons: Dialog.Save | Dialog.Cancel
        onAccepted: if (budgetAmount.acceptableInput) pulse.budget(key, Number(budgetAmount.text))
        contentItem: TextField {
            id: budgetAmount
            placeholderText: "0 disables the budget"
            validator: DoubleValidator { bottom: 0; top: 1000000; decimals: 2; locale: "C" }
        }
    }

    Dialog {
        id: accountSetup
        anchors.centerIn: Overlay.overlay
        title: "Add an account alias"
        standardButtons: Dialog.Ok | Dialog.Cancel
        onAccepted: pulse.addAccount(accountProvider.currentText, accountAlias.text)
        contentItem: ColumnLayout {
            ComboBox { id: accountProvider; model: ["openrouter", "router-credits", "copilot", "deepseek"] }
            TextField { id: accountAlias; placeholderText: "Alias, e.g. work" }
            Text {
                text: "Set the provider’s key with the alias as an uppercase suffix."
                wrapMode: Text.Wrap
                Layout.preferredWidth: 235
                color: window.muted
            }
        }
    }

    Dialog {
        id: manualSetup
        anchors.centerIn: Overlay.overlay
        title: "Claude /usage snapshot"
        standardButtons: Dialog.Save | Dialog.Cancel
        onAccepted: pulse.manualClaude(manualSession.text, manualWeekly.text, manualSessionReset.text, manualWeeklyReset.text)
        contentItem: ColumnLayout {
            TextField { id: manualSession; placeholderText: "Five-hour % used" }
            TextField { id: manualWeekly; placeholderText: "Weekly % used" }
            TextField { id: manualSessionReset; placeholderText: "Five-hour reset (optional ISO)" }
            TextField { id: manualWeeklyReset; placeholderText: "Weekly reset (optional ISO)" }
        }
    }

    Dialog {
        id: confirmClear
        anchors.centerIn: Overlay.overlay
        title: "Clear local usage history?"
        modal: true
        standardButtons: Dialog.Cancel | Dialog.Yes
        onAccepted: pulse.clearHistory()
    }

    Popup {
        id: history
        objectName: "pulseHistory"
        anchors.centerIn: Overlay.overlay
        width: Math.min(445, window.width - 24)
        height: Math.min(490, window.height - 24)
        modal: true
        padding: 14
        property var series: []
        property var keys: []
        property var names: []
        function load() {
            const key = keys[historyProvider.currentIndex]
            series = key ? pulse.history(key, [1, 7, 30][historyPeriod.currentIndex]) : []
        }
        onAboutToShow: {
            keys = pulse.providers.map(provider => provider.id)
            names = pulse.providers.map(provider => provider.name)
            historyProvider.currentIndex = keys.length ? 0 : -1
            load()
        }
        background: Rectangle { color: window.mantle; radius: 11; border.color: window.border }
        contentItem: ColumnLayout {
            spacing: 10
            RowLayout {
                Layout.fillWidth: true
                Text { Layout.fillWidth: true; text: "Usage history"; color: window.ink; font.pixelSize: 15 }
                ActionButton { text: "Close"; onClicked: history.close() }
            }
            RowLayout {
                Layout.fillWidth: true
                ComboBox {
                    id: historyProvider
                    Layout.fillWidth: true
                    model: history.names
                    onActivated: history.load()
                }
                ComboBox {
                    id: historyPeriod
                    model: ["24 hours", "Seven days", "Thirty days"]
                    currentIndex: 1
                    onActivated: history.load()
                }
            }
            Text {
                visible: history.series.length === 0
                text: pulse.demo ? "Demo samples stay out of history." : "No samples in this period."
                color: window.muted
                font.pixelSize: 12
            }
            ScrollView {
                id: historyScroll
                clip: true
                Layout.fillWidth: true
                Layout.fillHeight: true
                contentWidth: availableWidth
                ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                ColumnLayout {
                    width: historyScroll.availableWidth
                    spacing: 10
                    Repeater {
                        model: history.series
                        delegate: Rectangle {
                            id: chartCard
                            required property var modelData
                            Layout.fillWidth: true
                            height: 94
                            radius: 8
                            color: window.base
                            border.color: window.border
                            RowLayout {
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.top: parent.top
                                anchors.margins: 8
                                Text { Layout.fillWidth: true; text: chartCard.modelData.name; color: window.ink }
                                Text { text: chartCard.modelData.last; color: window.blue }
                            }
                            Canvas {
                                anchors.left: parent.left
                                anchors.right: parent.right
                                anchors.bottom: parent.bottom
                                anchors.margins: 9
                                height: 48
                                Component.onCompleted: requestPaint()
                                onWidthChanged: requestPaint()
                                onPaint: {
                                    const ctx = getContext("2d")
                                    ctx.clearRect(0, 0, width, height)
                                    ctx.strokeStyle = window.border
                                    for (const line of [4, height / 2, height - 4]) {
                                        ctx.beginPath()
                                        ctx.moveTo(2, line)
                                        ctx.lineTo(width - 2, line)
                                        ctx.stroke()
                                    }
                                    const row = chartCard.modelData
                                    const top = row.unit === "percent" ? 100 : Math.max(row.peak, 0.000001)
                                    ctx.strokeStyle = window.blue
                                    ctx.fillStyle = window.blue
                                    ctx.lineWidth = 2
                                    let previous = null
                                    for (const point of row.points) {
                                        const x = 2 + point[0] * (width - 4)
                                        const y = height - 4 - point[1] / top * (height - 8)
                                        if (previous && point[0] - previous[0] <= 0.10) {
                                            ctx.beginPath()
                                            ctx.moveTo(previous[1], previous[2])
                                            ctx.lineTo(x, y)
                                            ctx.stroke()
                                        }
                                        ctx.beginPath()
                                        ctx.arc(x, y, 2, 0, 2 * Math.PI)
                                        ctx.fill()
                                        previous = [point[0], x, y]
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
