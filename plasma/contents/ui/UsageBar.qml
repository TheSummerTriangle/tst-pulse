import QtQuick

Rectangle {
    id: bar

    property real percent: 0
    property color fillColor: "transparent"

    radius: height / 2

    Rectangle {
        height: bar.height
        width: bar.width * bar.percent / 100
        radius: Math.min(height, width) / 2
        color: bar.fillColor
    }
}
