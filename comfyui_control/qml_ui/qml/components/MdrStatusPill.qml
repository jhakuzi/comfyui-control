import QtQuick 2.15
import QtQuick.Controls 2.15

Rectangle {
    id: pill

    required property var theme
    property string text: "Idle"
    // "muted", "ready", "warning", "error", "accent"
    property string tone: "muted"
    // "solid", "pulse", "scan"
    property string activityMode: "solid"
    property real activityProgress: -1.0
    property real _phase: 0.0

    readonly property bool _animActive: (activityMode === "pulse" || activityMode === "scan")
        && visible
        && (!theme || !theme.reducedMotion)

    NumberAnimation on _phase {
        running: pill._animActive
        from: 0.0
        to: 1.0
        duration: 1800
        loops: Animation.Infinite
    }

    function _bgColor() {
        if (tone === "ready") return "#14281B"
        if (tone === "warning") return "#292012"
        if (tone === "error") return "#2A1617"
        if (tone === "accent") return "#122236"
        return theme ? theme.controlBg : "#1C1C1F"
    }

    function _borderColor() {
        if (tone === "ready") return "#235334"
        if (tone === "warning") return "#5C4218"
        if (tone === "error") return "#632422"
        if (tone === "accent") return "#1E477A"
        return theme ? theme.border : "#2C2C2C"
    }

    function _textColor() {
        if (tone === "ready") return theme ? theme.statusReady : "#30D158"
        if (tone === "warning") return theme ? theme.statusWarning : "#FF9F0A"
        if (tone === "error") return theme ? theme.statusError : "#FF453A"
        if (tone === "accent") return "#6BB6FF"
        return theme ? theme.textMuted : "#8E8E93"
    }

    color: _bgColor()
    border.width: 1
    border.color: _borderColor()
    radius: 11
    clip: true
    implicitWidth: Math.max(48, label.implicitWidth + 18)
    implicitHeight: 24

    // Clipped rounded pulse/scan activity layer (zero rectangular gradient or corner bleed)
    Canvas {
        id: pillActivityCanvas
        objectName: "mdrPillActivityLayer"
        anchors.fill: parent
        visible: pill._animActive

        property color accentColor: pill._textColor()
        property real phaseVal: pill._phase
        onPhaseValChanged: if (visible) requestPaint()
        onVisibleChanged: requestPaint()
        onWidthChanged: if (visible) requestPaint()
        onHeightChanged: if (visible) requestPaint()

        onPaint: {
            var ctx = getContext("2d")
            ctx.clearRect(0, 0, width, height)
            if (!pill._animActive || width <= 4 || height <= 4)
                return

            var base = accentColor
            var r = Math.round(base.r * 255)
            var g = Math.round(base.g * 255)
            var b = Math.round(base.b * 255)
            var rad = Math.max(0, pill.radius - 1)

            ctx.save()
            ctx.beginPath()
            ctx.roundedRect(1, 1, width - 2, height - 2, rad, rad)
            ctx.clip()

            if (pill.activityMode === "pulse") {
                var alpha = 0.05 + 0.11 * (0.5 - 0.5 * Math.cos(pill._phase * 2.0 * Math.PI))
                ctx.fillStyle = "rgba(" + r + "," + g + "," + b + "," + alpha.toFixed(3) + ")"
                ctx.fillRect(0, 0, width, height)
            } else {
                var centerNorm = (pill.activityProgress > 0.0 && pill.activityProgress < 1.0)
                    ? Math.max(0.08, Math.min(0.92, pill.activityProgress + 0.07 * Math.sin(pill._phase * 2.0 * Math.PI)))
                    : (0.14 + 0.72 * (0.5 - 0.5 * Math.cos(pill._phase * 2.0 * Math.PI)))
                var span = Math.max(16, width * 0.36)
                var cx = width * centerNorm
                var grad = ctx.createLinearGradient(cx - span, 0, cx + span, 0)
                grad.addColorStop(0.0, "rgba(" + r + "," + g + "," + b + ",0.0)")
                grad.addColorStop(0.5, "rgba(" + r + "," + g + "," + b + ",0.22)")
                grad.addColorStop(1.0, "rgba(" + r + "," + g + "," + b + ",0.0)")
                ctx.fillStyle = grad
                ctx.fillRect(0, 0, width, height)
            }
            ctx.restore()
        }
    }

    Label {
        id: label
        anchors.centerIn: parent
        text: pill.text
        color: pill._textColor()
        font.family: pill.theme ? pill.theme.uiFamily : ""
        font.pixelSize: 11
        font.weight: Font.DemiBold
    }
}
