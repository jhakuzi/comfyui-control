import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"

MdrWindowShell {
    id: panelWindow
    objectName: "consolePanelWindow"

    required property var vm
    required property bool compactMode

    windowTitleText: "Console Log"
    subtitleText: "MDR Render"
    showMinimize: false
    showMaximize: false
    width: 680
    height: 360
    minimumWidth: 420
    minimumHeight: 220
    visible: compactMode && (vm ? vm.consoleOpen : false)

    onClosing: function(closeEvent) {
        if (vm && vm.consoleOpen) {
            vm.setConsoleOpen(false)
        }
    }

    Connections {
        target: panelWindow.vm
        function onLogAppended(chunk) {
            var nearBottom = panelFlickable.contentHeight <= panelFlickable.height
                || (panelFlickable.contentY + panelFlickable.height >= panelFlickable.contentHeight - 8)
            var savedY = panelFlickable.contentY
            panelLogArea.insert(panelLogArea.length, chunk)
            if (nearBottom) {
                panelFlickable.contentY = Math.max(0, panelFlickable.contentHeight - panelFlickable.height)
            } else {
                panelFlickable.contentY = savedY
            }
        }
        function onLogReset(fullText) {
            panelLogArea.text = fullText
            Qt.callLater(function() {
                panelFlickable.contentY = Math.max(0, panelFlickable.contentHeight - panelFlickable.height)
            })
        }
    }

    Shortcut {
        sequence: "Escape"
        onActivated: if (panelWindow.vm) panelWindow.vm.setConsoleOpen(false)
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 10

        MdrCard {
            theme: panelWindow.theme
            variant: "tile"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true

            Flickable {
                id: panelFlickable
                anchors.fill: parent
                anchors.margins: 3
                contentWidth: width - 12
                contentHeight: Math.max(height, panelLogArea.implicitHeight)
                boundsBehavior: Flickable.StopAtBounds
                clip: true

                ScrollBar.vertical: MdrScrollBar {
                    trackColor: panelWindow.theme ? panelWindow.theme.consoleBg : "#151517"
                }

                TextArea {
                    id: panelLogArea
                    objectName: "panelConsoleTextArea"
                    width: Math.max(40, panelFlickable.width - 12)
                    readOnly: true
                    selectByMouse: true
                    selectByKeyboard: true
                    persistentSelection: true
                    wrapMode: TextEdit.Wrap
                    padding: 8
                    color: panelWindow.theme ? panelWindow.theme.textSecondary : "#E5E5EA"
                    selectionColor: panelWindow.theme ? panelWindow.theme.accentBlue : "#0A84FF"
                    selectedTextColor: "#F5F5F7"
                    font.family: panelWindow.theme ? panelWindow.theme.monoFamily : ""
                    font.pixelSize: 11
                    background: null

                    Component.onCompleted: {
                        if (panelWindow.vm)
                            text = panelWindow.vm.logText
                    }
                }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            Item { Layout.fillWidth: true }

            MdrButton {
                theme: panelWindow.theme
                variant: "ghost"
                text: panelWindow.vm ? panelWindow.vm.copyButtonText : "Copy"
                onClicked: if (panelWindow.vm) panelWindow.vm.copyLog(panelLogArea.selectedText)
            }

            MdrButton {
                theme: panelWindow.theme
                variant: "default"
                text: "Close"
                onClicked: if (panelWindow.vm) panelWindow.vm.setConsoleOpen(false)
            }
        }
    }
}
