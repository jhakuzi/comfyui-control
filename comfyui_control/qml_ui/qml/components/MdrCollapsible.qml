import QtQuick 2.15
import QtQuick.Layouts 1.15

Item {
    id: container

    required property var theme
    property bool expanded: false
    property int topPadding: 0
    default property alias content: innerHost.data

    readonly property real _contentHeight: innerHost.children.length > 0
        ? Math.max(innerHost.implicitHeight, innerHost.children[0].implicitHeight)
        : innerHost.implicitHeight
    readonly property real targetHeight: expanded ? (_contentHeight + topPadding) : 0

    property real revealHeight: targetHeight
    property real revealOpacity: expanded ? 1.0 : 0.0

    onExpandedChanged: {
        revealOpacity = expanded ? 1.0 : 0.0
    }

    onTargetHeightChanged: {
        revealHeight = targetHeight
    }

    Connections {
        target: container.theme
        function onReducedMotionChanged() {
            if (container.theme && container.theme.reducedMotion) {
                container.revealHeight = container.targetHeight
                container.revealOpacity = container.expanded ? 1.0 : 0.0
            }
        }
    }

    Behavior on revealHeight {
        enabled: !(container.theme && container.theme.reducedMotion)
        NumberAnimation {
            duration: container.theme ? container.theme.collapseMs : 200
            easing.type: Easing.OutCubic
        }
    }

    Behavior on revealOpacity {
        enabled: !(container.theme && container.theme.reducedMotion)
        NumberAnimation {
            duration: 160
            easing.type: Easing.OutCubic
        }
    }

    clip: true
    // Always stay logically laid out at exact pixel height (0px when closed) so closing never jumps parent spacing
    visible: true
    implicitHeight: Math.round(revealHeight)
    Layout.preferredHeight: Math.round(revealHeight)
    Layout.minimumHeight: Math.round(revealHeight)
    Layout.maximumHeight: Math.round(revealHeight)
    height: Math.round(revealHeight)

    Item {
        id: innerHost
        objectName: container.objectName ? (container.objectName + "Body") : ""
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.topMargin: container.topPadding
        implicitHeight: children.length > 0 ? children[0].implicitHeight : childrenRect.height
        opacity: container.revealOpacity
        // Hide inner content ONLY after close transition has completely finished
        visible: container.revealHeight > 0.5 || container.expanded
        enabled: container.expanded
    }
}
