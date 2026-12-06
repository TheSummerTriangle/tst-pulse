import QtQuick
import QtQuick.Controls
Item {
    property alias cfg_demo: demo.checked
    implicitHeight: demo.implicitHeight
    CheckBox { id: demo; text: "Presentation mode (synthetic usage)" }
}
