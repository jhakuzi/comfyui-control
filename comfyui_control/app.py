"""Native Qt Widgets interface for MDR Render (ComfyUI Control)."""
from dataclasses import replace
import json
from pathlib import Path
import re
import shlex
import shutil
import sys

from PySide6.QtCore import QCoreApplication, QEvent, QLockFile, QProcess, QTimer, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon, QKeySequence, QShortcut, QTextCursor
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
    QMenu, QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QStyleFactory, QSystemTrayIcon, QToolButton, QVBoxLayout, QWidget,
)

from .config import Config, OutputScriptError, config_path, expand, installed_version
from .controller import Controller
from .launch_script import create_launch_script, prepare_script_update
from .mdr_motion import (
    ActivityButton, COLLAPSE_MS, CollapsibleContainer, DockRevealHelper, MdrToastHost, StatusPill,
    install_combo_motion, install_popup_motion, sync_window_motion_widgets,
)
from .mdr_theme import (
    apply_mdr_theme, heading_font, make_card, make_dialog_header, make_divider,
    mono_font, style_dialog_buttons,
)
from .script_flags import inspect_script
from .flag_widgets import LaunchFlags, LaunchScriptDialog
from .setup import InstallDialog, WelcomeDialog
from .update_widgets import UpdateDialog
from .window_chrome import FramelessWindowChrome, MdrTitleBar, MdrWindowFrame
from .workflow_webui import WorkflowWebUI
from .workflow_widgets import WorkflowInstallDialog
from . import __version__
from .mobile.runtime import MobileRuntime
from .mobile.settings import MobileSettings
from .mobile_widgets import MobileDialog
from .monitor_widgets import MonitorPanel
from .recovery_widgets import RecoverySettings, CrashDialog


def application_icon():
    icon = QIcon(str(Path(__file__).with_name("assets") / "comfyui-control.png"))
    return icon if not icon.isNull() else QIcon.fromTheme("utilities-terminal")


def apply_application_style(name):
    """Keep Qt's startup style as the platform default; never load plugin paths."""
    app = QApplication.instance()
    default = app.property("comfyuiDefaultStyle")
    if default is None:
        default = app.style().objectName()
        app.setProperty("comfyuiDefaultStyle", default)
    available = {key.casefold(): key for key in QStyleFactory.keys()}
    requested = available.get(name.casefold()) if name else default
    found = requested is not None
    requested = requested or default
    if app.style().objectName().casefold() != requested.casefold():
        style = QStyleFactory.create(requested)
        if style is None:
            return False
        app.setStyle(style)
    return found


def _set_prop(widget: QWidget, name: str, value: str) -> None:
    if widget.property(name) != value:
        widget.setProperty(name, value)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


def _divider(parent=None) -> QFrame:
    line = QFrame(parent)
    line.setProperty("divider", "true")
    line.setFixedHeight(1)
    return line


