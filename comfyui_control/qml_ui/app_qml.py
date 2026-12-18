"""PySide6 Qt Quick (QML) desktop entrypoint for MDR Render / ComfyUI Control."""
from __future__ import annotations

import os
from pathlib import Path
import sys

from PySide6.QtCore import QEvent, QLockFile, Qt, QUrl
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWidgets import QApplication, QMessageBox

from .. import __version__
from ..app import application_icon, apply_application_style
from ..config import Config, config_path
from .dialogs_vm import DialogsViewModel, QrImageProvider
from .main_vm import MainViewModel
from .settings_vm import SettingsViewModel
from .tokens import MdrThemeTokens

QML_DIR = Path(__file__).resolve().parent / "qml"
_STYLE_SET = False


def _ensure_qml_style() -> None:
    global _STYLE_SET
    if not _STYLE_SET:
        os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
        QQuickStyle.setStyle("Basic")
        _STYLE_SET = True


def create_qml_desktop_session(
    config: Config,
    *,
    first_run: bool = False,
    load_error: str = "",
    enable_tray: bool = True,
    enable_mobile_autostart: bool = True,
    hardware_reader=None,
):
    """Build QQmlApplicationEngine + ViewModels and load MainWindow.qml cleanly."""
    _ensure_qml_style()

    tokens = MdrThemeTokens()
    settings_vm = SettingsViewModel()
    dialogs_vm = DialogsViewModel()
    main_vm = MainViewModel(
        config,
        settings_vm,
        dialogs_vm,
        first_run=first_run,
        load_error=load_error,
        enable_tray=enable_tray,
        enable_mobile_autostart=enable_mobile_autostart,
        hardware_reader=hardware_reader,
    )

    engine = QQmlApplicationEngine()
    tokens.setParent(engine)
    settings_vm.setParent(engine)
    dialogs_vm.setParent(engine)
    main_vm.setParent(engine)
    engine.addImageProvider("mdrqrcode", QrImageProvider())
    engine.setInitialProperties(
        {
            "theme": tokens,
            "mainVm": main_vm,
            "settingsVm": settings_vm,
            "dialogsVm": dialogs_vm,
        }
    )
    engine.load(QUrl.fromLocalFile(str(QML_DIR / "MainWindow.qml")))
    if not engine.rootObjects():
        raise RuntimeError(f"Failed to load QML MainWindow from {QML_DIR / 'MainWindow.qml'}")

    root_window = engine.rootObjects()[0]
    assert isinstance(root_window, QQuickWindow) or hasattr(root_window, "close")

    def _restore() -> None:
        states = root_window.windowStates()
        root_window.setWindowStates(states & ~Qt.WindowState.WindowMinimized)
        root_window.show()
        root_window.raise_()
        root_window.requestActivate()

    main_vm.restoreWindowRequested.connect(_restore)
    main_vm.hideWindowRequested.connect(root_window.hide)

    return engine, root_window, tokens, main_vm, settings_vm, dialogs_vm


def qml_desktop_main(argv=None) -> int:
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    QQuickStyle.setStyle("Basic")

    app = QApplication.instance() or QApplication(sys.argv if argv is None else argv)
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

    apply_application_style(config.application_style)
    configured = bool(config.comfy_dir.strip()) and (config.directory / "main.py").is_file()

    engine, root_window, tokens, main_vm, settings_vm, dialogs_vm = create_qml_desktop_session(
        config,
        first_run=not configured,
        load_error=load_error,
    )
    main_vm.quitRequested.connect(app.quit)

    result = app.exec()
    engine.deleteLater()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    lock.unlock()
    return result
