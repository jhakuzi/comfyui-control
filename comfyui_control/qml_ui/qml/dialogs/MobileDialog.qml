import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"

MdrWindowShell {
    id: mobileWin
    objectName: "mdrMobileWindow"

    required property var vm

    windowTitleText: "Mobile WebUI"
    subtitleText: "MDR Render"
    showMinimize: false
    showMaximize: false
    width: 860
    height: 680
    minimumWidth: 620
    minimumHeight: 460
    modality: Qt.WindowModal
    visible: vm ? vm.mobileOpen : false

    onClosing: function(closeEvent) {
        if (vm && vm.mobileOpen) {
            vm.closeMobile()
        }
    }

    Shortcut {
        sequence: "Escape"
        onActivated: if (vm && vm.mobileOpen) vm.closeMobile()
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        Flickable {
            id: mobileScroll
            Layout.fillWidth: true
            Layout.fillHeight: true
            contentWidth: width
            contentHeight: mobileColumn.implicitHeight + 28
            boundsBehavior: Flickable.StopAtBounds
            clip: true

            ScrollBar.vertical: MdrScrollBar {
                id: mobileVBar
                trackColor: mobileWin.theme ? mobileWin.theme.windowBg : "#121212"
            }

            ColumnLayout {
                id: mobileColumn
                x: 16
                y: 14
                width: Math.max(220, mobileScroll.width - 32 - (mobileVBar.visible ? 12 : 0))
                spacing: 12

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12

                    // --- Card 1: Connection & Access ---
                    MdrCard {
                        theme: mobileWin.theme
                        variant: "card"
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.preferredWidth: 3
                        implicitHeight: connCol.implicitHeight + 24

                        ColumnLayout {
                            id: connCol
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.top: parent.top
                            anchors.margins: 14
                            spacing: 10

                            Label {
                                text: "Connection & Access"
                                color: mobileWin.theme ? mobileWin.theme.textPrimary : "#F5F5F7"
                                font.family: mobileWin.theme ? mobileWin.theme.headingFamily : ""
                                font.pixelSize: 15
                                font.weight: Font.DemiBold
                            }
                            Rectangle {
                                Layout.fillWidth: true
                                height: 1
                                color: mobileWin.theme ? mobileWin.theme.divider : "#26262A"
                            }

                            MdrCheckBox {
                                objectName: "mobileEnabledCheck"
                                theme: mobileWin.theme
                                text: "Enable the integrated Mobile WebUI"
                                checked: mobileWin.vm ? mobileWin.vm.mobileEnabled : false
                                onToggled: if (mobileWin.vm) mobileWin.vm.setMobileEnabled(checked)
                            }

                            GridLayout {
                                Layout.fillWidth: true
                                columns: 2
                                columnSpacing: 12
                                rowSpacing: 8

                                Label {
                                    text: "Listen on IP"
                                    color: mobileWin.theme ? mobileWin.theme.textSecondary : "#E5E5EA"
                                    font.family: mobileWin.theme ? mobileWin.theme.uiFamily : ""
                                    font.pixelSize: 12
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 8
                                    MdrTextField {
                                        theme: mobileWin.theme
                                        placeholderText: "127.0.0.1, 0.0.0.0, or IP"
                                        text: mobileWin.vm ? mobileWin.vm.mobileBind : "127.0.0.1"
                                        onTextEdited: if (mobileWin.vm) mobileWin.vm.setMobileBind(text)
                                        Layout.fillWidth: true
                                    }
                                    MdrButton {
                                        theme: mobileWin.theme
                                        compact: true
                                        text: "Use LAN / VPN"
                                        onClicked: if (mobileWin.vm) mobileWin.vm.detectMobileLan()
                                    }
                                }

                                Item { width: 1; height: 1 }
                                Label {
                                    text: mobileWin.vm ? ("Detected address: " + mobileWin.vm.mobileDetectedLan) : ""
                                    color: mobileWin.theme ? mobileWin.theme.textMuted : "#8E8E93"
                                    font.family: mobileWin.theme ? mobileWin.theme.monoFamily : ""
                                    font.pixelSize: 11
                                    Layout.fillWidth: true
                                }

                                Label {
                                    text: "Listen on port"
                                    color: mobileWin.theme ? mobileWin.theme.textSecondary : "#E5E5EA"
                                    font.family: mobileWin.theme ? mobileWin.theme.uiFamily : ""
                                    font.pixelSize: 12
                                }
                                MdrSpinBox {
                                    theme: mobileWin.theme
                                    from: 1024
                                    to: 65535
                                    value: mobileWin.vm ? mobileWin.vm.mobilePort : 8189
                                    onValueModified: if (mobileWin.vm) mobileWin.vm.setMobilePort(value)
                                }

                                Label {
                                    text: "ComfyUI API URL"
                                    color: mobileWin.theme ? mobileWin.theme.textSecondary : "#E5E5EA"
                                    font.family: mobileWin.theme ? mobileWin.theme.uiFamily : ""
                                    font.pixelSize: 12
                                }
                                MdrTextField {
                                    theme: mobileWin.theme
                                    text: mobileWin.vm ? mobileWin.vm.mobileComfyUrl : "http://127.0.0.1:8188"
                                    onTextEdited: if (mobileWin.vm) mobileWin.vm.setMobileComfyUrl(text)
                                    Layout.fillWidth: true
                                }
                            }

                            MdrCheckBox {
                                theme: mobileWin.theme
                                text: "Use a password (optional)"
                                checked: mobileWin.vm ? mobileWin.vm.mobileRequireAuth : false
                                onToggled: if (mobileWin.vm) mobileWin.vm.setMobileRequireAuth(checked)
                            }

                            GridLayout {
                                Layout.fillWidth: true
                                columns: 2
                                columnSpacing: 12
                                rowSpacing: 8

                                Label {
                                    text: "Mobile password"
                                    color: mobileWin.theme ? mobileWin.theme.textSecondary : "#E5E5EA"
                                    font.family: mobileWin.theme ? mobileWin.theme.uiFamily : ""
                                    font.pixelSize: 12
                                }
                                MdrTextField {
                                    theme: mobileWin.theme
                                    echoMode: TextInput.Password
                                    enabled: mobileWin.vm ? mobileWin.vm.mobileRequireAuth : false
                                    placeholderText: "New password (10+ chars); blank keeps existing"
                                    text: mobileWin.vm ? mobileWin.vm.mobilePassword : ""
                                    onTextEdited: if (mobileWin.vm) mobileWin.vm.setMobilePassword(text)
                                    Layout.fillWidth: true
                                }
                            }

                            MdrCheckBox {
                                theme: mobileWin.theme
                                text: "Share image prompts and settings between browsers"
                                checked: mobileWin.vm ? mobileWin.vm.mobileShareImages : false
                                tooltipText: "Allow every browser connected to this Mobile WebUI to view and reuse image settings."
                                onToggled: if (mobileWin.vm) mobileWin.vm.setMobileShareImages(checked)
                            }
                        }
                    }

                    // --- Card 2: Connect from Phone ---
                    MdrCard {
                        theme: mobileWin.theme
                        variant: "card"
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.preferredWidth: 2
                        implicitHeight: phoneCol.implicitHeight + 24

                        ColumnLayout {
                            id: phoneCol
                            anchors.left: parent.left
                            anchors.right: parent.right
                            anchors.top: parent.top
                            anchors.margins: 14
                            spacing: 10

                            Label {
                                text: "Connect from Phone"
                                color: mobileWin.theme ? mobileWin.theme.textPrimary : "#F5F5F7"
                                font.family: mobileWin.theme ? mobileWin.theme.headingFamily : ""
                                font.pixelSize: 15
                                font.weight: Font.DemiBold
                            }
                            Rectangle {
                                Layout.fillWidth: true
                                height: 1
                                color: mobileWin.theme ? mobileWin.theme.divider : "#26262A"
                            }

                            Label {
                                text: mobileWin.vm ? mobileWin.vm.mobileRuntimeStatusLine : "Server: Disabled"
                                color: mobileWin.theme ? mobileWin.theme.textSecondary : "#E5E5EA"
                                font.family: mobileWin.theme ? mobileWin.theme.uiFamily : ""
                                font.pixelSize: 12
                                wrapMode: Text.WordWrap
                                Layout.fillWidth: true
                            }

                            Label {
                                text: mobileWin.vm ? mobileWin.vm.mobilePreviewUrl : ""
                                color: mobileWin.theme ? mobileWin.theme.textPrimary : "#F5F5F7"
                                font.family: mobileWin.theme ? mobileWin.theme.monoFamily : ""
                                font.pixelSize: 11
                                wrapMode: Text.WrapAnywhere
                                Layout.fillWidth: true
                            }

                            MdrCard {
                                theme: mobileWin.theme
                                variant: "tile"
                                Layout.fillWidth: true
                                Layout.preferredHeight: 210

                                Rectangle {
                                    anchors.centerIn: parent
                                    width: 184
                                    height: 184
                                    radius: 8
                                    color: "#FFFFFF"
                                    visible: mobileWin.vm ? mobileWin.vm.mobileQrSource.length > 0 : false

                                    Image {
                                        objectName: "mobileQrImage"
                                        anchors.fill: parent
                                        anchors.margins: 6
                                        fillMode: Image.PreserveAspectFit
                                        smooth: false
                                        source: mobileWin.vm ? mobileWin.vm.mobileQrSource : ""
                                    }
                                }
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 8
                                MdrButton {
                                    theme: mobileWin.theme
                                    variant: "accent-outline"
                                    text: "Open in browser"
                                    enabled: mobileWin.vm ? mobileWin.vm.mobileCanOpenBrowser : false
                                    onClicked: if (mobileWin.vm) mobileWin.vm.openMobileInBrowser()
                                    Layout.fillWidth: true
                                }
                                MdrButton {
                                    theme: mobileWin.theme
                                    text: "Copy URL"
                                    enabled: mobileWin.vm ? mobileWin.vm.mobileCanCopyUrl : false
                                    onClicked: if (mobileWin.vm) mobileWin.vm.copyMobileUrl()
                                    Layout.fillWidth: true
                                }
                            }
                        }
                    }
                }

                // --- Card 3: Workflows ---
                MdrCard {
                    theme: mobileWin.theme
                    variant: "card"
                    Layout.fillWidth: true
                    implicitHeight: wfCol.implicitHeight + 24

                    ColumnLayout {
                        id: wfCol
                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.margins: 14
                        spacing: 10

                        Label {
                            text: "Workflows"
                            color: mobileWin.theme ? mobileWin.theme.textPrimary : "#F5F5F7"
                            font.family: mobileWin.theme ? mobileWin.theme.headingFamily : ""
                            font.pixelSize: 15
                            font.weight: Font.DemiBold
                        }
                        Rectangle {
                            Layout.fillWidth: true
                            height: 1
                            color: mobileWin.theme ? mobileWin.theme.divider : "#26262A"
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 12
                            Label {
                                text: "Default workflow"
                                color: mobileWin.theme ? mobileWin.theme.textSecondary : "#E5E5EA"
                                font.family: mobileWin.theme ? mobileWin.theme.uiFamily : ""
                                font.pixelSize: 12
                            }
                            MdrComboBox {
                                theme: mobileWin.theme
                                model: mobileWin.vm ? mobileWin.vm.mobilePresetLabels : ["Choose a default…"]
                                currentIndex: mobileWin.vm ? mobileWin.vm.mobilePresetIndex : 0
                                enabled: mobileWin.vm ? !mobileWin.vm.mobileWorkflowBusy : true
                                onActivated: function(idx) { if (mobileWin.vm) mobileWin.vm.selectMobilePreset(idx) }
                                Layout.fillWidth: true
                            }
                        }

                        GridLayout {
                            Layout.fillWidth: true
                            columns: 2
                            columnSpacing: 8
                            rowSpacing: 8

                            MdrButton {
                                theme: mobileWin.theme
                                text: "Choose workflow file from this computer"
                                enabled: mobileWin.vm ? !mobileWin.vm.mobileWorkflowBusy : true
                                onClicked: if (mobileWin.vm) mobileWin.vm.importMobileWorkflowFile()
                                Layout.fillWidth: true
                            }
                            MdrButton {
                                theme: mobileWin.theme
                                text: "Use latest queued workflow from ComfyUI"
                                enabled: mobileWin.vm ? !mobileWin.vm.mobileWorkflowBusy : true
                                onClicked: if (mobileWin.vm) mobileWin.vm.fetchMobileQueuedWorkflow()
                                Layout.fillWidth: true
                            }
                            MdrButton {
                                theme: mobileWin.theme
                                text: "Browse workflows saved in ComfyUI"
                                enabled: mobileWin.vm ? !mobileWin.vm.mobileWorkflowBusy : true
                                onClicked: if (mobileWin.vm) mobileWin.vm.browseMobileSavedWorkflows()
                                Layout.columnSpan: 2
                                Layout.fillWidth: true
                            }
                        }

                        Label {
                            visible: text.length > 0
                            text: mobileWin.vm ? mobileWin.vm.mobileWorkflowStatus : ""
                            color: mobileWin.theme ? mobileWin.theme.textMuted : "#8E8E93"
                            font.family: mobileWin.theme ? mobileWin.theme.uiFamily : ""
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
            color: mobileWin.theme ? mobileWin.theme.divider : "#26262A"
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

                Label {
                    text: mobileWin.vm ? mobileWin.vm.mobileError : ""
                    visible: text.length > 0
                    color: mobileWin.theme ? mobileWin.theme.statusError : "#FF453A"
                    font.family: mobileWin.theme ? mobileWin.theme.uiFamily : ""
                    font.pixelSize: 11
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }
                Item {
                    visible: !(mobileWin.vm && mobileWin.vm.mobileError.length > 0)
                    Layout.fillWidth: true
                }

                MdrButton {
                    theme: mobileWin.theme
                    text: "Close"
                    onClicked: if (mobileWin.vm) mobileWin.vm.closeMobile()
                }
                MdrButton {
                    objectName: "mobileApplyBtn"
                    theme: mobileWin.theme
                    text: "Apply"
                    variant: "primary"
                    enabled: mobileWin.vm ? !mobileWin.vm.mobileWorkflowBusy : true
                    onClicked: if (mobileWin.vm) mobileWin.vm.applyMobileSettings()
                }
            }
        }
    }

    // Inline modal saved-workflow selector (replaces Qt Widgets QInputDialog)
    Rectangle {
        visible: mobileWin.vm ? mobileWin.vm.mobileCatalogPickerOpen : false
        anchors.fill: parent
        color: Qt.rgba(0.03, 0.03, 0.04, 0.72)
        z: 50

        MdrCard {
            theme: mobileWin.theme
            variant: "card"
            anchors.centerIn: parent
            width: Math.min(440, parent.width - 48)
            implicitHeight: pickerCol.implicitHeight + 28

            ColumnLayout {
                id: pickerCol
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: 14
                spacing: 10

                Label {
                    text: "Saved ComfyUI workflows"
                    color: mobileWin.theme ? mobileWin.theme.textPrimary : "#F5F5F7"
                    font.family: mobileWin.theme ? mobileWin.theme.headingFamily : ""
                    font.pixelSize: 14
                    font.weight: Font.DemiBold
                }

                MdrComboBox {
                    id: savedWfCombo
                    theme: mobileWin.theme
                    model: mobileWin.vm ? mobileWin.vm.mobileCatalogItems : []
                    Layout.fillWidth: true
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    Item { Layout.fillWidth: true }
                    MdrButton {
                        theme: mobileWin.theme
                        text: "Cancel"
                        onClicked: if (mobileWin.vm) mobileWin.vm.cancelMobileCatalogPicker()
                    }
                    MdrButton {
                        theme: mobileWin.theme
                        variant: "primary"
                        text: "Import"
                        onClicked: if (mobileWin.vm) mobileWin.vm.acceptMobileCatalogPicker(savedWfCombo.currentText)
                    }
                }
            }
        }
    }
}
