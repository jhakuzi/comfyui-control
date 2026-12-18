import QtQuick 2.15
import QtQuick.Controls 2.15

ComboBox {
    id: combo

    required property var theme

    focusPolicy: Qt.StrongFocus
    hoverEnabled: true
    implicitHeight: 34
    leftPadding: 10
    rightPadding: 28

    font.family: theme ? theme.uiFamily : ""
    font.pixelSize: 12

    delegate: ItemDelegate {
        width: combo.width
        height: 30
        highlighted: combo.highlightedIndex === index
        hoverEnabled: true

        contentItem: Label {
            text: combo.textRole ? (Array.isArray(combo.model) ? modelData[combo.textRole] : (model[combo.textRole] !== undefined ? model[combo.textRole] : modelData)) : modelData
            color: highlighted || combo.currentIndex === index ? "#F5F5F7" : "#E5E5EA"
            font.family: combo.theme ? combo.theme.uiFamily : ""
            font.pixelSize: 12
            elide: Text.ElideRight
            verticalAlignment: Text.AlignVCenter
            leftPadding: 10
            rightPadding: 10
        }

        background: Rectangle {
            radius: 6
            color: highlighted ? "#28282C" : (hovered ? "#242428" : "transparent")
        }
    }

    indicator: Canvas {
        x: combo.width - width - 10
        y: combo.topPadding + (combo.availableHeight - height) / 2
        width: 10
        height: 6
        property color strokeColor: combo.enabled ? "#8E8E93" : "#5C5C62"
        onStrokeColorChanged: requestPaint()
        onPaint: {
            var ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            ctx.strokeStyle = strokeColor
            ctx.lineWidth = 1.6
            ctx.lineCap = "round"
            ctx.lineJoin = "round"
            ctx.beginPath()
            ctx.moveTo(1.5, 1.5)
            ctx.lineTo(5.0, 5.0)
            ctx.lineTo(8.5, 1.5)
            ctx.stroke()
        }
    }

    contentItem: Label {
        text: combo.displayText
        font: combo.font
        color: combo.enabled ? (theme ? theme.textPrimary : "#F5F5F7") : (theme ? theme.textDisabled : "#5C5C62")
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
        leftPadding: 2
    }

    background: Rectangle {
        radius: theme ? theme.controlRadius : 8
        color: combo.enabled ? (combo.hovered ? "#242428" : (theme ? theme.controlBg : "#1C1C1F")) : "#161618"
        border.width: combo.activeFocus ? 2 : 1
        border.color: combo.activeFocus
            ? (theme ? theme.accentBlue : "#0A84FF")
            : (theme ? theme.border : "#2C2C2C")
    }

    popup: Popup {
        y: combo.height + 3
        width: combo.width
        implicitHeight: Math.min(260, contentItem.implicitHeight + 8)
        padding: 4

        enter: Transition {
            enabled: !(combo.theme && combo.theme.reducedMotion)
            NumberAnimation { property: "opacity"; from: 0.0; to: 1.0; duration: 150; easing.type: Easing.OutCubic }
            NumberAnimation { property: "y"; from: combo.height - 2; to: combo.height + 3; duration: 150; easing.type: Easing.OutCubic }
        }
        exit: Transition {
            enabled: !(combo.theme && combo.theme.reducedMotion)
            NumberAnimation { property: "opacity"; from: 1.0; to: 0.0; duration: 100; easing.type: Easing.OutCubic }
        }

        contentItem: ListView {
            clip: true
            implicitHeight: contentHeight
            model: combo.popup.visible ? combo.delegateModel : null
            currentIndex: combo.highlightedIndex
            ScrollBar.vertical: MdrScrollBar {
                trackColor: "#1C1C1F"
            }
        }

        background: Rectangle {
            radius: 10
            color: "#1C1C1F"
            border.width: 1
            border.color: combo.theme ? combo.theme.border : "#2C2C2C"
        }
    }
}
