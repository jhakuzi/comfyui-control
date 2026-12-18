import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import "../components"

ColumnLayout {
    id: pane

    required property var theme
    // Expects a LaunchFlagsBridge-compatible QObject with:
    // flagsModel (list of dicts: {name, help, group, checked, locked}), sourceLabel,
    // searchQuery, reserveAvailable, reserveEnabled, reserveValue,
    // scriptExtraText, extraArguments, noteText, scriptMode
    required property var flagsVm

    spacing: 8

    Label {
        text: pane.flagsVm ? pane.flagsVm.flagsSourceLabel : "Common flags"
        color: pane.theme ? pane.theme.textMuted : "#8E8E93"
        font.family: pane.theme ? pane.theme.uiFamily : ""
        font.pixelSize: 11
        Layout.fillWidth: true
    }

    MdrTextField {
        id: searchField
        theme: pane.theme
        placeholderText: "Search flags…"
        text: pane.flagsVm ? pane.flagsVm.flagSearchQuery : ""
        onTextEdited: if (pane.flagsVm) pane.flagsVm.setFlagSearchQuery(text)
        Layout.fillWidth: true
    }

    MdrCard {
        theme: pane.theme
        variant: "tile"
        Layout.fillWidth: true
        implicitHeight: 168
        clip: true

        Flickable {
            id: flagsScroll
            anchors.fill: parent
            anchors.margins: 4
            contentWidth: width - 12
            contentHeight: flagsGrid.implicitHeight
            boundsBehavior: Flickable.StopAtBounds
            clip: true

            ScrollBar.vertical: MdrScrollBar {
                trackColor: pane.theme ? pane.theme.consoleBg : "#151517"
            }

            GridLayout {
                id: flagsGrid
                width: Math.max(120, flagsScroll.width - 12)
                columns: 2
                columnSpacing: 12
                rowSpacing: 4

                Repeater {
                    model: pane.flagsVm ? pane.flagsVm.visibleFlags : []
                    delegate: MdrCheckBox {
                        required property var modelData
                        theme: pane.theme
                        text: modelData.name
                        checked: Boolean(modelData.checked)
                        enabled: !Boolean(modelData.locked)
                        tooltipText: modelData.help || ""
                        Layout.fillWidth: true
                        onToggled: if (pane.flagsVm) pane.flagsVm.toggleFlag(modelData.name, checked)
                    }
                }
            }
        }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: 10

        MdrCheckBox {
            theme: pane.theme
            text: "Reserve VRAM (--reserve-vram)"
            enabled: pane.flagsVm ? (pane.flagsVm.reserveAvailable && !pane.flagsVm.reserveLocked) : false
            checked: pane.flagsVm ? pane.flagsVm.reserveChecked : false
            tooltipText: pane.flagsVm ? pane.flagsVm.reserveTooltip : ""
            onToggled: if (pane.flagsVm) pane.flagsVm.setReserveChecked(checked)
        }

        MdrSpinBox {
            theme: pane.theme
            from: 0
            to: 1024
            value: pane.flagsVm ? Math.round(pane.flagsVm.reserveGb) : 1
            suffix: " GB"
            enabled: pane.flagsVm ? (pane.flagsVm.reserveChecked && !pane.flagsVm.reserveLocked) : false
            onValueModified: if (pane.flagsVm) pane.flagsVm.setReserveGb(value)
        }

        Item { Layout.fillWidth: true }
    }

    Label {
        visible: pane.flagsVm ? pane.flagsVm.scriptExtraText.length > 0 : false
        text: "Other arguments already in the script (read-only)"
        color: pane.theme ? pane.theme.textSecondary : "#E5E5EA"
        font.family: pane.theme ? pane.theme.uiFamily : ""
        font.pixelSize: 11
    }

    MdrCard {
        visible: pane.flagsVm ? pane.flagsVm.scriptExtraText.length > 0 : false
        theme: pane.theme
        variant: "tile"
        Layout.fillWidth: true
        implicitHeight: 62
        clip: true

        Flickable {
            anchors.fill: parent
            anchors.margins: 4
            contentWidth: width - 12
            contentHeight: scriptExtraArea.implicitHeight
            clip: true
            ScrollBar.vertical: MdrScrollBar { trackColor: pane.theme ? pane.theme.consoleBg : "#151517" }
            TextArea {
                id: scriptExtraArea
                width: parent.width - 10
                readOnly: true
                text: pane.flagsVm ? pane.flagsVm.scriptExtraText : ""
                color: pane.theme ? pane.theme.textMuted : "#8E8E93"
                font.family: pane.theme ? pane.theme.monoFamily : ""
                font.pixelSize: 11
                wrapMode: TextEdit.Wrap
                background: null
            }
        }
    }

    Label {
        text: (pane.flagsVm && pane.flagsVm.scriptMode) ? "Additional arguments passed by the app" : "Other arguments"
        color: pane.theme ? pane.theme.textSecondary : "#E5E5EA"
        font.family: pane.theme ? pane.theme.uiFamily : ""
        font.pixelSize: 11
    }

    MdrCard {
        theme: pane.theme
        variant: "tile"
        Layout.fillWidth: true
        implicitHeight: 68
        clip: true

        Flickable {
            anchors.fill: parent
            anchors.margins: 4
            contentWidth: width - 12
            contentHeight: Math.max(height, extraArgsArea.implicitHeight)
            clip: true
            ScrollBar.vertical: MdrScrollBar { trackColor: pane.theme ? pane.theme.consoleBg : "#151517" }
            TextArea {
                id: extraArgsArea
                width: parent.width - 10
                placeholderText: "--listen 127.0.0.1 --port 8188\nQuote paths containing spaces."
                placeholderTextColor: pane.theme ? pane.theme.textMuted : "#8E8E93"
                text: pane.flagsVm ? pane.flagsVm.extraArguments : ""
                onTextChanged: if (pane.flagsVm && pane.flagsVm.extraArguments !== text) pane.flagsVm.setExtraArguments(text)
                color: pane.theme ? pane.theme.textPrimary : "#F5F5F7"
                selectionColor: pane.theme ? pane.theme.accentBlue : "#0A84FF"
                font.family: pane.theme ? pane.theme.monoFamily : ""
                font.pixelSize: 11
                wrapMode: TextEdit.Wrap
                background: null
            }
        }
    }

    Label {
        visible: pane.flagsVm && pane.flagsVm.flagsNoteText && pane.flagsVm.flagsNoteText.length > 0
        text: pane.flagsVm && pane.flagsVm.flagsNoteText ? pane.flagsVm.flagsNoteText : ""
        color: pane.theme ? pane.theme.textMuted : "#8E8E93"
        font.family: pane.theme ? pane.theme.uiFamily : ""
        font.pixelSize: 11
        wrapMode: Text.WordWrap
        Layout.fillWidth: true
    }
}
