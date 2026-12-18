"""Isolated interactive preview for the full MDR Render Qt Quick/QML desktop port."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from comfyui_control.app import application_icon
from comfyui_control.config import Config
from comfyui_control.diagnostics import CrashHistory
from comfyui_control.mdr_motion import is_reduced_motion
from comfyui_control.mobile.settings import MobileSettings
from comfyui_control.qml_ui.app_qml import create_qml_desktop_session


# Deterministic 12-step fixture with strong rises, drops, and threshold transitions
_TELEMETRY_SEQUENCE = (
    (22.0, 44.0, 5.2, 14.0, 18.4, 4.1),
    (68.0, 57.0, 14.8, 48.0, 29.6, 7.6),
    (96.0, 69.0, 21.9, 79.0, 44.8, 11.2),
    (41.0, 54.0, 11.4, 28.0, 24.2, 6.4),
    (83.0, 65.0, 19.2, 64.0, 39.4, 9.8),
    (19.0, 43.0, 6.4, 16.0, 19.8, 4.8),
    (76.0, 62.0, 17.6, 55.0, 34.6, 8.9),
    (91.0, 71.0, 22.9, 92.0, 58.2, 12.1),
    (34.0, 50.0, 9.8, 24.0, 22.8, 5.9),
    (58.0, 56.0, 15.6, 46.0, 31.4, 7.4),
    (88.0, 67.0, 20.8, 71.0, 42.0, 10.6),
    (26.0, 46.0, 7.2, 18.0, 20.6, 5.1),
)


class _DeterministicReader:
    def __init__(self) -> None:
        self.mode = "generating"
        self.tick = 0

    def reset(self) -> None:
        pass

    def sample(self, pid=0) -> dict:
        gpu_util, gpu_temp, vram_g, cpu_pct, ram_g, rss_g = _TELEMETRY_SEQUENCE[self.tick % len(_TELEMETRY_SEQUENCE)]
        self.tick += 1
        gib = 1024 ** 3
        if self.mode == "error":
            return dict(
                cpu=6.0,
                ram_used=14.8 * gib,
                ram_total=64.0 * gib,
                process_memory=None,
                gpus=[dict(id="amd-0", name="AMD Radeon RX 7900 XTX (Fixture)", utilization=None, vram_used=None, vram_total=None, temperature=None)],
            )
        if self.mode == "stopped":
            return dict(
                cpu=4.0,
                ram_used=14.2 * gib,
                ram_total=64.0 * gib,
                process_memory=None,
                gpus=[dict(id="amd-0", name="AMD Radeon RX 7900 XTX (Fixture)", utilization=2.0, vram_used=1.1 * gib, vram_total=24.0 * gib, temperature=38.0)],
            )
        return dict(
            cpu=cpu_pct,
            ram_used=ram_g * gib,
            ram_total=64.0 * gib,
            process_memory=rss_g * gib,
            gpus=[dict(id="amd-0", name="AMD Radeon RX 7900 XTX (Fixture)", utilization=gpu_util, vram_used=vram_g * gib, vram_total=24.0 * gib, temperature=gpu_temp)],
        )


def _initial_log_lines() -> tuple[list[str], list[str]]:
    entries: list[tuple[str, str]] = [
        ("[00:00:00] $ /opt/comfy-env/bin/python -u main.py --listen 127.0.0.1 --port 8188", "info"),
        ("[00:00:01] [INFO] Device: AMD Radeon RX 7900 XTX (Fixture) · 24.0 GiB VRAM", "info"),
        ("[00:00:02] [INFO] Starting ComfyUI server on http://127.0.0.1:8188", "info"),
    ]
    for idx in range(4, 108):
        entries.append((f"[00:{idx // 60:02d}:{idx % 60:02d}] #{idx:03d} Sampling Euler Ancestral · cfg=5.5 · step {(idx % 20) + 1}/20", "neutral"))
    entries.extend([
        ("[00:01:48] [WARNING] VRAM usage crossed 85% watermark; enabling tiled VAE fallback", "warning"),
        ("[00:01:49] stderr: UserWarning from torch compile skipped unused graph branch", "neutral"),
        ("[00:01:50] Traceback (most recent call last):", "error"),
        ('  File "/opt/ComfyUI/execution.py", line 324, in execute', "error"),
        ("RuntimeError: HIP out of memory during high-res pass (recovered via tile size 512)", "error"),
        ("[00:01:52] [WARNING] Retrying pass with tiled VAE enabled", "warning"),
        ("[00:01:54] [OK] VAE tiled decode pass completed cleanly in 1.42s", "success"),
        ("[00:01:56] [INFO] Prompt executed · queued job output saved cleanly", "info"),
        ("[00:01:58] [SUCCESS] Generation batch ready on http://127.0.0.1:8188", "success"),
    ])
    lines = [text for text, _ in entries]
    sevs = [sev for _, sev in entries]
    return lines, sevs


class _QmlPreviewController:
    def __init__(self, window, main_vm, tokens, reader: _DeterministicReader) -> None:
        self.window = window
        self.vm = main_vm
        self.tokens = tokens
        self.reader = reader
        self.step = 14
        self.total = 20
        self._toast_idx = 0

        self.step_timer = QTimer(main_vm)
        self.step_timer.setInterval(500)
        self.step_timer.timeout.connect(self._advance_tick)

        self.startup_timer = QTimer(main_vm)
        self.startup_timer.setSingleShot(True)
        self.startup_timer.timeout.connect(lambda: self.apply_state("generating"))

        # Isolate controller/WebUI actions so no real process/network is touched
        main_vm.controller.start = self._fake_start
        main_vm.controller.stop = self._fake_stop
        main_vm.controller.restart = self._fake_restart
        main_vm.controller.update = self._fake_update
        main_vm._open_comfy_webui = lambda: None
        main_vm.webui_opener.open = lambda: main_vm.show_toast("Open ComfyUI (Fixture)", "Live browser launch stubbed in preview", tone="info")
        main_vm._probe_readiness = lambda: None

    def _fake_start(self) -> None:
        self.apply_state("starting")
        self.startup_timer.start(900)

    def _fake_stop(self, after=None) -> None:
        self.startup_timer.stop()
        self.step_timer.stop()
        self.vm._append_log_output("[Preview] Stop requested (fixture — real ComfyUI untouched).\n")
        self.apply_state("stopped")
        if after == "restart":
            self._fake_start()

    def _fake_restart(self) -> None:
        self._fake_stop(after="restart")

    def _fake_update(self) -> None:
        self.vm._append_log_output("[Preview] Update disabled in isolated preview fixture.\n")
        self.vm.show_toast("Update (Fixture)", "CLI validation ran; real ComfyUI untouched", tone="info")

    def _advance_tick(self) -> None:
        if self.vm.controller.state != "running" or not self.vm._webui_ready:
            self.step_timer.stop()
            return
        self.step = 1 if self.step >= self.total else self.step + 1
        now = time.monotonic()
        if self.step == 1:
            self.vm.performance.event("execution_start", {"prompt_id": "qml-preview"}, now)
        self.vm.performance.event("progress", {"prompt_id": "qml-preview", "value": self.step, "max": self.total, "node": "3"}, now)
        m = self.reader.sample(0)
        self.vm.apply_fixture_metrics(m)
        g = m["gpus"][0]
        self.vm._append_log_output(f"\n[tick {self.reader.tick:03d}] GPU {g['utilization']:.0f}% · Step {self.step}/{self.total}")

    def apply_state(self, state: str) -> None:
        self.startup_timer.stop()
        self.step_timer.stop()
        self.vm._crash_message = ""
        self.vm._recovery_text = ""
        self.vm._console_error_visible = False

        if state == "stopped":
            self.reader.mode = "stopped"
            self.vm.setConsoleOpen(False)
            self.vm._on_mobile_status_changed("Disabled", "")
            self.vm.controller.state = "stopped"
            self.vm._on_state_changed("stopped")
            self.vm.performance.reset()
            self.vm.apply_fixture_metrics(self.reader.sample())
        elif state == "starting":
            self.reader.mode = "generating"
            self.vm.controller.state = "starting"
            self.vm._on_state_changed("starting")
            self.vm.set_webui_ready(False)
            self.vm.performance.reset()
            self.vm.apply_fixture_metrics(self.reader.sample())
        elif state == "updating":
            self.reader.mode = "generating"
            self.vm.controller.state = "updating"
            self.vm._on_state_changed("updating")
            self.vm.set_webui_ready(False)
            self.vm.performance.reset()
            self.vm.apply_fixture_metrics(self.reader.sample())
        elif state == "running":
            self.reader.mode = "generating"
            self.vm.controller.state = "running"
            self.vm._on_state_changed("running")
            self.vm.set_webui_ready(False)
            self.vm.performance.reset()
            self.vm.apply_fixture_metrics(self.reader.sample())
        elif state == "queued":
            self.reader.mode = "generating"
            self.vm.controller.state = "running"
            self.vm._on_state_changed("running")
            self.vm.set_webui_ready(True)
            self.vm._on_mobile_status_changed("Listening", "http://127.0.0.1:8189/")
            self.vm.performance.event("execution_start", {"prompt_id": "qml-queued"}, time.monotonic())
            self.vm.apply_fixture_metrics(self.reader.sample())
        elif state == "generating":
            self.reader.mode = "generating"
            self.vm.setConsoleOpen(False)
            self.vm.controller.state = "running"
            self.vm._on_state_changed("running")
            self.vm.set_webui_ready(True)
            self.vm._on_mobile_status_changed("Listening", "http://127.0.0.1:8189/")
            now = time.monotonic()
            self.vm.performance.clock = time.monotonic
            self.vm.performance.event("execution_start", {"prompt_id": "qml-job"}, now - 16.0)
            self.vm.performance.event("progress", {"prompt_id": "qml-job", "value": 8, "max": 20, "node": "3"}, now - 6.0)
            self.vm.performance.event("progress", {"prompt_id": "qml-job", "value": 14, "max": 20, "node": "3"}, now)
            self.step = 14
            self.vm.apply_fixture_metrics(self.reader.sample())
            self.step_timer.start()
        elif state == "error":
            self.reader.mode = "error"
            self.vm._append_log_output(
                "\n[Preview] RuntimeError: HIP out of memory. Tried to allocate 2.40 GiB\n"
                "[ComfyUI Control] Server exited (code 1).\n"
            )
            self.vm._on_crashed({"summary": "ComfyUI exited with code 1 (HIP out of memory — fixture)."})
            self.vm.controller.state = "crashed"
            self.vm._on_state_changed("crashed")
            self.vm.performance.finish("failed", time.monotonic())
            self.vm.apply_fixture_metrics(self.reader.sample())

    def trigger_demo_toast(self) -> None:
        samples = (
            ("Render queued", "Bayer dither sweep · Qt Quick Canvas", "info"),
            ("Image ready", "Saved output 00142.png cleanly", "success"),
            ("Checkpoint cache warm", "VRAM utilization above 85%", "warning"),
            ("Worker disconnected", "Fixture error toast (press Esc to dismiss)", "error"),
        )
        title, sub, tone = samples[self._toast_idx % len(samples)]
        self._toast_idx += 1
        self.vm.show_toast(title, sub, tone=tone, duration_ms=4200)

    def open_dialog(self, name: str) -> None:
        if name == "settings":
            self.vm.settingsClicked()
        elif name == "update":
            self.vm.updateClicked()
        elif name == "mobile":
            self.vm.mobileSettingsClicked()
        elif name == "crash":
            self.vm.viewCrashLogClicked()
        elif name == "workflows":
            self.vm.installWorkflowsClicked()
        elif name == "launch-script":
            self.vm.createScriptClicked()
        elif name == "welcome":
            self.vm.dialogs_vm.openWelcome()
        elif name == "install":
            self.vm.installSetupClicked()


def _run_ab_both(args, passthrough: list[str]) -> int:
    repo_root = Path(__file__).resolve().parents[2]
    widgets_script = repo_root / "tests" / "manual" / "mdr_render_preview.py"
    qml_cmd = [sys.executable, str(Path(__file__).resolve()), *passthrough, "--ui", "qml"]
    widgets_cmd = [sys.executable, str(widgets_script), *passthrough]

    if args.smoke_test:
        r1 = subprocess.call(widgets_cmd)
        r2 = subprocess.call(qml_cmd)
        return r1 or r2

    p1 = subprocess.Popen(widgets_cmd)
    p2 = subprocess.Popen(qml_cmd)

    def _stop(*_s):
        for p in (p1, p2):
            if p.poll() is None:
                p.terminate()

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    try:
        while p1.poll() is None and p2.poll() is None:
            time.sleep(0.15)
    finally:
        _stop()
        for p in (p1, p2):
            try:
                p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                p.kill()
    return 0


def _strip_ui_arg(argv_list: list[str]) -> list[str]:
    cleaned: list[str] = []
    skip_next = False
    for token in argv_list:
        if skip_next:
            skip_next = False
            continue
        if token == "--ui":
            skip_next = True
            continue
        if token.startswith("--ui="):
            continue
        cleaned.append(token)
    return cleaned


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Isolated MDR Render QML / A-B preview.")
    parser.add_argument("--ui", choices=("qml", "widgets", "both"), default="qml")
    parser.add_argument("--state", choices=("stopped", "starting", "updating", "running", "queued", "generating", "error"), default="generating")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--reduced-motion", action="store_true")
    parser.add_argument("--native-titlebar", action="store_true")
    parser.add_argument("--smoke-test", action="store_true")
    parser.add_argument("--dialog", choices=("", "settings", "update", "mobile", "crash", "workflows", "launch-script", "welcome", "install"), default="")
    args, _unknown = parser.parse_known_args(argv)

    raw_args = sys.argv[1:] if argv is None else list(argv)
    if args.ui == "widgets":
        script = Path(__file__).resolve().parents[2] / "tests" / "manual" / "mdr_render_preview.py"
        return subprocess.call([sys.executable, str(script), *_strip_ui_arg(raw_args)])
    if args.ui == "both":
        return _run_ab_both(args, _strip_ui_arg(raw_args))

    if args.native_titlebar:
        os.environ["COMFYUI_CONTROL_NATIVE_TITLEBAR"] = "1"

    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    QQuickStyle.setStyle("Basic")

    with tempfile.TemporaryDirectory(prefix="mdr-qml-preview-profile-") as tmp:
        profile = Path(tmp)
        xdg = profile / "xdg"
        install_dir = profile / "ComfyUI"
        (install_dir / "output").mkdir(parents=True)
        (install_dir / "models").mkdir(parents=True)
        (install_dir / "main.py").write_text("# isolated QML preview\n")
        (install_dir / "comfyui_version.py").write_text('__version__ = "0.3.28"\n')
        os.environ["XDG_CONFIG_HOME"] = str(xdg)

        MobileSettings(enabled=False, comfy_url="http://127.0.0.1:1").save()
        history = CrashHistory()
        history.append(
            "Starting ComfyUI server...\n"
            "Traceback (most recent call last):\n"
            '  File "/tmp/preview-fixture/ComfyUI/execution.py", line 324, in execute\n'
            "RuntimeError: HIP out of memory. Tried to allocate 2.40 GiB\n"
        )
        history.record(1, "NormalExit", "python -u main.py --listen", install_dir, detail="Fixture crash report")

        app = QApplication.instance() or QApplication(sys.argv)
        app.setQuitOnLastWindowClosed(True)
        app.setApplicationName("MDR Render QML Preview")
        app.setWindowIcon(application_icon())
        QSystemTrayIcon.isSystemTrayAvailable = staticmethod(lambda: False)

        config = Config(
            comfy_dir=str(install_dir),
            monitoring_enabled=True,
            monitor_expanded=False,
            close_behavior="quit",
        )
        config.save()

        reader = _DeterministicReader()
        engine, root_win, tokens, main_vm, settings_vm, dialogs_vm = create_qml_desktop_session(
            config,
            enable_tray=False,
            enable_mobile_autostart=False,
            hardware_reader=reader,
        )
        if args.reduced_motion:
            tokens.setReducedMotion(True)

        log_lines, log_sevs = _initial_log_lines()
        main_vm.set_log_lines(log_lines, log_sevs)
        ctrl = _QmlPreviewController(root_win, main_vm, tokens, reader)

        # Shortcuts matching MDR Render preview
        QShortcut(QKeySequence("F1"), root_win, lambda: ctrl.apply_state("stopped"))
        QShortcut(QKeySequence("F2"), root_win, lambda: ctrl.apply_state("starting"))
        QShortcut(QKeySequence("F3"), root_win, lambda: ctrl.apply_state("generating"))
        QShortcut(QKeySequence("F4"), root_win, lambda: ctrl.apply_state("error"))
        QShortcut(QKeySequence("F5"), root_win, tokens.toggleNativeChrome)
        QShortcut(QKeySequence("F6"), root_win, ctrl.trigger_demo_toast)
        QShortcut(QKeySequence("F7"), root_win, lambda: ctrl.apply_state("updating"))
        QShortcut(QKeySequence("F8"), root_win, lambda: tokens.setReducedMotion(not tokens.reducedMotion))
        QShortcut(QKeySequence("F9"), root_win, lambda: ctrl.apply_state("queued"))

        ctrl.apply_state(args.state)
        app.processEvents()

        if args.smoke_test:
            for st in ("stopped", "starting", "updating", "running", "queued", "generating", "error", "stopped"):
                ctrl.apply_state(st)
                app.processEvents()
            main_vm.setConsoleOpen(True)
            app.processEvents()
            main_vm.setConsoleOpen(False)
            app.processEvents()
            for dlg in ("settings", "update", "mobile", "crash", "workflows", "launch-script", "welcome", "install"):
                ctrl.open_dialog(dlg)
                app.processEvents()
            settings_vm.cancel()
            dialogs_vm.closeUpdate()
            dialogs_vm.closeMobile()
            dialogs_vm.closeCrash()
            dialogs_vm.closeWorkflows()
            dialogs_vm.closeLaunchScript()
            dialogs_vm.closeWelcome()
            dialogs_vm.closeInstall()
            ctrl.trigger_demo_toast()
            app.processEvents()
            ctrl.step_timer.stop()
            ctrl.startup_timer.stop()
            main_vm._closing = True
            root_win.close()
            app.processEvents()
            engine.deleteLater()
            return 0

        if args.dialog:
            QTimer.singleShot(80, main_vm, lambda: ctrl.open_dialog(args.dialog))
        elif args.demo:
            QTimer.singleShot(200, main_vm, lambda: ctrl.trigger_demo_toast())

        print(f"MDR Render QML Preview (throwaway profile: {xdg})", flush=True)
        print(
            "Shortcuts: F1=Stopped  F2=Starting  F3=Ready+Rendering  F4=Error  F5=NativeTitlebar  F6=Toast  F7=Updating  F8=ReducedMotion  F9=Queued  Ctrl+L=FocusConsole  Ctrl+,=Settings",
            flush=True,
        )

        main_vm.quitRequested.connect(app.quit)
        rc = app.exec()
        ctrl.step_timer.stop()
        ctrl.startup_timer.stop()
        main_vm._closing = True
        root_win.close()
        engine.deleteLater()
        app.processEvents()
        return rc


if __name__ == "__main__":
    raise SystemExit(main())
