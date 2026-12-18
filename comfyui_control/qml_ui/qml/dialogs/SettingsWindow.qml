import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"

MdrWindowShell {
    id: settingsWin
    objectName: "mdrSettingsWindow"

    required property var vm

    windowTitleText: "Settings"
    subtitleText: "MDR Render"
    showMinimize: false
    showMaximize: false
    width: 700
    height: 640
    minimumWidth: 560
    minimumHeight: 440
    modality: Qt.WindowModal
    visible: vm ? vm.open : false

    onClosing: function(closeEvent) {
        if (vm && vm.open) {
            vm.cancel()
        }
    }

    Shortcut {
        sequence: "Escape"
        onActivated: if (vm && vm.open) vm.cancel()
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        // Single continuous scroll area backed by WINDOW_BG (#121212), zero opaque end bands
        Flickable {
            id: settingsScroll
            objectName: "settingsScroll"
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: width
            contentHeight: scrollColumn.implicitHeight + 30
            boundsBehavior: Flickable.StopAtBounds
            clip: true

            ScrollBar.vertical: MdrScrollBar {
                id: settingsVBar
                objectName: "settingsScrollBar"
                trackColor: settingsWin.theme ? settingsWin.theme.windowBg : "#121212"
            }

            ColumnLayout {
                id: scrollColumn
                x: 16
                y: 14
                width: Math.max(200, settingsScroll.width - 32 - (settingsVBar.visible ? 12 : 0))
                spacing: 12

                // --- Application Card ---
                MdrCard {
                    theme: settingsWin.theme
                    variant: "card"
                    Layout.fillWidth: true
                    implicitHeight: appCol.implicitHeight + 24

                    ColumnLayout {
                        id: appCol
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.leftMargin: 16
                        anchors.rightMargin: 16
                        anchors.topMargin: 12
                        spacing: 10

                        Label {
                            text: "Application"
                            color: settingsWin.theme ? settingsWin.theme.textPrimary : "#F5F5F7"
                            font.family: settingsWin.theme ? settingsWin.theme.headingFamily : ""
                            font.pixelSize: 15
                            font.weight: Font.DemiBold
                        }

                        Rectangle {
                            Layout.fillWidth: true
                            height: 1
                            color: settingsWin.theme ? settingsWin.theme.divider : "#26262A"
                        }

                        GridLayout {
                            Layout.fillWidth: true
                            columns: 2
                            columnSpacing: 14
                            rowSpacing: 8

                            Label {
                                text: "Application style"
                                color: settingsWin.theme ? settingsWin.theme.textSecondary : "#E5E5EA"
                                font.family: settingsWin.theme ? settingsWin.theme.uiFamily : ""
                                font.pixelSize: 12
                            }
                            MdrComboBox {
                                id: styleCombo
                                theme: settingsWin.theme
                                model: settingsWin.vm ? settingsWin.vm.styleLabels : ["System default"]
                                currentIndex: settingsWin.vm ? settingsWin.vm.styleIndex : 0
                                onActivated: function(idx) { if (settingsWin.vm) settingsWin.vm.setStyleIndex(idx) }
                                Layout.fillWidth: true
                            }

                            Label {
                                text: "Close button action"
                                color: settingsWin.theme ? settingsWin.theme.textSecondary : "#E5E5EA"
                                font.family: settingsWin.theme ? settingsWin.theme.uiFamily : ""
                                font.pixelSize: 12
                            }
                            MdrComboBox {
                                id: closeCombo
                                theme: settingsWin.theme
                                model: ["Ask me", "Keep running in tray", "Quit application"]
                                currentIndex: settingsWin.vm ? settingsWin.vm.closeBehaviorIndex : 0
                                onActivated: function(idx) { if (settingsWin.vm) settingsWin.vm.setCloseBehaviorIndex(idx) }
                                Layout.fillWidth: true
                            }

                            Label {
                                text: "Motion"
                                color: settingsWin.theme ? settingsWin.theme.textSecondary : "#E5E5EA"
                                font.family: settingsWin.theme ? settingsWin.theme.uiFamily : ""
                                font.pixelSize: 12
                            }
                            MdrCheckBox {
                                theme: settingsWin.theme
                                text: "Reduced motion (disable transitions and pulse lights)"
                                checked: settingsWin.theme ? settingsWin.theme.reducedMotion : false
                                onToggled: if (settingsWin.theme) settingsWin.theme.setReducedMotion(checked)
                            }
                        }
                    }
                }

                // --- Amber Warning Banner (scrolls smoothly inside same viewport) ---
                MdrCard {
                    objectName: "settingsLockBanner"
                    theme: settingsWin.theme
                    variant: "banner-warning"
                    visible: settingsWin.vm ? settingsWin.vm.launchLocked : false
                    Layout.fillWidth: true
                    implicitHeight: lockLabel.implicitHeight + 20

                    Label {
                        id: lockLabel
                        anchors.fill: parent
                        anchors.margins: 10
                        text: settingsWin.vm ? settingsWin.vm.launchLockMessage : ""
                        color: settingsWin.theme ? settingsWin.theme.textSecondary : "#E5E5EA"
                        font.family: settingsWin.theme ? settingsWin.theme.uiFamily : ""
                        font.pixelSize: 12
                        wrapMode: Text.WordWrap
                    }
                }

                // --- Launch Card ---
                MdrCard {
                    theme: settingsWin.theme
                    variant: "card"
                    enabled: settingsWin.vm ? !settingsWin.vm.launchLocked : true
                    opacity: enabled ? 1.0 : 0.65
                    Layout.fillWidth: true
                    implicitHeight: launchCol.implicitHeight + 24

                    ColumnLayout {
                        id: launchCol
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.leftMargin: 16
                        anchors.rightMargin: 16
                        anchors.topMargin: 12
                        spacing: 10

                        Label {
                            text: "Launch"
                            color: settingsWin.theme ? settingsWin.theme.textPrimary : "#F5F5F7"
                            font.family: settingsWin.theme ? settingsWin.theme.headingFamily : ""
                            font.pixelSize: 15
                            font.weight: Font.DemiBold
                        }

                        Rectangle {
                            Layout.fillWidth: true
                            height: 1
                            color: settingsWin.theme ? settingsWin.theme.divider : "#26262A"
                        }

                        GridLayout {
                            Layout.fillWidth: true
                            columns: 2
                            columnSpacing: 14
                            rowSpacing: 8

                            Label {
                                text: "ComfyUI folder"
                                color: settingsWin.theme ? settingsWin.theme.textSecondary : "#E5E5EA"
                                font.family: settingsWin.theme ? settingsWin.theme.uiFamily : ""
                                font.pixelSize: 12
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8
                                MdrTextField {
                                    objectName: "settingsComfyDirField"
                                    theme: settingsWin.theme
                                    text: settingsWin.vm ? settingsWin.vm.comfyDir : ""
                                    onTextEdited: if (settingsWin.vm) settingsWin.vm.setComfyDir(text)
                                    Layout.fillWidth: true
                                }
                                MdrButton {
                                    theme: settingsWin.theme
                                    text: "Browse"
                                    compact: true
                                    onClicked: if (settingsWin.vm) settingsWin.vm.browseComfyDir()
                                }
                            }

                            Label {
                                text: "Launch method"
                                color: settingsWin.theme ? settingsWin.theme.textSecondary : "#E5E5EA"
                                font.family: settingsWin.theme ? settingsWin.theme.uiFamily : ""
                                font.pixelSize: 12
                            }
                            MdrComboBox {
                                objectName: "settingsModeCombo"
                                theme: settingsWin.theme
                                model: ["Python — launch main.py", "Existing Bash launch script"]
                                currentIndex: settingsWin.vm ? settingsWin.vm.modeIndex : 0
                                onActivated: function(idx) { if (settingsWin.vm) settingsWin.vm.setModeIndex(idx) }
                                Layout.fillWidth: true
                            }

                            Label {
                                text: "ComfyUI Python"
                                color: settingsWin.theme ? settingsWin.theme.textSecondary : "#E5E5EA"
                                font.family: settingsWin.theme ? settingsWin.theme.uiFamily : ""
                                font.pixelSize: 12
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8
                                MdrTextField {
                                    objectName: "settingsPythonField"
                                    theme: settingsWin.theme
                                    placeholderText: "Environment folder, bin/python, or blank for auto-detection"
                                    text: settingsWin.vm ? settingsWin.vm.pythonPath : ""
                                    onTextEdited: if (settingsWin.vm) settingsWin.vm.setPythonPath(text)
                                    Layout.fillWidth: true
                                }
                                MdrButton {
                                    theme: settingsWin.theme
                                    text: "Browse"
                                    compact: true
                                    onClicked: if (settingsWin.vm) settingsWin.vm.browsePython()
                                }
                            }

                            Label {
                                text: "Launch script"
                                color: settingsWin.theme ? settingsWin.theme.textSecondary : "#E5E5EA"
                                font.family: settingsWin.theme ? settingsWin.theme.uiFamily : ""
                                font.pixelSize: 12
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8
                                enabled: settingsWin.vm ? settingsWin.vm.scriptMode : false
                                MdrTextField {
                                    objectName: "settingsScriptField"
                                    theme: settingsWin.theme
                                    text: settingsWin.vm ? settingsWin.vm.scriptPath : ""
                                    onTextEdited: if (settingsWin.vm) settingsWin.vm.setScriptPath(text)
                                    Layout.fillWidth: true
                                }
                                MdrButton {
                                    theme: settingsWin.theme
                                    text: "Browse"
                                    compact: true
                                    onClicked: if (settingsWin.vm) settingsWin.vm.browseScript()
                                }
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8

                            MdrButton {
                                objectName: "settingsFlagsToggleBtn"
                                theme: settingsWin.theme
                                compact: true
                                variant: "ghost"
                                checkable: true
                                checked: settingsWin.vm ? settingsWin.vm.flagsExpanded : false
                                text: (settingsWin.vm ? settingsWin.vm.flagsToggleLabel : "Edit launch flags")
                                    + ((settingsWin.vm && settingsWin.vm.flagsExpanded) ? " ▾" : " ▸")
                                onClicked: if (settingsWin.vm) settingsWin.vm.setFlagsExpanded(!settingsWin.vm.flagsExpanded)
                            }

                            Item { Layout.fillWidth: true }

                            MdrButton {
                                objectName: "settingsEditScriptBtn"
                                theme: settingsWin.theme
                                compact: true
                                variant: "accent-outline"
                                text: "Edit script file"
                                enabled: settingsWin.vm ? settingsWin.vm.scriptMode : false
                                onClicked: if (settingsWin.vm) settingsWin.vm.editScriptFile()
                            }
                        }

                        MdrCollapsible {
                            id: flagsCollapsible
                            objectName: "settingsFlagsCollapsible"
                            theme: settingsWin.theme
                            expanded: settingsWin.vm ? settingsWin.vm.flagsExpanded : false
                            topPadding: 10
                            Layout.topMargin: -10
                            Layout.fillWidth: true

                            MdrCard {
                                theme: settingsWin.theme
                                variant: "tile"
                                width: parent.width
                                implicitHeight: flagsPane.implicitHeight + 20

                                LaunchFlagsPane {
                                    id: flagsPane
                                    anchors.left: parent.left
                                    anchors.right: parent.right
                                    anchors.top: parent.top
                                    anchors.margins: 10
                                    theme: settingsWin.theme
                                    flagsVm: settingsWin.vm
                                }
                            }
                        }
                    }
                }

                // --- Folders & Storage Card (no NFS settings) ---
                MdrCard {
                    theme: settingsWin.theme
                    variant: "card"
                    enabled: settingsWin.vm ? !settingsWin.vm.launchLocked : true
                    opacity: enabled ? 1.0 : 0.65
                    Layout.fillWidth: true
                    implicitHeight: storageCol.implicitHeight + 24

                    ColumnLayout {
                        id: storageCol
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.leftMargin: 16
                        anchors.rightMargin: 16
                        anchors.topMargin: 12
                        spacing: 10

                        Label {
                            text: "Folders & Storage"
                            color: settingsWin.theme ? settingsWin.theme.textPrimary : "#F5F5F7"
                            font.family: settingsWin.theme ? settingsWin.theme.headingFamily : ""
                            font.pixelSize: 15
                            font.weight: Font.DemiBold
                        }

                        Rectangle {
                            Layout.fillWidth: true
                            height: 1
                            color: settingsWin.theme ? settingsWin.theme.divider : "#26262A"
                        }

                        GridLayout {
                            Layout.fillWidth: true
                            columns: 2
                            columnSpacing: 14
                            rowSpacing: 8

                            Label {
                                text: "Output folder"
                                color: settingsWin.theme ? settingsWin.theme.textSecondary : "#E5E5EA"
                                font.family: settingsWin.theme ? settingsWin.theme.uiFamily : ""
                                font.pixelSize: 12
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8
                                MdrTextField {
                                    objectName: "settingsOutputField"
                                    theme: settingsWin.theme
                                    placeholderText: "Default: ComfyUI/output"
                                    text: settingsWin.vm ? settingsWin.vm.outputDir : ""
                                    onTextEdited: if (settingsWin.vm) settingsWin.vm.setOutputDir(text)
                                    Layout.fillWidth: true
                                }
                                MdrButton {
                                    theme: settingsWin.theme
                                    text: "Browse"
                                    compact: true
                                    onClicked: if (settingsWin.vm) settingsWin.vm.browseOutputDir()
                                }
                            }

                            Label {
                                text: "Models folder"
                                color: settingsWin.theme ? settingsWin.theme.textSecondary : "#E5E5EA"
                                font.family: settingsWin.theme ? settingsWin.theme.uiFamily : ""
                                font.pixelSize: 12
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8
                                MdrTextField {
                                    objectName: "settingsModelsField"
                                    theme: settingsWin.theme
                                    placeholderText: "Default: ComfyUI/models"
                                    text: settingsWin.vm ? settingsWin.vm.modelsDir : ""
                                    onTextEdited: if (settingsWin.vm) settingsWin.vm.setModelsDir(text)
                                    Layout.fillWidth: true
                                }
                                MdrButton {
                                    theme: settingsWin.theme
                                    text: "Browse"
                                    compact: true
                                    onClicked: if (settingsWin.vm) settingsWin.vm.browseModelsDir()
                                }
                            }
                        }

                        Label {
                            text: "Local folders and already-mounted network paths are supported directly."
                            color: settingsWin.theme ? settingsWin.theme.textMuted : "#8E8E93"
                            font.family: settingsWin.theme ? settingsWin.theme.uiFamily : ""
                            font.pixelSize: 11
                            wrapMode: Text.WordWrap
                            Layout.fillWidth: true
                        }
                    }
                }

                // --- Updates Card (CLI-only) ---
                MdrCard {
                    theme: settingsWin.theme
                    variant: "card"
                    enabled: settingsWin.vm ? !settingsWin.vm.launchLocked : true
                    opacity: enabled ? 1.0 : 0.65
                    Layout.fillWidth: true
                    implicitHeight: updCol.implicitHeight + 24

                    ColumnLayout {
                        id: updCol
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.leftMargin: 16
                        anchors.rightMargin: 16
                        anchors.topMargin: 12
                        spacing: 10

                        Label {
                            text: "Updates"
                            color: settingsWin.theme ? settingsWin.theme.textPrimary : "#F5F5F7"
                            font.family: settingsWin.theme ? settingsWin.theme.headingFamily : ""
                            font.pixelSize: 15
                            font.weight: Font.DemiBold
                        }

                        Rectangle {
                            Layout.fillWidth: true
                            height: 1
                            color: settingsWin.theme ? settingsWin.theme.divider : "#26262A"
                        }

                        GridLayout {
                            Layout.fillWidth: true
                            columns: 2
                            columnSpacing: 14
                            rowSpacing: 8

                            Label {
                                text: "Comfy CLI executable"
                                color: settingsWin.theme ? settingsWin.theme.textSecondary : "#E5E5EA"
                                font.family: settingsWin.theme ? settingsWin.theme.uiFamily : ""
                                font.pixelSize: 12
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8
                                MdrTextField {
                                    objectName: "settingsComfyCliField"
                                    theme: settingsWin.theme
                                    placeholderText: "Auto: ComfyUI environment's comfy, then PATH"
                                    text: settingsWin.vm ? settingsWin.vm.comfyCli : ""
                                    onTextEdited: if (settingsWin.vm) settingsWin.vm.setComfyCli(text)
                                    Layout.fillWidth: true
                                }
                                MdrButton {
                                    theme: settingsWin.theme
                                    text: "Browse"
                                    compact: true
                                    onClicked: if (settingsWin.vm) settingsWin.vm.browseComfyCli()
                                }
                            }
                        }

                        Label {
                            text: "Updates run comfy update inside the selected ComfyUI environment, auto-detecting comfy there before falling back to PATH. Custom nodes are not updated."
                            color: settingsWin.theme ? settingsWin.theme.textMuted : "#8E8E93"
                            font.family: settingsWin.theme ? settingsWin.theme.uiFamily : ""
                            font.pixelSize: 11
                            wrapMode: Text.WordWrap
                            Layout.fillWidth: true
                        }
                    }
                }

                // --- Monitoring & Crash Recovery Card ---
                MdrCard {
                    theme: settingsWin.theme
                    variant: "card"
                    enabled: settingsWin.vm ? !settingsWin.vm.launchLocked : true
                    opacity: enabled ? 1.0 : 0.65
                    Layout.fillWidth: true
                    implicitHeight: monCol.implicitHeight + 24

                    ColumnLayout {
                        id: monCol
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.leftMargin: 16
                        anchors.rightMargin: 16
                        anchors.topMargin: 12
                        spacing: 10

                        Label {
                            text: "Monitoring & Crash Recovery"
                            color: settingsWin.theme ? settingsWin.theme.textPrimary : "#F5F5F7"
                            font.family: settingsWin.theme ? settingsWin.theme.headingFamily : ""
                            font.pixelSize: 15
                            font.weight: Font.DemiBold
                        }

                        Rectangle {
                            Layout.fillWidth: true
                            height: 1
                            color: settingsWin.theme ? settingsWin.theme.divider : "#26262A"
                        }

                        MdrCheckBox {
                            objectName: "settingsMonitoringCheck"
                            theme: settingsWin.theme
                            text: "Show system and generation monitoring"
                            checked: settingsWin.vm ? settingsWin.vm.monitoringEnabled : true
                            onToggled: if (settingsWin.vm) settingsWin.vm.setMonitoringEnabled(checked)
                        }

                        MdrCheckBox {
                            theme: settingsWin.theme
                            text: "Automatically restart ComfyUI after a crash"
                            checked: settingsWin.vm ? settingsWin.vm.autoRestart : true
                            onToggled: if (settingsWin.vm) settingsWin.vm.setAutoRestart(checked)
                        }

                        GridLayout {
                            Layout.fillWidth: true
                            columns: 2
                            columnSpacing: 14
                            rowSpacing: 8

                            Label {
                                text: "Maximum restart attempts"
                                color: settingsWin.theme ? settingsWin.theme.textSecondary : "#E5E5EA"
                                font.family: settingsWin.theme ? settingsWin.theme.uiFamily : ""
                                font.pixelSize: 12
                            }
                            MdrSpinBox {
                                theme: settingsWin.theme
                                from: 1
                                to: 20
                                value: settingsWin.vm ? settingsWin.vm.restartLimit : 3
                                enabled: settingsWin.vm ? settingsWin.vm.autoRestart : true
                                onValueModified: if (settingsWin.vm) settingsWin.vm.setRestartLimit(value)
                            }

                            Label {
                                text: "Initial retry delay"
                                color: settingsWin.theme ? settingsWin.theme.textSecondary : "#E5E5EA"
                                font.family: settingsWin.theme ? settingsWin.theme.uiFamily : ""
                                font.pixelSize: 12
                            }
                            MdrSpinBox {
                                theme: settingsWin.theme
                                from: 1
                                to: 60
                                suffix: " s"
                                value: settingsWin.vm ? settingsWin.vm.restartBackoff : 2
                                enabled: settingsWin.vm ? settingsWin.vm.autoRestart : true
                                onValueModified: if (settingsWin.vm) settingsWin.vm.setRestartBackoff(value)
                            }
                        }

                        Label {
                            text: "Retry delays double up to 60 seconds. The counter resets after 5 minutes of stable runtime. Intentional stops are never restarted."
                            color: settingsWin.theme ? settingsWin.theme.textMuted : "#8E8E93"
                            font.family: settingsWin.theme ? settingsWin.theme.uiFamily : ""
                            font.pixelSize: 11
                            wrapMode: Text.WordWrap
                            Layout.fillWidth: true
                        }
                    }
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            height: 1
            color: settingsWin.theme ? settingsWin.theme.divider : "#26262A"
        }

        // Fixed footer with Save / Cancel & inline validation notice
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 58
            color: "transparent"

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 16
                anchors.rightMargin: 16
                spacing: 8

                Label {
                    objectName: "settingsErrorLabel"
                    text: settingsWin.vm ? settingsWin.vm.errorMessage : ""
                    visible: text.length > 0
                    color: settingsWin.theme ? settingsWin.theme.statusError : "#FF453A"
                    font.family: settingsWin.theme ? settingsWin.theme.uiFamily : ""
                    font.pixelSize: 11
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }

                Item {
                    visible: !(settingsWin.vm && settingsWin.vm.errorMessage.length > 0)
                    Layout.fillWidth: true
                }

                MdrButton {
                    objectName: "settingsCancelBtn"
                    theme: settingsWin.theme
                    text: "Cancel"
                    variant: "default"
                    onClicked: if (settingsWin.vm) settingsWin.vm.cancel()
                }

                MdrButton {
                    objectName: "settingsSaveBtn"
                    theme: settingsWin.theme
                    text: "Save"
                    variant: "primary"
                    onClicked: if (settingsWin.vm) settingsWin.vm.save()
                }
            }
        }
    }
}
