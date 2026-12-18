import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"

MdrWindowShell {
    id: updateWin
    objectName: "mdrUpdateWindow"

    required property var vm

    windowTitleText: "Update ComfyUI"
    subtitleText: "Comfy CLI"
    showMinimize: false
    showMaximize: false
    width: 600
    height: 410
    minimumWidth: 500
    minimumHeight: 360
    modality: Qt.WindowModal
    visible: vm ? vm.updateOpen : false

    onClosing: function(closeEvent) {
        if (vm && vm.updateOpen) {
            vm.closeUpdate()
        }
    }

    Shortcut {
        sequence: "Escape"
        onActivated: if (vm && vm.updateOpen) vm.closeUpdate()
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 12

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            Label {
                text: "Update ComfyUI"
                color: updateWin.theme ? updateWin.theme.textPrimary : "#F5F5F7"
                font.family: updateWin.theme ? updateWin.theme.headingFamily : ""
                font.pixelSize: 16
                font.weight: Font.DemiBold
            }
            Label {
                text: "Uses Comfy CLI (comfy update) in the selected environment."
                color: updateWin.theme ? updateWin.theme.textMuted : "#8E8E93"
                font.family: updateWin.theme ? updateWin.theme.uiFamily : ""
                font.pixelSize: 12
            }
        }

        Label {
            text: updateWin.vm ? updateWin.vm.updateDirectory : ""
            color: updateWin.theme ? updateWin.theme.textMuted : "#8E8E93"
            font.family: updateWin.theme ? updateWin.theme.monoFamily : ""
            font.pixelSize: 11
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }

        MdrCard {
            theme: updateWin.theme
            variant: "card"
            Layout.fillWidth: true
            implicitHeight: cardCol.implicitHeight + 28

            ColumnLayout {
                id: cardCol
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 14
                spacing: 10

                GridLayout {
                    Layout.fillWidth: true
                    columns: 2
                    columnSpacing: 14
                    rowSpacing: 8

                    Label {
                        text: "Python / environment"
                        color: updateWin.theme ? updateWin.theme.textSecondary : "#E5E5EA"
                        font.family: updateWin.theme ? updateWin.theme.uiFamily : ""
                        font.pixelSize: 12
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        MdrTextField {
                            theme: updateWin.theme
                            placeholderText: "Environment folder or bin/python (blank: auto-detect)"
                            text: updateWin.vm ? updateWin.vm.updatePython : ""
                            onTextEdited: if (updateWin.vm) updateWin.vm.setUpdatePython(text)
                            Layout.fillWidth: true
                        }
                        MdrButton {
                            theme: updateWin.theme
                            compact: true
                            text: "Choose environment"
                            onClicked: if (updateWin.vm) updateWin.vm.browseUpdatePython()
                        }
                    }

                    Label {
                        text: "Comfy CLI executable"
                        color: updateWin.theme ? updateWin.theme.textSecondary : "#E5E5EA"
                        font.family: updateWin.theme ? updateWin.theme.uiFamily : ""
                        font.pixelSize: 12
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        MdrTextField {
                            theme: updateWin.theme
                            placeholderText: "Auto: ComfyUI environment's comfy, then PATH"
                            text: updateWin.vm ? updateWin.vm.updateCli : ""
                            onTextEdited: if (updateWin.vm) updateWin.vm.setUpdateCli(text)
                            Layout.fillWidth: true
                        }
                        MdrButton {
                            theme: updateWin.theme
                            compact: true
                            text: "Browse"
                            onClicked: if (updateWin.vm) updateWin.vm.browseUpdateCli()
                        }
                    }
                }

                Label {
                    text: "Runs comfy update in the selected ComfyUI Python environment, including requirements. Auto-detection prefers comfy inside the selected environment before falling back to PATH. Package changes may affect GPU dependencies."
                    color: updateWin.theme ? updateWin.theme.textSecondary : "#E5E5EA"
                    font.family: updateWin.theme ? updateWin.theme.uiFamily : ""
                    font.pixelSize: 12
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }

                Label {
                    text: "Repository safety checks stop the update if tracked files have local changes. "
                        + ((updateWin.vm && updateWin.vm.updateRunning)
                           ? "The running server will stop first and restart only after success."
                           : "The server will stay stopped after updating.")
                    color: updateWin.theme ? updateWin.theme.textMuted : "#8E8E93"
                    font.family: updateWin.theme ? updateWin.theme.uiFamily : ""
                    font.pixelSize: 11
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }
            }
        }

        Label {
            visible: text.length > 0
            text: updateWin.vm ? updateWin.vm.updateError : ""
            color: updateWin.theme ? updateWin.theme.statusError : "#FF453A"
            font.family: updateWin.theme ? updateWin.theme.uiFamily : ""
            font.pixelSize: 11
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }

        Item { Layout.fillHeight: true }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Item { Layout.fillWidth: true }
            MdrButton {
                theme: updateWin.theme
                text: "Cancel"
                onClicked: if (updateWin.vm) updateWin.vm.closeUpdate()
            }
            MdrButton {
                objectName: "updateConfirmBtn"
                theme: updateWin.theme
                text: "Update ComfyUI"
                variant: "primary"
                onClicked: if (updateWin.vm) updateWin.vm.acceptUpdate()
            }
        }
    }
}
