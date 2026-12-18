import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"

MdrCard {
    id: runtimeCard
    objectName: "runtimeCard"

    required property var vm
    property bool compactColumns: width < 640

    variant: "card"
    implicitHeight: cardLayout.implicitHeight + 24

    function toneFillColor(tone) {
        if (tone === "error")
            return theme ? theme.statusError : "#FF453A"
        if (tone === "warning")
            return theme ? theme.statusWarning : "#FF9F0A"
        return theme ? theme.accentBlue : "#0A84FF"
    }

    component MetricTile: MdrCard {
        id: tile
        theme: runtimeCard.theme
        variant: "tile"
        property string titleText: ""
        property string valueText: "Unavailable"
        property string captionText: ""
        property real targetRatio: -1.0
        property string tone: "accent"
        property string barObjectName: ""

        readonly property real clampedTarget: targetRatio >= 0.0 ? Math.max(0.0, Math.min(1.0, targetRatio)) : 0.0
        property real displayRatio: clampedTarget

        onClampedTargetChanged: {
            displayRatio = clampedTarget
        }

        Connections {
            target: runtimeCard.theme
            function onReducedMotionChanged() {
                if (runtimeCard.theme && runtimeCard.theme.reducedMotion) {
                    tile.displayRatio = tile.clampedTarget
                }
            }
        }

        Behavior on displayRatio {
            enabled: !(runtimeCard.theme && runtimeCard.theme.reducedMotion)
            NumberAnimation {
                duration: runtimeCard.theme ? runtimeCard.theme.barEaseMs : 300
                easing.type: Easing.OutCubic
            }
        }

        Layout.fillWidth: true
        implicitHeight: tileColumn.implicitHeight + 18

        ColumnLayout {
            id: tileColumn
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 10
            spacing: 4

            Label {
                text: tile.titleText
                color: runtimeCard.theme ? runtimeCard.theme.textMuted : "#8E8E93"
                font.family: runtimeCard.theme ? runtimeCard.theme.uiFamily : ""
                font.pixelSize: 10
                font.weight: Font.DemiBold
                font.letterSpacing: 0.6
                elide: Text.ElideRight
                Layout.fillWidth: true
            }

            Label {
                objectName: tile.barObjectName ? (tile.barObjectName + "Value") : ""
                text: tile.valueText
                color: runtimeCard.theme ? runtimeCard.theme.textPrimary : "#F5F5F7"
                font.family: runtimeCard.theme ? runtimeCard.theme.monoFamily : ""
                font.pixelSize: 15
                font.weight: Font.Medium
                elide: Text.ElideRight
                Layout.fillWidth: true
            }

            Rectangle {
                id: track
                Layout.fillWidth: true
                Layout.topMargin: 2
                Layout.bottomMargin: 2
                height: 4
                radius: 2
                color: runtimeCard.theme ? runtimeCard.theme.divider : "#26262A"
                clip: true

                Rectangle {
                    objectName: tile.barObjectName
                    property real displayRatio: tile.displayRatio
                    anchors.left: parent.left
                    anchors.top: parent.top
                    anchors.bottom: parent.bottom
                    width: tile.targetRatio >= 0.0 ? Math.max(0.0, track.width * tile.displayRatio) : 0.0
                    radius: 2
                    color: runtimeCard.toneFillColor(tile.tone)
                }
            }

            Label {
                text: tile.captionText
                visible: text.length > 0
                color: runtimeCard.theme ? runtimeCard.theme.textMuted : "#8E8E93"
                font.family: runtimeCard.theme ? runtimeCard.theme.monoFamily : ""
                font.pixelSize: 11
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
        }
    }

    ColumnLayout {
        id: cardLayout
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.leftMargin: 16
        anchors.rightMargin: 16
        anchors.topMargin: 12
        spacing: 9

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2

                Label {
                    text: "Runtime"
                    color: runtimeCard.theme ? runtimeCard.theme.textPrimary : "#F5F5F7"
                    font.family: runtimeCard.theme ? runtimeCard.theme.headingFamily : ""
                    font.pixelSize: 16
                    font.weight: Font.DemiBold
                }

                Label {
                    text: runtimeCard.vm ? runtimeCard.vm.telemetrySubtitle : "GPU telemetry unavailable"
                    color: runtimeCard.theme ? runtimeCard.theme.textMuted : "#8E8E93"
                    font.family: runtimeCard.theme ? runtimeCard.theme.uiFamily : ""
                    font.pixelSize: 12
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }
            }

            MdrStatusPill {
                objectName: "runtimeStatusPill"
                theme: runtimeCard.theme
                text: runtimeCard.vm ? runtimeCard.vm.runtimeBadgeText : "Idle"
                tone: runtimeCard.vm ? runtimeCard.vm.runtimeBadgeTone : "muted"
            }

            MdrButton {
                objectName: "runtimeDetailsBtn"
                theme: runtimeCard.theme
                compact: true
                variant: "ghost"
                checkable: true
                checked: runtimeCard.vm ? runtimeCard.vm.monitorExpanded : false
                text: (runtimeCard.vm && runtimeCard.vm.monitorExpanded) ? "Details ▾" : "Details ▸"
                ToolTip.visible: hovered
                ToolTip.delay: 500
                ToolTip.text: "Show or hide detailed per-device hardware and timing readouts."
                onClicked: if (runtimeCard.vm) runtimeCard.vm.setMonitorExpanded(!runtimeCard.vm.monitorExpanded)
            }
        }

        GridLayout {
            Layout.fillWidth: true
            columns: runtimeCard.compactColumns ? 2 : 4
            columnSpacing: 10
            rowSpacing: 10

            MetricTile {
                titleText: "GPU LOAD"
                valueText: runtimeCard.vm ? runtimeCard.vm.gpuValue : "Unavailable"
                captionText: runtimeCard.vm ? runtimeCard.vm.gpuCaption : ""
                targetRatio: runtimeCard.vm ? runtimeCard.vm.gpuRatio : -1.0
                tone: runtimeCard.vm ? runtimeCard.vm.gpuTone : "accent"
                barObjectName: "gpuBarFill"
            }

            MetricTile {
                titleText: "VRAM"
                valueText: runtimeCard.vm ? runtimeCard.vm.vramValue : "Unavailable"
                captionText: runtimeCard.vm ? runtimeCard.vm.vramCaption : ""
                targetRatio: runtimeCard.vm ? runtimeCard.vm.vramRatio : -1.0
                tone: runtimeCard.vm ? runtimeCard.vm.vramTone : "accent"
                barObjectName: "vramBarFill"
            }

            MetricTile {
                titleText: "CPU"
                valueText: runtimeCard.vm ? runtimeCard.vm.cpuValue : "Unavailable"
                captionText: runtimeCard.vm ? runtimeCard.vm.cpuCaption : ""
                targetRatio: runtimeCard.vm ? runtimeCard.vm.cpuRatio : -1.0
                tone: runtimeCard.vm ? runtimeCard.vm.cpuTone : "accent"
                barObjectName: "cpuBarFill"
            }

            MetricTile {
                titleText: "SYSTEM RAM"
                valueText: runtimeCard.vm ? runtimeCard.vm.ramValue : "Unavailable"
                captionText: runtimeCard.vm ? runtimeCard.vm.ramCaption : ""
                targetRatio: runtimeCard.vm ? runtimeCard.vm.ramRatio : -1.0
                tone: runtimeCard.vm ? runtimeCard.vm.ramTone : "accent"
                barObjectName: "ramBarFill"
            }
        }

        Rectangle {
            Layout.fillWidth: true
            height: 1
            color: runtimeCard.theme ? runtimeCard.theme.divider : "#26262A"
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 12

            Label {
                text: runtimeCard.vm ? runtimeCard.vm.processRssText : "ComfyUI process RSS: Unavailable"
                color: runtimeCard.theme ? runtimeCard.theme.textMuted : "#8E8E93"
                font.family: runtimeCard.theme ? runtimeCard.theme.monoFamily : ""
                font.pixelSize: 11
                elide: Text.ElideRight
                Layout.fillWidth: true
            }

            Label {
                visible: runtimeCard.vm ? runtimeCard.vm.extraGpuText.length > 0 : false
                text: runtimeCard.vm ? runtimeCard.vm.extraGpuText : ""
                color: runtimeCard.theme ? runtimeCard.theme.textMuted : "#8E8E93"
                font.family: runtimeCard.theme ? runtimeCard.theme.monoFamily : ""
                font.pixelSize: 11
            }
        }

        MdrCollapsible {
            objectName: "runtimeDetailsCollapsible"
            theme: runtimeCard.theme
            expanded: runtimeCard.vm ? runtimeCard.vm.monitorExpanded : false
            topPadding: 9
            Layout.topMargin: -9
            Layout.fillWidth: true

            GridLayout {
                width: parent.width
                columns: 2
                columnSpacing: 12
                rowSpacing: 6

                Label {
                    text: "Devices"
                    color: runtimeCard.theme ? runtimeCard.theme.textMuted : "#8E8E93"
                    font.family: runtimeCard.theme ? runtimeCard.theme.uiFamily : ""
                    font.pixelSize: 11
                    font.weight: Font.DemiBold
                    Layout.alignment: Qt.AlignTop
                }

                Label {
                    text: runtimeCard.vm ? runtimeCard.vm.detailsHardwareText : ""
                    color: runtimeCard.theme ? runtimeCard.theme.textMuted : "#8E8E93"
                    font.family: runtimeCard.theme ? runtimeCard.theme.monoFamily : ""
                    font.pixelSize: 11
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }

                Item { width: 1; height: 1 }

                Rectangle {
                    id: utilTrack
                    visible: runtimeCard.vm ? runtimeCard.vm.detailsUtilizationVisible : false
                    Layout.fillWidth: true
                    height: 4
                    radius: 2
                    color: runtimeCard.theme ? runtimeCard.theme.divider : "#26262A"
                    clip: true

                    property real clamped: (runtimeCard.vm && runtimeCard.vm.detailsUtilizationRatio >= 0)
                        ? Math.max(0.0, Math.min(1.0, runtimeCard.vm.detailsUtilizationRatio))
                        : 0.0
                    property real displayRatio: clamped
                    onClampedChanged: displayRatio = clamped
                    Behavior on displayRatio {
                        enabled: !(runtimeCard.theme && runtimeCard.theme.reducedMotion)
                        NumberAnimation {
                            duration: runtimeCard.theme ? runtimeCard.theme.barEaseMs : 300
                            easing.type: Easing.OutCubic
                        }
                    }

                    Rectangle {
                        anchors.left: parent.left
                        anchors.top: parent.top
                        anchors.bottom: parent.bottom
                        width: Math.max(0.0, utilTrack.width * utilTrack.displayRatio)
                        radius: 2
                        color: runtimeCard.theme ? runtimeCard.theme.accentBlue : "#0A84FF"
                    }
                }

                Label {
                    text: "Timing"
                    color: runtimeCard.theme ? runtimeCard.theme.textMuted : "#8E8E93"
                    font.family: runtimeCard.theme ? runtimeCard.theme.uiFamily : ""
                    font.pixelSize: 11
                    font.weight: Font.DemiBold
                    Layout.alignment: Qt.AlignTop
                }

                Label {
                    text: runtimeCard.vm ? runtimeCard.vm.detailsTimingText : ""
                    color: runtimeCard.theme ? runtimeCard.theme.textMuted : "#8E8E93"
                    font.family: runtimeCard.theme ? runtimeCard.theme.monoFamily : ""
                    font.pixelSize: 11
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }
            }
        }
    }
}
