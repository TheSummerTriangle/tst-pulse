import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtCore
import org.kde.kirigami as Kirigami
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
    Plasmoid.backgroundHints: panel ? PlasmaCore.Types.DefaultBackground : PlasmaCore.Types.NoBackground
    preferredRepresentation: panel ? compactRepresentation : fullRepresentation
    // Plasma uses these to seed a new desktop instance and restores saved geometry itself.
    switchWidth: 340
    switchHeight: 320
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
        Layout.minimumWidth: 24
        Layout.preferredWidth: Math.max(24, indicators.implicitWidth + 8)
        Layout.minimumHeight: 22
        Accessible.role: Accessible.Button
        Accessible.name: "TST Pulse usage"
        Accessible.onPressAction: root.expanded = !root.expanded
        Keys.onReturnPressed: root.expanded = !root.expanded
        activeFocusOnTab: true
        Row {
            id: indicators
            anchors.centerIn: parent
            spacing: 5
            opacity: root.appearance.widgetOpacity / 100
            Kirigami.Icon {
                visible: root.verticalPanel || root.readings.length === 0
                source: "tst-pulse"
                width: 18
                height: width
            }
            Repeater {
                model: root.verticalPanel ? [] : root.readings
                Text {
                    required property var modelData
                    text: modelData.name.split(" ")[0]
                    color: root.colors[modelData.status_tone] || modelData.status_color
                    font.pixelSize: 11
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
        Layout.minimumWidth: 180
        Layout.minimumHeight: 96
        // Desktop size hints are live constraints in Plasma's grid, even preferred sizes.
        Layout.preferredWidth: root.panel ? 340 : -1
        Layout.preferredHeight: root.panel ? 320 : -1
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
