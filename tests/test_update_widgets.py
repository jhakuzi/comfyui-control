from unittest.mock import patch
import sys

from PySide6.QtWidgets import QComboBox, QDialog

from comfyui_control.config import Config
from comfyui_control.update_widgets import UpdateDialog


def test_update_uses_comfy_cli_only_without_git_method_or_pip_checkbox(app, tmp_path):
    (tmp_path / "main.py").touch()
    dialog = UpdateDialog(Config(comfy_dir=str(tmp_path), python=sys.executable))
    assert not hasattr(dialog, "method")
    assert not hasattr(dialog, "requirements")
    assert not dialog.findChildren(QComboBox)
    assert "comfy update" in dialog.description.text()
    dialog.python.setText("/selected/venv/bin/python")
    dialog.comfy_cli.setText("/custom/bin/comfy")
    with patch.object(Config, "cli_update", return_value=(["comfy", "update"], {})), patch.object(Config, "validate"):
        dialog._accept()
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert dialog.result_config.python == "/selected/venv/bin/python"
    assert dialog.result_config.comfy_cli == "/custom/bin/comfy"
    assert dialog.result_config.update_method == "cli"


def test_invalid_cli_environment_keeps_dialog_open(app, tmp_path):
    (tmp_path / "main.py").touch()
    dialog = UpdateDialog(Config(comfy_dir=str(tmp_path), python="/usr/bin/python3", update_method="cli"))
    with patch("comfyui_control.update_widgets.QMessageBox.warning") as warning:
        dialog._accept()
    assert dialog.result_config is None
    assert dialog.result() != QDialog.DialogCode.Accepted
    assert "Choose environment" in warning.call_args.args[2]


def test_picker_chooses_environment_directory_without_resolving_python_symlink(app, tmp_path):
    (tmp_path / "main.py").touch()
    prefix = tmp_path / "comfy-env"
    (prefix / "bin").mkdir(parents=True)
    (prefix / "bin/python").symlink_to(sys.executable)
    (prefix / "pyvenv.cfg").touch()
    cli = prefix / "bin/comfy"
    cli.write_text("#!/bin/sh\nexit 0\n")
    cli.chmod(0o700)
    dialog = UpdateDialog(Config(comfy_dir=str(tmp_path), update_method="cli"))
    with patch("comfyui_control.update_widgets.QFileDialog.getExistingDirectory", return_value=str(prefix)):
        dialog._browse_python()
    dialog._accept()
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert dialog.result_config.interpreter() == str(prefix / "bin/python")
