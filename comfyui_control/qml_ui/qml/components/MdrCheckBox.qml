import QtQuick 2.15
import QtQuick.Controls 2.15

CheckBox {
    id: box

    required property var theme
    property string tooltipText: ""

    focusPolicy: Qt.StrongFocus
    hoverEnabled: true
    spacing: 8
    padding: 2
    font.family: theme ? theme.uiFamily : ""
    font.pixelSize: 12

    Accessible.role: Accessible.CheckBox
    Accessible.name: text

    ToolTip.visible: tooltipText.length > 0 && hovered
    ToolTip.delay: 500
    ToolTip.text: tooltipText

    indicator: Rectangle {
        implicitWidth: 16
        implicitHeight: 16
        x: box.leftPadding
        y: parent.height / 2 - height / 2
        radius: 4
        color: box.checked
            ? (box.enabled ? (theme ? theme.accentBlue : "#0A84FF") : "#26486B")
            : (box.hovered ? "#242428" : "#151517")
        border.width: box.activeFocus ? 2 : 1
        border.color: box.activeFocus
            ? "#6BB6FF"
            : (box.checked ? (box.enabled ? "#0A84FF" : "#26486B") : (theme ? theme.border : "#2C2C2C"))

        Canvas {
            anchors.fill: parent
            visible: box.checked
            onPaint: {
                var ctx = getContext("2d")
                ctx.clearRect(0, 0, width, height)
                ctx.strokeStyle = box.enabled ? "#F5F5F7" : "#8E8E93"
                ctx.lineWidth = 2.0
                ctx.lineCap = "round"
                ctx.lineJoin = "round"
                ctx.beginPath()
                ctx.moveTo(3.5, 8.2)
                ctx.lineTo(6.8, 11.4)
                ctx.lineTo(12.5, 4.6)
                ctx.stroke()
            }
        }
    }

    contentItem: Label {
        text: box.text
        font: box.font
        color: box.enabled ? (theme ? theme.textSecondary : "#E5E5EA") : (theme ? theme.textDisabled : "#5C5C62")
        verticalAlignment: Text.AlignVCenter
        leftPadding: box.indicator.width + box.spacing
        wrapMode: Text.WordWrap
    }
}
