import QtQuick 2.15
import QtQuick.Controls 2.15

TextField {
    id: field

    required property var theme
    property bool monospace: false

    focusPolicy: Qt.StrongFocus
    selectByMouse: true
    implicitHeight: 34
    leftPadding: 10
    rightPadding: 10
    topPadding: 6
    bottomPadding: 6

    color: enabled ? (theme ? theme.textPrimary : "#F5F5F7") : (theme ? theme.textDisabled : "#5C5C62")
    placeholderTextColor: theme ? theme.textMuted : "#8E8E93"
    selectionColor: theme ? theme.accentBlue : "#0A84FF"
    selectedTextColor: "#F5F5F7"
    font.family: monospace ? (theme ? theme.monoFamily : "") : (theme ? theme.uiFamily : "")
    font.pixelSize: monospace ? 11 : 12

    background: Rectangle {
        radius: theme ? theme.controlRadius : 8
        color: enabled ? (theme ? theme.consoleBg : "#151517") : "#161618"
        border.width: field.activeFocus ? 2 : 1
        border.color: field.activeFocus
            ? (theme ? theme.accentBlue : "#0A84FF")
            : (theme ? theme.border : "#2C2C2C")
    }
}
