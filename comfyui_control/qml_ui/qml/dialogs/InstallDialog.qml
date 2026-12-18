import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"

MdrWindowShell {
    id: installWin
    objectName: "mdrInstallWindow"

    required property var vm

    windowTitleText: "Install ComfyUI with Comfy CLI"
    subtitleText: "Setup"
    showMinimize: false
    showMaximize: false
    width: 700
    height: 700
    minimumWidth: 560
    minimumHeight: 460
    modality: Qt.WindowModal
    visible: vm ? vm.installOpen : false

    onClosing: function(closeEvent) {
        if (vm && vm.installOpen) {
            vm.closeInstall()
        }
    }

    Shortcut {
        sequence: "Escape"
        onActivated: if (vm && vm.installOpen) vm.closeInstall()
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        Flickable {
            id: installScroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: width
            contentHeight: installCol.implicitHeight + 28
            boundsBehavior: Flickable.StopAtBounds
            clip: true

            ScrollBar.vertical: MdrScrollBar {
                id: installVBar
                trackColor: installWin.theme ? installWin.theme.windowBg : "#121212"
            }

            ColumnLayout {
                id: installCol
                x: 16
                y: 14
                width: Math.max(220, installScroll.width - 32 - (installVBar.visible ? 12 : 0))
                spacing: 12

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    Label {
                        text: "Install ComfyUI with Comfy CLI"
                        color: installWin.theme ? installWin.theme.textPrimary : "#F5F5F7"
                        font.family: installWin.theme ? installWin.theme.headingFamily : ""
                        font.pixelSize: 16
                        font.weight: Font.DemiBold
                    }
                    Label {
                        text: "1. Use your installed Python 3 and Git; install missing prerequisites if needed.\n2. Choose the new ComfyUI location below.\n3. Open the setup terminal and answer Comfy CLI's prompts."
                        color: installWin.theme ? installWin.theme.textMuted : "#8E8E93"
                        font.family: installWin.theme ? installWin.theme.uiFamily : ""
                        font.pixelSize: 12
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                    }
                }

                // --- Prerequisites Card ---
                MdrCard {
                    theme: installWin.theme
                    variant: "card"
                    Layout.fillWidth: true
                    implicitHeight: prereqCol.implicitHeight + 24

                    ColumnLayout {
                        id: prereqCol
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.margins: 14
                        spacing: 8

                        Label {
                            text: "Prerequisites"
                            color: installWin.theme ? installWin.theme.textPrimary : "#F5F5F7"
                            font.family: installWin.theme ? installWin.theme.headingFamily : ""
                            font.pixelSize: 14
                            font.weight: Font.DemiBold
                        }
                        Rectangle {
                            Layout.fillWidth: true
                            height: 1
                            color: installWin.theme ? installWin.theme.divider : "#26262A"
                        }

                        MdrComboBox {
                            theme: installWin.theme
                            model: installWin.vm ? installWin.vm.installDistros : []
                            currentIndex: installWin.vm ? installWin.vm.installDistroIndex : 0
                            onActivated: function(idx) { if (installWin.vm) installWin.vm.setInstallDistroIndex(idx) }
                            Layout.fillWidth: true
                        }

                        MdrCard {
                            theme: installWin.theme
                            variant: "tile"
                            Layout.fillWidth: true
                            implicitHeight: 96
                            clip: true

                            Flickable {
                                anchors.fill: parent
                                anchors.margins: 4
                                contentWidth: width - 12
                                contentHeight: pkgCmdArea.implicitHeight
                                clip: true
                                ScrollBar.vertical: MdrScrollBar { trackColor: installWin.theme ? installWin.theme.consoleBg : "#151517" }
                                TextArea {
                                    id: pkgCmdArea
                                    width: parent.width - 10
                                    readOnly: true
                                    selectByMouse: true
                                    wrapMode: TextEdit.Wrap
                                    padding: 6
                                    text: installWin.vm ? installWin.vm.installPackageCommands : ""
                                    color: installWin.theme ? installWin.theme.textSecondary : "#E5E5EA"
                                    font.family: installWin.theme ? installWin.theme.monoFamily : ""
                                    font.pixelSize: 11
                                    background: null
                                }
                            }
                        }

                        Label {
                            text: "Your existing Python 3 is used, including Python 3.14. Run package-manager commands only for missing prerequisites."
                            color: installWin.theme ? installWin.theme.textMuted : "#8E8E93"
                            font.family: installWin.theme ? installWin.theme.uiFamily : ""
                            font.pixelSize: 11
                            wrapMode: Text.WordWrap
                            Layout.fillWidth: true
                        }
                    }
                }

                // --- Installation Plan Card ---
                MdrCard {
                    theme: installWin.theme
                    variant: "card"
                    Layout.fillWidth: true
                    implicitHeight: planCol.implicitHeight + 24

                    ColumnLayout {
                        id: planCol
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.margins: 14
                        spacing: 10

                        Label {
                            text: "Installation Plan"
                            color: installWin.theme ? installWin.theme.textPrimary : "#F5F5F7"
                            font.family: installWin.theme ? installWin.theme.headingFamily : ""
                            font.pixelSize: 14
                            font.weight: Font.DemiBold
                        }
                        Rectangle {
                            Layout.fillWidth: true
                            height: 1
                            color: installWin.theme ? installWin.theme.divider : "#26262A"
                        }

                        GridLayout {
                            Layout.fillWidth: true
                            columns: 2
                            columnSpacing: 12
                            rowSpacing: 8

                            Label {
                                text: "Python executable"
                                color: installWin.theme ? installWin.theme.textSecondary : "#E5E5EA"
                                font.family: installWin.theme ? installWin.theme.uiFamily : ""
                                font.pixelSize: 12
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8
                                enabled: installWin.vm ? !installWin.vm.installRunning : true
                                MdrTextField {
                                    theme: installWin.theme
                                    text: installWin.vm ? installWin.vm.installPython : ""
                                    onTextEdited: if (installWin.vm) installWin.vm.setInstallPython(text)
                                    Layout.fillWidth: true
                                }
                                MdrButton {
                                    theme: installWin.theme
                                    compact: true
                                    text: "Browse"
                                    onClicked: if (installWin.vm) installWin.vm.browseInstallPython()
                                }
                            }

                            Label {
                                text: "New installation folder"
                                color: installWin.theme ? installWin.theme.textSecondary : "#E5E5EA"
                                font.family: installWin.theme ? installWin.theme.uiFamily : ""
                                font.pixelSize: 12
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8
                                enabled: installWin.vm ? !installWin.vm.installRunning : true
                                MdrTextField {
                                    theme: installWin.theme
                                    placeholderText: "New ComfyUI installation folder"
                                    text: installWin.vm ? installWin.vm.installLocation : ""
                                    onTextEdited: if (installWin.vm) installWin.vm.setInstallLocation(text)
                                    Layout.fillWidth: true
                                }
                                MdrButton {
                                    theme: installWin.theme
                                    compact: true
                                    text: "Browse"
                                    onClicked: if (installWin.vm) installWin.vm.browseInstallParent()
                                }
                            }

                            Label {
                                text: "Hardware"
                                color: installWin.theme ? installWin.theme.textSecondary : "#E5E5EA"
                                font.family: installWin.theme ? installWin.theme.uiFamily : ""
                                font.pixelSize: 12
                            }
                            MdrComboBox {
                                theme: installWin.theme
                                enabled: installWin.vm ? !installWin.vm.installRunning : true
                                model: ["Choose in the terminal", "NVIDIA", "AMD / ROCm", "CPU"]
                                currentIndex: installWin.vm ? installWin.vm.installGpuIndex : 0
                                onActivated: function(idx) { if (installWin.vm) installWin.vm.setInstallGpuIndex(idx) }
                                Layout.fillWidth: true
                            }
                        }

                        Label {
                            text: installWin.vm ? installWin.vm.installDetails : ""
                            color: installWin.theme ? installWin.theme.textMuted : "#8E8E93"
                            font.family: installWin.theme ? installWin.theme.uiFamily : ""
                            font.pixelSize: 11
                            wrapMode: Text.WordWrap
                            Layout.fillWidth: true
                        }

                        MdrCard {
                            theme: installWin.theme
                            variant: "tile"
                            Layout.fillWidth: true
                            implicitHeight: 110
                            clip: true

                            Flickable {
                                anchors.fill: parent
                                anchors.margins: 4
                                contentWidth: width - 12
                                contentHeight: installCmdArea.implicitHeight
                                clip: true
                                ScrollBar.vertical: MdrScrollBar { trackColor: installWin.theme ? installWin.theme.consoleBg : "#151517" }
                                TextArea {
                                    id: installCmdArea
                                    width: parent.width - 10
                                    readOnly: true
                                    selectByMouse: true
                                    wrapMode: TextEdit.Wrap
                                    padding: 6
                                    text: installWin.vm ? installWin.vm.installCommands : ""
                                    color: installWin.theme ? installWin.theme.textSecondary : "#E5E5EA"
                                    font.family: installWin.theme ? installWin.theme.monoFamily : ""
                                    font.pixelSize: 11
                                    background: null
                                }
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8
                            MdrButton {
                                theme: installWin.theme
                                variant: "primary"
                                text: "Install ComfyUI"
                                enabled: installWin.vm ? !installWin.vm.installRunning : false
                                onClicked: if (installWin.vm) installWin.vm.startInstallTerminal()
                            }
                            MdrButton {
                                theme: installWin.theme
                                text: "Copy setup commands"
                                onClicked: if (installWin.vm) installWin.vm.copyInstallCommands()
                            }
                            Item { Layout.fillWidth: true }
                        }

                        Label {
                            text: installWin.vm ? installWin.vm.installStatus : ""
                            color: installWin.theme ? installWin.theme.textSecondary : "#E5E5EA"
                            font.family: installWin.theme ? installWin.theme.uiFamily : ""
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
            color: installWin.theme ? installWin.theme.divider : "#26262A"
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 56
            color: "transparent"

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 16
                anchors.rightMargin: 16
                spacing: 8
                Item { Layout.fillWidth: true }
                MdrButton {
                    theme: installWin.theme
                    text: "Cancel"
                    onClicked: if (installWin.vm) installWin.vm.closeInstall()
                }
                MdrButton {
                    theme: installWin.theme
                    variant: "primary"
                    text: "Use this installation"
                    enabled: installWin.vm ? installWin.vm.installReady : false
                    onClicked: if (installWin.vm) installWin.vm.acceptInstallResult()
                }
            }
        }
    }
}
