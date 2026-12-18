import QtQuick 2.15
import QtQuick.Controls 2.15

ScrollBar {
    id: bar

    property color trackColor: "#121212"
    property color thumbColor: "#3A3A40"
    property color thumbHoverColor: "#52525B"
    property color thumbPressedColor: "#686870"

    readonly property bool _needed: policy === ScrollBar.AlwaysOn
        || (policy === ScrollBar.AsNeeded && size > 0.0 && size < 0.999)

    policy: ScrollBar.AsNeeded
    visible: _needed
    implicitWidth: 10
    implicitHeight: 10
    padding: 2

    contentItem: Rectangle {
        implicitWidth: 6
        implicitHeight: 24
        radius: 3
        color: bar.pressed ? bar.thumbPressedColor : (bar.hovered ? bar.thumbHoverColor : bar.thumbColor)
        opacity: bar.active || bar.hovered || bar.pressed ? 1.0 : 0.78

        Behavior on opacity {
            NumberAnimation { duration: 120 }
        }
    }

    background: Rectangle {
        color: bar.trackColor
        radius: 3
    }
}
