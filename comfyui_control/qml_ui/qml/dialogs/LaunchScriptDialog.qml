import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"

MdrWindowShell {
    id: scriptWin
    objectName: "mdrLaunchScriptWindow"

    required property var vm

    windowTitleText: "Create launch script"
    subtitleText: "Choose flags"
    showMinimize: false
    showMaximize: false
    width: 680
    height: 540
    minimumWidth: 520
    minimumHeight: 420
    modality: Qt.WindowModal
    visible: vm ? vm.launchScriptOpen : false

    onClosing: function(closeEvent) {
        if (vm && vm.launchScriptOpen) {
            vm.closeLaunchScript()
        }
    }

    Shortcut {
        sequence: "Escape"
        onActivated: if (vm && vm.launchScriptOpen) vm.closeLaunchScript()
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 12

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            Label {
                text: "Create launch script"
                color: scriptWin.theme ? scriptWin.theme.textPrimary : "#F5F5F7"
                font.family: scriptWin.theme ? scriptWin.theme.headingFamily : ""
                font.pixelSize: 16
                font.weight: Font.DemiBold
            }
            Label {
                text: "Use the selected Python environment, set the HIP allocator, and launch with these flags:"
                color: scriptWin.theme ? scriptWin.theme.textMuted : "#8E8E93"
                font.family: scriptWin.theme ? scriptWin.theme.uiFamily : ""
                font.pixelSize: 12
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
        }

        MdrCard {
            theme: scriptWin.theme
            variant: "card"
            Layout.fillWidth: true
            Layout.fillHeight: true

            Flickable {
                anchors.fill: parent
                anchors.margins: 12
                contentWidth: width - 12
                contentHeight: flagsPane.implicitHeight
                boundsBehavior: Flickable.StopAtBounds
                clip: true

                ScrollBar.vertical: MdrScrollBar {
                    trackColor: scriptWin.theme ? scriptWin.theme.panelBg : "#1C1C1C"
                }

                LaunchFlagsPane {
                    id: flagsPane
                    width: Math.max(200, parent.width - 12)
                    theme: scriptWin.theme
                    flagsVm: scriptWin.vm ? scriptWin.vm.scriptFlagsVm : null
                }
            }
        }

        Label {
            visible: text.length > 0
            text: scriptWin.vm ? scriptWin.vm.launchScriptError : ""
            color: scriptWin.theme ? scriptWin.theme.statusError : "#FF453A"
            font.family: scriptWin.theme ? scriptWin.theme.uiFamily : ""
            font.pixelSize: 11
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Item { Layout.fillWidth: true }
            MdrButton {
                theme: scriptWin.theme
                text: "Cancel"
                onClicked: if (scriptWin.vm) scriptWin.vm.closeLaunchScript()
            }
            MdrButton {
                theme: scriptWin.theme
                variant: "primary"
                text: "Choose script file"
                onClicked: if (scriptWin.vm) scriptWin.vm.acceptLaunchScript()
            }
        }
    }
}
