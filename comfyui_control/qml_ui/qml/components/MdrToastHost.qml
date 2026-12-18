import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

Item {
    id: host

    required property var theme
    property string activeTitle: ""
    property string activeSubtitle: ""
    property string activeTone: "info"
    property bool toastVisible: false
    property real ditherProgress: 1.0
    property real toastOpacity: 0.0

    readonly property var _bayer4: [
        [0, 8, 2, 10],
        [12, 4, 14, 6],
        [3, 11, 1, 9],
        [15, 7, 13, 5]
    ]

    function showToast(titleText, subtitleText, toneName, durationMs) {
        activeTitle = titleText || ""
        activeSubtitle = subtitleText || ""
        activeTone = toneName || "info"
        toastVisible = true
        autoHideTimer.interval = Math.max(1200, durationMs || 3800)
        autoHideTimer.restart()

        if (theme && theme.reducedMotion) {
            ditherProgress = 1.0
            toastOpacity = 1.0
            ditherCanvas.requestPaint()
        } else {
            ditherProgress = 0.0
            toastOpacity = 1.0
            ditherAnim.restart()
        }
    }

    function dismiss() {
        autoHideTimer.stop()
        ditherAnim.stop()
        toastOpacity = 0.0
        hideDelay.restart()
    }

    function _toneColor() {
        if (activeTone === "success") return theme ? theme.statusReady : "#30D158"
        if (activeTone === "warning") return theme ? theme.statusWarning : "#FF9F0A"
        if (activeTone === "error") return theme ? theme.statusError : "#FF453A"
        return theme ? theme.accentBlue : "#0A84FF"
    }

    Timer {
        id: autoHideTimer
        repeat: false
        onTriggered: host.dismiss()
    }

    Timer {
        id: hideDelay
        interval: (host.theme && host.theme.reducedMotion) ? 10 : 170
        repeat: false
        onTriggered: host.toastVisible = false
    }

    NumberAnimation {
        id: ditherAnim
        target: host
        property: "ditherProgress"
        from: 0.0
        to: 1.0
        duration: host.theme ? host.theme.toastDitherMs : 420
        easing.type: Easing.OutCubic
    }

    onDitherProgressChanged: {
        if (toastVisible)
            ditherCanvas.requestPaint()
    }

    Behavior on toastOpacity {
        enabled: !(host.theme && host.theme.reducedMotion)
        NumberAnimation { duration: 150; easing.type: Easing.OutCubic }
    }

    visible: toastVisible
    z: 90

    Rectangle {
        id: toastCard
        objectName: "mdrToastCard"
        anchors.top: parent.top
        anchors.right: parent.right
        width: Math.min(370, Math.max(240, col.implicitWidth + 36))
        height: col.implicitHeight + 20
        radius: theme ? theme.controlRadius + 2 : 10
        color: "#1B1B1F"
        border.width: 0
        opacity: host.toastOpacity
        clip: true

        // Forever Vistas 4x4 Bayer stippled dither wave on entry, clipped strictly inside rounded interior
        Canvas {
            id: ditherCanvas
            objectName: "mdrToastDitherCanvas"
            anchors.fill: parent
            z: 0
            visible: host.toastVisible && host.ditherProgress < 0.995 && !(host.theme && host.theme.reducedMotion)
            onPaint: {
                var ctx = getContext("2d")
                ctx.clearRect(0, 0, width, height)
                var p = host.ditherProgress
                if (p >= 0.995 || width <= 4 || height <= 4)
                    return

                var r = Math.max(0, toastCard.radius - 1)
                ctx.save()
                ctx.beginPath()
                ctx.roundedRect(1, 1, width - 2, height - 2, r, r)
                ctx.clip()

                var cell = 3
                var cols = Math.ceil(width / cell)
                var rows = Math.ceil(height / cell)
                var waveCenter = p * 1.15 - 0.05
                ctx.fillStyle = host._toneColor()
                for (var ry = 0; ry < rows; ry++) {
                    for (var cx = 0; cx < cols; cx++) {
                        var nx = cx / Math.max(1, cols - 1)
                        var dist = Math.abs(nx - waveCenter)
                        if (dist > 0.24)
                            continue
                        var band = (1.0 - dist / 0.24) * (1.0 - p * 0.72)
                        var threshold = (host._bayer4[ry & 3][cx & 3] + 0.5) / 16.0
                        if (band > threshold) {
                            ctx.globalAlpha = 0.24 * band
                            ctx.fillRect(cx * cell, ry * cell, cell, cell)
                        }
                    }
                }
                ctx.restore()
            }
        }

        // Left accent rail with clean inset endpoints inside the rounded shape
        Rectangle {
            id: accentRail
            objectName: "mdrToastRail"
            anchors.left: parent.left
            anchors.leftMargin: 7
            anchors.top: parent.top
            anchors.topMargin: 9
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 9
            width: 3
            radius: 1.5
            color: host._toneColor()
            z: 2
        }

        RowLayout {
            id: col
            anchors.fill: parent
            anchors.leftMargin: 17
            anchors.rightMargin: 12
            anchors.topMargin: 10
            anchors.bottomMargin: 10
            spacing: 8
            z: 2

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2

                Label {
                    objectName: "mdrToastTitle"
                    text: host.activeTitle
                    color: host.theme ? host.theme.textPrimary : "#F5F5F7"
                    font.family: host.theme ? host.theme.uiFamily : ""
                    font.pixelSize: 12
                    font.weight: Font.DemiBold
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }

                Label {
                    visible: host.activeSubtitle.length > 0
                    text: host.activeSubtitle
                    color: host.theme ? host.theme.textMuted : "#8E8E93"
                    font.family: host.theme ? host.theme.uiFamily : ""
                    font.pixelSize: 11
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }
            }
        }

        MouseArea {
            anchors.fill: parent
            z: 5
            cursorShape: Qt.PointingHandCursor
            onClicked: host.dismiss()
        }

        // Top-layer 1px border so dither never paints over the rounded outline
        Rectangle {
            objectName: "mdrToastBorder"
            anchors.fill: parent
            radius: toastCard.radius
            color: "transparent"
            border.width: 1
            border.color: host._toneColor()
            z: 4
        }
    }
}
