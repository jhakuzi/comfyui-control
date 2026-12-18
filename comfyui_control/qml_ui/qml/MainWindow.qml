import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15
import QtQuick.Window 2.15
import "components"
import "views"
import "dialogs"

MdrWindowShell {
    id: mainWindow
    objectName: "mdrMainWindow"

    required property var mainVm
    required property var settingsVm
    required property var dialogsVm

    readonly property int _availW: Screen.desktopAvailableWidth > 0 ? Screen.desktopAvailableWidth : 1920
    readonly property int _availH: Screen.desktopAvailableHeight > 0 ? Screen.desktopAvailableHeight : 1080
    property bool hasSavedGeometry: false
    property bool _initialFitDone: false

    function fitToInitialLayout() {
        if (_initialFitDone)
            return
        _initialFitDone = true
        if (hasSavedGeometry)
            return

        var maxW = Math.max(580, _availW - 40)
        var maxH = Math.max(420, _availH - 40)
        var targetW = Math.min(1040, maxW)
        width = targetW

        // Measure actual collapsed upper dashboard + full >=240px Console + shell chrome
        var chromeH = (nativeFallback ? 0 : 38) + (flushCorners ? 0 : 2)
        var padAndGap = 12 + 14 + 12
        var dashH = Math.ceil(dashboardColumn.implicitHeight)
        var approxTotal = chromeH + padAndGap + dashH + 240 + 4
        var dockH = approxTotal >= 780
            ? Math.min(264, Math.max(240, Math.round(approxTotal * 0.27)))
            : 240
        var neededH = chromeH + padAndGap + dashH + dockH + 4
        height = Math.min(maxH, Math.max(420, neededH))
    }

    windowTitleText: "MDR Render"
    subtitleText: mainVm ? mainVm.appVersionLabel : "ComfyUI Control"
    width: Math.min(1040, Math.max(580, _availW - 40))
    height: Math.min(860, Math.max(420, _availH - 40))
    minimumWidth: 580
    minimumHeight: 420
    visible: true

    Component.onCompleted: initialFitTimer.start()

    Timer {
        id: initialFitTimer
        interval: 25
        repeat: false
        onTriggered: mainWindow.fitToInitialLayout()
    }

    onClosing: function(closeEvent) {
        if (mainWindow.mainVm && !mainWindow.mainVm.allowWindowClose()) {
            closeEvent.accepted = false
        }
    }

    Shortcut {
        sequence: "Ctrl+L"
        onActivated: consoleDock.focusConsole()
    }
    Shortcut {
        sequence: "Ctrl+,"
        onActivated: if (mainWindow.mainVm) mainWindow.mainVm.settingsClicked()
    }
    Shortcut {
        sequence: "Ctrl+Shift+O"
        onActivated: if (mainWindow.mainVm) mainWindow.mainVm.openComfyClicked()
    }
    Shortcut {
        sequence: "Escape"
        onActivated: {
            if (confirmDialog.visible) {
                confirmDialog.rejectDialog()
            } else if (toastHost.toastVisible) {
                toastHost.dismiss()
            }
        }
    }

    Connections {
        target: mainWindow.mainVm
        function onToastRequested(title, subtitle, tone, durationMs) {
            toastHost.showToast(title, subtitle, tone, durationMs)
        }
        function onConfirmRequested(reqId, title, message, detail, primaryLabel, secondaryLabel, cancelLabel, checkboxLabel, checkedDefault) {
            confirmDialog.openConfirm(reqId, title, message, detail, primaryLabel, secondaryLabel, cancelLabel, checkboxLabel, checkedDefault)
        }
    }

    // Secondary MDR Windows (real Python ViewModels keep backend authoritative)
    SettingsWindow {
        id: settingsWindow
        theme: mainWindow.theme
        vm: mainWindow.settingsVm
        transientParent: mainWindow
    }
    UpdateDialog {
        id: updateDialog
        theme: mainWindow.theme
        vm: mainWindow.dialogsVm
        transientParent: mainWindow
    }
    MobileDialog {
        id: mobileDialog
        theme: mainWindow.theme
        vm: mainWindow.dialogsVm
        transientParent: mainWindow
    }
    CrashDialog {
        id: crashDialog
        theme: mainWindow.theme
        vm: mainWindow.dialogsVm
        transientParent: mainWindow
    }
    WorkflowsDialog {
        id: workflowsDialog
        theme: mainWindow.theme
        vm: mainWindow.dialogsVm
        transientParent: mainWindow
    }
    LaunchScriptDialog {
        id: launchScriptDialog
        theme: mainWindow.theme
        vm: mainWindow.dialogsVm
        transientParent: mainWindow
    }
    WelcomeDialog {
        id: welcomeDialog
        theme: mainWindow.theme
        vm: mainWindow.dialogsVm
        transientParent: mainWindow
    }
    InstallDialog {
        id: installDialog
        theme: mainWindow.theme
        vm: mainWindow.dialogsVm
        transientParent: mainWindow
    }

    Item {
        anchors.fill: parent

        ColumnLayout {
            anchors.fill: parent
            anchors.leftMargin: 16
            anchors.rightMargin: 0
            anchors.topMargin: 12
            anchors.bottomMargin: 14
            spacing: 12

            // Stationary scrollable main dashboard (Hero + Notices + Runtime + Generation)
            Flickable {
                id: mainScroll
                objectName: "mainDashboardScroll"
                Layout.fillWidth: true
                Layout.fillHeight: true
                contentWidth: dashboardColumn.width
                contentHeight: dashboardColumn.implicitHeight
                boundsBehavior: Flickable.StopAtBounds
                clip: true

                ScrollBar.vertical: MdrScrollBar {
                    id: mainVBar
                    objectName: "mainDashboardVBar"
                    implicitWidth: 13
                    leftPadding: 2
                    rightPadding: 5
                    trackColor: mainWindow.theme ? mainWindow.theme.windowBg : "#121212"
                }

                ColumnLayout {
                    id: dashboardColumn
                    objectName: "dashboardColumn"
                    x: 0
                    width: Math.max(200, mainScroll.width - 16)
                    spacing: 12

                    HeroCard {
                        theme: mainWindow.theme
                        vm: mainWindow.mainVm
                        Layout.fillWidth: true
                    }

                    // Legacy NFS Notice Banner (shown only if profile migrated from removed NFS)
                    MdrCard {
                        objectName: "legacyNfsBanner"
                        theme: mainWindow.theme
                        variant: "banner-warning"
                        visible: mainWindow.mainVm ? mainWindow.mainVm.legacyNfsVisible : false
                        Layout.fillWidth: true
                        implicitHeight: legacyRow.implicitHeight + 20

                        RowLayout {
                            id: legacyRow
                            anchors.fill: parent
                            anchors.margins: 10
                            spacing: 8

                            Label {
                                text: mainWindow.mainVm ? mainWindow.mainVm.legacyNfsNotice : ""
                                color: mainWindow.theme ? mainWindow.theme.textSecondary : "#E5E5EA"
                                font.family: mainWindow.theme ? mainWindow.theme.uiFamily : ""
                                font.pixelSize: 12
                                wrapMode: Text.WordWrap
                                Layout.fillWidth: true
                            }

                            MdrButton {
                                theme: mainWindow.theme
                                compact: true
                                text: "Open Settings"
                                onClicked: if (mainWindow.mainVm) mainWindow.mainVm.settingsClicked()
                            }

                            MdrButton {
                                theme: mainWindow.theme
                                compact: true
                                variant: "ghost"
                                text: "Dismiss"
                                onClicked: if (mainWindow.mainVm) mainWindow.mainVm.dismissLegacyNfs()
                            }
                        }
                    }

                    // Crash / Recovery Notice Banner
                    MdrCard {
                        objectName: "crashNoticeBanner"
                        theme: mainWindow.theme
                        variant: "banner-error"
                        visible: mainWindow.mainVm ? mainWindow.mainVm.crashBannerVisible : false
                        Layout.fillWidth: true
                        implicitHeight: crashRow.implicitHeight + 20

                        RowLayout {
                            id: crashRow
                            anchors.fill: parent
                            anchors.margins: 10
                            spacing: 8

                            Label {
                                text: mainWindow.mainVm ? mainWindow.mainVm.crashBannerText : ""
                                color: mainWindow.theme ? mainWindow.theme.textSecondary : "#E5E5EA"
                                font.family: mainWindow.theme ? mainWindow.theme.uiFamily : ""
                                font.pixelSize: 12
                                wrapMode: Text.WordWrap
                                Layout.fillWidth: true
                            }

                            MdrButton {
                                theme: mainWindow.theme
                                compact: true
                                text: "Focus Console"
                                onClicked: consoleDock.focusConsole()
                            }

                            MdrButton {
                                theme: mainWindow.theme
                                compact: true
                                variant: "danger"
                                visible: mainWindow.mainVm ? mainWindow.mainVm.cancelRecoveryVisible : false
                                text: "Cancel recovery"
                                onClicked: if (mainWindow.mainVm) mainWindow.mainVm.cancelRecoveryClicked()
                            }
                        }
                    }

                    RuntimeCard {
                        theme: mainWindow.theme
                        vm: mainWindow.mainVm
                        visible: mainWindow.mainVm ? mainWindow.mainVm.monitoringEnabled : true
                        Layout.fillWidth: true
                    }

                    GenerationCard {
                        theme: mainWindow.theme
                        vm: mainWindow.mainVm
                        visible: mainWindow.mainVm ? mainWindow.mainVm.monitoringEnabled : true
                        Layout.fillWidth: true
                    }

                    MdrCard {
                        theme: mainWindow.theme
                        variant: "card"
                        visible: mainWindow.mainVm ? !mainWindow.mainVm.monitoringEnabled : false
                        Layout.fillWidth: true
                        implicitHeight: offLbl.implicitHeight + 24

                        Label {
                            id: offLbl
                            anchors.fill: parent
                            anchors.margins: 12
                            text: "Runtime and generation telemetry is disabled in Settings."
                            color: mainWindow.theme ? mainWindow.theme.textMuted : "#8E8E93"
                            font.family: mainWindow.theme ? mainWindow.theme.uiFamily : ""
                            font.pixelSize: 12
                        }
                    }
                }
            }

            // Dedicated Stationary Bottom Console Dock
            ConsoleDock {
                id: consoleDock
                theme: mainWindow.theme
                vm: mainWindow.mainVm
                windowHeight: mainWindow.height
                Layout.rightMargin: 16
            }
        }

        // Forever Vistas dither-wave Toast overlay
        MdrToastHost {
            id: toastHost
            objectName: "mdrToastHost"
            theme: mainWindow.theme
            anchors.fill: parent
            anchors.topMargin: 10
            anchors.rightMargin: 16
        }

        // Shared in-app MDR Confirmation Modal (close choice, legacy NFS, WebUI start, alerts)
        ConfirmDialog {
            id: confirmDialog
            theme: mainWindow.theme
            anchors.fill: parent
            onResponded: function(reqId, action, remember) {
                if (mainWindow.mainVm) {
                    mainWindow.mainVm.respondConfirm(reqId, action, remember)
                }
            }
        }
    }
}
