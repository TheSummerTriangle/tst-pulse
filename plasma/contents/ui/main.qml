import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtCore
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasma5support as Support
import "Appearance.js" as Appearance

PlasmoidItem {
    id: root
    property var readings: []
    property var payload: ({})
    property bool paused: false
    property string error: ""
    readonly property var appearance: {
        const values = Appearance.preset("Minimal")
        for (const key of Object.keys(values))
            values[key] = Plasmoid.configuration[key] ?? values[key]
        return values
    }
    readonly property real widgetScale: appearance.widgetScale / 100
    readonly property string theme: Appearance.themes[Plasmoid.configuration.widgetTheme] || ""
    readonly property var colors: payload.palettes?.[theme] || payload.colors || ({})
    readonly property bool panel: Plasmoid.formFactor === PlasmaCore.Types.Horizontal
                                 || Plasmoid.formFactor === PlasmaCore.Types.Vertical
    readonly property bool verticalPanel: Plasmoid.formFactor === PlasmaCore.Types.Vertical
    readonly property string executable: StandardPaths.writableLocation(StandardPaths.HomeLocation).toString()
                                         .replace(/^file:\/\//, "") + "/.local/bin/tst-pulse"
    readonly property string command: "'" + decodeURIComponent(executable).replace(/'/g, "'\\''")
                                       + "' --widget" + (Plasmoid.configuration.demo ? " --demo" : "")
    onCommandChanged: { readings = []; payload = ({}); paused = false; error = "" }
    Plasmoid.backgroundHints: panel && !appearance.transparentBackground && appearance.widgetOpacity > 0
                              ? PlasmaCore.Types.DefaultBackground : PlasmaCore.Types.NoBackground
    // Positive switch dimensions would override this choice when the desktop widget is resized.
    preferredRepresentation: panel ? compactRepresentation : fullRepresentation
    Support.DataSource {
        engine: "executable"
        connectedSources: [root.command]
        interval: 20000
        onNewData: function(source, data) {
            if (source !== root.command)
                return
            try {
                const payload = JSON.parse(data.stdout)
                root.readings = payload.providers
                root.paused = payload.paused
                root.payload = payload
                root.error = ""
            } catch (err) {
                root.readings = []
                root.error = "Install TST Pulse to read the local cache."
            }
        }
    }
    compactRepresentation: Item {
        Layout.minimumWidth: Math.ceil(24 * root.widgetScale)
        Layout.minimumHeight: Math.ceil(22 * root.widgetScale)
        Layout.preferredWidth: Math.ceil(Math.max(24, meters.implicitWidth + 8) * root.widgetScale)
        Layout.preferredHeight: Math.ceil(Math.max(22, meters.implicitHeight + 8) * root.widgetScale)
        Accessible.role: Accessible.Button
        Accessible.name: "TST Pulse usage"
        Accessible.onPressAction: root.expanded = !root.expanded
        Keys.onReturnPressed: root.expanded = !root.expanded
        activeFocusOnTab: true
        Grid {
            id: meters
            anchors.centerIn: parent
            columns: root.verticalPanel ? 1 : Math.max(1, root.readings.length)
            spacing: 5
            scale: root.widgetScale
            opacity: root.appearance.widgetOpacity / 100
            Repeater {
                model: root.readings.length ? root.readings : [null]
                UsageBar {
                    required property var modelData
                    readonly property var reading: modelData?.rows.find(row => typeof row.used === "number")
                    width: 26
                    height: 5
                    color: root.colors.surface || "#313244"
                    percent: reading ? (reading.fill ?? reading.used) : 0
                    fillColor: reading ? (root.colors[reading.tone] || reading.color) : "transparent"
                    Accessible.role: Accessible.StaticText
                    Accessible.name: reading ? modelData.name + " " + reading.name + " " + reading.display
                                             : (modelData?.name || "TST Pulse") + " usage unavailable"
                }
            }
        }
        HoverHandler { id: panelHover }
        ToolTip.visible: panelHover.hovered && !root.expanded
        ToolTip.text: root.readings.map(provider => provider.name + " (" + provider.status + ")").join("\n")
                      || "TST Pulse usage"
        TapHandler { onTapped: root.expanded = !root.expanded }
    }
    fullRepresentation: PulseMeters {
        Layout.minimumWidth: Math.ceil(180 * widgetScale)
        Layout.minimumHeight: Math.ceil(96 * widgetScale)
        // Desktop size hints are live constraints in Plasma's grid, even preferred sizes.
        Layout.preferredWidth: root.panel ? Math.ceil(340 * widgetScale) : -1
        Layout.preferredHeight: root.panel ? Math.ceil(320 * widgetScale) : -1
        providers: root.readings
        colors: root.colors
        appearance: root.appearance
        panel: root.panel
        demo: Plasmoid.configuration.demo
        paused: root.paused
        errorText: root.error
        recommendation: root.payload.recommendation || ""
        updated: root.payload.updated || ""
    }
}
