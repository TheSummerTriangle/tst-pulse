import QtQuick
import QtQuick.Layouts
import QtCore
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasma5support as Support

PlasmoidItem {
    id: root
    property var readings: []
    property var colors: ({})
    property bool paused: false
    property string error: ""
    readonly property bool panel: Plasmoid.formFactor === PlasmaCore.Types.Horizontal
                                 || Plasmoid.formFactor === PlasmaCore.Types.Vertical
    readonly property string executable: StandardPaths.writableLocation(StandardPaths.HomeLocation).toString()
                                         .replace(/^file:\/\//, "") + "/.local/bin/tst-pulse"
    readonly property string command: "'" + decodeURIComponent(executable).replace(/'/g, "'\\''")
                                       + "' --widget" + (Plasmoid.configuration.demo ? " --demo" : "")
    onCommandChanged: { readings = []; error = "" }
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
                root.colors = payload.colors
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
            Text { text: "✦"; color: "#89b4fa"; font.pixelSize: 14 }
            Repeater {
                model: root.readings
                Text {
                    required property var modelData
                    text: modelData.name.split(" ")[0] + " " +
                          (modelData.health === "Available" ? "✓" :
                           modelData.health === "Exhausted" ? "!" :
                           modelData.health === "Reset soon" ? "↻" : "·")
                    color: modelData.accent
                    font.pixelSize: 11
                    Accessible.name: modelData.name + " " + modelData.health
                }
            }
        }
        TapHandler { onTapped: root.expanded = !root.expanded }
    }
    fullRepresentation: PulseMeters {
        Layout.minimumWidth: 325
        Layout.minimumHeight: 390
        Layout.preferredWidth: 380
        Layout.preferredHeight: 500
        providers: root.readings
        colors: root.colors
        demo: Plasmoid.configuration.demo
        paused: root.paused
        errorText: root.error
    }
}
