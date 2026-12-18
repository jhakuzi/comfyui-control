import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"

MdrCard {
    id: heroCard
    objectName: "heroCard"

    required property var vm
    property bool compactLayout: width < 640
    property bool toolsExpanded: false

    variant: "card"
    implicitHeight: heroLayout.implicitHeight + 26

    ColumnLayout {
        id: heroLayout
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.leftMargin: 16
        anchors.rightMargin: 16
        anchors.topMargin: 14
        spacing: 10

        GridLayout {
            Layout.fillWidth: true
            columns: heroCard.compactLayout ? 1 : 2
            columnSpacing: 12
            rowSpacing: 8

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 4

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10

                    MdrStatusPill {
                        id: statusPill
                        objectName: "heroStatusPill"
                        theme: heroCard.theme
                        text: heroCard.vm ? heroCard.vm.statusPillText : "●  Stopped"
                        tone: heroCard.vm ? heroCard.vm.statusPillTone : "muted"
                        activityMode: heroCard.vm ? heroCard.vm.statusActivityMode : "solid"
                    }

                    Label {
                        objectName: "heroComfyTitle"
                        text: heroCard.vm ? heroCard.vm.comfyTitle : "ComfyUI"
                        color: heroCard.theme ? heroCard.theme.textPrimary : "#F5F5F7"
                        font.family: heroCard.theme ? heroCard.theme.headingFamily : ""
                        font.pixelSize: 18
                        font.weight: Font.DemiBold
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                }

                Label {
                    objectName: "heroStatusDetail"
                    text: heroCard.vm ? heroCard.vm.statusDetail : ""
                    color: heroCard.theme ? heroCard.theme.textSecondary : "#E5E5EA"
                    font.family: heroCard.theme ? heroCard.theme.uiFamily : ""
                    font.pixelSize: 12
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }

                TextEdit {
                    objectName: "heroPathLabel"
                    text: heroCard.vm ? heroCard.vm.comfyPath : "No installation selected"
                    color: heroCard.theme ? heroCard.theme.textMuted : "#8E8E93"
                    font.family: heroCard.theme ? heroCard.theme.monoFamily : ""
                    font.pixelSize: 11
                    readOnly: true
                    selectByMouse: true
                    wrapMode: TextEdit.Wrap
                    selectionColor: heroCard.theme ? heroCard.theme.accentBlue : "#0A84FF"
                    selectedTextColor: "#F5F5F7"
                    Layout.fillWidth: true
                }
            }

            MdrButton {
                id: openComfyBtn
                objectName: "openComfyBtn"
                theme: heroCard.theme
                text: heroCard.vm ? heroCard.vm.openComfyText : "Open ComfyUI"
                variant: heroCard.vm ? heroCard.vm.openComfyVariant : "accent-outline"
                activityMode: (heroCard.vm && heroCard.vm.openComfyBusy) ? "pulse" : "solid"
                enabled: heroCard.vm ? !heroCard.vm.openComfyBusy : true
                implicitHeight: 36
                Layout.alignment: heroCard.compactLayout ? Qt.AlignLeft : (Qt.AlignRight | Qt.AlignVCenter)
                onClicked: if (heroCard.vm) heroCard.vm.openComfyClicked()
            }
        }

        Rectangle {
            Layout.fillWidth: true
            height: 1
            color: heroCard.theme ? heroCard.theme.divider : "#26262A"
        }

        // Primary & Utility Actions
        GridLayout {
            Layout.fillWidth: true
            columns: heroCard.compactLayout ? 1 : 2
            columnSpacing: 10
            rowSpacing: 8

            RowLayout {
                id: primaryActionsRow
                spacing: 8
                Layout.fillWidth: false

                MdrButton {
                    objectName: "startStopBtn"
                    theme: heroCard.theme
                    text: heroCard.vm ? heroCard.vm.startStopText : "Start"
                    variant: heroCard.vm ? heroCard.vm.startStopVariant : "primary"
                    enabled: heroCard.vm ? heroCard.vm.canStartStop : false
                    implicitHeight: 34
                    onClicked: if (heroCard.vm) heroCard.vm.startStopClicked()
                }

                MdrButton {
                    objectName: "restartBtn"
                    theme: heroCard.theme
                    text: "Restart"
                    variant: "default"
                    enabled: heroCard.vm ? heroCard.vm.canRestart : false
                    implicitHeight: 34
                    onClicked: if (heroCard.vm) heroCard.vm.restartClicked()
                }
            }

            Flow {
                id: utilityActionsFlow
                Layout.fillWidth: true
                Layout.preferredWidth: heroCard.compactLayout
                    ? heroLayout.width
                    : Math.max(200, heroLayout.width - primaryActionsRow.implicitWidth - 10)
                Layout.alignment: heroCard.compactLayout ? Qt.AlignLeft : (Qt.AlignRight | Qt.AlignVCenter)
                spacing: 8
                layoutDirection: heroCard.compactLayout ? Qt.LeftToRight : Qt.RightToLeft

                MdrButton {
                    objectName: "toolsToggleBtn"
                    theme: heroCard.theme
                    text: heroCard.toolsExpanded ? "Tools & Folders ▾" : "Tools & Folders ▸"
                    variant: "ghost"
                    checkable: true
                    checked: heroCard.toolsExpanded
                    implicitHeight: 32
                    onClicked: heroCard.toolsExpanded = !heroCard.toolsExpanded
                }

                MdrButton {
                    objectName: "crashLogBtn"
                    theme: heroCard.theme
                    visible: heroCard.vm ? heroCard.vm.hasCrashEntries : false
                    text: "View crash log"
                    variant: "danger"
                    implicitHeight: 32
                    onClicked: if (heroCard.vm) heroCard.vm.viewCrashLogClicked()
                }

                MdrButton {
                    objectName: "settingsBtn"
                    theme: heroCard.theme
                    text: "Settings"
                    variant: "default"
                    implicitHeight: 32
                    onClicked: if (heroCard.vm) heroCard.vm.settingsClicked()
                }

                MdrButton {
                    id: mobileBtn
                    objectName: "mobileBtn"
                    theme: heroCard.theme
                    text: "Mobile WebUI"
                    variant: "default"
                    implicitHeight: 32
                    readonly property string statusText: heroCard.vm ? heroCard.vm.mobileStatusText : "Disabled"
                    readonly property string statusTone: heroCard.vm ? heroCard.vm.mobileStatusTone : "muted"
                    Accessible.name: "Mobile WebUI"
                    Accessible.description: "Status: " + statusText
                    ToolTip.visible: hovered
                    ToolTip.delay: 450
                    ToolTip.text: "Mobile WebUI: " + statusText
                    onClicked: if (heroCard.vm) heroCard.vm.mobileSettingsClicked()

                    Rectangle {
                        objectName: "mobileStatusDot"
                        anchors.top: parent.top
                        anchors.right: parent.right
                        anchors.topMargin: 4
                        anchors.rightMargin: 5
                        width: 6
                        height: 6
                        radius: 3
                        z: 3
                        color: {
                            if (mobileBtn.statusTone === "ready")
                                return heroCard.theme ? heroCard.theme.statusReady : "#30D158"
                            if (mobileBtn.statusTone === "warning")
                                return heroCard.theme ? heroCard.theme.statusWarning : "#FF9F0A"
                            if (mobileBtn.statusTone === "error")
                                return heroCard.theme ? heroCard.theme.statusError : "#FF453A"
                            return "#636366"
                        }
                    }
                }
            }
        }

        // Collapsible Tools & Folders Drawer (eases height cleanly without spacing jumps or backdrop pull)
        MdrCollapsible {
            id: toolsDrawer
            objectName: "toolsCollapsible"
            theme: heroCard.theme
            expanded: heroCard.toolsExpanded
            topPadding: 10
            Layout.topMargin: -10
            Layout.fillWidth: true

            ColumnLayout {
                width: parent.width
                spacing: 8

                Rectangle {
                    Layout.fillWidth: true
                    height: 1
                    color: heroCard.theme ? heroCard.theme.divider : "#26262A"
                }

                GridLayout {
                    Layout.fillWidth: true
                    columns: heroCard.compactLayout ? 2 : 4
                    columnSpacing: 8
                    rowSpacing: 8

                    MdrButton {
                        theme: heroCard.theme
                        text: "Open Output Folder"
                        Layout.fillWidth: true
                        implicitHeight: 32
                        enabled: heroCard.vm ? heroCard.vm.canOpenFolders : false
                        onClicked: if (heroCard.vm) heroCard.vm.openOutputFolder()
                    }
                    MdrButton {
                        theme: heroCard.theme
                        text: "Open Models Folder"
                        Layout.fillWidth: true
                        implicitHeight: 32
                        enabled: heroCard.vm ? heroCard.vm.canOpenFolders : false
                        onClicked: if (heroCard.vm) heroCard.vm.openModelsFolder()
                    }
                    MdrButton {
                        theme: heroCard.theme
                        text: "Install Bundled Workflows"
                        Layout.fillWidth: true
                        implicitHeight: 32
                        enabled: heroCard.vm ? heroCard.vm.canInstallWorkflows : false
                        onClicked: if (heroCard.vm) heroCard.vm.installWorkflowsClicked()
                    }
                    MdrButton {
                        objectName: "updateComfyBtn"
                        theme: heroCard.theme
                        text: "Update ComfyUI"
                        Layout.fillWidth: true
                        implicitHeight: 32
                        activityMode: (heroCard.vm && heroCard.vm.updating) ? "scan" : "solid"
                        enabled: heroCard.vm ? heroCard.vm.canUpdate : false
                        onClicked: if (heroCard.vm) heroCard.vm.updateClicked()
                    }
                    MdrButton {
                        theme: heroCard.theme
                        text: "Install / Setup ComfyUI"
                        Layout.fillWidth: true
                        implicitHeight: 32
                        enabled: heroCard.vm ? heroCard.vm.canSetupOrChangeFolder : false
                        onClicked: if (heroCard.vm) heroCard.vm.installSetupClicked()
                    }
                    MdrButton {
                        theme: heroCard.theme
                        text: "Create / Update Launch Script"
                        Layout.fillWidth: true
                        implicitHeight: 32
                        enabled: heroCard.vm ? heroCard.vm.canCreateScript : false
                        onClicked: if (heroCard.vm) heroCard.vm.createScriptClicked()
                    }
                    MdrButton {
                        theme: heroCard.theme
                        text: "Change ComfyUI Folder"
                        Layout.fillWidth: true
                        implicitHeight: 32
                        enabled: heroCard.vm ? heroCard.vm.canSetupOrChangeFolder : false
                        onClicked: if (heroCard.vm) heroCard.vm.changeFolderClicked()
                    }
                }
            }
        }
    }
}