class SettingsDialog(QDialog):
    def __init__(self, config, parent=None, *, launch_locked=False):
        super().__init__(parent)
        self.setObjectName("MdrSettingsDialog")
        self.setWindowTitle("Settings")
        available = self.screen().availableGeometry()
        self.resize(min(820, max(400, available.width() - 60)), min(740, max(350, available.height() - 80)))
        self.setMinimumSize(460, 380)
        self.original_config = config
        self.result_config = None
        self.script_changes = ()
        self.script_backup = None
        self.launch_locked = launch_locked

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.window_frame = MdrWindowFrame(self)
        outer.addWidget(self.window_frame)
        frame_root = self.window_frame.root_layout()

        self.title_bar = MdrTitleBar(
            self,
            parent=self.window_frame,
            title="Settings",
            subtitle="MDR Render",
            show_mark=True,
            show_minimize=False,
            show_maximize=False,
            show_close=True,
        )
        self.window_frame.set_title_bar(self.title_bar)
        self.window_chrome = FramelessWindowChrome(self, self.title_bar, frame_widget=self.window_frame)
        apply_mdr_theme(self)
        frame_root.addWidget(self.title_bar)

        self.settings_scroll = QScrollArea(self.window_frame)
        self.settings_scroll.setObjectName("MdrSettingsScroll")
        self.settings_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.settings_scroll.setWidgetResizable(True)

        scroll_root = QWidget(self.settings_scroll)
        scroll_root.setObjectName("MdrSettingsScrollContent")
        scroll_layout = QVBoxLayout(scroll_root)
        scroll_layout.setContentsMargins(16, 16, 12, 20)
        scroll_layout.setSpacing(12)

        subtitle = QLabel("Application preferences and ComfyUI launch configuration.", scroll_root)
        subtitle.setProperty("role", "muted")
        subtitle.setWordWrap(True)
        scroll_layout.addWidget(subtitle)

        app_card, app_card_layout = make_card(scroll_root, margins=(16, 12, 16, 12), spacing=8)
        app_heading = QLabel("Application", app_card)
        app_heading.setProperty("role", "section-title")
        app_heading.setFont(heading_font(12))
        app_card_layout.addWidget(app_heading)
        app_card_layout.addWidget(make_divider(app_card))

        appearance = QFormLayout()
        appearance.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        appearance.setHorizontalSpacing(14)
        appearance.setVerticalSpacing(8)
        self.application_style = QComboBox()
        self.application_style.addItem("System default", "")
        for key in sorted(QStyleFactory.keys(), key=str.casefold):
            self.application_style.addItem(key, key)
        selected = next((index for index in range(self.application_style.count())
                         if self.application_style.itemData(index).casefold() == config.application_style.casefold()), -1)
        if selected < 0:
            self.application_style.addItem(f"{config.application_style} (unavailable)", config.application_style)
            selected = self.application_style.count() - 1
            self.application_style.model().item(selected).setEnabled(False)
        self.application_style.setCurrentIndex(selected)
        appearance.addRow("Application style", self.application_style)
        self.close_behavior = QComboBox()
        for label, value in (('Ask me', 'ask'), ('Keep running in tray', 'tray'), ('Quit application', 'quit')):
            self.close_behavior.addItem(label, value)
        self.close_behavior.setCurrentIndex(self.close_behavior.findData(config.close_behavior))
        self.close_behavior.setToolTip('Choose what the window’s X button does. Keep in tray leaves ComfyUI and the Mobile WebUI running. Quit stops both and cancels active updates.')
        appearance.addRow('Close button action', self.close_behavior)
        app_card_layout.addLayout(appearance)
        scroll_layout.addWidget(app_card)

        if launch_locked:
            banner, banner_layout = make_card(scroll_root, panel="banner-warning", margins=(14, 10, 14, 10), spacing=4)
            note = QLabel("Stop ComfyUI to change launch settings." if config.comfy_dir else "Select a ComfyUI installation to change launch settings.", banner)
            note.setProperty("role", "secondary")
            note.setWordWrap(True)
            banner_layout.addWidget(note)
            scroll_layout.addWidget(banner)

        self.launch_contents = QWidget(scroll_root)
        contents_layout = QVBoxLayout(self.launch_contents)
        contents_layout.setContentsMargins(0, 0, 0, 0)
        contents_layout.setSpacing(12)

        # --- Launch card ---
        launch_card, launch_card_layout = make_card(self.launch_contents, margins=(16, 12, 16, 12), spacing=10)
        launch_heading = QLabel("Launch", launch_card)
        launch_heading.setProperty("role", "section-title")
        launch_heading.setFont(heading_font(12))
        launch_card_layout.addWidget(launch_heading)
        launch_card_layout.addWidget(make_divider(launch_card))

        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(8)
        self.folder = QLineEdit(config.comfy_dir)
        self.python = QLineEdit(config.python)
        self.python.setPlaceholderText("Environment folder, bin/python, or blank for auto-detection")
        self.script = QLineEdit(config.script)
        self.mode = QComboBox()
        self.mode.addItem("Python — launch main.py", "python")
        self.mode.addItem("Existing Bash launch script", "script")
        self.mode.setCurrentIndex(1 if config.mode == "script" else 0)
        self.launch_options = LaunchFlags(config.directory, config.arguments)
        self.arguments = self.launch_options.extra_arguments
        self.output_dir = QLineEdit(config.output_dir)
        self.output_dir.setPlaceholderText("Default: ComfyUI/output")
        self.output_dir.setToolTip('ComfyUI will save to this folder on the next start or restart. Simple launch scripts are updated automatically with a backup when you save.')
        self.models_dir = QLineEdit(config.models_dir)
        self.models_dir.setPlaceholderText("Default: ComfyUI/models")
        form.addRow("ComfyUI folder", self._path_row(self.folder, directory=True))
        form.addRow("Launch method", self.mode)
        form.addRow("ComfyUI Python", self._path_row(self.python))
        form.addRow("Launch script", self._path_row(self.script, scripts=True))
        self.flags_toggle = QToolButton()
        self.flags_toggle.setCheckable(True)
        self.flags_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.flags_toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.flags_toggle.toggled.connect(self._toggle_flags)
        form.addRow(self.flags_toggle)

        self.flags_contents = QFrame()
        self.flags_contents.setProperty("panel", "tile")
        flags_layout = QVBoxLayout(self.flags_contents)
        flags_layout.setContentsMargins(12, 10, 12, 10)
        flags_layout.setSpacing(8)
        flags_layout.addWidget(self.launch_options)
        self.note = QLabel()
        self.note.setProperty("role", "muted")
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        self.note.setWordWrap(True)
        flags_layout.addWidget(self.note)
        self.flags_collapsible = CollapsibleContainer(self.flags_contents, self.launch_contents)
        form.addRow(self.flags_collapsible)

        self.edit_script = QPushButton("Edit script file")
        self.edit_script.setProperty("variant", "accent-outline")
        self.edit_script.clicked.connect(self._edit_script)
        form.addRow(self.edit_script)
        launch_card_layout.addLayout(form)
        contents_layout.addWidget(launch_card)

        # --- Folders & Storage card ---
        storage_card, storage_card_layout = make_card(self.launch_contents, margins=(16, 12, 16, 12), spacing=10)
        storage_heading = QLabel("Folders & Storage", storage_card)
        storage_heading.setProperty("role", "section-title")
        storage_heading.setFont(heading_font(12))
        storage_card_layout.addWidget(storage_heading)
        storage_card_layout.addWidget(make_divider(storage_card))

        storage_form = QFormLayout()
        storage_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        storage_form.setHorizontalSpacing(14)
        storage_form.setVerticalSpacing(8)
        self.output_row = self._path_row(self.output_dir, directory=True)
        storage_form.addRow("Output folder", self.output_row)
        storage_form.addRow("Models folder", self._path_row(self.models_dir, directory=True))
        storage_card_layout.addLayout(storage_form)
        storage_note = QLabel("Local folders and already-mounted network paths are supported directly.", storage_card)
        storage_note.setProperty("role", "muted")
        storage_note.setWordWrap(True)
        storage_card_layout.addWidget(storage_note)
        contents_layout.addWidget(storage_card)

        # --- Updates card ---
        updates_card, updates_card_layout = make_card(self.launch_contents, margins=(16, 12, 16, 12), spacing=10)
        updates_heading = QLabel("Updates", updates_card)
        updates_heading.setProperty("role", "section-title")
        updates_heading.setFont(heading_font(12))
        updates_card_layout.addWidget(updates_heading)
        updates_card_layout.addWidget(make_divider(updates_card))

        updates_form = QFormLayout()
        updates_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        updates_form.setHorizontalSpacing(14)
        updates_form.setVerticalSpacing(8)
        self.comfy_cli = QLineEdit(config.comfy_cli)
        self.comfy_cli.setPlaceholderText("Auto: ComfyUI environment's comfy, then PATH")
        updates_form.addRow("Comfy CLI executable", self._path_row(self.comfy_cli, title="Choose Comfy CLI executable"))
        updates_card_layout.addLayout(updates_form)

        update_note = QLabel("Updates run comfy update inside the selected ComfyUI environment, auto-detecting comfy there before falling back to PATH. Custom nodes are not updated.")
        update_note.setProperty("role", "muted")
        update_note.setWordWrap(True)
        updates_card_layout.addWidget(update_note)
        contents_layout.addWidget(updates_card)

        # --- Monitoring & Crash Recovery card ---
        monitoring_card, monitoring_card_layout = make_card(self.launch_contents, margins=(16, 12, 16, 12), spacing=10)
        monitoring_heading = QLabel("Monitoring & Crash Recovery", monitoring_card)
        monitoring_heading.setProperty("role", "section-title")
        monitoring_heading.setFont(heading_font(12))
        monitoring_card_layout.addWidget(monitoring_heading)
        monitoring_card_layout.addWidget(make_divider(monitoring_card))

        self.monitoring = QCheckBox('Show system and generation monitoring')
        self.monitoring.setChecked(config.monitoring_enabled)
        monitoring_card_layout.addWidget(self.monitoring)
        self.recovery_settings = RecoverySettings(config)
        monitoring_card_layout.addWidget(self.recovery_settings)
        contents_layout.addWidget(monitoring_card)
        contents_layout.addStretch(1)

        self.launch_contents.setEnabled(not launch_locked)
        scroll_layout.addWidget(self.launch_contents)
        scroll_layout.addStretch(1)
        self.settings_scroll.setWidget(scroll_root)
        frame_root.addWidget(self.settings_scroll, 1)
        frame_root.addWidget(make_divider(self.window_frame))

        footer = QWidget(self.window_frame)
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(16, 10, 16, 14)
        footer_layout.setSpacing(0)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        style_dialog_buttons(buttons, primary=QDialogButtonBox.StandardButton.Save)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        footer_layout.addWidget(buttons)
        frame_root.addWidget(footer)
        self.mode.currentIndexChanged.connect(self._mode_changed)
        self.script.textChanged.connect(self._mode_changed)
        self._mode_changed()
        install_combo_motion(self)

    def _toggle_flags(self, expanded):
        if expanded:
            self._mode_changed()  # Re-read a script that may have been edited externally.
        self.flags_collapsible.set_expanded(expanded)
        self.flags_toggle.setArrowType(Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)

    def _path_row(self, field, directory=False, scripts=False, title=None):
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(field)
        button = QPushButton("Browse")
        button.clicked.connect(lambda: self._browse(field, directory, scripts, title))
        layout.addWidget(button)
        return row

    def _browse(self, field, directory, scripts, title=None):
        start = str(expand(field.text() or self.folder.text()))
        if directory:
            path = QFileDialog.getExistingDirectory(self, "Choose folder", start)
        else:
            path, _ = QFileDialog.getOpenFileName(self, title or ("Choose launch script" if scripts else "Choose Python executable"), start, "Shell scripts (*.sh);;All files (*)" if scripts else "All files (*)", options=QFileDialog.Option.DontResolveSymlinks)
        if path:
            field.setText(path)
            if scripts:
                self.flags_toggle.setChecked(True)

    def _mode_changed(self):
        script_mode = self.mode.currentData() == "script"
        self.script.parentWidget().setEnabled(script_mode)
        self.edit_script.setEnabled(script_mode)
        managed = script_mode and self.original_config.managed_script and self.script.text().strip() == self.original_config.script
        self.flags_toggle.setText("Edit script flags" if managed else "Script flags and additional arguments" if script_mode else "Edit launch flags")
        arguments = self.launch_options.argument_string(validate=False)
        previous = self.launch_options
        self.launch_options = LaunchFlags(expand(self.folder.text()), arguments)
        self.flags_contents.layout().replaceWidget(previous, self.launch_options)
        previous.hide()
        previous.deleteLater()
        self.arguments = self.launch_options.extra_arguments
        inspection = None
        if script_mode and not managed and self.script.text().strip():
            inspection = inspect_script(expand(self.script.text()))
            self.launch_options.show_script_arguments(inspection.arguments)
        self.note.setText(
            'Checkbox selections replace the default flags when the app starts this generated script. '
            'Uncheck a flag to remove it on the next start.'
            if managed else
            'Checked, locked options are read from the script; change them with “Edit script file”. '
            'App-added arguments remain editable and require the script to forward "$@".'
            if script_mode else
            "Arguments are passed directly to main.py. They are saved here and take effect on the next start."
        )
        if inspection and inspection.message:
            self.note.setText(self.note.text() + "\n" + inspection.message)

    def _edit_script(self):
        path = expand(self.script.text())
        if not self.script.text().strip() or not path.is_file():
            QMessageBox.warning(self, "Select a script", "Choose an existing launch script first.")
            return
        editor = shutil.which("kwrite") or shutil.which("kate")
        if not editor:
            QMessageBox.information(self, "Text editor unavailable", f"Open {path} in your text editor, or install KWrite or Kate.")
            return
        ok, _ = QProcess.startDetached(editor, [str(path)])
        if not ok:
            QMessageBox.warning(self, "Editor unavailable", "Could not open the launch script in the text editor.")

    def _save(self):
        if self.launch_locked:
            config = replace(self.original_config, application_style=self.application_style.currentData(),
                             close_behavior=self.close_behavior.currentData())
            try:
                config.save()
            except OSError as exc:
                QMessageBox.warning(self, "Could not save settings", str(exc))
                return
            self.result_config = config
            self.accept()
            return
        try:
            arguments = self.launch_options.argument_string()
        except ValueError as exc:
            QMessageBox.warning(self, "Check launch flags", str(exc))
            return
        config = replace(self.original_config,
            comfy_dir=self.folder.text().strip(), python=self.python.text().strip(),
            mode=self.mode.currentData(), script=self.script.text().strip(),
            arguments=arguments,
            output_dir=self.output_dir.text().strip(), models_dir=self.models_dir.text().strip(),
            update_method="cli", comfy_cli=self.comfy_cli.text().strip(),
            managed_script=(self.original_config.managed_script and
                            self.mode.currentData() == "script" and
                            self.script.text().strip() == self.original_config.script),
            monitoring_enabled=self.monitoring.isChecked(),
            auto_restart=self.recovery_settings.enabled.isChecked(),
            restart_limit=self.recovery_settings.limit.value(),
            restart_backoff=self.recovery_settings.backoff.value(),
            application_style=self.application_style.currentData(),
            close_behavior=self.close_behavior.currentData(),
            legacy_nfs_notice="",
            legacy_nfs_output_path="",
        )
        update, pending, applied = None, None, False
        try:
            try:
                config.validate()
            except OutputScriptError as exc:
                pending = exc
            if config.routes_output and config.mode == 'script' and not config.managed_script:
                try:
                    update = prepare_script_update(expand(config.script))
                except (ValueError, OSError, UnicodeError) as exc:
                    if pending is None:
                        raise ValueError('Could not safely update the launch script: ' + str(exc)) from exc
                    if not self._output_script_problem(config, pending, str(exc)):
                        return
                else:
                    pending = None
            if update:
                self.script_backup = update.apply()
                applied = True
            if pending is None:
                config.validate()
            config.save()
        except (ValueError, OSError) as exc:
            message = str(exc)
            if applied:
                try:
                    update.rollback()
                    message += '\n\nThe launch-script update was rolled back because settings could not be saved.'
                except (ValueError, OSError) as rollback_error:
                    message += '\n\nThe script update could not be rolled back: ' + str(rollback_error)
                message += '\nOriginal script backup: ' + str(self.script_backup)
                self.script_backup = None
            QMessageBox.warning(self, "Could not save configuration", message)
            return
        if update:
            self.script_changes = update.changes
        self.result_config = config
        self.accept()

    def _output_script_problem(self, config, problem, edit_error):
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle('Launch script needs an update')
        box.setText(problem.summary)
        explanation = 'You can save these settings, but fix the script before starting ComfyUI with the selected output folder.'
        box.setInformativeText('Automatic update was not possible: ' + edit_error + '\n\n' + explanation)
        box.setDetailedText(str(problem) + '\n\nFor a simple launch, append "$@" after your existing flags, '
                            'for example: exec python main.py "$@". Keep your current Python path, environment setup and flags. '
                            'For a multiline command, add a backslash before the newline preceding "$@". '
                            'Alternatively, use Create launch script or select Python — launch main.py in Settings.')
        save = box.addButton('Save settings', QMessageBox.ButtonRole.AcceptRole)
        edit = box.addButton('Edit script file', QMessageBox.ButtonRole.ActionRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(cancel)
        box.exec()
        clicked = box.clickedButton()
        box.deleteLater()
        if clicked == edit:
            self._edit_script()
        return clicked == save


class LogView(QPlainTextEdit):
    """Stream text incrementally, removing ANSI sequences across read boundaries."""

    def __init__(self):
        super().__init__()
        self.setObjectName("MdrConsoleLog")
        self.setReadOnly(True)
        self.setMaximumBlockCount(5000)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setFont(mono_font(10))
        self.setAccessibleName("Live server output console")
        self.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.setMinimumHeight(0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._escape = ""
        self._pending_cr = False
        self._follow_tail = True

    def contextMenuEvent(self, event) -> None:
        menu = self.createStandardContextMenu(event.pos())
        install_popup_motion(menu, self)
        menu.exec(event.globalPos())
        menu.deleteLater()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._follow_tail:
            QTimer.singleShot(0, self, self._scroll_to_tail)

    def _scroll_to_tail(self) -> None:
        if self._follow_tail and self.isVisible():
            scroll = self.verticalScrollBar()
            scroll.setValue(scroll.maximum())

    def append_output(self, text):
        text = self._escape + text
        self._escape = ""
        text = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07]*?(?:\x07|\x1b\\)", "", text)
        # Hold an incomplete CSI/OSC escape until the next read.
        match = re.search(r"\x1b(?:\[[0-?]*[ -/]*|\][^\x07]*|)$", text)
        if match:
            self._escape, text = text[match.start():], text[:match.start()]
            if len(self._escape) > 8192:
                self._escape = ""
        text = re.sub(r"\x1b[@-_]", "", text)
        # Render progress carriage returns as separate log lines, not control text.
        if self._pending_cr and text.startswith("\n"):
            text = text[1:]
        self._pending_cr = text.endswith("\r")
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        scroll = self.verticalScrollBar()
        if self.isVisible():
            follow = scroll.value() >= scroll.maximum() - 4
            self._follow_tail = follow
        else:
            follow = self._follow_tail
        old_value = scroll.value()
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(text)
        scroll.setValue(scroll.maximum() if follow else old_value)


COMPACT_DOCK_MIN_HEIGHT = 560


class ConsolePanelDialog(QDialog):
    """Separate non-modal MDR log window used when main window is too short for a dock."""

    panel_closed = Signal()

    def __init__(self, on_copy, parent=None):
        super().__init__(parent)
        self.setObjectName("MdrSettingsDialog")
        self.setWindowTitle("Console Log")
        self.resize(680, 360)
        self.setMinimumSize(420, 220)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.window_frame = MdrWindowFrame(self)
        outer.addWidget(self.window_frame)
        frame_root = self.window_frame.root_layout()

        self.title_bar = MdrTitleBar(
            self,
            parent=self.window_frame,
            title="Console Log",
            subtitle="MDR Render",
            show_mark=True,
            show_minimize=False,
            show_maximize=False,
            show_close=True,
        )
        self.window_frame.set_title_bar(self.title_bar)
        self.window_chrome = FramelessWindowChrome(self, self.title_bar, frame_widget=self.window_frame)
        apply_mdr_theme(self)
        frame_root.addWidget(self.title_bar)

        body = QWidget(self.window_frame)
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(14, 12, 14, 14)
        body_layout.setSpacing(10)
        self.body_slot = QVBoxLayout()
        self.body_slot.setContentsMargins(0, 0, 0, 0)
        self.body_slot.setSpacing(0)
        body_layout.addLayout(self.body_slot, 1)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(8)
        footer.addStretch(1)
        self.copy_button = QPushButton("Copy", body)
        self.copy_button.setProperty("variant", "ghost")
        self.copy_button.clicked.connect(on_copy)
        self.close_button = QPushButton("Close", body)
        self.close_button.clicked.connect(self.close)
        footer.addWidget(self.copy_button)
        footer.addWidget(self.close_button)
        body_layout.addLayout(footer)
        frame_root.addWidget(body, 1)

    def attach_body(self, widget: QWidget) -> None:
        if widget.parentWidget() is not self.window_frame:
            widget.setParent(self.window_frame)
        while self.body_slot.count():
            self.body_slot.takeAt(0)
        self.body_slot.addWidget(widget, 1)
        widget.setVisible(True)

    def closeEvent(self, event) -> None:
        self.hide()
        event.accept()
        self.panel_closed.emit()

    def reject(self) -> None:
        self.close()


class MainWindow(QMainWindow):
    closed = Signal()

    def __init__(self, config, first_run=False, load_error=""):
        super().__init__()
        style_available = apply_application_style(config.application_style)
        self.setObjectName("MdrMainWindow")
        self.setWindowTitle(f"MDR Render — ComfyUI Control {__version__}")
        self.setWindowIcon(application_icon())
        self.resize(920, 740)
        self.setMinimumSize(580, 400)
        self._closing = False
        self.workflow_dialog = None
        self._workflow_offers = set()
        self._tray_quit_requested = False
        self._narrow_layout = False
        self._webui_ready = False
        self._webui_status_note = ""
        self._legacy_nfs_confirmed = False

        # System tray
        self.tray = QSystemTrayIcon(self.windowIcon(), self)
        self.tray_menu = QMenu(self)
        self.tray_open = self.tray_menu.addAction("Show window")
        self.tray_open.triggered.connect(self._restore_window)
        self.tray_menu.addSeparator()
        self.tray_quit = self.tray_menu.addAction("Quit")
        self.tray_quit.triggered.connect(self._quit_from_tray)
        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(self._tray_activated)
        self.tray_watch = QTimer(self)
        self.tray_watch.setInterval(3000)
        self.tray_watch.timeout.connect(self._check_tray)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

        # Core services
        self.controller = Controller(config, self)
        self.mobile = MobileRuntime(self)
        self.mobile.stopped.connect(self._mobile_stopped)
        try:
            self.mobile.settings = MobileSettings.load()
        except (ValueError, OSError):
            pass

        # WebUI readiness & opener (uses existing WorkflowWebUI contract)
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
            confirm=self._confirm_start_for_webui,
            open_url=lambda url: QDesktopServices.openUrl(url),
            parent=self,
        )
        self.webui_opener.status.connect(self._webui_opener_status)
        self.webui_opener.busy_changed.connect(self._webui_opener_busy)

        # Root container & custom MDR title bar
        self.window_frame = MdrWindowFrame(self)
        body = self.window_frame
        self.setCentralWidget(body)
        root = body.root_layout()

        self.title_bar = MdrTitleBar(self, __version__, body)
        self.window_frame.set_title_bar(self.title_bar)
        self.window_chrome = FramelessWindowChrome(self, self.title_bar, frame_widget=self.window_frame)
        apply_mdr_theme(self)
        root.addWidget(self.title_bar)

        content = QWidget(body)
        self._content_layout = QVBoxLayout(content)
        self._content_layout.setContentsMargins(16, 12, 16, 14)
        self._content_layout.setSpacing(12)
        root.addWidget(content, 1)

        # --- Scrollable Main Area (Hero + Notices + Telemetry) ---
        self.main_scroll = QScrollArea(content)
        self.main_scroll.setObjectName("MdrMainScroll")
        self.main_scroll.setWidgetResizable(True)
        self.main_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.main_scroll.setMinimumHeight(80)
        self.main_scroll.viewport().setAutoFillBackground(False)
        scroll_body = QWidget(self.main_scroll)
        scroll_body.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        scroll_layout = QVBoxLayout(scroll_body)
        scroll_layout.setContentsMargins(0, 0, 4, 0)
        scroll_layout.setSpacing(12)

        # --- Top Hero Card: Process State + Open ComfyUI + Primary Controls + Secondary Drawer ---
        self.hero_card = QFrame(scroll_body)
        self.hero_card.setProperty("panel", "card")
        hero_layout = QVBoxLayout(self.hero_card)
        hero_layout.setContentsMargins(16, 14, 16, 12)
        hero_layout.setSpacing(10)

        top_row = QGridLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setHorizontalSpacing(12)
        top_row.setVerticalSpacing(6)
        top_row.setColumnStretch(0, 1)

        status_line = QHBoxLayout()
        status_line.setContentsMargins(0, 0, 0, 0)
        status_line.setSpacing(10)
        self.status = StatusPill("●  Stopped", self.hero_card)
        self.status.setProperty("pill", "status")
        _set_prop(self.status, "tone", "muted")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setMinimumHeight(26)
        status_line.addWidget(self.status)

        self.comfy_title = QLabel("ComfyUI", self.hero_card)
        self.comfy_title.setProperty("role", "hero-title")
        self.comfy_title.setFont(heading_font(15))
        self.comfy_title.setTextFormat(Qt.TextFormat.PlainText)
        status_line.addWidget(self.comfy_title, 1)
        top_row.addLayout(status_line, 0, 0)

        self.open_comfy_button = ActivityButton("Open ComfyUI", self.hero_card)
        self.open_comfy_button.setMinimumHeight(36)
        self.open_comfy_button.setProperty("variant", "accent-outline")
        self.open_comfy_button.setAccessibleName("Open ComfyUI WebUI")
        self.open_comfy_button.setToolTip("Check ComfyUI readiness (starting if needed) and open its WebUI. (Ctrl+Shift+O)")
        self.open_comfy_button.clicked.connect(self._open_comfy_webui)
        top_row.addWidget(self.open_comfy_button, 0, 1, 2, 1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        meta_col = QVBoxLayout()
        meta_col.setContentsMargins(0, 0, 0, 0)
        meta_col.setSpacing(3)
        self.status_detail = QLabel("Server is stopped", self.hero_card)
        self.status_detail.setProperty("role", "secondary")
        self.status_detail.setTextFormat(Qt.TextFormat.PlainText)
        self.status_detail.setWordWrap(True)
        meta_col.addWidget(self.status_detail)

        self.path_label = QLabel(config.comfy_dir or "No installation selected", self.hero_card)
        self.path_label.setProperty("role", "mono-muted")
        self.path_label.setFont(mono_font(10))
        self.path_label.setTextFormat(Qt.TextFormat.PlainText)
        self.path_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.path_label.setWordWrap(True)
        meta_col.addWidget(self.path_label)
        top_row.addLayout(meta_col, 1, 0)
        hero_layout.addLayout(top_row)

        hero_layout.addWidget(_divider(self.hero_card))

        # Primary compact action row: Start/Stop + Restart on left; Mobile/Settings/Crash log/Tools on right
        self.action_row_widget = QWidget(self.hero_card)
        self.action_row_layout = QGridLayout(self.action_row_widget)
        self.action_row_layout.setContentsMargins(0, 0, 0, 0)
        self.action_row_layout.setHorizontalSpacing(10)
        self.action_row_layout.setVerticalSpacing(8)

        self.primary_actions_group = QWidget(self.action_row_widget)
        primary_row = QHBoxLayout(self.primary_actions_group)
        primary_row.setContentsMargins(0, 0, 0, 0)
        primary_row.setSpacing(8)
        self.start_stop = self._button("Start", "media-playback-start", self._start_stop)
        self.start_stop.setMinimumHeight(34)
        self.start_stop.setProperty("variant", "primary")
        self.restart = self._button("Restart", "view-refresh", self.controller.restart)
        self.restart.setMinimumHeight(34)
        primary_row.addWidget(self.start_stop)
        primary_row.addWidget(self.restart)

        self.utility_actions_group = QWidget(self.action_row_widget)
        utility_row = QHBoxLayout(self.utility_actions_group)
        utility_row.setContentsMargins(0, 0, 0, 0)
        utility_row.setSpacing(8)

        self.mobile_button = QPushButton(QIcon.fromTheme("smartphone"), "Mobile WebUI", self.utility_actions_group)
        self.mobile_button.setMinimumHeight(32)
        self.mobile_button.clicked.connect(self._mobile_settings)
        self.mobile_status = StatusPill("Disabled", self.utility_actions_group)
        self.mobile_status.setProperty("pill", "status")
        _set_prop(self.mobile_status, "tone", "muted")
        self.mobile_status.setTextFormat(Qt.TextFormat.PlainText)

        self.config_button = self._button("Settings", "configure", self._settings)
        self.config_button.setMinimumHeight(32)
        self.config_button.setToolTip("Open application and launch settings (Ctrl+,)")

        self.crash_log = QPushButton("View crash log", self.utility_actions_group)
        self.crash_log.setMinimumHeight(32)
        self.crash_log.setProperty("variant", "danger")
        self.crash_log.clicked.connect(lambda: CrashDialog(self.controller.history, self).exec())
        self.crash_log.setVisible(bool(self.controller.history.entries))

        self.tools_toggle = QPushButton("Tools && Folders ▸", self.utility_actions_group)
        self.tools_toggle.setCheckable(True)
        self.tools_toggle.setChecked(False)
        self.tools_toggle.setMinimumHeight(32)
        self.tools_toggle.setProperty("variant", "ghost")
        self.tools_toggle.setAccessibleName("Toggle secondary tools and folder shortcuts")
        self.tools_toggle.setToolTip("Show or hide updates, setup, launch scripts, and folder shortcuts.")
        self.tools_toggle.toggled.connect(self._toggle_tools_drawer)

        utility_row.addWidget(self.mobile_button)
        utility_row.addWidget(self.mobile_status)
        utility_row.addWidget(self.config_button)
        utility_row.addWidget(self.crash_log)
        utility_row.addWidget(self.tools_toggle)
        hero_layout.addWidget(self.action_row_widget)

        # Secondary Controls Drawer (collapsed by default)
        self.tools_drawer = QWidget(self.hero_card)
        drawer_layout = QVBoxLayout(self.tools_drawer)
        drawer_layout.setContentsMargins(0, 2, 0, 0)
        drawer_layout.setSpacing(8)
        drawer_layout.addWidget(_divider(self.tools_drawer))

        self.secondary_grid = QGridLayout()
        self.secondary_grid.setContentsMargins(0, 0, 0, 0)
        self.secondary_grid.setHorizontalSpacing(8)
        self.secondary_grid.setVerticalSpacing(8)

        self.output_button = self._button("Open output folder", "folder-open", lambda: self._open_folder("output"))
        self.models_button = self._button("Open models folder", "folder-open", lambda: self._open_folder("models"))
        self.workflows_button = self._button("Install bundled workflows", "document-import", self._install_workflows)

        self.update = ActivityButton(QIcon.fromTheme("system-software-update"), "Update ComfyUI", self.tools_drawer)
        self.update.setToolTip("Review Python environment and update ComfyUI with Comfy CLI (comfy update).")

        self.setup_button = QPushButton("Set up ComfyUI", self.tools_drawer)
        self.setup_button.clicked.connect(self._first_setup)
        self.create_script_button = QPushButton("Create launch script", self.tools_drawer)
        self.create_script_button.setToolTip("Create a Bash script using your Python environment and selected launch flags.")
        self.create_script_button.clicked.connect(self._create_script)
        self.change_folder = QPushButton("Change folder", self.tools_drawer)
        self.change_folder.clicked.connect(self._choose_and_offer_folder)

        for button in (self.output_button, self.models_button, self.workflows_button, self.update,
                       self.setup_button, self.create_script_button, self.change_folder):
            button.setMinimumHeight(32)
        self.update.clicked.connect(self._update)

        self._secondary_items = (
            self.output_button,
            self.models_button,
            self.workflows_button,
            self.update,
            self.setup_button,
            self.create_script_button,
            self.change_folder,
        )
        drawer_layout.addLayout(self.secondary_grid)
        self.tools_collapsible = CollapsibleContainer(self.tools_drawer, self.hero_card)
        hero_layout.addWidget(self.tools_collapsible)
        scroll_layout.addWidget(self.hero_card)

        # --- Legacy NFS Notice Banner (shown only if a loaded profile used removed NFS output) ---
        self.legacy_nfs_banner = QFrame(scroll_body)
        self.legacy_nfs_banner.setProperty("panel", "banner-warning")
        legacy_layout = QHBoxLayout(self.legacy_nfs_banner)
        legacy_layout.setContentsMargins(14, 10, 14, 10)
        legacy_layout.setSpacing(8)
        self.legacy_nfs_label = QLabel(config.legacy_nfs_notice, self.legacy_nfs_banner)
        self.legacy_nfs_label.setProperty("role", "secondary")
        self.legacy_nfs_label.setTextFormat(Qt.TextFormat.PlainText)
        self.legacy_nfs_label.setWordWrap(True)
        self.legacy_nfs_settings = QPushButton("Open Settings", self.legacy_nfs_banner)
        self.legacy_nfs_settings.clicked.connect(self._settings)
        self.legacy_nfs_dismiss = QPushButton("Dismiss", self.legacy_nfs_banner)
        self.legacy_nfs_dismiss.setProperty("variant", "ghost")
        self.legacy_nfs_dismiss.clicked.connect(self._dismiss_legacy_nfs_banner)
        legacy_layout.addWidget(self.legacy_nfs_label, 1)
        legacy_layout.addWidget(self.legacy_nfs_settings)
        legacy_layout.addWidget(self.legacy_nfs_dismiss)
        self.legacy_nfs_banner.setVisible(bool(config.legacy_nfs_notice))
        scroll_layout.addWidget(self.legacy_nfs_banner)

        # --- Crash / Recovery Notice Banner ---
        self.crash_notice = QFrame(scroll_body)
        self.crash_notice.setProperty("panel", "banner-error")
        crash_row = QHBoxLayout(self.crash_notice)
        crash_row.setContentsMargins(14, 10, 14, 10)
        crash_row.setSpacing(8)
        self.crash_summary = QLabel(self.crash_notice)
        self._crash_message = ""
        self.crash_summary.setWordWrap(True)
        self.crash_summary.setTextFormat(Qt.TextFormat.PlainText)
        self.open_console_from_crash = QPushButton("Open Console", self.crash_notice)
        self.open_console_from_crash.clicked.connect(lambda: self.set_console_expanded(True))
        self.cancel_recovery = QPushButton("Cancel recovery", self.crash_notice)
        self.cancel_recovery.clicked.connect(self.controller.stop)
        crash_row.addWidget(self.crash_summary, 1)
        crash_row.addWidget(self.open_console_from_crash)
        crash_row.addWidget(self.cancel_recovery)
        scroll_layout.addWidget(self.crash_notice)
        self.crash_notice.hide()
        self.cancel_recovery.hide()

        self.monitor = MonitorPanel(self.controller, config, scroll_body)
        self.monitor.expanded_changed.connect(self._monitor_expanded)
        self.monitor.observation_changed.connect(self._observe_generation)
        self.mobile.execution.connect(self.monitor.execution)
        self.mobile.monitoring_requested.connect(self.monitor.set_mobile_demand)
        self.monitor.hardware_sampled.connect(self.mobile.publish_hardware)
        scroll_layout.addWidget(self.monitor)

        self.monitoring_off_notice = QFrame(scroll_body)
        self.monitoring_off_notice.setProperty("panel", "card")
        off_layout = QHBoxLayout(self.monitoring_off_notice)
        off_layout.setContentsMargins(16, 12, 16, 12)
        off_label = QLabel("Runtime and generation telemetry is disabled in Settings.", self.monitoring_off_notice)
        off_label.setProperty("role", "muted")
        off_layout.addWidget(off_label)
        self.monitoring_off_notice.setVisible(not config.monitoring_enabled)
        scroll_layout.addWidget(self.monitoring_off_notice)
        scroll_layout.addStretch(1)
        self.main_scroll.setWidget(scroll_body)
        self._content_layout.addWidget(self.main_scroll, 1)

        # --- Dedicated Stationary Bottom Console Dock (space decided by window size, not toggle) ---
        self.console_card = QFrame(content)
        self.console_card.setProperty("panel", "card")
        self.console_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        console_layout = QVBoxLayout(self.console_card)
        console_layout.setContentsMargins(14, 8, 14, 10)
        console_layout.setSpacing(8)

        console_header = QHBoxLayout()
        console_header.setContentsMargins(0, 0, 0, 0)
        console_header.setSpacing(8)

        self.console_toggle = QPushButton("▸ Console", self.console_card)
        self.console_toggle.setCheckable(True)
        self.console_toggle.setChecked(False)
        self.console_toggle.setProperty("variant", "ghost")
        self.console_toggle.setAccessibleName("Toggle live console")
        self.console_toggle.setToolTip("Show or hide live ComfyUI output logs inside the console dock (Ctrl+L)")
        self.console_toggle.toggled.connect(self._console_toggled)
        console_header.addWidget(self.console_toggle)

        self.console_summary = QLabel("Collapsed", self.console_card)
        self.console_summary.setProperty("role", "mono-muted")
        self.console_summary.setFont(mono_font(10))
        self.console_summary.setTextFormat(Qt.TextFormat.PlainText)
        self.console_summary.setMinimumWidth(0)
        self.console_summary.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        console_header.addWidget(self.console_summary, 1)

        self.console_error_badge = QLabel("Error", self.console_card)
        self.console_error_badge.setProperty("pill", "status")
        _set_prop(self.console_error_badge, "tone", "error")
        self.console_error_badge.hide()
        console_header.addWidget(self.console_error_badge)

        self.copy_log_button = QPushButton("Copy", self.console_card)
        self.copy_log_button.setProperty("variant", "ghost")
        self.copy_log_button.setAccessibleName("Copy console output")
        self.copy_log_button.setToolTip("Copy selected text, or copy the full console log if nothing is selected.")
        self.copy_log_button.clicked.connect(self._copy_console)
        console_header.addWidget(self.copy_log_button)
        console_layout.addLayout(console_header)

        self.console_dock_stage = QWidget(self.console_card)
        self.console_dock_stage.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.console_closed_hint = QFrame(self.console_dock_stage)
        self.console_closed_hint.setProperty("panel", "tile")
        hint_layout = QVBoxLayout(self.console_closed_hint)
        hint_layout.setContentsMargins(12, 8, 12, 8)
        hint_label = QLabel("Console log hidden · Click Console or press Ctrl+L to reveal", self.console_closed_hint)
        hint_label.setProperty("role", "muted")
        hint_label.setTextFormat(Qt.TextFormat.PlainText)
        hint_layout.addWidget(hint_label, 1, Qt.AlignmentFlag.AlignCenter)

        self.console_body = QWidget(self.console_dock_stage)
        console_body_layout = QVBoxLayout(self.console_body)
        console_body_layout.setContentsMargins(0, 0, 0, 0)
        console_body_layout.setSpacing(0)
        self.log = LogView()
        console_body_layout.addWidget(self.log)
        self.console_body.hide()

        self.console_reveal = DockRevealHelper(
            self.console_dock_stage,
            self.console_body,
            self.console_closed_hint,
        )
        self.console_panel = ConsolePanelDialog(self._copy_console, self)
        self.console_panel.panel_closed.connect(self._on_console_panel_closed)

        console_layout.addWidget(self.console_dock_stage, 1)
        self._content_layout.addWidget(self.console_card, 0)

        self.toast_host = MdrToastHost(
            self.window_frame,
            top_offset_fn=lambda: self.title_bar.height() + 10,
        )
        install_combo_motion(self)
        self._sync_console_height()
        self._relayout_responsive(self.width())

        # Signals & shortcuts
        self.controller.crashed.connect(self._crashed)
        self.controller.recovery.connect(self._recovery)
        self.mobile.changed.connect(self._mobile_status_changed)
        self.controller.output.connect(self._on_controller_output)
        self.controller.changed.connect(self._state_changed)
        self.controller.problem.connect(self._problem)

        self._shortcut_console = QShortcut(QKeySequence("Ctrl+L"), self)
        self._shortcut_console.activated.connect(self.console_toggle.toggle)
        self._shortcut_settings = QShortcut(QKeySequence("Ctrl+,"), self)
        self._shortcut_settings.activated.connect(self._settings)
        self._shortcut_open_comfy = QShortcut(QKeySequence("Ctrl+Shift+O"), self)
        self._shortcut_open_comfy.activated.connect(self._open_comfy_webui)

        self._state_changed("stopped")
        self.start_stop.setFocus(Qt.FocusReason.OtherFocusReason)
        self.log.append_output("Ready. Select your ComfyUI installation and launch settings, then press Start.\nThis panel shows server output; it does not accept terminal commands.\n")
        if not style_available:
            self.log.append_output(f"\nSaved application style {config.application_style!r} is unavailable; using the system default.\n")
        if load_error:
            self.log.append_output(f"\nConfiguration could not be loaded: {load_error}\nYour existing file was left untouched.\n")
        if config.legacy_nfs_notice:
            self.log.append_output(f"\n[ComfyUI Control] {config.legacy_nfs_notice}\n")
        self._update_console_summary()
        if first_run:
            QTimer.singleShot(0, self, self._first_setup)
        QTimer.singleShot(0, self, self._start_mobile)

    def _relayout_responsive(self, width: int) -> None:
        narrow = width < 700
        action_narrow = width < 820
        self._narrow_layout = narrow
        self.monitor.set_compact_columns(narrow)

        # Primary action row: side-by-side when wide enough for viewport, stacked otherwise
        while self.action_row_layout.count():
            self.action_row_layout.takeAt(0)
        if action_narrow:
            self.action_row_layout.addWidget(self.primary_actions_group, 0, 0, Qt.AlignmentFlag.AlignLeft)
            self.action_row_layout.addWidget(self.utility_actions_group, 1, 0, Qt.AlignmentFlag.AlignLeft)
            self.action_row_layout.setColumnStretch(0, 1)
            self.action_row_layout.setColumnStretch(1, 0)
        else:
            self.action_row_layout.addWidget(self.primary_actions_group, 0, 0, Qt.AlignmentFlag.AlignLeft)
            self.action_row_layout.addWidget(self.utility_actions_group, 0, 1, Qt.AlignmentFlag.AlignRight)
            self.action_row_layout.setColumnStretch(0, 0)
            self.action_row_layout.setColumnStretch(1, 1)

        # Secondary tools grid: 4 columns wide, 2 columns narrow
        cols = 2 if narrow else 4
        while self.secondary_grid.count():
            self.secondary_grid.takeAt(0)
        for idx, item in enumerate(self._secondary_items):
            self.secondary_grid.addWidget(item, idx // cols, idx % cols)
        for c in range(4):
            self.secondary_grid.setColumnStretch(c, 1 if c < cols else 0)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._relayout_responsive(event.size().width())
        self._sync_console_height()
        if hasattr(self, "window_chrome"):
            self.window_chrome.sync_frame_state()

    def _is_compact_dock_mode(self) -> bool:
        return self.height() < COMPACT_DOCK_MIN_HEIGHT

    def _sync_console_toggle_label(self, expanded: bool) -> None:
        if self._is_compact_dock_mode():
            self.console_toggle.setText("▾ Log panel" if expanded else "↗ Log panel")
            self.console_toggle.setToolTip("Open or close the separate log panel window (Ctrl+L)")
        else:
            self.console_toggle.setText("▾ Console" if expanded else "▸ Console")
            self.console_toggle.setToolTip("Show or hide live ComfyUI output logs inside the console dock (Ctrl+L)")

    def _on_console_panel_closed(self) -> None:
        if self._is_compact_dock_mode() and self.console_toggle.isChecked():
            self.console_toggle.setChecked(False)

    def _sync_console_height(self) -> None:
        if not hasattr(self, "console_card"):
            return
        expanded = self.console_toggle.isChecked()
        compact = self._is_compact_dock_mode()
        if compact:
            self.console_dock_stage.hide()
            self.console_card.setFixedHeight(48)
            if expanded:
                self.console_panel.attach_body(self.console_body)
                if self.isVisible() and not self.console_panel.isVisible():
                    self.console_panel.show()
            else:
                if self.console_panel.isVisible():
                    self.console_panel.hide()
                self.console_body.setVisible(False)
        else:
            if self.console_panel.isVisible():
                self.console_panel.hide()
            if self.console_body.parentWidget() is not self.console_dock_stage:
                self.console_body.setParent(self.console_dock_stage)
            avail_h = max(200, self.height() - self.title_bar.height() - 36)
            dock_h = min(240, max(152, int(avail_h * 0.24)))
            self.console_card.setFixedHeight(dock_h)
            self.console_dock_stage.show()
            self.console_reveal.set_revealed(expanded, animate=False)
        self._sync_console_toggle_label(expanded)

    def _toggle_tools_drawer(self, expanded: bool) -> None:
        self.tools_collapsible.set_expanded(expanded)
        self.tools_toggle.setText("Tools && Folders ▾" if expanded else "Tools && Folders ▸")

    def set_console_expanded(self, expanded: bool) -> None:
        self.console_toggle.setChecked(expanded)

    def _console_toggled(self, expanded: bool) -> None:
        compact = self._is_compact_dock_mode()
        if compact:
            if expanded:
                self.console_panel.attach_body(self.console_body)
                if self.isVisible():
                    self.console_panel.show()
                    self.console_panel.raise_()
            else:
                self.console_panel.hide()
                self.console_body.setVisible(False)
        else:
            if self.console_body.parentWidget() is not self.console_dock_stage:
                self.console_body.setParent(self.console_dock_stage)
            self.console_reveal.set_revealed(expanded, animate=True)
        self._sync_console_toggle_label(expanded)
        if expanded:
            self.console_error_badge.hide()
        self._update_console_summary()

    def _on_controller_output(self, text: str) -> None:
        self.log.append_output(text)
        self._update_console_summary()

    def _update_console_summary(self) -> None:
        count = self.log.blockCount()
        lines = [line.strip() for line in self.log.toPlainText().splitlines() if line.strip()]
        preview = lines[-1] if lines else "No output"
        if len(preview) > 64:
            preview = preview[:61] + "..."
        if self.console_toggle.isChecked():
            self.console_summary.setText(f"{count} lines")
        else:
            self.console_summary.setText(f"{count} lines · {preview}")

    def show_toast(self, title: str, subtitle: str = "", tone: str = "info", duration_ms: int = 3800):
        return self.toast_host.show_toast(title, subtitle=subtitle, tone=tone, duration_ms=duration_ms)

    def _copy_console(self) -> None:
        cursor = self.log.textCursor()
        text = cursor.selectedText().replace("\u2029", "\n") if cursor.hasSelection() else self.log.toPlainText()
        if not text:
            return
        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)
        self.copy_log_button.setText("Copied")
        self.show_toast(
            "Copied selection" if cursor.hasSelection() else "Copied console log",
            tone="info",
            duration_ms=2200,
        )
        QTimer.singleShot(1400, self, lambda: self.copy_log_button.setText("Copy") if not self._closing else None)

    def _webui_server_state(self) -> str:
        if self._closing:
            return "unavailable"
        return self.controller.state

    def _start_from_webui(self) -> bool:
        if self._closing or self.controller.state not in {"stopped", "crashed"}:
            return False
        if not self._confirm_legacy_nfs_output():
            return False
        self.controller.start()
        return self.controller.state in {"starting", "running", "restarting"}

    def _confirm_legacy_nfs_output(self) -> bool:
        notice = self.controller.config.legacy_nfs_notice
        if not notice or self._legacy_nfs_confirmed:
            return True
        output_path = str(self.controller.config.folder("output"))
        choice = QMessageBox.question(
            self,
            "Confirm output folder before launch",
            f"{notice}\n\nOutput path for this launch:\n{output_path}\n\nStart ComfyUI using this output folder?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if choice != QMessageBox.StandardButton.Yes:
            return False
        self._legacy_nfs_confirmed = True
        return True

    def _dismiss_legacy_nfs_banner(self) -> None:
        self._legacy_nfs_confirmed = True
        if hasattr(self, "legacy_nfs_banner"):
            self.legacy_nfs_banner.hide()

    def _confirm_start_for_webui(self) -> bool:
        return (
            QMessageBox.question(
                self,
                "Start ComfyUI server?",
                "ComfyUI is not responding yet. Start the selected ComfyUI server, wait until its WebUI is ready, and open it?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            == QMessageBox.StandardButton.Yes
        )

    def _open_comfy_webui(self) -> None:
        self.webui_opener.url = QUrl(self.mobile.settings.comfy_url)
        self.webui_opener.open()

    def _webui_opener_status(self, message: str) -> None:
        self._webui_status_note = message
        self._refresh_status_presentation(self.controller.state)

    def _webui_opener_busy(self, busy: bool) -> None:
        self.open_comfy_button.setText("Checking WebUI…" if busy else "Open ComfyUI")
        self.open_comfy_button.setEnabled(not busy and not self._closing)
        self.open_comfy_button.set_activity_mode("pulse" if busy else "solid")

    def set_webui_ready(self, ready: bool, detail: str = "") -> None:
        """Update verified WebUI readiness state without conflating process running with ready."""
        self._webui_ready = bool(ready)
        self._webui_status_note = detail
        self._refresh_status_presentation(self.controller.state)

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
        request = QNetworkRequest(url)
        request.setTransferTimeout(1500)
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute, QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        self._probe_attempts += 1
        epoch = self._probe_epoch
        reply = self._probe_reply = self._probe_manager.get(request)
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

    def _mobile_status_changed(self, status: str, url: str) -> None:
        self.mobile_status.setText(status)
        self.mobile_status.setToolTip(url or status)
        if status == "Listening":
            _set_prop(self.mobile_status, "tone", "ready")
        elif status.startswith("Could not") or status.startswith("Not started"):
            _set_prop(self.mobile_status, "tone", "error")
        elif status == "Starting…":
            _set_prop(self.mobile_status, "tone", "warning")
        else:
            _set_prop(self.mobile_status, "tone", "muted")

    def _start_mobile(self):
        if self._closing:
            return
        try:
            settings = MobileSettings.load()
            self.webui_opener.url = QUrl(settings.comfy_url)
            self.mobile.configure(settings, self.controller.config, self.controller.state)
        except (ValueError, OSError) as exc:
            self._mobile_status_changed("Check mobile settings", "")
            self.log.append_output(f"\nMobile WebUI did not start: {exc}\n")
            self._update_console_summary()

    def _mobile_settings(self):
        MobileDialog(self.mobile, self.controller.config, self).exec()
        self.webui_opener.url = QUrl(self.mobile.settings.comfy_url)
        self._refresh_status_presentation(self.controller.state)

    def _observe_generation(self, enabled):
        self.mobile.configure(self.mobile.settings, self.controller.config, self.controller.state, observe=enabled)

    def _monitor_expanded(self, expanded):
        config = replace(self.controller.config, monitor_expanded=expanded)
        try:
            config.save()
            self.controller.config = config
        except OSError as exc:
            self.log.append_output(f"\nCould not save monitoring preference: {exc}\n")
            self._update_console_summary()

    def _crashed(self, entry):
        self._crash_message = entry["summary"]
        self.crash_summary.setText(self._crash_message)
        self.crash_notice.show()
        self.crash_log.setVisible(True)
        if not self.console_toggle.isChecked():
            self.console_error_badge.show()
        self.set_console_expanded(True)

    def _recovery(self, text):
        self.crash_summary.setText("\n".join(filter(None, [self._crash_message, text])))
        self.cancel_recovery.setVisible(self.controller.state == "restarting")
        self.crash_notice.setVisible(bool(self.crash_summary.text()) or self.controller.state == "restarting")

    def _mobile_stopped(self):
        if self._closing:
            QTimer.singleShot(20, self, self.close)

    def _button(self, text, icon, callback):
        button = QPushButton(QIcon.fromTheme(icon), text)
        button.setMinimumHeight(34)
        button.clicked.connect(callback)
        return button

    def _first_setup(self):
        choice = WelcomeDialog(self)
        if choice.exec() != QDialog.DialogCode.Accepted:
            return
        if choice.choice == "existing" and self._choose_folder():
            self._settings()
            self._offer_workflows()
        elif choice.choice == "install":
            dialog = InstallDialog(self, application_style=self.controller.config.application_style,
                                   close_behavior=self.controller.config.close_behavior)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self._set_config(dialog.result_config)
                self.log.append_output(f"\nComfy CLI setup complete: {dialog.result_config.comfy_dir}\n")
                self._update_console_summary()
                self._settings()
                self._offer_workflows()

    def _choose_and_offer_folder(self):
        if self._choose_folder():
            self._offer_workflows()

    def _offer_workflows(self):
        directory = self.controller.config.comfy_dir
        if not directory or directory in self._workflow_offers or self._closing:
            return
        self._install_workflows()

    def _install_workflows(self):
        config = self.controller.config
        if not config.comfy_dir or self._closing or self.controller.state == "updating":
            return
        if self.workflow_dialog is not None and self.workflow_dialog.isVisible():
            self.workflow_dialog.raise_()
            self.workflow_dialog.activateWindow()
            return
        self._workflow_offers.add(config.comfy_dir)
        directory = config.comfy_dir
        dialog = self.workflow_dialog = WorkflowInstallDialog(config.directory, self.mobile.settings.comfy_url, self,
            server_state=lambda: self.controller.state if not self._closing and self.controller.config.comfy_dir == directory else "unavailable",
            start_server=lambda: self._start_workflow_server(directory))
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.finished.connect(lambda _result: self._workflow_closed(dialog))
        dialog.open()

    def _start_workflow_server(self, directory):
        if self._closing or self.controller.config.comfy_dir != directory or self.controller.state not in {"stopped", "crashed"}:
            return False
        self.controller.start()
        return self.controller.state in {"starting", "running", "restarting"}

    def _workflow_closed(self, dialog):
        if self.workflow_dialog is dialog:
            self.workflow_dialog = None

    def _choose_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Select ComfyUI folder (containing main.py)", str(self.controller.config.directory))
        if not path:
            return False
        # A new installation should get its own interpreter, script, and folders.
        previous = self.controller.config
        config = Config(comfy_dir=path, monitoring_enabled=previous.monitoring_enabled,
                        monitor_expanded=previous.monitor_expanded, auto_restart=previous.auto_restart,
                        restart_limit=previous.restart_limit, restart_backoff=previous.restart_backoff,
                        application_style=previous.application_style, close_behavior=previous.close_behavior)
        try:
            config.validate()
            config.save()
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Check ComfyUI folder", str(exc))
            return False
        self._set_config(config)
        self.log.append_output(f"\nSelected ComfyUI folder: {path}\nLaunch settings reset for this installation. Choose an existing script in Settings if needed.\n")
        self._update_console_summary()
        return True

    def _set_config(self, config):
        self.webui_opener.cancel()
        self._cancel_readiness_probe()
        self._webui_ready = False
        self._webui_status_note = ""
        self._legacy_nfs_confirmed = False
        self.controller.set_config(config)
        config = self.controller.config
        self.monitor.configure(config)
        self.monitoring_off_notice.setVisible(not config.monitoring_enabled)
        self.legacy_nfs_label.setText(config.legacy_nfs_notice)
        self.legacy_nfs_banner.setVisible(bool(config.legacy_nfs_notice))
        self.mobile.update_desktop(config, self.controller.state)
        self.path_label.setText(config.comfy_dir or "No installation selected")
        self.path_label.setToolTip(str(config.directory))
        self._state_changed(self.controller.state)

    def _create_script(self):
        config = self.controller.config
        if not config.comfy_dir.strip() or not (config.directory / "main.py").is_file():
            QMessageBox.warning(self, "Choose ComfyUI folder", "Choose the ComfyUI folder containing main.py first.")
            return
        dialog = LaunchScriptDialog(config, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            arguments = dialog.options.argument_string()
        except ValueError as exc:
            QMessageBox.warning(self, "Check launch flags", str(exc))
            return
        # Keep personal scripts outside the Git checkout so updates stay clean.
        default = config_path().parent / "launch-comfyui.sh"
        path, _ = QFileDialog.getSaveFileName(
            self, "Create a new launch script", str(default),
            "Shell scripts (*.sh);;All files (*)",
            options=QFileDialog.Option.DontConfirmOverwrite,
        )
        if not path:
            return
        destination = Path(path)
        if not destination.suffix:
            destination = destination.with_suffix(".sh")
        try:
            interpreter = config.interpreter()
            if not config.python and not any(candidate.is_file() for candidate in config.local_interpreters()):
                interpreter = str(config.directory / "comfy-env" / "bin" / "python")
            create_launch_script(config.directory, destination, shlex.split(arguments), python=interpreter)
        except FileExistsError:
            QMessageBox.warning(self, "Script already exists", "Choose a new filename. Existing launch scripts are not overwritten.")
            return
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Could not create script", str(exc))
            return
        updated = replace(
            config, mode="script", script=str(destination), arguments=arguments, managed_script=True,
            python=interpreter,
        )
        try:
            updated.save()
        except OSError as exc:
            QMessageBox.warning(self, "Could not save launch settings", f"The script was created at {destination}, but could not be selected:\n{exc}")
            return
        self._set_config(updated)
        self.log.append_output(
            f"\nCreated and selected launch script: {destination}\n"
            "Uses your selected Python environment, the HIP allocator, and your selected flags.\n"
            "Use Settings to change the flag checkboxes before the next start.\n"
        )
        self._update_console_summary()

    def _settings(self):
        current = self.controller.config
        locked = self.controller.state not in {"stopped", "crashed"} or not (current.directory / "main.py").is_file() or not current.comfy_dir
        dialog = SettingsDialog(current, self, launch_locked=locked)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            config = dialog.result_config
            if replace(config, application_style=current.application_style, close_behavior=current.close_behavior) == current:
                self.controller.config = config
            else:
                self._set_config(config)
            if dialog.script_changes:
                self.log.append_output("\n[ComfyUI Control] Updated launch script: " + config.script + "\n" +
                                       "\n".join(dialog.script_changes) + "\nOriginal backup: " + str(dialog.script_backup) +
                                       "\nChanges apply on the next ComfyUI start or restart.\n")
            self._update_console_summary()
            if not apply_application_style(config.application_style):
                QMessageBox.information(self, "Style unavailable", "This style could not be loaded. Choose System default or another available style.")
            if config.comfy_dir != current.comfy_dir:
                self._offer_workflows()

    def _start_stop(self):
        if self.controller.state in {"stopped", "crashed"}:
            if not self._confirm_legacy_nfs_output():
                return
            self.controller.start()
        else:
            self.controller.stop()

    def _refresh_status_presentation(self, state: str) -> None:
        configured = bool(self.controller.config.comfy_dir.strip()) and (self.controller.config.directory / "main.py").is_file()
        comfy_url = self.mobile.settings.comfy_url

        if state == "running" and self._webui_ready:
            pill_label = "Ready"
            pill_tone = "ready"
            detail = f"ComfyUI WebUI responding at {comfy_url}"
            open_variant = "primary"
            tray_label = "Process running (Ready)"
        elif state == "running":
            pill_label = "Process running"
            pill_tone = "warning"
            detail = f"Process active — waiting for ComfyUI WebUI at {comfy_url}"
            open_variant = "accent-outline"
            tray_label = "Process running"
        elif state == "starting":
            pill_label = "Starting…"
            pill_tone = "warning"
            detail = "Launching ComfyUI process…"
            open_variant = "accent-outline"
            tray_label = "Starting…"
        elif state == "stopping":
            pill_label = "Stopping…"
            pill_tone = "warning"
            detail = "Stopping ComfyUI process…"
            open_variant = "accent-outline"
            tray_label = "Stopping…"
        elif state == "updating":
            pill_label = "Updating…"
            pill_tone = "accent"
            detail = "Updating ComfyUI installation…"
            open_variant = "accent-outline"
            tray_label = "Updating…"
        elif state == "crashed":
            pill_label = "Failed"
            pill_tone = "error"
            detail = self._crash_message or "ComfyUI exited unexpectedly. Check the console below."
            open_variant = "accent-outline"
            tray_label = "Failed"
        elif state == "restarting":
            pill_label = "Restarting…"
            pill_tone = "warning"
            detail = "Crash recovery countdown active…"
            open_variant = "accent-outline"
            tray_label = "Restarting…"
        else:
            pill_label = "Stopped"
            pill_tone = "muted"
            detail = "Server is stopped" if configured else "Select or set up a ComfyUI installation to get started"
            open_variant = "accent-outline"
            tray_label = "Stopped"

        if self._webui_status_note:
            detail = self._webui_status_note

        self.status.setText(f"●  {pill_label}")
        _set_prop(self.status, "tone", pill_tone)
        if state == "updating":
            activity_mode = "scan"
        elif state in {"starting", "stopping", "restarting"} or (state == "running" and not self._webui_ready):
            activity_mode = "pulse"
        else:
            activity_mode = "solid"
        self.status.set_activity_mode(activity_mode)
        self.status_detail.setText(detail)
        _set_prop(self.open_comfy_button, "variant", open_variant)
        self.open_comfy_button.setToolTip(f"Check readiness and open {comfy_url} (Ctrl+Shift+O)")
        self.tray.setToolTip("ComfyUI Control — " + ("Closing…" if self._closing else tray_label))

    def _state_changed(self, state):
        if state != "running":
            self._webui_ready = False
            self._cancel_readiness_probe()
            self._probe_attempts = 0
        else:
            self._webui_status_note = ""
            if self.controller.process is not None and not self._webui_ready:
                self._probe_attempts = 0
                QTimer.singleShot(250, self, self._probe_readiness)

        if state == "stopped" and self._webui_status_note:
            self._webui_status_note = ""

        self.mobile.update_desktop(self.controller.config, state)
        self._refresh_status_presentation(state)
        self.tray_open.setEnabled(not self._closing)
        self.tray_quit.setEnabled(not self._closing)

        active = state in ("starting", "running")
        idle = state in {"stopped", "crashed"}
        configured = bool(self.controller.config.comfy_dir.strip()) and (self.controller.config.directory / "main.py").is_file()
        self.start_stop.setText("Stop" if active else "Start")
        self.start_stop.setIcon(QIcon.fromTheme("media-playback-stop" if active else "media-playback-start"))
        _set_prop(self.start_stop, "variant", "danger" if active else "primary")
        self.start_stop.setEnabled(((idle and configured) or active) and not self._closing)
        self.restart.setEnabled(((idle and configured) or active) and not self._closing)
        self.update.setEnabled(((idle and configured) or active) and not self._closing)
        self.update.set_activity_mode("scan" if state == "updating" else "solid")
        self.config_button.setEnabled(not self._closing)
        if state == "stopped":
            version = installed_version(self.controller.config.directory) if self.controller.config.comfy_dir else ""
            self.comfy_title.setText(f"ComfyUI - {version}" if version else "ComfyUI")
        self.change_folder.setEnabled(idle and not self._closing)
        self.create_script_button.setEnabled(idle and configured and not self._closing)
        self.setup_button.setEnabled(idle and not self._closing)
        self.output_button.setEnabled(configured and not self._closing)
        self.models_button.setEnabled(configured and not self._closing)
        self.workflows_button.setEnabled(configured and not self._closing and state != "updating")
        self.open_comfy_button.setEnabled(not self.webui_opener.busy and not self._closing)
        self.cancel_recovery.setVisible(state == "restarting")
        self.crash_notice.setVisible(bool(self.crash_summary.text()) or state == "restarting")
        if self._closing and idle:
            QTimer.singleShot(0, self, self.close)

    def _problem(self, message):
        if not self.console_toggle.isChecked():
            self.console_error_badge.show()
        self.set_console_expanded(True)
        if not self._closing and self.controller.state not in {"crashed", "restarting"}:
            QMessageBox.warning(self, "ComfyUI Control", message)

    def _update(self):
        dialog = UpdateDialog(self.controller.config, running=self.controller.state in ("starting", "running"), parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        try:
            dialog.result_config.save()
        except OSError as exc:
            QMessageBox.warning(self, "Could not save update settings", str(exc))
            return
        self._set_config(dialog.result_config)
        self.controller.update()

    def _open_folder(self, kind):
        path = self.controller.config.folder(kind)
        if not path.is_dir():
            QMessageBox.information(self, "Folder unavailable", f"Folder does not exist:\n{path}\n\nSet a custom folder in Settings if needed.")
        elif not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            QMessageBox.warning(self, "Could not open folder", f"Could not open {path} in the file manager.")

    def event(self, event):
        result = super().event(event)
        if event.type() == QEvent.Type.LayoutRequest and self.centralWidget():
            self._fit_contents()
        return result

    def eventFilter(self, watched, event):
        return super().eventFilter(watched, event)

    def _fit_contents(self):
        # Scroll area keeps main telemetry scrollable at compact heights (580x400).
        self.setMinimumSize(580, 400)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange:
            if hasattr(self, "monitor"):
                self.monitor._activity()
            if hasattr(self, "title_bar"):
                self.title_bar.sync_window_state(self.isMaximized())
            if hasattr(self, "window_chrome"):
                self.window_chrome.sync_frame_state()
            sync_window_motion_widgets(self)

    def _restore_window(self):
        if self._closing:
            return
        self.tray_watch.stop()
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def _tray_activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self._restore_window()

    def _check_tray(self):
        # The tray host may disappear (for example when Plasma restarts).
        # Check only while hidden, so the app never becomes inaccessible.
        if self.isVisible():
            self.tray_watch.stop()
        elif not QSystemTrayIcon.isSystemTrayAvailable():
            self._restore_window()

    def _close_choice(self):
        choice = QMessageBox(self)
        choice.setWindowTitle("Close ComfyUI Control")
        choice.setIcon(QMessageBox.Icon.Question)
        choice.setText("Keep ComfyUI Control running in the tray, or quit?")
        warning = "ComfyUI and the Mobile WebUI keep running in the tray. Quitting stops both."
        if self.controller.state == "updating":
            warning += " Quitting also cancels the update. If packages are being installed, rerun the update before starting ComfyUI."
        remember = QCheckBox("Remember this choice")
        remember.setChecked(True)
        choice.setCheckBox(remember)
        choice.setInformativeText(warning + "\nChange this later in Settings → Close button action.")
        keep = choice.addButton("Keep in tray", QMessageBox.ButtonRole.AcceptRole)
        quit_button = choice.addButton("Quit", QMessageBox.ButtonRole.DestructiveRole)
        cancel = choice.addButton(QMessageBox.StandardButton.Cancel)
        choice.setDefaultButton(keep)
        choice.setEscapeButton(cancel)
        choice.exec()
        clicked = choice.clickedButton()
        result = "tray" if clicked == keep else "quit" if clicked == quit_button else "cancel"
        if result in ("tray", "quit") and remember.isChecked():
            config = replace(self.controller.config, close_behavior=result)
            try:
                config.save()
            except OSError as exc:
                QMessageBox.warning(self, "Could not remember close action", str(exc) + "\nYour choice will be used this time, but was not saved.")
            else:
                self.controller.config = config
        choice.deleteLater()
        return result

    def _quit_from_tray(self):
        self._tray_quit_requested = True
        self.close()
        if not self._closing:
            self._tray_quit_requested = False

    def closeEvent(self, event):
        quit_confirmed = not self._tray_quit_requested and self.controller.config.close_behavior == "quit"
        if not self._closing and not self._tray_quit_requested and QSystemTrayIcon.isSystemTrayAvailable():
            choice = self._close_choice() if self.controller.config.close_behavior == "ask" else self.controller.config.close_behavior
            if choice == "tray":
                if QSystemTrayIcon.isSystemTrayAvailable():
                    self.tray.show()
                    self.hide()
                    self.tray_watch.start()
                event.ignore()
                return
            if choice != "quit":
                event.ignore()
                return
            quit_confirmed = True
        if self.controller.state in {"stopped", "crashed", "restarting"} and self.controller.process is None:
            self._closing = True
            self.webui_opener.cancel()
            self._cancel_readiness_probe()
            self.controller.shutdown()
            self.monitor.stop()
            if self.mobile.running:
                self._closing = True
                self.mobile.stop()
                QTimer.singleShot(30, self, self.close)
                event.ignore()
                return
            event.accept()
            self.monitor.stop()
            if hasattr(self, "console_panel") and self.console_panel.isVisible():
                self.console_panel.close()
            self.tray_watch.stop()
            self.tray.hide()
            self.closed.emit()
            return
        if not self._closing:
            question = "Stop ComfyUI and close the window?" if self.controller.state != "updating" else "Cancel the update and close? If packages are being installed, rerun the update before starting ComfyUI."
            if not quit_confirmed and QMessageBox.question(self, "Close ComfyUI Control", question, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self._closing = True
            self.webui_opener.cancel()
            self._cancel_readiness_probe()
            self.tray_watch.stop()
            self.monitor.stop()
            self.mobile.stop()
            self.controller.shutdown()
            self._state_changed(self.controller.state)
        event.ignore()


def desktop_main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("ComfyUI Control")
    app.setApplicationVersion(__version__)
    app.setDesktopFileName("comfyui-control")
    app.setWindowIcon(application_icon())
    if sys.platform != "linux":
        QMessageBox.critical(None, "Linux required", "ComfyUI Control currently supports Linux only.")
        return 1
    path = config_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        QMessageBox.critical(None, "Cannot save settings", str(exc))
        return 1
    lock = QLockFile(str(path.parent / "control.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        QMessageBox.information(None, "Already open", "ComfyUI Control is already running for this user.")
        return 1
    load_error = ""
    try:
        config = Config.load(path)
    except (ValueError, OSError) as exc:
        config, load_error = Config(), str(exc)
    configured = bool(config.comfy_dir.strip()) and (config.directory / "main.py").is_file()
    window = MainWindow(config, first_run=not configured, load_error=load_error)
    window.closed.connect(app.quit)
    window.show()
    result = app.exec()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    lock.unlock()
    return result


def main(argv=None):
    from .cli import main as cli_main
    args = list(sys.argv[1:] if argv is None else argv)
    if "--ui" not in args and not any(a.startswith("--ui=") for a in args):
        args = ["--ui", "widgets", *args]
    return cli_main(args)


if __name__ == "__main__":
    sys.exit(main())
