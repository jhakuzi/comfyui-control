import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"

MdrWindowShell {
    id: crashWin
    objectName: "mdrCrashWindow"

    required property var vm

    windowTitleText: "Crash diagnostics"
    subtitleText: "MDR Render"
    showMinimize: false
    showMaximize: false
    width: 780
    height: 560
    minimumWidth: 540
    minimumHeight: 380
    modality: Qt.WindowModal
    visible: vm ? vm.crashOpen : false

    onClosing: function(closeEvent) {
        if (vm && vm.crashOpen) {
            vm.closeCrash()
        }
    }

    Shortcut {
        sequence: "Escape"
        onActivated: if (vm && vm.crashOpen) vm.closeCrash()
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 12

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            Label {
                text: "Crash diagnostics"
                color: crashWin.theme ? crashWin.theme.textPrimary : "#F5F5F7"
                font.family: crashWin.theme ? crashWin.theme.headingFamily : ""
                font.pixelSize: 16
                font.weight: Font.DemiBold
            }
            Label {
                text: "Inspect, copy, or export recorded ComfyUI crash reports."
                color: crashWin.theme ? crashWin.theme.textMuted : "#8E8E93"
                font.family: crashWin.theme ? crashWin.theme.uiFamily : ""
                font.pixelSize: 12
            }
        }

        MdrCard {
            theme: crashWin.theme
            variant: "card"
            Layout.fillWidth: true
            Layout.fillHeight: true

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 14
                spacing: 10

                MdrComboBox {
                    id: entriesCombo
                    theme: crashWin.theme
                    model: crashWin.vm ? crashWin.vm.crashEntryLabels : []
                    currentIndex: crashWin.vm ? crashWin.vm.crashSelectedIndex : 0
                    onActivated: function(idx) { if (crashWin.vm) crashWin.vm.selectCrashEntry(idx) }
                    Layout.fillWidth: true
                }

                MdrCard {
                    theme: crashWin.theme
                    variant: "tile"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true

                    Flickable {
                        id: crashFlick
                        anchors.fill: parent
                        anchors.margins: 4
                        contentWidth: width - 12
                        contentHeight: Math.max(height, crashTextArea.implicitHeight)
                        boundsBehavior: Flickable.StopAtBounds
                        clip: true

                        ScrollBar.vertical: MdrScrollBar {
                            trackColor: crashWin.theme ? crashWin.theme.consoleBg : "#151517"
                        }

                        TextArea {
                            id: crashTextArea
                            width: Math.max(40, crashFlick.width - 12)
                            readOnly: true
                            selectByMouse: true
                            wrapMode: TextEdit.Wrap
                            padding: 8
                            text: crashWin.vm ? crashWin.vm.crashText : "No crash diagnostics recorded."
                            color: crashWin.theme ? crashWin.theme.textSecondary : "#E5E5EA"
                            selectionColor: crashWin.theme ? crashWin.theme.accentBlue : "#0A84FF"
                            selectedTextColor: "#F5F5F7"
                            font.family: crashWin.theme ? crashWin.theme.monoFamily : ""
                            font.pixelSize: 11
                            background: null
                        }
                    }
                }

                Label {
                    text: "Common credential patterns are redacted. Review before sharing: local paths, prompts or other sensitive output may remain."
                    color: crashWin.theme ? crashWin.theme.textMuted : "#8E8E93"
                    font.family: crashWin.theme ? crashWin.theme.uiFamily : ""
                    font.pixelSize: 11
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    MdrButton {
                        theme: crashWin.theme
                        variant: "accent-outline"
                        text: "Copy diagnostics"
                        onClicked: if (crashWin.vm) crashWin.vm.copyCrashText()
                    }
                    MdrButton {
                        theme: crashWin.theme
                        text: "Export diagnostics"
                        onClicked: if (crashWin.vm) crashWin.vm.exportCrashText()
                    }
                    Item { Layout.fillWidth: true }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Item { Layout.fillWidth: true }
            MdrButton {
                theme: crashWin.theme
                text: "Close"
                onClicked: if (crashWin.vm) crashWin.vm.closeCrash()
            }
        }
    }
}
