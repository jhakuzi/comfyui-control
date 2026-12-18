import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"

Rectangle {
    id: overlay
    objectName: "confirmDialogOverlay"

    required property var theme
    property string requestId: ""
    property string titleText: ""
    property string messageText: ""
    property string detailText: ""
    property string primaryLabel: "OK"
    property string secondaryLabel: ""
    property string cancelLabel: "Cancel"
    property string checkboxLabel: ""
    property bool checkboxChecked: false

    signal responded(string requestId, string action, bool remember)

    function openConfirm(reqId, title, message, detail, primary, secondary, cancel, cbLabel, cbDefault) {
        requestId = reqId || ""
        titleText = title || "Confirm"
        messageText = message || ""
        detailText = detail || ""
        primaryLabel = primary || "OK"
        secondaryLabel = secondary || ""
        cancelLabel = cancel !== undefined ? cancel : "Cancel"
        checkboxLabel = cbLabel || ""
        checkboxChecked = Boolean(cbDefault)
        visible = true
        forceActiveFocus()
    }

    function rejectDialog() {
        var rid = requestId
        visible = false
        responded(rid, "cancel", checkboxChecked)
    }

    visible: false
    color: Qt.rgba(0.03, 0.03, 0.04, 0.72)
    z: 100

    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.AllButtons
    }

    MdrCard {
        id: box
        theme: overlay.theme
        variant: "card"
        anchors.centerIn: parent
        width: Math.min(480, Math.max(320, parent.width - 48))
        implicitHeight: col.implicitHeight + 32

        ColumnLayout {
            id: col
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 16
            spacing: 10

            Label {
                text: overlay.titleText
                color: overlay.theme ? overlay.theme.textPrimary : "#F5F5F7"
                font.family: overlay.theme ? overlay.theme.headingFamily : ""
                font.pixelSize: 15
                font.weight: Font.DemiBold
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }

            Label {
                text: overlay.messageText
                color: overlay.theme ? overlay.theme.textSecondary : "#E5E5EA"
                font.family: overlay.theme ? overlay.theme.uiFamily : ""
                font.pixelSize: 12
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }

            Label {
                visible: overlay.detailText.length > 0
                text: overlay.detailText
                color: overlay.theme ? overlay.theme.textMuted : "#8E8E93"
                font.family: overlay.theme ? overlay.theme.uiFamily : ""
                font.pixelSize: 11
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }

            MdrCheckBox {
                visible: overlay.checkboxLabel.length > 0
                theme: overlay.theme
                text: overlay.checkboxLabel
                checked: overlay.checkboxChecked
                onToggled: overlay.checkboxChecked = checked
                Layout.fillWidth: true
            }

            RowLayout {
                Layout.fillWidth: true
                Layout.topMargin: 6
                spacing: 8

                Item { Layout.fillWidth: true }

                MdrButton {
                    visible: overlay.cancelLabel.length > 0
                    theme: overlay.theme
                    text: overlay.cancelLabel
                    variant: "default"
                    onClicked: overlay.rejectDialog()
                }

                MdrButton {
                    visible: overlay.secondaryLabel.length > 0
                    theme: overlay.theme
                    text: overlay.secondaryLabel
                    variant: "danger"
                    onClicked: {
                        var rid = overlay.requestId
                        overlay.visible = false
                        overlay.responded(rid, "secondary", overlay.checkboxChecked)
                    }
                }

                MdrButton {
                    theme: overlay.theme
                    text: overlay.primaryLabel
                    variant: "primary"
                    onClicked: {
                        var rid = overlay.requestId
                        overlay.visible = false
                        overlay.responded(rid, "primary", overlay.checkboxChecked)
                    }
                }
            }
        }
    }
}
