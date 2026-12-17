"""Tests for the MDR Render native Qt prototype redesign."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import pytest
from shiboken6 import isValid

from PySide6.QtCore import QAbstractAnimation, QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QMouseEvent, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication, QDialog, QFrame, QMenu, QMessageBox, QPushButton, QScrollArea,
    QStyleFactory, QSystemTrayIcon,
)

from comfyui_control.app import MainWindow, SettingsDialog
from comfyui_control.config import Config
from comfyui_control.diagnostics import CrashHistory
from comfyui_control.flag_widgets import LaunchScriptDialog
from comfyui_control.mdr_motion import (
    BAR_EASE_MS, COLLAPSE_MS, CONSOLE_REVEAL_MS, MENU_IN_MS, MENU_OUT_MS, REDUCED_FADE_MS,
    ActivityButton, ActivityProgressBar, SmoothProgressBar, StatusPill,
    install_popup_motion, is_reduced_motion, motion_bus, set_reduced_motion,
)
from comfyui_control.mdr_theme import PANEL_RADIUS, WINDOW_BG, build_mdr_stylesheet
from comfyui_control.mobile.runtime import MobileRuntime
from comfyui_control.mobile.settings import MobileSettings
from comfyui_control.mobile_widgets import MobileDialog
from comfyui_control.recovery_widgets import CrashDialog
from comfyui_control.setup import InstallDialog, WelcomeDialog
from comfyui_control.update_widgets import UpdateDialog
from comfyui_control.window_chrome import EDGE_MARGIN, MdrTitleBar
from comfyui_control.workflow_widgets import WorkflowInstallDialog


class _StubComfyAPI:
    def __init__(self, ready=True):
        self.ready = ready
        self.paths = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                owner.paths.append(self.path)
                self.send_response(200 if owner.ready else 503)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                payload = {'system': {'os': 'linux'}, 'devices': []} if owner.ready else {'error': 'starting'}
                try:
                    self.wfile.write(json.dumps(payload).encode())
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.url = f'http://127.0.0.1:{self.server.server_address[1]}/'
        self.thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=0.01), daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.thread.join(timeout=2)
        self.server.server_close()


def test_process_state_distinguishes_running_from_webui_ready(app, tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'cfg'))
    (tmp_path / 'main.py').touch()
    window = MainWindow(Config(comfy_dir=str(tmp_path), monitoring_enabled=False))

    assert 'Stopped' in window.status.text()
    assert window.status.property('tone') == 'muted'
    assert window.open_comfy_button.property('variant') == 'accent-outline'

    window.controller.state = 'starting'
    window._state_changed('starting')
    assert 'Starting' in window.status.text()
    assert window.status.property('tone') == 'warning'
    assert 'Ready' not in window.status.text()

    # Running process without verified WebUI readiness must NOT claim Ready.
    window.controller.state = 'running'
    window._state_changed('running')
    assert 'Process running' in window.status.text()
    assert window.status.property('tone') == 'warning'
    assert 'waiting for ComfyUI WebUI' in window.status_detail.text()
    assert window.open_comfy_button.property('variant') == 'accent-outline'

    # Verified WebUI readiness promotes to green Ready + primary blue Open ComfyUI.
    window.set_webui_ready(True)
    assert 'Ready' in window.status.text()
    assert window.status.property('tone') == 'ready'
    assert window.open_comfy_button.property('variant') == 'primary'

    # Leaving running clears readiness.
    window.controller.state = 'stopping'
    window._state_changed('stopping')
    assert 'Stopping' in window.status.text()
    assert not window._webui_ready

    window.controller.state = 'updating'
    window._state_changed('updating')
    assert 'Updating' in window.status.text()
    assert window.status.property('tone') == 'accent'

    window._crashed({'summary': 'ComfyUI crashed (exit 1).'})
    window.controller.state = 'crashed'
    window._state_changed('crashed')
    assert 'Failed' in window.status.text()
    assert window.status.property('tone') == 'error'

    window.controller.state = 'restarting'
    window._state_changed('restarting')
    assert 'Restarting' in window.status.text()
    assert window.status.property('tone') == 'warning'
    window.controller.state = 'stopped'
    window.close()


def test_real_readiness_probe_transitions_running_to_ready(app, tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'cfg'))
    (tmp_path / 'main.py').touch()
    stub = _StubComfyAPI(ready=False)
    try:
        MobileSettings(enabled=False, comfy_url=stub.url).save()
        window = MainWindow(Config(comfy_dir=str(tmp_path), monitoring_enabled=False))
        window.controller.process = object()
        window.controller.state = 'running'
        window._state_changed('running')

        deadline = time.monotonic() + 3
        while not stub.paths and time.monotonic() < deadline:
            QTest.qWait(20)
        assert '/system_stats' in stub.paths
        assert not window._webui_ready
        assert 'Process running' in window.status.text()

        stub.ready = True
        deadline = time.monotonic() + 3
        while not window._webui_ready and time.monotonic() < deadline:
            QTest.qWait(20)
        assert window._webui_ready
        assert 'Ready' in window.status.text()

        window.controller.process = None
        window.controller.state = 'stopped'
        window._state_changed('stopped')
        window.close()
    finally:
        stub.close()


def test_open_comfy_button_verifies_readiness_and_cancels_on_close(app, tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'cfg'))
    (tmp_path / 'main.py').touch()
    stub = _StubComfyAPI(ready=True)
    try:
        MobileSettings(enabled=False, comfy_url=stub.url).save()
        window = MainWindow(Config(comfy_dir=str(tmp_path), monitoring_enabled=False))
        opened = []
        window.webui_opener.open_url = lambda url: opened.append(url.toString()) or True
        window.open_comfy_button.click()
        deadline = time.monotonic() + 3
        while window.webui_opener.busy and time.monotonic() < deadline:
            QTest.qWait(15)
        assert opened == [stub.url]
        window.close()
    finally:
        stub.close()


def test_telemetry_shows_unavailable_when_missing_and_renders_live_values(app, tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'cfg'))
    (tmp_path / 'main.py').touch()

    class EmptyReader:
        def reset(self):
            pass

        def sample(self, pid):
            return dict(cpu=None, ram_used=None, ram_total=None, process_memory=None, gpus=[])

    monkeypatch.setattr('comfyui_control.monitor_widgets.HardwareReader', EmptyReader)
    window = MainWindow(Config(comfy_dir=str(tmp_path)))
    monitor = window.monitor
    monitor.render()

    assert monitor.gpu_tile.value.text() == 'Unavailable'
    assert monitor.vram_tile.value.text() == 'Unavailable'
    assert monitor.cpu_tile.value.text() == 'Unavailable'
    assert monitor.ram_tile.value.text() == 'Unavailable'
    assert 'Unavailable' in monitor.process_rss_label.text()
    assert monitor.speed_current_tile.value.text() == 'Unavailable'
    assert monitor.speed_avg_tile.value.text() == 'Unavailable'
    assert monitor.elapsed_tile.value.text() == 'Unavailable'
    assert monitor.remaining_tile.value.text() == 'Unavailable'

    # Inject realistic hardware + generation telemetry
    monitor.metrics = dict(
        cpu=34.0,
        ram_used=18 * 1024**3,
        ram_total=64 * 1024**3,
        process_memory=6 * 1024**3,
        gpus=[dict(id='amd-0', name='AMD Radeon RX 7900 XTX', utilization=88.0,
                   vram_used=16 * 1024**3, vram_total=24 * 1024**3, temperature=67.0)],
    )
    monitor.performance.clock = lambda: 104.0
    monitor.performance.event('execution_start', {'prompt_id': 'p1'}, 100.0)
    monitor.performance.event('progress', {'prompt_id': 'p1', 'value': 10, 'max': 20, 'node': '3'}, 100.0)
    monitor.performance.event('progress', {'prompt_id': 'p1', 'value': 12, 'max': 20, 'node': '3'}, 102.0)
    monitor.performance.event('progress', {'prompt_id': 'p1', 'value': 14, 'max': 20, 'node': '3'}, 104.0)
    monitor.render()

    assert monitor.gpu_tile.value.text() == '88%'
    assert monitor.vram_tile.value.text() == '16.0 / 24.0 GiB'
    assert monitor.cpu_tile.value.text() == '34%'
    assert monitor.ram_tile.value.text() == '18.0 / 64.0 GiB'
    assert '6.0 GiB' in monitor.process_rss_label.text()
    assert monitor.generation_badge.text() == 'Generating'
    assert monitor.step_label.text() == 'Step 14 / 20'
    assert monitor.step_percent_label.text() == '70%'
    assert monitor.speed_current_tile.value.text() == '1.00 s/it'
    assert monitor.speed_avg_tile.value.text() == '1.00 s/it'
    assert monitor.elapsed_tile.value.text() == '0:04'
    assert monitor.remaining_tile.value.text() == '0:06'
    window.close()


def test_collapsible_console_toggle_auto_expand_and_copy(app, tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'cfg'))
    (tmp_path / 'main.py').touch()
    window = MainWindow(Config(comfy_dir=str(tmp_path), monitoring_enabled=False))
    window.show()
    QTest.qWait(20)

    assert not window.console_toggle.isChecked()
    assert not window.console_body.isVisible()

    window.console_toggle.click()
    QTest.qWait(20)
    assert window.console_toggle.isChecked()
    assert window.console_body.isVisible()

    # Copy selected text when selection exists, or full text when empty
    window.log.append_output('\nline-alpha\nline-beta\n')
    window._copy_console()
    assert 'line-beta' in QApplication.clipboard().text()

    cursor = window.log.textCursor()
    cursor.setPosition(0)
    cursor.setPosition(5, cursor.MoveMode.KeepAnchor)
    window.log.setTextCursor(cursor)
    window._copy_console()
    assert QApplication.clipboard().text() == 'Ready'

    window.set_console_expanded(False)
    assert not window.console_body.isVisible()

    # Crash auto-opens the console for debugging
    window._crashed({'summary': 'ComfyUI crashed (exit 2).'})
    assert window.console_toggle.isChecked()
    assert window.console_body.isVisible()
    window.close()


def test_title_bar_controls_drag_resize_edges_and_native_fallback(app, tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'cfg'))
    (tmp_path / 'main.py').touch()
    window = MainWindow(Config(comfy_dir=str(tmp_path), monitoring_enabled=False))
    window.show()
    QTest.qWait(20)

    tb = window.title_bar
    assert tb.title_label.text() == 'MDR Render'
    assert window.window_chrome.custom_frame_active
    assert tb.controls_visible()
    assert tb.minimize_button.accessibleName() == 'Minimize'
    assert tb.maximize_button.accessibleName() == 'Maximize'
    assert tb.close_button.accessibleName() == 'Close'
    assert tb.minimize_button.toolTip()
    assert tb.maximize_button.toolTip()
    assert tb.close_button.toolTip()

    # Press without drag does not trigger startSystemMove(); dragging past threshold does and never fakes window.move().
    handle = window.windowHandle()
    assert handle is not None
    drag_start = QPointF(tb.width() / 2, tb.height() / 2)
    drag_end = QPointF(tb.width() / 2 + 12, tb.height() / 2 + 4)
    with patch.object(handle, 'startSystemMove', return_value=True) as system_move, patch.object(window, 'move') as fake_move:
        press = QMouseEvent(
            QEvent.Type.MouseButtonPress,
            drag_start,
            drag_start,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        tb.mousePressEvent(press)
        system_move.assert_not_called()

        move = QMouseEvent(
            QEvent.Type.MouseMove,
            drag_end,
            drag_end,
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        tb.mouseMoveEvent(move)
        system_move.assert_called_once()
        fake_move.assert_not_called()

        release = QMouseEvent(
            QEvent.Type.MouseButtonRelease,
            drag_end,
            drag_end,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        tb.mouseReleaseEvent(release)

    # Double-click toggles maximize/restore and updates button metadata
    dbl = QMouseEvent(
        QEvent.Type.MouseButtonDblClick,
        drag_start,
        drag_start,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    tb.mouseDoubleClickEvent(dbl)
    QTest.qWait(20)
    assert window.isMaximized()
    assert tb.maximize_button.accessibleName() == 'Restore'
    tb.toggle_maximize()
    QTest.qWait(20)
    assert not window.isMaximized()
    assert tb.maximize_button.accessibleName() == 'Maximize'

    # Edge & corner resize detection + startSystemResize
    chrome = window.window_chrome
    w, h = window.width(), window.height()
    assert chrome.resize_edges_at(QPoint(1, 1)) == (Qt.Edge.LeftEdge | Qt.Edge.TopEdge)
    assert chrome.resize_edges_at(QPoint(w - 1, h - 1)) == (Qt.Edge.RightEdge | Qt.Edge.BottomEdge)
    assert chrome.resize_edges_at(QPoint(w // 2, h - 1)) == Qt.Edge.BottomEdge
    assert chrome.resize_edges_at(QPoint(w // 2, h // 2)) == Qt.Edges(0)
    with patch.object(handle, 'startSystemResize', return_value=True) as system_resize:
        edge_press = QMouseEvent(
            QEvent.Type.MouseButtonPress,
            QPointF(EDGE_MARGIN - 2, h / 2),
            QPointF(EDGE_MARGIN - 2, h / 2),
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        assert chrome.eventFilter(window, edge_press) is True
        system_resize.assert_called_once_with(Qt.Edge.LeftEdge)

    # Close button preserves close-to-tray behavior and custom rounded frame on restore
    with patch.object(QSystemTrayIcon, 'isSystemTrayAvailable', return_value=True), \
         patch.object(QSystemTrayIcon, 'show', return_value=None), \
         patch.object(window, '_close_choice', return_value='tray'):
        tb.close_button.click()
        assert not window.isVisible()
        assert not window._closing
    window._restore_window()
    QTest.qWait(20)
    assert window.isVisible()
    assert window.window_chrome.custom_frame_active
    assert window.window_frame.active_corner_radius == PANEL_RADIUS

    # Runtime fallback if compositor refuses startSystemMove()
    with patch('comfyui_control.window_chrome.QApplication.platformName', return_value='wayland'), \
         patch.object(handle, 'startSystemMove', return_value=False):
        press = QMouseEvent(
            QEvent.Type.MouseButtonPress,
            drag_start,
            drag_start,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        move = QMouseEvent(
            QEvent.Type.MouseMove,
            drag_end,
            drag_end,
            Qt.MouseButton.NoButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        tb.mousePressEvent(press)
        tb.mouseMoveEvent(move)
    assert chrome.native_fallback_active
    assert not tb.controls_visible()
    assert window.window_frame.active_corner_radius == 0
    window.close()

    # Explicit environment variable fallback
    monkeypatch.setenv('COMFYUI_CONTROL_NATIVE_TITLEBAR', '1')
    fallback_window = MainWindow(Config(comfy_dir=str(tmp_path), monitoring_enabled=False))
    assert fallback_window.window_chrome.native_fallback_active
    assert not fallback_window.title_bar.controls_visible()
    assert not (fallback_window.windowFlags() & Qt.WindowType.FramelessWindowHint)
    fallback_window.close()


@pytest.mark.parametrize('size', [(920, 740), (620, 740)])
def test_responsive_layout_bounds_and_reflow(app, tmp_path, monkeypatch, size):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'cfg'))
    (tmp_path / 'main.py').touch()
    window = MainWindow(Config(comfy_dir=str(tmp_path)))
    window.resize(*size)
    window.show()
    QTest.qWait(30)

    w, h = size
    expected_narrow = w < 700
    assert window.monitor._compact_columns is expected_narrow
    assert window.open_comfy_button.mapTo(window, QPoint(window.open_comfy_button.width(), 0)).x() <= w
    assert window.main_scroll.mapTo(window, QPoint(0, window.main_scroll.height())).y() <= window.console_card.mapTo(window, QPoint(0, 0)).y()
    assert window.console_card.mapTo(window, QPoint(0, window.console_card.height())).y() <= h
    window.close()


def test_floating_window_has_transparent_14px_corners_and_flush_maximized_edges(app, tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'cfg'))
    (tmp_path / 'main.py').touch()
    window = MainWindow(Config(comfy_dir=str(tmp_path), monitoring_enabled=False))
    window.resize(920, 740)
    window.show()
    QTest.qWait(30)

    assert window.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    assert window.window_frame.active_corner_radius == PANEL_RADIUS
    floating_img = window.grab().toImage()
    w, h = floating_img.width(), floating_img.height()
    assert QColor(floating_img.pixelColor(0, 0)).alpha() == 0
    assert QColor(floating_img.pixelColor(w - 1, 0)).alpha() == 0
    assert QColor(floating_img.pixelColor(0, h - 1)).alpha() == 0
    assert QColor(floating_img.pixelColor(w - 1, h - 1)).alpha() == 0
    assert QColor(floating_img.pixelColor(w // 2, h // 2)).alpha() == 255

    window.showMaximized()
    QTest.qWait(30)
    assert window.window_frame.active_corner_radius == 0
    max_img = window.grab().toImage()
    mw, mh = max_img.width(), max_img.height()
    assert QColor(max_img.pixelColor(0, 0)).alpha() == 255
    assert QColor(max_img.pixelColor(mw - 1, 0)).alpha() == 255
    assert QColor(max_img.pixelColor(0, mh - 1)).alpha() == 255
    assert QColor(max_img.pixelColor(mw - 1, mh - 1)).alpha() == 255

    window.showNormal()
    QTest.qWait(30)
    assert window.window_frame.active_corner_radius == PANEL_RADIUS

    window.window_chrome.set_native_fallback(True)
    QTest.qWait(30)
    assert not window.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    assert window.window_frame.active_corner_radius == 0
    native_img = window.grab().toImage()
    nw, nh = native_img.width(), native_img.height()
    assert QColor(native_img.pixelColor(0, 0)).alpha() == 255
    assert QColor(native_img.pixelColor(nw - 1, nh - 1)).alpha() == 255
    window.close()


def test_secondary_dialogs_use_shared_mdr_theme_and_keep_contracts(app, tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'cfg'))
    (tmp_path / 'main.py').touch()
    config = Config(comfy_dir=str(tmp_path))
    config.save()
    saved_before = (tmp_path / 'cfg' / 'comfyui-control' / 'config.json').read_text(encoding='utf-8')

    history = CrashHistory()
    history.record(1, 'NormalExit', 'python -u main.py', tmp_path)
    runtime = MobileRuntime()

    dialogs = [
        SettingsDialog(config),
        LaunchScriptDialog(config),
        WelcomeDialog(),
        InstallDialog(),
        UpdateDialog(config),
        CrashDialog(history),
        MobileDialog(runtime, config),
        WorkflowInstallDialog(tmp_path, 'http://127.0.0.1:1'),
    ]
    try:
        for dialog in dialogs:
            assert isinstance(dialog, QDialog)
            assert dialog.palette().color(QPalette.ColorRole.Window).name().lower() == WINDOW_BG.lower()
            assert dialog.styleSheet()
            assert any(
                btn.property('variant') == 'primary'
                for btn in dialog.findChildren(QPushButton)
            ) or isinstance(dialog, CrashDialog)
    finally:
        for dialog in dialogs:
            dialog.close()
            dialog.deleteLater()
        runtime.stop()
        app.processEvents()

    assert (tmp_path / 'cfg' / 'comfyui-control' / 'config.json').read_text(encoding='utf-8') == saved_before


def test_expanded_console_layout_scroll_clipping_and_follow_tail(app, tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'cfg'))
    (tmp_path / 'main.py').touch()
    window = MainWindow(Config(comfy_dir=str(tmp_path), monitoring_enabled=True, monitor_expanded=False))
    window.resize(920, 740)
    window.show()
    QTest.qWait(30)

    long_log = '\n'.join(f'Line {i:03d}: step execution sample output ' + ('x' * 70) for i in range(150)) + '\n'
    window.log.append_output(long_log)
    window.set_console_expanded(True)
    QTest.qWait(CONSOLE_REVEAL_MS + 40)

    # Normal size: dedicated bottom dock stays below main_scroll, scrolls internally, follows tail, and clips corners.
    assert window.console_body.isVisible()
    assert window.console_card.height() <= 240
    scroll_bottom = window.main_scroll.mapTo(window, QPoint(0, window.main_scroll.height())).y()
    console_top = window.console_card.mapTo(window, QPoint(0, 0)).y()
    assert scroll_bottom <= console_top
    assert window.console_card.mapTo(window, QPoint(0, window.console_card.height())).y() <= window.height()
    vscroll = window.log.verticalScrollBar()
    assert vscroll.maximum() > 0
    assert vscroll.value() >= vscroll.maximum() - 4

    # Manual scroll-up + keyboard scroll + follow-tail preservation
    vscroll.setValue(0)
    window.log.append_output('Tail line while scrolled up\n')
    assert vscroll.value() == 0
    window.log.setFocus()
    QTest.keyClick(window.log, Qt.Key.Key_PageDown)
    assert vscroll.value() > 0
    QTest.keyClick(window.log, Qt.Key.Key_End, Qt.KeyboardModifier.ControlModifier)
    assert vscroll.value() >= vscroll.maximum() - 2
    window.log.append_output('Tail line when at bottom\n')
    assert vscroll.value() >= vscroll.maximum() - 4

    # Selection & copy still work
    cursor = window.log.textCursor()
    cursor.setPosition(0)
    cursor.setPosition(8, cursor.MoveMode.KeepAnchor)
    window.log.setTextCursor(cursor)
    window._copy_console()
    assert QApplication.clipboard().text() == window.log.toPlainText()[:8]

    img_920 = window.grab().toImage()
    w, h = img_920.width(), img_920.height()
    for cx, cy in ((0, 0), (3, 3), (w - 1, 0), (w - 4, 3), (0, h - 1), (3, h - 4), (w - 1, h - 1), (w - 4, h - 4)):
        assert QColor(img_920.pixelColor(cx, cy)).alpha() == 0

    # Minimum supported size (580x400): hero controls stay uncrushed, compact header offers separate log panel cleanly.
    window.resize(580, 400)
    QTest.qWait(40)
    assert window.hero_card.height() >= 120
    assert window.start_stop.height() >= 30
    assert window.main_scroll.verticalScrollBar().maximum() > 0
    assert window.console_card.height() <= 56
    assert window.main_scroll.mapTo(window, QPoint(0, window.main_scroll.height())).y() <= window.console_card.mapTo(window, QPoint(0, 0)).y()
    assert window.console_panel.isVisible()
    img_min = window.grab().toImage()
    mw, mh = img_min.width(), img_min.height()
    for cx, cy in ((0, 0), (3, 3), (mw - 1, 0), (0, mh - 1), (mw - 1, mh - 1), (mw - 4, mh - 4)):
        assert QColor(img_min.pixelColor(cx, cy)).alpha() == 0

    # Maximized: console height stays capped and corners turn opaque flush
    window.showMaximized()
    QTest.qWait(40)
    assert window.console_card.height() <= 260
    assert window.window_frame.active_corner_radius == 0
    img_max = window.grab().toImage()
    assert QColor(img_max.pixelColor(img_max.width() - 1, img_max.height() - 1)).alpha() == 255
    window.close()


def test_settings_dialog_uses_custom_mdr_titlebar_and_preserves_contract(app, tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'cfg'))
    (tmp_path / 'main.py').touch()
    config = Config(comfy_dir=str(tmp_path))
    config.save()

    dialog = SettingsDialog(config)
    dialog.show()
    QTest.qWait(30)
    try:
        assert isinstance(dialog.title_bar, MdrTitleBar)
        assert dialog.title_bar.title_label.text() == 'Settings'
        assert dialog.window_chrome.custom_frame_active
        assert dialog.window_frame.active_corner_radius == PANEL_RADIUS
        assert bool(dialog.windowFlags() & Qt.WindowType.Dialog)
        assert not dialog.title_bar.minimize_button.isVisible()
        assert not dialog.title_bar.maximize_button.isVisible()
        assert dialog.title_bar.close_button.isVisible()

        img = dialog.grab().toImage()
        w, h = img.width(), img.height()
        assert QColor(img.pixelColor(0, 0)).alpha() == 0
        assert QColor(img.pixelColor(w - 1, h - 1)).alpha() == 0
        assert QColor(img.pixelColor(w // 2, h // 2)).alpha() == 255

        # Drag threshold invokes startSystemMove(); double-click does not maximize a dialog without maximize button.
        handle = dialog.windowHandle()
        assert handle is not None
        tb = dialog.title_bar
        start = QPointF(tb.width() / 2, tb.height() / 2)
        end = QPointF(tb.width() / 2 + 12, tb.height() / 2 + 4)
        with patch.object(handle, 'startSystemMove', return_value=True) as sys_move:
            tb.mousePressEvent(QMouseEvent(QEvent.Type.MouseButtonPress, start, start, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
            tb.mouseMoveEvent(QMouseEvent(QEvent.Type.MouseMove, end, end, Qt.MouseButton.NoButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
            tb.mouseReleaseEvent(QMouseEvent(QEvent.Type.MouseButtonRelease, end, end, Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
            sys_move.assert_called_once()
        tb.mouseDoubleClickEvent(QMouseEvent(QEvent.Type.MouseButtonDblClick, start, start, Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
        assert not dialog.isMaximized()

        # Close button rejects without saving
        tb.close_button.click()
        assert dialog.result() == QDialog.DialogCode.Rejected
    finally:
        dialog.close()
        dialog.deleteLater()

    # Escape rejects without saving
    esc_dialog = SettingsDialog(config)
    esc_dialog.show()
    QTest.qWait(20)
    QTest.keyClick(esc_dialog, Qt.Key.Key_Escape)
    assert esc_dialog.result() == QDialog.DialogCode.Rejected
    esc_dialog.deleteLater()

    # Native titlebar fallback hides custom titlebar buttons and keeps Dialog flags
    monkeypatch.setenv('COMFYUI_CONTROL_NATIVE_TITLEBAR', '1')
    native_dialog = SettingsDialog(config)
    assert native_dialog.window_chrome.native_fallback_active
    assert not native_dialog.title_bar.controls_visible()
    assert not (native_dialog.windowFlags() & Qt.WindowType.FramelessWindowHint)
    native_dialog.close()
    native_dialog.deleteLater()


def test_motion_timings_and_reduced_motion_fallback(app, tmp_path, monkeypatch):
    assert MENU_IN_MS == 150
    assert MENU_OUT_MS == 100
    assert COLLAPSE_MS == 200

    cfg_dir = tmp_path / 'kde_cfg'
    cfg_dir.mkdir(parents=True)
    kdeglobals = cfg_dir / 'kdeglobals'
    kdeglobals.write_text('[KDE]\nAnimationDurationFactor=0\n', encoding='utf-8')
    monkeypatch.setenv('XDG_CONFIG_HOME', str(cfg_dir))
    monkeypatch.delenv('COMFYUI_CONTROL_REDUCED_MOTION', raising=False)

    set_reduced_motion(None)
    assert is_reduced_motion() is True

    kdeglobals.write_text('[KDE]\nAnimationDurationFactor=1\n', encoding='utf-8')
    assert is_reduced_motion() is False

    seen = []
    conn = motion_bus().reduced_motion_changed.connect(seen.append)
    try:
        set_reduced_motion(True)
        assert is_reduced_motion() is True
        set_reduced_motion(False)
        assert is_reduced_motion() is False
        assert seen == [True, False]
    finally:
        motion_bus().reduced_motion_changed.disconnect(conn)
        set_reduced_motion(None)


def _make_window(tmp_path):
    (tmp_path / 'main.py').touch()
    return MainWindow(Config(comfy_dir=str(tmp_path), monitoring_enabled=True, monitor_expanded=False))


def test_popup_motion_in_out_and_immediate_keyboard_responsiveness(app, tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'cfg'))
    set_reduced_motion(False)
    window = _make_window(tmp_path)
    window.resize(920, 740)
    window.show()
    QTest.qWait(30)
    try:
        menu = QMenu(window)
        act1 = menu.addAction('Copy line')
        act2 = menu.addAction('Select all')
        motion = install_popup_motion(menu, window)
        dlg = SettingsDialog(window.controller.config, window)
        assert dlg.mode.view().window().findChild(type(motion)) is not None
        dlg.deleteLater()

        menu.popup(window.mapToGlobal(QPoint(80, 120)))
        app.processEvents()
        assert menu.isVisible()
        assert motion._in_anim is not None
        assert motion._in_anim.duration() == MENU_IN_MS

        # Keyboard navigation remains responsive while show animation is active.
        QTest.keyClick(menu, Qt.Key.Key_Down)
        QTest.keyClick(menu, Qt.Key.Key_Down)
        app.processEvents()
        assert menu.activeAction() in (act1, act2)

        # Escape dismisses menu immediately while non-blocking ghost fades out.
        QTest.keyClick(menu, Qt.Key.Key_Escape)
        app.processEvents()
        assert not menu.isVisible()
        assert motion.last_ghost is not None
        assert motion.last_ghost._anim.duration() == MENU_OUT_MS
        assert motion.last_ghost.isVisible()
        QTest.qWait(MENU_OUT_MS + 60)
        assert (not isValid(motion.last_ghost)) or (not motion.last_ghost.isVisible())

        set_reduced_motion(True)
        menu.popup(window.mapToGlobal(QPoint(80, 120)))
        app.processEvents()
        assert motion._in_anim.duration() == REDUCED_FADE_MS
        menu.hide()
        app.processEvents()
        assert not menu.isVisible()
    finally:
        set_reduced_motion(None)
        window._closing = True
        window.close()


def test_collapsible_container_easing_clipping_and_smooth_reversal(app, tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'cfg'))
    set_reduced_motion(False)
    window = _make_window(tmp_path)
    window.resize(920, 740)
    window.show()
    QTest.qWait(30)
    try:
        tools_box = window.tools_collapsible
        assert not tools_box.isVisible()
        assert tools_box.height() == 0

        # Expand tools drawer: animates smoothly over ~200ms rather than jumping.
        window.tools_toggle.setChecked(True)
        QTest.qWait(65)
        app.processEvents()
        mid_h = tools_box.height()
        target_h = tools_box._target_height()
        assert 0 < mid_h < target_h
        assert tools_box.content.isVisible()

        # Reversing mid-flight starts a smooth proportional collapse without queuing or clipping issues.
        window.tools_toggle.setChecked(False)
        app.processEvents()
        assert not window.tools_drawer.isVisible()
        assert tools_box._anim.state() == QAbstractAnimation.State.Running
        QTest.qWait(COLLAPSE_MS + 80)
        app.processEvents()
        assert not tools_box.isVisible()
        assert tools_box.height() == 0

        # Console reveal inside stationary dock + reduced-motion instant toggle.
        window.set_console_expanded(True)
        assert window.console_body.isVisible()
        assert window.console_reveal.is_animating()
        QTest.qWait(CONSOLE_REVEAL_MS + 60)
        app.processEvents()
        assert 152 <= window.console_card.height() <= 240

        set_reduced_motion(True)
        window.set_console_expanded(False)
        app.processEvents()
        assert not window.console_body.isVisible()
        assert not window.console_reveal.is_animating()
    finally:
        set_reduced_motion(None)
        window._closing = True
        window.close()


def test_forever_vistas_toast_bayer_dither_wave_and_settle(app, tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'cfg'))
    set_reduced_motion(False)
    window = _make_window(tmp_path)
    window.resize(920, 740)
    window.show()
    QTest.qWait(30)
    try:
        toast = window.show_toast('Render queued', subtitle='Bayer dither sweep', tone='info', duration_ms=5000)
        app.processEvents()
        assert toast.isVisible()
        assert toast.is_wave_active()

        # Wait for entry fade to reach full opacity, then inspect Bayer stipple sweep vs settled frame.
        QTest.qWait(220)
        toast.set_wave_progress_for_preview(0.45)
        app.processEvents()
        mid_img = toast.grab().toImage()
        toast.set_wave_progress_for_preview(1.0)
        app.processEvents()
        settled_img = toast.grab().toImage()
        diff_pixels = sum(
            1
            for y in range(2, mid_img.height() - 2, 2)
            for x in range(2, mid_img.width() - 2, 2)
            if mid_img.pixelColor(x, y) != settled_img.pixelColor(x, y)
        )
        assert diff_pixels > 20
        assert not toast.is_wave_active()

        # Escape dismisses immediately with no linger.
        QTest.keyClick(toast, Qt.Key.Key_Escape)
        QTest.qWait(180)
        app.processEvents()
        assert window.toast_host.current_toast is None

        # Reduced motion skips the Bayer wave cleanly.
        set_reduced_motion(True)
        reduced_toast = window.show_toast('Reduced', subtitle='Static entry', tone='success', duration_ms=5000)
        app.processEvents()
        assert not reduced_toast.is_wave_active()
        assert reduced_toast.wave_progress() == 1.0
    finally:
        set_reduced_motion(None)
        window._closing = True
        window.close()


def test_runtime_and_generation_status_activity_lights(app, tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'cfg'))
    set_reduced_motion(False)
    window = _make_window(tmp_path)
    window.resize(920, 740)
    window.show()
    QTest.qWait(30)
    try:
        # Stopped is solid and never runs an idle timer.
        window.controller.state = 'stopped'
        window._state_changed('stopped')
        assert window.status.activity_mode() == 'solid'
        assert not window.status.is_animating()

        # Starting -> pulse, Updating -> scan, Ready -> solid, Crashed -> solid.
        window.controller.state = 'starting'
        window._state_changed('starting')
        assert window.status.activity_mode() == 'pulse'
        assert window.status.is_animating()

        window.controller.state = 'updating'
        window._state_changed('updating')
        assert window.status.activity_mode() == 'scan'
        assert window.status.is_animating()

        window.controller.state = 'running'
        window._state_changed('running')
        window.set_webui_ready(True)
        assert window.status.activity_mode() == 'solid'
        assert not window.status.is_animating()

        # Generation progress drives badge & bar scan, and stops when complete/hidden/minimized/reduced.
        now = time.monotonic()
        perf = window.monitor.performance
        perf.clock = time.monotonic
        perf.event('execution_start', {'prompt_id': 'job-1'}, now - 4.0)
        perf.event('progress', {'prompt_id': 'job-1', 'value': 5, 'max': 20, 'node': '3'}, now)
        window.monitor.render()
        assert window.monitor.generation_badge.activity_mode() == 'scan'
        assert window.monitor.generation_badge.is_animating()
        assert window.monitor.generation_progress.activity_mode() == 'progress_scan'
        assert window.monitor.generation_progress.is_animating()

        # Minimized / hidden pauses all activity timers without changing logical mode.
        window.showMinimized()
        app.processEvents()
        assert not window.monitor.generation_badge.is_animating()
        assert not window.monitor.generation_progress.is_animating()

        window.showNormal()
        app.processEvents()
        assert window.monitor.generation_badge.is_animating()

        # Reduced motion pauses activity timers too.
        set_reduced_motion(True)
        assert not window.monitor.generation_badge.is_animating()
        assert not window.monitor.generation_progress.is_animating()
        set_reduced_motion(False)
        assert window.monitor.generation_badge.is_animating()

        # Completion stops activity loop immediately.
        perf.finish('complete', time.monotonic())
        window.monitor.render()
        assert window.monitor.generation_badge.activity_mode() == 'solid'
        assert not window.monitor.generation_badge.is_animating()
        assert window.monitor.generation_progress.activity_mode() == 'solid'
        assert not window.monitor.generation_progress.is_animating()
    finally:
        set_reduced_motion(None)
        window._closing = True
        window.close()


def test_legacy_nfs_profile_shows_pre_launch_output_path_banner_and_confirmation(app, tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'cfg'))
    comfy = tmp_path / 'ComfyUI'
    comfy.mkdir()
    (comfy / 'main.py').touch()
    mounted = tmp_path / 'mnt' / 'nas-out'
    mounted.mkdir(parents=True)
    cfg_dir = tmp_path / 'cfg' / 'comfyui-control'
    cfg_dir.mkdir(parents=True)
    (cfg_dir / 'config.json').write_text(json.dumps({
        'comfy_dir': str(comfy),
        'output_dir': str(mounted),
        'nfs_enabled': True,
        'nfs_server': '192.0.2.10',
        'nfs_export': '/images',
        'update_method': 'git',
    }))
    loaded = Config.load()
    window = MainWindow(loaded)
    window.show()
    QTest.qWait(20)
    try:
        assert window.legacy_nfs_banner.isVisible()
        assert str(mounted) in window.legacy_nfs_label.text()
        with patch.object(window.controller, 'start') as start_mock, \
             patch('comfyui_control.app.QMessageBox.question', return_value=QMessageBox.StandardButton.Cancel) as ask:
            window._start_stop()
            assert str(mounted) in ask.call_args.args[2]
            start_mock.assert_not_called()
        with patch.object(window.controller, 'start') as start_mock, \
             patch('comfyui_control.app.QMessageBox.question', return_value=QMessageBox.StandardButton.Yes) as ask:
            window._start_stop()
            assert str(mounted) in ask.call_args.args[2]
            start_mock.assert_called_once()
    finally:
        window._closing = True
        window.close()


def test_animated_controls_stay_clipped_and_cover_full_generation_lifecycle(app, tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'cfg'))
    set_reduced_motion(False)
    window = _make_window(tmp_path)
    window.resize(920, 740)
    window.show()
    QTest.qWait(30)
    try:
        assert isinstance(window.status, StatusPill)
        assert isinstance(window.mobile_status, StatusPill)
        assert isinstance(window.monitor.runtime_badge, StatusPill)
        assert isinstance(window.monitor.generation_badge, StatusPill)
        assert isinstance(window.open_comfy_button, ActivityButton)
        assert isinstance(window.update, ActivityButton)

        # Open ComfyUI busy & Update active drive ActivityButton pulse/scan without rectangular spill.
        window._webui_opener_busy(True)
        assert window.open_comfy_button.activity_mode() == 'pulse'
        assert not window.open_comfy_button.is_animating()  # Disabled button stays still & readable.
        window.open_comfy_button.setEnabled(True)
        assert window.open_comfy_button.is_animating()
        window.open_comfy_button._phase = 0.4
        app.processEvents()
        card_img = window.hero_card.grab().toImage()
        panel_bg = card_img.pixelColor(2, 2)
        btn_geo = window.open_comfy_button.geometry()
        assert card_img.pixelColor(btn_geo.left(), btn_geo.top()) == panel_bg
        assert card_img.pixelColor(btn_geo.right(), btn_geo.top()) == panel_bg
        window._webui_opener_busy(False)
        assert not window.open_comfy_button.is_animating()

        # StatusPill height stays pill-compact (<=34) and outer corners stay panel background (zero spill).
        window.controller.state = 'updating'
        window._state_changed('updating')
        QTest.qWait(40)
        assert window.status.height() <= 34
        assert window.update.activity_mode() == 'scan'
        card_img2 = window.hero_card.grab().toImage()
        status_pos = window.status.mapTo(window.hero_card, QPoint(0, 0))
        assert card_img2.pixelColor(status_pos.x(), status_pos.y()) == card_img2.pixelColor(2, 2)
        pill_img = window.status.grab().toImage()
        assert pill_img.pixelColor(0, 0).blue() < 60

        # Generation lifecycle: idle -> queued -> generating -> failed -> second run -> complete
        perf = window.monitor.performance
        perf.clock = time.monotonic
        perf.reset()
        window.monitor.render()
        assert window.monitor.generation_badge.text() == 'Idle'
        assert not window.monitor.generation_badge.is_animating()

        t0 = time.monotonic()
        perf.event('execution_start', {'prompt_id': 'run-1'}, t0)
        window.monitor.render()
        assert window.monitor.generation_badge.text() == 'Queued'
        assert window.monitor.generation_badge.activity_mode() == 'pulse'
        assert window.monitor.generation_badge.is_animating()
        assert window.monitor.generation_progress.activity_mode() == 'indeterminate_scan'

        perf.event('progress', {'prompt_id': 'run-1', 'value': 10, 'max': 20, 'node': '3'}, t0 + 1.0)
        window.monitor.render()
        assert window.monitor.generation_badge.text() == 'Generating'
        assert window.monitor.generation_badge.activity_mode() == 'scan'
        assert window.monitor.generation_progress.activity_mode() == 'progress_scan'

        perf.event('execution_error', {'prompt_id': 'run-1'}, t0 + 2.0)
        window.monitor.render()
        assert window.monitor.generation_badge.text() == 'Failed'
        assert not window.monitor.generation_badge.is_animating()
        assert not window.monitor.generation_progress.is_animating()

        # Second run transitions cleanly from Failed back into Queued/Generating and settles at Complete.
        perf.event('execution_start', {'prompt_id': 'run-2'}, t0 + 3.0)
        window.monitor.render()
        assert window.monitor.generation_badge.text() == 'Queued'
        assert window.monitor.generation_badge.is_animating()
        perf.event('progress', {'prompt_id': 'run-2', 'value': 12, 'max': 20, 'node': '3'}, t0 + 4.0)
        window.monitor.render()
        assert window.monitor.generation_badge.text() == 'Generating'
        perf.event('execution_success', {'prompt_id': 'run-2'}, t0 + 5.0)
        window.monitor.render()
        assert window.monitor.generation_badge.text() == 'Complete'
        assert not window.monitor.generation_badge.is_animating()
    finally:
        set_reduced_motion(None)
        window._closing = True
        window.close()


def test_smooth_live_bars_ease_without_inventing_data_or_rebuilding_cards(app, tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'cfg'))
    set_reduced_motion(False)
    window = _make_window(tmp_path)
    window.resize(920, 740)
    window.show()
    QTest.qWait(30)
    try:
        gpu_bar = window.monitor.gpu_tile.bar
        vram_bar = window.monitor.vram_tile.bar
        cpu_bar = window.monitor.cpu_tile.bar
        ram_bar = window.monitor.ram_tile.bar
        gen_bar = window.monitor.generation_progress
        assert all(isinstance(bar, SmoothProgressBar) for bar in (gpu_bar, vram_bar, cpu_bar, ram_bar, gen_bar))

        runtime_card_id = id(window.monitor.runtime_card)
        gpu_tile_id = id(window.monitor.gpu_tile)

        window.monitor.metrics = {
            'cpu': 45,
            'ram_used': 32 * 1024**3,
            'ram_total': 64 * 1024**3,
            'process_memory': 4 * 1024**3,
            'gpus': [{'name': 'Test GPU', 'utilization': 80, 'vram_used': 12 * 1024**3, 'vram_total': 24 * 1024**3, 'temperature': 62}],
        }
        window.monitor.render()
        assert id(window.monitor.runtime_card) == runtime_card_id
        assert id(window.monitor.gpu_tile) == gpu_tile_id
        assert window.monitor.gpu_tile.value.text() == '80%'
        assert window.monitor.cpu_tile.value.text() == '45%'
        assert gpu_bar.value() == 80
        assert gpu_bar.is_easing()
        assert 0.0 < gpu_bar.displayed_ratio() < 0.80 or gpu_bar.target_ratio() == 0.80
        QTest.qWait(BAR_EASE_MS + 80)
        assert not gpu_bar.is_easing()
        assert abs(gpu_bar.displayed_ratio() - 0.80) < 0.01

        # Reduced motion snaps immediately instead of easing.
        set_reduced_motion(True)
        window.monitor.metrics['gpus'][0]['utilization'] = 20
        window.monitor.render()
        assert not gpu_bar.is_easing()
        assert abs(gpu_bar.displayed_ratio() - 0.20) < 0.01
    finally:
        set_reduced_motion(None)
        window._closing = True
        window.close()


def test_settings_scrollbar_gutter_matches_surface_and_continuous_scroll(app, tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'cfg'))
    (tmp_path / 'main.py').touch()
    qss = build_mdr_stylesheet()
    assert f'background-color: {WINDOW_BG};' in qss
    assert 'QScrollArea QWidget#qt_scrollarea_vcontainer' in qss

    styles = [name for name in ('Breeze', 'Fusion') if name in QStyleFactory.keys()] or [app.style().objectName()]
    original_style = app.style().objectName()
    try:
        for style_name in styles:
            app.setStyle(QStyleFactory.create(style_name))
            dlg = SettingsDialog(Config(comfy_dir=str(tmp_path)), launch_locked=True)
            dlg.show()
            QTest.qWait(30)
            try:
                area = dlg.settings_scroll
                assert area is dlg.findChild(QScrollArea)
                # All cards including Application and amber warning live inside the one continuous scroll area.
                scroll_widget = area.widget()
                assert dlg.application_style.window() is dlg
                assert area.isAncestorOf(dlg.application_style)
                assert area.isAncestorOf(dlg.launch_contents)
                assert any(f.property('panel') == 'banner-warning' for f in scroll_widget.findChildren(QFrame))

                dsb = area.verticalScrollBar()
                assert dsb.maximum() > 0
                dsb.setValue(dsb.maximum() // 2)
                app.processEvents()
                QTest.qWait(20)
                assert dsb.value() > 0

                # Scrollbar gutter pixels match WINDOW_BG (#121212) cleanly, never pure black #000000.
                img = dlg.grab().toImage()
                top_pt = dsb.mapTo(dlg, QPoint(3, 3))
                bot_pt = dsb.mapTo(dlg, QPoint(3, dsb.height() - 4))
                assert img.pixelColor(top_pt).name() == WINDOW_BG.lower()
                assert img.pixelColor(bot_pt).name() == WINDOW_BG.lower()

                # Keyboard scrolling still works.
                area.setFocus()
                before = dsb.value()
                QTest.keyClick(area, Qt.Key.Key_PageDown)
                app.processEvents()
                assert dsb.value() > before
            finally:
                dlg.close()
                dlg.deleteLater()
    finally:
        app.setStyle(QStyleFactory.create(original_style))


def test_console_dedicated_dock_keeps_dashboard_stationary_and_uses_panel_when_short(app, tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CONFIG_HOME', str(tmp_path / 'cfg'))
    set_reduced_motion(False)
    window = _make_window(tmp_path)
    window.resize(920, 740)
    window.show()
    QTest.qWait(30)
    try:
        window.controller.state = 'running'
        window._state_changed('running')
        window.set_webui_ready(True)
        window.log.append_output('\n'.join(f'Log {i}' for i in range(60)) + '\n')
        app.processEvents()

        msb = window.main_scroll.verticalScrollBar()
        initial_scroll = min(40, msb.maximum())
        msb.setValue(initial_scroll)
        app.processEvents()

        def coords():
            return (
                window.status.mapTo(window, QPoint(0, 0)),
                window.monitor.runtime_card.mapTo(window, QPoint(0, 0)),
                window.monitor.generation_card.mapTo(window, QPoint(0, 0)),
                window.console_toggle.mapTo(window, QPoint(0, 0)),
                window.copy_log_button.mapTo(window, QPoint(0, 0)),
                window.console_card.geometry(),
                msb.value(),
            )

        baseline = coords()
        # Open -> close -> open -> close twice: reference points and scroll position remain exact.
        for _ in range(2):
            window.set_console_expanded(True)
            QTest.qWait(40)
            assert coords() == baseline
            QTest.qWait(CONSOLE_REVEAL_MS + 40)
            assert window.console_body.isVisible()
            assert coords() == baseline

            window.set_console_expanded(False)
            QTest.qWait(40)
            assert not window.console_body.isVisible()
            assert coords() == baseline
            QTest.qWait(CONSOLE_REVEAL_MS + 40)
            assert coords() == baseline

        # Short window switches to compact header strip + separate log panel without moving dashboard.
        window.resize(580, 400)
        QTest.qWait(40)
        assert window.console_card.height() <= 56
        short_scroll = msb.value()
        gen_y = window.monitor.generation_card.mapTo(window, QPoint(0, 0)).y()
        window.set_console_expanded(True)
        QTest.qWait(40)
        assert window.console_panel.isVisible()
        assert window.console_card.height() <= 56
        assert msb.value() == short_scroll
        assert window.monitor.generation_card.mapTo(window, QPoint(0, 0)).y() == gen_y

        # Growing taller re-docks smoothly.
        window.resize(920, 740)
        QTest.qWait(40)
        assert not window.console_panel.isVisible()
        assert window.console_body.parentWidget() is window.console_dock_stage
        assert window.console_body.isVisible()
    finally:
        set_reduced_motion(None)
        window._closing = True
        window.close()
