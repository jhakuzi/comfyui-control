import QtQuick 2.15
import QtQuick.Controls 2.15

SpinBox {
    id: spin

    required property var theme
    property string suffix: ""

    focusPolicy: Qt.StrongFocus
    editable: true
    implicitHeight: 34
    implicitWidth: 140
    font.family: theme ? theme.monoFamily : ""
    font.pixelSize: 12

    textFromValue: function(value, locale) {
        return String(value) + (suffix ? suffix : "")
    }
    valueFromText: function(text, locale) {
        var stripped = suffix ? text.replace(suffix, "").trim() : text.trim()
        var parsed = parseInt(stripped, 10)
        return isNaN(parsed) ? spin.value : parsed
    }

    contentItem: TextInput {
        z: 2
        text: spin.displayText
        font: spin.font
        color: spin.enabled ? (theme ? theme.textPrimary : "#F5F5F7") : (theme ? theme.textDisabled : "#5C5C62")
        selectionColor: theme ? theme.accentBlue : "#0A84FF"
        selectedTextColor: "#F5F5F7"
        horizontalAlignment: Qt.AlignHCenter
        verticalAlignment: Qt.AlignVCenter
        readOnly: !spin.editable
        validator: spin.validator
        inputMethodHints: Qt.ImhDigitsOnly
        onEditingFinished: {
            var v = spin.valueFromText(text, spin.locale)
            spin.value = Math.max(spin.from, Math.min(spin.to, v))
            spin.valueModified()
        }
    }

    up.indicator: Rectangle {
        x: spin.mirrored ? 0 : parent.width - width
        height: parent.height
        width: 28
        radius: 6
        color: spin.up.pressed ? "#28282C" : (spin.up.hovered ? "#242428" : "transparent")

        Label {
            anchors.centerIn: parent
            text: "+"
            font.pixelSize: 14
            color: spin.enabled ? "#E5E5EA" : "#5C5C62"
        }
    }

    down.indicator: Rectangle {
        x: spin.mirrored ? parent.width - width : 0
        height: parent.height
        width: 28
        radius: 6
        color: spin.down.pressed ? "#28282C" : (spin.down.hovered ? "#242428" : "transparent")

        Label {
            anchors.centerIn: parent
            text: "−"
            font.pixelSize: 14
            color: spin.enabled ? "#E5E5EA" : "#5C5C62"
        }
    }

    background: Rectangle {
        radius: theme ? theme.controlRadius : 8
        color: spin.enabled ? (theme ? theme.consoleBg : "#151517") : "#161618"
        border.width: spin.activeFocus ? 2 : 1
        border.color: spin.activeFocus
            ? (theme ? theme.accentBlue : "#0A84FF")
            : (theme ? theme.border : "#2C2C2C")
    }
}
