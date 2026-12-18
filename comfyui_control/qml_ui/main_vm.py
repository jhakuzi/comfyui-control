"""Thin QObject ViewModel connecting Controller, MobileRuntime, Hardware, and QML MainWindow."""
from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import re
import time

from PySide6.QtCore import Property, QObject, QThreadPool, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PySide6.QtQuick import QQuickTextDocument
from PySide6.QtWidgets import QFileDialog, QMenu, QSystemTrayIcon

from .. import __version__
from ..app import application_icon, apply_application_style
from ..config import Config
from ..controller import Controller
from ..hardware import HardwareReader
from ..hardware_worker import Sample
from ..mobile.runtime import MobileRuntime
from ..mobile.settings import MobileSettings
from ..monitor_widgets import format_duration, memory, scalar
from ..performance import GenerationPerformance
from ..workflow_webui import WorkflowWebUI
from .console_highlighter import ConsoleLogHighlighter
from .dialogs_vm import DialogsViewModel
from .settings_vm import SettingsViewModel


class MainViewModel(QObject):
    """Root ViewModel driving MainWindow.qml while keeping Python backend authoritative."""

    heroChanged = Signal()
    telemetryChanged = Signal()
    generationChanged = Signal()
    consoleChanged = Signal()
    logAppended = Signal(str)
    logReset = Signal(str)
    copyStateChanged = Signal()
    toastRequested = Signal(str, str, str, int)
    confirmRequested = Signal(str, str, str, str, str, str, str, str, bool)
    quitRequested = Signal()

    def __init__(
        self,
        config: Config,
        settings_vm: SettingsViewModel,
        dialogs_vm: DialogsViewModel,
        *,
        first_run: bool = False,
        load_error: str = "",
        enable_tray: bool = True,
        enable_mobile_autostart: bool = True,
        hardware_reader=None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.settings_vm = settings_vm
        self.dialogs_vm = dialogs_vm
        self._closing = False
        self._tray_quit_requested = False
        self._legacy_nfs_confirmed = False
        self._workflow_offers: set[str] = set()
        self._webui_ready = False
        self._webui_status_note = ""
        self._crash_message = ""
        self._recovery_text = ""

        # Core services (unchanged backend)
        self.controller = Controller(config, self)
        self.mobile = MobileRuntime(self)
        self.mobile.stopped.connect(self._on_mobile_stopped)
        try:
            self.mobile.settings = MobileSettings.load()
        except (ValueError, OSError):
            pass

        self.reader = hardware_reader or HardwareReader()
        self.performance = GenerationPerformance()
        self._sample_worker = None
        self._metrics = dict(cpu=None, ram_used=None, ram_total=None, process_memory=None, gpus=[])
        self._mobile_demand = False
        self._last_observing = False

        # Console text state (same ANSI cleaning contract as app.py LogView + semantic severity)
        self._escape = ""
        self._pending_cr = False
        self._log_lines: list[str] = []
        self._line_severities: list[str] = []
        self._log_text = ""
        self._highlighter: ConsoleLogHighlighter | None = None
        self._console_open = True
        self._console_error_visible = False
        self._copy_button_text = "Copy"
        self._copy_reset_timer = QTimer(self)
        self._copy_reset_timer.setSingleShot(True)
        self._copy_reset_timer.setInterval(1400)
        self._copy_reset_timer.timeout.connect(self._reset_copy_button)

        # Mobile badge state
        self._mobile_status_text = "Disabled"
        self._mobile_status_tone = "muted"

        # Readiness probe + WebUI opener (existing contract)
        self._probe_manager = QNetworkAccessManager(self)
        self._probe_reply = None
        self._probe_epoch = 0
        self._probe_attempts = 0
        self._probe_timer = QTimer(self)
        self._probe_timer.setSingleShot(True)
        self._probe_timer.setInterval(900)
        self._probe_timer.timeout.connect(self._probe_readiness)

        self.webui_opener = WorkflowWebUI(
            self.mobile.settings.comfy_url,
            state=self._webui_server_state,
            start=self._start_from_webui,
            confirm=lambda: False,
            open_url=lambda url: QDesktopServices.openUrl(url),
            parent=self,
        )
        self.webui_opener.status.connect(self._on_webui_opener_status)
        self.webui_opener.busy_changed.connect(self._on_webui_opener_busy)

        # Telemetry timer (adaptive: 500 ms for cheap sysfs/procfs reads, backs off to 1000 ms if a probe is slow)
        self._FAST_MONITOR_MS = 500
        self._SLOW_MONITOR_MS = 1000
        self._sample_started_at = 0.0
        self.monitor_timer = QTimer(self)
        self.monitor_timer.setInterval(self._FAST_MONITOR_MS)
        self.monitor_timer.timeout.connect(self.tick_hardware)

        # System tray
        self._tray_available = bool(enable_tray and QSystemTrayIcon.isSystemTrayAvailable())
        self.tray = QSystemTrayIcon(application_icon(), self)
        self.tray_menu = QMenu()
        self.tray_open = self.tray_menu.addAction("Show window")
        self.tray_open.triggered.connect(self.restoreRequested)
        self.tray_menu.addSeparator()
        self.tray_quit = self.tray_menu.addAction("Quit")
        self.tray_quit.triggered.connect(self._quit_from_tray)
        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray_watch = QTimer(self)
        self.tray_watch.setInterval(3000)
        self.tray_watch.timeout.connect(self._check_tray)
        if self._tray_available:
            self.tray.show()

        # Connect core backend signals
        self.controller.crashed.connect(self._on_crashed)
        self.controller.recovery.connect(self._on_recovery)
        self.controller.output.connect(self._on_controller_output)
        self.controller.changed.connect(self._on_state_changed)
        self.controller.problem.connect(self._on_problem)
        self.mobile.changed.connect(self._on_mobile_status_changed)
        self.mobile.execution.connect(self.on_execution_event)
        self.mobile.monitoring_requested.connect(self.set_mobile_demand)

        # Connect Settings & Secondary Dialog signals
        self.settings_vm.saved.connect(self._on_settings_saved)
        self.dialogs_vm.updateAccepted.connect(self._on_update_accepted)
        self.dialogs_vm.scriptCreated.connect(self._on_script_created)
        self.dialogs_vm.welcomeChosen.connect(self._on_welcome_chosen)
        self.dialogs_vm.installationAccepted.connect(self._on_installation_accepted)

        # Initial log & state sync
        self._append_log_output(
            "Ready. Select your ComfyUI installation and launch settings, then press Start.\n"
            "This panel shows server output; it does not accept terminal commands.\n",
            severity="info",
        )
        if load_error:
            self._append_log_output(
                f"\nConfiguration could not be loaded: {load_error}\nYour existing file was left untouched.\n",
                severity="warning",
            )
        if config.legacy_nfs_notice:
            self._append_log_output(f"\n[ComfyUI Control] {config.legacy_nfs_notice}\n", severity="warning")

        self._on_state_changed("stopped")
        self._sync_hardware_activity()

        if first_run:
            QTimer.singleShot(0, self, self.dialogs_vm.openWelcome)
        if enable_mobile_autostart:
            QTimer.singleShot(0, self, self._start_mobile)

    restoreWindowRequested = Signal()
    hideWindowRequested = Signal()

    def restoreRequested(self) -> None:
        if not self._closing:
            self.tray_watch.stop()
            self.restoreWindowRequested.emit()

    def _on_tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.restoreRequested()

    def _check_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.restoreRequested()

    # ------------------------------------------------------------------ Logging
    @Slot(QObject)
    def attachConsoleHighlighter(self, quick_doc: QObject | None) -> None:
        if isinstance(quick_doc, QQuickTextDocument):
            doc = quick_doc.textDocument()
            if doc is not None:
                self._highlighter = ConsoleLogHighlighter(doc)
                self._highlighter.set_explicit_severities(self._line_severities)

    def set_log_lines(self, lines: list[str], severities: list[str] | None = None) -> None:
        self._escape = ""
        self._pending_cr = False
        self._log_lines = list(lines)
        if severities is not None:
            self._line_severities = list(severities[: len(self._log_lines)])
            if len(self._line_severities) < len(self._log_lines):
                self._line_severities.extend([""] * (len(self._log_lines) - len(self._line_severities)))
        else:
            self._line_severities = [""] * len(self._log_lines)
        self._log_text = "\n".join(self._log_lines)
        if self._highlighter is not None:
            self._highlighter.set_explicit_severities(self._line_severities)
        self.logReset.emit(self._log_text)
        self.consoleChanged.emit()

    def _append_log_output(self, text: str, *, severity: str = "") -> None:
        if not text:
            return
        text = self._escape + text
        self._escape = ""
        text = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07]*?(?:\x07|\x1b\\)", "", text)
        match = re.search(r"\x1b(?:\[[0-?]*[ -/]*|\][^\x07]*|)$", text)
        if match:
            self._escape, text = text[match.start():], text[:match.start()]
            if len(self._escape) > 8192:
                self._escape = ""
        text = re.sub(r"\x1b[@-_]", "", text)
        if self._pending_cr and text.startswith("\n"):
            text = text[1:]
        self._pending_cr = text.endswith("\r")
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        if not text:
            return
        prev_ended_nl = not self._log_text or self._log_text.endswith("\n")
        new_lines = text.splitlines()
        self._log_text += text
        self._log_lines = self._log_text.splitlines()
        if severity and prev_ended_nl:
            for _ in range(max(1, len(new_lines))):
                self._line_severities.append(severity)
        elif prev_ended_nl:
            self._line_severities.extend([""] * max(1, len(new_lines)))
        if len(self._line_severities) < len(self._log_lines):
            self._line_severities.extend([""] * (len(self._log_lines) - len(self._line_severities)))
        if self._highlighter is not None:
            self._highlighter.set_explicit_severities(self._line_severities)
        self.logAppended.emit(text)
        self.consoleChanged.emit()

    def _on_controller_output(self, text: str) -> None:
        self._append_log_output(text)
        self.performance.output(text)
        self.generationChanged.emit()

    # ------------------------------------------------------------------ Hardware & Generation
    def _sync_hardware_activity(self) -> None:
        cfg = self.controller.config
        desktop_active = (
            cfg.monitoring_enabled
            and not self._closing
            and (cfg.monitor_expanded or self.controller.state in {"starting", "running"})
        )
        active = desktop_active or self._mobile_demand
        observing = desktop_active and self.controller.state in {"starting", "running"}
        if observing != self._last_observing:
            if not observing:
                self.performance.disconnect()
            self._last_observing = observing
            self.mobile.configure(self.mobile.settings, cfg, self.controller.state, observe=observing)
        if active and not self.monitor_timer.isActive():
            self.reader.reset()
            self.monitor_timer.start()
            self.tick_hardware()
        elif not active and self.monitor_timer.isActive():
            self.monitor_timer.stop()
        self.telemetryChanged.emit()

    def tick_hardware(self) -> None:
        if self._sample_worker or not self.monitor_timer.isActive():
            return
        pid = self.controller._pid if getattr(self.controller, "_kind", "") == "server" else 0
        self._sample_started_at = time.monotonic()
        worker = Sample(self.reader, pid)
        worker.signals.finished.connect(self._on_hardware_sampled)
        self._sample_worker = worker
        QThreadPool.globalInstance().start(worker)

    def _on_hardware_sampled(self, value: dict) -> None:
        self._sample_worker = None
        elapsed_ms = (time.monotonic() - self._sample_started_at) * 1000.0 if self._sample_started_at > 0 else 0.0
        if elapsed_ms > 120.0 and self.monitor_timer.interval() < self._SLOW_MONITOR_MS:
            self.monitor_timer.setInterval(self._SLOW_MONITOR_MS)
        self._metrics = value
        self.telemetryChanged.emit()
        self.generationChanged.emit()
        self.mobile.publish_hardware(value)

    def apply_fixture_metrics(self, metrics: dict) -> None:
        self._metrics = dict(metrics)
        self.telemetryChanged.emit()
        self.generationChanged.emit()

    @Slot(bool)
    def set_mobile_demand(self, enabled: bool) -> None:
        self._mobile_demand = bool(enabled)
        self._sync_hardware_activity()

    def on_execution_event(self, kind: str, data: dict, when: float) -> None:
        if kind == "disconnected":
            self.performance.disconnect()
        else:
            self.performance.event(kind, data, when)
        self.generationChanged.emit()

    # ------------------------------------------------------------------ Actions
    @Slot()
    def startStopClicked(self) -> None:
        if self.controller.state in {"stopped", "crashed"}:
            notice = self.controller.config.legacy_nfs_notice
            if notice and not self._legacy_nfs_confirmed:
                out_path = str(self.controller.config.folder("output"))
                self.confirmRequested.emit(
                    "legacy_nfs_start",
                    "Confirm output folder before launch",
                    f"{notice}\n\nOutput path for this launch:\n{out_path}",
                    "Start ComfyUI using this output folder?",
                    "Start",
                    "",
                    "Cancel",
                    "",
                    False,
                )
                return
            self.controller.start()
        else:
            self.controller.stop()

    @Slot()
    def restartClicked(self) -> None:
        self.controller.restart()

    @Slot()
    def openComfyClicked(self) -> None:
        if self.controller.state in {"stopped", "crashed"}:
            self.confirmRequested.emit(
                "start_webui",
                "Start ComfyUI server?",
                "ComfyUI is not responding yet. Start the selected ComfyUI server, wait until its WebUI is ready, and open it?",
                "",
                "Start & Open",
                "",
                "Cancel",
                "",
                False,
            )
            return
        self.webui_opener.url = QUrl(self.mobile.settings.comfy_url)
        self.webui_opener.open()

    @Slot()
    def mobileSettingsClicked(self) -> None:
        self.dialogs_vm.openMobile(self.mobile, self.controller.config, lambda: self.controller.state)
        self.heroChanged.emit()

    @Slot()
    def settingsClicked(self) -> None:
        cur = self.controller.config
        locked = (
            self.controller.state not in {"stopped", "crashed"}
            or not (cur.directory / "main.py").is_file()
            or not cur.comfy_dir
        )
        self.settings_vm.open_for_config(cur, launch_locked=locked)

    @Slot()
    def viewCrashLogClicked(self) -> None:
        self.dialogs_vm.openCrash(self.controller.history)

    @Slot()
    def openOutputFolder(self) -> None:
        self._open_folder("output")

    @Slot()
    def openModelsFolder(self) -> None:
        self._open_folder("models")

    def _open_folder(self, kind: str) -> None:
        path = self.controller.config.folder(kind)
        if not path.is_dir():
            self.show_toast("Folder unavailable", f"{path} does not exist.", tone="warning")
        elif not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            self.show_toast("Could not open folder", str(path), tone="error")

    @Slot()
    def installWorkflowsClicked(self) -> None:
        cfg = self.controller.config
        if not cfg.comfy_dir or self._closing or self.controller.state == "updating":
            return
        directory = cfg.comfy_dir
        self._workflow_offers.add(directory)
        self.dialogs_vm.openWorkflows(
            cfg.directory,
            self.mobile.settings.comfy_url,
            server_state_fn=lambda: self.controller.state if not self._closing and self.controller.config.comfy_dir == directory else "unavailable",
            start_server_fn=lambda: self._start_workflow_server(directory),
        )

    def _start_workflow_server(self, directory: str) -> bool:
        if self._closing or self.controller.config.comfy_dir != directory or self.controller.state not in {"stopped", "crashed"}:
            return False
        self.controller.start()
        return self.controller.state in {"starting", "running", "restarting"}

    @Slot()
    def updateClicked(self) -> None:
        running = self.controller.state in ("starting", "running")
        self.dialogs_vm.openUpdate(self.controller.config, running=running)

    @Slot()
    def installSetupClicked(self) -> None:
        cfg = self.controller.config
        self.dialogs_vm.openInstall(application_style=cfg.application_style, close_behavior=cfg.close_behavior)

    @Slot()
    def createScriptClicked(self) -> None:
        cfg = self.controller.config
        if not cfg.comfy_dir.strip() or not (cfg.directory / "main.py").is_file():
            self.show_toast("Choose ComfyUI folder", "Select a folder containing main.py first.", tone="warning")
            return
        self.dialogs_vm.openLaunchScript(cfg)

    @Slot()
    def changeFolderClicked(self) -> None:
        path = QFileDialog.getExistingDirectory(
            None,
            "Select ComfyUI folder (containing main.py)",
            str(self.controller.config.directory),
        )
        if not path:
            return
        prev = self.controller.config
        candidate = Config(
            comfy_dir=path,
            monitoring_enabled=prev.monitoring_enabled,
            monitor_expanded=prev.monitor_expanded,
            auto_restart=prev.auto_restart,
            restart_limit=prev.restart_limit,
            restart_backoff=prev.restart_backoff,
            application_style=prev.application_style,
            close_behavior=prev.close_behavior,
        )
        try:
            candidate.validate()
            candidate.save()
        except (ValueError, OSError) as exc:
            self.show_toast("Check ComfyUI folder", str(exc), tone="error")
            return
        self._apply_new_config(candidate)
        self._append_log_output(
            f"\nSelected ComfyUI folder: {path}\n"
            "Launch settings reset for this installation. Choose an existing script in Settings if needed.\n"
        )
        if path not in self._workflow_offers and not self._closing:
            self.installWorkflowsClicked()

    @Slot()
    def dismissLegacyNfs(self) -> None:
        self._legacy_nfs_confirmed = True
        self.heroChanged.emit()

    @Slot()
    def cancelRecoveryClicked(self) -> None:
        self.controller.stop()

    @Slot()
    def clearConsoleErrorBadge(self) -> None:
        if self._console_error_visible:
            self._console_error_visible = False
            self.consoleChanged.emit()

    @Slot()
    def toggleConsole(self) -> None:
        self.clearConsoleErrorBadge()

    @Slot(bool)
    def setConsoleOpen(self, opened: bool) -> None:
        self._console_open = True
        if opened:
            self._console_error_visible = False
        self.consoleChanged.emit()

    @Slot(str)
    def copyLog(self, selected_text: str) -> None:
        clean = (selected_text or "").replace("\u2029", "\n")
        payload = clean if clean else self._log_text
        if not payload:
            return
        cb = QGuiApplication.clipboard()
        if cb is not None:
            cb.setText(payload)
        self._copy_button_text = "Copied"
        self.copyStateChanged.emit()
        self.show_toast(
            "Copied selection" if clean else "Copied console log",
            tone="info",
            duration_ms=2200,
        )
        self._copy_reset_timer.start()

    def _reset_copy_button(self) -> None:
        if not self._closing and self._copy_button_text != "Copy":
            self._copy_button_text = "Copy"
            self.copyStateChanged.emit()

    @Slot(bool)
    def setMonitorExpanded(self, expanded: bool) -> None:
        expanded = bool(expanded)
        cfg = self.controller.config
        if cfg.monitor_expanded == expanded:
            return
        updated = replace(cfg, monitor_expanded=expanded)
        try:
            updated.save()
            self.controller.config = updated
        except OSError as exc:
            self._append_log_output(f"\nCould not save monitoring preference: {exc}\n")
        self._sync_hardware_activity()

    def show_toast(self, title: str, subtitle: str = "", *, tone: str = "info", duration_ms: int = 3800) -> None:
        self.toastRequested.emit(title, subtitle, tone, int(duration_ms))

    # ------------------------------------------------------------------ Confirmations & Close / Tray
    @Slot(result=bool)
    def allowWindowClose(self) -> bool:
        if self._closing:
            return True
        cfg = self.controller.config
        quit_confirmed = not self._tray_quit_requested and cfg.close_behavior == "quit"
        if not self._tray_quit_requested and self._tray_available:
            if cfg.close_behavior == "ask":
                warning = "ComfyUI and the Mobile WebUI keep running in the tray. Quitting stops both."
                if self.controller.state == "updating":
                    warning += " Quitting also cancels the update. If packages are being installed, rerun the update before starting ComfyUI."
                self.confirmRequested.emit(
                    "close_choice",
                    "Close ComfyUI Control",
                    "Keep ComfyUI Control running in the tray, or quit?",
                    warning + "\nChange this later in Settings → Close button action.",
                    "Keep in tray",
                    "Quit",
                    "Cancel",
                    "Remember this choice",
                    True,
                )
                return False
            if cfg.close_behavior == "tray":
                self._minimize_to_tray()
                return False
            quit_confirmed = True

        return self._begin_quit_sequence(quit_confirmed=quit_confirmed)

    def _minimize_to_tray(self) -> None:
        if self._tray_available:
            self.tray.show()
            self.hideWindowRequested.emit()
            self.tray_watch.start()

    def _begin_quit_sequence(self, *, quit_confirmed: bool = False) -> bool:
        if self.controller.state in {"stopped", "crashed", "restarting"} and self.controller.process is None:
            self._closing = True
            self.webui_opener.cancel()
            self._cancel_readiness_probe()
            self.controller.shutdown()
            self.monitor_timer.stop()
            if self.mobile.running:
                self.mobile.stop()
                QTimer.singleShot(30, self, self.quitRequested.emit)
                return False
            self.tray_watch.stop()
            self.tray.hide()
            self.quitRequested.emit()
            return True

        if not quit_confirmed:
            question = (
                "Cancel the update and close? If packages are being installed, rerun the update before starting ComfyUI."
                if self.controller.state == "updating"
                else "Stop ComfyUI and close the window?"
            )
            self.confirmRequested.emit(
                "stop_and_quit",
                "Close ComfyUI Control",
                question,
                "",
                "Quit",
                "",
                "Cancel",
                "",
                False,
            )
            return False

        self._closing = True
        self.webui_opener.cancel()
        self._cancel_readiness_probe()
        self.tray_watch.stop()
        self.monitor_timer.stop()
        self.mobile.stop()
        self.controller.shutdown()
        self._on_state_changed(self.controller.state)
        return False

    @Slot(str, str, bool)
    def respondConfirm(self, req_id: str, action: str, remember: bool) -> None:
        if req_id == "legacy_nfs_start":
            if action == "primary":
                self._legacy_nfs_confirmed = True
                self.heroChanged.emit()
                self.controller.start()
        elif req_id == "start_webui":
            if action == "primary":
                self._start_from_webui()
        elif req_id == "stop_and_quit":
            if action == "primary":
                self._begin_quit_sequence(quit_confirmed=True)
        elif req_id == "close_choice":
            choice = "tray" if action == "primary" else "quit" if action == "secondary" else "cancel"
            if choice in ("tray", "quit") and remember:
                updated = replace(self.controller.config, close_behavior=choice)
                try:
                    updated.save()
                    self.controller.config = updated
                except OSError:
                    pass
            if choice == "tray":
                self._minimize_to_tray()
            elif choice == "quit":
                self._begin_quit_sequence(quit_confirmed=True)

    def _quit_from_tray(self) -> None:
        self._tray_quit_requested = True
        if self.allowWindowClose():
            self.quitRequested.emit()
        elif not self._closing:
            self._tray_quit_requested = False

    # ------------------------------------------------------------------ Config / Dialog callbacks
    def _apply_new_config(self, config: Config) -> None:
        self.webui_opener.cancel()
        self._cancel_readiness_probe()
        self._webui_ready = False
        self._webui_status_note = ""
        self._legacy_nfs_confirmed = False
        self.controller.set_config(config)
        self.mobile.update_desktop(self.controller.config, self.controller.state)
        self._sync_hardware_activity()
        self._on_state_changed(self.controller.state)

    def _on_settings_saved(self, config: Config, script_changes, script_backup) -> None:
        prev = self.controller.config
        if replace(config, application_style=prev.application_style, close_behavior=prev.close_behavior) == prev:
            self.controller.config = config
        else:
            self._apply_new_config(config)
        if script_changes:
            self._append_log_output(
                "\n[ComfyUI Control] Updated launch script: "
                + config.script
                + "\n"
                + "\n".join(script_changes)
                + f"\nOriginal backup: {script_backup}\nChanges apply on the next ComfyUI start or restart.\n"
            )
        apply_application_style(config.application_style)
        self.show_toast("Settings saved", tone="success", duration_ms=2600)
        if config.comfy_dir != prev.comfy_dir and config.comfy_dir not in self._workflow_offers and not self._closing:
            self.installWorkflowsClicked()

    def _on_update_accepted(self, config: Config) -> None:
        try:
            config.save()
        except OSError as exc:
            self.show_toast("Could not save update settings", str(exc), tone="error")
            return
        self._apply_new_config(config)
        self.controller.update()

    def _on_script_created(self, config: Config, dest: str) -> None:
        self._apply_new_config(config)
        self._append_log_output(
            f"\nCreated and selected launch script: {dest}\n"
            "Uses your selected Python environment, the HIP allocator, and your selected flags.\n"
            "Use Settings to change the flag checkboxes before the next start.\n"
        )
        self.show_toast("Launch script created", dest, tone="success")

    def _on_welcome_chosen(self, choice: str) -> None:
        if choice == "existing":
            self.changeFolderClicked()
            self.settingsClicked()
        elif choice == "install":
            self.installSetupClicked()

    def _on_installation_accepted(self, config: Config) -> None:
        self._apply_new_config(config)
        self._append_log_output(f"\nComfy CLI setup complete: {config.comfy_dir}\n")
        self.settingsClicked()
        if config.comfy_dir and config.comfy_dir not in self._workflow_offers:
            self.installWorkflowsClicked()

    # ------------------------------------------------------------------ WebUI & Controller signals
    def _webui_server_state(self) -> str:
        return "unavailable" if self._closing else self.controller.state

    def _start_from_webui(self) -> bool:
        if self._closing or self.controller.state not in {"stopped", "crashed"}:
            return False
        self.controller.start()
        return self.controller.state in {"starting", "running", "restarting"}

    def _on_webui_opener_status(self, message: str) -> None:
        self._webui_status_note = message
        self.heroChanged.emit()

    def _on_webui_opener_busy(self, _busy: bool) -> None:
        self.heroChanged.emit()

    def set_webui_ready(self, ready: bool, detail: str = "") -> None:
        self._webui_ready = bool(ready)
        self._webui_status_note = detail
        self.heroChanged.emit()

    def _cancel_readiness_probe(self) -> None:
        self._probe_epoch += 1
        self._probe_timer.stop()
        reply, self._probe_reply = self._probe_reply, None
        if reply is not None:
            reply.abort()

    def _probe_readiness(self) -> None:
        if self._closing or self.controller.state != "running" or self.controller.process is None or self._webui_ready:
            return
        if self._probe_reply is not None or self._probe_attempts >= 120:
            return
        url = QUrl(self.mobile.settings.comfy_url)
        if url.scheme() not in ("http", "https") or not url.host():
            return
        url.setPath(url.path().rstrip("/") + "/system_stats")
        url.setQuery(None)
        url.setFragment(None)
        req = QNetworkRequest(url)
        req.setTransferTimeout(1500)
        req.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute, QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        self._probe_attempts += 1
        epoch = self._probe_epoch
        reply = self._probe_reply = self._probe_manager.get(req)
        reply.setReadBufferSize(65537)
        reply.finished.connect(lambda: self._on_readiness_reply(reply, epoch))

    def _on_readiness_reply(self, reply, epoch: int) -> None:
        if epoch != self._probe_epoch or self._closing:
            reply.deleteLater()
            return
        self._probe_reply = None
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        raw = bytes(reply.readAll())
        reply.deleteLater()
        if self.controller.state != "running" or self.controller.process is None:
            return
        ready = False
        if status == 200 and len(raw) <= 65536:
            try:
                data = json.loads(raw)
                ready = isinstance(data, dict) and isinstance(data.get("system"), dict) and isinstance(data.get("devices"), list)
            except (ValueError, TypeError):
                ready = False
        if ready:
            self.set_webui_ready(True)
            return
        if self._probe_attempts < 120:
            self._probe_timer.start()

    def _start_mobile(self) -> None:
        if self._closing:
            return
        try:
            settings = MobileSettings.load()
            self.webui_opener.url = QUrl(settings.comfy_url)
            self.mobile.configure(settings, self.controller.config, self.controller.state)
        except (ValueError, OSError) as exc:
            self._on_mobile_status_changed("Check mobile settings", "")
            self._append_log_output(f"\nMobile WebUI did not start: {exc}\n")

    def _on_mobile_status_changed(self, status: str, _url: str) -> None:
        self._mobile_status_text = status
        if status == "Listening":
            self._mobile_status_tone = "ready"
        elif status.startswith("Could not") or status.startswith("Not started"):
            self._mobile_status_tone = "error"
        elif status == "Starting…":
            self._mobile_status_tone = "warning"
        else:
            self._mobile_status_tone = "muted"
        self.heroChanged.emit()

    def _on_mobile_stopped(self) -> None:
        if self._closing:
            self.quitRequested.emit()

    def _on_crashed(self, entry: dict) -> None:
        self._crash_message = entry.get("summary", "")
        if not self._console_open:
            self._console_error_visible = True
        self.setConsoleOpen(True)
        self.heroChanged.emit()

    def _on_recovery(self, text: str) -> None:
        self._recovery_text = text
        self.heroChanged.emit()

    def _on_problem(self, message: str) -> None:
        if not self._console_open:
            self._console_error_visible = True
        self.setConsoleOpen(True)
        if not self._closing and self.controller.state not in {"crashed", "restarting"}:
            self.show_toast("ComfyUI Control", message, tone="error", duration_ms=4800)

    def _on_state_changed(self, state: str) -> None:
        if state != "running":
            self._webui_ready = False
            self._cancel_readiness_probe()
            self._probe_attempts = 0
        else:
            self._webui_status_note = ""
            if self.controller.process is not None and not self._webui_ready:
                self._probe_attempts = 0
                QTimer.singleShot(250, self, self._probe_readiness)
        if state == "stopped":
            self._webui_status_note = ""
            if self.performance.status == "running":
                self.performance.finish("interrupted")
        elif state in {"crashed", "restarting"} and self.performance.status == "running":
            self.performance.finish("interrupted")

        self.mobile.update_desktop(self.controller.config, state)
        self._sync_hardware_activity()
        self.heroChanged.emit()
        self.generationChanged.emit()
        if self._closing and state in {"stopped", "crashed", "restarting"} and self.controller.process is None and not self.mobile.running:
            self.quitRequested.emit()

    # ------------------------------------------------------------------ QML Properties
    @Property(str, constant=True)
    def appVersionLabel(self) -> str:
        return f"ComfyUI Control {__version__}"

    @Property(str, notify=heroChanged)
    def statusPillText(self) -> str:
        st = self.controller.state
        if st == "running" and self._webui_ready:
            return "●  Ready"
        mapping = {
            "running": "●  Process running",
            "starting": "●  Starting…",
            "stopping": "●  Stopping…",
            "updating": "●  Updating…",
            "crashed": "●  Failed",
            "restarting": "●  Restarting…",
        }
        return mapping.get(st, "●  Stopped")

    @Property(str, notify=heroChanged)
    def statusPillTone(self) -> str:
        st = self.controller.state
        if st == "running":
            return "ready" if self._webui_ready else "warning"
        if st in {"starting", "stopping", "restarting"}:
            return "warning"
        if st == "updating":
            return "accent"
        if st == "crashed":
            return "error"
        return "muted"

    @Property(str, notify=heroChanged)
    def statusActivityMode(self) -> str:
        st = self.controller.state
        if st == "updating":
            return "scan"
        if st in {"starting", "stopping", "restarting"} or (st == "running" and not self._webui_ready):
            return "pulse"
        return "solid"

    @Property(str, notify=heroChanged)
    def comfyTitle(self) -> str:
        cfg = self.controller.config
        if self.controller.state == "stopped" and cfg.comfy_dir:
            from ..config import installed_version
            ver = installed_version(cfg.directory)
            if ver:
                return f"ComfyUI - {ver}"
        return "ComfyUI"

    @Property(str, notify=heroChanged)
    def statusDetail(self) -> str:
        if self._webui_status_note:
            return self._webui_status_note
        st = self.controller.state
        url = self.mobile.settings.comfy_url
        configured = bool(self.controller.config.comfy_dir.strip()) and (self.controller.config.directory / "main.py").is_file()
        if st == "running" and self._webui_ready:
            return f"ComfyUI WebUI responding at {url}"
        if st == "running":
            return f"Process active — waiting for ComfyUI WebUI at {url}"
        if st == "starting":
            return "Launching ComfyUI process…"
        if st == "stopping":
            return "Stopping ComfyUI process…"
        if st == "updating":
            return "Updating ComfyUI installation…"
        if st == "crashed":
            return self._crash_message or "ComfyUI exited unexpectedly. Check the console below."
        if st == "restarting":
            return "Crash recovery countdown active…"
        return "Server is stopped" if configured else "Select or set up a ComfyUI installation to get started"

    @Property(str, notify=heroChanged)
    def comfyPath(self) -> str:
        return self.controller.config.comfy_dir or "No installation selected"

    @Property(str, notify=heroChanged)
    def openComfyText(self) -> str:
        return "Checking WebUI…" if self.webui_opener.busy else "Open ComfyUI"

    @Property(str, notify=heroChanged)
    def openComfyVariant(self) -> str:
        return "primary" if (self.controller.state == "running" and self._webui_ready) else "accent-outline"

    @Property(bool, notify=heroChanged)
    def openComfyBusy(self) -> bool:
        return bool(self.webui_opener.busy)

    @Property(str, notify=heroChanged)
    def startStopText(self) -> str:
        return "Stop" if self.controller.state in ("starting", "running") else "Start"

    @Property(str, notify=heroChanged)
    def startStopVariant(self) -> str:
        return "danger" if self.controller.state in ("starting", "running") else "primary"

    @Property(bool, notify=heroChanged)
    def canStartStop(self) -> bool:
        st = self.controller.state
        cfg = self.controller.config
        configured = bool(cfg.comfy_dir.strip()) and (cfg.directory / "main.py").is_file()
        return not self._closing and ((st in {"stopped", "crashed"} and configured) or st in ("starting", "running"))

    @Property(bool, notify=heroChanged)
    def canRestart(self) -> bool:
        return self.canStartStop

    @Property(bool, notify=heroChanged)
    def updating(self) -> bool:
        return self.controller.state == "updating"

    @Property(bool, notify=heroChanged)
    def canUpdate(self) -> bool:
        return self.canStartStop

    @Property(bool, notify=heroChanged)
    def canOpenFolders(self) -> bool:
        cfg = self.controller.config
        return not self._closing and bool(cfg.comfy_dir.strip()) and (cfg.directory / "main.py").is_file()

    @Property(bool, notify=heroChanged)
    def canInstallWorkflows(self) -> bool:
        return self.canOpenFolders and self.controller.state != "updating"

    @Property(bool, notify=heroChanged)
    def canSetupOrChangeFolder(self) -> bool:
        return not self._closing and self.controller.state in {"stopped", "crashed"}

    @Property(bool, notify=heroChanged)
    def canCreateScript(self) -> bool:
        return self.canSetupOrChangeFolder and self.canOpenFolders

    @Property(str, notify=heroChanged)
    def mobileStatusText(self) -> str:
        return self._mobile_status_text

    @Property(str, notify=heroChanged)
    def mobileStatusTone(self) -> str:
        return self._mobile_status_tone

    @Property(bool, notify=heroChanged)
    def hasCrashEntries(self) -> bool:
        return bool(self.controller.history.entries)

    @Property(str, notify=heroChanged)
    def legacyNfsNotice(self) -> str:
        return self.controller.config.legacy_nfs_notice

    @Property(bool, notify=heroChanged)
    def legacyNfsVisible(self) -> bool:
        return bool(self.controller.config.legacy_nfs_notice) and not self._legacy_nfs_confirmed

    @Property(bool, notify=heroChanged)
    def crashBannerVisible(self) -> bool:
        return bool(self.crashBannerText) or self.controller.state == "restarting"

    @Property(str, notify=heroChanged)
    def crashBannerText(self) -> str:
        return "\n".join(filter(None, [self._crash_message, self._recovery_text]))

    @Property(bool, notify=heroChanged)
    def cancelRecoveryVisible(self) -> bool:
        return self.controller.state == "restarting"

    @Property(bool, notify=heroChanged)
    def monitoringEnabled(self) -> bool:
        return bool(self.controller.config.monitoring_enabled)

    # Runtime Telemetry Properties
    def _primary_gpu(self) -> dict | None:
        gpus = self._metrics.get("gpus", [])
        if not gpus:
            return None
        return max(
            gpus,
            key=lambda g: (g["utilization"] if g.get("utilization") is not None else -1, g.get("vram_used") or 0),
        )

    @Property(str, notify=telemetryChanged)
    def telemetrySubtitle(self) -> str:
        primary = self._primary_gpu()
        return (primary.get("name") or "GPU detected") if primary else "GPU telemetry unavailable"

    @Property(str, notify=telemetryChanged)
    def runtimeBadgeText(self) -> str:
        if not (self.monitor_timer.isActive() or self._primary_gpu() is not None):
            return "Idle"
        if self.monitor_timer.interval() <= self._FAST_MONITOR_MS:
            return "Live · 0.5s"
        return "Live · 1s"

    @Property(str, notify=telemetryChanged)
    def runtimeBadgeTone(self) -> str:
        return "accent" if (self.monitor_timer.isActive() or self._primary_gpu() is not None) else "muted"

    @Property(bool, notify=telemetryChanged)
    def monitorExpanded(self) -> bool:
        return bool(self.controller.config.monitor_expanded)

    @Property(str, notify=telemetryChanged)
    def gpuValue(self) -> str:
        p = self._primary_gpu()
        return scalar(p.get("utilization"), "%", 0) if p else "Unavailable"

    @Property(str, notify=telemetryChanged)
    def gpuCaption(self) -> str:
        p = self._primary_gpu()
        if not p:
            return "No GPU reported"
        t = p.get("temperature")
        return f"Temp {scalar(t, ' °C')}" if t is not None else "Temp unavailable"

    @Property(float, notify=telemetryChanged)
    def gpuRatio(self) -> float:
        p = self._primary_gpu()
        util = p.get("utilization") if p else None
        return (util / 100.0) if util is not None else -1.0

    @Property(str, notify=telemetryChanged)
    def gpuTone(self) -> str:
        p = self._primary_gpu()
        util = p.get("utilization") if p else None
        return "warning" if (util is not None and util >= 95) else "accent"

    @Property(str, notify=telemetryChanged)
    def vramValue(self) -> str:
        p = self._primary_gpu()
        return memory(p.get("vram_used"), p.get("vram_total")) if p else "Unavailable"

    @Property(str, notify=telemetryChanged)
    def vramCaption(self) -> str:
        r = self.vramRatio
        if not self._primary_gpu():
            return "No VRAM telemetry"
        return f"{round(r * 100)}% allocated" if r >= 0.0 else "Capacity unavailable"

    @Property(float, notify=telemetryChanged)
    def vramRatio(self) -> float:
        p = self._primary_gpu()
        if not p:
            return -1.0
        u, tot = p.get("vram_used"), p.get("vram_total")
        return (u / tot) if (u is not None and tot) else -1.0

    @Property(str, notify=telemetryChanged)
    def vramTone(self) -> str:
        r = self.vramRatio
        if r >= 0.95:
            return "error"
        if r >= 0.85:
            return "warning"
        return "accent"

    @Property(str, notify=telemetryChanged)
    def cpuValue(self) -> str:
        return scalar(self._metrics.get("cpu"), "%", 0)

    @Property(str, notify=telemetryChanged)
    def cpuCaption(self) -> str:
        return "System utilization" if self._metrics.get("cpu") is not None else "Sampling idle or unavailable"

    @Property(float, notify=telemetryChanged)
    def cpuRatio(self) -> float:
        c = self._metrics.get("cpu")
        return (c / 100.0) if c is not None else -1.0

    @Property(str, notify=telemetryChanged)
    def cpuTone(self) -> str:
        c = self._metrics.get("cpu")
        return "warning" if (c is not None and c >= 90) else "accent"

    @Property(str, notify=telemetryChanged)
    def ramValue(self) -> str:
        return memory(self._metrics.get("ram_used"), self._metrics.get("ram_total"))

    @Property(str, notify=telemetryChanged)
    def ramCaption(self) -> str:
        r = self.ramRatio
        return f"{round(r * 100)}% used" if r >= 0.0 else "Memory telemetry unavailable"

    @Property(float, notify=telemetryChanged)
    def ramRatio(self) -> float:
        u, tot = self._metrics.get("ram_used"), self._metrics.get("ram_total")
        return (u / tot) if (u is not None and tot) else -1.0

    @Property(str, notify=telemetryChanged)
    def ramTone(self) -> str:
        r = self.ramRatio
        return "warning" if r >= 0.90 else "accent"

    @Property(str, notify=telemetryChanged)
    def processRssText(self) -> str:
        return f"ComfyUI process RSS: {memory(self._metrics.get('process_memory'))}"

    @Property(str, notify=telemetryChanged)
    def extraGpuText(self) -> str:
        gpus = self._metrics.get("gpus", [])
        return f"+{len(gpus) - 1} additional GPU" if len(gpus) > 1 else ""

    @Property(str, notify=telemetryChanged)
    def detailsHardwareText(self) -> str:
        gpus = self._metrics.get("gpus", [])
        lines = [
            f"{g['name']}: {scalar(g.get('utilization'), '%', 0)} · VRAM {memory(g.get('vram_used'), g.get('vram_total'))} · {scalar(g.get('temperature'), ' °C')}"
            for g in gpus
        ]
        lines.append(f"CPU {self.cpuValue} · RAM {self.ramValue}")
        lines.append(f"ComfyUI process-group RSS {memory(self._metrics.get('process_memory'))}")
        return "\n".join(lines)

    @Property(bool, notify=telemetryChanged)
    def detailsUtilizationVisible(self) -> bool:
        return bool([g for g in self._metrics.get("gpus", []) if g.get("utilization") is not None]) and self.monitorExpanded

    @Property(float, notify=telemetryChanged)
    def detailsUtilizationRatio(self) -> float:
        uses = [g["utilization"] for g in self._metrics.get("gpus", []) if g.get("utilization") is not None]
        return (max(uses) / 100.0) if uses else -1.0

    @Property(str, notify=generationChanged)
    def detailsTimingText(self) -> str:
        stats = self.performance.snapshot()
        return f"Current {scalar(stats.get('current'), ' s/it')} · Average {scalar(stats.get('average'), ' s/it')}"

    # Generation Properties
    @Property(str, notify=generationChanged)
    def genSourceText(self) -> str:
        stats = self.performance.snapshot()
        src = stats.get("source")
        if src == "events":
            return "Source: Live WebSocket events"
        if src == "process output":
            return "Source: Process output fallback"
        if stats["status"] == "running":
            return "Source: Queued — waiting for step telemetry"
        return "Waiting for generation run"

    @Property(str, notify=generationChanged)
    def genBadgeText(self) -> str:
        stats = self.performance.snapshot()
        has_steps = stats.get("value") is not None and bool(stats.get("total"))
        mapping = {
            "idle": "Idle",
            "running": "Generating" if has_steps else "Queued",
            "complete": "Complete",
            "failed": "Failed",
            "cancelled": "Cancelled",
            "interrupted": "Interrupted",
        }
        return mapping.get(stats["status"], stats["status"].title())

    @Property(str, notify=generationChanged)
    def genBadgeTone(self) -> str:
        stats = self.performance.snapshot()
        return {
            "idle": "muted",
            "running": "accent",
            "complete": "ready",
            "failed": "error",
            "cancelled": "warning",
            "interrupted": "warning",
        }.get(stats["status"], "muted")

    @Property(str, notify=generationChanged)
    def genActivityMode(self) -> str:
        stats = self.performance.snapshot()
        if stats["status"] != "running":
            return "solid"
        has_steps = stats.get("value") is not None and bool(stats.get("total"))
        return "scan" if has_steps else "pulse"

    @Property(str, notify=generationChanged)
    def genProgressMode(self) -> str:
        stats = self.performance.snapshot()
        if stats["status"] != "running":
            return "solid"
        has_steps = stats.get("value") is not None and bool(stats.get("total"))
        return "progress_scan" if has_steps else "indeterminate_scan"

    @Property(float, notify=generationChanged)
    def genProgressRatio(self) -> float:
        stats = self.performance.snapshot()
        val, tot = stats.get("value"), stats.get("total")
        if val is not None and tot:
            return max(0.0, min(1.0, val / tot))
        if stats["status"] == "complete":
            return 1.0
        if stats["status"] == "running":
            return -1.0
        return 0.0

    @Property(str, notify=generationChanged)
    def genProgressTone(self) -> str:
        st = self.performance.snapshot()["status"]
        if st == "complete":
            return "ready"
        if st == "failed":
            return "error"
        if st in {"cancelled", "interrupted"}:
            return "warning"
        return "accent"

    @Property(str, notify=generationChanged)
    def genStepText(self) -> str:
        stats = self.performance.snapshot()
        st = stats["status"]
        val, tot = stats.get("value"), stats.get("total")
        if val is not None and tot:
            stage = stats.get("stage") or 1
            prefix = f"Stage {stage} · " if stage > 1 else ""
            return f"{prefix}Step {int(val)} / {int(tot)}"
        if st == "running":
            return "Queued — waiting for first step"
        if st == "complete":
            return "Last generation completed"
        if st == "failed":
            return "Last generation failed"
        if st in {"cancelled", "interrupted"}:
            return f"Generation {st}"
        return "No active generation"

    @Property(str, notify=generationChanged)
    def genPercentText(self) -> str:
        stats = self.performance.snapshot()
        st = stats["status"]
        val, tot = stats.get("value"), stats.get("total")
        if val is not None and tot:
            return f"{max(0, min(100, round(100 * val / tot)))}%"
        if st == "running":
            return "Queued"
        if st == "complete":
            return "100%"
        if st == "failed":
            return "Failed"
        if st in {"cancelled", "interrupted"}:
            return st.title()
        return "Idle"

    @Property(str, notify=generationChanged)
    def speedCurrentValue(self) -> str:
        return scalar(self.performance.snapshot().get("current"), " s/it", 2)

    @Property(str, notify=generationChanged)
    def speedCurrentCaption(self) -> str:
        return "Observed step pace" if self.performance.snapshot().get("current") is not None else "Waiting for steps"

    @Property(str, notify=generationChanged)
    def speedAvgValue(self) -> str:
        s = self.performance.snapshot()
        return scalar(s.get("average") if s.get("average") is not None else s.get("last_average"), " s/it", 2)

    @Property(str, notify=generationChanged)
    def speedAvgCaption(self) -> str:
        s = self.performance.snapshot()
        if s.get("average") is not None:
            return "Current run average"
        return "Last completed run" if s.get("last_average") is not None else "No completed samples"

    @Property(str, notify=generationChanged)
    def elapsedValue(self) -> str:
        return format_duration(self.performance.snapshot().get("elapsed"))

    @Property(str, notify=generationChanged)
    def elapsedCaption(self) -> str:
        return "Run duration" if self.performance.snapshot().get("elapsed") is not None else "Start time unknown"

    @Property(str, notify=generationChanged)
    def remainingValue(self) -> str:
        return format_duration(self.performance.snapshot().get("remaining"))

    @Property(str, notify=generationChanged)
    def remainingCaption(self) -> str:
        s = self.performance.snapshot()
        if s.get("remaining") is not None:
            return "Estimated stage ETA"
        return "Completed" if s["status"] == "complete" else "ETA unavailable"

    # Console Properties
    @Property(bool, notify=consoleChanged)
    def consoleOpen(self) -> bool:
        return self._console_open

    @Property(str, notify=consoleChanged)
    def logText(self) -> str:
        return self._log_text

    @Property(str, notify=consoleChanged)
    def logSummaryText(self) -> str:
        return f"{len(self._log_lines)} lines"

    @Property(bool, notify=consoleChanged)
    def consoleErrorVisible(self) -> bool:
        return self._console_error_visible

    @Property(str, notify=copyStateChanged)
    def copyButtonText(self) -> str:
        return self._copy_button_text
