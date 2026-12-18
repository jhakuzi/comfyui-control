import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"

MdrWindowShell {
    id: welcomeWin
    objectName: "mdrWelcomeWindow"

    required property var vm

    windowTitleText: "Set up ComfyUI"
    subtitleText: "MDR Render"
    showMinimize: false
    showMaximize: false
    width: 480
    height: 270
    minimumWidth: 420
    minimumHeight: 240
    modality: Qt.WindowModal
    visible: vm ? vm.welcomeOpen : false

    onClosing: function(closeEvent) {
        if (vm && vm.welcomeOpen) {
            vm.closeWelcome()
        }
    }

    Shortcut {
        sequence: "Escape"
        onActivated: if (vm && vm.welcomeOpen) vm.closeWelcome()
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 12

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            Label {
                text: "Where is your ComfyUI installation?"
                color: welcomeWin.theme ? welcomeWin.theme.textPrimary : "#F5F5F7"
                font.family: welcomeWin.theme ? welcomeWin.theme.headingFamily : ""
                font.pixelSize: 16
                font.weight: Font.DemiBold
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
            Label {
                text: "Choose an existing folder containing main.py, or install a new copy with Comfy CLI."
                color: welcomeWin.theme ? welcomeWin.theme.textMuted : "#8E8E93"
                font.family: welcomeWin.theme ? welcomeWin.theme.uiFamily : ""
                font.pixelSize: 12
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
        }

        MdrCard {
            theme: welcomeWin.theme
            variant: "card"
            Layout.fillWidth: true
            implicitHeight: choiceCol.implicitHeight + 28

            ColumnLayout {
                id: choiceCol
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 14
                spacing: 10

                MdrButton {
                    objectName: "welcomeExistingBtn"
                    theme: welcomeWin.theme
                    variant: "primary"
                    text: "Choose existing installation"
                    implicitHeight: 38
                    Layout.fillWidth: true
                    onClicked: if (welcomeWin.vm) welcomeWin.vm.chooseWelcomeOption("existing")
                }

                MdrButton {
                    objectName: "welcomeInstallBtn"
                    theme: welcomeWin.theme
                    variant: "accent-outline"
                    text: "Install with Comfy CLI"
                    implicitHeight: 38
                    Layout.fillWidth: true
                    onClicked: if (welcomeWin.vm) welcomeWin.vm.chooseWelcomeOption("install")
                }
            }
        }

        Item { Layout.fillHeight: true }

        RowLayout {
            Layout.fillWidth: true
            Item { Layout.fillWidth: true }
            MdrButton {
                theme: welcomeWin.theme
                text: "Cancel"
                onClicked: if (welcomeWin.vm) welcomeWin.vm.closeWelcome()
            }
        }
    }
}
