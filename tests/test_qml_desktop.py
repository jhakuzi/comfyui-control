"""Offscreen automated verification suite for the full MDR Render QML desktop UI."""
from __future__ import annotations

import os
from pathlib import Path
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop, QObject, QPointF, QSize, QTimer, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickItem
from PySide6.QtWidgets import QApplication

from comfyui_control.config import Config, config_path
from comfyui_control.diagnostics import CrashHistory
from comfyui_control.mdr_motion import set_reduced_motion
from comfyui_control.mobile.settings import MobileSettings
from comfyui_control.qml_ui.app_qml import create_qml_desktop_session
from comfyui_control.qml_ui.dialogs_vm import QrImageProvider


def _pump(app: QApplication, ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()
    app.processEvents()


def _find(root: QObject, name: str) -> QObject:
    obj = root.findChild(QQuickItem, name) or root.findChild(QObject, name)
    assert obj is not None, f"Missing QML objectName={name!r}"
    return obj


def _scene_pos(item: QObject) -> tuple[float, float]:
    pt = item.mapToScene(QPointF(0, 0))
    return (round(float(pt.x()), 2), round(float(pt.y()), 2))


@pytest.fixture
def qml_env(tmp_path, monkeypatch):
    set_reduced_motion(False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.delenv("COMFYUI_CONTROL_NATIVE_TITLEBAR", raising=False)
    comfy_dir = tmp_path / "ComfyUI"
    (comfy_dir / "output").mkdir(parents=True)
    (comfy_dir / "models").mkdir(parents=True)
    (comfy_dir / "main.py").write_text("# test comfy placeholder\n", encoding="utf-8")
    (comfy_dir / "comfyui_version.py").write_text('__version__ = "0.3.28"\n', encoding="utf-8")

    MobileSettings(enabled=False, comfy_url="http://127.0.0.1:1").save()
    history = CrashHistory()
    history.append("Traceback:\nRuntimeError: Out of memory\n")
    history.record(1, "NormalExit", "python main.py", comfy_dir, detail="Test crash")

    cfg = Config(
        comfy_dir=str(comfy_dir),
        monitoring_enabled=True,
        monitor_expanded=False,
        close_behavior="quit",
    )
    cfg.save()

    app = QApplication.instance() or QApplication([])
    tokens_and_vms = create_qml_desktop_session(
        cfg,
        first_run=False,
        enable_tray=False,
        enable_mobile_autostart=False,
    )
    engine, root, tokens, main_vm, settings_vm, dialogs_vm = tokens_and_vms
    main_vm.monitor_timer.stop()
    main_vm.tick_hardware = lambda: None
    main_vm._probe_readiness = lambda: None
    main_vm.controller.start = lambda: main_vm._on_state_changed("starting")
    main_vm.controller.stop = lambda: main_vm._on_state_changed("stopped")
    main_vm.controller.restart = lambda: main_vm._on_state_changed("starting")
    main_vm.controller.update = lambda: main_vm._on_state_changed("updating")

    _pump(app, 60)
    yield app, engine, root, tokens, main_vm, settings_vm, dialogs_vm, comfy_dir

    main_vm._closing = True
    main_vm.monitor_timer.stop()
    main_vm.tray_watch.stop()
    main_vm.controller.shutdown()
    main_vm._highlighter = None
    root.close()
    _pump(app, 20)
    engine.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    _pump(app, 20)


def test_window_shell_rounding_maximize_and_native_fallback(qml_env):
    app, _eng, root, tokens, main_vm, settings_vm, _d, _dir = qml_env
    titlebar = _find(root, "mdrTitleBar")
    border_overlay = _find(root, "mdrWindowBorderOverlay")

    # Bounded to available screen initially; explicitly verify full 1040x860 sizing too
    assert 580 <= int(root.property("width")) <= 1040
    assert 420 <= int(root.property("height")) <= 860
    root.setProperty("width", 1040)
    root.setProperty("height", 860)
    _pump(app, 40)
    assert int(root.property("width")) == 1040
    assert int(root.property("height")) == 860
    assert int(root.property("cornerRadius")) == 14
    assert bool(root.property("flushCorners")) is False
    assert bool(titlebar.property("visible")) is True
    assert float(border_overlay.property("z")) > float(titlebar.property("z"))
    assert int(border_overlay.property("radius")) == 14

    # Pixel check: outer (1, 1) corner outside 14px arc is transparent while edge/border is painted
    img = root.grabWindow()
    assert img.pixelColor(0, 0).alpha() == 0
    assert img.pixelColor(img.width() - 1, 0).alpha() == 0
    assert img.pixelColor(0, img.height() - 1).alpha() == 0
    assert img.pixelColor(img.width() - 1, img.height() - 1).alpha() == 0
    assert img.pixelColor(img.width() // 2, 0).alpha() == 255

    # Settings dialog also keeps 14px transparent rounded corners across all 4 corners
    main_vm.settingsClicked()
    _pump(app, 60)
    settings_win = _find(root, "mdrSettingsWindow")
    assert int(settings_win.property("cornerRadius")) == 14
    s_img = settings_win.grabWindow()
    assert s_img.pixelColor(0, 0).alpha() == 0
    assert s_img.pixelColor(s_img.width() - 1, 0).alpha() == 0
    assert s_img.pixelColor(0, s_img.height() - 1).alpha() == 0
    assert s_img.pixelColor(s_img.width() - 1, s_img.height() - 1).alpha() == 0
    settings_vm.cancel()
    _pump(app, 30)

    root.showMaximized()
    _pump(app, 40)
    assert bool(root.property("flushCorners")) is True
    assert int(root.property("cornerRadius")) == 0

    root.showNormal()
    _pump(app, 40)
    assert int(root.property("cornerRadius")) == 14

    tokens.setNativeChrome(True)
    _pump(app, 30)
    assert bool(root.property("flushCorners")) is True
    assert int(root.property("cornerRadius")) == 0
    assert bool(titlebar.property("visible")) is False

    tokens.setNativeChrome(False)
    _pump(app, 30)
    assert int(root.property("cornerRadius")) == 14
    assert bool(titlebar.property("visible")) is True


def test_hero_states_tools_reversal_and_banners(qml_env):
    app, _eng, root, tokens, main_vm, _s, _d, _dir = qml_env
    pill = _find(root, "heroStatusPill")
    tools_drawer = _find(root, "toolsCollapsible")
    hero_card = _find(root, "heroCard")
    tools_btn = _find(root, "toolsToggleBtn")

    assert pill.property("text") == "●  Stopped"
    main_vm.controller.state = "starting"
    main_vm._on_state_changed("starting")
    assert pill.property("text") == "●  Starting…"
    assert pill.property("activityMode") == "pulse"

    main_vm.controller.state = "updating"
    main_vm._on_state_changed("updating")
    assert pill.property("activityMode") == "scan"

    main_vm.controller.state = "running"
    main_vm._on_state_changed("running")
    main_vm.set_webui_ready(True)
    assert pill.property("text") == "●  Ready"
    assert pill.property("tone") == "ready"
    assert pill.property("activityMode") == "solid"

    # Rapid reversal on Tools & Folders drawer without resizing outer window
    win_h = int(root.property("height"))
    tools_btn.click()
    _pump(app, 65)
    mid_h = float(tools_drawer.property("height"))
    assert mid_h > 0.0
    tools_btn.click()
    _pump(app, 60)
    assert float(tools_drawer.property("height")) < mid_h + 2.0
    assert int(root.property("height")) == win_h

    # Banners
    main_vm.controller.config = Config(
        comfy_dir=main_vm.controller.config.comfy_dir,
        legacy_nfs_notice="Legacy NFS output removed; using Output folder.",
    )
    main_vm.heroChanged.emit()
    _pump(app, 20)
    assert bool(_find(root, "legacyNfsBanner").property("visible")) is True
    main_vm.dismissLegacyNfs()
    _pump(app, 10)
    assert bool(_find(root, "legacyNfsBanner").property("visible")) is False


def test_mobile_button_dot_width_tooltip_and_accessibility(qml_env):
    app, _eng, root, tokens, main_vm, _s, _d, _dir = qml_env
    assert root.findChild(QQuickItem, "mobileStatusPill") is None
    assert root.findChild(QObject, "mobileStatusPill") is None

    mobile_btn = _find(root, "mobileBtn")
    dot = _find(root, "mobileStatusDot")
    assert dot.parentItem() is mobile_btn

    # Disabled (off): muted grey, button geometry and width remain constant across status changes
    base_width = round(float(mobile_btn.property("width")), 2)
    base_height = round(float(mobile_btn.property("height")), 2)
    assert float(dot.property("x")) >= base_width - 14.0
    assert float(dot.property("y")) <= 8.0
    assert str(dot.property("color").name()).lower() == "#636366"
    assert str(mobile_btn.property("statusText")) == "Disabled"
    assert "Disabled" in str(mobile_btn.property("statusText"))

    main_vm._on_mobile_status_changed("Starting…", "")
    _pump(app, 20)
    assert str(dot.property("color").name()).lower() == tokens.statusWarning.lower()
    assert round(float(mobile_btn.property("width")), 2) == base_width

    main_vm._on_mobile_status_changed("Listening", "http://127.0.0.1:8189/")
    _pump(app, 20)
    assert str(dot.property("color").name()).lower() == tokens.statusReady.lower()
    assert str(mobile_btn.property("statusText")) == "Listening"
    assert round(float(mobile_btn.property("width")), 2) == base_width
    assert round(float(mobile_btn.property("height")), 2) == base_height

    main_vm._on_mobile_status_changed("Could not start", "")
    _pump(app, 20)
    assert str(dot.property("color").name()).lower() == tokens.statusError.lower()
    assert round(float(mobile_btn.property("width")), 2) == base_width


def test_runtime_bars_rise_drop_retarget_and_details_foldout(qml_env):
    app, _eng, root, tokens, main_vm, _s, _d, _dir = qml_env
    gpu_bar = _find(root, "gpuBarFill")
    gpu_val = _find(root, "gpuBarFillValue")
    vram_bar = _find(root, "vramBarFill")
    runtime_pill = _find(root, "runtimeStatusPill")
    details = _find(root, "runtimeDetailsCollapsible")
    gib = 1024 ** 3

    def sample(util: float | None, vram: float | None) -> dict:
        return dict(
            cpu=42.0,
            ram_used=24.0 * gib,
            ram_total=64.0 * gib,
            process_memory=6.2 * gib,
            gpus=[dict(id="amd-0", name="Fixture GPU", utilization=util, vram_used=None if vram is None else vram * gib, vram_total=24.0 * gib, temperature=61.0)],
        )

    # Default interval starts at 500ms for cheap reads
    assert main_vm.monitor_timer.interval() == 500
    main_vm.apply_fixture_metrics(sample(22.0, 6.0))
    _pump(app, 320)
    assert float(gpu_bar.property("displayRatio")) == pytest.approx(0.22, abs=0.01)
    assert runtime_pill.property("text") == "Live · 0.5s"

    # Rise 22 -> 96%, retarget down mid-flight -> 41%, then retarget UP mid-flight -> 84%
    main_vm.apply_fixture_metrics(sample(96.0, 23.0))
    assert gpu_val.property("text") == "96%"
    _pump(app, 85)
    mid_up = float(gpu_bar.property("displayRatio"))
    assert 0.22 < mid_up < 0.96

    main_vm.apply_fixture_metrics(sample(41.0, 10.0))
    assert gpu_val.property("text") == "41%"
    _pump(app, 90)
    mid_down = float(gpu_bar.property("displayRatio"))
    assert 0.41 < mid_down < mid_up

    main_vm.apply_fixture_metrics(sample(84.0, 18.0))
    assert gpu_val.property("text") == "84%"
    _pump(app, 90)
    mid_reup = float(gpu_bar.property("displayRatio"))
    assert mid_down < mid_reup < 0.84

    _pump(app, 280)
    assert float(gpu_bar.property("displayRatio")) == pytest.approx(0.84, abs=0.02)
    assert float(vram_bar.property("displayRatio")) == pytest.approx(18.0 / 24.0, abs=0.02)

    # Unavailable metric clears bar cleanly without crashing
    main_vm.apply_fixture_metrics(sample(None, None))
    assert gpu_val.property("text") == "Unavailable"
    _pump(app, 20)
    assert float(gpu_bar.property("width")) == 0.0

    # Reduced motion snaps immediately
    tokens.setReducedMotion(True)
    main_vm.apply_fixture_metrics(sample(73.0, 12.0))
    _pump(app, 10)
    assert float(gpu_bar.property("displayRatio")) == pytest.approx(0.73, abs=0.01)
    tokens.setReducedMotion(False)

    # Adaptive sampler backs off cleanly if a sample takes >120ms
    main_vm._sample_started_at = time.monotonic() - 0.16
    main_vm._on_hardware_sampled(sample(50.0, 12.0))
    assert main_vm.monitor_timer.interval() == 1000
    assert runtime_pill.property("text") == "Live · 1s"

    # Details toggle saves config
    main_vm.setMonitorExpanded(True)
    _pump(app, 240)
    assert bool(details.property("expanded")) is True
    assert float(details.property("height")) > 10.0
    assert Config.load(config_path()).monitor_expanded is True


def test_console_rapid_reversal_stationary_dashboard_and_short_panel(qml_env):
    app, _eng, root, tokens, main_vm, _s, _d, _dir = qml_env
    root.setProperty("width", 1040)
    root.setProperty("height", 860)
    lines = [f"[00:{i // 60:02d}:{i % 60:02d}] Line {i:03d}" for i in range(1, 101)]
    main_vm.set_log_lines(lines)
    _pump(app, 40)

    scroll = _find(root, "mainDashboardScroll")
    scroll.setProperty("contentY", 28.0)
    _pump(app, 20)

    landmarks = {
        name: _scene_pos(_find(root, name))
        for name in ("heroCard", "runtimeCard", "generationCard", "consoleHeader", "copyButton")
    }
    dock = _find(root, "consoleDock")
    log_area = _find(root, "consoleTextArea")
    log_flick = _find(root, "consoleFlickable")
    log_box = _find(root, "consoleLogBox")

    # Permanent pane around 240px at 1040x860 height
    dock_h = float(dock.property("height"))
    assert 220.0 <= dock_h <= 260.0
    assert bool(dock.property("visible")) is True
    assert bool(log_area.property("visible")) is True

    # Focus shortcut targets the Console log area cleanly
    dock.focusConsole()
    _pump(app, 20)
    assert bool(log_area.property("activeFocus")) is True

    # Selection, Copy, internal scroll, and zero dashboard shift on incoming log append
    log_area.select(0, 18)
    _pump(app, 10)
    selected = str(log_area.property("selectedText"))
    main_vm.copyLog(selected)
    assert QGuiApplication.clipboard().text() == selected
    log_flick.setProperty("contentY", 35.0)
    _pump(app, 10)
    main_vm._on_controller_output("\n[tick] extra line\n")
    _pump(app, 20)
    assert float(log_flick.property("contentY")) == pytest.approx(35.0, abs=1.0)
    assert float(scroll.property("contentY")) == pytest.approx(28.0, abs=0.1)
    for name, item_pos in landmarks.items():
        assert _scene_pos(_find(root, name)) == item_pos
    main_vm.copyLog("")
    assert "[tick] extra line" in QGuiApplication.clipboard().text()

    # Small window (580x420) keeps permanent Console pane visible & independently scrollable
    root.setProperty("width", 580)
    root.setProperty("height", 420)
    _pump(app, 50)
    assert bool(dock.property("visible")) is True
    assert float(dock.property("height")) >= 116.0
    assert bool(log_area.property("visible")) is True


def test_generation_sweep_layer_states_and_reduced_motion(qml_env):
    app, _eng, root, tokens, main_vm, _s, _d, _dir = qml_env
    gen_card = _find(root, "generationCard")
    dither = _find(root, "genDitherCanvas")
    pill = _find(root, "heroStatusPill")

    # Idle: one-shot background dither hidden and settled
    assert bool(dither.property("visible")) is False
    assert float(gen_card.property("ditherProgress")) == pytest.approx(1.0, abs=0.01)
    assert bool(_find(root, "mdrPillActivityLayer").property("visible")) is False

    # Starting state pulses hero status pill
    main_vm.controller.state = "starting"
    main_vm._on_state_changed("starting")
    _pump(app, 20)
    assert bool(pill.findChild(QQuickItem, "mdrPillActivityLayer").property("visible")) is True

    # Transitioning into active generation triggers a single background Bayer sweep
    gen_bar = _find(root, "genProgressBar")
    gen_pct = _find(root, "genPercentLabel")
    main_vm.controller.state = "running"
    main_vm._on_state_changed("running")
    main_vm.set_webui_ready(True)
    main_vm.performance.event("execution_start", {"prompt_id": "gen-1"}, 100.0)
    main_vm.performance.event("progress", {"prompt_id": "gen-1", "value": 3, "max": 20, "node": "3"}, 101.0)
    main_vm.generationChanged.emit()
    _pump(app, 60)
    assert bool(dither.property("visible")) is True
    assert float(dither.property("z")) == 0.0
    assert float(gen_card.property("ditherProgress")) < 0.995
    _pump(app, 320)
    assert float(gen_bar.property("displayRatio")) == pytest.approx(0.15, abs=0.02)

    # Mid-animation direction reversal on Generation progress bar (0.15 -> 0.85 -> 0.40)
    main_vm.performance.event("progress", {"prompt_id": "gen-1", "value": 17, "max": 20, "node": "3"}, 103.0)
    main_vm.generationChanged.emit()
    assert gen_pct.property("text") == "85%"
    _pump(app, 85)
    mid_gen_up = float(gen_bar.property("displayRatio"))
    assert 0.15 < mid_gen_up < 0.85

    main_vm.performance.event("progress", {"prompt_id": "gen-1", "value": 8, "max": 20, "node": "4"}, 105.0)
    main_vm.generationChanged.emit()
    assert gen_pct.property("text") == "40%"
    _pump(app, 90)
    mid_gen_down = float(gen_bar.property("displayRatio"))
    assert 0.40 < mid_gen_down < mid_gen_up

    _pump(app, 280)
    assert float(gen_bar.property("displayRatio")) == pytest.approx(0.40, abs=0.02)
    assert float(gen_card.property("ditherProgress")) == pytest.approx(1.0, abs=0.02)
    assert bool(dither.property("visible")) is False

    # Reduced motion keeps Generation dither static and snaps bar immediately
    main_vm.performance.finish("completed", 110.0)
    main_vm.generationChanged.emit()
    _pump(app, 20)
    tokens.setReducedMotion(True)
    main_vm.performance.event("execution_start", {"prompt_id": "gen-2"}, 115.0)
    main_vm.performance.event("progress", {"prompt_id": "gen-2", "value": 15, "max": 20, "node": "3"}, 116.0)
    main_vm.generationChanged.emit()
    _pump(app, 20)
    assert float(gen_bar.property("displayRatio")) == pytest.approx(0.75, abs=0.02)
    assert float(gen_card.property("ditherProgress")) == pytest.approx(1.0, abs=0.01)
    assert bool(dither.property("visible")) is False
    assert bool(pill.findChild(QQuickItem, "mdrPillActivityLayer").property("visible")) is False


def test_settings_continuous_scroll_persistence_lock_and_no_nfs(qml_env):
    app, _eng, root, _tokens, main_vm, settings_vm, _d, comfy_dir = qml_env
    settings_win = _find(root, "mdrSettingsWindow")

    # Locked when starting
    main_vm.controller.state = "starting"
    main_vm.settingsClicked()
    _pump(app, 40)
    assert bool(settings_win.property("visible")) is True
    assert bool(_find(root, "settingsLockBanner").property("visible")) is True
    settings_vm.cancel()
    _pump(app, 20)

    # Unlocked -> edit & save
    main_vm.controller.state = "stopped"
    main_vm.settingsClicked()
    _pump(app, 40)
    settings_scroll = _find(root, "settingsScroll")
    settings_scroll.setProperty("contentY", 180.0)
    _pump(app, 20)
    assert float(settings_scroll.property("contentY")) == pytest.approx(180.0, abs=1.0)
    assert not hasattr(settings_vm, "nfsServer")

    custom_out = comfy_dir / "custom_out"
    custom_out.mkdir()
    settings_vm.setOutputDir(str(custom_out))
    settings_vm.setComfyCli("/usr/bin/env")
    settings_vm.setMonitoringEnabled(False)
    settings_vm.save()
    _pump(app, 40)

    assert bool(settings_win.property("visible")) is False
    saved_cfg = Config.load(config_path())
    assert saved_cfg.output_dir == str(custom_out)
    assert saved_cfg.comfy_cli == "/usr/bin/env"
    assert saved_cfg.update_method == "cli"
    assert saved_cfg.monitoring_enabled is False


def test_secondary_dialogs_bayer_toast_reduced_motion_and_close_ask(qml_env):
    app, _eng, root, tokens, main_vm, _s, dialogs_vm, comfy_dir = qml_env

    # Bayer Toast: inset accent rail + border painted above dither
    main_vm.show_toast("Test Notice", "Bayer sweep check", tone="success", duration_ms=3000)
    _pump(app, 40)
    toast_host = _find(root, "mdrToastHost")
    toast_card = _find(root, "mdrToastCard")
    toast_rail = _find(root, "mdrToastRail")
    toast_dither = _find(root, "mdrToastDitherCanvas")
    toast_border = _find(root, "mdrToastBorder")
    assert bool(toast_host.property("toastVisible")) is True
    assert _find(root, "mdrToastTitle").property("text") == "Test Notice"
    assert float(toast_rail.property("x")) >= 6.0
    assert float(toast_rail.property("y")) >= 8.0
    assert float(toast_rail.property("height")) <= float(toast_card.property("height")) - 16.0
    assert float(toast_border.property("z")) > float(toast_dither.property("z"))
    assert float(toast_rail.property("z")) > float(toast_dither.property("z"))
    assert float(toast_host.property("ditherProgress")) < 1.0
    _pump(app, 550)
    assert float(toast_host.property("ditherProgress")) == pytest.approx(1.0, abs=0.05)

    # QR ImageProvider & Mobile dialog
    provider = QrImageProvider()
    img = provider.requestImage("http://127.0.0.1:8189", QSize(), QSize(180, 180))
    assert not img.isNull() and img.width() == 180
    main_vm.mobileSettingsClicked()
    _pump(app, 40)
    assert bool(_find(root, "mdrMobileWindow").property("visible")) is True
    dialogs_vm.closeMobile()

    # Update dialog CLI validation against a disposable fake comfy-env
    fake_bin = comfy_dir / "comfy-env" / "bin"
    fake_bin.mkdir(parents=True)
    for exe in ("python", "comfy", "activate"):
        p = fake_bin / exe
        p.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        p.chmod(0o755)
    main_vm.updateClicked()
    _pump(app, 30)
    assert bool(_find(root, "mdrUpdateWindow").property("visible")) is True
    dialogs_vm.setUpdatePython(str(fake_bin / "python"))
    dialogs_vm.acceptUpdate()
    _pump(app, 20)
    assert dialogs_vm.updateError == ""
    assert bool(_find(root, "mdrUpdateWindow").property("visible")) is False

    # Crash dialog
    main_vm.viewCrashLogClicked()
    _pump(app, 30)
    assert "RuntimeError: Out of memory" in dialogs_vm.crashText
    dialogs_vm.closeCrash()

    # Workflows dialog
    main_vm.installWorkflowsClicked()
    _pump(app, 80)
    assert bool(_find(root, "mdrWorkflowsWindow").property("visible")) is True
    dialogs_vm.closeWorkflows()

    # LaunchScript, Welcome, Install dialogs
    main_vm.createScriptClicked()
    _pump(app, 30)
    assert bool(_find(root, "mdrLaunchScriptWindow").property("visible")) is True
    dialogs_vm.closeLaunchScript()

    dialogs_vm.openWelcome()
    _pump(app, 30)
    assert bool(_find(root, "mdrWelcomeWindow").property("visible")) is True
    dialogs_vm.closeWelcome()

    main_vm.installSetupClicked()
    _pump(app, 30)
    assert bool(_find(root, "mdrInstallWindow").property("visible")) is True
    assert str(comfy_dir.parent) or "ComfyUI" in dialogs_vm.installCommands
    dialogs_vm.closeInstall()

    # Close choice ask -> ConfirmDialog overlay -> remember choice saves "tray"
    main_vm._tray_available = True
    main_vm.controller.config = Config(comfy_dir=str(comfy_dir), close_behavior="ask")
    assert main_vm.allowWindowClose() is False
    _pump(app, 20)
    confirm = _find(root, "confirmDialogOverlay")
    assert bool(confirm.property("visible")) is True
    main_vm.respondConfirm("close_choice", "primary", True)
    assert main_vm.controller.config.close_behavior == "tray"


def test_first_launch_fit_no_outer_scrollbar_and_no_mid_session_resize(qml_env):
    app, _eng, root, _tokens, main_vm, _s, _d, _dir = qml_env
    scroll = _find(root, "mainDashboardScroll")
    vbar = _find(root, "mainDashboardVBar")
    dock = _find(root, "consoleDock")

    # Preserves manually saved geometry when hasSavedGeometry is true
    root.setProperty("_initialFitDone", False)
    root.setProperty("hasSavedGeometry", True)
    root.setProperty("width", 910)
    root.setProperty("height", 745)
    root.fitToInitialLayout()
    _pump(app, 30)
    assert (int(root.property("width")), int(root.property("height"))) == (910, 745)

    # Simulate a display with plenty of room (clean launch fit) -> no outer scrollbar
    chrome_h = 40
    needed = chrome_h + 38 + float(scroll.property("contentHeight")) + 240 + 8
    root.setProperty("width", 1040)
    root.setProperty("height", max(900, int(needed)))
    _pump(app, 60)
    assert float(scroll.property("contentHeight")) <= float(scroll.property("height")) + 0.5
    assert float(dock.property("height")) >= 240.0
    assert bool(vbar.isVisible()) is False

    # Expanding Details or state change must NEVER resize OS window mid-session
    before_size = (int(root.property("width")), int(root.property("height")))
    main_vm.setMonitorExpanded(True)
    _pump(app, 240)
    assert (int(root.property("width")), int(root.property("height"))) == before_size

    # On a genuinely small window, outer vertical scrollbar becomes visible
    root.setProperty("width", 680)
    root.setProperty("height", 540)
    _pump(app, 50)
    assert float(scroll.property("contentHeight")) > float(scroll.property("height"))
    assert bool(vbar.isVisible()) is True


def test_details_rapid_reversal_hides_only_after_close_and_keeps_console_still(qml_env):
    app, _eng, root, tokens, main_vm, _s, _d, _dir = qml_env
    scroll = _find(root, "mainDashboardScroll")
    root.setProperty("width", 1040)
    # Near overflow threshold (~dashH + chrome + dock + 10px slack) so opening Details crosses into vbar visibility
    base_h = max(885, int(40 + 38 + float(scroll.property("contentHeight")) + 240 + 12))
    root.setProperty("height", base_h)
    _pump(app, 60)

    details = _find(root, "runtimeDetailsCollapsible")
    details_body = _find(root, "runtimeDetailsCollapsibleBody")
    dash_col = _find(root, "dashboardColumn")
    hero_card = _find(root, "heroCard")
    runtime_card = _find(root, "runtimeCard")
    gen_card = _find(root, "generationCard")
    vbar = _find(root, "mainDashboardVBar")
    dock = _find(root, "consoleDock")
    dock_pos = _scene_pos(dock)
    dock_h = float(dock.property("height"))
    base_col_w = float(dash_col.property("width"))
    base_col_x = float(dash_col.property("x"))
    dock_right = dock_pos[0] + float(dock.property("width"))
    for card in (hero_card, runtime_card, gen_card):
        cx, _ = _scene_pos(card)
        assert cx == pytest.approx(dock_pos[0], abs=0.5)
        assert cx + float(card.property("width")) == pytest.approx(dock_right, abs=0.5)
    assert bool(vbar.isVisible()) is False

    assert bool(details_body.property("visible")) is False
    assert float(details.property("height")) == pytest.approx(0.0, abs=0.5)

    # Open -> catch mid-transition (crosses overflow threshold cleanly without horizontal shift)
    main_vm.setMonitorExpanded(True)
    _pump(app, 90)
    mid_open = float(details.property("revealHeight"))
    assert mid_open > 5.0
    assert bool(details_body.property("visible")) is True
    assert _scene_pos(dock) == dock_pos and float(dock.property("height")) == dock_h
    assert float(dash_col.property("width")) == pytest.approx(base_col_w, abs=0.1)
    assert float(dash_col.property("x")) == pytest.approx(base_col_x, abs=0.1)

    # Reverse close mid-flight -> body MUST remain visible while closing and width stays identical
    main_vm.setMonitorExpanded(False)
    _pump(app, 55)
    mid_close = float(details.property("revealHeight"))
    assert 1.0 < mid_close < mid_open
    assert bool(details_body.property("visible")) is True
    assert float(dash_col.property("width")) == pytest.approx(base_col_w, abs=0.1)

    # Reverse open again from current mid_close -> continues smoothly without restarting at 0 or snapping
    main_vm.setMonitorExpanded(True)
    _pump(app, 65)
    mid_reopen = float(details.property("revealHeight"))
    assert mid_reopen > mid_close

    _pump(app, 240)
    assert float(details.property("revealHeight")) > mid_reopen
    assert bool(vbar.isVisible()) is True
    assert float(dash_col.property("width")) == pytest.approx(base_col_w, abs=0.1)
    vbar_x, _ = _scene_pos(vbar)
    assert vbar_x >= dock_right
    assert _scene_pos(runtime_card)[0] + float(runtime_card.property("width")) == pytest.approx(dock_right, abs=0.5)

    # Settle closed -> hides only after close finishes, vbar disappears without horizontal jump
    main_vm.setMonitorExpanded(False)
    _pump(app, 260)
    assert float(details.property("revealHeight")) == pytest.approx(0.0, abs=0.5)
    assert bool(details_body.property("visible")) is False
    assert bool(vbar.isVisible()) is False
    assert float(dash_col.property("width")) == pytest.approx(base_col_w, abs=0.1)
    assert float(dash_col.property("x")) == pytest.approx(base_col_x, abs=0.1)
    assert _scene_pos(dock) == dock_pos

    # Reduced motion switches immediately
    tokens.setReducedMotion(True)
    main_vm.setMonitorExpanded(True)
    _pump(app, 15)
    assert float(details.property("revealHeight")) > 20.0
    main_vm.setMonitorExpanded(False)
    _pump(app, 15)
    assert float(details.property("revealHeight")) == pytest.approx(0.0, abs=0.5)


def test_console_semantic_highlighter_and_plain_copy(qml_env):
    from PySide6.QtQuick import QQuickTextDocument
    from comfyui_control.qml_ui.console_highlighter import SEVERITY_COLORS, classify_log_line

    assert classify_log_line("$ python -u main.py")[0] == "info"
    assert classify_log_line("stderr: random tensor shape debug line")[0] == "neutral"
    assert classify_log_line("[WARNING] VRAM watermark reached")[0] == "warning"
    assert classify_log_line("Traceback (most recent call last):")[1] is True
    assert classify_log_line('  File "execution.py", line 12, in execute', in_traceback=True) == ("error", True)
    assert classify_log_line("[OK] Generation completed cleanly")[0] == "success"

    app, _eng, root, _tokens, main_vm, _s, _d, _dir = qml_env
    mixed = [
        "$ /opt/comfy-env/bin/python -u main.py",
        "ordinary step progress 10/20",
        "stderr: ordinary stderr note (should stay neutral)",
        "[WARNING] Cache pressure detected",
        "Traceback (most recent call last):",
        '  File "/opt/ComfyUI/main.py", line 99, in run',
        "RuntimeError: Out of memory",
        "[OK] Prompt executed cleanly",
    ]
    main_vm.set_log_lines(mixed)
    _pump(app, 50)

    log_area = _find(root, "consoleTextArea")
    qtd = log_area.property("textDocument")
    assert isinstance(qtd, QQuickTextDocument)
    doc = qtd.textDocument()

    def block_fg(idx: int) -> str:
        blk = doc.findBlockByNumber(idx)
        formats = blk.layout().formats()
        assert formats, f"No highlighter format on block {idx}: {blk.text()!r}"
        return formats[0].format.foreground().color().name().lower()

    assert block_fg(0) == SEVERITY_COLORS["info"].lower()
    assert block_fg(1) == SEVERITY_COLORS["neutral"].lower()
    assert block_fg(2) == SEVERITY_COLORS["neutral"].lower()
    assert block_fg(3) == SEVERITY_COLORS["warning"].lower()
    assert block_fg(4) == SEVERITY_COLORS["error"].lower()
    assert block_fg(5) == SEVERITY_COLORS["error"].lower()
    assert block_fg(6) == SEVERITY_COLORS["error"].lower()
    assert block_fg(7) == SEVERITY_COLORS["success"].lower()

    # Copy & selection preserve intact plain text (no HTML markup)
    log_area.select(0, len(mixed[0]))
    _pump(app, 10)
    main_vm.copyLog(str(log_area.property("selectedText")))
    assert QGuiApplication.clipboard().text() == mixed[0]
    main_vm.copyLog("")
    assert QGuiApplication.clipboard().text() == "\n".join(mixed)
