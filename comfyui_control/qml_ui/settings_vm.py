"""Thin QObject ViewModel backing SettingsWindow.qml using real Config & LaunchFlags."""
from __future__ import annotations

from dataclasses import replace
import shutil

from PySide6.QtCore import Property, QObject, QProcess, Signal, Slot
from PySide6.QtWidgets import QFileDialog, QStyleFactory

from ..config import OutputScriptError, expand
from ..launch_script import prepare_script_update
from ..script_flags import inspect_script
from .flags_vm import LaunchFlagsViewModel

_CLOSE_CHOICES = ("ask", "tray", "quit")


class SettingsViewModel(LaunchFlagsViewModel):
    """Bridges existing Config validation/persistence to SettingsWindow.qml."""

    windowChanged = Signal()
    saved = Signal(object, object, object)  # (Config, script_changes, script_backup)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent=parent)
        self._open = False
        self._launch_locked = False
        self._original_config = None

        self._style_keys: list[str] = [""]
        self._style_labels: list[str] = ["System default"]
        self._style_index = 0
        self._close_index = 0

        self._comfy_dir = ""
        self._python_path = ""
        self._mode = "python"
        self._script_path = ""
        self._output_dir = ""
        self._models_dir = ""
        self._comfy_cli = ""
        self._monitoring_enabled = True
        self._auto_restart = True
        self._restart_limit = 3
        self._restart_backoff = 2
        self._flags_expanded = False
        self._error_message = ""

    def open_for_config(self, config, *, launch_locked: bool) -> None:
        self._original_config = config
        self._launch_locked = bool(launch_locked)

        keys = [""] + sorted(QStyleFactory.keys(), key=str.casefold)
        labels = ["System default"] + sorted(QStyleFactory.keys(), key=str.casefold)
        idx = next(
            (i for i, k in enumerate(keys) if k.casefold() == config.application_style.casefold()),
            -1,
        )
        if idx < 0 and config.application_style:
            keys.append(config.application_style)
            labels.append(f"{config.application_style} (unavailable)")
            idx = len(keys) - 1
        self._style_keys = keys
        self._style_labels = labels
        self._style_index = max(0, idx)
        self._close_index = _CLOSE_CHOICES.index(config.close_behavior) if config.close_behavior in _CLOSE_CHOICES else 0

        self._comfy_dir = config.comfy_dir
        self._python_path = config.python
        self._mode = "script" if config.mode == "script" else "python"
        self._script_path = config.script
        self._output_dir = config.output_dir
        self._models_dir = config.models_dir
        self._comfy_cli = config.comfy_cli
        self._monitoring_enabled = bool(config.monitoring_enabled)
        self._auto_restart = bool(config.auto_restart)
        self._restart_limit = int(config.restart_limit)
        self._restart_backoff = int(config.restart_backoff)
        self._flags_expanded = False
        self._error_message = ""

        self.load(config.directory, config.arguments, script_mode=(self._mode == "script"))
        self._refresh_script_inspection()
        self._open = True
        self.windowChanged.emit()

    def _refresh_script_inspection(self) -> None:
        script_mode = self._mode == "script"
        args_str = self.argument_string(validate=False)
        self.load(expand(self._comfy_dir), args_str, script_mode=script_mode)
        managed = (
            self._original_config is not None
            and script_mode
            and self._original_config.managed_script
            and self._script_path.strip() == self._original_config.script
        )
        inspection = None
        if script_mode and not managed and self._script_path.strip():
            inspection = inspect_script(expand(self._script_path))
            self.show_script_arguments(inspection.arguments)

        note = (
            "Checkbox selections replace the default flags when the app starts this generated script. "
            "Uncheck a flag to remove it on the next start."
            if managed
            else 'Checked, locked options are read from the script; change them with "Edit script file". '
            'App-added arguments remain editable and require the script to forward "$@".'
            if script_mode
            else "Arguments are passed directly to main.py. They are saved here and take effect on the next start."
        )
        if inspection and inspection.message:
            note = note + "\n" + inspection.message
        self.set_note_text(note)

    @Slot()
    def cancel(self) -> None:
        if self._open:
            self._open = False
            self._error_message = ""
            self.windowChanged.emit()

    @Slot()
    def save(self) -> None:
        if self._original_config is None:
            return
        self._error_message = ""
        selected_style = self._style_keys[self._style_index] if 0 <= self._style_index < len(self._style_keys) else ""
        close_behavior = _CLOSE_CHOICES[self._close_index] if 0 <= self._close_index < len(_CLOSE_CHOICES) else "ask"

        if self._launch_locked:
            config = replace(self._original_config, application_style=selected_style, close_behavior=close_behavior)
            try:
                config.save()
            except OSError as exc:
                self._error_message = str(exc)
                self.windowChanged.emit()
                return
            self._open = False
            self.windowChanged.emit()
            self.saved.emit(config, [], None)
            return

        try:
            arguments = self.argument_string(validate=True)
        except ValueError as exc:
            self._error_message = str(exc)
            self.windowChanged.emit()
            return

        config = replace(
            self._original_config,
            comfy_dir=self._comfy_dir.strip(),
            python=self._python_path.strip(),
            mode=self._mode,
            script=self._script_path.strip(),
            arguments=arguments,
            output_dir=self._output_dir.strip(),
            models_dir=self._models_dir.strip(),
            update_method="cli",
            comfy_cli=self._comfy_cli.strip(),
            managed_script=(
                self._original_config.managed_script
                and self._mode == "script"
                and self._script_path.strip() == self._original_config.script
            ),
            monitoring_enabled=self._monitoring_enabled,
            auto_restart=self._auto_restart,
            restart_limit=self._restart_limit,
            restart_backoff=self._restart_backoff,
            application_style=selected_style,
            close_behavior=close_behavior,
            legacy_nfs_notice="",
            legacy_nfs_output_path="",
        )

        update, pending, applied, backup = None, None, False, None
        try:
            try:
                config.validate()
            except OutputScriptError as exc:
                pending = exc
            if config.routes_output and config.mode == "script" and not config.managed_script:
                try:
                    update = prepare_script_update(expand(config.script))
                except (ValueError, OSError, UnicodeError) as exc:
                    if pending is None:
                        raise ValueError("Could not safely update the launch script: " + str(exc)) from exc
                    raise ValueError(f"{pending.summary}: {exc}") from exc
                else:
                    pending = None
            if update:
                backup = update.apply()
                applied = True
            if pending is None:
                config.validate()
            config.save()
        except (ValueError, OSError) as exc:
            message = str(exc)
            if applied and update is not None:
                try:
                    update.rollback()
                    message += "\nThe launch-script update was rolled back because settings could not be saved."
                except (ValueError, OSError) as rollback_error:
                    message += f"\nThe script update could not be rolled back: {rollback_error}"
            self._error_message = message
            self.windowChanged.emit()
            return

        changes = update.changes if update else []
        self._open = False
        self.windowChanged.emit()
        self.saved.emit(config, changes, backup)

    # Native system pickers (intentionally left native per spec)
    @Slot()
    def browseComfyDir(self) -> None:
        start = str(expand(self._comfy_dir))
        path = QFileDialog.getExistingDirectory(None, "Choose folder", start)
        if path:
            self.setComfyDir(path)

    @Slot()
    def browsePython(self) -> None:
        start = str(expand(self._python_path or self._comfy_dir))
        path, _ = QFileDialog.getOpenFileName(
            None, "Choose Python executable", start, "All files (*)",
            options=QFileDialog.Option.DontResolveSymlinks,
        )
        if path:
            self.setPythonPath(path)

    @Slot()
    def browseScript(self) -> None:
        start = str(expand(self._script_path or self._comfy_dir))
        path, _ = QFileDialog.getOpenFileName(
            None, "Choose launch script", start, "Shell scripts (*.sh);;All files (*)",
            options=QFileDialog.Option.DontResolveSymlinks,
        )
        if path:
            self.setScriptPath(path)
            self.setFlagsExpanded(True)

    @Slot()
    def browseOutputDir(self) -> None:
        start = str(expand(self._output_dir or self._comfy_dir))
        path = QFileDialog.getExistingDirectory(None, "Choose Output folder", start)
        if path:
            self.setOutputDir(path)

    @Slot()
    def browseModelsDir(self) -> None:
        start = str(expand(self._models_dir or self._comfy_dir))
        path = QFileDialog.getExistingDirectory(None, "Choose Models folder", start)
        if path:
            self.setModelsDir(path)

    @Slot()
    def browseComfyCli(self) -> None:
        start = str(expand(self._comfy_cli or self._comfy_dir))
        path, _ = QFileDialog.getOpenFileName(
            None, "Choose Comfy CLI executable", start, "All files (*)",
            options=QFileDialog.Option.DontResolveSymlinks,
        )
        if path:
            self.setComfyCli(path)

    @Slot()
    def editScriptFile(self) -> None:
        path = expand(self._script_path)
        if not self._script_path.strip() or not path.is_file():
            self._error_message = "Choose an existing launch script first."
            self.windowChanged.emit()
            return
        editor = shutil.which("kwrite") or shutil.which("kate")
        if not editor:
            self._error_message = f"Open {path} in your text editor, or install KWrite or Kate."
            self.windowChanged.emit()
            return
        ok, _ = QProcess.startDetached(editor, [str(path)])
        if not ok:
            self._error_message = "Could not open the launch script in the text editor."
            self.windowChanged.emit()

    # Window & Form Properties
    @Property(bool, notify=windowChanged)
    def open(self) -> bool:
        return self._open

    @Property(bool, notify=windowChanged)
    def launchLocked(self) -> bool:
        return self._launch_locked

    @Property(str, notify=windowChanged)
    def launchLockMessage(self) -> str:
        if not self._launch_locked:
            return ""
        return "Stop ComfyUI to change launch settings." if self._comfy_dir else "Select a ComfyUI installation to change launch settings."

    @Property("QStringList", notify=windowChanged)
    def styleLabels(self) -> list[str]:
        return list(self._style_labels)

    @Property(int, notify=windowChanged)
    def styleIndex(self) -> int:
        return self._style_index

    @Slot(int)
    def setStyleIndex(self, idx: int) -> None:
        if 0 <= idx < len(self._style_keys) and idx != self._style_index:
            self._style_index = idx
            self.windowChanged.emit()

    @Property(int, notify=windowChanged)
    def closeBehaviorIndex(self) -> int:
        return self._close_index

    @Slot(int)
    def setCloseBehaviorIndex(self, idx: int) -> None:
        if 0 <= idx < len(_CLOSE_CHOICES) and idx != self._close_index:
            self._close_index = idx
            self.windowChanged.emit()

    @Property(str, notify=windowChanged)
    def comfyDir(self) -> str:
        return self._comfy_dir

    @Slot(str)
    def setComfyDir(self, value: str) -> None:
        if value != self._comfy_dir:
            self._comfy_dir = value
            self._refresh_script_inspection()
            self.windowChanged.emit()

    @Property(str, notify=windowChanged)
    def pythonPath(self) -> str:
        return self._python_path

    @Slot(str)
    def setPythonPath(self, value: str) -> None:
        if value != self._python_path:
            self._python_path = value
            self.windowChanged.emit()

    @Property(int, notify=windowChanged)
    def modeIndex(self) -> int:
        return 1 if self._mode == "script" else 0

    @Slot(int)
    def setModeIndex(self, idx: int) -> None:
        next_mode = "script" if idx == 1 else "python"
        if next_mode != self._mode:
            self._mode = next_mode
            self._refresh_script_inspection()
            self.windowChanged.emit()

    @Property(str, notify=windowChanged)
    def scriptPath(self) -> str:
        return self._script_path

    @Slot(str)
    def setScriptPath(self, value: str) -> None:
        if value != self._script_path:
            self._script_path = value
            self._refresh_script_inspection()
            self.windowChanged.emit()

    @Property(bool, notify=windowChanged)
    def flagsExpanded(self) -> bool:
        return self._flags_expanded

    @Slot(bool)
    def setFlagsExpanded(self, expanded: bool) -> None:
        expanded = bool(expanded)
        if expanded != self._flags_expanded:
            if expanded:
                self._refresh_script_inspection()
            self._flags_expanded = expanded
            self.windowChanged.emit()

    @Property(str, notify=windowChanged)
    def flagsToggleLabel(self) -> str:
        script_mode = self._mode == "script"
        managed = (
            self._original_config is not None
            and script_mode
            and self._original_config.managed_script
            and self._script_path.strip() == self._original_config.script
        )
        if managed:
            return "Edit script flags"
        return "Script flags and additional arguments" if script_mode else "Edit launch flags"

    @Property(str, notify=windowChanged)
    def outputDir(self) -> str:
        return self._output_dir

    @Slot(str)
    def setOutputDir(self, value: str) -> None:
        if value != self._output_dir:
            self._output_dir = value
            self.windowChanged.emit()

    @Property(str, notify=windowChanged)
    def modelsDir(self) -> str:
        return self._models_dir

    @Slot(str)
    def setModelsDir(self, value: str) -> None:
        if value != self._models_dir:
            self._models_dir = value
            self.windowChanged.emit()

    @Property(str, notify=windowChanged)
    def comfyCli(self) -> str:
        return self._comfy_cli

    @Slot(str)
    def setComfyCli(self, value: str) -> None:
        if value != self._comfy_cli:
            self._comfy_cli = value
            self.windowChanged.emit()

    @Property(bool, notify=windowChanged)
    def monitoringEnabled(self) -> bool:
        return self._monitoring_enabled

    @Slot(bool)
    def setMonitoringEnabled(self, value: bool) -> None:
        value = bool(value)
        if value != self._monitoring_enabled:
            self._monitoring_enabled = value
            self.windowChanged.emit()

    @Property(bool, notify=windowChanged)
    def autoRestart(self) -> bool:
        return self._auto_restart

    @Slot(bool)
    def setAutoRestart(self, value: bool) -> None:
        value = bool(value)
        if value != self._auto_restart:
            self._auto_restart = value
            self.windowChanged.emit()

    @Property(int, notify=windowChanged)
    def restartLimit(self) -> int:
        return self._restart_limit

    @Slot(int)
    def setRestartLimit(self, value: int) -> None:
        clamped = max(1, min(20, int(value)))
        if clamped != self._restart_limit:
            self._restart_limit = clamped
            self.windowChanged.emit()

    @Property(int, notify=windowChanged)
    def restartBackoff(self) -> int:
        return self._restart_backoff

    @Slot(int)
    def setRestartBackoff(self, value: int) -> None:
        clamped = max(1, min(60, int(value)))
        if clamped != self._restart_backoff:
            self._restart_backoff = clamped
            self.windowChanged.emit()

    @Property(str, notify=windowChanged)
    def errorMessage(self) -> str:
        return self._error_message
