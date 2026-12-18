import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

Button {
    id: control

    required property var theme
    // "default", "primary", "danger", "accent-outline", "ghost"
    property string variant: "default"
    // "solid", "pulse", "scan"
    property string activityMode: "solid"
    property real activityProgress: -1.0
    property bool compact: false
    property real _phase: 0.0

    readonly property bool _animActive: (activityMode === "pulse" || activityMode === "scan")
        && enabled
        && visible
        && (!theme || !theme.reducedMotion)

    NumberAnimation on _phase {
        running: control._animActive
        from: 0.0
        to: 1.0
        duration: 1800
        loops: Animation.Infinite
    }

    focusPolicy: Qt.StrongFocus
    hoverEnabled: true
    implicitHeight: compact ? 28 : 34
    implicitWidth: Math.max(compact ? 64 : 84, labelItem.implicitWidth + (compact ? 20 : 28))

    font.family: theme ? theme.uiFamily : ""
    font.pixelSize: compact ? 11 : 12
    font.weight: (variant === "primary" || variant === "accent-outline") ? Font.DemiBold : Font.Medium

    Accessible.role: Accessible.Button
    Accessible.name: text

    function _bgColor() {
        if (!enabled)
            return "#161618"
        if (variant === "primary") {
            if (pressed || checked) return theme ? theme.accentBluePressed : "#006FE0"
            if (hovered) return theme ? theme.accentBlueHover : "#2B95FF"
            return theme ? theme.accentBlue : "#0A84FF"
        }
        if (variant === "danger") {
            if (pressed) return "#53201F"
            if (hovered) return "#3B1B1B"
            return "#2A1617"
        }
        if (variant === "accent-outline") {
            if (pressed || checked) return "#1B3554"
            if (hovered) return "#172C46"
            return "#122236"
        }
        if (variant === "ghost") {
            if (pressed || checked) return "#28282C"
            if (hovered) return "#242428"
            return "transparent"
        }
        if (pressed || checked) return theme ? theme.controlSelected : "#28282C"
        if (hovered) return theme ? theme.controlHover : "#242428"
        return theme ? theme.controlBg : "#1C1C1F"
    }

    function _borderColor() {
        if (activeFocus)
            return theme ? theme.accentBlue : "#0A84FF"
        if (!enabled)
            return "#222226"
        if (variant === "primary")
            return theme ? theme.accentBlue : "#0A84FF"
        if (variant === "danger")
            return "#632422"
        if (variant === "accent-outline")
            return theme ? theme.accentBlue : "#0A84FF"
        if (variant === "ghost" && !hovered && !pressed && !checked)
            return "transparent"
        return theme ? theme.border : "#2C2C2C"
    }

    function _textColor() {
        if (!enabled)
            return theme ? theme.textDisabled : "#5C5C62"
        if (variant === "primary")
            return "#F5F5F7"
        if (variant === "danger")
            return "#FF8A80"
        if (variant === "accent-outline")
            return "#8BC8FF"
        return theme ? theme.textPrimary : "#F5F5F7"
    }

    function _activityColor() {
        if (variant === "primary") return "#99CEFF"
        if (variant === "danger") return "#FF453A"
        return "#0A84FF"
    }

    background: Rectangle {
        id: bgRect
        radius: theme ? theme.controlRadius : 8
        color: control._bgColor()
        border.width: control.activeFocus ? 2 : 1
        border.color: control._borderColor()
        clip: true

        // Clipped rounded pulse/scan activity layer (zero rectangular gradient or corner bleed)
        Canvas {
            id: activityCanvas
            objectName: "mdrButtonActivityLayer"
            anchors.fill: parent
            visible: control._animActive

            property real phaseVal: control._phase
            onPhaseValChanged: if (visible) requestPaint()
            onVisibleChanged: requestPaint()
            onWidthChanged: if (visible) requestPaint()
            onHeightChanged: if (visible) requestPaint()

            onPaint: {
                var ctx = getContext("2d")
                ctx.clearRect(0, 0, width, height)
                if (!control._animActive || width <= 4 || height <= 4)
                    return

                var base = control._activityColor()
                var r = Math.round(base.r * 255)
                var g = Math.round(base.g * 255)
                var b = Math.round(base.b * 255)
                var rad = Math.max(0, bgRect.radius - 1)

                ctx.save()
                ctx.beginPath()
                ctx.roundedRect(1, 1, width - 2, height - 2, rad, rad)
                ctx.clip()

                if (control.activityMode === "pulse") {
                    var alpha = 0.04 + 0.10 * (0.5 - 0.5 * Math.cos(control._phase * 2.0 * Math.PI))
                    ctx.fillStyle = "rgba(" + r + "," + g + "," + b + "," + alpha.toFixed(3) + ")"
                    ctx.fillRect(0, 0, width, height)
                } else {
                    var centerNorm = (control.activityProgress > 0.0 && control.activityProgress < 1.0)
                        ? Math.max(0.08, Math.min(0.92, control.activityProgress + 0.07 * Math.sin(control._phase * 2.0 * Math.PI)))
                        : (0.14 + 0.72 * (0.5 - 0.5 * Math.cos(control._phase * 2.0 * Math.PI)))
                    var span = Math.max(18, width * 0.36)
                    var cx = width * centerNorm
                    var grad = ctx.createLinearGradient(cx - span, 0, cx + span, 0)
                    grad.addColorStop(0.0, "rgba(" + r + "," + g + "," + b + ",0.0)")
                    grad.addColorStop(0.5, "rgba(" + r + "," + g + "," + b + ",0.20)")
                    grad.addColorStop(1.0, "rgba(" + r + "," + g + "," + b + ",0.0)")
                    ctx.fillStyle = grad
                    ctx.fillRect(0, 0, width, height)
                }
                ctx.restore()
            }
        }
    }

    contentItem: Item {
        implicitWidth: labelItem.implicitWidth
        implicitHeight: labelItem.implicitHeight

        Label {
            id: labelItem
            anchors.centerIn: parent
            text: control.text
            color: control._textColor()
            font: control.font
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
            width: Math.min(implicitWidth, parent.width)
        }
    }
}
