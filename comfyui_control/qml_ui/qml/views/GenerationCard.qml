import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"

MdrCard {
    id: genCard
    objectName: "generationCard"

    required property var vm
    property bool compactColumns: width < 640

    readonly property real targetRatio: (vm && vm.genProgressRatio >= 0.0)
        ? Math.max(0.0, Math.min(1.0, vm.genProgressRatio))
        : 0.0
    property real displayRatio: targetRatio
    property real ditherProgress: 1.0
    property bool _wasRunning: false

    readonly property bool _genRunning: Boolean(vm && (vm.genProgressMode === "progress_scan" || vm.genProgressMode === "indeterminate_scan"))
    readonly property var _bayer4: [
        [0, 8, 2, 10],
        [12, 4, 14, 6],
        [3, 11, 1, 9],
        [15, 7, 13, 5]
    ]

    function triggerStartSweep() {
        if (theme && theme.reducedMotion) {
            genDitherAnim.stop()
            ditherProgress = 1.0
            return
        }
        ditherProgress = 0.0
        genDitherAnim.restart()
    }

    onTargetRatioChanged: {
        displayRatio = targetRatio
    }

    on_GenRunningChanged: {
        if (_genRunning && !_wasRunning) {
            triggerStartSweep()
        }
        _wasRunning = _genRunning
    }

    Connections {
        target: genCard.theme
        function onReducedMotionChanged() {
            if (genCard.theme && genCard.theme.reducedMotion) {
                genCard.displayRatio = genCard.targetRatio
                genDitherAnim.stop()
                genCard.ditherProgress = 1.0
            }
        }
    }

    Behavior on displayRatio {
        enabled: !(genCard.theme && genCard.theme.reducedMotion)
        NumberAnimation {
            duration: genCard.theme ? genCard.theme.barEaseMs : 300
            easing.type: Easing.OutCubic
        }
    }

    NumberAnimation {
        id: genDitherAnim
        target: genCard
        property: "ditherProgress"
        from: 0.0
        to: 1.0
        duration: 540
        easing.type: Easing.OutCubic
    }

    onDitherProgressChanged: {
        if (ditherProgress < 0.995) {
            genDitherCanvas.requestPaint()
        }
    }

    variant: "card"
    implicitHeight: genLayout.implicitHeight + 24

    function _progressFillColor() {
        var tone = vm ? vm.genProgressTone : "accent"
        if (tone === "ready") return theme ? theme.statusReady : "#30D158"
        if (tone === "error") return theme ? theme.statusError : "#FF453A"
        if (tone === "warning") return theme ? theme.statusWarning : "#FF9F0A"
        return theme ? theme.accentBlue : "#0A84FF"
    }

    component StatTile: MdrCard {
        id: stat
        theme: genCard.theme
        variant: "tile"
        property string titleText: ""
        property string valueText: "Unavailable"
        property string captionText: ""
        Layout.fillWidth: true
        implicitHeight: statCol.implicitHeight + 18

        ColumnLayout {
            id: statCol
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 10
            spacing: 4

            Label {
                text: stat.titleText
                color: genCard.theme ? genCard.theme.textMuted : "#8E8E93"
                font.family: genCard.theme ? genCard.theme.uiFamily : ""
                font.pixelSize: 10
                font.weight: Font.DemiBold
                font.letterSpacing: 0.6
                Layout.fillWidth: true
                elide: Text.ElideRight
            }

            Label {
                text: stat.valueText
                color: genCard.theme ? genCard.theme.textPrimary : "#F5F5F7"
                font.family: genCard.theme ? genCard.theme.monoFamily : ""
                font.pixelSize: 16
                font.weight: Font.Medium
                Layout.fillWidth: true
                elide: Text.ElideRight
            }

            Label {
                text: stat.captionText
                color: genCard.theme ? genCard.theme.textMuted : "#8E8E93"
                font.family: genCard.theme ? genCard.theme.uiFamily : ""
                font.pixelSize: 11
                Layout.fillWidth: true
                elide: Text.ElideRight
            }
        }
    }

    // One-shot Forever Vistas 4x4 Bayer dither wave across the full rounded Generation card background
    Canvas {
        id: genDitherCanvas
        objectName: "genDitherCanvas"
        anchors.fill: parent
        z: 0
        visible: genCard.ditherProgress < 0.995 && !(genCard.theme && genCard.theme.reducedMotion)

        onPaint: {
            var ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            var p = genCard.ditherProgress
            if (p >= 0.995 || width <= 8 || height <= 8 || (genCard.theme && genCard.theme.reducedMotion))
                return

            var r = Math.max(0, genCard.radius - 1)
            ctx.save()
            ctx.beginPath()
            ctx.roundedRect(1, 1, width - 2, height - 2, r, r)
            ctx.clip()

            var cell = 4
            var cols = Math.ceil(width / cell)
            var rows = Math.ceil(height / cell)
            var waveCenter = p * 1.18 - 0.09
            ctx.fillStyle = genCard.theme ? genCard.theme.accentBlue : "#0A84FF"
            for (var ry = 0; ry < rows; ry++) {
                for (var cx = 0; cx < cols; cx++) {
                    var nx = cx / Math.max(1, cols - 1)
                    var dist = Math.abs(nx - waveCenter)
                    if (dist > 0.22)
                        continue
                    var band = (1.0 - dist / 0.22) * (1.0 - p * 0.72)
                    var threshold = (genCard._bayer4[ry & 3][cx & 3] + 0.5) / 16.0
                    if (band > threshold) {
                        ctx.globalAlpha = 0.18 * band
                        ctx.fillRect(cx * cell, ry * cell, cell, cell)
                    }
                }
            }
            ctx.restore()
        }
    }

    ColumnLayout {
        id: genLayout
        z: 1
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
                    text: "Generation"
                    color: genCard.theme ? genCard.theme.textPrimary : "#F5F5F7"
                    font.family: genCard.theme ? genCard.theme.headingFamily : ""
                    font.pixelSize: 16
                    font.weight: Font.DemiBold
                }

                Label {
                    text: genCard.vm ? genCard.vm.genSourceText : "Waiting for generation run"
                    color: genCard.theme ? genCard.theme.textMuted : "#8E8E93"
                    font.family: genCard.theme ? genCard.theme.uiFamily : ""
                    font.pixelSize: 12
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }
            }

            MdrStatusPill {
                objectName: "genStatusPill"
                theme: genCard.theme
                text: genCard.vm ? genCard.vm.genBadgeText : "Idle"
                tone: genCard.vm ? genCard.vm.genBadgeTone : "muted"
                activityMode: genCard.vm ? genCard.vm.genActivityMode : "solid"
                activityProgress: genCard.vm ? genCard.vm.genProgressRatio : -1.0
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 10

            Label {
                objectName: "genStepLabel"
                text: genCard.vm ? genCard.vm.genStepText : "No active generation"
                color: genCard.theme ? genCard.theme.textSecondary : "#E5E5EA"
                font.family: genCard.theme ? genCard.theme.monoFamily : ""
                font.pixelSize: 12
                Layout.fillWidth: true
                elide: Text.ElideRight
            }

            Label {
                objectName: "genPercentLabel"
                text: genCard.vm ? genCard.vm.genPercentText : "Idle"
                color: genCard.theme ? genCard.theme.textMuted : "#8E8E93"
                font.family: genCard.theme ? genCard.theme.monoFamily : ""
                font.pixelSize: 12
                Layout.minimumWidth: 44
                horizontalAlignment: Text.AlignRight
            }
        }

        Rectangle {
            id: genTrack
            Layout.fillWidth: true
            height: 4
            radius: 2
            color: genCard.theme ? genCard.theme.divider : "#26262A"
            clip: true

            Rectangle {
                objectName: "genProgressBar"
                property real displayRatio: genCard.displayRatio
                anchors.left: parent.left
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                width: (genCard.vm && genCard.vm.genProgressRatio >= 0.0)
                    ? Math.max(0.0, genTrack.width * genCard.displayRatio)
                    : 0.0
                radius: 2
                color: genCard._progressFillColor()
            }
        }

        GridLayout {
            Layout.fillWidth: true
            columns: genCard.compactColumns ? 2 : 4
            columnSpacing: 10
            rowSpacing: 10

            StatTile {
                titleText: "CURRENT SPEED"
                valueText: genCard.vm ? genCard.vm.speedCurrentValue : "Unavailable"
                captionText: genCard.vm ? genCard.vm.speedCurrentCaption : ""
            }
            StatTile {
                titleText: "AVERAGE SPEED"
                valueText: genCard.vm ? genCard.vm.speedAvgValue : "Unavailable"
                captionText: genCard.vm ? genCard.vm.speedAvgCaption : ""
            }
            StatTile {
                titleText: "ELAPSED"
                valueText: genCard.vm ? genCard.vm.elapsedValue : "Unavailable"
                captionText: genCard.vm ? genCard.vm.elapsedCaption : ""
            }
            StatTile {
                titleText: "REMAINING"
                valueText: genCard.vm ? genCard.vm.remainingValue : "Unavailable"
                captionText: genCard.vm ? genCard.vm.remainingCaption : ""
            }
        }
    }
}
