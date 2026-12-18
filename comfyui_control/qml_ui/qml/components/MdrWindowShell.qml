import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import QtQuick.Window 2.15

Window {
    id: win

    required property var theme
    property string windowTitleText: "MDR Render"
    property string subtitleText: ""
    property bool showMark: true
    property bool showMinimize: true
    property bool showMaximize: true
    property bool showClose: true
    property bool activeControls: true
    default property alias content: bodyContainer.data

    readonly property bool nativeFallback: theme ? theme.nativeChrome : false
    readonly property bool isMaximizedState: visibility === Window.Maximized || visibility === Window.FullScreen
    readonly property bool flushCorners: nativeFallback || isMaximizedState || _waylandFlush
    readonly property int cornerRadius: flushCorners ? 0 : (theme ? theme.panelRadius : 14)

    property bool _waylandFlush: false

    function syncFlushState() {
        if (theme) {
            _waylandFlush = theme.isFlushWindow(win)
        }
    }

    function toggleMaximize() {
        if (isMaximizedState)
            showNormal()
        else
            showMaximized()
    }

    onWidthChanged: syncFlushState()
    onHeightChanged: syncFlushState()
    onVisibilityChanged: syncFlushState()
    Component.onCompleted: syncFlushState()

    Connections {
        target: win.theme
        function onNativeChromeChanged() {
            win.syncFlushState()
        }
    }

    title: windowTitleText + (subtitleText ? (" — " + subtitleText) : "")
    color: nativeFallback ? (theme ? theme.windowBg : "#121212") : "transparent"
    flags: nativeFallback ? Qt.Window : (Qt.Window | Qt.FramelessWindowHint)

    Rectangle {
        id: frameRoot
        objectName: "mdrWindowFrame"
        anchors.fill: parent
        radius: win.cornerRadius
        color: win.theme ? win.theme.windowBg : "#121212"
        border.width: 0
        clip: true

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: win.flushCorners ? 0 : 1
            spacing: 0

            // Custom MDR TitleBar (hidden when native OS decoration fallback is active)
            Item {
                id: titleBar
                objectName: "mdrTitleBar"
                visible: !win.nativeFallback
                Layout.fillWidth: true
                Layout.preferredHeight: 38

                // Paint titlebar background strictly inside rounded top corners
                Rectangle {
                    anchors.fill: parent
                    radius: Math.max(0, win.cornerRadius - 1)
                    color: win.theme ? win.theme.titlebarBg : "#141416"
                }
                Rectangle {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    height: Math.min(parent.height / 2, Math.max(0, win.cornerRadius - 1))
                    visible: height > 0
                    color: win.theme ? win.theme.titlebarBg : "#141416"
                }

                // Drag & double-click maximize region behind titlebar controls
                MouseArea {
                    id: dragArea
                    anchors.fill: parent
                    anchors.rightMargin: controlsRow.width + 12
                    acceptedButtons: Qt.LeftButton
                    onPressed: function(mouse) {
                        if (mouse.button === Qt.LeftButton && win.activeControls) {
                            win.startSystemMove()
                        }
                    }
                    onDoubleClicked: function(mouse) {
                        if (mouse.button === Qt.LeftButton && win.showMaximize && win.activeControls) {
                            win.toggleMaximize()
                        }
                    }
                }

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 12
                    anchors.rightMargin: 10
                    spacing: 8

                    // Crisp vector MDR droplet tile mark (matches render_mdr_mark in mdr_theme.py)
                    Canvas {
                        visible: win.showMark
                        Layout.preferredWidth: 20
                        Layout.preferredHeight: 20
                        onPaint: {
                            var ctx = getContext("2d")
                            ctx.clearRect(0, 0, width, height)
                            var r = 5.4
                            ctx.fillStyle = win.theme ? win.theme.accentBlue : "#0A84FF"
                            ctx.beginPath()
                            ctx.roundedRect(0, 0, width, height, r, r)
                            ctx.fill()

                            var w = width
                            ctx.fillStyle = win.theme ? win.theme.textPrimary : "#F5F5F7"
                            ctx.beginPath()
                            ctx.moveTo(w * 0.50, w * 0.20)
                            ctx.bezierCurveTo(w * 0.67, w * 0.43, w * 0.72, w * 0.54, w * 0.72, w * 0.62)
                            ctx.bezierCurveTo(w * 0.72, w * 0.75, w * 0.62, w * 0.82, w * 0.50, w * 0.82)
                            ctx.bezierCurveTo(w * 0.38, w * 0.82, w * 0.28, w * 0.75, w * 0.28, w * 0.62)
                            ctx.bezierCurveTo(w * 0.28, w * 0.54, w * 0.33, w * 0.43, w * 0.50, w * 0.20)
                            ctx.closePath()
                            ctx.fill()
                        }
                    }

                    Label {
                        text: win.windowTitleText
                        color: win.theme ? win.theme.textPrimary : "#F5F5F7"
                        font.family: win.theme ? win.theme.headingFamily : ""
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                    }

                    Rectangle {
                        visible: win.subtitleText.length > 0
                        radius: 8
                        color: win.theme ? win.theme.controlBg : "#1C1C1F"
                        border.width: 1
                        border.color: win.theme ? win.theme.divider : "#26262A"
                        implicitWidth: subLbl.implicitWidth + 14
                        implicitHeight: 20

                        Label {
                            id: subLbl
                            anchors.centerIn: parent
                            text: win.subtitleText
                            color: win.theme ? win.theme.textMuted : "#8E8E93"
                            font.family: win.theme ? win.theme.uiFamily : ""
                            font.pixelSize: 11
                        }
                    }

                    Item { Layout.fillWidth: true }

                    Row {
                        id: controlsRow
                        spacing: 2
                        visible: win.activeControls

                        // Minimize button
                        Rectangle {
                            id: minBtn
                            objectName: "titleMinimizeBtn"
                            visible: win.showMinimize
                            width: 36
                            height: 28
                            radius: 6
                            focus: true
                            activeFocusOnTab: true
                            color: minMouse.pressed ? "#28282C" : (minMouse.containsMouse ? "#242428" : "transparent")
                            border.width: activeFocus ? 1 : 0
                            border.color: win.theme ? win.theme.accentBlue : "#0A84FF"
                            Accessible.role: Accessible.Button
                            Accessible.name: "Minimize window"

                            Keys.onReturnPressed: win.showMinimized()
                            Keys.onSpacePressed: win.showMinimized()

                            Canvas {
                                anchors.fill: parent
                                property color stroke: (minMouse.containsMouse || minBtn.activeFocus) ? "#F5F5F7" : "#8E8E93"
                                onStrokeChanged: requestPaint()
                                onPaint: {
                                    var ctx = getContext("2d")
                                    ctx.clearRect(0, 0, width, height)
                                    ctx.strokeStyle = stroke
                                    ctx.lineWidth = 1.5
                                    ctx.lineCap = "round"
                                    ctx.beginPath()
                                    ctx.moveTo(width / 2 - 5, height / 2 + 2)
                                    ctx.lineTo(width / 2 + 5, height / 2 + 2)
                                    ctx.stroke()
                                }
                            }

                            MouseArea {
                                id: minMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                onClicked: win.showMinimized()
                            }
                            ToolTip.visible: minMouse.containsMouse
                            ToolTip.delay: 500
                            ToolTip.text: "Minimize"
                        }

                        // Maximize / Restore button
                        Rectangle {
                            id: maxBtn
                            objectName: "titleMaximizeBtn"
                            visible: win.showMaximize
                            width: 36
                            height: 28
                            radius: 6
                            activeFocusOnTab: true
                            color: maxMouse.pressed ? "#28282C" : (maxMouse.containsMouse ? "#242428" : "transparent")
                            border.width: activeFocus ? 1 : 0
                            border.color: win.theme ? win.theme.accentBlue : "#0A84FF"
                            Accessible.role: Accessible.Button
                            Accessible.name: win.isMaximizedState ? "Restore window" : "Maximize window"

                            Keys.onReturnPressed: win.toggleMaximize()
                            Keys.onSpacePressed: win.toggleMaximize()

                            Canvas {
                                anchors.fill: parent
                                property bool restored: win.isMaximizedState
                                property color stroke: (maxMouse.containsMouse || maxBtn.activeFocus) ? "#F5F5F7" : "#8E8E93"
                                onRestoredChanged: requestPaint()
                                onStrokeChanged: requestPaint()
                                onPaint: {
                                    var ctx = getContext("2d")
                                    ctx.clearRect(0, 0, width, height)
                                    ctx.strokeStyle = stroke
                                    ctx.lineWidth = 1.5
                                    ctx.lineCap = "round"
                                    ctx.lineJoin = "round"
                                    var cx = width / 2
                                    var cy = height / 2
                                    ctx.beginPath()
                                    if (restored) {
                                        ctx.roundedRect(cx - 5.0, cy - 2.5, 7.5, 7.5, 1.2, 1.2)
                                        ctx.moveTo(cx - 2.0, cy - 5.0)
                                        ctx.lineTo(cx + 5.0, cy - 5.0)
                                        ctx.lineTo(cx + 5.0, cy + 2.0)
                                    } else {
                                        ctx.roundedRect(cx - 4.5, cy - 4.5, 9.0, 9.0, 1.5, 1.5)
                                    }
                                    ctx.stroke()
                                }
                            }

                            MouseArea {
                                id: maxMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                onClicked: win.toggleMaximize()
                            }
                            ToolTip.visible: maxMouse.containsMouse
                            ToolTip.delay: 500
                            ToolTip.text: win.isMaximizedState ? "Restore" : "Maximize"
                        }

                        // Close button
                        Rectangle {
                            id: closeBtn
                            objectName: "titleCloseBtn"
                            visible: win.showClose
                            width: 36
                            height: 28
                            radius: 6
                            activeFocusOnTab: true
                            color: closeMouse.pressed ? "#A82420" : (closeMouse.containsMouse ? "#C9342D" : "transparent")
                            border.width: activeFocus ? 1 : 0
                            border.color: win.theme ? win.theme.accentBlue : "#0A84FF"
                            Accessible.role: Accessible.Button
                            Accessible.name: "Close window"

                            Keys.onReturnPressed: win.close()
                            Keys.onSpacePressed: win.close()

                            Canvas {
                                anchors.fill: parent
                                property color stroke: (closeMouse.containsMouse || closeBtn.activeFocus) ? "#F5F5F7" : "#8E8E93"
                                onStrokeChanged: requestPaint()
                                onPaint: {
                                    var ctx = getContext("2d")
                                    ctx.clearRect(0, 0, width, height)
                                    ctx.strokeStyle = stroke
                                    ctx.lineWidth = 1.5
                                    ctx.lineCap = "round"
                                    var cx = width / 2
                                    var cy = height / 2
                                    ctx.beginPath()
                                    ctx.moveTo(cx - 4, cy - 4)
                                    ctx.lineTo(cx + 4, cy + 4)
                                    ctx.moveTo(cx + 4, cy - 4)
                                    ctx.lineTo(cx - 4, cy + 4)
                                    ctx.stroke()
                                }
                            }

                            MouseArea {
                                id: closeMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                onClicked: win.close()
                            }
                            ToolTip.visible: closeMouse.containsMouse
                            ToolTip.delay: 500
                            ToolTip.text: "Close"
                        }
                    }
                }

                Rectangle {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    height: 1
                    color: win.theme ? win.theme.divider : "#26262A"
                }
            }

            // Content host
            Item {
                id: bodyContainer
                Layout.fillWidth: true
                Layout.fillHeight: true
            }
        }

        // Continuous 1px rounded border drawn strictly ABOVE titlebar and body content
        Rectangle {
            id: windowBorderOverlay
            objectName: "mdrWindowBorderOverlay"
            anchors.fill: parent
            radius: win.cornerRadius
            color: "transparent"
            border.width: win.flushCorners ? 0 : 1
            border.color: win.theme ? win.theme.border : "#2C2C2C"
            z: 25
        }

        // Wayland-compatible edge & corner resize zones (disabled when flush/native)
        readonly property bool resizeActive: !win.nativeFallback && !win.flushCorners

        // Edges
        MouseArea {
            enabled: frameRoot.resizeActive
            anchors.top: parent.top; anchors.left: parent.left; anchors.right: parent.right
            anchors.leftMargin: 14; anchors.rightMargin: 14; height: 5; z: 30
            cursorShape: enabled ? Qt.SizeVerCursor : Qt.ArrowCursor
            onPressed: win.startSystemResize(Qt.TopEdge)
        }
        MouseArea {
            enabled: frameRoot.resizeActive
            anchors.bottom: parent.bottom; anchors.left: parent.left; anchors.right: parent.right
            anchors.leftMargin: 14; anchors.rightMargin: 14; height: 6; z: 30
            cursorShape: enabled ? Qt.SizeVerCursor : Qt.ArrowCursor
            onPressed: win.startSystemResize(Qt.BottomEdge)
        }
        MouseArea {
            enabled: frameRoot.resizeActive
            anchors.left: parent.left; anchors.top: parent.top; anchors.bottom: parent.bottom
            anchors.topMargin: 14; anchors.bottomMargin: 14; width: 6; z: 30
            cursorShape: enabled ? Qt.SizeHorCursor : Qt.ArrowCursor
            onPressed: win.startSystemResize(Qt.LeftEdge)
        }
        MouseArea {
            enabled: frameRoot.resizeActive
            anchors.right: parent.right; anchors.top: parent.top; anchors.bottom: parent.bottom
            anchors.topMargin: 14; anchors.bottomMargin: 14; width: 6; z: 30
            cursorShape: enabled ? Qt.SizeHorCursor : Qt.ArrowCursor
            onPressed: win.startSystemResize(Qt.RightEdge)
        }
        // Corners (keep top-right slim so it never steals clicks from Close button)
        MouseArea {
            enabled: frameRoot.resizeActive
            anchors.top: parent.top; anchors.left: parent.left; width: 14; height: 14; z: 31
            cursorShape: enabled ? Qt.SizeFDiagCursor : Qt.ArrowCursor
            onPressed: win.startSystemResize(Qt.TopEdge | Qt.LeftEdge)
        }
        MouseArea {
            enabled: frameRoot.resizeActive
            anchors.top: parent.top; anchors.right: parent.right; width: 6; height: 6; z: 31
            cursorShape: enabled ? Qt.SizeBDiagCursor : Qt.ArrowCursor
            onPressed: win.startSystemResize(Qt.TopEdge | Qt.RightEdge)
        }
        MouseArea {
            enabled: frameRoot.resizeActive
            anchors.bottom: parent.bottom; anchors.left: parent.left; width: 14; height: 14; z: 31
            cursorShape: enabled ? Qt.SizeBDiagCursor : Qt.ArrowCursor
            onPressed: win.startSystemResize(Qt.BottomEdge | Qt.LeftEdge)
        }
        MouseArea {
            enabled: frameRoot.resizeActive
            anchors.bottom: parent.bottom; anchors.right: parent.right; width: 14; height: 14; z: 31
            cursorShape: enabled ? Qt.SizeFDiagCursor : Qt.ArrowCursor
            onPressed: win.startSystemResize(Qt.BottomEdge | Qt.RightEdge)
        }
    }
}
