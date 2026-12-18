import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"

MdrCard {
    id: consoleDock
    objectName: "consoleDock"

    required property var vm
    required property real windowHeight

    // Permanent bottom pane: >= 240px on regular windows, scaling down gracefully on short screens
    readonly property int dockHeight: windowHeight >= 780
        ? Math.min(264, Math.max(240, Math.round(windowHeight * 0.27)))
        : Math.min(240, Math.max(116, Math.round(windowHeight * 0.28)))

    function focusConsole() {
        logArea.forceActiveFocus()
        if (vm && vm.consoleErrorVisible) {
            vm.clearConsoleErrorBadge()
        }
    }

    Connections {
        target: consoleDock.vm
        function onLogAppended(chunk) {
            var nearBottom = logFlickable.contentHeight <= logFlickable.height
                || (logFlickable.contentY + logFlickable.height >= logFlickable.contentHeight - 8)
            var savedY = logFlickable.contentY
            logArea.insert(logArea.length, chunk)
            if (nearBottom) {
                logFlickable.contentY = Math.max(0, logFlickable.contentHeight - logFlickable.height)
            } else {
                logFlickable.contentY = savedY
            }
        }
        function onLogReset(fullText) {
            logArea.text = fullText
            Qt.callLater(function() {
                logFlickable.contentY = Math.max(0, logFlickable.contentHeight - logFlickable.height)
            })
        }
    }

    variant: "card"
    Layout.fillWidth: true
    Layout.preferredHeight: dockHeight
    Layout.minimumHeight: dockHeight
    Layout.maximumHeight: dockHeight
    height: dockHeight

    ColumnLayout {
        anchors.fill: parent
        anchors.leftMargin: 14
        anchors.rightMargin: 14
        anchors.topMargin: 10
        anchors.bottomMargin: 12
        spacing: 8

        RowLayout {
            id: headerRow
            objectName: "consoleHeader"
            Layout.fillWidth: true
            Layout.preferredHeight: 28
            spacing: 10

            Label {
                objectName: "consoleTitleLabel"
                text: "Console"
                color: consoleDock.theme ? consoleDock.theme.textPrimary : "#F5F5F7"
                font.family: consoleDock.theme ? consoleDock.theme.headingFamily : ""
                font.pixelSize: 15
                font.weight: Font.DemiBold
            }

            Label {
                id: summaryLabel
                objectName: "consoleSummary"
                Layout.fillWidth: true
                text: consoleDock.vm ? consoleDock.vm.logSummaryText : "0 lines"
                color: consoleDock.theme ? consoleDock.theme.textMuted : "#8E8E93"
                font.family: consoleDock.theme ? consoleDock.theme.monoFamily : ""
                font.pixelSize: 11
                elide: Text.ElideRight
            }

            MdrStatusPill {
                objectName: "consoleErrorBadge"
                theme: consoleDock.theme
                visible: consoleDock.vm ? consoleDock.vm.consoleErrorVisible : false
                text: "Error"
                tone: "error"
            }

            MdrButton {
                id: copyBtn
                objectName: "copyButton"
                theme: consoleDock.theme
                compact: true
                variant: "ghost"
                text: consoleDock.vm ? consoleDock.vm.copyButtonText : "Copy"
                ToolTip.visible: hovered
                ToolTip.delay: 500
                ToolTip.text: "Copy selected text, or copy the full console log if nothing is selected."
                onClicked: if (consoleDock.vm) consoleDock.vm.copyLog(logArea.selectedText)
            }
        }

        Rectangle {
            id: consoleLogBox
            objectName: "consoleLogBox"
            Layout.fillWidth: true
            Layout.fillHeight: true
            radius: consoleDock.theme ? consoleDock.theme.controlRadius : 8
            color: consoleDock.theme ? consoleDock.theme.consoleBg : "#151517"
            border.width: logArea.activeFocus ? 2 : 1
            border.color: logArea.activeFocus
                ? (consoleDock.theme ? consoleDock.theme.accentBlue : "#0A84FF")
                : (consoleDock.theme ? consoleDock.theme.border : "#2C2C2C")
            clip: true

            Flickable {
                id: logFlickable
                objectName: "consoleFlickable"
                anchors.fill: parent
                anchors.margins: 3
                contentWidth: width - 12
                contentHeight: Math.max(height, logArea.implicitHeight)
                boundsBehavior: Flickable.StopAtBounds
                clip: true

                ScrollBar.vertical: MdrScrollBar {
                    trackColor: consoleDock.theme ? consoleDock.theme.consoleBg : "#151517"
                }

                TextArea {
                    id: logArea
                    objectName: "consoleTextArea"
                    width: Math.max(40, logFlickable.width - 12)
                    readOnly: true
                    selectByMouse: true
                    selectByKeyboard: true
                    persistentSelection: true
                    focusPolicy: Qt.StrongFocus
                    activeFocusOnTab: true
                    wrapMode: TextEdit.Wrap
                    padding: 8
                    color: consoleDock.theme ? consoleDock.theme.textSecondary : "#E5E5EA"
                    selectionColor: consoleDock.theme ? consoleDock.theme.accentBlue : "#0A84FF"
                    selectedTextColor: "#F5F5F7"
                    font.family: consoleDock.theme ? consoleDock.theme.monoFamily : ""
                    font.pixelSize: 11
                    background: null

                    Accessible.role: Accessible.EditableText
                    Accessible.name: "ComfyUI console output log"

                    onActiveFocusChanged: {
                        if (activeFocus && consoleDock.vm && consoleDock.vm.consoleErrorVisible) {
                            consoleDock.vm.clearConsoleErrorBadge()
                        }
                    }

                    Component.onCompleted: {
                        if (consoleDock.vm) {
                            consoleDock.vm.attachConsoleHighlighter(logArea.textDocument)
                            text = consoleDock.vm.logText
                            Qt.callLater(function() {
                                logFlickable.contentY = Math.max(0, logFlickable.contentHeight - logFlickable.height)
                            })
                        }
                    }
                }
            }
        }
    }
}
