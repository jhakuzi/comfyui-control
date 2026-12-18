import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"

MdrWindowShell {
    id: wfWin
    objectName: "mdrWorkflowsWindow"

    required property var vm

    windowTitleText: "Install bundled workflows"
    subtitleText: "MDR Render"
    showMinimize: false
    showMaximize: false
    width: 660
    height: 600
    minimumWidth: 520
    minimumHeight: 440
    modality: Qt.WindowModal
    visible: vm ? vm.workflowsOpen : false

    onClosing: function(closeEvent) {
        if (vm && !vm.allowWorkflowsClose()) {
            closeEvent.accepted = false
        }
    }

    Shortcut {
        sequence: "Escape"
        onActivated: if (vm && vm.workflowsOpen) vm.closeWorkflows()
    }

    Connections {
        target: wfWin.vm
        function onWorkflowsConfirmNeeded(kind, title, message, primary) {
            wfConfirm.openConfirm(kind, title, message, "", primary, "", "Cancel", "", false)
        }
    }

    ConfirmDialog {
        id: wfConfirm
        objectName: "workflowConfirmDialog"
        theme: wfWin.theme
        anchors.fill: parent
        onResponded: function(reqId, action, _rem) {
            if (wfWin.vm) wfWin.vm.respondWorkflowConfirm(reqId, action)
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 12

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            Label {
                text: "Install bundled workflows"
                color: wfWin.theme ? wfWin.theme.textPrimary : "#F5F5F7"
                font.family: wfWin.theme ? wfWin.theme.headingFamily : ""
                font.pixelSize: 16
                font.weight: Font.DemiBold
            }
            Label {
                text: "Choose the workflows to add to this ComfyUI installation. This copies workflow files only."
                color: wfWin.theme ? wfWin.theme.textMuted : "#8E8E93"
                font.family: wfWin.theme ? wfWin.theme.uiFamily : ""
                font.pixelSize: 12
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
        }

        MdrCard {
            theme: wfWin.theme
            variant: "card"
            Layout.fillWidth: true
            implicitHeight: destCol.implicitHeight + 24

            ColumnLayout {
                id: destCol
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 14
                spacing: 8

                Label {
                    text: "Destination"
                    color: wfWin.theme ? wfWin.theme.textPrimary : "#F5F5F7"
                    font.family: wfWin.theme ? wfWin.theme.headingFamily : ""
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                }

                Label {
                    text: wfWin.vm ? wfWin.vm.workflowsDestination : ""
                    color: wfWin.theme ? wfWin.theme.textMuted : "#8E8E93"
                    font.family: wfWin.theme ? wfWin.theme.monoFamily : ""
                    font.pixelSize: 11
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }

                Rectangle {
                    Layout.fillWidth: true
                    height: 1
                    color: wfWin.theme ? wfWin.theme.divider : "#26262A"
                }

                Repeater {
                    model: wfWin.vm ? wfWin.vm.workflowsChoices : []
                    delegate: MdrCheckBox {
                        required property var modelData
                        theme: wfWin.theme
                        text: modelData.displayText
                        checked: Boolean(modelData.checked)
                        enabled: wfWin.vm ? !wfWin.vm.workflowsBusy : true
                        tooltipText: modelData.filename || ""
                        onToggled: if (wfWin.vm) wfWin.vm.toggleWorkflowChoice(modelData.filename, checked)
                        Layout.fillWidth: true
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    height: 1
                    color: wfWin.theme ? wfWin.theme.divider : "#26262A"
                }

                MdrCheckBox {
                    theme: wfWin.theme
                    text: "Replace existing workflows (ask before replacing)"
                    checked: wfWin.vm ? wfWin.vm.workflowsReplace : false
                    enabled: wfWin.vm ? !wfWin.vm.workflowsBusy : true
                    onToggled: if (wfWin.vm) wfWin.vm.setWorkflowsReplace(checked)
                }
            }
        }

        MdrCard {
            theme: wfWin.theme
            variant: "tile"
            Layout.fillWidth: true
            implicitHeight: noticeCol.implicitHeight + 20

            ColumnLayout {
                id: noticeCol
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 10
                spacing: 4

                Label {
                    text: "One-time setup in ComfyUI required"
                    color: wfWin.theme ? wfWin.theme.textPrimary : "#F5F5F7"
                    font.family: wfWin.theme ? wfWin.theme.headingFamily : ""
                    font.pixelSize: 12
                    font.weight: Font.DemiBold
                }

                Label {
                    text: "Open the regular ComfyUI WebUI at least once and load each installed workflow. Use ComfyUI Manager to install its missing custom nodes, then restart ComfyUI when prompted. Required models and input images must also be available. Afterwards, return to ComfyUI Control."
                    color: wfWin.theme ? wfWin.theme.textMuted : "#8E8E93"
                    font.family: wfWin.theme ? wfWin.theme.uiFamily : ""
                    font.pixelSize: 11
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }
            }
        }

        Label {
            text: wfWin.vm ? wfWin.vm.workflowsStatus : ""
            color: wfWin.theme ? wfWin.theme.textSecondary : "#E5E5EA"
            font.family: wfWin.theme ? wfWin.theme.uiFamily : ""
            font.pixelSize: 12
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }

        MdrCard {
            visible: wfWin.vm ? wfWin.vm.workflowsResultsVisible : false
            theme: wfWin.theme
            variant: "tile"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true

            Flickable {
                id: wfResultsFlick
                anchors.fill: parent
                anchors.margins: 4
                contentWidth: width - 12
                contentHeight: Math.max(height, wfResultsArea.implicitHeight)
                clip: true
                ScrollBar.vertical: MdrScrollBar { trackColor: wfWin.theme ? wfWin.theme.consoleBg : "#151517" }
                TextArea {
                    id: wfResultsArea
                    width: Math.max(40, wfResultsFlick.width - 12)
                    readOnly: true
                    selectByMouse: true
                    wrapMode: TextEdit.Wrap
                    padding: 8
                    text: wfWin.vm ? wfWin.vm.workflowsResultsText : ""
                    color: wfWin.theme ? wfWin.theme.textSecondary : "#E5E5EA"
                    font.family: wfWin.theme ? wfWin.theme.monoFamily : ""
                    font.pixelSize: 11
                    background: null
                }
            }
        }

        MdrButton {
            visible: wfWin.vm ? wfWin.vm.workflowsOpenWebUiVisible : false
            theme: wfWin.theme
            variant: "accent-outline"
            text: (wfWin.vm && wfWin.vm.workflowsWebUiBusy) ? "Checking / waiting for ComfyUI…" : "Start / open ComfyUI WebUI"
            enabled: wfWin.vm ? !wfWin.vm.workflowsBusy : false
            onClicked: if (wfWin.vm) wfWin.vm.openWorkflowsWebUi()
            Layout.fillWidth: true
        }

        Item {
            visible: !(wfWin.vm && wfWin.vm.workflowsResultsVisible)
            Layout.fillHeight: true
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Item { Layout.fillWidth: true }
            MdrButton {
                theme: wfWin.theme
                text: (wfWin.vm && wfWin.vm.workflowsDoneOnce) ? "Close" : "Cancel"
                enabled: wfWin.vm ? wfWin.vm.workflowsCanCancel : true
                onClicked: if (wfWin.vm) wfWin.vm.closeWorkflows()
            }
            MdrButton {
                theme: wfWin.theme
                text: "Refresh"
                enabled: wfWin.vm ? !wfWin.vm.workflowsBusy : false
                onClicked: if (wfWin.vm) wfWin.vm.refreshWorkflows()
            }
            MdrButton {
                theme: wfWin.theme
                variant: "primary"
                text: "Install selected"
                enabled: wfWin.vm ? wfWin.vm.workflowsCanInstall : false
                onClicked: if (wfWin.vm) wfWin.vm.installWorkflows()
            }
        }
    }
}
