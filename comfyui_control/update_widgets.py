"""Review the Comfy CLI executable and ComfyUI environment before an update starts."""
from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from .config import expand
from .mdr_theme import (
    apply_mdr_theme, make_card, make_dialog_header, mono_font, style_dialog_buttons,
)


class UpdateDialog(QDialog):
    def __init__(self, config, running=False, parent=None):
        super().__init__(parent)
        apply_mdr_theme(self)
        self.setWindowTitle("Update ComfyUI")
        self.resize(580, 390)
        self.original_config = config
        self.result_config = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)
        layout.addWidget(make_dialog_header("Update ComfyUI", "Uses Comfy CLI (comfy update) in the selected environment.", self))

        folder = QLabel(str(config.directory))
        folder.setProperty("role", "mono-muted")
        folder.setFont(mono_font(10))
        folder.setTextFormat(Qt.TextFormat.PlainText)
        folder.setWordWrap(True)
        folder.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(folder)

        card, card_layout = make_card(self, margins=(16, 14, 16, 14), spacing=10)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(8)

        self.python = QLineEdit(config.python)
        self.python.setPlaceholderText("Environment folder or bin/python (blank: auto-detect)")
        self.python.setToolTip(f"Detected Python: {config.interpreter()}")
        python_row = QWidget()
        row = QHBoxLayout(python_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addWidget(self.python, 1)
        browse = QPushButton("Choose environment")
        browse.clicked.connect(self._browse_python)
        row.addWidget(browse)
        form.addRow("Python / environment", python_row)

        self.comfy_cli = QLineEdit(config.comfy_cli)
        self.comfy_cli.setPlaceholderText("Auto: ComfyUI environment's comfy, then PATH")
        cli_row = QWidget()
        cli_layout = QHBoxLayout(cli_row)
        cli_layout.setContentsMargins(0, 0, 0, 0)
        cli_layout.setSpacing(8)
        cli_layout.addWidget(self.comfy_cli, 1)
        browse_cli = QPushButton("Browse")
        browse_cli.clicked.connect(self._browse_cli)
        cli_layout.addWidget(browse_cli)
        form.addRow("Comfy CLI executable", cli_row)
        card_layout.addLayout(form)

        self.description = QLabel(
            "Runs comfy update in the selected ComfyUI Python environment, including requirements. "
            "Auto-detection prefers comfy inside the selected environment before falling back to PATH. "
            "Package changes may affect GPU dependencies."
        )
        self.description.setProperty("role", "secondary")
        self.description.setWordWrap(True)
        card_layout.addWidget(self.description)
        lifecycle = QLabel(
            "Repository safety checks stop the update if tracked files have local changes. "
            + ("The running server will stop first and restart only after success." if running else "The server will stay stopped after updating.")
        )
        lifecycle.setProperty("role", "muted")
        lifecycle.setWordWrap(True)
        card_layout.addWidget(lifecycle)
        layout.addWidget(card)
        layout.addStretch()

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Update ComfyUI")
        style_dialog_buttons(self.buttons, primary=QDialogButtonBox.StandardButton.Ok)
        self.buttons.accepted.connect(self._accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)

    def _browse_python(self):
        start = expand(self.python.text() or self.original_config.interpreter())
        if start.is_file():
            start = start.parent.parent if start.parent.name == "bin" else start.parent
        path = QFileDialog.getExistingDirectory(
            self, "Choose ComfyUI Python environment (for example comfy-env)", str(start),
            options=QFileDialog.Option.ShowDirsOnly | QFileDialog.Option.DontResolveSymlinks,
        )
        if path:
            self.python.setText(path)

    def _browse_cli(self):
        start = str(expand(self.comfy_cli.text() or str(self.original_config.directory)))
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose Comfy CLI executable", start, "All files (*)",
            options=QFileDialog.Option.DontResolveSymlinks,
        )
        if path:
            self.comfy_cli.setText(path)

    def _accept(self):
        config = replace(
            self.original_config,
            update_method="cli",
            python=self.python.text().strip(),
            comfy_cli=self.comfy_cli.text().strip(),
        )
        try:
            config.validate()
            config.cli_update()
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Check update settings", str(exc))
            return
        self.result_config = config
        self.accept()
